# ADR-017: Request trust boundary: Host/Origin allow-list, default-deny route auth, JSON-only bodies and request limits
Date: 2026-12-10 · Status: Proposed (pending Gate 1) · Deciders: solution-architect, security-reviewer
Threat model: DF-01, DF-11, DF-12, DF-16, DF-19, DF-22, DF-23 · Controls: SEC-01, SEC-02, SEC-03, SEC-12, SEC-18, SEC-19, SEC-20, SEC-21, SEC-37

## Context
ADR-014 trusts the kiosk because the peer is loopback and the request carries `X-FC-Client: kiosk`. Inside a browser that is **not** an authentication boundary (THREAT-MODEL DF-01):
- **DNS rebinding.** A page on `attacker.example` with a short TTL rebinds to 127.0.0.1. Its requests are then same-origin, so no preflight happens, it can send the custom header, and the peer is loopback.
- **Cross-site WebSocket hijacking.** Browsers apply no CORS to WebSockets and cannot send custom headers, so any page in the kiosk can read `/ws`.
- **Simple requests.** A `text/plain` cross-origin POST skips the preflight. If the server parses it as JSON anyway, a web page can guess PINs (and trigger the lockout) or drive the dev clock (DF-22).
- **Default allow.** The T4 contract said "operations without `security` are public". A forgotten declaration becomes a public route on the LAN from P11 (DF-19).
- **Proxy headers.** uvicorn trusts `X-Forwarded-For` from 127.0.0.1 by default, so a dev or future proxy would make every LAN caller look like the kiosk (DF-11).
- **No limits.** Starlette has no body limit and uvicorn's WebSocket default is 16 MiB (DF-12).
- **Recon.** `/docs`, `/openapi.json` and the full `/health` body expose versions and integrations to the LAN (DF-16, DF-23).

## Options considered
1. **Keep loopback + header, add CSRF tokens.** Does not stop rebinding: the rebinding page can read the token, because it is same-origin.
2. **Put a reverse proxy (Caddy/nginx) in front to enforce Host and headers.** One more daemon, and it collapses the client IP to loopback unless proxy headers are trusted, which is the DF-11 problem again.
3. **In-app request-trust middleware with a configured Host allow-list, a configured constant Origin allow-list, JSON-only bodies, size limits, and a startup-time route inventory that refuses any route without a declared scheme.** Cheap, one process, testable in the normal suite.

## Decision
Option 3. One ASGI middleware stack in `backend/app/security/`, applied to **every** HTTP request and WebSocket upgrade, in this order:

1. **Peer identity (SEC-03).** The client is identified only from the TCP peer. uvicorn runs with `proxy_headers=False` (`--no-proxy-headers`). `X-Forwarded-For` and `Forwarded` are ignored. No reverse proxy sits in front of the backend; adding one needs a new ADR. The Vite dev server binds to `localhost` only.
2. **Host allow-list (SEC-01a).** `Host` must be one of a configured constant set: `127.0.0.1:8000`, `localhost:8000`, plus the configured LAN host and IP from P11, plus `localhost:5173` only when `FC_ENV=dev`. Anything else returns 400 `request.bad_host`. This alone defeats DNS rebinding, because the rebinding page's `Host` is the attacker's name.
3. **Origin allow-list (SEC-01b, c, e).** Every WebSocket upgrade, and every state-changing REST request (POST/PUT/PATCH/DELETE), must carry an `Origin` (REST may fall back to `Referer`) in the configured allowed-origin set: `http://127.0.0.1:8000`; `http://localhost:5173` only when `FC_ENV=dev`; the configured LAN origin from P11 (`https://` if H-SEC-1 option A). Otherwise 403 `request.bad_origin`. The set is built **from configuration at startup and never derived from the request's `Host`**: under rebinding, `Host` and `Origin` are both the attacker's name, so "Origin equals my host" would pass.
4. **`/internal/voice` (SEC-01d).** Any request carrying an `Origin` header is rejected, so no browser page can reach it.
5. **Content type (SEC-12, DF-22).** Operations with a JSON body accept only `application/json` (or `application/merge-patch+json` where the contract says so), else 415 `request.unsupported_media_type`. Multipart is accepted only where the operation declares it. This applies to the public `POST /admin/session` and to `/dev/sim/*` too.
6. **CORS.** No `Access-Control-Allow-*` header is returned for any origin (same-origin app). Preflights get no CORS grant.
7. **Limits (SEC-18).** JSON bodies ≤ 64 KB, checked against `Content-Length` and while streaming (413). Uploads are streamed to disk with per-file caps (ADR-022). uvicorn: `ws_max_size=65536`, `limit_concurrency` set (default 64), `timeout_keep_alive=5`. At most 8 concurrent `/ws` clients. Field limits live in the contract (typed question ≤ 500 chars, reminder `title` ≤ 120, `spoken_template` ≤ 300, RRULE subset with `COUNT` ≤ 1000 and bounded expansion).
8. **Default-deny authorisation (SEC-02).** Every route declares exactly one auth dependency from a closed set: `public`, `kioskClient`, `adminSession`, `mediaSameOrigin` (ADR-020), `internalToken`, `uploadToken` (P11, pending H-SEC-2). The router factory **refuses to start the app** if any mounted route lacks one. Public routes are only `GET /health`, `GET`/`POST /admin/session`, the static SPA, and `POST /uploads/session` (P11). In `openapi.yaml`, every operation has a non-empty `security` or the explicit marker `x-auth: public`; an operation with neither is a contract error.
   - A **route inventory test** enumerates all mounted routes, compares them with `openapi.yaml`, and asserts the scheme and the 401/403 behaviour for each (KPI-08).
   - Entering mode `admin` via `PUT /mode` never creates an admin session; it only shows the PIN pad.
