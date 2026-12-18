# ADR-009: Configuration layering (code defaults < settings.yaml < DB < environment; secrets only in the environment)
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
Configuration has four possible homes, and without a rule the same value could live in more than one:
- REQ §10 names `config/{intents.yaml, personalities.yaml, settings.yaml}`.
- REQ §6 has `settings(key, value)` and `night_settings`.
- REQ §8 requires `.env` secrets with 600 perms.
- The Admin panel edits many settings at runtime (FR-146, FR-147).

US-001 also requires:
- an environment variable can override a `settings.yaml` value (e.g. inactivity timeout 30 → 1);
- invalid config fails fast and names the file and key;
- the effective config is logged once, with no secrets.

## Options considered
1. **Everything in YAML** (Admin rewrites files). Cons: concurrent edits, lost comments, partial writes.
2. **Everything in the DB.** Cons: phrase tables and templates are meant to be editable files, and secrets must not be in the DB.
3. **Layered, with a strict precedence and with secrets in exactly one place.** Pros: clear, and twelve-factor.

## Decision
Option 3. Precedence from low to high:
1. **Code defaults** in Pydantic settings models.
2. **Files**: `config/settings.yaml` device defaults, plus `intents.yaml` and `personalities.yaml` as file-only content.
3. **DB**: `settings` for keys marked `admin_editable`, and `night_settings` for night values. Migration 0001 creates the default `night_settings` row.
4. **Environment / `.env`** (prefix `FC_`). It holds:
   - deployment keys (`FC_ENV`, `FC_BIND_HOST`, `FC_PORT`, `FC_DATA_DIR`, `FC_LOG_LEVEL`, `FC_OLLAMA_URL`);
   - **secrets, which exist only here** (`FC_SECRET_KEY`, `FC_INTERNAL_TOKEN`, approved provider keys later);
   - ops/test overrides of any YAML key, written `FC_<SECTION>__<KEY>`.

Rules:
- Admin can never set a secret, a deployment key or a network binding.
- A key pinned by an environment override is shown read-only in Admin.
- The merged config is validated at startup and on every change. An unknown key, a bad type or an unknown hardware profile means a non-zero exit, with the file and key named.
- Secret fields are `SecretStr` and are never logged.
- YAML files hot-reload atomically. An invalid file is rejected and the last good version is kept, with a `system.notice`.
- Changes emit `settings.changed`.
- `.env.example` lists every `FC_` variable.

## Consequences
- It is easy to see which layer wins, and tests can override any value through the environment.
- Backups export the effective non-secret settings plus `config/`. Secrets are excluded, so a restore needs `.env`.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **Secrets (SEC-23; P1-B).** `install.sh` generates `FC_SECRET_KEY` and `FC_INTERNAL_TOKEN`. On the Pi they live in `/etc/family-companion/backend.env` (`root:fc`, 0640; SEC-101); voice.service gets only `FC_INTERNAL_TOKEN` in `voice.env` (ADR-018). In dev both come from the gitignored `.env`. The app **refuses to start** if a secret is empty, too short, or equal to a `.env.example` placeholder.
- **Reserved keys (SEC-09; P1-B).** `admin.pin_*` keys are reserved in the `settings` schema: never `admin_editable`, never returned by any API, never in WS payloads or logs.
- **New deployment keys** (env only, not admin-editable): `FC_ALLOWED_HOSTS` and `FC_ALLOWED_ORIGINS` (extra LAN host/origin from P11; the loopback and dev entries are built in, ADR-017), `FC_LOG_CONTENT` (DEBUG content logging; refused when `FC_ENV=prod`, SEC-22). Dev mode is refused under systemd or with `hardware.profile=pi` (SEC-21).
- **Restore (SEC-34).** Restored `settings` rows are validated against the `admin_editable` schema (ADR-026).
