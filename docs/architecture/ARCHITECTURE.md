# Architecture: Family Companion
Owner: solution-architect · Status: **Approved at Gate 1 (2026-12-10)**; v0.2.2 adds the scaffold outcomes, ADR-027 and ADR-028 · Version 0.2.3 (2026-12-13)
Related: PRD v0.5 (`docs/prd/PRD.md`), BACKLOG v0.4 (`docs/backlog/BACKLOG.md`, Phase 1 = US-001..US-011; US-094 in P3), requirements `family_companion_requirements.md` (**REQ**), threat model v1.1 (`docs/security/THREAT-MODEL.md`), ADR-001 to ADR-028 (`adr/`), contract `api/openapi.yaml` 0.2.1 (frozen) + `api/websocket-events.md` v0.2.2 (clarifying notes only)

> **Fidelity rule.** The stack (REQ §3), the pipeline (REQ §4), the data model (REQ §6) and the project structure (REQ §10) are **fixed by the human**. They are recorded in ADRs, not re-decided. This document only decides what REQ leaves open. Each open decision has an ADR and traces to an FR/NFR in the PRD.
>
> **Companion documents:** `api/openapi.yaml` (endpoint-level contract), `api/websocket-events.md` and `OWNERSHIP.md`. Section 5 fixes the API conventions; §6.16 traces every threat-model control (SEC-01..SEC-41) to an ADR and section.

---

## 0. Summary of decisions
| # | Decision | ADR | Traces to |
|---|---|---|---|
| 1 | Fixed stack from REQ §3, with confirmed version baselines | ADR-001 | REQ §3, FR-001, FR-003 |
| 2 | Modular monolith in **two processes**: `backend.service` (everything except mic) and `voice.service` (mic, wake word, STT). Loopback WebSocket IPC. | ADR-002 | REQ §4, §10, NFR-02, NFR-04, NFR-05 |
| 3 | SQLite (WAL, `synchronous=FULL`) + SQLAlchemy 2.0 + Alembic. REQ §6 schema verbatim. Backend is the only DB writer. | ADR-003 | FR-002, NFR-06 |
| 4 | Reminder scheduling: APScheduler **3.x** (not the 4.0 alpha), in-memory job store, the `reminders` table is the source of truth, boot reconciliation | ADR-004 | FR-060..064, NFR-02, NFR-06 |
| 5 | WebSocket: one versioned envelope, server-to-client events, `state.snapshot` on every connect; all commands go through REST | ADR-005 | FR-004, FR-010 |
| 6 | Mode state machine owned by the backend; explicit transition table; transient modes (Ask, Reminder Alert) push/pop | ADR-006 | FR-010..013, FR-080 |
| 7 | Single speech queue with 4 priority classes; critical pre-empts; DND filter; TTS phrase cache; reminder audio pre-rendered | ADR-007 | FR-069, FR-084, NFR-04, NFR-17 |
| 8 | Heavy-model arbiter (one lease at a time: STT > LLM > image); TTS and reminders never wait on it | ADR-008 | NFR-04, NFR-02 |
| 9 | Config layering: code defaults < `config/settings.yaml` < DB (`settings`, `night_settings`, admin tunables) < environment (`FC_*`, ops overrides; secrets live **only** here) | ADR-009 | FR-006, NFR-10, US-001 |
| 10 | LLM gateway with provider adapters; Ollama default on 127.0.0.1; Claude adapter **absent** until approved; atomic hard quotas | ADR-010 | FR-093..095, FR-170, NFR-14 |
| 11 | Cloud integrations: **absent-until-approved** adapter pattern; registry lists C1–C8 as `disabled` with no adapter code; outbound egress guard | ADR-011 | FR-008, idea.md #5, US-010 |
| 12 | Hardware abstraction layer (ports + Pi/mock adapters + dev simulator) so everything runs on Windows 11 | ADR-012 | FR-007, NFR-13 |
| 13 | Frontend: React + TypeScript, Zustand for live state, React Router (kiosk vs admin), served by FastAPI in production, bundled fonts | ADR-013 | FR-003, NFR-11, NFR-12 |
| 14 | Security baseline (umbrella, amended in T6): 127.0.0.1 by default, LAN binding only from P11 once a PIN is set (A-16), default-deny caller schemes, Fernet-encrypted tokens, no audio on disk | ADR-014 | NFR-09, NFR-10, KPI-08 |
| 15 | Test strategy and tooling (pytest, Vitest, Playwright, network-blocked offline suite) and quality gates | ADR-015 | NFR-08, DoD |
| 16 | Repository layout per REQ §10, single root `pyproject.toml` (uv) + `frontend/package.json` (npm) | ADR-016 | REQ §10, FR-001 |
| 17 | Request trust boundary: Host allow-list + constant Origin allow-list (DNS rebinding, CSWSH), default-deny route auth with `x-auth: public` + route inventory, JSON-only bodies, request limits, no proxy headers, security headers, dev surfaces off in prod | ADR-017 | DF-01, DF-11, DF-12, DF-16, DF-19, DF-22, DF-23; KPI-08 |
| 18 | Separate service users (`fc`, `fc-voice`, `fc-kiosk`, `ollama`, plus `fc-decode` for image decoding, DF-24), systemd sandboxing, kernel egress deny (`IPAddressDeny`), literal-IPv4 binding + IPv4/IPv6 nftables, per-service secrets, pinned offline models, Ollama hardening | ADR-018 | DF-02, DF-06, DF-07, DF-08, DF-14; NFR-07, NFR-09, NFR-10 |
| 19 | Kiosk lockdown: dedicated user and session, no keybinds/VT switch, Chromium managed policy + URL allow-list, forbidden flags, embed sandbox, button rate limits | ADR-019 | DF-01, DF-02, AC-03 |
| 20 | `/media` auth: `Sec-Fetch-Site` same-origin + loopback, or admin cookie; content-hash URLs; never public | ADR-020 | DF-18 |
| 21 | Admin auth: 6–8 digit peppered PIN, kiosk-only first-run setup, escalating shared lockout, sessions, step-up, local reset; LAN HTTPS (pending H-SEC-1) | ADR-021 | DF-03, DF-09, DF-20; PRD A-24, US-094 |
| 22 | Untrusted file ingest: isolated decode worker, re-encode + EXIF strip, no client paths, upload code (pending H-SEC-2), JPEG/PNG/WebP only, USB import | ADR-022 | DF-04; PRD A-25 |
| 23 | Reminder safety rules for no-PIN callers + intent privilege ceiling; kiosk vs admin reminder DTOs | ADR-023 | DF-10, DF-21; PRD A-22 |
| 24 | LLM content safety: data-only output, PIN-gated adult profile, output filter, rate limit, no child-safe questions to the cloud | ADR-024 | DF-05; NFR-16; PRD A-23 |
| 25 | Supply chain: hashed lockfiles, pip-audit/npm audit/gitleaks/semgrep in CI, pinned models, signed updates | ADR-025 | DF-14 |
| 26 | Backups encrypted by default on USB (pending H-SEC-6), validated restore | ADR-026 | DF-15 |
| 27 | Approved schema extensions X3, X5, X6, X8, X9: types, defaults, revision 0002 | ADR-027 | FR-002, US-002, Q4 |
| 28 | Phase 1 clarifications: check order, canonical CSP (no `'unsafe-inline'`), WS denial body, `ui.activity` overflow, `reminder_alert` test level, seed/brightness unit, enable-flag key, health rule, `systemd-analyze` target, Windows gate tooling | ADR-028 | TRACEABILITY §4 A-2..A-15 |

---

## 1. Context (C4 level 1)
```mermaid
flowchart LR
  elder([Elder / Grandparent])
  kid([Kid])
  adult([Parent / Adult admin])
  fc[["Family Companion<br/>(Raspberry Pi + monitor, on home LAN)"]]
  phone[Adult's phone browser<br/>on home Wi-Fi]

  elder -- "voice (EN/TA/TE), touch,<br/>SNOOZE/DONE + MODE buttons" --> fc
  kid -- "voice, touch" --> fc
  adult -- "voice, touch" --> fc
  adult --> phone -- "Admin UI over LAN (PIN)" --> fc

  subgraph gated["Cloud services: GATED, absent until the human approves each one (PRD 8.3)"]
    gp[(Google Photos Picker API / Drive)]
    yt[(YouTube IFrame / YouTube Music)]
    sp[(Spotify Connect / Web Playback SDK)]
    wx[(Open-Meteo weather)]
    cl[(Claude API)]
    ctts[(Cloud TTS)]
  end
  fc -. "outbound HTTPS only if approved + enabled" .-> gated
  ntp[(NTP time servers)]
  fc -. "OS clock sync (optional; RTC recommended)" .-> ntp
```
No inbound connection from the internet exists. The device is reachable only on the home LAN (ADR-014). With every gated item absent (the default), the product makes **zero** outbound application calls, enforced twice: in the app (`OutboundHttp`) and in the kernel (systemd `IPAddressDeny`, ADR-018). Chromium background traffic is disabled by policy (ADR-019). The only outbound traffic is OS-level: NTP and, if the human approves H-SEC-7, apt security updates.

## 2. Containers (C4 level 2)
```mermaid
flowchart TB
  subgraph pi["Raspberry Pi OS Bookworm 64-bit (systemd)"]
    direction TB
    subgraph kiosk["kiosk.service (user fc-kiosk, no sudo)"]
      chrom["Chromium --kiosk<br/>React SPA (/)"]
    end
    subgraph be["backend.service (user fc; Python 3.11, FastAPI + uvicorn, 1 worker)"]
      api["REST /api/v1 + static SPA"]
      ws["WS hub /ws"]
      ipc["Voice bridge /internal/voice<br/>(loopback + token)"]
      bus(("In-process<br/>event bus"))
      modes["ModeManager<br/>(state machine)"]
      sched["APScheduler 3.x<br/>(reminders, night, quiz, sync)"]
      rem["Reminder engine"]
      speech["Speech queue + Piper TTS<br/>+ TTS cache"]
      intent["Intent router<br/>(regex + fuzzy, EN/TA/TE)"]
      llm["LLM gateway<br/>(quota + providers)"]
      arb["Heavy-task arbiter"]
      photos["Photo library + image pipeline<br/>(decode in isolated worker process; OpenCV YuNet in P10)"]
      hal["HAL: buttons, speaker,<br/>PIR, light, display"]
      integ["Integration registry<br/>(gated adapters: none by default)"]
    end
    subgraph vo["voice.service (user fc-voice; no data dir, no network)"]
      mic["Mic capture (memory only)"]
      oww["openWakeWord (ONNX)"]
      fw["faster-whisper (int8, CPU)"]
    end
    db[("SQLite (WAL)<br/>data/family.db")]
    fs[("Data dir: photo cache,<br/>TTS cache, voice messages, backups")]
    ollama["ollama.service<br/>127.0.0.1:11434<br/>gemma3:1b / 4b"]
    cfg[["config/*.yaml + backend.env (root:fc 0640)<br/>voice.env (root:fc-voice 0640) holds only the IPC token"]]
  end
  phone["Phone browser (Admin, LAN)"]

  chrom <-- "HTTP + WS 127.0.0.1:8000" --> api
  chrom <--> ws
  phone -. "HTTP + WS LAN:8000 (PIN session)<br/>only from P11 and only once a PIN is set (A-16)" .-> api
  mic --> oww --> fw
  vo <-- "WS 127.0.0.1:8000/internal/voice" --> ipc
  api & ipc & sched --> bus
  bus --> ws
  bus --> modes & rem & speech
  intent --> llm --> ollama
  llm -. "if C8 approved" .-> claude[(Claude API)]
  be --> db
  be --> fs
  be --> cfg
  hal --> gpio[[GPIO buttons / PIR / light sensor]]
  speech --> spk[[Speaker]]
  mic --- usbmic[[USB mic]]
```

