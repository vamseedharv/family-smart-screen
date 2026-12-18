# ADR-021: Admin authentication: PIN policy and pepper, first-run setup, escalating shared lockout, sessions, step-up, LAN transport
Date: 2026-12-10 · Status: Proposed (pending Gate 1; LAN transport pending human decision H-SEC-1) · Deciders: solution-architect, security-reviewer (+ human for H-SEC-1)
Threat model: DF-03, DF-09, DF-20, AC-01, AC-02, AC-09, AC-10, AC-17 · Controls: SEC-09, SEC-10, SEC-11, SEC-12 (admin part), SEC-13
Product decisions: PRD v0.4 **A-24** (shared escalating lockout, notice, local reset) and **US-094** (admin PIN + kiosk admin session in **P3**; depends on US-005, US-006, US-011).
Phasing: the contract puts the admin session and PIN in **P3** (kiosk Admin mode), so SEC-09 (rest), SEC-10, SEC-11 (basics) and SEC-12 (admin) are **Gate-P3**; LAN access, step-up and SEC-13 are **Gate-P11**.

## Context
ADR-014 set an Argon2id PIN hash, a 5-failure → 5-minute lockout and a cookie session, with no minimum PIN length and no HTTPS on the LAN. The threat model found:
- **DF-09/DF-20.** A 4-digit PIN falls in about 7 days of online guessing within that lockout, and in minutes offline from a DB or backup copy of the hash.
- **First run.** Whoever reaches the kiosk first sets the PIN; there was no rule for changing it or recovering it.
- **DF-03.** The PIN and the cookie cross Wi-Fi in cleartext from P11.
- **AC-01.** A kid can shoulder-surf the PIN on the wall screen.

## Options considered
1. **Keep 4-digit PINs and the fixed lockout.** Too weak against a patient kid with a tablet.
2. **Passwords or user accounts.** Poor UX for elders and on a touch kiosk; overkill for one household.
3. **6–8 digit PIN + pepper + escalating shared lockout + short sessions + step-up for sensitive actions + local-only recovery; LAN HTTPS decided by the human.**

## Decision
Option 3.

**PIN policy (SEC-09)**
- `Pin` is `^\d{6,8}$` in the contract. Trivial PINs are rejected with 422: all-same digits, ascending/descending sequences, and member birthdays in DDMMYY/DDMMYYYY form.
- Hash = Argon2id (argon2-cffi defaults, RFC 9106 low-memory profile) over `HMAC-SHA256(pepper, PIN)`. The pepper is derived from `FC_SECRET_KEY` with HKDF (`info="fc-admin-pin-pepper"`). The pepper lives only in the environment, so a DB or backup leak alone does not reveal the PIN.
- `admin.pin_hash`, `admin.pin_set_at` and any `admin.pin_*` key are **reserved in P1** (US-002): not `admin_editable`, never returned by any API, never in a WS payload, never in logs.
- Optional: a shuffled on-screen keypad on the kiosk (setting `admin.keypad_shuffle`, default off) against shoulder-surfing.

**First-run setup and change**
- `POST /api/v1/admin/pin/initial` (`kioskClient`: loopback kiosk only) works **only while no PIN exists**; afterwards it returns 409 `auth.pin_already_set`. It does not create a session.
- `PUT /api/v1/admin/pin` needs `adminSession` **plus** `current_pin`. A correct `current_pin` counts as the step-up. A wrong `current_pin` counts toward the shared lockout. A successful change invalidates **all** sessions.
- The two operations are separate in the contract, not one operation with two auth modes, so each route has exactly one scheme and one schema (ADR-017 default deny). This is the T4 `PUT /admin/pin` "kiosk-only while no PIN exists" path from the threat model, expressed as its own operation.
- **Recovery:** only through a local CLI run on the device (`python -m backend.cli reset-pin`, as `fc`). It **always works**: it is not subject to the lockout and also clears it (PRD A-24). There is no network reset path.

