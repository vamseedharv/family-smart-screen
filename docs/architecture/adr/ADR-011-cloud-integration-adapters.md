# ADR-011: Cloud integrations are absent until approved: adapter pattern, status registry, egress guard
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect (+ human per integration)

## Context
idea.md #5 and PRD §8.3 require human approval **before** any of these is built: Google Photos (C1), Drive (C2), YouTube (C3), Spotify (C4), YouTube Music (C5), Open-Meteo (C6), cloud TTS (C7) and Claude (C8). The default build must make no outbound calls (FR-008, NFR-07, NFR-08). US-010 requires:
- the health/status endpoint lists all eight as `disabled`;
- the test suite proves zero non-local connections;
- setting an enable flag without an approved adapter logs "integration <name> not available" and keeps running;
- no UI error, spinner or empty card is shown for a disabled integration.

## Options considered
1. **Build all adapters behind feature flags (off).** Cons: violates "ask before adding", and ships cloud code paths and dependencies.
2. **Interfaces now, adapters only after approval, plus a status registry and an egress guard.** Pros: honours the rule, nothing cloud-related ships by default, and adding one is mechanical.

## Decision
Option 2.

**Interfaces**: they exist from the phase that needs them, with **local** implementations only:
- `PhotoSourceAdapter` (local folders)
- `WeatherAdapter` (none)
- `TtsEngine` (Piper)
- `LLMProvider` (Ollama)
- `MusicSource` and `VideoSource` (local files)

**Registry**: `backend/app/integrations.py` holds eight `IntegrationSpec(name, approval_id, adapter_factory=None, capabilities, egress_hosts)` metadata entries. Their status is `disabled` and they contain no adapter code.

**Adding an integration** requires all of:
- the approval row in `docs/approvals.md`;
- an ADR amendment;
- the adapter itself;
- its SDK as an optional extra;
- enablement in Admin (disabled by default).

**Egress guard**: all outbound HTTP goes through one `OutboundHttp` factory. It allows only the hosts of enabled integrations, plus loopback.

**UI**:
- `GET /api/v1/capabilities` drives the UI, and absent features are hidden.
- The kiosk CSP is `default-src 'self'`, widened only per enabled embed integration.

**Tests**:
- Tests block all non-loopback sockets (pytest-socket as the outbound spy).
- A dependency check fails the build if a cloud SDK or `yt-dlp` appears in the lockfile before approval.

## Consequences
- The product is provably offline by default.
- Each approval is a small, reviewable increment.
- The gated DB tables (`google_accounts`, `selected_albums`) exist but stay empty until C1 is approved.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **Second egress layer (SEC-25, SEC-31; P1-B).** `OutboundHttp` is backed by systemd `IPAddressDeny=any` + `IPAddressAllow=localhost` on backend, voice and ollama (ADR-018), plus `HF_HUB_OFFLINE=1`, explicit local model paths and no auto-download. Library-internal downloads fail closed. An approved integration adds a documented backend egress exception in its ADR amendment.
- **Approval checklist (SEC-38; a gate for each approval).** Before an approval row in `docs/approvals.md` is marked approved: a threat-model addendum by security-reviewer; `egress_hosts` in the `IntegrationSpec`; least-privilege scopes; OAuth = Authorization Code + PKCE + `state`; TLS verification on, timeouts, response size caps and schema validation; downloads only from allow-listed hosts with redirects re-validated (SSRF); a data-minimisation statement shown to the human; disabled by default with a kill switch; no open High findings. Per-integration minimums: THREAT-MODEL §5.14.
- **Tokens (SEC-24, Gate-P10 if C1 approved).** `MultiFernet` (rotation supported), key from env only, decrypted only inside the adapter at use, never returned or logged, revoked and deleted on disconnect, excluded from backups unless opted in (ADR-026).
- **Embeds (SEC-27, Gate-P8/P9 if approved).** Iframe sandbox, CSP `frame-src` and Chromium URL allow-list are widened together (ADR-019).
