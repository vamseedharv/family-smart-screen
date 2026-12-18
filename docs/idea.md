# Product idea — Family Companion

## Source
The authoritative requirements are in [`family_companion_requirements.md`](../family_companion_requirements.md) at the repo root. Treat that file as the verbatim idea; it is incorporated here by reference and must be implemented **exactly** as written (no added scope, no dropped requirements without a recorded decision).

## Human instruction (verbatim, 2026-12-09)
> Implement the Family Companion exactly according to family_companion_requirements.md. Start with Phase 1: project scaffold, FastAPI backend, SQLite schema, React kiosk frontend, WebSocket event bus, and systemd/kiosk setup. Build incrementally, keep every fixed command and reminder fully local, and ask me before adding any cloud-dependent integration. Use Ollama + Gemma as the default LLM and make Claude API optional, quota-limited, and disabled by default.

## Constraints from the human
1. **Fidelity**: follow `family_companion_requirements.md` exactly (stack, data model, project structure, phases, acceptance criteria).
2. **Delivery order**: follow the 11 delivery phases in §11 of the requirements. The first build increment is **Phase 1 only**: project scaffold, FastAPI backend, SQLite schema, React kiosk frontend shell, WebSocket event bus, systemd units + Chromium kiosk scripts.
3. **Incremental**: build phase by phase; each phase is a shippable increment.
4. **Local-first is non-negotiable**: every fixed command and every reminder must work with no LLM and no internet.
5. **Cloud integrations need human approval first**: Google Photos, Google Drive fallback, YouTube, Spotify, YouTube Music, weather API (Open-Meteo), cloud TTS, Claude API — the team must ask the human before implementing any of them. Design them as pluggable adapters that are off/absent until approved.
6. **LLM policy**: Ollama + Gemma (gemma3:1b default, gemma3:4b on 4GB+), bound to 127.0.0.1, is the default. Claude API is **optional, disabled by default, and hard-capped by daily request and monthly quotas**, with a graceful message on exhaustion.
7. **Target platform**: Raspberry Pi 5 8GB (preferred) / Pi 4 4GB, Raspberry Pi OS Bookworm 64-bit, Chromium kiosk. Development happens on Windows 11, so local dev must run off-Pi (hardware such as GPIO, mic and speaker mocked/stubbed).
8. **Budget**: hardware extras ≤ INR 5,000; core features free/local; no mandatory recurring cost.
9. **Privacy**: no audio retention, admin PIN, LAN-only, never expose ports to the internet, secrets in `.env` with 600 perms, OAuth tokens encrypted at rest.
10. **Explicit non-goal**: no home-automation features.