**Lockout (SEC-10)**
- Shared across kiosk and phone. The state (consecutive failures, current lockout level and expiry, failures since last login, the hourly window) is **persisted** in `settings` key `auth.lockout_state` (not `admin_editable`, never returned by any API, excluded from restore) and written in the same transaction as each failure, so a restart, crash, update or power cut neither resets the escalation nor loses the notice (DF-26). Escalation: 5 consecutive failures → 5 min, then 15 min, then 60 min (cap); the counter resets on a successful login. Plus a global limit of 30 attempts per hour. 429 with `Retry-After`.
- PIN-bearing requests that count: `POST /admin/session`, `POST /admin/session/step-up`, `PUT /admin/pin` (`current_pin`).
- After login, admin home shows "N failed PIN attempts since last login" (`AdminSessionStatus.failed_attempts_since_last_login`).
- Lockout events are logged at WARNING with the source IP (never the PIN).
- Accepted risk (AC-10): a guest can deliberately lock the parent out for up to an hour. The notice makes it visible; the local CLI is the escape hatch. The product-owner accepted this trade-off (PRD A-24).

**Sessions (SEC-11)**
- Session id: 256 bits from `secrets`, stored server-side; regenerated at login; bound to the client IP.
- Cookie `fc_admin`: `HttpOnly; SameSite=Strict; Path=/` (+ `Secure` under H-SEC-1 option A).
- Ends on logout, PIN change, 30 min idle, 12 h absolute. A kiosk admin session also ends when Admin mode exits or times out (A-21, US-006), and its `/ws` socket is closed with 4401.
- **Step-up** (re-enter the PIN, valid 5 min; `POST /admin/session/step-up`, available from P6): PIN change (via `current_pin`), backup export and restore, integration connect/enable, quota increase, enabling unrestricted search, bulk upload approval. Operations are marked `x-step-up: true` in the contract and return 403 `auth.step_up_required` otherwise.

**CSRF for admin (SEC-12, admin part)**: SameSite=Strict **and** an allow-listed `Origin` (ADR-017) **and** `X-FC-Client: admin` on state-changing requests.

**LAN transport (SEC-13, Gate-P11) — pending human decision H-SEC-1**
- **Option A (recommended, designed for):** uvicorn serves **HTTPS on the LAN listener** with a device-generated certificate (ECDSA P-256, SAN = LAN IP and `<host>.local`, 5-year validity, key 0600 owned by `fc`). The fingerprint is shown on the kiosk Admin screen for first-trust on the phone. The kiosk keeps plain HTTP on loopback (a second listener on `127.0.0.1:8000`). Cookies get `Secure`. HSTS is not used (IP host, self-signed). The allowed-origin set then holds `https://<lan-host>:8443` for the LAN listener.
- **Option B (kept viable):** cleartext HTTP on the LAN with a recorded human risk acceptance in `docs/approvals.md`, plus compensations: session IP binding and step-up (already designed), a 10-minute idle timeout for LAN sessions, and a recommendation to use WPA3 or a separate guest SSID.
- The difference is confined to the listener configuration, the cookie `Secure` flag, the LAN origin in the allow-list, and the idle timeout. Nothing in the contract changes except the `servers` entry for the LAN.

## Consequences
- Online guessing of a 6-digit PIN under the escalating lockout takes years; offline guessing from a leaked DB or backup needs `FC_SECRET_KEY` too.
- The household must remember a 6+ digit PIN; recovery needs someone who can open a terminal on the device (documented in the runbook).
- Two listeners under option A (loopback HTTP + LAN HTTPS) are one uvicorn process with two sockets or two server instances in one event loop; devops chooses at P11.

## Verification
Gate-P3 (US-094): `^\d{6,8}$` enforced; trivial PINs → 422; `POST /admin/pin/initial` after a PIN exists → 409; wrong `current_pin` increments the lockout; 6th failure → 429 with `Retry-After` 300, later escalations 900 and 3600; PIN change invalidates other sessions; idle 30 min → 401; `admin.pin_*` never appears in `GET /admin/settings`, WS frames or logs (canary). Gate-P11: LAN pentest per THREAT-MODEL §11 (sniff, replay, brute force).

## Amendment 2026-12-10 (T6.1, threat model v1.1)
- **DF-26 (Low, Gate-P3):** lockout state is persisted in `settings["auth.lockout_state"]` (see "Lockout"). The local `reset-pin` CLI clears it. Verification adds: fail 5 times, restart the backend, the 6th attempt is still locked and the notice count survives.