9. **Validation and encoding (SEC-19).** Pydantic `extra="forbid"` on every input; separate DTOs per caller type (for example `KioskReminderCreate` vs `AdminReminderCreate`, ADR-023); `yaml.safe_load` only; no `eval`, `exec`, `pickle`, `shell=True` or string-built SQL (ruff `S` rules). Frontend: no `dangerouslySetInnerHTML`/`innerHTML` (ESLint `react/no-danger` as an error); all user, LLM and caption text is rendered as plain text.
10. **Response headers (SEC-20).** CSP `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'` (`'unsafe-inline'` for styles only, and only if Tailwind 4 or Motion need it at runtime; verify at scaffold and drop if possible); `img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`. `frame-src`/`script-src` widen only per enabled integration (ADR-011, ADR-019). Also `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy: microphone=(), camera=(), geolocation=(), usb=(), payment=()`, and `Cache-Control: no-store` on `/api`. FastAPI `docs_url`, `redoc_url` and `openapi_url` are `None` unless `FC_ENV=dev`.
11. **Dev surfaces (SEC-21).** Operations marked `x-dev-only` (`/api/v1/dev/sim/*`) are mounted only if `FC_ENV=dev` **and** `hardware.profile=mock` **and** the bind address is loopback. Startup **fails** if dev mode is requested with a LAN bind, with `hardware.profile=pi`, or under systemd (`INVOCATION_ID` set). `install.sh` writes `FC_ENV=prod`. Even in dev, these routes require `kioskClient` and `application/json`. The dev UI route `/dev` is not in production builds. A contract test asserts that every `x-dev-only` operation returns 404 under the prod profile.
12. **Health minimisation (SEC-37, DF-23).** `GET /health` returns the full `Health` body to loopback callers and admin sessions only; every other caller gets `HealthPublic {status}`.

## Consequences
- DNS rebinding, CSWSH, simple-request CSRF and the forgotten-auth class of bugs are closed in P1, before any third-party content or LAN binding exists.
- Developers must add new hosts and origins through configuration (for example a LAN hostname in P11); nothing is auto-derived. A wrong LAN config shows up as a clear 400/403 with a stable code.
- One extra middleware hop per request (microseconds). The route inventory test adds about a second to the suite.
- The Vite dev proxy must forward the original `Origin` (`http://localhost:5173`), which is in the dev allow-list only when `FC_ENV=dev`.
- Revisit if a reverse proxy or TLS terminator is ever added (H-SEC-1 option A terminates TLS **in uvicorn**, so this ADR still holds).

## Verification (SEC-40)
`Host: evil.test` → 400; REST POST with `Host: evil.test:8000` + `Origin: http://evil.test:8000` + `X-FC-Client: kiosk` from loopback → 400; WS with `Origin: http://evil.test` → 403; `text/plain` POST to `/admin/session` → 415; 65 KB JSON body → 413; `/docs` and `/openapi.json` → 404 in prod; `/dev/sim/*` → 404 in prod; route inventory test green; `/health` from a non-loopback peer returns only `{status}`.

## Amendment 2026-12-10 (ADR-028)
- **Evaluation order** of the checks is fixed by ADR-028 D1: Host 400 → Origin 403 → 404/405 → auth 401/403 → Content-Type 415 → body size 413 → schema 422. Auth, Content-Type and size are ordered route dependencies (auth first); Host and Origin stay in middleware.
- **CSP** (item 10) is final and has **no `'unsafe-inline'`**: `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'` (ADR-028 D2).
- WS refusals (Host, Origin, auth, 9th client) are HTTP denial responses with a problem body before the upgrade (ADR-028 D3).

## Amendment 2026-12-13 (P1 review, ruling 9)
- The Host and Origin allow-lists use the **configured** `FC_PORT` (default and device value 8000): `127.0.0.1:<FC_PORT>`, `localhost:<FC_PORT>`, `http://127.0.0.1:<FC_PORT>`. They are still built once at startup from configuration and **never** from the request, so the DNS-rebinding defence is unchanged. This lets tests and dev runs use free ports.
- On the device the port is fixed at 8000 by `backend.service` (`--port 8000`) and `kiosk.sh`; `install.sh` must write `FC_PORT=8000` so the allow-list and the listener can never disagree (a mismatch fails closed with 400 `request.bad_host`).