### 2.1 Process responsibilities (ADR-002)
| Process | Owns | Must never |
|---|---|---|
| `backend.service` | REST API, WS hub, static SPA, ModeManager, scheduler, reminder engine, speech queue and Piper TTS, speaker output, GPIO/PIR/light/display HAL, intent router, LLM gateway, heavy-task arbiter, photo pipeline, DB (sole writer), config, integrations | Touch the microphone |
| `voice.service` | Mic capture (in-memory ring buffer), wake word, VAD/end-pointing, STT. Sends transcripts to the backend. Runs as `fc-voice` with only `FC_INTERNAL_TOKEN` (ADR-018). | Write audio to disk; access the DB, data dir or `FC_SECRET_KEY`; reach the network; call the LLM; play audio |
| `kiosk.service` | Chromium in kiosk mode as `fc-kiosk` in a locked-down labwc session, pointing at `http://127.0.0.1:8000/` with `--autoplay-policy=no-user-gesture-required` and a managed URL allow-list (ADR-019) | Load any origin other than the backend (plus approved embed origins); run with sudo rights or any forbidden flag |
| `ollama.service` (+ override) | Gemma inference on `127.0.0.1:11434`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE` configurable | Listen on any non-loopback address |

**Why two Python processes and not one or many.** REQ §10 names `backend.service` and `voice.service`. The split isolates the crash-prone native audio and ML stack (PortAudio, ONNX Runtime, CTranslate2) from the reminder path. A voice crash, or a Whisper model load that stalls for seconds, can never delay a reminder (NFR-02, NFR-05). Everything else stays in one process, which keeps the system a simple modular monolith with one DB writer.

### 2.2 Voice IPC (`/internal/voice`)
A WebSocket on `127.0.0.1` only. It is authenticated with `FC_INTERNAL_TOKEN` (≥ 256 bits, generated by `install.sh`, delivered to voice through its own `voice.env`; `Authorization: Bearer` header only, constant-time compare) and rejected for any non-loopback peer and for **any request carrying an `Origin` header** (so no browser can reach it). One active connection at a time; frames ≤ 64 KB (SEC-06, SEC-01d). It uses the same JSON envelope as `/ws` (ADR-005).

| Direction | Message | Purpose |
|---|---|---|
| voice → backend | `voice.wake` `{source: wakeword\|button\|ptt}` | Wake detected; backend enters Ask, ducks media, shows "Listening" |
| voice → backend | `voice.listening` / `voice.heard` `{text, lang, lang_prob, duration_ms}` / `voice.error` | UX states (FR-096) and the transcript |
| voice → backend | `lease.request` / `lease.release` `{kind: stt}` | Heavy-task arbiter (ADR-008) |
| voice → backend | `mic.state` `{capturing, muted}` | Mic indicator (FR-100) |
| backend → voice | `capture.start` `{source: button\|ptt}`, `capture.cancel` | Ask button / push-to-talk (GPIO is owned by the backend) |
| backend → voice | `mute.set` `{muted}` | Mute button / software mute |
| backend → voice | `speech.started` / `speech.ended` | Suppress wake word while the device itself speaks (self-trigger guard) |
| backend → voice | `media.playing` `{playing}` | Suppress wake word while device media plays (SEC-35d, AC-20); Ask button and PTT still work |
| backend → voice | `lease.granted` / `lease.denied` / `lease.revoked` | Arbiter replies |

If the backend is unreachable, `voice.service` **stops capturing and closes the mic within 5 s** (privacy; PRD v0.5 assumption) and reconnects with backoff. Mute also closes the input stream rather than ignoring wake events (SEC-35b). If `voice.service` is down, the backend publishes `mic.state {available:false}` and every reminder, button and touch flow keeps working.

---

## 3. Tech stack
Versions confirmed by web search on 2026-12-09. Exact patch versions are pinned by `uv.lock` and `package-lock.json` at scaffold time; the table fixes the **major line**. Fixed items are from REQ §3 (ADR-001); open items reference their ADR.

| Layer | Choice (version line) | Why | Alternatives considered |
|---|---|---|---|
| OS / kiosk | Raspberry Pi OS **Bookworm** 64-bit, Chromium kiosk (Wayland/labwc) | **Fixed** (REQ §3). Note: Pi OS moved to Trixie in Oct 2025; Bookworm gets critical updates only. See risk R-A1 / question H-1. | Trixie (Python 3.13); code is kept 3.11–3.13 compatible so moving is cheap |
| Backend runtime | **Python 3.11** (floor; matches Bookworm system Python), tested on 3.11 and 3.13 | Fixed "3.11+". Using the distro Python avoids compiling Python on the Pi. | 3.12/3.13 via uv-managed Python (possible later) |
| Web framework | **FastAPI** 0.16x + uvicorn (`[standard]`), Pydantic v2 | Fixed | — |
| Scheduler | **APScheduler 3.11.x** (`AsyncIOScheduler`, `MemoryJobStore`) | Fixed library; **3.x chosen** because 4.0 is still pre-release with breaking changes (ADR-004) | APScheduler 4.0 alpha (rejected: unstable API) |
| Database | **SQLite 3** (Python stdlib), WAL, `synchronous=FULL`, `foreign_keys=ON` | Fixed | — |
| ORM / migrations | **SQLAlchemy 2.0** (async, `aiosqlite`) + **Alembic** (`render_as_batch=True`) | Open → ADR-003. Proven, typed, reversible migrations, batch mode handles SQLite ALTER limits. | Raw `sqlite3` + hand SQL migrations (no autogen/drift check); SQLModel (thin layer over the same, less control); Peewee |
| Realtime | FastAPI/Starlette **WebSocket** | Fixed | SSE (one-way; rejected because REQ names WebSocket) |
| Wake word | **openWakeWord** (ONNX Runtime inference path on all platforms) | Fixed library. ONNX chosen over tflite: tflite-runtime wheels are unreliable on recent Python and absent on Windows (ADR-001). | tflite path (Pi only) |
| STT | **faster-whisper 1.2.x** (CTranslate2 4.x, int8, CPU), model tiny/base/small configurable | Fixed. aarch64 wheels confirmed. | — |
| LLM | **Ollama** + **gemma3:1b** (default) / **gemma3:4b** (Pi 5 8 GB) on `127.0.0.1:11434`; called with `httpx` streaming | Fixed | llama.cpp server direct (rejected: REQ fixes Ollama) |
| LLM fallback | Claude API adapter, **absent until C8 approved**, disabled by default, hard caps | Fixed policy → ADR-010 | — |
| TTS | **Piper** (`piper-tts` from OHF-Voice/piper1-gpl, 1.x, **GPL-3.0**), loaded lazily per voice in a worker thread | Fixed. License noted (risk R-A6). | Legacy rhasspy/piper MIT binary (archived Oct 2025) |
| Fuzzy matching | **RapidFuzz** | Open → ADR-010/§6.9. MIT, C++-fast, pure wheel on aarch64 and Windows. | `thefuzz` (slower), difflib (too weak) |
| Images | **Pillow** (EXIF transpose, resize, blur), **OpenCV** `opencv-python-headless` (YuNet face detector, P10) | Fixed | — |
| Audio I/O | **sounddevice** (PortAudio) for mic and speaker; `numpy` | Open → ADR-012. Same API on Windows and Pi. | `pyaudio` (stale wheels), `aplay`/`arecord` subprocess (no Windows) |
| GPIO | **gpiozero** with the **lgpio** pin factory | Open → ADR-012. `RPi.GPIO` does not work on Pi 5. | RPi.GPIO (rejected), direct libgpiod |
| systemd integration | `sdnotify` (pure Python; `READY=1` + `WATCHDOG=1`; no-op on Windows) | Open → ADR-002 | `systemd-python` (needs C build) |
| Secrets / crypto | `cryptography` (Fernet) for OAuth tokens; `argon2-cffi` for the admin PIN hash | Open → ADR-014 | bcrypt (fine; argon2id preferred) |
| Frontend | **React 19** + **TypeScript 5** (strict) + **Vite 8** + **Tailwind CSS 4** (`@tailwindcss/vite`) + **Motion** (the renamed Framer Motion, `motion/react`) | Fixed (React/Vite/Tailwind/Framer Motion). TypeScript is an open choice → ADR-013. | Plain JS (rejected: contract types from OpenAPI catch drift) |
| Frontend state / routing / i18n | Zustand (live WS state), TanStack Query (REST, admin), React Router, react-i18next, `@fontsource/noto-sans{,-tamil,-telugu}` | Open → ADR-013 | Redux Toolkit (heavier), Context only (re-render churn on a Pi) |
| API types | `openapi-typescript` (types only, generated from `openapi.yaml`) | Contract-first, zero runtime cost | orval / openapi-generator (heavier runtime clients) |
| Node toolchain | **Node.js 24 LTS** (Active LTS until 2026-10-20, then maintenance until 2028-04-30) or **Node 26 LTS**; npm + `package-lock.json` | Build-time only; the Pi serves static files, so Node is not needed at runtime on the Pi | pnpm (fine, but one less tool for the team) |
| Python toolchain | **uv** (`pyproject.toml` + `uv.lock`), optional extras `voice`, `tts`, `vision`, `pi` | ADR-016. Fast, cross-platform, reproducible; heavy ML deps are opt-in so Windows dev and CI stay light. | pip + pip-tools (slower, two files), Poetry |
| Lint / format / types | Backend: **ruff** (lint + format), **mypy --strict**. Frontend: **ESLint 9** (flat config, typescript-eslint, react-hooks, jsx-a11y), **Prettier**, `tsc --noEmit` | ADR-015 | flake8/black/isort (ruff replaces them) |
| Testing | pytest, pytest-asyncio, pytest-socket, time-machine, httpx; Vitest + React Testing Library + jsdom; **Playwright** (Chromium) for E2E; Schemathesis contract fuzzing (CI) | ADR-015 | Jest (slower with Vite), Cypress |
| CI/CD | GitHub Actions (owned by devops): ubuntu + windows matrix, plus `ubuntu-24.04-arm` for aarch64 | Matches the dev OS and the target CPU arch. No CD: the Pi pulls a tagged release via `scripts/update.sh` with human approval. | Self-hosted runner on the Pi (later, for hardware-in-loop) |
| Hosting | On-device only (systemd units, journald) | Fixed | — |
| Auth | Admin PIN → server-side session cookie; loopback trust for kiosk touch actions | ADR-014 | OAuth/OIDC (overkill on a LAN appliance) |

**Scaffold pins (2026-12-10, resolved by `uv lock` / `npm install`; the lockfiles are authoritative):** FastAPI 0.166, Starlette 1.10, uvicorn 0.56, Pydantic 2.14, pydantic-settings 2.16, SQLAlchemy 2.0.59, Alembic 1.20, APScheduler 3.11.3, httpx 0.29; ruff 0.17, mypy 2.4, pytest 9.2, pytest-asyncio 1.5, pytest-socket 0.8. Frontend: React 19.3, Vite 8.4, Tailwind CSS 4.3, Motion 15, Vitest 5.1, ESLint **9.39** (not 10: `eslint-plugin-react` and `eslint-plugin-jsx-a11y` do not support ESLint 10 yet), TypeScript **5.9** (not 6/7: `typescript-eslint` supports < 6.1 and `openapi-typescript` needs ^5), Prettier 3.10, Playwright (QA, `tests/e2e`). Dev PC: Node 26 LTS, uv 0.13, Python 3.13 (Microsoft Store build). `time-machine` was dropped (ADR-028 D10).

---

## 4. Domain model and data

### 4.1 Modules (bounded contexts inside the monolith)
`backend/services/` follows REQ §10 exactly: `voice, intent, reminders, photos, google_photos, media, quiz, night, llm, tts, gpio`. The cross-cutting pieces (event bus, mode manager, arbiter, speech queue facade, capability registry) live in `backend/app/`. Rules:
- A service owns its tables (see 4.3) and is the only writer to them. Other services read through the owner's service interface, not through its tables.
- Services communicate through the **in-process event bus** (typed Pydantic events) or a narrow interface call. Services never touch the WS hub directly.
- Routers are thin: validate the request, call a service, map the result. No business logic in routers.

### 4.2 ERD (REQ §6, verbatim columns)
```mermaid
erDiagram
  family_members ||--o{ reminders : "member_id"
  family_members ||--o{ quiz_schedules : "member_id"
  family_members ||--o{ quiz_scores : "member_id"
  quiz_questions ||--o{ quiz_scores : "question_id"
  google_accounts ||--o{ selected_albums : "google_account_id"
  selected_albums |o..o{ photos : "album_id (soft ref)"

  family_members {
    INTEGER id PK
    TEXT name
    TEXT photo_path
    TEXT preferred_language "en|ta|te"
    REAL voice_speed "Piper length_scale multiplier"
    TEXT birthday "ISO date"
    TEXT tone "personality key in personalities.yaml"
  }
  reminders {
    INTEGER id PK
    INTEGER member_id FK
    TEXT title
    TEXT due_at "ISO-8601 UTC, next occurrence"
    TEXT repeat_rule "once|daily|weekdays|weekly|custom:RRULE-body"
    TEXT priority "normal|high|critical"
    TEXT voice_message_path
    TEXT spoken_template
    INTEGER snooze_count
    TEXT snooze_until "ISO-8601 UTC"
    TEXT status "scheduled|active|snoozed|done|missed"
    TEXT created_by "kiosk|voice|admin"
    INTEGER night_mode_enabled "bool"
  }
  quiz_questions {
    INTEGER id PK
    TEXT language
    TEXT difficulty
    TEXT category
    TEXT question
    TEXT options "JSON array"
    TEXT answer
  }
  quiz_schedules {
    INTEGER id PK
    INTEGER member_id FK
    TEXT time "HH:MM local"
    TEXT categories "JSON array"
    INTEGER active "bool"
  }
  quiz_scores {
    INTEGER id PK
    INTEGER member_id FK
    INTEGER question_id FK
    INTEGER correct "bool"
    TEXT answered_at "ISO-8601 UTC"
  }
  media_items {
    INTEGER id PK
    TEXT type "video|music|playlist"
    TEXT title
    TEXT source "local|youtube|spotify|ytmusic"
    TEXT ref
    TEXT category
    TEXT language
    INTEGER approved "bool"
  }
  photos {
    INTEGER id PK
    TEXT source "local|usb|upload|google"
    TEXT album_id
    TEXT local_path
    TEXT thumb_path
    TEXT blur_path
    INTEGER width
    INTEGER height
    TEXT orientation "portrait|landscape|square"
    TEXT taken_at
    TEXT people "JSON array"
    TEXT caption
    TEXT face_focus_json
    TEXT status "pending|ready|rejected|error"
    INTEGER hidden "bool"
  }
  google_accounts {
    INTEGER id PK
    TEXT email
    BLOB token_encrypted
    BLOB refresh_token_encrypted
    TEXT last_synced_at
  }
  selected_albums {
    INTEGER id PK
    INTEGER google_account_id FK
    TEXT google_album_id
    TEXT title
    REAL weight
    INTEGER active "bool"
  }
  night_settings {
    INTEGER enabled "single row"
    TEXT start_time
    TEXT end_time
    REAL photo_brightness
    TEXT clock_color
    INTEGER dnd_enabled
    INTEGER default_snooze_minutes
    INTEGER max_snooze_count
  }
  settings {
    TEXT key PK
    TEXT value "JSON-encoded"
  }
  llm_usage {
    TEXT date PK "YYYY-MM-DD local"
    TEXT provider PK
    INTEGER requests
    INTEGER tokens
  }
```

### 4.3 Physical schema rules (ADR-003)
- **Columns are exactly REQ §6 plus the extensions the human approved under Q4 (X3, X5, X6, X8, X9; ADR-027).** Revision 0001 is REQ §6 verbatim; revision 0002 adds the approved extensions. Apart from those, the architecture adds only constraints and indexes on existing columns, which do not change the data model:
  - Primary keys: `id` where REQ lists it; `settings.key`; composite `(date, provider)` on `llm_usage`. `night_settings` has no `id` in REQ, so it is a **single-row table** with no declared PK. It is accessed through SQLAlchemy Core (not ORM), and the repository enforces exactly one row.
  - Foreign keys (`ON DELETE CASCADE`): `reminders.member_id`, `quiz_schedules.member_id`, `quiz_scores.member_id`, `selected_albums.google_account_id`. `quiz_scores.question_id` is `ON DELETE RESTRICT` so score history is never orphaned: a question that already has scores is retired (its id is added to `settings["quiz.retired_question_ids"]`, which the picker excludes), not deleted.
  - `photos.album_id` is a **soft reference** (TEXT, no FK) because local-folder photos use a folder key and Google photos use `selected_albums.id`.
  - CHECK constraints on enumerations (`priority`, `status`, `preferred_language`, `orientation`, `photos.status`).
  - Indexes: `reminders(status, due_at)`, `reminders(member_id)`, `photos(status, hidden)`, `photos(album_id)`, `photos(taken_at)`, `quiz_scores(member_id, answered_at)`, `quiz_schedules(active, time)`, `media_items(type, category, approved)`, `selected_albums(google_account_id)`.
- **Types and encodings.** Timestamps are ISO-8601 strings in **UTC** (`...Z`). Wall-clock values (`quiz_schedules.time`, `night_settings.start_time/end_time`, `birthday`) are local, interpreted in the configured IANA time zone (`settings: timezone`, default from the OS, fallback `Asia/Kolkata`; `tzdata` is bundled for Windows). JSON-valued columns (`options`, `people`, `categories`, `face_focus_json`, `settings.value`) are TEXT holding JSON, validated by Pydantic on read and write. Booleans are INTEGER 0/1.
- **`repeat_rule` grammar**: `once` · `daily` · `weekdays` · `weekly` (same weekday as `due_at`) · `custom:<RFC 5545 RRULE body>` (e.g. `custom:FREQ=WEEKLY;BYDAY=MO,TH`; subset FREQ=DAILY/WEEKLY/MONTHLY, INTERVAL, BYDAY, COUNT/UNTIL), parsed with `python-dateutil`. CHECK: `repeat_rule IN ('once','daily','weekdays','weekly') OR repeat_rule LIKE 'custom:%'`, so values such as `monthly` are rejected (US-002). The row's `due_at` always holds the **next** occurrence. On Done, a repeating reminder rolls `due_at` forward and returns to `scheduled`.
- **Gated tables** (`google_accounts`, `selected_albums`) are created in P1 because FR-002 requires all tables. Creating an empty table is not building an integration; no code writes to them until C1 is approved.

### 4.4 Data ownership
| Table(s) | Owning service (sole writer) | Readers |
|---|---|---|
| `family_members` | `services/reminders` (member registry sub-module `members`) | all |
| `reminders` | `services/reminders` | night, intent, quiz (birthday), photos (overlay) |
| `quiz_questions`, `quiz_schedules`, `quiz_scores` | `services/quiz` | admin routers |
| `media_items` | `services/media` | intent (playlist names) |
| `photos` | `services/photos` (and `services/google_photos` through the photos service API) | night |
| `google_accounts`, `selected_albums` | `services/google_photos` (gated) | photos |
| `night_settings` | `services/night` | reminders (DND, snooze defaults) |
| `settings` | `backend/config` (settings store) | all, via the effective-config object |
| `llm_usage` | `services/llm` (quota ledger) | admin |

### 4.5 Migrations strategy
- Alembic scripts live in `backend/db/migrations/` (config `backend/db/alembic.ini`; files `r<rev>_<slug>.py`). Revision 0001 creates the full REQ §6 schema; revision 0002 adds the approved extensions X3, X5, X6, X8, X9 (ADR-027). Every migration has a working `downgrade()` (reversible), uses batch mode for SQLite ALTERs, and is tested up → down → up on an empty DB and on a seeded DB in the backend test suite.
- A test asserts that the ORM metadata and the migrated schema have no drift (Alembic `compare_metadata`).
- Migrations run in `scripts/install.sh` / `scripts/update.sh` **after an automatic DB backup** (when a DB already exists). They do **not** run as an `ExecStartPre` of `backend.service` (amended 2026-12-13, P1 review: a boot-time migration would run without a backup and add to boot time, NFR-01); the code only changes through install/update. The app itself never auto-creates tables.
- Revision 0001 also inserts the single `night_settings` row with the PRD defaults (enabled, 22:00, 06:00, photo_brightness 0.20, amber clock, DND on, snooze 10 min, max 3), because that table is a required singleton (US-002). Other seed data (elder-friendly reminder templates, a starter question bank) is loaded by an idempotent seed command (`python -m backend.db.seed`), not by migrations; the seed also inserts the `night_settings` defaults if, and only if, the table is empty (ADR-028 D6). `photo_brightness` is a REAL fraction 0.0–1.0 (0.20 = 20 %); the product range 0.10–0.25 is enforced by the settings schema.
- Durability check: WAL + `synchronous=FULL` satisfies the US-002 SIGKILL scenario (a committed row survives a killed process and a power cut).

### 4.6 Retention and backups
| Data | Retention |
|---|---|
| Mic audio | **Never written to disk.** In-memory ring buffer, cleared after each utterance (NFR-09). |
| Transcripts | Not persisted; never sent to admin clients. Logged only at DEBUG with `FC_LOG_CONTENT=1`, which is refused in prod (SEC-22). |
| Recorded reminder voice messages | Kept until the reminder is deleted (deliberate adult save, PRD NFR-09 exception); ≤ 60 s / 2 MB, 0600. |
| TTS cache (synthesised speech, not recordings) | Template and reminder phrases only (never LLM answers or transcripts), files 0600, LRU 200 MB, purged when the reminder or member is deleted, excluded from backups (SEC-36). **Pending human decision H-SEC-5 (= H-9)**; recommended yes; the in-memory alternative is in ADR-007. |
| `quiz_scores` | Kept (small). Leaderboard and streaks are derived by query. |
| `llm_usage` | 13 months, then pruned by a nightly job. |
| Logs | journald with a size cap set by devops (`SystemMaxUse`). |
| Backups | Nightly `VACUUM INTO` snapshot + `config/` + effective settings export, rotated (7 daily, 4 weekly), copied to USB or another PC (SSH with a restricted key) by `scripts/backup.sh` (systemd timer, devops). Files 0600; `.env` never included; **encrypted by default on USB with an adult-held passphrase (pending H-SEC-6)**; restore is validated (integrity, schema, settings, paths; the PIN is not restored unless opted in) (ADR-026, SEC-34). |

### 4.7 Schema extensions (human decision Q4, 2026-12-10)
**Approved: X3, X5, X6, X8, X9** → revision 0002, column types and defaults in **ADR-027**. **Declined: X1, X2, X4, X7, X10, X11, X12** → their data stays in the interim location below (PRD A-14), and the US-002 schema test fails if any of them exists.

| # | Need (REQ ref) | Minimal additive change | Interim location if not approved |
|---|---|---|---|
| X1 | Per-person quiz difficulty (§5.8) | `family_members.quiz_difficulty TEXT` | `settings["member.<id>.quiz_difficulty"]` |
| X2 | Anniversary (§5.8) | `family_members.anniversary TEXT` | `settings["member.<id>.anniversary"]` |
| X3 | Name aliases across scripts / nicknames for voice ("Amma", "அம்மா", "అమ్మ") (§5.5, §7) | `family_members.aliases TEXT` (JSON array) | `settings["member.<id>.aliases"]` |
| X4 | Per-person music preferences and birthday song (§5.10, §5.8) | `family_members.music_prefs TEXT` (JSON) | `settings["member.<id>.music_prefs"]` |
| X5 | Per-reminder pre-alert minutes and repeat count/interval (§5.5) | `reminders.pre_alert_minutes INTEGER`, `reminders.max_repeats INTEGER`, `reminders.repeat_interval_minutes INTEGER` | Global defaults in `settings` (PRD A-03); not per reminder |
| X6 | Per-folder photo weights and categories (§5.2) | new table `photo_folders(id, path, category, weight, active)` | `config/settings.yaml: photos.folders[]` |
| X7 | Festival calendar (§5.2, PRD A-06) | new table `festivals(id, name, date, folder, region)` | `config/festivals.yaml` (new config file) |
| X8 | "Recent uploads boosted" needs an import time (§5.2) | `photos.imported_at TEXT` | File mtime of `local_path` |
| X9 | LLM-generated questions "reviewed/cached" before use (§5.8) | `quiz_questions.source TEXT`, `quiz_questions.reviewed INTEGER` | Generated questions are held in `settings["quiz.pending_review"]` (JSON) and inserted into `quiz_questions` only after review |
| X10 | Reminder history (done/missed log for admin review) | new table `reminder_events(id, reminder_id, event, at)` | No history; only current `status` |
| X11 | Singleton safety for `night_settings` | `night_settings.id INTEGER PK CHECK (id = 1)` | Repository-enforced single row |
| X12 | Audit `created_at`/`updated_at` columns | on mutable tables | none |

Decision recorded in `docs/approvals.md` (2026-12-10): X3, X5, X6, X8, X9 approved; the rest declined.

---

## 5. API design (conventions; the contract itself is T4)
Contract: `docs/architecture/api/openapi.yaml` (OpenAPI 3.1, written in T4, security fixes in T6 (0.2.0) and pre-freeze cleanup in T6.1 (0.2.1), frozen after approval). Conventions it follows:
- **Base path** `/api/v1`. Breaking changes go to `/api/v2` and need an ADR. The SPA is served at `/`, cached photo/derivative files at `/media/...` (ID-based lookup only; never a client-supplied path; URLs carry a content hash `h`; auth per ADR-020).
- **Request trust** (ADR-017): Host allow-list (400), constant Origin allow-list on state-changing requests and WS upgrades (403), **JSON-only bodies** (415), JSON bodies ≤ 64 KB (413), no CORS headers, peer identity from the socket only.
- **Resources**: plural nouns, kebab-case paths, snake_case JSON (matches DB columns). Examples: `/api/v1/members`, `/api/v1/reminders/{id}/snooze`, `/api/v1/reminders/{id}/done`, `/api/v1/mode`, `/api/v1/capabilities`, `/api/v1/health`.
- **Actions** that are not CRUD are POST sub-resources (`/snooze`, `/done`, `/dismiss`, `/next`). Acknowledgement actions are **idempotent**: Done on an already-done reminder returns 200 with the current state. Snooze includes a client `request_id`; repeats within 60 s are de-duplicated, so a double button press never snoozes twice.
- **Pagination**: `limit` (default 50, **max 200**) + `offset`, with `total` in the response. No unbounded list endpoints. Family-scale data does not justify cursors.
- **Filtering**: explicit query params (`status`, `member_id`, `from`, `to`), never free-form query strings.
- **Errors**: RFC 9457 `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, plus `code` (stable machine code, e.g. `reminder.snooze_limit_reached`, `llm.quota_exhausted`, `integration.not_enabled`) and `errors[]` for field validation. The UI maps `code` to localised text.
- **Auth: default deny** (ADR-014, ADR-017): schemes `kioskClient`, `adminSession`, `mediaSameOrigin` (`/media` only), `uploadToken` (P11, pending H-SEC-2), plus the internal token on `/internal/voice`. Every operation declares a non-empty `security` **or** the explicit marker `x-auth: public` (only `GET /health`, `GET`/`POST /admin/session`, `POST /uploads/session`). A route without a declared scheme fails app startup and the route inventory test. `/api/v1/admin/*` is `adminSession` except the public session endpoints and the kiosk-only first-run `POST /admin/pin/initial`. Sensitive operations are marked `x-step-up` (ADR-021).
- **Per-caller DTOs** (SEC-19): kiosk and admin get separate input schemas where their rights differ (e.g. `KioskReminderCreate` vs `AdminReminderCreate`, ADR-023). No request schema carries a filesystem path (SEC-16).
- **Health**: `GET /api/v1/health` (`x-auth: public`, no secrets). Non-loopback callers without an admin session get only `{status}` (SEC-37). Loopback and admin callers get `status` (ok/degraded), `version`, `db` (ok/error), `hardware_profile` (mock/pi), `subsystems{buttons, audio_out, mic, pir, light, display, voice, ollama: ok|degraded|absent}` and `integrations{google_photos … claude: disabled|enabled}` (US-001, US-009, US-010). It answers 200 while degraded, so a missing optional device or a stopped Ollama never makes systemd or the kiosk think the backend is down.
- **Kiosk when the backend is down** (US-003, US-008): `kiosk.sh` waits for `/api/v1/health` (up to 60 s) before opening Chromium. Once loaded, the SPA keeps running if the backend restarts and shows a full-screen "Starting..." clock state until the WS snapshot arrives.
- **Capabilities**: `GET /api/v1/capabilities` returns which modes/features/integrations are available (delivered phase × approved × enabled × hardware present). The UI hides anything absent (FR-008, idea.md #5).
- **WebSocket**: `/ws` (kiosk + admin) and `/internal/voice` (voice process). Envelope and event catalogue in §6.2. T4 documents the event payload schemas as `components.schemas.Ws*` in the same `openapi.yaml`, so frontend types are generated from one file.
- **Dev-only** simulator endpoints `/api/v1/dev/sim/*` (press button, PIR, light level, typed utterance, fake time, media playing) are marked `x-dev-only` and are mounted **only** when `FC_ENV=dev` and the hardware profile is `mock` and the bind is loopback and not under systemd; even then they require `kioskClient` + JSON. In production they return 404, as do `/docs`, `/redoc` and `/openapi.json` (SEC-20, SEC-21).

---

## 6. Cross-cutting concerns

### 6.1 Mode state machine (ADR-006)
Owned by `ModeManager` in the backend (single source of truth). The UI only renders `state.mode` and requests changes through REST or intents.

```mermaid
stateDiagram-v2
  direction LR
  state "Idle base" as base {
    PhotoFrame --> Night: night window starts and idle
    Night --> PhotoFrame: morning time (gradual brighten)
  }
  base --> Music: MODE btn / "music on"
  base --> Video: MODE btn / "videos on"
  base --> Quiz: schedule / "ask Ravi a question"
  base --> Admin: touch + PIN
  Music --> Video: MODE btn
  Video --> Ask: MODE btn
  Music --> base: inactivity / Home / "music off"
  Video --> base: inactivity / Home / "videos off"
  Quiz --> base: answered / inactivity
  Admin --> base: exit / inactivity
  state "Transient (push/pop)" as tr {
    Ask
    ReminderAlert
  }
  base --> Ask: wake word / Ask btn
  Ask --> base: answer done / Stop / timeout (pop)
  base --> ReminderAlert: reminder due (pre-empts any mode)
  ReminderAlert --> base: done / snooze / missed (pop to previous)
```
Rules:
1. **Base mode** = `Night` if inside the night window, else `PhotoFrame`. Auto-return (FR-011) always goes to the current base mode.
2. **Replace modes**: Music, Video, Quiz, Admin. Entering one replaces the current non-transient mode.
3. **Transient modes**: Ask and ReminderAlert are pushed on a small return stack (max depth 3) and popped when finished, so the user returns to what they were doing (e.g. a video). Media is paused or ducked while a transient mode is on top.
4. **ReminderAlert pre-empts everything** and is exempt from the inactivity timeout. Several active alerts are shown as a queue on one ReminderAlert screen, most urgent first. When the last alert resolves, the device pops to the remembered mode, or to the base mode if that mode's inactivity timer expired meanwhile (US-005).
5. **MODE button** cycles Photo → Music → Video → Ask, skipping modes whose capability is absent (FR-012). It is ignored while a ReminderAlert is shown (the SNOOZE/DONE button acts instead).
6. **Inactivity timer** (default 30 min, `modes.inactivity_timeout_minutes`): reset by any user activity: a physical or mock button, a `ui.activity` frame (touch on the kiosk), a voice command, or a **state-changing** kiosk REST call (POST/PUT/PATCH/DELETE). GET requests are reads/polling, not activity (ADR-028 D12). It is **suspended while video/music is actively playing** (paused/ended does not count; PRD A-19). The kiosk reports this with WS `ui.media`; P1 has a dev hook `PUT /api/v1/dev/sim/media-playing`.
6a. **Scheduled quiz** (PRD A-20): it never interrupts video, music, ask, admin, quiz or reminder_alert. It is asked within 5 s of returning to `photo_frame` if that happens within 15 min of the schedule; otherwise it is skipped for the day (log reason `busy`). In night/DND it is skipped (reason `night`) with no sound or screen change. A skip writes no `quiz_scores` row.
7. **Night entry** never interrupts an active replace mode; it changes the base, so the next auto-return lands in Night.
8. Mode ids on the wire are snake_case: `photo_frame, night, video, music, ask, reminder_alert, quiz, admin` (US-005). Each transition is published as `mode.changed {mode, previous, reason, stack}` within 100 ms. An unknown mode id returns `422` listing the allowed ids; a known but disallowed transition returns `409 mode.transition_not_allowed`. The timeout expiring in a base mode publishes nothing (US-006).
9. **Admin on the kiosk** (PRD A-21) is a mode entered by a 3 s long-press on the settings control (not in the MODE cycle). It shows a large on-screen PIN pad. Inactivity timeout → `photo_frame` and the kiosk admin session ends. A reminder alert pre-empts it; after acknowledgement the device goes to `photo_frame` (reason `admin_session_ended`) and the kiosk admin session ends. Admin from a phone (P11) is a separate LAN session that **never** changes the kiosk mode or emits `mode.changed`. Entering Admin mode never creates an admin session; it only shows the PIN pad (SEC-02). The PIN lockout is shared between kiosk and phone and escalates 5 → 15 → 60 min (PRD A-24, ADR-021). Admin PIN and kiosk admin session are delivered in P3 (US-094).

### 6.2 Realtime event bus (ADR-005)
**Envelope** (identical on `/ws` and `/internal/voice`):
```json
{ "v": 1, "type": "reminder.alert", "id": "01JF...ULID", "seq": 1042, "boot_id": "b7e1...",
  "ts": "2026-12-09T06:30:00.012Z", "correlation_id": "rem-17-occ-20261209T0630", "payload": { } }
```
- `seq` increases per server boot; `boot_id` changes on restart. Delivery is **at-most-once with snapshot recovery**: on every (re)connect, the server's first message is `state.snapshot`. If the client sees a `seq` gap or a new `boot_id`, it discards local state and applies the snapshot. There is no replay buffer to keep the server simple and stateless per client.
- Heartbeat: server `ping` every 20 s; the client treats 45 s of silence as a dead socket. On close it reconnects with backoff 250 ms → **2 s cap** (± 20 % jitter), so it is back within 5 s of the backend becoming healthy (US-004). Local publish → client receipt target ≤ 200 ms (US-004; in practice a few ms on loopback).
- Malformed client frames (non-JSON, unknown type, schema violation) are dropped with a WARNING log; the connection and other clients are unaffected (US-004).
- **Client → server over `/ws`** is limited to `hello {client: kiosk|admin}`, `pong`, and `ui.activity` (throttled to 1 per 10 s). **All commands use REST**, so they are validated, authorised and contract-tested in one place.

**Event catalogue (server → client)**. Topic = prefix before the dot. Admin clients receive a filtered subset (no transient voice text).
| Type | Payload (summary) | Phase |
|---|---|---|
| `state.snapshot` | mode, stack, base, night{active,brightness}, dnd, mic{available,capturing,muted}, active_alerts[], voice_state, capabilities, server_time, timezone, settings_version | P1 |
| `mode.changed` | mode, previous, reason, stack | P1 |
| `settings.changed` / `capabilities.changed` | changed keys / capabilities | P1 |
| `system.notice` | level, code, params (localised in UI) | P1 |
| `photo.command` | action: next/prev/pause/resume/show{album/category} | P2/P5 |
| `photo.playlist.changed` | reason (new import, hide, date rule) | P2 |
| `reminder.prealert` / `reminder.alert` | reminder_id, member{id,name,photo}, title, priority, attempt, max_attempts, text, lang | P3 |
| `reminder.updated` | reminder (status, due_at, snooze_until, snooze_count) | P3 |
| `speech.started` / `speech.ended` | utterance_id, kind, priority, interrupted | P3 |
| `night.state` | active, brightness, phase (dimming/brightening) | P4 |
| `display.state` | on/off (screen-off + PIR wake) | P4 |
| `mic.state` | available, capturing, muted | P5 |
| `voice.state` | state: idle/listening/heard/thinking/speaking, text?, lang? | P5 |
| `assistant.answer` | interaction_id, delta, done, lang, provider | P6 |
| `quiz.question` / `quiz.result` | member, question, options / correct, streak, reaction | P7 |
| `media.command` / `media.state` | play/pause/next/volume / now playing | P8/P9 |
| `button.pressed` | button (snooze_done/mode/mute/ask), press (short/long), ts — identical for GPIO and mock (US-009) | P1 (mock) / P3 (GPIO) |
| `health.changed` | subsystem (db/buttons/audio/voice/ollama), status (ok/degraded/absent) | P1 |

**Inside the backend** the same event types flow through an in-process async pub/sub (`app/events.py`). The WS hub is just one subscriber; the voice bridge is another. This keeps services decoupled and testable without sockets.

### 6.3 Reminder engine and timing (ADR-004)
```mermaid
sequenceDiagram
  participant S as APScheduler (memory)
  participant R as Reminder engine
  participant DB as SQLite
  participant M as ModeManager
  participant Q as Speech queue
  participant UI as Kiosk UI (WS)
  Note over R: T-120s: pre-render TTS for the occurrence (cache warm)
  S->>R: fire(reminder_id, occurrence)
  R->>DB: UPDATE status='active' WHERE id=? AND status IN ('scheduled','snoozed') AND due/snooze matches (compare-and-set)
  R->>M: push ReminderAlert; wake display
  R-->>UI: reminder.alert (< 1 s after due)
  R->>Q: enqueue(P0 critical | P1 reminder, cached audio)
  Q-->>UI: speech.started / speech.ended
  alt Done / Snooze (touch, GPIO, voice)
    UI->>R: POST /reminders/{id}/done|snooze
    R->>DB: status / snooze_until / snooze_count / roll due_at
    R->>S: (re)arm next job
  else no ack after interval
    S->>R: repeat attempt (n < N) / mark missed
  end
```
- **Source of truth is the DB.** The scheduler holds only in-memory jobs for the *next* occurrence of each active reminder. On startup, and on any reminder change, the engine reconciles DB → jobs. No pickled job store, so there is no second copy of the truth to drift.
- **Boot reconciliation** (PRD A-05, NFR-06): overdue `scheduled`/`snoozed` reminders fire immediately if overdue by less than `reminders.missed_grace_minutes` (default 30); otherwise they become `missed` and are shown.
- **Exactly-once firing**: the compare-and-set `UPDATE` means a reminder fires once even if reconciliation and the scheduler race.
- **Latency budget** (NFR-02, < 1 s): the scheduler wakes on time (asyncio timer); the DB write is a single-row update in WAL (ms); the WS publish is in-memory. The event loop is never blocked: Piper, Pillow and OpenCV run in worker threads, and STT runs in the other process. A latency histogram (due → `reminder.alert` sent) is logged per dispatch.
- **Clock sanity**: the backend persists a wall-clock heartbeat (`settings: system.last_seen_utc`) every minute. If the clock is earlier than that at boot (no RTC, no NTP yet), it raises `system.notice clock_unsynced` and re-reconciles when time jumps forward. The Pi 5 has an on-board RTC that needs only a coin cell; this is the recommended fix (R8).
- Repeats (`reminders.max_repeats`, default 3, every 2 min; PRD A-03) and snooze limits (`night_settings.max_snooze_count`) are enforced in the engine. The attempt counter is in memory; after a reboot, A-05 applies.

### 6.4 Speech queue and TTS (ADR-007)
- One `SpeechQueue` in the backend; a single consumer plays one utterance at a time (FR-069: never overlap).
- Priority classes: **P0** critical reminder → **P1** normal/high reminder → **P2** interactive reply (answers, command confirmations) → **P3** ambient (quiz prompts, greetings, jokes). FIFO within a class.
- **Pre-emption**: only P0 interrupts a playing lower-class utterance (stop within ≤ 1 s, NFR-17). The interrupted P1 is re-queued; interrupted P2/P3 are dropped. "Stop" stops the current utterance and clears queued P2/P3. It does not acknowledge a reminder; the reminder's repeat cycle continues.
- **Staleness**: P2 items expire after 15 s in the queue (a late answer is worse than none).
- **DND / Night filter at enqueue**: in Night with DND on, only P0, and P1 reminders with `night_mode_enabled=1`, are spoken (PRD A-10). Everything else is shown silently.
- **Media ducking**: while speech plays, the UI receives `speech.started` and ducks/pauses media.
- **TTS cache**: key = SHA-256 of (engine, voice, speaker speed, normalised text). Reminder announcements are pre-rendered 2 minutes before due (or at creation if sooner), so alert audio starts from cache (PRD NFR-02 TTS ≤ 3 s). Piper voices load lazily and stay resident (they are small); this is excluded from the heavy-task lock (ADR-008).
- `voice_speed` maps to Piper `length_scale`; the elder profile uses the member's slower setting.
- Templates: `spoken_template` + `config/personalities.yaml` (per `tone`, per language, multiple variants, chosen at random without immediate repetition).

### 6.5 Heavy-model arbiter (ADR-008)
- `HeavyTaskArbiter` in the backend grants **one lease at a time** across processes. Kinds and priority: `stt` (interactive) > `llm` > `image` (face detection, thumbnail batches).
- When `stt` is requested during `llm`, the in-flight LLM stream is cancelled (the user has started a new question). `image` batches check for cancellation between items (cooperative).
- Leases have a TTL (stt 30 s, llm 60 s, image 10 s per item) and are revoked if the IPC connection drops, so a crashed holder cannot deadlock the device.
- **Not under the lock**: wake word (tiny, always on), Piper TTS, DB, scheduler. A reminder never waits for a model.
- Lazy loading: Whisper loads on first use and unloads after `voice.stt.idle_unload_minutes` (default 10 on 4 GB, never on 8 GB). Ollama `OLLAMA_KEEP_ALIVE` default 5m on 8 GB, 1m on 4 GB. YuNet loads only during a P10 batch.

### 6.6 AuthN / AuthZ (ADR-014, ADR-017, ADR-020, ADR-021, ADR-022)
**Every request first passes the request-trust middleware (ADR-017):** peer identity from the socket only (`--no-proxy-headers`); `Host` in the configured allow-list (else 400); for state-changing REST and every WS upgrade, `Origin` in the **configured constant** allowed-origin set, never derived from `Host` (else 403); JSON-only bodies (415); size limits (413). Then **default deny**: each route has exactly one declared scheme, and a route without one fails startup.

| Caller | Scheme | How identified | May do |
|---|---|---|---|
| Kiosk Chromium | `kioskClient` | REST: loopback peer **and** `X-FC-Client: kiosk` **and** the Host/Origin rules. The custom header forces a CORS preflight that is never granted; the Host allow-list defeats DNS rebinding, where the header alone would not. WebSocket: loopback peer + constant `Origin` + `?client=kiosk` (`api/websocket-events.md` §1). | Kiosk actions: snooze/done/dismiss, create a reminder with `KioskReminderCreate` (≤ `high`, no Night sounding, max 20 active; PRD A-22), hide photo, mode changes (`PUT /mode` is `kioskClient` only, so a phone admin session can never change the kiosk mode, A-21), typed question (PRD A-09). Never admin effects (SEC-07). |
| Kiosk `<img>`/`<video>` | `mediaSameOrigin` | `/media/*` only: loopback + Host allow-list + `Sec-Fetch-Site: same-origin`/`none` + content hash `h` (ADR-020) | Read media |
| Admin (kiosk Admin mode from P3, US-094, with each screen shipping in the phase that first needs it, A-26; phone over LAN from P11 once a PIN is set, A-16) | `adminSession` | `POST /api/v1/admin/session` with a 6–8 digit PIN → server-side session (256-bit id, cookie `fc_admin`, HttpOnly, SameSite=Strict, IP-bound, 30 min idle / 12 h absolute); state-changing requests also send `X-FC-Client: admin`; step-up (PIN again, 5 min) for sensitive operations (`x-step-up`) | Everything under `/api/v1/admin/*` |
| voice.service | internal token | Loopback + `Authorization: Bearer $FC_INTERNAL_TOKEN` + no `Origin` on `/internal/voice` | IPC messages only; resulting intents are kiosk-level (SEC-07) |
| Phone upload page (P11) | `uploadToken` (**pending H-SEC-2**, recommended) | One-time 6-digit kiosk code → 15-min upload-only cookie `fc_upload`; 5 wrong codes → that address blocked 5 min. Option B: `x-auth: public` (PRD A-18). | Upload JPEG/PNG/WebP photos only (A-25); they land in `pending` (size/type/rate/quota/free-space limits). Approval needs the admin session. |
| Anyone else on the LAN (once LAN binding is on) | `public` | — | `GET /api/v1/health` (`{status}` only) and the PIN prompt (`GET`/`POST /admin/session`). Every other request returns 401. |

**Binding** (US-011, A-16, ADR-018): the backend binds to the literal `127.0.0.1` by default and refuses `0.0.0.0`, `::` and non-private addresses. LAN binding (`FC_BIND_HOST`) is honoured only from P11 **and** only once an admin PIN exists **and** only to a specific private address; otherwise the backend logs a warning and stays on loopback. nftables drops everything else, IPv6 included.

**PIN** (ADR-021, PRD A-24): `^\d{6,8}$`, trivial PINs rejected; stored as Argon2id over `HMAC-SHA256(pepper, PIN)` with the pepper derived from `FC_SECRET_KEY`; `admin.pin_*` keys reserved (never editable, returned or logged). First-run setup `POST /admin/pin/initial` is kiosk-only and works only while no PIN exists; `PUT /admin/pin` needs the session plus `current_pin`, and a change invalidates all sessions. Lockout shared by kiosk and phone: 5 failures → 5 min, then 15, then 60 (cap), plus 30 attempts per hour; wrong `current_pin` and step-up PINs count; "N failed attempts since last login" on admin home; the local `reset-pin` CLI always works. LAN transport: HTTPS with a device certificate (**pending H-SEC-1**, recommended) or cleartext with compensations.

There are no per-object permissions: it is one household. Object-level checks are "is this ID real" (404), state rules (409) and the reminder ownership rules of ADR-023 (409 `reminder.protected`).

### 6.7 Validation and error handling
- Validate at every boundary: Pydantic v2 models for REST bodies/params, WS client messages, IPC messages, YAML config and JSON columns. Unknown fields are rejected (`extra="forbid"`) on input. Separate DTOs per caller type; `yaml.safe_load` only; no `eval`/`exec`/`pickle`/`shell=True`/string-built SQL (SEC-19, ruff `S`).
- Errors: domain exceptions (`DomainError(code, status, params)`) map to RFC 9457 in one exception handler. Unexpected exceptions → 500 with a correlation id and **no** stack trace, SQL or filesystem path in the response (SEC-22).
- Degradation instead of failure: Ollama down → localised "I can't answer that right now" (local template); quota exhausted → localised quota message (FR-170); integration not enabled → feature hidden (capabilities), API `409 integration.not_enabled`.
- Media/file inputs (ADR-022): JPEG/PNG/WebP only by magic bytes (HEIC rejected with guidance, PRD A-25); every image from every source (folders P2, USB/upload P11, Google P10) is decoded in a **separate short-lived worker process** with no secrets, no network, rlimits (≈ 768 MB, 20 s) and a timeout; `MAX_IMAGE_PIXELS` 50 MP with bomb warnings as errors; first frame only; sides ≤ 12 000 px; every derivative re-encoded with EXIF/XMP/GPS stripped (SEC-15, Gate-P2). Files get server-generated names; scans skip symlinks, hidden files, FIFOs and devices, depth ≤ 8; every path is checked with `resolve()` + `is_relative_to(root)` (SEC-16).

### 6.8 Logging, metrics, tracing
- Python `logging` with a JSON formatter to stdout → journald (`SyslogIdentifier=fc-backend` / `fc-voice`). Default level INFO. The JSON formatter also prevents log injection.
- **Log hygiene (SEC-22, P1-B):** never at any level: PIN, session ids, tokens, `.env` values. Never at INFO or above: transcripts, prompts, LLM answers, reminder titles or spoken text, member names together with medication (use ids). Content at DEBUG only with `FC_LOG_CONTENT=1`, which is refused when `FC_ENV=prod`. A secret-log canary test guards this (US-011).
- **Audit events at INFO:** admin login success/failure (with source IP), lockouts (WARNING), settings changes (key only), integration enable/disable, backup/restore, upload approvals, reminder acknowledgements (id, action, source; never the title; ADR-023).
- Correlation: each HTTP request gets `X-Request-ID`; each voice interaction gets an `interaction_id` that flows wake → STT → intent → LLM → TTS; each reminder occurrence gets `rem-<id>-occ-<due>`. The id is in every log line and in the WS envelope `correlation_id`.
- Metrics (no Prometheus on a home device): in-process counters and latency summaries exposed at `GET /api/v1/admin/diagnostics` (reminder dispatch latency p50/p95/max, voice-command-to-UI latency, LLM latency, quota usage, process uptime, memory). The QA perf scripts read these plus journald timestamps.
- systemd `WatchdogSec=30` with `sdnotify` pings from a health loop that also checks that the event loop is responsive and the scheduler is alive.

### 6.9 Intent router (REQ §7, FR-092, FR-160)
- Runs in the backend (so typed questions and voice share one path). Pipeline: Unicode NFC normalise → lowercase (Latin) → strip punctuation → per-language rules from `config/intents.yaml` (regex with named slots first, then RapidFuzz `token_set_ratio` against phrase lists, threshold per intent, default 85) → slot parsing (member names + aliases, numbers/minutes in EN/TA/TE words and digits, times "8 AM"/"காலை 8 மணி"/"ఉదయం 8 గంటలకు", playlist names from `media_items`).
- Match → local handler (no LLM, no network). No match → LLM gateway (P6). Before P6, an unmatched utterance gets a local "I didn't understand" reply.
- Every fixed command in REQ §7 has a test case per language in the offline suite (NFR-08).

### 6.10 LLM gateway and quotas (ADR-010)
- `LLMProvider` protocol: `stream_chat(messages, max_tokens, lang, profile) -> AsyncIterator[str]`. `OllamaProvider` (httpx to `FC_OLLAMA_URL`, validated at startup to be a loopback address, else startup fails). `ClaudeProvider` **does not exist in the codebase** until C8 is approved.
- Policy (`llm.policy` in settings): order `[ollama]` by default; Claude only if approved, enabled, and the trigger matches (Gemma error/timeout, low confidence, explicit request).
- **Hard quota**: before each call, inside one `BEGIN IMMEDIATE` transaction, the gateway reads today's row and the month's sum from `llm_usage`, refuses if `requests >= daily_limit` or `month_requests >= monthly_limit` or `month_tokens >= monthly_token_limit`, else increments `requests`. Tokens are added after the call. Overshoot is bounded by `max_tokens` per call (default 256). Enabling a cloud provider with any cap unset or 0 is a config validation error. Ollama usage is recorded too (no cap by default).
- Prompts: profile-based system prompts (`child_safe` default, `adult`, `elder`) in `config/personalities.yaml`; "answer in <lang>, 1–3 sentences". **Profile rule (ADR-024, PRD A-23, Gate-P6):** `adult` only while an admin session or a PIN-confirmed adult selection is active, reverting to `child_safe` after the interaction or 5 min; `elder` = child-safe content + slow speech; everything else is `child_safe`. `child_safe`/`elder` questions are never sent to a cloud provider, even if C8 is approved.
- Safety (SEC-28/29, Gate-P6): LLM output is data only (never intents, tools, SQL, paths, URLs or HTML); untrusted context delimited and capped; `max_tokens` ≤ 256, 30 s timeout; a local EN/TA/TE output filter before TTS and display; ≤ 6 questions per minute, one in flight; red-team set per language at 100 %.
- Streaming: a sentence splitter (`.`, `?`, `!`, `।`, newline) sends the first complete sentence to the speech queue immediately (FR-097).

### 6.11 Cloud integrations: absent until approved (ADR-011)
- `backend/app/integrations.py` holds a registry of `IntegrationSpec(name, approval_id, adapter_factory, capabilities, egress_hosts)`. **In the baseline the registry holds only the eight metadata entries** (`google_photos, google_drive, youtube, spotify, youtube_music, weather, cloud_tts, claude`) with `adapter_factory=None`, reported as `disabled` in the health/status payload (US-010). No adapter code for C1–C8 exists until the human approves that item in `docs/approvals.md`. Setting an enable flag for an integration without an approved adapter logs `integration <name> not available` and keeps it disabled. After approval, an adapter is added behind its interface (`PhotoSourceAdapter`, `WeatherAdapter`, `TtsAdapter`, `LLMProvider`, `MusicAdapter`, `VideoEmbedPolicy`) and stays **disabled** until enabled in Admin.
- Egress guard, two layers: (1) all outbound HTTP goes through one `OutboundHttp` factory that allows only the `egress_hosts` of enabled integrations, plus loopback; any other host raises. (2) The kernel layer: systemd `IPAddressDeny=any` + `IPAddressAllow=localhost` on backend, voice and ollama, with `HF_HUB_OFFLINE=1` and explicit local model paths, so library-internal downloads fail closed (ADR-018, SEC-25/31). The kiosk CSP is `default-src 'self'`; `frame-src`/`script-src` additions for YouTube/Spotify are added only when those integrations are enabled, together with the iframe sandbox and the Chromium URL allow-list (ADR-019, SEC-27).
- Approval checklist (SEC-38): each integration needs a threat-model addendum, least-privilege scopes, PKCE + `state`, TLS verification, size caps, SSRF-safe downloads, a data-minimisation statement and a kill switch before its approval row is marked approved (ADR-011 amendment).
- Tests (pytest-socket) run with all non-loopback sockets blocked; the default build must pass the full suite that way (FR-008, NFR-08).

### 6.12 Hardware abstraction (ADR-012)
Ports (Python `Protocol`s in `backend/services/gpio/ports.py` and `backend/services/voice/ports.py`): `ButtonInput` (SNOOZE_DONE, MODE, MUTE, ASK; press/long-press events), `AudioOutput`, `AudioInput`, `PresenceSensor` (PIR), `LightSensor` (lux), `DisplayControl` (on/off, brightness if supported, rotation read-only). Adapters selected by `hardware.profile: pi|mock` (settings.yaml, env override `FC_HARDWARE__PROFILE`; an unknown value fails startup) at startup, per device, with auto-detection of absent optional devices (absent → capability off, no error):
| Port | Pi adapter | Mock adapter (Windows/CI) |
|---|---|---|
| Buttons, PIR | gpiozero + lgpio (debounce, long-press) | in-memory; driven by `/api/v1/dev/sim/*` and keyboard shortcuts in the dev UI |
| Light sensor | I2C (e.g. BH1750 via smbus2) | sim value |
| Speaker / mic | sounddevice (ALSA/PipeWire) | `null` sink, or real sounddevice on Windows if `FC_AUDIO=device` |
| Display | `wlr-randr` / `wlopm` (Wayland), fallback `vcgencmd`/CEC | log-only |
| Wake word / STT engines | openWakeWord, faster-whisper | `TypedUtteranceSource` (sim text → `voice.heard`) |
Pin numbers, debounce and long-press timings live in `config/settings.yaml: hardware.*`.

### 6.13 Configuration and secrets (ADR-009)
| Layer (low → high precedence) | Location | Holds | Edited by |
|---|---|---|---|
| 1 Code defaults | Pydantic settings models (`backend/config/`) | every key with a safe default | developers |
| 2 Device config | `config/settings.yaml` (+ `intents.yaml`, `personalities.yaml`) | behaviour defaults, hardware pins, phrase tables, templates | installer / adult (file) |
| 3 Runtime overrides | DB `settings` (admin-editable keys only) and `night_settings` | values changed in Admin | Admin UI |
| 4 Environment (highest) | `.env` (dev, mode 600) or `/etc/family-companion/{backend,voice}.env` on the Pi (`root:<svc>` 0640, SEC-101) / process env, prefix `FC_` | (a) deployment keys: `FC_ENV`, `FC_BIND_HOST`, `FC_PORT`, `FC_DATA_DIR`, `FC_LOG_LEVEL`, `FC_OLLAMA_URL`; (b) **secrets, which live only here**: `FC_SECRET_KEY` (Fernet), `FC_INTERNAL_TOKEN`, later approved provider keys; (c) ops/test overrides of any YAML key as `FC_<SECTION>__<KEY>` (e.g. `FC_MODES__INACTIVITY_TIMEOUT_MINUTES=1`, US-001) | installer / tests |
- Precedence is strictly 1 < 2 < 3 < 4. Layer 3 can only set keys marked `admin_editable` in the schema; it can never set a secret, a deployment key or a network binding. A key pinned by an env override is shown read-only in Admin ("set by environment"), so there is never a silent conflict.
- The effective non-secret config is logged once at startup; values of secret-typed fields (`SecretStr`) are never logged (US-001, US-011).
- The merged config is validated at startup (fail fast with a clear message). The YAML files hot-reload on change or on Admin save: a valid new file replaces the old one atomically; an invalid one is rejected, logged, and the last good version stays (`system.notice`).
- `night_settings` is created with its default row by migration 0001 and is then owned by the DB (Admin).
- Secrets never appear in logs, API responses, backups (except encrypted OAuth tokens), or the repo. `.env.example` documents every `FC_` variable.

### 6.14 Caching
TTS phrase cache (6.4); pre-generated photo derivatives per screen size (screen, thumb, blur; P10 adds landscape/portrait focus); photo playlist recomputed on change and at midnight (date rules); `/media/*` served with long `Cache-Control` + content hash in the URL. No HTTP response caching for API JSON. Rate limits: PIN attempts (escalating lockout, 6.6), upload codes (5 tries → 5 min per address), uploads (60 files/hour per IP, P11), LLM (6 per minute + quotas), WS clients (8), buttons (5 events/s).

### 6.15 i18n and accessibility
- UI strings in `frontend/src/i18n/{en,ta,te}.json` (react-i18next); spoken strings in `config/personalities.yaml` and `intents.yaml`. The UI language is a household setting; spoken language follows the member (reminders) or the detected question language (Ask).
- Fonts bundled locally: Noto Sans, Noto Sans Tamil, Noto Sans Telugu (no web fonts, offline, NFR-12).
- Elder mode (NFR-11): a theme token set (≥ 32 px body, ≥ 96 px clock/key numbers, ≥ 7:1 contrast, ≥ 80×80 px targets), big Snooze/Done always visible on alerts, every reminder action doable by the single SNOOZE/DONE button (short press = Snooze, long press ≥ 2 s = Done, per PRD A-15; configurable).
- Animations: Motion with `transform`/`opacity` only (GPU-friendly on the Pi); respect `prefers-reduced-motion`.

### 6.16 Security controls: traceability (threat model v0.1.1 → architecture)
Source: `docs/security/THREAT-MODEL.md` v1.1 §8 (controls), §8.1 (Phase 1 carry list), §9/§9.1/§9.2 (DF-01..DF-27). **Priority is copied exactly from the threat model**: **P1-B** = P1-Blocking (in the Phase 1 Definition of Done); **Gate-Pn** = must be done before phase *n* ships; **Should** = recommended. Where a control is split, both parts are shown. "Contract" means `api/openapi.yaml` 0.2.1 / `api/websocket-events.md` v0.2.1. PRD v0.4/v0.5 move the admin PIN and kiosk admin session to **P3 (US-094)**, and A-26 ships each kiosk Admin-mode screen in the phase that first needs it (phone access in P11), so Gate-P3 covers SEC-08, 09, 10, 11 (basics), 12 (admin part), 18 (reminder fields) and 36.

| SEC | Control (short) | Fixes | ADR | Architecture / contract | Priority | P1 stories (§8.1) / later |
|---|---|---|---|---|---|---|
| SEC-01 | Host allow-list + constant Origin allow-list on REST and WS; `/internal/voice` rejects `Origin` | DF-01 | ADR-017, ADR-005, ADR-002 | §2.2, §5, §6.6; contract info "Request trust rules", `x-websocket`, ws-events §1 | **P1-B** | US-001, US-004 |
| SEC-02 | Default-deny auth, `x-auth: public`, route inventory test; Admin mode ≠ session | DF-01, DF-19 | ADR-017, ADR-014 | §5, §6.1 rule 9, §6.6; every contract operation | **P1-B** | US-001, US-004, US-005; US-079 |
| SEC-03 | Peer identity from socket only; `--no-proxy-headers`; Vite on localhost | DF-11 | ADR-017, ADR-013 | §6.6, §9.2 | **P1-B** | US-001, US-011 |
| SEC-04 | Literal 127.0.0.1 bind; refuse `0.0.0.0`/`::`/public; LAN only P11 + PIN + specific private address | DF-06 | ADR-018, ADR-014 | §6.6, §9.1 | **P1-B** (default and refusal logic); **Gate-P11** (LAN path) | US-011; US-079 |
| SEC-05 | nftables default drop IPv4+IPv6; P11 LAN rule; no UPnP; SSH off (H-SEC-9) | DF-06 | ADR-018 | §9.1 | **P1-B** (base ruleset); **Gate-P11** (LAN rule) | US-007, US-011; US-079, US-092 |
| SEC-06 | Voice IPC token ≥ 256 bits, header only, constant time, one connection | §5.3 | ADR-002, ADR-018 | §2.2; ws-events §1, §6 | **P1-B** | US-007, US-011 |
| SEC-07 | Intent privilege ceiling (kiosk-level only), enforced in the service layer | DF-10 | ADR-023 | §6.6, §6.9; ws-events §6 | **P1-B** (rule in the contract and mode API); **Gate-P5** (intent tests) | US-005; US-042, US-045 |
| SEC-08 | Reminder safety rules (≤ high from kiosk/voice, no Night sounding, protected reminders, confirm critical Done, max 20, audit) + DTO split | DF-10, DF-21 | ADR-023 | §6.6; contract `KioskReminderCreate`/`AdminReminderCreate`, `AckRequest.confirm` | **Gate-P3** (a, b, d, e, f); **Gate-P5** (c, voice); DTO split already in the contract | US-028, US-030, US-045 |
| SEC-09 | PIN 6–8 digits, trivial rejected, peppered Argon2id, first-run kiosk-only, change needs current PIN, CLI reset, reserved `admin.pin_*` | DF-09, DF-20 | ADR-021, ADR-009 | §6.6; contract `Pin`, `/admin/pin/initial`, `/admin/pin` | **P1-B** (reserve `admin.pin_*`; `Pin` pattern in contract); **Gate-P3** (rest) | US-002, US-011; US-094, US-079 |
| SEC-10 | Escalating shared lockout 5 → 15 → 60 min, 30/h, failed-attempt notice | DF-09 | ADR-021 | §6.6; contract `/admin/session`, `AdminSessionStatus` | **Gate-P3** | US-094, US-079 |
| SEC-11 | Sessions (256-bit, regenerated, IP-bound, idle/absolute, end with kiosk Admin mode); step-up | AC-09 | ADR-021, ADR-005 | §6.6; contract `x-step-up`, `/admin/session/step-up` (P6), `adminBulkPhotoAction`, `x-step-up-keys` on `adminPatchSettings` | **Gate-P3** (session basics); **Gate-P11** (LAN and step-up) | US-006 (kiosk timeout, P1); US-094, US-079 |
| SEC-12 | CSRF: kiosk header + CORS deny + JSON-only (415); admin: SameSite + Origin + `X-FC-Client: admin` | DF-22 | ADR-017, ADR-021 | §5, §6.6; 415 on every body-carrying operation | **P1-B** (kiosk header, CORS deny, Content-Type); **Gate-P3** (admin) | US-001; US-094, US-079 |
| SEC-13 | LAN transport: HTTPS with device certificate (A) or accepted cleartext (B), **pending H-SEC-1** | DF-03 | ADR-021 | §6.6, §9.1 | **Gate-P11** | US-079, US-092 |
| SEC-14 | Phone upload: upload code (**pending H-SEC-2**), limits, quota, free-space floor, magic bytes JPEG/PNG/WebP | DF-04 | ADR-022 | §6.6, §6.7; contract `/upload-codes`, `/uploads/*` | **Gate-P11** | US-085, US-083 |
| SEC-15 | Isolated decode worker (`fc-decode` user, socket-activated, no disk or network access; DF-24), bomb limits, re-encode, strip EXIF/GPS | DF-04, DF-24 | ADR-022, ADR-018 | §2 diagram, §6.7 | **Gate-P2**; applies to P10, P11 | US-012, US-073, US-084, US-085, US-077 |
| SEC-16 | No client paths; resolve + `is_relative_to`; no symlinks/FIFOs; `/media` by id | §5.7 | ADR-022, ADR-020 | §5, §6.7 | **P1-B** (contract rule); **Gate-P2** (ingest) | US-001; US-012, US-021, US-032, US-067, US-069, US-084 |
| SEC-17 | USB import read-only, `nosuid,nodev,noexec`, caps, admin-triggered | AC-16 | ADR-022, ADR-012 | §6.7 | **Gate-P11** | US-084 |
| SEC-18 | Body ≤ 64 KB, `ws_max_size` 64 KB, `limit_concurrency`, keep-alive 5 s, ≤ 8 WS clients; field limits | DF-12 | ADR-017, ADR-005 | §5, §6.2; contract field limits, ws-events §1 | **P1-B** (body, WS, connection limits); **Gate-P3** (reminder fields) | US-001, US-004; US-023 |
| SEC-19 | `extra="forbid"`, per-caller DTOs, no eval/pickle/shell/string SQL; no `dangerouslySetInnerHTML` | §5.1, §5.6 | ADR-017, ADR-013 | §5, §6.7 | **P1-B** | US-001, US-002, US-003 |
| SEC-20 | CSP and security headers; `/media` type from DB; docs/openapi off unless dev | DF-16 | ADR-017, ADR-013 | §5 | **P1-B** | US-001, US-003 |
| SEC-21 | Dev sim only in dev + mock + loopback, not under systemd; `kioskClient` + JSON even in dev; `x-dev-only` contract test | §5.1 | ADR-017, ADR-012 | §5; contract `x-dev-only` operations | **P1-B** | US-009, US-001 |
| SEC-22 | Log hygiene, JSON formatter, no traces in errors, audit events | DF-17 | ADR-014 | §6.7, §6.8 | **P1-B** (formatter, redaction, canary test) | US-001, US-011 |
| SEC-23 | Env files `root:<svc>` 0640 (SEC-101), data dir 0700, `UMask=0077`, generated secrets, refuse placeholders, per-service secrets, gitleaks | DF-08 | ADR-018, ADR-009 | §2.1, §6.13, §9.1 | **P1-B** | US-007, US-011, US-002 |
| SEC-24 | Token encryption with `MultiFernet`, never returned, revoke on disconnect | §5.12 | ADR-011, ADR-014 | §6.11 | **Gate-P10** (if C1 approved) | US-075, US-071 |
| SEC-25 | Separate service users (`fc`, `fc-voice`, `fc-kiosk`, `ollama`; `fc-decode` from P2), systemd sandbox, kernel egress deny, exposure ≤ 4.5 | DF-02, DF-07, DF-08 | ADR-018 | §2, §2.1, §6.11, §9.1 | **P1-B** | US-007 |
| SEC-26 | Kiosk lockdown: `fc-kiosk`, no keybinds/VT, Chromium policy, forbidden flags, SPA without context menu | DF-01, DF-02 | ADR-019, ADR-013 | §2.1, §9.1 | **P1-B** | US-008, US-007 |
| SEC-27 | Embed iframe sandbox, `postMessage` origin checks, exact `frame-src` | AC-11 | ADR-019, ADR-011 | §6.11 | **Gate-P8/P9** (if approved) | US-068, US-071, US-072 |
| SEC-28 | LLM safety: data-only output, PIN-gated adult profile, output filter, red-team | DF-05 | ADR-024, ADR-010 | §6.10 | **Gate-P6** | US-052, US-053, US-054, US-055, US-059 |
| SEC-29 | LLM rate limit and quota abuse; provider spend limit | AC-12 | ADR-024, ADR-010 | §6.10 | **Gate-P6** | US-056, US-088, US-057 |
| SEC-30 | Ollama: loopback, `OLLAMA_ORIGINS` unset, own user, egress deny, pinned + verified install | §5.6 | ADR-018, ADR-010 | §2.1 | **P1-B** | US-007 |
| SEC-31 | Offline models: install-time only, pinned + SHA-256, `HF_HUB_OFFLINE=1`, no pickle at runtime | DF-07, DF-14 | ADR-018, ADR-025, ADR-011 | §6.11 | **P1-B** (env flags in units; offline test); **Gate-P5/P6/P10** (per model) | US-007, US-010; US-040, US-041, US-049, US-052, US-073 |
| SEC-32 | Hashed lockfiles, `--frozen`/`npm ci`, pip-audit, npm audit, Dependabot, forbidden deps; OS updates (H-SEC-7) | §5.11 | ADR-025, ADR-015 | §9.4 | **P1-B** | US-001, US-007 |
| SEC-33 | Signed updates, narrow sudoers, rollback; no piped remote installer scripts | DF-14 | ADR-025 | §9.1 | **Gate-P11** (install.sh no-pipe-to-shell rule in P1) | US-090; US-007 |
| SEC-34 | Backups 0600, encrypted on USB (**pending H-SEC-6**), `.env` excluded, validated restore, SSH remote | DF-15 | ADR-026 | §4.6 | **Gate-P11** | US-089 |
| SEC-35 | Audio privacy: no audio writes (CI check), mute closes stream, mic closes ≤ 5 s, indicator, wake suppression during TTS and media, no transcript persistence | DF-13 | ADR-002, ADR-018 | §2.2, §4.6; ws-events §6 | **P1-B** for (a) and the systemd parts via SEC-25; **Gate-P5** for the rest | US-007; US-040, US-047, US-048 |
| SEC-36 | TTS cache rules (**H-SEC-5 pending**), voice messages capped and 0600 | §7 | ADR-007 | §4.6, §6.4 | **Gate-P3** | US-025, US-032 |
| SEC-37 | Data minimisation: `/health` `{status}` for non-loopback; no secrets in APIs; no face embeddings; no EXIF GPS | DF-16, DF-23 | ADR-017, ADR-022 | §5; contract `HealthPublic` | **P1-B** (health shape); **Gate-P10** (faces) | US-001, US-010; US-073 |
| SEC-38 | Cloud integration approval checklist | §5.14 | ADR-011 | §6.11 | **Gate for each approval** | US-022, US-051, US-057, US-068, US-071, US-072, US-075..US-078 |
| SEC-39 | Buttons debounce + rate limit; no admin combos; USBGuard; enclosure | AC-03 | ADR-019, ADR-012 | §6.12 | **Should** (P1: debounce and rate limit in the HAL); **Gate-P11** for USBGuard (if accepted) | US-009, US-029; US-092 |
| SEC-40 | Security tests in gates; CI scans | all | ADR-015, ADR-025 | §9.4 | **P1-B** (framework and P1 tests) | US-001, US-011; devops CI |
| SEC-41 | `/media` auth: same-origin fetch metadata + loopback, or admin cookie; content-hash URLs; never public | DF-18 | ADR-020 | §5, §6.6; contract `mediaSameOrigin`, `MediaHash` | **Gate-P2** (contract scheme fixed before freeze: done in 0.2.0) | US-013, US-014, US-024, US-067, US-069 |

**Design findings → where closed.** DF-01 ADR-017/019 · DF-02 ADR-018/019 · DF-03 ADR-021 (H-SEC-1) · DF-04 ADR-022 (H-SEC-2) · DF-05 ADR-024 · DF-06 ADR-018 · DF-07 ADR-018/011 · DF-08 ADR-018/002 · DF-09 ADR-021 · DF-10 ADR-023 · DF-11 ADR-017 · DF-12 ADR-017/005 · DF-13 ADR-002 · DF-14 ADR-025/018 · DF-15 ADR-026 · DF-16 ADR-017 · DF-17 §6.8 · DF-18 ADR-020 · DF-19 ADR-017 · DF-20 ADR-021 · DF-21 ADR-023 · DF-22 ADR-017 · DF-23 ADR-017.

**Tracked follow-ups from threat model v1.1** (new findings DF-24..DF-27):
| DF | Sev | Issue | Target ADR amendment | Status | Due |
|---|---|---|---|---|---|
| DF-24 | Medium | The decode worker ran as `fc`, so a decoder exploit could read `backend.env` and `family.db` from disk | ADR-022 + ADR-018 | **Fixed in design (T6.1):** separate user `fc-decode`, socket-activated `fc-decode@.service`, bytes over a Unix socket, no data/env/network access; Landlock same-uid worker as the alternative if the human keeps four users (PRD Q29) | **Gate-P2** (verify with the malicious-image corpus) |
| DF-25 | Low | `age` passphrase mode cannot encrypt unattended without storing the passphrase | ADR-026 | **Open, tracked:** switch to an X25519 recipient on the device with the identity held by the adult (planned amendment recorded in ADR-026) | **Gate-P11** |
| DF-26 | Low | The escalating lockout lived in memory and reset on restart | ADR-021 | **Fixed in design (T6.1):** persisted in `settings["auth.lockout_state"]`, not editable, excluded from restore | **Gate-P3** (US-094 test: survives restart) |
| DF-27 | Low | After the first integration approval, backend kernel egress widens to any host on 443 | ADR-018 (+ the approving integration's ADR-011 amendment) | **Open, accepted for now:** at the first C1–C8 approval, choose `skuid` nftables IP sets or a loopback forward proxy owned by another user | **At the first C1–C8 approval** (SEC-38) |

**Decisions this design depends on** (designed for the recommended option; the alternative stays viable):
| Decision | Recommended (designed for) | Alternative kept viable | Where |
|---|---|---|---|
| H-SEC-10 = PRD Q28 signed releases (P11): **pending human decision** | Sign each release (offline maintainer key; minisign or `git tag -s`); `update.sh` installs only signed tags | Unsigned tags with a recorded risk acceptance; `update.sh` still verifies the SHA-256 of a manifest published with the release | ADR-025 |
| H-SEC-11 = PRD Q29 device user layout: **pending human decision** | Separate users `fc`, `fc-voice`, `fc-kiosk`, `ollama`, plus `fc-decode` (DF-24) | Four users with a Landlock-confined same-uid decode worker | ADR-018, ADR-022 |
| H-SEC-1 LAN transport (P11): **pending human decision** | HTTPS on the LAN listener with a device certificate; fingerprint on the kiosk | Cleartext + recorded risk acceptance + 10-min idle + WPA3 advice | ADR-021 |
| H-SEC-2 = PRD Q19 phone upload (P11): **pending human decision** | One-time upload code → `uploadToken` | `uploadPhotos` becomes `x-auth: public`; code endpoints dropped | ADR-022; contract `x-pending-decision` |
| H-SEC-3 reminder rules | **Accepted** (PRD A-22) | Each rule can be disabled by config without a contract change | ADR-023 |
| H-SEC-4 adult LLM profile | **Accepted** (PRD A-23) | — | ADR-024 |
| H-SEC-5 (= H-9/PO-6) TTS cache: **pending human decision** | Cache template/reminder phrases on disk under SEC-36 | In-memory only (`tts.cache.enabled=false`) | ADR-007 |
| H-SEC-6 USB backup encryption: **pending human decision** | `age` passphrase encryption by default | Cleartext with risk acceptance; restore accepts both | ADR-026 |
| H-SEC-7 OS auto-updates: **pending human decision** | `unattended-upgrades`, never restarting within 15 min of a reminder | Manual updates + admin notice | ADR-018, ADR-025 |
| H-SEC-8 hardware mic switch: **pending human decision** | Add the switch | Software mute only (already designed) | ADR-002 |
| H-SEC-9 SSH: **pending human decision** | Disabled | Key-only, `PasswordAuthentication no` | ADR-018 |

---

## 7. NFR mapping
| NFR (PRD) | Design decision | Verification |
|---|---|---|
| NFR-01 Boot ≤ 60 s | Backend has no model loading at startup (lazy); systemd ordering `kiosk.service After=backend.service` with a readiness wait on `/api/v1/health`; SPA is static, served locally; Ollama/voice start in parallel and are not on the critical path | 5 cold boots, `systemd-analyze` + journald timestamps (QA perf script) |
| NFR-02 Dispatch < 1 s | ADR-004 in-memory jobs + CAS update + in-process bus; heavy work off the event loop; TTS pre-rendered | Automated test with fake clock (logic) + on-device run of 20 reminders reading the dispatch-latency log |
| NFR-03 "Start photo frame" ≤ 2 s | Local intent path in-process; whisper `tiny/base` int8; photo derivatives pre-generated; UI preloads the next image | 20 trials on device; `interaction_id` timestamps VAD-end → `mode.changed` → first frame (UI reports `ui.rendered` at DEBUG) |
| NFR-04 One heavy task, lazy load, swap, TTS cache | ADR-008 arbiter; lazy models; swap configured by `install.sh` on ≤ 4 GB; ADR-007 cache | Unit tests on the arbiter; test asserting cache hit (no Piper call); review of `install.sh` |
| NFR-05 Restart ≤ 15 s, UI reconnects | `Restart=always`, `RestartSec=2`, `WatchdogSec=30`, `Type=notify`; WS reconnect + snapshot | Kill-process test per service |
| NFR-06 Survive reboot/power loss | SQLite WAL + `synchronous=FULL`; DB is the source of truth; boot reconciliation; clock sanity; RTC battery | Power-cut test; integration test: create → restart app → job re-armed |
| NFR-07 Offline | No outbound calls by default; gated adapters isolated; photo cache local; kernel egress deny + offline model flags (ADR-018); Chromium telemetry off by policy (ADR-019) | Suite with network blocked (pytest-socket) + device test with Wi-Fi off + 10-min `tcpdump` at idle and boot = 0 application connections |
| NFR-08 Local-first (hard) | Intent router + reminders never depend on the LLM or network; LLM failure → local message | `pytest -m offline` with sockets blocked and Ollama mocked as down; 100 % pass required in quality gates |
| NFR-09 No audio retention | Mic data only in memory in `voice.service` (user `fc-voice`); no writable path, data dir inaccessible, `LimitCORE=0`, no network; no audio-write code path (CI check); mute closes the stream; mic closes ≤ 5 s after the backend stops (ADR-002, ADR-018, SEC-35) | Audio-write lint test (P1) + filesystem audit after 50 simulated interactions (US-048) |
| NFR-10 Security | ADR-014 umbrella + ADR-017..026: request trust (Host/Origin, default deny, JSON-only, limits), separate service users + systemd sandbox + kernel egress, IPv4/IPv6 nftables, kiosk lockdown, `/media` auth, 6–8 digit peppered PIN + escalating lockout + step-up, isolated image decoding, reminder and LLM safety rules, signed updates, encrypted backups. Every control traced in §6.16 | Route inventory test, Host/Origin/CSWSH tests, `ss -tlnp`, `systemd-analyze security` ≤ 4.5, file modes, kiosk escape test, CI scans (gitleaks, semgrep, pip-audit, npm audit), security-reviewer sign-off per phase |
| NFR-11 Elder accessibility | Theme tokens, single-button flows | axe (Playwright) + button-only test script |
| NFR-12 i18n | i18n files, bundled fonts, language-follows-question | 20-prompt suites per language; offline font render check |
| NFR-13 Platforms | Python 3.11 floor; HAL mocks; CI on Windows + Linux + aarch64 | CI matrix; per-phase Pi smoke test |
| NFR-14 Cost | No paid integration in baseline; caps mandatory to enable Claude | Config validation tests; quota tests |
| NFR-15 Operability | journald, backup timer, `update.sh` (backup → pull tag → `uv sync` → migrate → restart) | Restore drill, update dry run |
| NFR-16 Content safety | `child_safe` default prompt; PIN-gated `adult` profile, local output filter, data-only LLM output (ADR-024); approved playlists only; embed sandbox (ADR-019); no yt-dlp dependency (CI check that it is not in the lockfile) | Red-team set ≥ 20 prompts per language at 100 % (Gate-P6); dependency audit |
| NFR-17 No overlap, critical interrupts ≤ 1 s | ADR-007 single consumer + P0 pre-emption | Speech-queue unit tests with a fake audio sink and fake clock |

---

## 8. Repository layout and ownership
Layout follows **REQ §10** (ADR-016). It **replaces** the default `src/backend` / `src/frontend` paths in `CLAUDE.md`; `OWNERSHIP.md` (T4) will state this and assign one owner per directory.
```
/ (repo root = "family-companion/")
  pyproject.toml, uv.lock          # Python project (package: backend), tool configs (ruff, mypy, pytest)
  .env.example
  backend/
    __init__.py
    app/          # FastAPI app factory, lifespan, events bus, ws hub, voice bridge, mode manager,
                  # arbiter, speech queue facade, capabilities, integrations registry, security
    routers/      # thin REST routers (api/v1), admin routers, dev sim routers
    services/{voice,intent,reminders,photos,google_photos,media,quiz,night,llm,tts,gpio}/
    models/       # SQLAlchemy models + Pydantic schemas (DTOs)
    db/           # engine/session, pragmas, repositories base, migrations/ (Alembic), seed
    config/       # settings schema + loaders (code side of config layering)
    tests/{unit,integration}/
  frontend/
    package.json, vite.config.ts, tsconfig.json, eslint.config.js
    src/modes/{PhotoFrame,Night,Video,Music,Ask,ReminderAlert,Quiz,Admin}/
    src/components/  src/hooks/useWebSocket.ts  src/state/  src/api/ (generated types)  src/i18n/
  config/ intents.yaml  personalities.yaml  settings.yaml
  scripts/ install.sh  kiosk.sh  backup.sh  (+ update.sh, dev helpers)
  systemd/ backend.service  voice.service  kiosk.service  ollama.service.d/override.conf (+ backup timer)
  tests/ e2e/ (Playwright, QA)  integration/ (cross-process, QA)
  docs/
  data/   # runtime data dir in dev (gitignored); /var/lib/family-companion on the Pi
```
`voice.service` runs the same Python package with a different entry point: `python -m backend.services.voice`.

## 9. Local development and deployment view

### 9.1 Deployment (on the Pi)
```mermaid
flowchart LR
  subgraph Pi["Raspberry Pi 5 (8 GB) - Bookworm"]
    k[kiosk.service<br/>user fc-kiosk, labwc, Chromium --kiosk + policy] -->|127.0.0.1:8000| b[backend.service<br/>uvicorn 127.0.0.1:8000, 1 worker<br/>user fc, Type=notify]
    v[voice.service<br/>user fc-voice, group audio<br/>no data dir, IPAddressDeny] -->|ws 127.0.0.1:8000/internal/voice| b
    b -->|127.0.0.1:11434| o[ollama.service<br/>+ override.conf]
    b --- d[(/var/lib/family-companion<br/>family.db, cache, backups)]
    t[backup.timer] --> bk[backup.sh]
  end
  LAN[Phone on home Wi-Fi] -.->|LAN listener from P11 once PIN set; HTTPS pending H-SEC-1; nftables allows RFC 1918 + fe80::/10 + fd00::/8 only| b
```
- Separate service users (ADR-018): `fc-decode` runs the socket-activated image decoder from P2 (no data, env or network access; ADR-022, DF-24); `fc` runs backend (groups `gpio`, `audio`, `video` as needed; `ReadWritePaths=` the data dir only); `fc-voice` runs voice (group `audio`; no write path, data dir and `backend.env` inaccessible, `LimitCORE=0`); `fc-kiosk` runs labwc + Chromium (no sudo, no keybinds, no VT switching; ADR-019). All units: `NoNewPrivileges`, `ProtectSystem=strict`, `PrivateTmp`, empty capability set, `SystemCallFilter=@system-service`, `UMask=0077`; voice, ollama and (until an integration is approved) backend have `IPAddressDeny=any` + `IPAddressAllow=localhost`. Target `systemd-analyze security` ≤ 4.5 for backend and voice.
- Secrets: `install.sh` generates `FC_SECRET_KEY` and `FC_INTERNAL_TOKEN` into `/etc/family-companion/backend.env` (owner `root`, group `fc`, mode 0640); `voice.env` (`root:fc-voice`, 0640) holds only the IPC token. The service can read its file but never rewrite it, so a compromised service cannot plant configuration (SEC-101). Data dir 0700. nftables default-drop for IPv4 and IPv6. SSH off by default (pending H-SEC-9).
- Models and Ollama are installed by `install.sh` only, from pinned versions with SHA-256 checks; no piped remote installer scripts (ADR-025).
- uvicorn runs **one worker** (the scheduler, mode state and speech queue are in-process singletons).
- Release/update (devops, human-approved, never unattended): `scripts/update.sh <tag>` → **verify the tag signature or the signed release manifest** (ADR-025; Gate-P11) → backup → `git checkout <tag>` → `uv sync --frozen --extra voice --extra tts --extra vision --extra pi` → `npm ci && npm run build` (or download the built `frontend/dist` artefact from the release; devops decides) → `alembic upgrade head` → restart units through one narrow sudoers rule → health check → automatic rollback on failure.
- OS security updates: `unattended-upgrades` in a nightly window that never restarts services within 15 min of a reminder (**pending H-SEC-7**; ADR-018).

### 9.2 Local development (Windows 11, also Linux/macOS)
Prerequisites: Git for Windows (Git Bash), **uv**, **Node.js 24 LTS** (or 26 LTS). Ollama for Windows is optional (only for P6 work); without it the LLM path returns the local fallback message.
- Backend runs with `FC_ENV=dev` and `hardware.profile: mock` (the default in dev), data dir `./data`, bound to `127.0.0.1`. Vite dev server on 5173 binds to `localhost` only (SEC-03) and proxies `/api`, `/ws`, `/media` to 8000, keeping the browser `Origin` (`http://localhost:5173` is allowed only when `FC_ENV=dev`). Dev secrets come from the gitignored `.env`; the backend refuses `.env.example` placeholder values, so the dev setup script generates real ones. Ollama for Windows must not be configured with `OLLAMA_HOST=0.0.0.0`. A dev-only **simulator panel** (frontend route `/dev`, only in `vite dev`) presses buttons, triggers PIR/light, types utterances and shifts the clock.
- `voice.service` in dev: `uv run python -m backend.services.voice --source typed` (no mic) or `--source mic` with the `voice` extra installed (real mic on Windows via sounddevice).
- Heavy ML extras (`voice`, `tts`, `vision`) are optional on Windows; their adapters are mocked in tests.

### 9.3 Tech stack & commands (applied to CLAUDE.md at scaffold, 2026-12-10)
Run from the repo root. Python tools are invoked as modules (`python -m ...`) because Windows Application Control on dev PCs blocks the `.venv/Scripts/*.exe` launchers (ADR-028 D10).
| Purpose | Command |
|---|---|
| Install deps | `uv sync --frozen --compile-bytecode` and `npm --prefix frontend ci` (Pi: `scripts/install.sh`, which adds `--extra voice --extra tts --extra vision --extra pi`) |
| DB migrate + seed | `uv run --frozen alembic -c backend/db/alembic.ini upgrade head` then `uv run --frozen python -m backend.db.seed` (seed lands with US-002) |
| Run app locally | `uv run --frozen python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers` and `npm --prefix frontend run dev` (frontend URL: http://localhost:5173, API: http://localhost:8000; kiosk-like prod build at http://localhost:8000/ once US-001/US-003 serve `frontend/dist`) |
| Run voice (dev, typed) | `uv run --frozen python -m backend.services.voice --source typed` (from P5) |
| Unit tests | `uv run --frozen python -m pytest -q backend/tests/unit` and `npm --prefix frontend run test -- --run` |
| Integration tests | `uv run --frozen python -m pytest -q backend/tests/integration tests/integration` |
| Offline / local-first suite | `uv run --frozen python -m pytest -q -m offline backend/tests tests/integration` (non-loopback sockets blocked) |
| Security suite | `uv run --frozen python -m pytest -q -m security backend/tests` |
| E2E tests | `npm --prefix tests/e2e ci`, `npm --prefix tests/e2e run install:browsers` once, then `npm --prefix tests/e2e test` (QA wires the backend start in `playwright.config.ts`) |
| Lint / format / type-check | `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .`, `uv run --frozen python -m mypy backend`, `npm --prefix frontend run lint` (ESLint + Prettier check), `npm --prefix frontend run typecheck` |
| Build | `npm --prefix frontend run build` (output `frontend/dist`) then `npm --prefix frontend run test:dist` |
| Regenerate API types | `npm --prefix frontend run gen:api` (openapi-typescript from `docs/architecture/api/openapi.yaml`) |
| All quality gates | each line of `.claude/quality-gates.txt` (the TaskCompleted hook runs them) |

### 9.4 `.claude/quality-gates.txt` (written at scaffold, 2026-12-10) — v0.2 with security gates (SEC-40)
Runs from the repo root in Git Bash (Windows) or bash. Target < 5 minutes on a dev laptop. Hardware, real-model and on-device perf tests are marked and excluded; E2E runs in CI. The file as written differs from the block below only in mechanics (ADR-028 D10): each line first puts uv and Node on `PATH` if they are installed outside it and sets `UV_CACHE_DIR=$HOME/.cache/uv`, Python tools run as `python -m`, and the three pytest selections run as **one** pytest process (`-m "not hardware and not models and not device"`, which includes every `offline` and `security` test), because each extra Python process costs 1–2 minutes of start-up on the Windows dev PC. The named commands `pytest -m offline` / `pytest -m security` remain the QA and US-001 acceptance commands and run in CI (devops) and in QA runs; QA's security manifest guards against an empty selection.
```
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy backend
uv run --frozen pytest -q -m "not hardware and not models and not device" backend/tests tests/integration
uv run --frozen pytest -q -m offline backend/tests tests/integration
uv run --frozen pytest -q -m security backend/tests
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run test -- --run
npm --prefix frontend run build
npm --prefix frontend run test:dist
```
- ruff config selects the `S` (flake8-bandit) rules in addition to the defaults (SEC-40); ESLint has `react/no-danger` as an error (SEC-19).
- The backend suite includes the migration up/down/up test, the ORM↔migration drift check, the contract test (routes vs `openapi.yaml`), and the "no forbidden dependency" check (no `yt-dlp`, no cloud SDKs before approval).
- **`-m security`** (fast, < 30 s; these also run in the main suite, the separate line makes a security regression visible by name):
  | Test | Control |
  |---|---|
  | Route-auth inventory: every mounted route has exactly one scheme, matches `openapi.yaml` (`security` or `x-auth: public`), and returns 401/403 without credentials; fails on any contract operation with neither | SEC-02 |
  | Host/Origin/CSWSH: `Host: evil.test` → 400; rebinding shape (`Host`+`Origin` = `evil.test:8000`, loopback, `X-FC-Client: kiosk`) → 400; WS bad Origin → 403; `?client=kiosk` from non-loopback → 403; `/internal/voice` with `Origin` → 403 | SEC-01, SEC-06 |
  | `text/plain` body → 415 on every JSON operation (generated from the contract); 65 KB body → 413; 9th WS client refused; 70 KB WS frame closes the socket | SEC-12, SEC-18 |
  | **No-outbound**: non-loopback sockets blocked for the whole suite (pytest-socket); app startup with every integration disabled makes 0 connection attempts; `HF_HUB_OFFLINE=1` set and model loaders receive explicit local paths | SEC-25, SEC-31, US-010 |
  | Prod-profile surface: `/docs`, `/redoc`, `/openapi.json` and every `x-dev-only` route → 404; dev mode refused with a LAN bind, `hardware.profile=pi` or `INVOCATION_ID` | SEC-20, SEC-21 |
  | Bind refusal (`0.0.0.0`, `::`, public IP); placeholder/empty/short secret refusal | SEC-04, SEC-23 |
  | Secret-log canary: a canary secret, PIN and transcript never appear in captured logs or error bodies | SEC-22, US-011 |
  | `/health` from a non-loopback peer returns only `{status}`; `admin.pin_*` never returned | SEC-37, SEC-09 |
  | Repo lint tests: no audio-write calls in `backend/services/voice`; no forbidden Chromium flags in `scripts/kiosk.sh` / `systemd/kiosk.service`; no piped remote install script in `scripts/` | SEC-35a, SEC-26, SEC-33 |
  | From P2: path-traversal suite and malicious-image corpus. From P3: PIN policy and lockout. From P5: intent privilege ceiling. From P6: red-team set (QA script, not in the gates) | SEC-16, SEC-15, SEC-09/10, SEC-07, SEC-28 |
- **`test:dist`** (frontend): asserts the production bundle has no `/dev` route and no inline scripts (CSP-compatible) (SEC-20, SEC-21).

**Proposed CI scans** (devops-engineer owns `.github/`; ADR-025; proposals only, not part of the local gates because they need network or extra tools):
| Scan | Command (indicative) | Fails on |
|---|---|---|
| Secrets | `gitleaks detect --redact` (full history on PRs) | any finding not in a reviewed allow-list |
| SAST | `semgrep scan --config p/python --config p/fastapi --config p/typescript --config p/react --config p/secrets --error` | ERROR severity |
| Python deps | `uv export --frozen --format requirements-txt \| pip-audit -r /dev/stdin --strict` | High+ |
| npm deps | `npm --prefix frontend audit --omit=dev --audit-level=high` (and `tests/e2e`) | High+ |
| Unit files | `systemd-analyze verify systemd/*.service` (ubuntu runner) | errors |
| Contract | `openapi-spec-validator docs/architecture/api/openapi.yaml` + Schemathesis | invalid spec / failures |
Dependabot or Renovate is enabled for `uv.lock`, `package-lock.json` and GitHub Actions (SEC-32).

## 10. Risks and technical debt
| ID | Risk | Likelihood / Impact | Mitigation |
|---|---|---|---|
| R-A1 | **Bookworm is no longer the current Pi OS** (Trixie since Oct 2025; Bookworm gets critical updates only, for about 2 more years). Python 3.11 reaches end of life in Oct 2027. | High / Med | Follow REQ (Bookworm) for now; keep code 3.11–3.13 compatible; CI tests both; human decision H-1. |
| R-A2 | **"Hey Family" is not a pre-trained openWakeWord model.** A custom model must be trained (synthetic-speech pipeline), and accuracy for Indian-accented EN/TA/TE speakers is unknown. | High / Med | Spike in P5; use a pre-trained phrase (e.g. "hey jarvis") as a dev placeholder; the Ask button and push-to-talk always work. Human decision H-2. |
| R-A3 | Tamil/Telugu STT accuracy on whisper tiny/base on CPU (PRD R1) | High / High | P5 spike first; per-member language hint; buttons/touch for every reminder action. |
| R-A4 | Pi 4 4 GB memory pressure (Chromium + whisper + gemma) | Med / High | Arbiter, unload timers, `OLLAMA_MAX_LOADED_MODELS=1`, swap, gemma3:1b on 4 GB. |
| R-A5 | openWakeWord's tflite path is fragile on recent Python | Med / Low | ONNX path everywhere (ADR-001). |
| R-A6 | **Piper (piper1-gpl) is GPL-3.0.** Fine for private household use; matters if the software is ever distributed. | Low / Med | Record in ADR-001; keep Piper behind the `TtsEngine` interface so it can be swapped. Human awareness H-3. |
| R-A7 | APScheduler 4.0 may go stable and 3.x become legacy | Low / Low | Scheduler use is wrapped in `services/reminders/scheduler.py`; small surface to migrate. |
| R-A8 | REQ §6 schema has no `id` on `night_settings` and lacks fields (Q4) | High / Med | Single-row Core access; interim storage per §4.7; X-list for human decision. |
| R-A9 | No speaker identification: kid-safe vs elder profile cannot be chosen from voice alone | High / Med | Member selected on screen, else `child_safe` (PRD A-17). |
| R-A10 | Wall clock wrong after power loss without RTC/NTP → reminders at the wrong time | Med / High | Pi 5 on-board RTC + coin cell (within budget); clock sanity check and notice (6.3). |
| R-A11 | WebSocket at-most-once may drop an event during a reconnect | Med / Low | Snapshot on every connect carries all active alerts and the mode; the UI is a pure projection of server state. |
| R-A12 | Single uvicorn worker is a single point of failure | Low / Med | systemd watchdog + restart ≤ 15 s; reminders re-armed from the DB at startup. |
| R-A13 | Open security decisions (H-SEC-1, -2, -5..-9) land late and force rework | Med / Med | Each is designed for the recommended option with a confined alternative (§6.16); none affects P1 code. |
| R-A14 | Kiosk lockdown on labwc is less documented than X11 kiosks; a keybind or VT path may remain | Med / High | Dedicated `fc-kiosk` user without sudo bounds the impact (ADR-018); end-of-P1 escape test with a USB keyboard on a real Pi (THREAT-MODEL §11). |
| R-A15 | ~~`style-src 'unsafe-inline'` may be needed by Tailwind 4 / Motion runtime styles~~ **Closed at scaffold**: not needed (ADR-028 D2). | — | `test:dist` and an ESLint rule keep it that way. |
| R-A17 | Dev PCs with Windows Smart App Control block unsigned binaries/DLLs (uv-managed Python, venv launchers, some native wheels) and make Python start-up slow | High / Low | Store Python + `python -m` invocations, `--compile-bytecode`, no `time-machine` (ADR-028 D10). CI on Linux is unaffected. |
| R-A18 | ESLint 9 is out of upstream support (npm deprecation notice, 2026-12), but `eslint-plugin-react` (`react/no-danger`, SEC-19) and `eslint-plugin-jsx-a11y` do not yet declare ESLint 10 support | Med / Low | Stay on 9.39 (lint-time only, no runtime exposure). frontend-engineer re-checks each phase; move to ESLint 10 when both plugins support it, or replace them (`@eslint-react` `no-dangerously-set-innerhtml`) with an ADR-015 amendment that keeps an equivalent no-raw-HTML error rule. |
| R-A16 | Accepted residual risks: shared lockout DoS by a guest (AC-10), shoulder-surfing the PIN (AC-01), device theft exposes key + data (SA-3) | — | Recorded in PRD A-24 and the threat model; notice, step-up, optional shuffled keypad, enclosure. |
| TD-1 | No `reminder_events` history until X10 is approved | — | Accepted debt; admin sees only current status. |

---
### Questions needing a decision (relayed by the lead)
**For the human (H):** H-1 Stay on Bookworm per REQ, or target Trixie? · H-2 OK to ship a pre-trained wake word as a placeholder until a custom "Hey Family" model is trained and validated? · H-3 Note that Piper is GPL-3.0 (no action needed for private use) · H-4 Q4 schema extensions: approve X1–X12 individually (recommended minimum: X3, X5, X6, X8, X9).
**For product-owner (PO):** PO-1, PO-2, PO-3, PO-4 and PO-5 are resolved by PRD A-17, A-19, A-20, A-15 and A-21. H-SEC-3 and H-SEC-4 are resolved by PRD A-22 and A-23 (v0.4); the lockout trade-off by A-24; upload formats by A-25. H-9/PO-6 is now tracked as H-SEC-5 below.
**Security decisions for the human (from the threat model; see §6.16 for what is designed and what stays viable):** H-SEC-1 LAN HTTPS (recommended: yes, device certificate) · H-SEC-2 = PRD Q19 phone upload code (recommended: yes) · H-SEC-5 (= H-9/PO-6) TTS cache on disk (recommended: yes, under SEC-36) · H-SEC-6 encrypt USB backups by default with an adult-held passphrase (recommended: yes) · H-SEC-7 `unattended-upgrades` for OS/Chromium security updates (recommended: yes, never within 15 min of a reminder) · H-SEC-8 hardware mic-mute switch (recommended: yes, about INR 200) · H-SEC-9 SSH disabled (recommended) or key-only.
**Raised in T6 and now in the PRD:** H-SEC-10 = **PRD Q28** (signed releases, ADR-025) · H-SEC-11 = **PRD Q29** (device user layout, ADR-018). Note for Q29: the DF-24 fix adds a fifth user, `fc-decode`; the alternative is a Landlock-confined same-uid worker (ADR-022).

### Changelog
- v0.2.3 2026-12-13 (P1 review): SEC-101 env-file ownership (`root:<svc>` 0640) in §2 diagram, §6.13, §6.16, §9.1; §4.5 no `ExecStartPre` migration; §6.1 rule 6 activity definition (ADR-028 D12). Review: `reviews/P1-REVIEW.md`.
- v0.2.2 2026-12-10: scaffold (post Gate 1). Status → approved. §0 rows 27/28; §3 scaffold version pins; §4.3/§4.5/§4.7 reflect the Q4 decision (ADR-027) and the seed/brightness rules (ADR-028 D6); §9.3 commands and §9.4 gate mechanics as applied; R-A15 closed, R-A17 and R-A18 added. Contract unchanged (0.2.1); `websocket-events.md` v0.2.2 notes.
- v0.1 2026-12-09: initial draft (T3). Aligned with PRD v0.2 (A-15..A-18) and Phase 1 stories US-001..US-011.
- v0.1.1 2026-12-09: T4. Reflected PRD v0.3 A-19..A-21 (media playback activity, quiz deferral, kiosk admin lifecycle) and the WebSocket Origin rule; contract in `api/openapi.yaml` + `api/websocket-events.md`; ownership in `OWNERSHIP.md`.
- v0.2 2026-12-10: T6. Folded threat model v0.1.1 (SEC-01..SEC-41, DF-01..DF-23) into the architecture: new ADR-017..ADR-026, amendments to ADR-002/005/007/009/010/011/012/013/014/015; §6.6 rewritten (request trust, default deny, schemes, PIN), new §6.16 SEC→ADR traceability with P1-B/Gate-Pn priorities and pending human decisions; §2, §4.6, §5, §6.7, §6.8, §6.10, §6.11, §7, §9.1, §9.2, §9.4 (security gates + proposed CI scans), §10 updated. Contract `openapi.yaml` 0.2.0 and `websocket-events.md` v0.2. Aligned with PRD v0.4 (A-22..A-25) and BACKLOG v0.3 (US-094: admin PIN + kiosk admin session in P3).
- v0.2.1 2026-12-10: T6.1 pre-freeze cleanup. References moved to PRD v0.5 / BACKLOG v0.4 / threat model v1.1 / contract 0.2.1; A-26 phasing reflected in §6.6; §6.16 adds the DF-24..DF-27 follow-ups (DF-24 and DF-26 fixed in ADR-022/018/021; DF-25 and DF-27 tracked) and maps H-SEC-10/11 to PRD Q28/Q29; `fc-decode` user added.
