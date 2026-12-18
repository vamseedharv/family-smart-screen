# Product Backlog: Family Companion
Owner: product-owner · Version: 0.7 (post-Gate-1 clarifications and P1 UAT follow-ups; Gate 1 baseline v0.4) · Source: docs/prd/PRD.md (v0.7) · Requirements: family_companion_requirements.md (REQ) · Security: docs/security/THREAT-MODEL.md (v1.2, SEC-01 to SEC-41) · Contract: docs/architecture/api/openapi.yaml 0.2.1 (frozen) + websocket-events.md v0.2.1 · Human decisions: docs/approvals.md (Q4, Q24, Q25, Q29 answered 2026-12-10)

## How to read this backlog
- **Epics E-01 to E-11 = the delivery phases P1 to P11** of REQ §11. The release of each story is its phase. P1 is the first increment.
- **Priority** is MoSCoW at product level. GATED stories are "Must/Should/Could *if approved*".
- **`BLOCKED: requires human approval`**: the story depends on a cloud integration (PRD §8.3, C1 to C8). Do not start it until the lead records the approval in `docs/approvals.md`. Until then the product must behave exactly as if the feature does not exist: no UI error, no outbound call.
- **Offline / no-LLM scenarios.** Every story touching a fixed command (FR-160) or a reminder has an `@offline` scenario. "Offline" in these scenarios means outbound internet is blocked **and** the Ollama service is stopped (NFR-08).
- **Hardware in tests.** Steps such as "the SNOOZE/DONE button is pressed" are run with the hardware mock (US-009) on dev/CI and with real GPIO on the Pi.
- **Security controls** (THREAT-MODEL §8). P1 stories carry their "P1-Blocking" controls as Gherkin under **Security acceptance criteria**. Later stories have a **Security (Gate-Pn)** line listing the SEC controls that must pass before that phase ships (NFR-18), plus Gherkin for controls that change user-visible behaviour. The SEC text in the threat model is the detailed check; the story AC are the minimum observable test.
- **Open questions** (PRD §11, Q1 to Q29) are referenced where they affect a story. The AC are written against the stated PRD ASSUMPTION (A-xx) so they stay testable. If the human answers differently, the AC change and are logged in the changelog.
- **Event/endpoint names.** From v0.4, Phase 1 and P3 admin AC use the real names from `docs/architecture/api/openapi.yaml` 0.2.0 (`operationId`, path) and `websocket-events.md` v0.2 (event `type`). Later-phase AC may still use descriptive names; they apply to whatever the contract defines for that phase. If the contract and an AC disagree, the AC's *behaviour* wins and the name follows the contract; raise it with `solution-architect` and `product-owner`.
- **Admin screens before P11.** The admin PIN and the kiosk Admin mode arrive in P3 (US-094). An admin screen that an earlier phase needs (members and reminder edit in P3, night settings in P4, LLM quotas and step-up in P6, quiz schedules and question review in P7, video catalogue in P8, focus point in P10) ships on the kiosk Admin mode in that phase. P11 (US-079 onward) adds phone access over the LAN and the remaining screens (PRD A-26).
- **Sizes**: S ≤ 1 day, M 2 to 3 days, L 4 to 5 days (one engineer). Larger stories must be split.

## Story index
| Epic | Phase | Stories |
|---|---|---|
| E-01 Scaffold | P1 | US-001 to US-011 |
| E-02 Photo frame (local) | P2 | US-012 to US-022 |
| E-03 Reminders (+ admin PIN/session) | P3 | US-023 to US-033, US-094, US-095 (P1 UAT follow-up); plus the kiosk parts of US-080 (members) and US-081 (reminder edit/cancel), and the manual photo rescan of US-012 (adminRescanPhotos) |
| E-04 Night mode | P4 | US-034 to US-039 |
| E-05 Voice pipeline | P5 | US-040 to US-051 |
| E-06 Local LLM | P6 | US-052 to US-057 |
| E-07 Quiz & fun | P7 | US-058 to US-064 (US-059 includes adminListQuestions and adminReviewQuestion; US-060 the schedule operations) |
| E-08 Video | P8 | US-065 to US-068 |
| E-09 Music | P9 | US-069 to US-072 |
| E-10 Google Photos + face crop | P10 | US-073 to US-078 |
| E-11 Admin, elder mode, backup, hardening | P11 | US-079 to US-093 (US-080 and US-081 kiosk parts ship in P3, A-26) |
| Spikes (REQ §13) | before P5/P6/P9/P10 | SPK-01 to SPK-04 |

---

## Epic E-01: Scaffold (Phase 1, first increment)
Goal: a running skeleton on Windows dev and on the Pi. It includes the FastAPI backend, the full SQLite schema, a React kiosk shell for all 8 modes, the WebSocket event bus, the mode state machine, systemd units and the Chromium kiosk launcher, with hardware mocked and zero outbound internet. Persona for most stories: **Parent / Adult admin** (the person installing and running the device).

### US-001: Backend service skeleton with health check, config and logging
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want the Family Companion backend to start reliably with one command and report its health, so that the screen has a dependable local brain I can check is running.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: none · **FR**: FR-001, FR-006 · **NFRs**: NFR-08, NFR-13, NFR-15

**Acceptance criteria**
```gherkin
Scenario: Backend starts and reports healthy
  Given a fresh checkout with dependencies installed on Python 3.11 or newer
  When I start the backend with the documented run command
  Then GET /api/v1/health (getHealth) returns HTTP 200 within 10 seconds of start
  And, for a loopback caller, the Health body includes version, db "ok" and hardware_profile ("mock" or "pi")
  And status is "degraded", not an error, when an optional subsystem such as Ollama or the GPIO chip is absent

Scenario Outline: Exact overall status per configuration (PO answer to QA A-11)
  Given hardware profile <profile> and <situation>
  When GET /api/v1/health is called from loopback
  Then the HTTP status is 200
  And the body has status <status>, db "ok" and subsystems.ollama <ollama>
  Examples:
    | profile | situation                                                       | status     | ollama   |
    | mock    | Ollama not installed or not running                             | "degraded" | "absent" |
    | mock    | Ollama running on 127.0.0.1:11434                               | "ok"       | "ok"     |
    | pi      | Ollama running, GPIO chip opens, no PIR or light sensor fitted   | "ok"       | "ok"     |
    | pi      | Ollama running, GPIO chip cannot be opened (US-009)              | "degraded" | "ok"     |
  # Product rule: overall status is "degraded" when any subsystem reports "degraded", or when ollama is "absent".
  # Subsystems that are absent only because the hardware is optional (pir, light, mic) or because the feature has not shipped yet (voice before P5) never make the status "degraded".
  # Ollama absent is "degraded" from P1 because the install is incomplete for P6 onward; it is never an error and never blocks the kiosk.

Scenario: Project layout follows REQ section 10
  Given the repository
  Then the backend contains app/, routers/, services/, models/, db/ and config/ packages
  And services/ contains the modules voice, intent, reminders, photos, google_photos, media, quiz, night, llm, tts and gpio (empty stubs are allowed in P1)
  And config/ at the repo root contains intents.yaml, personalities.yaml and settings.yaml

Scenario: Settings are loaded from settings.yaml with environment override
  Given settings.yaml sets inactivity_timeout_minutes to 30
  And the environment sets the matching override variable to 1
  When the backend starts
  Then the effective inactivity timeout is 1 minute
  And the effective value is logged once at startup with no secret values in the log line

Scenario: Invalid configuration fails fast
  Given settings.yaml contains invalid YAML or an unknown hardware profile value
  When the backend starts
  Then the process exits with a non-zero code within 5 seconds
  And the log names the file and the offending key

Scenario: Logs go to stdout for journald
  When the backend handles a request
  Then a structured log line is written to stdout/stderr (captured by journald under systemd)
  And no log line contains the admin PIN, any token or any value read from .env

@offline
Scenario: Starts with no internet and no Ollama
  Given outbound internet is blocked and the Ollama service is not running
  When I start the backend
  Then the health endpoint returns HTTP 200
  And no outbound network connection is attempted during startup
```
**Notes**: The tech choices (FastAPI, APScheduler, SQLite) are fixed by REQ §3. The health payload fields are the minimum; the architect may add more.

**Security acceptance criteria** (P1-Blocking; THREAT-MODEL §8.1: SEC-01, SEC-02, SEC-03, SEC-12 kiosk part, SEC-16 contract rule, SEC-18, SEC-19, SEC-20, SEC-21, SEC-22, SEC-32, SEC-37, SEC-40)
```gherkin
Scenario: Forged Host header rejected (SEC-01a)
  When any HTTP request arrives with "Host: evil.test"
  Then the response is 400

Scenario: DNS-rebinding style request rejected (SEC-01c, SEC-01e)
  Given a REST POST from loopback with "Host: evil.test:8000", "Origin: http://evil.test:8000" and "X-FC-Client: kiosk"
  Then the response is 400
  And the allowed hosts and origins come from configuration, never from the request's Host header

Scenario: State-changing request without an allowed Origin (SEC-01c, SEC-12)
  When a POST, PUT, PATCH or DELETE arrives without an allow-listed Origin or Referer
  Then the response is 403

Scenario: Default-deny route inventory (SEC-02)
  Then every route and WebSocket endpoint declares a scheme from the contract (x-auth: public, kioskClient, adminSession, mediaSameOrigin, internalToken or uploadToken)
  And the app refuses to start if any route has none
  And an automated inventory test lists every route with its scheme, matches it against openapi.yaml, and asserts 401/403 without credentials
  And only GET /api/v1/health, GET and POST /api/v1/admin/session, POST /api/v1/uploads/session (P11) and the static SPA are public

Scenario: Security test suite runs by name (SEC-40)
  When "uv run --frozen pytest -q -m security backend/tests" runs
  Then it completes in under 30 seconds and includes at least these passing tests:
    | test                         | checks                                                                                                        |
    | route-auth inventory         | every route has one scheme matching openapi.yaml; 401/403 without credentials; fails on an operation with no security and no x-auth: public |
    | Host/Origin/CSWSH            | Host evil.test → 400; rebinding shape from loopback → 400; WS bad Origin → 403; ?client=kiosk from non-loopback → 403; /internal/voice with Origin → 403 |
    | content type and size        | text/plain body → 415 on every JSON operation (generated from the contract); 65 KB body → 413; 9th WS client refused; 70 KB WS frame closes the socket |
    | no outbound                  | non-loopback sockets blocked for the whole suite; startup with all integrations disabled makes 0 connection attempts; HF_HUB_OFFLINE=1 |
    | prod surfaces                | /docs, /redoc, /openapi.json and every x-dev-only route → 404 under the prod profile; dev mode refused with a LAN bind, hardware.profile=pi or under systemd |
    | bind and secret refusal      | FC_BIND_HOST 0.0.0.0, "::" or a public IP refused; empty, short or placeholder secret refused |
    | log canary                   | a canary secret, PIN and transcript never appear in captured logs or error bodies |
    | health and PIN minimisation  | /api/v1/health from a non-loopback peer returns HealthPublic {status} only; admin.pin_* never returned |
    | repo lint                    | no audio-write calls in backend/services/voice; no forbidden Chromium flags in kiosk.sh or kiosk.service; no piped remote install script in scripts/ |
  And the same tests also run in the main suite
  And from P2 the path-traversal and malicious-image tests, from P3 the PIN policy and lockout tests, and from P5 the intent privilege-ceiling tests are added to it

Scenario: JSON only (SEC-12)
  When any operation with a JSON body receives Content-Type "text/plain" or "application/x-www-form-urlencoded"
  Then the response is 415, and multipart is accepted only where the contract declares it

Scenario: No CORS (SEC-12)
  When any request carries "Origin: http://evil.test"
  Then no Access-Control-Allow-Origin header is returned

Scenario: Proxy headers ignored (SEC-03)
  When a request from a non-loopback test peer sends "X-Forwarded-For: 127.0.0.1"
  Then it is treated as non-loopback

Scenario: Size limits (SEC-18)
  When a JSON body larger than 64 KB is sent
  Then the response is 413

Scenario: Unknown fields rejected (SEC-19)
  When a request body contains a field not in its schema
  Then the response is 422

Scenario: Production surfaces (SEC-20, SEC-21)
  Given FC_ENV=prod
  Then /docs, /redoc, /openapi.json and /api/v1/dev/sim/* return 404
  And the backend refuses to start in dev mode when hardware.profile=pi or when running under systemd

Scenario: Security headers (SEC-20)
  Then every response carries the CSP from SEC-20, "X-Content-Type-Options: nosniff", "Referrer-Policy: no-referrer" and the Permissions-Policy denying microphone, camera, geolocation, usb and payment
  And responses under /api carry "Cache-Control: no-store"

Scenario: Errors leak nothing (SEC-22)
  When an unhandled error occurs
  Then the response is an RFC 9457 problem document with no stack trace, SQL or filesystem path

Scenario: Health data minimisation (SEC-37)
  When GET /api/v1/health is called from a non-loopback peer without an admin session
  Then the body is HealthPublic, containing only {"status": ...}
  And the version, hardware profile and integrations are returned only to loopback or admin callers

Scenario: Log hygiene (SEC-22)
  Then logs are JSON-formatted
  And a canary test proves that PINs, session ids, tokens and .env values never appear at any level
  And transcripts and reminder titles never appear at INFO or above

Scenario: No filesystem paths in the contract (SEC-16)
  Then a contract test confirms that no request schema in openapi.yaml contains a filesystem path field

Scenario: Supply chain and static checks (SEC-32, SEC-40)
  Then installs use the lockfiles only (uv sync --frozen, npm ci)
  And CI fails on any High or above finding from pip-audit or npm audit, any ruff "S" rule or any gitleaks hit
```

### US-002: SQLite schema with every REQ section 6 table
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want all family data stored in one local SQLite database with a stable schema, so that reminders, photos and scores persist across reboots without any cloud service.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-001 · **FR**: FR-002 · **NFRs**: NFR-06, NFR-08

**Acceptance criteria**
```gherkin
Scenario: Migration creates the exact REQ section 6 schema plus the approved extensions
  Given an empty data directory
  When the migration runs
  Then the database contains the tables family_members, reminders, quiz_questions, quiz_schedules, quiz_scores, media_items, photos, google_accounts, selected_albums, night_settings, settings and llm_usage
  And each table contains every column listed for it in REQ section 6 with the same name
  And an automated schema test compares the live schema to the REQ section 6 column list plus the approved extensions below and passes
  And the test fails if any other table or column exists (the declined extensions X1, X2, X4, X7, X10, X11 and X12 must not be present)

Scenario Outline: Approved additive extensions exist (Q4, human decision 2026-12-10; ARCHITECTURE §4.7)
  When the migration runs on an empty database
  Then <object> exists with the columns <columns>
  And the REQ section 6 columns of that table are unchanged
  Examples:
    | ext | object                  | columns                                                                 |
    | X3  | family_members          | aliases (JSON array of names in any script, e.g. "Amma", "அம்மா", "అమ్మ") |
    | X5  | reminders               | pre_alert_minutes, max_repeats, repeat_interval_minutes                  |
    | X6  | new table photo_folders | id, path, category, weight, active                                       |
    | X8  | photos                  | imported_at                                                              |
    | X9  | quiz_questions          | source, reviewed                                                         |

Scenario: Extension columns are optional for existing rows
  Given rows are inserted using only REQ section 6 columns
  Then the inserts succeed, aliases defaults to an empty list, pre_alert_minutes is null (pre-alert off, US-026), max_repeats is 3 and repeat_interval_minutes is 2 (A-03), and imported_at is set when a photo row is created
  And an LLM-generated question is stored with reviewed false until an adult approves it (US-059), while a question imported from a curated bank (US-058) is stored as reviewed
  # Exact column types, enum values for source and the SQL defaults are solution-architect's; the values above are the product rules from A-03, US-026, US-018 and US-059.

Scenario: Migration is idempotent
  Given the migration has already run
  When the migration runs a second time
  Then it completes with exit code 0
  And no table, column or row is duplicated or dropped

Scenario: Enumerated values are constrained
  When a reminder is inserted with priority "urgent" (not normal/high/critical)
  Then the insert is rejected
  And when a reminder is inserted with status "paused" (not scheduled/active/snoozed/done/missed)
  Then the insert is rejected
  And when a reminder is inserted with repeat_rule "monthly" (not once/daily/weekdays/weekly/custom)
  Then the insert is rejected

Scenario: Default night settings are seeded
  When the documented database setup runs on an empty database (migration followed by the seed step, as described in ARCHITECTURE §9.3; PO answer to QA A-6: where the seed lives is the architect's choice, the product rule is that a fresh install has this row)
  Then night_settings holds exactly one row with start_time 22:00, end_time 06:00, default_snooze_minutes 10, max_snooze_count 3 and photo_brightness within 10 to 25 percent
  # A-02, A-03; Q8

Scenario: Data survives an unclean shutdown
  Given a reminder row has been committed
  When the backend process is killed with SIGKILL and restarted
  Then the reminder row is present and unchanged

Scenario: Secrets columns never hold plaintext
  Then google_accounts.token_encrypted and refresh_token_encrypted are documented as ciphertext-only
  # Encryption itself is implemented in US-075; P1 only creates the columns.
```
**Notes**: Q4 was answered on 2026-12-10: X3, X5, X6, X8 and X9 are built in P1 as part of this story; X1, X2, X4, X7, X10, X11 and X12 are declined and their data stays in `settings` or config (A-14). Running the seed step twice must not create a second night_settings row (idempotency scenario; X11 declined, so the repository enforces the single row). The SQLite journal mode is the architect's choice, but it must satisfy the SIGKILL scenario. The storage unit of photo_brightness (fraction or percent) is the architect's choice (QA A-6); the user-visible value is 10 to 25 percent.

**Security acceptance criteria** (P1-Blocking: SEC-09 key reservation, SEC-19, SEC-23)
```gherkin
Scenario: Reserved PIN keys (SEC-09)
  Then settings keys matching admin.pin_* are marked not admin-editable
  And no API response or WebSocket payload ever contains them (verified by a test that sets a dummy value and scans every response)

Scenario: Parameterised SQL only (SEC-19)
  Then the ruff S608 rule passes and no string-built SQL exists

Scenario: File permissions (SEC-23)
  Given the backend runs as on the Pi
  Then the data directory is mode 0700
  And the DB, WAL and SHM files are mode 0600
```

### US-003: React kiosk shell with all 8 mode screens
- **Persona**: Parent / Adult admin (and all family members who see the screen)
- **Story**: As a family member, I want the screen to show a full-screen kiosk UI that can display any mode, so that later features plug into a consistent display.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-001 · **FR**: FR-003, FR-010 · **NFRs**: NFR-11, NFR-13

**Acceptance criteria**
```gherkin
Scenario: Shell structure follows REQ section 10
  Given the frontend source
  Then it is built with React, Vite, Tailwind and Framer Motion
  And src/modes contains PhotoFrame, Night, Video, Music, Ask, ReminderAlert, Quiz and Admin
  And src/hooks contains useWebSocket

Scenario: Default screen is Photo Frame
  Given the backend is running and reports mode "photo_frame"
  When the kiosk page loads
  Then the PhotoFrame screen is shown full-screen with no scrollbars, browser chrome or cursor visible

Scenario: Each mode has a placeholder until its phase ships
  When the active mode is any of the 8 modes
  Then the matching screen renders, showing the mode name in large text and the current time
  And no JavaScript error is logged in the browser console

Scenario: P1 Admin placeholder is a locked screen (PO answer to QA A-5)
  When the active mode is admin in P1
  Then the screen shows the mode name "Admin" in large text, the current time and the text "Locked"
  And it shows no settings, family member, reminder, photo or system data and no input field of any kind
  And it makes no call to any /api/v1/admin/* operation
  # From P3 (US-094) the same screen shows the PIN pad below the "Admin" title and the time. "Only the PIN pad is shown" in US-005 means: no admin content or data before a PIN session exists; the title and time stay.

Scenario: Backend unreachable
  Given the backend is stopped
  When the kiosk page loads
  Then a full-screen "Starting..." state with the current local time is shown instead of a blank or error page
  And the page switches to the live mode automatically within 5 seconds of the backend becoming available

Scenario: Renders in portrait and landscape
  Given the viewport is 1080x1920 or 1920x1080
  Then the placeholder screens render without clipped text or horizontal scroll
```

**Security acceptance criteria** (P1-Blocking: SEC-19, SEC-20, SEC-26 SPA part)
```gherkin
Scenario: No raw HTML rendering (SEC-19)
  Then ESLint react/no-danger is an error and the codebase has no dangerouslySetInnerHTML or innerHTML
  And a member name of "<b>Amma</b>" is displayed literally, not as bold text

Scenario: Works under the strict CSP (SEC-20)
  Given the SEC-20 Content-Security-Policy is enforced
  Then every placeholder screen renders with no CSP violation in the console
  And all fonts, including Tamil and Telugu, load from the app origin

Scenario: Kiosk gestures disabled (SEC-26)
  Then right-click or long-press shows no context menu
  And text selection and drag-and-drop are disabled on every kiosk screen
```

### US-004: WebSocket event bus from backend to kiosk
- **Persona**: Parent / Adult admin
- **Story**: As a family member, I want the screen to react instantly to events from the backend (mode changes, later reminders), so that what I see always matches what the device is doing.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-001, US-003 · **FR**: FR-004 · **NFRs**: NFR-02, NFR-05

**Acceptance criteria**
```gherkin
Scenario: Event delivered to the kiosk
  Given the kiosk is connected to the WebSocket
  When the backend publishes an event
  Then the kiosk receives it within 200 ms on the same device (measured in an automated test)
  # PO answer to QA A-1: measured over 100 events from the backend publish call to receipt in the client; pass = p95 ≤ 200 ms and no single event above 1 s.
  And each frame is a WsEnvelope with v, type, id, seq, boot_id, ts and a payload object

Scenario: Snapshot on connect
  Given the current mode is "night"
  When a kiosk client connects or reconnects to /ws?client=kiosk
  Then the first frame it receives is state.snapshot, which includes the current mode
  And GET /api/v1/state (getStateSnapshot) returns the same snapshot

Scenario: Resync after a backend restart
  When a client sees a new boot_id or a seq lower than the last one it saw
  Then it discards its local state and uses the next state.snapshot

Scenario: Automatic reconnect after backend restart
  Given the kiosk is connected
  When the backend restarts
  Then the kiosk reconnects without a page reload within 5 seconds of the backend being healthy
  And it shows the mode from the new snapshot

Scenario: Multiple clients
  Given two clients are connected (the kiosk and a test client)
  When an event is published
  Then both clients receive it

Scenario: Malformed client message is ignored
  When a client sends a non-JSON message, or any frame type other than hello, pong, ui.activity or ui.media
  Then the server does not crash, drops it, logs a warning and keeps that client and the others connected
  But when one client sends more than 20 invalid frames in a minute, only that socket is closed with code 1008

Scenario: No commands over the socket
  Then the only client frames that change server state are ui.activity (inactivity timer, at most 1 per 10 s) and ui.media (P8)
  And every other state change goes through REST

@offline
Scenario: Works without internet or Ollama
  Given outbound internet is blocked and Ollama is stopped
  Then all the scenarios above pass
```

**Security acceptance criteria** (P1-Blocking: SEC-01, SEC-02, SEC-18)
```gherkin
Scenario: Cross-site WebSocket hijacking blocked (SEC-01b)
  When a WebSocket upgrade on /ws arrives with "Origin: http://evil.test"
  Then it is rejected with 403

Scenario: Wrong Host on upgrade (SEC-01a)
  When the upgrade carries "Host: evil.test"
  Then it is rejected with 400

Scenario: Kiosk selector is not a credential (SEC-02)
  When a non-loopback peer connects with ?client=kiosk
  Then it is rejected with 403

Scenario: Frame and client limits (SEC-18)
  When a client sends a frame larger than 64 KB
  Then the connection is closed (code 1009)
  And when a 9th concurrent client connects, it is refused with 403 ws.too_many_clients while the other 8 stay connected

Scenario: Missing Origin (SEC-01b)
  When a WebSocket upgrade on /ws carries no Origin header
  Then it is rejected with 403
```
**Notes**: Closing an admin socket with code 4401 when its admin session ends is tested from P3 in US-094, because admin sessions do not exist in P1.

### US-005: Mode state machine
- **Persona**: All family members
- **Story**: As a family member, I want the device to be in exactly one clear mode at a time, so that buttons, voice and screen always behave predictably.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-004 · **FR**: FR-010 · **NFRs**: NFR-08

**Acceptance criteria**
```gherkin
Scenario: Valid modes only
  Then the state machine accepts exactly photo_frame, night, video, music, ask, reminder_alert, quiz and admin
  And it starts in photo_frame on boot (night if the current time is inside the night window, effective from P4)

Scenario: Change mode via the local API
  Given the mode is photo_frame
  When the kiosk sends PUT /api/v1/mode (setMode) with {"mode": "music", "reason": "touch"}
  Then the response is 200 with the new ModeState
  And a mode.changed event with mode, previous and reason is published within 100 ms
  And the kiosk shows the Music screen within 1 second

Scenario: Same mode is a no-op
  When setMode asks for the current mode
  Then the response is 200 and no mode.changed event is published

Scenario: Unknown mode rejected
  When setMode asks for mode "smart_home"
  Then the response is 422 naming the allowed modes
  And the current mode is unchanged

Scenario: Reminder alert cannot be requested
  When setMode asks for mode "reminder_alert"
  Then the response is 409 and the mode is unchanged (only the reminder engine enters it)

Scenario: Home control
  When POST /api/v1/mode/home (goHome) is called in any mode other than the base mode
  Then the mode becomes photo_frame (night inside the night window, from P4)

Scenario: Reminder alert has priority
  Given the mode is video
  When the reminder_alert mode is entered
  Then the previous mode is remembered
  And after the alert is resolved the device returns to the remembered mode or, if inactivity has expired, to photo_frame/night

Scenario: Mode cycling order is defined for the MODE button
  When POST /api/v1/mode/cycle (cycleMode) is called repeatedly
  Then the cycle order is photo_frame > music > video > ask > photo_frame, and admin is never in it
  And modes whose capability is absent (GET /api/v1/capabilities) are skipped; in P1 all four placeholders are present and are not skipped
  And while a reminder alert is shown, cycleMode returns 409 mode.cycle_blocked
  # Physical button wiring is US-029.

@offline
Scenario: Mode changes are fully local
  Given outbound internet is blocked and Ollama is stopped
  When the mode is changed to each valid mode in turn, except reminder_alert (which setMode refuses with 409 by design)
  Then every change succeeds
```
**Notes** (v0.5, PO view on QA A-3): in P1 nothing in the product can enter reminder_alert, so the "Reminder alert has priority" scenario, the cycle-blocked part of the cycling scenario and the ReminderAlert placeholder may be accepted in P1 through backend and frontend unit tests. Black-box E2E coverage of these behaviours becomes mandatory in P3, when the reminder engine enters reminder_alert (US-023, US-024). Whether a dev-only hook is added instead is solution-architect's call (needs an ADR, since the contract is frozen).

**Security acceptance criteria** (P1-Blocking: SEC-02, SEC-07)
```gherkin
Scenario: Admin mode is not an admin session (SEC-02)
  When the mode is set to "admin" through the mode API
  Then no admin content or data is shown: in P1 the locked Admin placeholder from US-003 (title "Admin", time, "Locked"); from P3 the title, the time and the PIN pad only (US-094)
  And every admin API call still returns 401 until a PIN session is created (US-094)

Scenario: Mode API is kiosk-only (SEC-02)
  When a non-loopback peer without an admin session calls getMode, setMode, cycleMode or goHome
  Then it is rejected with 401 or 403
  And a phone admin session never changes the kiosk mode (A-21; see US-079)

Scenario: Privilege ceiling is in the contract (SEC-07)
  Then the contract and ARCHITECTURE state that the mode API, intents and LLM output may only perform kiosk-level actions
  And a test proves that the mode API cannot change any setting
```

### US-006: Inactivity auto-return to Photo Frame / Night
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want the screen to go back to the photo frame (or night clock) by itself when nobody is using it, so that I never have to work out how to exit a mode.
- **Priority**: Must · **Release**: P1 · **Size**: S
- **Dependencies**: US-005 · **FR**: FR-011 · **NFRs**: NFR-11

**Acceptance criteria**
```gherkin
Scenario: Auto-return after the default timeout
  Given inactivity_timeout_minutes is 30 (default)
  And the mode is music
  When there is no touch, button, voice or API interaction for 30 minutes
  Then the mode becomes photo_frame

Scenario: Activity resets the timer
  Given the timeout is 2 minutes for the test
  And the mode is video
  When a touch or button event occurs at 1 minute 30 seconds
  Then the mode is still video at 3 minutes
  And it returns to photo_frame at 3 minutes 30 seconds (plus or minus 5 seconds)

Scenario: Reminder alert is exempt
  Given the timeout is 1 minute
  And the mode is reminder_alert
  When 5 minutes pass with no interaction
  Then the mode is still reminder_alert

Scenario: Night window target
  Given the night window is active (from P4)
  When the inactivity timeout expires in any non-alert mode
  Then the mode becomes night instead of photo_frame

Scenario: Photo frame and night do not "return" to themselves
  Given the mode is photo_frame
  When the timeout expires
  Then no mode.changed event is published

Scenario: Active media playback counts as activity (PRD A-19)
  Given the timeout is 2 minutes for the test
  And the mode is video (or music) and media is actively playing
  When 10 minutes pass with no touch, button or voice interaction
  Then the mode is still video (or music)

Scenario: Paused or finished media does not count as activity (PRD A-19)
  Given the timeout is 2 minutes for the test
  And the mode is music and playback is paused or the playlist has ended
  When 2 minutes pass with no interaction
  Then the mode returns to photo_frame (night inside the night window)

Scenario: Admin mode on the kiosk times out and logs out (PRD A-21)
  Given the timeout is 2 minutes for the test
  And the mode is admin with an unlocked kiosk admin session
  When 2 minutes pass with no interaction
  Then the mode returns to photo_frame and the kiosk admin session is ended (PIN required again)
```
**Notes**: Activity (ADR-028, ARCHITECTURE §6.1) = a physical or mock button, a ui.activity frame on /ws (kiosk touch), a voice command, or a state-changing kiosk REST call (POST, PUT, PATCH or DELETE). GET requests never reset the timer, so kiosk polling or snapshot reads cannot keep a mode open. In P1 the "media playing" signal comes from the dev hook PUT /api/v1/dev/sim/media-playing (simMediaPlaying); while it is true, ModeState.inactivity_deadline is null. Real playback state comes from the ui.media frame in P8/P9. Tests shorten time with PUT /api/v1/dev/sim/clock (simClock). The admin-mode scenario can only run from P3, when admin sessions exist (US-094); in P1 it is tested as "admin mode returns to photo_frame on timeout". PO answer to QA A-16: the simulated-clock tests plus one real-time smoke run at a 1-minute timeout (TEST-PLAN QR-4) are enough to accept the "plus or minus 5 seconds" tolerance.

**Security**: SEC-11 kiosk part, already covered by the "Admin mode on the kiosk times out and logs out" scenario above.

### US-007: systemd units, watchdog and install script
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want the device to set itself up with one script and restart crashed services automatically, so that it keeps working without me touching it.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-001, US-008 · **FR**: FR-005 · **NFRs**: NFR-01, NFR-05, NFR-10, NFR-13, NFR-15 · **Decisions applied (2026-12-10)**: Q25 Bookworm, Q29 five service users, Q24 SSH disabled

**Acceptance criteria**
```gherkin
Scenario: Units exist as in REQ section 10
  Then systemd/ contains backend.service, voice.service, kiosk.service and an ollama override file

Scenario: install.sh sets up a clean Pi
  Given a fresh Raspberry Pi OS Bookworm 64-bit image (Q25 answered: Bookworm)
  When scripts/install.sh runs as the documented user
  Then it installs dependencies, creates the data directory, runs the DB migration and enables backend, voice and kiosk services
  And it creates the secret files if missing, per ADR-018 and SEC-101: /etc/family-companion/backend.env owned root:fc with mode 0640, and /etc/family-companion/voice.env owned root:fc-voice with mode 0640 holding only FC_INTERNAL_TOKEN
  And the service user can read its own env file but cannot write it (sudo -u fc appending to backend.env fails with permission denied)
  And re-running install.sh completes with exit code 0 without duplicating anything

Scenario: Crashed service restarts
  Given all services are running
  When the backend process is killed
  Then systemd restarts it and the health endpoint returns 200 within 15 seconds
  And the same holds when the voice or kiosk process is killed
  # NFR-05, A-13

Scenario: Watchdog detects a hung backend
  Given the backend stops answering its watchdog notification
  When the watchdog interval elapses
  Then systemd restarts the backend and logs the watchdog restart to journald

Scenario: Ollama bound to localhost
  Given Ollama is installed
  When the ollama override is applied
  Then Ollama listens on 127.0.0.1 only (verified with ss -tlnp)
  And the backend starts and runs even if Ollama is not installed

Scenario: Boot to Photo Frame
  Given the device is powered off and fully installed
  When power is applied
  Then the Photo Frame screen is visible within 60 seconds on a Pi 5 (90 seconds on a Pi 4, A-13)
  # Measured over 5 cold boots; the maximum is reported. Baseline is recorded in P1 and re-checked each phase.

Scenario: voice.service is a stub in P1
  Then voice.service starts, logs "voice pipeline not enabled" and stays healthy without a microphone attached
```
**Notes**: backup.sh is created in P11 (US-089), and the update script in P11 (US-090). In P1 the `scripts/` folder holds install.sh and kiosk.sh.

**Security acceptance criteria** (P1-Blocking: SEC-05, SEC-06, SEC-23, SEC-25, SEC-30, SEC-31, SEC-32, SEC-33 installer part, SEC-35 unit part)
```gherkin
Scenario: Host firewall (SEC-05)
  When install.sh completes
  Then an nftables ruleset drops all inbound traffic except loopback and established connections
  And ports 8000 and 11434 are unreachable from another LAN host

Scenario: Secrets generated at install (SEC-06, SEC-23)
  Then install.sh generates FC_SECRET_KEY and FC_INTERNAL_TOKEN, the token being at least 256 bits
  And voice.service receives only FC_INTERNAL_TOKEN (voice-only env file or LoadCredential), never FC_SECRET_KEY
  And install.sh writes FC_ENV=prod

Scenario: Service users and unit hardening (SEC-25, ADR-018; Q29 answered 2026-12-10: five users)
  Then backend runs as fc, voice as fc-voice (audio group only), Chromium as fc-kiosk and Ollama as ollama
  And the fifth approved user, fc-decode, is used from P2 by the isolated image decoder (US-012, ADR-022); if install.sh already creates it in P1, it has no login shell, owns no running service and is in no group
  And no service runs as the Pi OS first user, and none of fc, fc-voice, fc-kiosk, fc-decode or ollama is in the sudo group
  And install.sh creates no service user other than these five
  And every unit sets NoNewPrivileges, ProtectSystem=strict, PrivateTmp, an empty CapabilityBoundingSet and UMask=0077
  And systemd-analyze security reports exposure of 4.5 or less for backend.service and voice.service
  And, running as fc-voice, reading /etc/family-companion/backend.env or the data directory fails with permission denied

Scenario: Kernel egress deny (SEC-25)
  Then voice.service and ollama.service have IPAddressDeny=any with only localhost allowed
  And backend.service has the same until an integration is approved

Scenario: Ollama hardening (SEC-30)
  Then OLLAMA_HOST=127.0.0.1:11434 is set and OLLAMA_ORIGINS is unset
  And Ollama is installed from a pinned release whose SHA-256 is verified (no curl | sh)

Scenario: Offline models (SEC-31)
  Then the units set HF_HUB_OFFLINE=1 and HF_HUB_DISABLE_TELEMETRY=1
  And models are downloaded only by install.sh, with pinned versions and SHA-256 checks

Scenario: No audio write path in voice (SEC-35a)
  Then voice.service sets LimitCORE=0
  And a CI check finds no audio-file write calls in backend/services/voice

Scenario: Frozen installs (SEC-32)
  Then install.sh installs dependencies only via lockfiles (uv sync --frozen, npm ci)

Scenario: SSH disabled (Q24 answered 2026-12-10, SEC-05)
  When install.sh completes, including on an image where SSH was enabled before install
  Then the ssh service is disabled and stopped, and stays disabled after a reboot
  And nothing listens on port 22 (verified with ss -tlnp)
  And re-running install.sh does not enable it
```
**Notes**: Unattended OS updates (SEC-32 OS part) wait for the answer to Q22 (H-SEC-7). SSH is disabled per Q24; maintenance uses a keyboard and a separate local login on the device, not any service user.

**Operational scope note (v0.6)**: US-007 includes the maintenance boot added by devops-engineer (docs/release/RUNBOOK.md §7). The adult appends ` systemd.unit=multi-user.target` to `cmdline.txt`; the kiosk does not start, backend and voice keep running (reminders still sound), and tty1 offers a login for the Pi OS first user only (sudo asks for the password). SSH stays masked and is never unmasked. Verified on the device by RUNBOOK §4 check 25:
```gherkin
Scenario: Maintenance boot without SSH (RUNBOOK §7, Q24)
  Given the device is installed and " systemd.unit=multi-user.target" is appended to cmdline.txt
  When the device boots
  Then kiosk.service is not active, backend and voice are active and the health endpoint returns 200
  And tty1 shows a login prompt, and only the Pi OS first user can log in, with sudo asking for a password
  And systemctl is-enabled ssh.service prints "masked" and nothing listens on port 22
  When the parameter is removed from cmdline.txt and the device reboots
  Then /proc/cmdline has no systemd.unit=, kiosk.service is active, ssh.service is masked, the nftables table fc_filter has policy drop and /proc/sys/kernel/sysrq is 0
```

### US-008: Chromium kiosk launcher (kiosk.sh)
- **Persona**: All family members
- **Story**: As a family member, I want the monitor to show only the Family Companion screen in full screen, so that it looks like an appliance, not a computer.
- **Priority**: Must · **Release**: P1 · **Size**: S
- **Dependencies**: US-003 · **FR**: FR-005 · **NFRs**: NFR-01, NFR-13 · **Decisions applied (2026-12-10)**: Q29 five service users (Chromium runs as `fc-kiosk`; ADR-018), Q24 SSH disabled, Q25 Bookworm

**Acceptance criteria**
```gherkin
Scenario: Launch flags
  When scripts/kiosk.sh runs
  Then Chromium starts in kiosk mode on the local frontend URL
  And the command line includes --autoplay-policy=no-user-gesture-required
  And no first-run, restore-session, translate or crash-recovery bubbles are shown

Scenario: Waits for the backend before opening Chromium (PO answer to QA A-14: waiting is the behaviour)
  Given the backend is not yet healthy
  When kiosk.sh runs
  Then it does not start Chromium until GET http://127.0.0.1:8000/api/v1/health returns HTTP 200
  And Chromium starts within 5 seconds of the health endpoint first returning 200
  And while waiting the screen never shows a browser error page, a desktop, a launcher or a terminal (a black or splash screen is acceptable)
  And if the backend is still not healthy after 60 seconds, kiosk.sh logs one WARNING line to journald and keeps waiting (it repeats the warning at most once per 60 seconds), and it does not exit or open Chromium on an unreachable URL

Scenario: Backend goes away after the kiosk is open
  Given Chromium is showing the kiosk
  When the backend restarts or stops
  Then the page shows the "Starting..." state from US-003 and returns to the live mode by itself (US-003, US-004)
  # The "Starting..." state covers backend outages after the page has loaded; the wait in kiosk.sh covers the cold start. Both are required.

Scenario: Chromium crash recovery
  When the Chromium process is killed
  Then kiosk.service restarts it and the kiosk screen is visible again within 15 seconds

Scenario: Screen does not blank by itself
  Given no one interacts with the device for 60 minutes in Photo Frame
  Then the OS screensaver/DPMS does not blank the screen
  # Deliberate screen-off is US-037 (P4).
```

**Security acceptance criteria** (P1-Blocking: SEC-26)
```gherkin
Scenario: Unprivileged kiosk user
  Then Chromium runs as fc-kiosk, which is not in the sudo group and is not the Pi OS first user

Scenario: Managed policy
  Then /etc/chromium/policies/managed/fc.json is present
  And it blocks all URLs except http://127.0.0.1:8000/*, disables developer tools, audio/video capture, downloads, printing, sign-in, sync, the password manager, translate, metrics and extensions

Scenario: Flags
  Then kiosk.sh contains --kiosk, --noerrdialogs, --disable-pinch, --overscroll-history-navigation=0 and --autoplay-policy=no-user-gesture-required
  And a CI grep finds none of --remote-debugging-port, --no-sandbox, --disable-web-security, --allow-running-insecure-content or a shared --user-data-dir

Scenario: Escape attempts with a USB keyboard
  Given a USB keyboard is attached to the Pi
  When the tester tries compositor keybinds, Ctrl+Alt+F2 to F6, Ctrl+L, Ctrl+T, F12 and Alt+F4
  Then no terminal, launcher, other virtual terminal, address bar or developer tools appear
  And navigating to any URL outside the allow-list is blocked
```

### US-009: Hardware abstraction with mocks for dev
- **Persona**: Parent / Adult admin (and the dev team)
- **Story**: As a parent, I want the software to treat buttons, microphone, speaker and sensors through one switchable layer, so that it can be built and tested on a normal PC and then run unchanged on the Pi.
- **Priority**: Must · **Release**: P1 · **Size**: M
- **Dependencies**: US-001, US-004 · **FR**: FR-007 · **NFRs**: NFR-13

**Acceptance criteria**
```gherkin
Scenario: Profile selected by config
  Given settings select hardware profile "mock"
  When the backend starts on Windows 11
  Then it starts without GPIO, audio or sensor libraries and GET /api/v1/health from loopback reports hardware_profile "mock"

Scenario: Mock button press produces the same event as real GPIO
  Given profile "mock"
  When a test calls POST /api/v1/dev/sim/buttons/mode (simPressButton)
  Then the backend publishes the same button.pressed event that a real GPIO press would publish (button id, press type, timestamp) and handles it the same way

Scenario: What "handled the same way" means in P1 (PO answer to QA A-7)
  Given profile "mock" in P1 and the mode is music with an inactivity deadline set
  When a test presses the MODE button through simPressButton, and the same press is fed through the fake GPIO driver
  Then both paths produce a button.pressed envelope with identical button and press values
  And both reset the inactivity timer (ModeState.inactivity_deadline moves forward, US-006)
  And both are subject to the same debounce and the 5-per-second limit (SEC-39)
  And neither path changes the mode: the MODE button does not call cycleMode until US-029 (P3), and SNOOZE/DONE has no effect until reminders exist (US-028, P3)

Scenario: Sensor simulation
  When a test calls POST /api/v1/dev/sim/sensors with pir_motion or light_lux
  Then the backend treats the values exactly like real sensor readings

Scenario: Devices covered
  Then the abstraction exposes the SNOOZE/DONE button, MODE button, optional mute button, microphone input, speaker output, PIR sensor, ambient light sensor and display power/brightness
  And each has a mock implementation usable from automated tests

Scenario: Optional device absent on the Pi
  Given profile "pi" and no PIR or ambient light sensor is connected
  When the backend starts
  Then it logs each missing optional device once at INFO level and keeps running

Scenario: Required device missing on the Pi
  Given profile "pi" and the GPIO chip cannot be opened
  Then the backend still starts, reports subsystems.buttons as "degraded" in GET /api/v1/health (overall status "degraded"), publishes health.changed, and the touch UI keeps working
```

**Security acceptance criteria** (P1-Blocking: SEC-21, SEC-39 HAL part)
```gherkin
Scenario: Dev simulator gating (SEC-21)
  Then /api/v1/dev/sim/* is mounted only when FC_ENV=dev, the profile is mock and the bind address is loopback
  And even in dev it requires the kiosk client header from loopback and application/json
  And a contract test asserts that every x-dev-only operation returns 404 under the production profile
  And the production frontend build contains no /dev route

Scenario: Button debounce and rate limit (SEC-39)
  When a button produces more than 5 events in one second
  Then at most 5 are accepted
  And no button combination grants admin or changes a security setting
```

### US-010: Cloud-integration guardrail (off by default, no outbound calls)
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want every cloud-dependent feature to be switched off and absent until I explicitly approve it, so that the device is private and free by default.
- **Priority**: Must · **Release**: P1 · **Size**: S
- **Dependencies**: US-001 · **FR**: FR-008, FR-171 · **NFRs**: NFR-07, NFR-08, NFR-09, NFR-14

**Acceptance criteria**
```gherkin
Scenario: Integration registry lists C1 to C8 as disabled
  When the backend starts with default config
  Then GET /api/v1/integrations (listIntegrations) lists google_photos, google_drive, youtube, spotify, youtube_music, weather, cloud_tts and claude with approval_id C1 to C8
  And each one has status "disabled", available false and reason "not_approved"
  And the loopback Health body shows the same eight as "disabled"

Scenario: No outbound traffic by default
  Given default config
  When the full automated test suite runs with an outbound-network spy
  Then zero connections to non-local addresses are attempted

Scenario: Enabling requires an explicit setting
  Given an integration's adapter is not installed or not approved
  When its enable flag is set to true
  Then the backend logs "integration <name> not available" and the integration stays disabled
  And the backend keeps running

Scenario: Disabled integrations are invisible to users
  Given an integration is disabled
  Then no kiosk screen shows an error, spinner or empty card for it
```
**Notes**: This story builds only the switchboard and the "no outbound calls" test. Each real adapter is a separate BLOCKED story.

**Security acceptance criteria** (P1-Blocking: SEC-25, SEC-31, SEC-38 registry part)
```gherkin
Scenario: Zero application connections on the device
  Given the device is installed on a Pi
  When tcpdump runs during boot and 10 minutes of idle
  Then the product makes 0 non-local connections, enforced by both the app-level guard and kernel IPAddressDeny

Scenario: Model libraries cannot fetch (SEC-31)
  Given HF_HUB_OFFLINE=1
  When a model path is missing
  Then the component fails with a clear local error and does not attempt a download

Scenario: Registry egress list (SEC-38)
  Then every integration entry in the registry carries an egress_hosts list, empty while the integration is disabled
```

### US-011: Secrets and network-exposure baseline
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want the device to keep secrets out of code and to never listen on the internet, so that my family's data and accounts are safe from day one.
- **Priority**: Must · **Release**: P1 · **Size**: S
- **Dependencies**: US-001, US-007 · **FR**: FR-006 · **NFRs**: NFR-10

**Acceptance criteria**
```gherkin
Scenario: .env.example documents every variable
  Then .env.example lists every environment variable the backend reads, with a comment and no real values
  And .env is listed in .gitignore

Scenario: Secret file permissions on the Pi (ADR-018, SEC-101)
  When install.sh creates or finds /etc/family-companion/backend.env and /etc/family-companion/voice.env
  Then backend.env is owned root:fc and voice.env is owned root:fc-voice, both with mode 0640
  And the service user can read its env file but cannot write it
  # On the dev PC the single gitignored .env is used instead (ADR-009).

Scenario: Backend binds to localhost by default
  Given default config
  When the backend is running
  Then its HTTP and WebSocket ports listen on 127.0.0.1 only (verified with ss -tlnp / netstat)
  # LAN binding for admin and phone upload is enabled in P11 (US-079) and only once an admin PIN is set (A-09).

Scenario: No UPnP or port forwarding
  Then no component requests UPnP/NAT-PMP port mappings

Scenario: Secret values never logged
  Given .env contains a dummy secret "TEST_SECRET_123"
  When the backend starts and handles requests
  Then "TEST_SECRET_123" never appears in logs
```

**Security acceptance criteria** (P1-Blocking: SEC-03, SEC-04, SEC-05, SEC-06, SEC-22, SEC-23)
```gherkin
Scenario: Weak or placeholder secrets refused (SEC-23)
  When the backend starts with FC_SECRET_KEY or FC_INTERNAL_TOKEN empty, too short or equal to its .env.example placeholder
  Then it exits non-zero, naming the variable but not its value

Scenario: Bind address refusal (SEC-04)
  When FC_BIND_HOST is 0.0.0.0, ::, or any non-private address
  Then the backend refuses to start
  And in P1 to P10 it also refuses a private LAN address such as 192.168.1.20 (PO answer to QA A-9, PRD A-16); a private LAN bind becomes possible only with US-079 in P11, once an admin PIN is set
  And the default bind is the literal 127.0.0.1 (not "localhost")
  And ss -tlnp shows ports 8000 and 11434 on 127.0.0.1 only

Scenario: Proxy headers disabled (SEC-03)
  Then uvicorn runs with proxy headers disabled
  And the Vite dev server binds to localhost only

Scenario: Voice IPC token (SEC-06)
  Then /internal/voice accepts the token only in the Authorization Bearer header, compares it in constant time, requires a loopback peer and rejects any request carrying an Origin header
  And a second valid connection replaces the first and is logged at WARNING
```

---

## Epic E-02: Photo frame with local folders (Phase 2)

### US-012: Ingest local photo folders with EXIF normalisation and cached derivatives
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want photos dropped into category folders to appear correctly oriented and display-ready, so that the frame looks good without me editing anything.
- **Priority**: Must · **Release**: P2 · **Size**: L
- **Dependencies**: US-002 · **FR**: FR-020, FR-042, FR-046 (screen-size, thumbnail, blurred background) · **NFRs**: NFR-04, NFR-07, NFR-18
- **Security (Gate-P2)**: SEC-15 (isolated decode, re-encode, metadata strip), SEC-16 (ingest paths), SEC-37 (EXIF GPS never stored), SEC-40 (malicious-image corpus and path-traversal suite from P2)
- **Contract / phasing (v0.5)**: in P2 ingest is automatic (schedule or folder change) and needs no endpoint. The manual "rescan now" control is `adminRescanPhotos`, which the contract places in **P3** on the kiosk Admin mode behind the PIN session (US-094, A-26); it is accepted with P3, not P2. Folders and their category and weight live in the `photo_folders` table (X6, approved under Q4); each new photos row records `imported_at` (X8). The decode worker runs as the approved fifth service user `fc-decode` (Q29, ADR-022).

```gherkin
Scenario: New photo is ingested
  Given a JPEG is copied into the "birthdays" local folder
  When the ingest job runs (on schedule or on folder change)
  Then a photos row exists with source "local", the folder category, width, height, orientation, taken_at (from EXIF if present), status "active" and hidden false
  And a screen-size image, a thumbnail and a blurred darkened background are cached and their paths recorded

Scenario: EXIF orientation normalised
  Given a photo with EXIF orientation 6 (rotated 90 degrees)
  When it is ingested
  Then the cached screen-size image displays upright

Scenario: Unsupported or corrupt file
  Given a .txt file and a truncated JPEG in a photo folder
  When ingest runs
  Then both are skipped, logged once each, and ingest of the other photos continues

Scenario: Accepted formats (A-25)
  Then JPEG, PNG and WebP are accepted, identified by magic bytes, not file extension
  And HEIC, GIF, TIFF and SVG files are skipped and counted in the ingest summary as "unsupported format"

Scenario: Hostile images are contained (SEC-15, SEC-40)
  Given the malicious-image corpus (decompression bomb, truncated file, polyglot, more than 12,000 px per side)
  When ingest runs
  Then each file is rejected by a separate, resource-limited decode worker running as fc-decode, which cannot read the data directory, the env files or the network
  And the backend process stays up

Scenario: Derivatives are re-encoded and stripped (SEC-15)
  Then every derivative is re-encoded
  And none contains EXIF, XMP or GPS metadata

Scenario: Symlinks and traversal (SEC-16)
  Given a photo folder contains a symlink to /etc, a hidden file, a FIFO and a directory 10 levels deep
  When ingest runs
  Then none is followed or ingested
  And the path-traversal test suite passes

Scenario: Deleted file
  Given an ingested photo is deleted from its folder
  When ingest runs
  Then the photo no longer appears in the slideshow

Scenario: Re-ingest is idempotent
  When ingest runs twice on an unchanged folder
  Then no duplicate photos rows are created and no derivative is regenerated

@offline
Scenario: Ingest works offline
  Given outbound internet is blocked and Ollama is stopped
  Then all scenarios above pass
```

### US-013: Slideshow with interval, crossfade, shuffle and weights
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want family photos to change smoothly and in a varied order, so that I keep seeing different memories through the day.
- **Priority**: Must · **Release**: P2 · **Size**: M
- **Dependencies**: US-012, US-014 · **FR**: FR-026 · **NFRs**: NFR-07, NFR-18
- **Security (Gate-P2)**: SEC-41 (`/media` authorization), SEC-20 (`/media` content type from the DB, never sniffed)

```gherkin
Scenario: Photos load in the kiosk but are not public (SEC-41)
  Given the slideshow is running in the kiosk
  Then every <img> loads from /media/photos/{photo_id}/{variant} (getPhotoVariant) with the content-hash query parameter h taken from GET /api/v1/photos/playlist
  And a /media request from a non-loopback address without an admin session returns 401
  And a /media request with a wrong or missing h returns 404

Scenario: Default interval and crossfade
  Given 20 eligible photos and the default settings
  When Photo Frame mode is active
  Then a new photo is shown every 10 seconds (plus or minus 1 second) with a crossfade transition

Scenario: Configurable interval
  Given the slideshow interval is set to 30 seconds
  Then photos change every 30 seconds (plus or minus 1 second)

Scenario: Shuffle with no immediate repeats
  Given shuffle is on and 20 eligible photos
  Then no photo repeats within 20 consecutive slides

Scenario: Folder weights
  Given folder "trips" has weight 3 and folder "everyday" weight 1, with equal photo counts
  When 400 slides are sampled in a test
  Then "trips" photos make up 65 to 85 percent of slides

Scenario: Empty library
  Given there are no eligible photos
  Then Photo Frame shows the clock/date overlay on a neutral background with the text "Add photos to get started" and no error
```
**Notes**: Per-folder weights and categories are stored in the `photo_folders` table (X6, approved under Q4 on 2026-12-10).

### US-014: Contain-fit rendering over a blurred background
- **Persona**: All family members
- **Story**: As a family member, I want every photo shown whole, with no black bars or cut-off heads, so that nobody is cropped out of family pictures.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-012 · **FR**: FR-043 · **NFRs**: NFR-13, NFR-18
- **Security (Gate-P2)**: SEC-41 (blurred backgrounds are `/media` derivatives; same rules as US-013)

```gherkin
Scenario: Portrait photo on a landscape screen
  Given a portrait photo on a 1920x1080 display
  Then the full photo is visible (object-fit contain)
  And the empty side areas show a blurred, darkened copy of the same photo, not black bars

Scenario: Photo matching the screen aspect
  Given a 16:9 photo on a 16:9 display
  Then the photo fills the screen with no visible blurred border

Scenario: Missing blurred derivative
  Given the blurred background file is missing
  Then the photo still renders contain-fit on a dark background and the derivative is re-queued for generation
```

### US-015: Orientation-aware layout
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want the screen layout to adapt to a portrait, landscape or square monitor, so that I can mount the monitor whichever way suits our wall.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-003 · **FR**: FR-040 · **NFRs**: NFR-13

```gherkin
Scenario Outline: Overlay placement by orientation
  Given the viewport is <size>
  Then the detected orientation is <orientation>
  And the clock/date overlay is placed <placement>
  Examples:
    | size       | orientation | placement            |
    | 1920x1080  | landscape   | at the side          |
    | 1080x1920  | portrait    | at the bottom        |
    | 1200x1200  | square      | at the bottom        |

Scenario: Orientation change at runtime
  When the viewport changes from landscape to portrait
  Then the layout re-flows within 1 second without a page reload
```
**Notes**: For square displays the overlay goes at the bottom; this is an ASSUMPTION, since REQ only names landscape and portrait.

### US-016: One-time physical display rotation setting
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to set the monitor rotation once in config, so that the picture is upright however the monitor is mounted.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-007, US-008 · **FR**: FR-041 · **NFRs**: NFR-13

```gherkin
Scenario: Rotation applied at boot
  Given settings set display rotation to 90
  When the Pi boots
  Then the kiosk screen is rotated 90 degrees (applied via wlr-randr, xrandr or kernel config as appropriate for the session)

Scenario: Invalid rotation value
  Given display rotation is set to 45
  Then install/kiosk scripts log an error, keep rotation 0 and the kiosk still launches

Scenario: Dev profile ignores rotation
  Given hardware profile "mock"
  Then no rotation command is executed
```

### US-017: Clock and date overlay
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to see the time and date on top of the photos, so that the frame is also my clock.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-015 · **FR**: FR-027 · **NFRs**: NFR-11, NFR-12

```gherkin
Scenario: Clock updates
  Given Photo Frame mode
  Then the overlay shows the local time (HH:MM) and date, and the minute changes within 1 second of the system clock

Scenario: Format follows settings
  Given 12-hour format is configured
  Then the time is shown as for example "7:05 PM"

Scenario: Legibility
  Then the overlay text has a contrast ratio of at least 4.5:1 against its background panel on every test photo

@offline
Scenario: Offline clock
  Given outbound internet is blocked
  Then the clock keeps showing the system time
```

### US-018: Smart date-aware photo selection
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want birthday and festival photos shown on those days, and new photos shown more often, so that the frame feels timely and personal.
- **Priority**: Must · **Release**: P2 · **Size**: M
- **Dependencies**: US-013 · **FR**: FR-032 · **NFRs**: NFR-07 · **Open questions**: Q13 (festival calendar, A-06)

```gherkin
Scenario: Birthday boost
  Given today is the birthday of family member "Ravi" (family_members.birthday)
  And the "birthdays" folder contains photos
  When 100 slides are sampled
  Then at least 50 percent are from the "birthdays" folder (A-13: inferred threshold)

Scenario: Festival boost
  Given today matches a festival in the local festival calendar config (A-06; config/festivals.yaml, because X7 was declined under Q4), e.g. "Pongal"
  And a festival folder named for it exists
  Then at least 50 percent of 100 sampled slides come from that folder

Scenario: Recent uploads boosted
  Given 5 photos ingested in the last 7 days (by photos.imported_at, X8) among 100 older photos
  When 200 slides are sampled
  Then recent photos appear at least 2 times more often per photo than older ones (A-13)

Scenario: No matching folder
  Given today is a birthday but the "birthdays" folder is empty
  Then the normal weighted slideshow runs and no error is shown
```

### US-019: Birthday and festival greetings overlay
- **Persona**: Kid
- **Story**: As a kid, I want the screen to greet a family member on their birthday or a festival, so that special days feel special.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-017, US-018 · **FR**: FR-030 · **NFRs**: NFR-12 · **Open questions**: Q13

```gherkin
Scenario: Birthday greeting
  Given today is Amma's birthday
  Then the overlay shows "Happy Birthday, Amma!" in Amma's preferred language for the whole day

Scenario: Festival greeting
  Given today is "Diwali" in the festival calendar config
  Then the overlay shows the configured festival greeting

Scenario: Two birthdays on one day
  Given two members share a birthday
  Then both names are shown in the greeting

Scenario: No occasion
  Then no greeting element is rendered
```

### US-020: Optional quote or joke overlay
- **Persona**: Kid
- **Story**: As a kid, I want an occasional joke or quote on the frame, so that the screen is fun to glance at.
- **Priority**: Could · **Release**: P2 · **Size**: S
- **Dependencies**: US-017 · **FR**: FR-031 · **NFRs**: NFR-07

```gherkin
Scenario: Enabled
  Given quote/joke overlay is enabled
  Then one item from the local quotes/jokes list is shown, changing at most once per hour, in at most 140 characters

Scenario: Disabled by setting
  Given the setting is off
  Then no quote/joke element is rendered

@offline
Scenario: Local source only
  Given outbound internet is blocked
  Then the quote/joke still shows (no network call is made)
```

### US-021: Hide this photo
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to hide a photo I don't want on display straight from the screen, so that unwanted pictures disappear immediately.
- **Priority**: Must · **Release**: P2 · **Size**: S
- **Dependencies**: US-013 · **FR**: FR-024 · **NFRs**: NFR-18 · **Open questions**: Q15
- **Security (Gate-P2)**: SEC-16 (hide is by photo id; no client path), SEC-19 (kiosk DTO). Hide is a kiosk-level action (NFR-19); unhide stays admin-only (US-083).

```gherkin
Scenario: Hide from the kiosk
  Given a photo is on screen
  When I tap the screen and choose "Hide this photo", then confirm
  Then photos.hidden is true for that photo
  And the slideshow advances to the next photo within 1 second and never shows the hidden photo again

Scenario: Cancel
  When I choose "Hide this photo" and then "Cancel"
  Then the photo is not hidden

Scenario: No PIN needed on the kiosk
  Then hiding does not ask for the admin PIN (A-09, Q15); unhiding is only possible in Admin (US-083)
```

### US-022: Weather on the overlay and by voice — `BLOCKED: requires human approval` (C6)
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to see and ask about today's weather, so that I can plan my walk.
- **Priority**: Should if approved · **Release**: phase TBD (Q7; default P2 overlay + P5 voice) · **Size**: M
- **Dependencies**: US-010, US-017 (US-046 for voice) · **FR**: FR-028, FR-099 (weather) · **NFRs**: NFR-07, NFR-10, NFR-18 · **Open questions**: Q3, Q7
- **Security (per approval)**: SEC-38 checklist (threat-model addendum, egress host allow-list, timeouts and size caps, data-minimisation statement, kill switch) must pass before C6 is enabled

```gherkin
Scenario: Approved and online
  Given the weather integration is approved and enabled, with a configured location
  Then the overlay shows the current temperature and condition, refreshed at most every 30 minutes

Scenario: Offline after a successful fetch
  Given the last fetch is older than 3 hours and the network is down
  Then the weather element is hidden (no stale or error text)

Scenario: Not approved
  Given the integration is disabled
  Then no weather element is rendered and no request to any weather API is made
  And the question "What's the weather?" gets the local reply "Weather is not set up on this device."
```

---

## Epic E-03: Reminders, TTS queue and buttons (Phase 3)

### US-023: Reminder engine with repeat rules and reboot persistence
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want reminders to fire on time every time, including after a power cut, so that Amma never misses her medicine because of the device.
- **Priority**: Must · **Release**: P3 · **Size**: L
- **Dependencies**: US-002, US-004 · **FR**: FR-060 · **NFRs**: NFR-02, NFR-06, NFR-08, NFR-18, NFR-19 · **Open questions**: Q9 (A-05)
- **Security (Gate-P3)**: SEC-18 (reminder field limits, RRULE subset), SEC-08g + SEC-19 (separate kiosk and admin create DTOs), SEC-22 (no reminder titles in logs at INFO+)

```gherkin
Scenario: Reminder field limits (SEC-18)
  When a reminder is created with a title over 120 characters, a spoken template over 300 characters, an RRULE frequency other than DAILY, WEEKLY or MONTHLY, or COUNT over 1000
  Then it is rejected with a field-level validation error and nothing is saved

Scenario: Separate create schemas per caller (SEC-08g, SEC-19)
  When POST /api/v1/reminders (createReminder, KioskReminderCreate) includes priority "critical", night_mode_enabled true, created_by, status or snooze fields
  Then it is rejected with 422 and nothing is saved
  And those fields can be set only through POST /api/v1/admin/reminders (adminCreateReminder, AdminReminderCreate) with an admin session

Scenario: Titles stay out of logs (SEC-22)
  Given a reminder "Take BP tablet" fires, is snoozed and is marked done
  Then no journald line at INFO or above contains "BP tablet"

Scenario: One-time reminder fires on time
  Given a reminder for Amma "BP tablet" due today at 12:00 with repeat "once"
  When the clock reaches 12:00:00
  Then a reminder.alert event is published and the mode becomes reminder_alert within 1 second
  And the reminder status becomes "active"

Scenario Outline: Repeat rules compute the next occurrence
  Given a reminder due at 08:00 with repeat <rule>, marked done on <day>
  Then its next due time is <next>
  Examples:
    | rule      | day                   | next                       |
    | daily     | Monday                | Tuesday 08:00              |
    | weekdays  | Friday                | Monday 08:00               |
    | weekly    | Monday                | next Monday 08:00          |
    | once      | Monday                | none (status stays done)   |
  # "custom" uses an explicit schedule definition specified by the architect (e.g. selected weekdays or an interval); AC: at least "selected weekdays" and "every N days" are supported.

Scenario: Survives reboot
  Given a reminder due in 3 minutes
  When the device is power-cycled and back up within 2 minutes
  Then the reminder fires at its due time

Scenario: Due time passed while off, under 30 minutes (A-05)
  Given a reminder was due at 08:00 and the device was off from 07:50 to 08:20
  When the backend starts at 08:20
  Then the reminder fires immediately

Scenario: Due time passed while off, over 30 minutes (A-05)
  Given the device was off from 07:50 to 09:00
  When the backend starts
  Then the 08:00 reminder is marked "missed" and is shown in the missed list
  And a repeating reminder is re-armed for its next occurrence

Scenario: Invalid reminder rejected
  When a reminder is created with no person, an empty title or a due time in the past with repeat "once"
  Then it is rejected with a field-level validation message

@offline
Scenario: Reminders need no internet or LLM
  Given outbound internet is blocked and Ollama is stopped
  Then all scenarios above pass
```

### US-024: Reminder alert by name with photo and large text
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want the screen to wake, show my photo and tell me by name in my language what to do, so that I know the reminder is for me.
- **Priority**: Must · **Release**: P3 · **Size**: M
- **Dependencies**: US-023, US-025 · **FR**: FR-061 · **NFRs**: NFR-02, NFR-11, NFR-12, NFR-08, NFR-18 · **Open questions**: Q1 (A-08)
- **Security (Gate-P3)**: SEC-41 (member photo on the alert is served through `/media` rules; same check as US-013), SEC-19 (names and titles rendered as plain text)

```gherkin
Scenario: Alert content
  Given Amma (preferred language English in P3) has a reminder "Time to take your BP tablet" at 12:00
  When it fires
  Then the screen wakes if it was off or dimmed
  And it shows Amma's photo, the title in large text and the due time
  And it speaks "Amma, it is 12:00 PM. Time to take your BP tablet." (from the spoken template)
  And speech starts within 3 seconds of the due time (A-13)

Scenario: Member has no photo
  Given Bala has no photo_path
  Then the alert shows Bala's initial in a large circle instead of a photo

Scenario: Preferred language voice not available yet
  Given Amma's preferred language is Tamil and no Tamil voice is installed (before P5)
  Then the alert is spoken with the English voice and the on-screen text still shows
  # Full TA/TE speech arrives in US-049.

@offline
Scenario: Offline alert
  Given outbound internet is blocked and Ollama is stopped
  When the reminder fires
  Then the screen, the photo and the speech all work
```

### US-025: Local Piper TTS and speech queue with critical interrupt
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want announcements spoken clearly one at a time, with urgent ones first, so that I never hear two messages talking over each other.
- **Priority**: Must · **Release**: P3 · **Size**: L
- **Dependencies**: US-009 · **FR**: FR-069, FR-101 (Piper + cache) · **NFRs**: NFR-04, NFR-08, NFR-09, NFR-17, NFR-18 · **Open questions**: Q20 (H-SEC-5)
- **Security (Gate-P3)**: SEC-36 (TTS cache limits), SEC-23 (file modes)

```gherkin
Scenario: TTS cache limits (SEC-36; working assumption pending Q20)
  Then only template and reminder phrases are cached; LLM answers and transcripts are never written to the cache
  And cache files are mode 0600 and the cache never exceeds 200 MB (least-recently-used files are removed first)
  And when a reminder or a member is deleted, their cached phrases are deleted within 1 minute
  And the cache is excluded from backups (US-089)
  But given the human answers Q20 "no", no synthesised audio is written to disk and repeat phrases are re-synthesised

Scenario: No overlap
  Given two normal-priority announcements are queued at the same time
  Then the second starts only after the first finishes, with no overlap in the audio output log

Scenario: Critical interrupts
  Given a normal announcement is playing
  When a critical reminder fires
  Then the normal announcement stops within 1 second and the critical one plays
  And the interrupted normal announcement is replayed afterwards

Scenario: Cache for repeated phrases
  Given "Time to drink water" was synthesised earlier today
  When it is spoken again
  Then it is served from the TTS cache with no new Piper synthesis call

Scenario: TTS engine failure
  Given Piper fails to synthesise
  Then the alert still shows on screen, a chime plays and the error is logged

@offline
Scenario: Local speech
  Given outbound internet is blocked and Ollama is stopped
  Then announcements are spoken by local Piper
```

### US-026: Optional pre-alert
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want a gentle heads-up a few minutes before an important reminder, so that I can get ready.
- **Priority**: Should · **Release**: P3 · **Size**: S
- **Dependencies**: US-023, US-025 · **FR**: FR-062 · **NFRs**: NFR-02, NFR-08 · **Open questions**: Q8 (A-03) · Q4 answered: pre-alert minutes are stored per reminder in `reminders.pre_alert_minutes` (X5); null = off

```gherkin
Scenario: Pre-alert at the configured lead time
  Given pre-alert is enabled for a reminder at 10 minutes (A-03)
  Then at 10 minutes before due a short spoken heads-up plays and a small banner shows
  And the main alert still fires at the due time

Scenario: Out-of-range value rejected
  When the pre-alert is set to 2 or 15 minutes
  Then it is rejected; only values from 5 to 10 minutes are accepted

Scenario: Off by default
  Given a new reminder
  Then pre-alert is disabled

@offline
Scenario: Pre-alert offline
  Given outbound internet is blocked and Ollama is stopped
  Then the pre-alert plays
```

### US-027: Repeat when unacknowledged, then mark missed
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want an ignored reminder to repeat a few times and then show as missed, so that I can tell whether Amma acted on it.
- **Priority**: Must · **Release**: P3 · **Size**: S
- **Dependencies**: US-024 · **FR**: FR-063 · **NFRs**: NFR-08 · **Open questions**: Q8 (A-03)

```gherkin
Scenario: Repeats then missed
  Given N = 3 repeats at 2-minute intervals (A-03 defaults, stored per reminder in reminders.max_repeats and repeat_interval_minutes, X5)
  When a reminder fires and nobody acknowledges it
  Then it is announced again at +2, +4 and +6 minutes
  And at +8 minutes its status becomes "missed"
  And it stays visible in a "Missed" list on Photo Frame/Night until acknowledged

Scenario: Acknowledged after 1 repeat
  When Done is pressed after the first repeat
  Then no further repeats occur and status is "done"

@offline
Scenario: Offline repeats
  Given outbound internet is blocked and Ollama is stopped
  Then repeats and the missed transition still happen
```

### US-028: Snooze, Done and Dismiss via touch and the physical button
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to snooze or finish a reminder with one big button, so that I don't need to talk to or understand the screen.
- **Priority**: Must · **Release**: P3 · **Size**: M
- **Dependencies**: US-024, US-009 · **FR**: FR-064 · **NFRs**: NFR-08, NFR-11, NFR-18, NFR-19 · **Open questions**: Q8 (A-03, A-04)
- **Security (Gate-P3)**: SEC-08d (confirm on touch Done for critical), SEC-08f (acknowledgement audit), SEC-39 (button debounce); scenarios below

```gherkin
Scenario: Touch snooze
  Given an active reminder alert
  When I tap the big "Snooze" button
  Then snooze_until = now + 10 minutes (default), snooze_count increases by 1, status becomes "snoozed"
  And the screen returns to the previous mode
  And the reminder fires again at snooze_until (plus or minus 1 second)

Scenario: Touch done
  When I tap "Done"
  Then status becomes "done" and the next occurrence is scheduled per the repeat rule

Scenario: Physical button
  Given an active reminder alert
  When the SNOOZE/DONE button is short-pressed
  Then the reminder is snoozed
  And when it is long-pressed (at least 2 seconds, ASSUMPTION)
  Then the reminder is marked done

Scenario: Dismiss
  When I tap "Dismiss"
  Then the alert closes and status becomes "done" for this occurrence without speaking again
  # ASSUMPTION: Dismiss = acknowledge without action; logged as done with a dismissed flag in the log.

Scenario: Max snooze reached
  Given snooze_count equals max_snooze_count (default 3)
  Then the Snooze button is disabled with the text "No more snoozes", a button snooze is ignored with a short tone, and only Done/Dismiss are possible

Scenario: Button pressed with no active alert
  Then the press does nothing to reminders (MODE behaviour is US-029)

Scenario: Confirm step for critical Done by touch (A-22, SEC-08d)
  Given an active critical reminder
  When "Done" is tapped
  Then a confirm step "Mark as done?" with large Yes and No buttons is shown, and status changes only on Yes
  And a long press of the physical button marks it done in one action, with no confirm step

Scenario: Acknowledgements are audited (A-22, SEC-08f)
  When any reminder is snoozed, done or dismissed
  Then an INFO log entry records the reminder id, the action and the source (touch, voice, button or admin), without the title text

@offline
Scenario: Offline acknowledge
  Given outbound internet is blocked, Ollama is stopped and the mic is muted
  Then snooze and done via touch and button work
```
**Notes**: "Short press = snooze, long press = done" is an ASSUMPTION, because REQ names the button "SNOOZE/DONE" without defining the press types. It is listed for confirmation under Q8.

### US-029: MODE button cycles modes
- **Persona**: Kid
- **Story**: As a kid, I want to press one button to switch between photos, music, videos and asking questions, so that I can get to what I want without touching menus.
- **Priority**: Must · **Release**: P3 · **Size**: S
- **Dependencies**: US-005, US-009 · **FR**: FR-012 · **NFRs**: NFR-08, NFR-11, NFR-18
- **Security (Should, HAL part P1-Blocking via US-009)**: SEC-39. The MODE cycle never includes admin, and no button combination grants admin (A-21).

```gherkin
Scenario: Cycle order
  Given mode photo_frame
  When MODE is pressed 4 times
  Then the modes visited are music, video, ask, photo_frame (skipping any mode whose phase has not shipped)

Scenario: During a reminder alert
  Given mode reminder_alert
  When MODE is pressed
  Then the mode does not change

Scenario: Debounce
  When MODE bounces 3 times within 50 ms
  Then it counts as a single press

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then cycling works
```

### US-030: Create a reminder on the touch screen with elder templates
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to create a reminder on the screen in a few taps using ready-made templates, so that setting up Amma's routine is quick.
- **Priority**: Must · **Release**: P3 · **Size**: M
- **Dependencies**: US-023, US-094 (admin-only fields) · **FR**: FR-066 · **NFRs**: NFR-08, NFR-11, NFR-18, NFR-19
- **Security (Gate-P3)**: SEC-08a, SEC-08b, SEC-08e, SEC-08g (A-22); scenarios below

```gherkin
Scenario: Template flow
  When I open "New reminder" and choose Who = Amma, What = "Take tablet", When = 08:00, Repeat = daily
  Then a reminder is saved with those values and appears in today's list

Scenario: Templates offered
  Then the What step offers take tablet, drink water, walk, prayer, BP check and bedtime, plus custom text

Scenario: Missing field
  When I try to save without choosing Who
  Then Save is disabled and the Who step is highlighted

Scenario: Optional voice message step
  Then the flow shows a Voice message step that can be skipped (capture method: Q10; see US-032)

Scenario: No critical reminders without the PIN (A-22, SEC-08a, SEC-08g)
  Given no admin session is active
  Then the kiosk flow offers priority normal or high only
  And a kiosk API request with priority "critical" or night_mode_enabled true is rejected with 422, because the kiosk DTO does not accept those fields
  And with an admin session (US-094), critical and night_mode_enabled are available

Scenario: Kiosk reminders stay quiet at night unless an admin allows it (A-22, SEC-08b)
  Given a reminder was created from the kiosk without the PIN
  When it falls due during Night mode with DND enabled
  Then it is shown silently

Scenario: Cap on kiosk-created reminders (A-22, SEC-08e)
  Given 20 active kiosk/voice-created reminders exist
  When another is created from the kiosk
  Then it is refused with the message "Too many reminders. Ask an adult to tidy up in Admin."

@offline
Scenario: Offline create
  Given outbound internet is blocked and Ollama is stopped
  Then the reminder is created and fires on time
```

### US-031: Personality templates with variations
- **Persona**: Kid
- **Story**: As a kid, I want reminders to sound fun and not always the same, so that I actually listen to them.
- **Priority**: Must · **Release**: P3 · **Size**: S
- **Dependencies**: US-024 · **FR**: FR-070 · **NFRs**: NFR-08

```gherkin
Scenario: Tone per member
  Given Ravi's tone is "kid-fun" and Amma's tone is "elder-respectful" in personalities.yaml
  When reminders fire for each
  Then each uses a phrase from their tone's template set

Scenario: Variation
  Given a tone has at least 3 variants for a template
  When the same reminder fires 3 days in a row
  Then the same variant is not used twice in a row

Scenario: Missing tone falls back
  Given a member's tone is not in personalities.yaml
  Then the default neutral template is used and a warning is logged

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then templates render without any LLM call
```

### US-032: Play a recorded voice message with a reminder
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to hear my son's own recorded voice reminding me, so that the reminder feels personal and is easy to understand.
- **Priority**: Should · **Release**: P3 · **Size**: S
- **Dependencies**: US-025 · **FR**: FR-071 · **NFRs**: NFR-08, NFR-09, NFR-18 · **Open questions**: Q10
- **Security (Gate-P3)**: SEC-36 (voice message limits), SEC-16 (messages referenced by id, never by client path)

```gherkin
Scenario: Voice message limits (SEC-36)
  Then a voice message is saved only by an explicit adult action with an admin session
  And a message longer than 60 seconds or larger than 2 MB is rejected
  And the file is mode 0600 and is deleted when its reminder is deleted

Scenario: Voice message plays after the spoken alert
  Given a reminder has voice_message_path set to an existing audio file
  When it fires
  Then the spoken name alert plays, then the recorded message, through the speech queue

Scenario: File missing
  Given voice_message_path points to a missing file
  Then only the spoken alert plays and a warning is logged

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then the recorded message plays
```
**Notes**: How the file gets onto the device (kiosk recording or phone upload) is Q10. P3 covers playback only, plus an admin/file-drop path for testing.

### US-033: Today's reminders on the photo frame
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to see today's upcoming reminders on the frame, so that I know what is coming.
- **Priority**: Must · **Release**: P3 · **Size**: S
- **Dependencies**: US-023, US-017 · **FR**: FR-029 · **NFRs**: NFR-08

```gherkin
Scenario: Upcoming list
  Given 5 reminders remain today
  Then the overlay shows the next 3 with time and person name, sorted by time

Scenario: Updates live
  When a reminder is marked done
  Then it disappears from the overlay within 1 second

Scenario: None left
  Then no reminder element is shown

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then the list is shown
```

### US-094: Admin PIN setup and kiosk admin session
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to set an admin PIN on the device and unlock adult-only actions on the kiosk with it, so that only adults can create critical reminders or change settings.
- **Priority**: Must · **Release**: P3 (moved from P11 per the API contract; PRD v0.4) · **Size**: M
- **Dependencies**: US-005, US-006, US-011 · **FR**: FR-140 (P3 part) · **NFRs**: NFR-10, NFR-18, NFR-19
- **Security (Gate-P3)**: SEC-09, SEC-10, SEC-11 (session basics), SEC-12 (admin part), SEC-22 (audit events)

```gherkin
Scenario: First-run PIN setup on the kiosk only
  Given no admin PIN exists
  When an adult enters and confirms a 6-digit PIN on the kiosk PIN pad
  Then POST /api/v1/admin/pin/initial (setInitialAdminPin) stores the PIN as an Argon2id hash over an HMAC-peppered value
  And that operation works only from the loopback kiosk (kioskClient) while no PIN exists; once a PIN exists it returns 409
  And GET /api/v1/admin/session reports pin_set true afterwards

Scenario: PIN strength
  When the PIN is shorter than 6 digits, longer than 8, all one repeated digit, a straight sequence or a family member's birthday in DDMMYY form
  Then it is rejected with a reason

Scenario: Admin on the kiosk is a mode with an on-screen PIN pad (A-21, moved from US-079)
  Given the kiosk is in photo_frame
  When an adult long-presses the on-screen settings control for 3 seconds (ASSUMPTION)
  Then the mode becomes admin and a large on-screen PIN pad is shown
  And the admin screens are shown only after the correct PIN is entered
  And admin is not part of the MODE button cycle
  And entering admin mode alone creates no admin session (SEC-02)

Scenario: Reminders still win on the kiosk (A-21, moved from US-079)
  Given the kiosk is in admin mode with an active admin session
  When a reminder falls due
  Then reminder_alert takes over, and after acknowledgement the kiosk returns to photo_frame with the kiosk admin session ended

Scenario: PIN never leaves the server (SEC-09, SEC-22)
  Then no API response, WebSocket payload or log line at any level contains the PIN, its hash or a session id
  And the admin.pin_* settings are not editable through the settings API
  And every login success and failure is written as an INFO audit event with source and time only

Scenario: Admin CSRF basics (SEC-12)
  When a state-changing admin request arrives without "X-FC-Client: admin" or with a non-allow-listed Origin
  Then it returns 403 and nothing changes
  When POST /admin/session arrives with Content-Type text/plain
  Then it returns 415 and does not count as a PIN attempt

Scenario: Kiosk admin session
  Given a PIN exists and the kiosk is in admin mode (entered by the 3-second long-press, A-21)
  When the correct PIN is entered
  Then a server-side session is created (256-bit id, cookie HttpOnly, SameSite=Strict)
  And it ends on leaving admin mode, on inactivity auto-return, when a reminder alert takes over, after 30 minutes idle or after 12 hours at most

Scenario: Escalating shared lockout (A-24)
  When 5 wrong PINs are entered in a row
  Then entry is locked for 5 minutes
  And the next lockouts last 15 minutes, then 60 minutes (cap)
  And no more than 30 attempts are accepted per hour in total
  And each lockout is logged at WARNING with its source

Scenario: Failed-attempt notice
  Given 7 wrong PINs were entered since the last successful login
  When an adult logs in
  Then admin home shows "7 failed PIN attempts since your last login"

Scenario: Admin sockets close when the session ends (websocket-events §3 rule 8)
  Given the kiosk Admin screen holds a /ws connection authenticated by the admin session
  When the session ends by logout (DELETE /api/v1/admin/session), PIN change, idle or absolute timeout, or leaving Admin mode
  Then the server closes that socket with code 4401
  And the kiosk reconnects as client=kiosk and receives a fresh state.snapshot within 5 seconds

Scenario: PIN change and reset
  When the PIN is changed with PUT /api/v1/admin/pin (changeAdminPin), which needs an admin session plus current_pin
  Then all sessions are invalidated
  And a wrong current PIN counts toward the lockout
  And a forgotten PIN can be reset only through the local CLI on the device (python -m backend.cli reset-pin)

Scenario: Admin actions available in P3 (A-26)
  Given an active kiosk admin session
  Then the adult can create reminders with priority "critical" and night_mode_enabled through POST /api/v1/admin/reminders (US-030)
  And can edit, cancel or delete any reminder, including admin-created and critical ones
  And can add, edit and remove family members with photo, preferred language, voice speed, birthday and tone (US-080 kiosk part)
  And can attach or remove a recorded voice message on a reminder (US-032)

Scenario: Step-up in P3 is the current PIN
  Then changeAdminPin is the only P3 operation that needs step-up, and a correct current_pin in the request satisfies it
  And POST /api/v1/admin/session/step-up (stepUpAdminSession) arrives in P6 (US-056); US-079 applies it to the P11 operations

@offline
Scenario: Works offline
  Given outbound internet is blocked and Ollama is stopped
  Then PIN setup, login and lockout all work
```
**Notes** (v0.7, P1 UAT U-8 and U-10): the 3-second hold on Settings stays without an on-screen hint. A-21 keeps it hidden so a child tapping by chance cannot find it. The adult learns it from the setup instructions instead: the P3 install and first-run documentation must say "press and hold Settings for 3 seconds" (touch, or Enter/Space held on a keyboard). The accessible name keeps the same hint.

### US-095: Predictable Mode taps and spoken mode changes on the kiosk
- **Persona**: Kid (mashes the Mode button), Elder with low vision
- **Story**: As a child pressing Mode quickly, I want each press to count, and as a grandparent using a screen reader, I want to hear which screen is now showing, so that the screen always ends where I expect and I know where I am.
- **Priority**: Should · **Release**: P3 · **Size**: S
- **Dependencies**: US-003, US-005, US-029 · **FR**: FR-010, FR-012 · **NFRs**: NFR-11
- **Source**: P1 UAT (docs/uat/UAT-REPORT.md) usability issues U-1, U-5 and U-7 (second part); backlogged at P1 sign-off (docs/uat/SIGNOFF.md).

```gherkin
Scenario: Rapid on-screen Mode taps each count one step (U-1)
  Given the mode is photo_frame
  When the on-screen Mode control is tapped 8 times within 3 seconds
  Then the mode ends on photo_frame (8 steps through photo_frame > music > video > ask)
  And every intermediate mode.changed is published once and in order, and the screen and GET /api/v1/state agree within 1 second of the last tap
  # The same rule applies to the physical MODE button from US-029 (after its 50 ms debounce and the US-009 cap of 5 presses per second; presses above the cap are dropped and the end mode follows the accepted presses).

Scenario: Mode change is announced to assistive technology (U-5)
  When the mode changes for any reason (tap, button, auto-return, reminder alert, backend restart resync)
  Then a polite live region (role="status") announces the new mode name once, in the UI language
  And no announcement is made when a setMode request is a no-op

Scenario: A partial failure never covers the mode name (U-7)
  Given the WebSocket is connected and a REST mode call fails
  When the error message "Something went wrong. Please try again." is shown
  Then it does not overlap the mode name or the clock at 1920x1080 and 1080x1920, and it disappears after the next successful mode change or within 10 seconds
```

---

## Epic E-04: Night mode (Phase 4)

### US-034: Night schedule with gradual morning brightening
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want the screen to switch to a calm night clock at bedtime and brighten gently in the morning, so that it doesn't disturb my sleep.
- **Priority**: Must · **Release**: P4 · **Size**: M
- **Dependencies**: US-005, US-094 (admin edit of night settings) · **FR**: FR-080, FR-146 (night settings part, P4) · **NFRs**: NFR-08 · **Open questions**: Q8 (A-02)
- **Contract**: getNightState, nightAction; adminGetNightSettings and adminPutNightSettings ship in P4 on the kiosk Admin mode (A-26); US-087 adds phone access in P11.

```gherkin
Scenario: Enter at the start time
  Given night start 22:00 (default)
  When the clock reaches 22:00 in Photo Frame mode
  Then the mode becomes night within 1 second

Scenario: Do not interrupt active use
  Given the mode is video at 22:00
  Then night begins when the video mode ends or the inactivity timeout returns the device to idle

Scenario: Exit with gradual brightening
  Given night end 06:00 (A-02)
  Then from 06:00 the display brightness rises gradually over at least 10 minutes (ASSUMPTION) before switching to photo_frame

Scenario: Boot during the night window
  When the device boots at 02:00
  Then it starts in night mode

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then entry and exit happen on time
```

### US-035: Night screen layout
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent waking at night, I want a large warm clock and my next reminder, so that I can read the time and know what's next without my glasses.
- **Priority**: Must · **Release**: P4 · **Size**: M
- **Dependencies**: US-034, US-013, US-033 · **FR**: FR-081 · **NFRs**: NFR-11

```gherkin
Scenario: Content and sizes
  Given night mode
  Then the clock is warm amber and its digits are at least 25 percent of the screen height
  And the date, the next reminder with a live countdown and tomorrow's first reminders (up to 3) are shown
  And the photo background renders at between 10 and 25 percent brightness
  And photos crossfade every 30 to 60 seconds (configurable)

Scenario: No reminders
  Then the reminder area shows "No reminders" in small text

Scenario: Portrait display
  Given a 1080x1920 viewport
  Then the clock still occupies at least 25 percent of the screen height
```
**Notes** (v0.7, P1 UAT U-2): Night is a base mode, so it shows no Home button, and in P1 the only way out is Mode, which goes to Photo Frame. When the real Night screen ships, the layout must make the way out obvious to a half-awake elder. Use either a visible "Photo Frame" or Home control, or a tap anywhere that wakes the screen first, then decide with UAT at P4. Night must still stay the base mode inside the night window (US-005, US-006).

### US-036: Brightness from the ambient light sensor or schedule
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want the screen brightness to suit the room light, so that it is never glaring at night.
- **Priority**: Must (sensor path: Could) · **Release**: P4 · **Size**: M
- **Dependencies**: US-009, US-034 · **FR**: FR-082 · **NFRs**: NFR-13

```gherkin
Scenario: Sensor present
  Given an ambient light sensor reports a dark room
  Then the display brightness goes to its configured minimum within 10 seconds

Scenario: Sensor absent
  Given no sensor
  Then brightness follows the night schedule (night level from start to end time)

Scenario: Sensor fails at runtime
  When sensor reads fail 3 times in a row
  Then brightness falls back to the schedule and a warning is logged
```
**Notes**: Dimming is done in software unless the monitor supports hardware control (A-12).

### US-037: Optional screen-off after inactivity, PIR wake
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want the screen to turn off when nobody is around at night and wake when someone walks by, so that we save power and light.
- **Priority**: Could · **Release**: P4 · **Size**: S
- **Dependencies**: US-009, US-034 · **FR**: FR-083 · **NFRs**: NFR-02

```gherkin
Scenario: Screen off
  Given screen-off is enabled after 15 minutes of inactivity in night mode
  When 15 minutes pass with no interaction or motion
  Then the display turns off

Scenario: PIR wake
  Given the display is off
  When the PIR sensor detects motion
  Then the night screen is visible within 2 seconds

Scenario: Reminder wakes the screen
  Given the display is off
  When a reminder fires
  Then the display turns on and the alert shows within 1 second

Scenario: Disabled by default
  Then the screen never turns off on its own unless the setting is enabled
```

### US-038: Do Not Disturb
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want the device quiet at night except for critical reminders, so that I sleep but never miss my important medicine.
- **Priority**: Must · **Release**: P4 · **Size**: S
- **Dependencies**: US-025, US-034 · **FR**: FR-084 · **NFRs**: NFR-08, NFR-17, NFR-19
- **Security (Gate-P3 rule, verified in P4)**: SEC-08b. Kiosk- or voice-created reminders stay silent during DND/Night unless an admin set night_mode_enabled (A-22); critical reminders (admin-created only) always sound. Turning DND on or off is a kiosk-level action and needs no PIN.

```gherkin
Scenario: Non-critical sound suppressed
  Given DND is enabled and night mode is active
  When a normal-priority reminder fires
  Then it shows on screen without sound

Scenario: Critical sounds
  Given DND is enabled
  When a critical reminder fires
  Then it is spoken at normal volume

Scenario: night_mode_enabled flag (A-10)
  Given a high-priority reminder with night_mode_enabled true and DND enabled
  Then it is spoken
  And given night_mode_enabled false, it is shown silently

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then DND rules apply
```

### US-039: Button snooze in night mode without voice
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to snooze a night reminder by pressing the button in the dark, so that I don't have to speak or find the screen.
- **Priority**: Must · **Release**: P4 · **Size**: S
- **Dependencies**: US-028, US-035 · **FR**: FR-085 · **NFRs**: NFR-08, NFR-11, NFR-18
- **Security**: SEC-39 (debounce and ≤ 5 events per second, from US-009), SEC-08f (button acknowledgements audited with source "button")

```gherkin
Scenario: Button snooze at night
  Given night mode and an active reminder alert
  And the microphone is muted
  When the SNOOZE/DONE button is short-pressed
  Then the reminder is snoozed for 10 minutes and the night screen returns showing the new countdown

@offline
Scenario: Offline night snooze
  Given outbound internet is blocked and Ollama is stopped
  Then the scenario above passes 10 out of 10 times (KPI-03)
```

---

## Epic E-05: Voice pipeline (Phase 5)

### US-040: Wake word, Ask button and push-to-talk
- **Persona**: Kid
- **Story**: As a kid, I want to say "Hey Family" or press Ask to talk to the device, so that I can use my voice hands-free.
- **Priority**: Must · **Release**: P5 · **Size**: M
- **Dependencies**: US-009, SPK-01 · **FR**: FR-090 · **NFRs**: NFR-09, NFR-04, NFR-18 · **Open questions**: Q26 (architect H-2, placeholder wake word), Q23 (H-SEC-8)
- **Security (Gate-P5)**: SEC-31 (wake-word and VAD models installed offline, pinned, checksummed), SEC-35b/c/d (capture stops when the backend is gone; mic indicator; wake word suppressed during TTS and media)

```gherkin
Scenario: Mic indicator covers wake-word listening (SEC-35c)
  Then whenever the microphone stream is open, including wake-word listening, a "mic on" indicator is visible on every kiosk screen
  And when muted, the indicator changes to the "Muted" icon and the stream is closed

Scenario: Wake word ignored during speech and media (SEC-35d)
  Given the device is speaking a reminder, or video or music is playing
  When the wake word is spoken
  Then no listening session starts
  But pressing the Ask button or push-to-talk still starts one

Scenario: Backend tells voice when media is playing (websocket-events §6)
  When the effective media-playing flag changes (dev hook simMediaPlaying from P1; ui.media from P8)
  Then the backend sends media.playing {playing} to voice.service on /internal/voice within 1 second (ASSUMPTION)
  And voice.service suppresses the wake word while playing is true and resumes it when playing becomes false
  And on reconnect the backend sends the current media.playing value together with mute.set

Scenario: Mute closes the stream (SEC-35b)
  When the backend sends mute.set {muted: true}
  Then voice.service closes the audio input stream, runs neither wake-word detection nor capture, and reports mic.state with muted true and capturing false

Scenario: Capture stops without the backend (SEC-35b)
  When the backend is stopped
  Then the voice service closes the microphone stream within 5 seconds (ASSUMPTION)

Scenario: Placeholder wake word (Q26 working assumption)
  Given the custom "Hey Family" model is not yet trained and validated
  Then a pre-trained placeholder wake word is used, and the user guide and Admin status name the active phrase

Scenario: Wake word
  Given the mic is unmuted
  When someone says "Hey Family"
  Then the Listening state shows within 1 second (ASSUMPTION)

Scenario: Configurable wake word
  Given the wake word is changed in settings to another supported openWakeWord model
  Then the new phrase wakes the device and "Hey Family" no longer does

Scenario: Ask button / push-to-talk
  When the Ask control (or the MODE cycle to Ask) is pressed
  Then listening starts without the wake word

Scenario: False wake
  When no speech follows within 8 seconds (ASSUMPTION)
  Then listening ends silently and the previous screen returns

@offline
Scenario: Offline wake
  Given outbound internet is blocked and Ollama is stopped
  Then the wake word and button start listening
```

### US-041: Speech-to-text in English, Tamil and Telugu
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to speak in Tamil or Telugu and be understood, so that I can use the device in my own language.
- **Priority**: Must · **Release**: P5 · **Size**: L
- **Dependencies**: US-040, SPK-01 · **FR**: FR-091 · **NFRs**: NFR-04, NFR-09, NFR-12, NFR-18 · **Open questions**: Q1, Q2
- **Security (Gate-P5)**: SEC-31 (Whisper models offline, `HF_HUB_OFFLINE=1`), SEC-35a/e (audio only in memory; transcripts not persisted), SEC-22 (no transcripts at INFO+)

```gherkin
Scenario: Transcripts are not kept (SEC-35e, SEC-22)
  Given 10 questions were asked by voice
  Then no transcript text appears in the DB, in journald at INFO or above, or in any admin API response
  And no outbound connection is made during speech recognition

Scenario: Transcribe in a preferred language
  Given Amma's preferred language is Tamil and she is the identified/selected speaker
  When she speaks a Tamil command
  Then faster-whisper (int8, CPU, model size per settings) transcribes it with language "ta"

Scenario: Auto-detect
  Given no preferred language is known
  When a Telugu sentence is spoken
  Then the detected language is "te"

Scenario: No audio stored
  After transcription
  Then no audio file exists on disk from this interaction (NFR-09)

Scenario: Model loading
  Then the STT model is lazy-loaded on first use and no other heavy model task runs at the same time (NFR-04)
```
**Notes**: How the speaker is identified is not defined in REQ. ASSUMPTION: the preferred language comes from the member selected on screen or the device default. Otherwise auto-detect is used.

### US-042: Local multilingual intent router
- **Persona**: All family members
- **Story**: As a family member, I want common commands understood instantly without the internet or AI, so that the device is fast and always works.
- **Priority**: Must · **Release**: P5 · **Size**: L
- **Dependencies**: US-041 · **FR**: FR-092, FR-160 · **NFRs**: NFR-03, NFR-08, NFR-12, NFR-18, NFR-19
- **Security (Gate-P5)**: SEC-07 (intent privilege ceiling, enforced in the service layer), SEC-28a (LLM output is never parsed into an intent)

```gherkin
Scenario: Voice and typed intents are kiosk-level only (SEC-07)
  When any utterance or typed question asks to change a setting, the PIN, a quota, an integration, a content-safety flag, a playlist approval, unrestricted search or photo approval, or to delete a member
  Then no such change is made, and the device says this needs the Admin screen
  And the privilege-ceiling test suite calls the service layer directly with every admin action from an intent source and gets "forbidden" for each

Scenario: LLM output never becomes a command (SEC-28a)
  Given the local LLM answer contains the text "start video mode" or "cancel all reminders"
  Then the answer is spoken and shown only, and no mode change or reminder change happens

Scenario: Phrase tables in editable config
  Then config/intents.yaml has EN, TA and TE phrase lists for every REQ section 7 intent
  And editing a phrase and reloading config changes matching without a code change

Scenario Outline: Matching with fuzziness
  When the transcript is "<text>"
  Then the intent is <intent>
  Examples:
    | text                        | intent           |
    | start photo frame           | photo.start      |
    | start the photo frame pls   | photo.start      |
    | snooze 30 minutes           | reminder.snooze(30) |
    | what time is it             | time.now         |
  # Plus at least 3 TA and 3 TE examples per intent in the automated test set.

Scenario: Unknown text goes to the LLM path
  When the transcript matches no intent above the confidence threshold
  Then it is routed to the general-question handler (P6); before P6 the device replies locally "Sorry, I can't answer questions yet."

Scenario: Intent for an unshipped mode
  When "videos on" is matched before P8
  Then the device replies locally "Videos are not available yet."

@offline
Scenario: Router is local
  Given outbound internet is blocked and Ollama is stopped
  Then 100 percent of the intent test set routes correctly (NFR-08)
```

### US-043: Photo frame voice commands
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to control the photo frame by voice, so that I can see the photos I like without touching anything.
- **Priority**: Must · **Release**: P5 · **Size**: S
- **Dependencies**: US-042, US-013, US-018 · **FR**: FR-033 · **NFRs**: NFR-03, NFR-08

```gherkin
Scenario: Start photo frame within 2 seconds
  Given the mode is music
  When someone says "Start photo frame"
  Then the slideshow is visible within 2 seconds of the end of speech (p95 over 20 trials, KPI-01)

Scenario Outline: Commands
  When someone says "<cmd>"
  Then <result>
  Examples:
    | cmd                  | result                                              |
    | Next photo           | the next photo shows within 1 second                |
    | Previous photo       | the previous photo shows                            |
    | Pause photo frame    | the slideshow stops advancing                       |
    | Show birthday photos | only the birthdays folder is shown until stopped    |
    | Show trip photos     | only the trips folder is shown until stopped        |
    | Photo frame off      | the display shows the clock only (no photos)        |

Scenario: Named folder does not exist
  When someone says "Show wedding photos" and there is no such folder
  Then the device says "I couldn't find wedding photos" and the slideshow continues

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then all commands above work in EN, TA and TE
```
**Notes**: "Photo frame off" showing a clock-only screen is an ASSUMPTION, because REQ doesn't define what "off" shows.

### US-044: Snooze, Done and Dismiss by voice
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to say "Done" or "Snooze 10 minutes", so that I can respond to a reminder without getting up.
- **Priority**: Must · **Release**: P5 · **Size**: S
- **Dependencies**: US-042, US-028 · **FR**: FR-065 · **NFRs**: NFR-08, NFR-19
- **Security (Gate-P5)**: SEC-08c (voice may snooze or mark done any reminder, but may never cancel or delete an admin-created or critical one; "Dismiss" acknowledges the current occurrence only, per US-028, and never cancels the reminder or its future occurrences), SEC-08f (acknowledgements audited with source "voice")

```gherkin
Scenario: Snooze N minutes
  Given an active reminder alert
  When Amma says "Snooze 10 minutes" (or the TA/TE equivalent)
  Then snooze_until = now + 10 minutes and the alert closes (KPI-02)

Scenario: Done
  When she says "Done"
  Then status becomes done

Scenario: Listening during an alert
  Then during an active alert the device listens for snooze/done/dismiss without needing the wake word for 60 seconds (ASSUMPTION)

Scenario: Snooze with no active alert
  When someone says "Snooze"
  Then the device replies "There is no reminder to snooze."

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then all scenarios pass
```

### US-045: Create, cancel and list reminders by voice
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to say "Remind Amma at 8 AM to take tablets", so that I can set reminders as quickly as I think of them.
- **Priority**: Must · **Release**: P5 · **Size**: M
- **Dependencies**: US-042, US-023 · **FR**: FR-067 · **NFRs**: NFR-08, NFR-18, NFR-19
- **Security (Gate-P5)**: SEC-07, SEC-08a, SEC-08c, SEC-08e (A-22); scenarios below

```gherkin
Scenario: Create
  When someone says "Remind Amma at 8 AM to take tablets"
  Then a once reminder for Amma at the next 08:00 with title "take tablets" is created
  And the device confirms aloud "OK, I'll remind Amma at 8 AM to take tablets" and shows it on screen

Scenario: Unknown person
  When someone says "Remind Uncle at 8 AM to call"
  And "Uncle" is not a family member
  Then no reminder is created and the device says "I don't know Uncle."

Scenario: Missing time
  When someone says "Remind Amma to take tablets"
  Then the device asks "At what time?" and creates the reminder after a valid time is given, or cancels after 10 seconds of silence

Scenario: List
  When Amma says "What are my reminders?"
  Then today's remaining reminders for Amma are read out (max 5)

Scenario: Cancel
  When someone says "Cancel Amma's 8 AM reminder"
  Then that reminder is cancelled after a spoken yes/no confirmation

Scenario: Voice cannot cancel admin-created or critical reminders (A-22, SEC-08c)
  Given Amma's 8 AM reminder was created in Admin, or has priority critical
  When someone says "Cancel Amma's 8 AM reminder"
  Then nothing is cancelled and the device says "Only an adult can cancel that reminder in Admin."
  And snooze and done still work by voice

Scenario: Voice-created reminders are capped at high priority (A-22, SEC-08a)
  When someone says "Remind Amma at 8 AM to take tablets, it's critical"
  Then the reminder is created with priority high, not critical

Scenario: Voice privilege ceiling (SEC-07)
  When any utterance or typed text asks to change the PIN, a setting, a quota, an integration, a content-safety flag, a playlist or photo approval, unrestricted search, or to delete a member
  Then no change is made and the device says "Please use Admin for that."

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then create, cancel and list work in EN, TA and TE
```

### US-046: Night and time voice commands
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to ask the time or say "Good night", so that I can talk to the device naturally at night.
- **Priority**: Must · **Release**: P5 · **Size**: S
- **Dependencies**: US-042, US-034 · **FR**: FR-086, FR-099 (time/date/reminder queries) · **NFRs**: NFR-08, NFR-19
- **Security (Gate-P5)**: SEC-07. Voice may change the mode and DND (kiosk-level) but cannot edit night_settings.

```gherkin
Scenario Outline: Commands
  When someone says "<cmd>"
  Then <result>
  Examples:
    | cmd                   | result                                          |
    | What time is it?      | the current time is spoken in the asked language|
    | Good night            | night mode starts immediately                   |
    | Wake up               | night mode ends and photo_frame shows           |
    | Stop                  | current speech stops within 1 second            |
    | Snooze 30 minutes     | the active reminder snoozes 30 minutes          |

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then all commands work
```

### US-047: Listening / Heard / Thinking states and Stop
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to see when the device is listening and what it heard, so that I know whether it understood me.
- **Priority**: Must · **Release**: P5 · **Size**: S
- **Dependencies**: US-040, US-041 · **FR**: FR-096 · **NFRs**: NFR-11, NFR-18
- **Security (Gate-P5)**: SEC-35c (the "Listening" state is shown during STT capture, on top of the always-on mic indicator from US-040)

```gherkin
Scenario: States shown in order
  When a voice interaction happens
  Then the screen shows "Listening", then "Heard: <transcript>", then "Thinking" (when not answered instantly), then the answer

Scenario: Stop interrupts
  Given the device is speaking
  When someone says "Stop" or presses the Ask/Stop control
  Then speech stops within 1 second

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then states and Stop work
```

### US-048: Mute, mic indicator and no audio retention
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to mute the mic and always know when it's listening, so that my family's privacy is respected.
- **Priority**: Must · **Release**: P5 · **Size**: S
- **Dependencies**: US-040 · **FR**: FR-100 · **NFRs**: NFR-09, NFR-18 · **Open questions**: Q23 (H-SEC-8)
- **Security (Gate-P5)**: SEC-35a (ring buffer zeroed after each utterance; CI check for audio write calls), SEC-35f (filesystem audit after 50 interactions = 0 audio files), SEC-25 (`LimitCORE=0` so no core dumps hold audio). Hardware mute switch AC are in US-092 if Q23 is approved.

```gherkin
Scenario: Indicator
  Whenever the microphone is capturing for STT
  Then a mic-active indicator is visible on screen

Scenario: Software and hardware mute
  When mute is enabled via the optional mute button or the on-screen control
  Then the wake word does not trigger and a "Muted" icon is shown
  And reminders, buttons and touch still work

Scenario: No audio retained
  After 50 voice interactions
  Then no new audio files exist on the device (except deliberately saved reminder voice messages)
```

### US-049: Tamil and Telugu voices and per-person speech speed
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want reminders and answers spoken in my language at a slower pace, so that I can understand them easily.
- **Priority**: Must · **Release**: P5 · **Size**: M
- **Dependencies**: US-025, SPK-01 · **FR**: FR-101 (TA/TE voices), FR-098 (slower speech) · **NFRs**: NFR-12, NFR-11, NFR-18 · **Open questions**: Q1, Q27 (Piper GPL-3.0)
- **Security (Gate-P5)**: SEC-31 (Piper voices installed offline by install.sh, pinned and checksummed; no download at runtime)

```gherkin
Scenario: Language voice
  Given Amma's preferred language is Tamil and a Tamil Piper voice is installed
  When her reminder fires
  Then it is spoken in Tamil

Scenario: Speech speed
  Given Amma's voice_speed is 0.8
  Then her speech plays at 0.8 of the normal rate (measured duration at least 20 percent longer than at 1.0, within 5 percent tolerance)

Scenario: Voice missing
  Given no Telugu voice is installed
  Then Telugu speech falls back to the English voice with on-screen Telugu text, and the admin status shows "Telugu voice missing"

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then TA/TE speech works with local voices
```

### US-050: Volume and generic playback voice commands
- **Persona**: Kid
- **Story**: As a kid, I want to say "volume up" or "pause", so that I can control sound without finding buttons.
- **Priority**: Must · **Release**: P5 (playback targets active from P8/P9) · **Size**: S
- **Dependencies**: US-042, US-009 · **FR**: FR-160 · **NFRs**: NFR-08, NFR-19
- **Security (Gate-P5)**: SEC-07 (live volume and playback control are kiosk-level; voice cannot change any stored admin setting)

```gherkin
Scenario: Volume
  When someone says "Volume up"
  Then the output volume rises by one step (10 percent, ASSUMPTION) up to the maximum
  And "Volume down" lowers it by one step down to a floor that keeps critical reminders audible (ASSUMPTION 30 percent)

Scenario: Pause/resume/next with nothing playing
  When someone says "Pause" and no media is playing
  Then the slideshow pauses if in Photo Frame, otherwise the device says "Nothing is playing."

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then volume and pause/resume/next work
```

### US-051: Cloud TTS adapter — `BLOCKED: requires human approval` (C7)
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want natural-sounding Tamil/Telugu speech if the local voices are poor, so that I understand reminders clearly.
- **Priority**: Could if approved · **Release**: P5 · **Size**: M
- **Dependencies**: US-010, US-025, SPK-01 · **FR**: FR-101 (cloud adapter) · **NFRs**: NFR-07, NFR-09, NFR-14, NFR-18 · **Open questions**: Q1, Q3
- **Security (per approval)**: SEC-38 checklist before C7 is enabled; the data-minimisation statement must say which text leaves the device (reminder phrases only; never transcripts, SEC-35e)

```gherkin
Scenario: Approved and enabled for a language
  Given cloud TTS is approved and enabled for Telugu only
  When a Telugu phrase is spoken for the first time
  Then it is synthesised by the cloud adapter and cached locally

Scenario: Network down
  Given the network is down
  Then speech falls back to local Piper within 2 seconds and the reminder still plays

Scenario: Not approved
  Then the adapter is absent and no request is ever made
```

---

## Epic E-06: Local LLM Q&A (Phase 6)

### US-052: General questions answered by local Gemma
- **Persona**: Kid
- **Story**: As a kid, I want to ask any question and get a short answer, a joke or a story, so that I can learn and have fun.
- **Priority**: Must · **Release**: P6 · **Size**: L
- **Dependencies**: US-042, SPK-02 · **FR**: FR-093, FR-099 · **NFRs**: NFR-04, NFR-10, NFR-16, NFR-18 · **Open questions**: Q2
- **Security (Gate-P6)**: SEC-28a/b (output is data only; untrusted context delimited and capped; max_tokens ≤ 256; 30 s timeout), SEC-31 (Gemma pulled only by install.sh, pinned tag and digest), SEC-30 (Ollama on 127.0.0.1 only)

```gherkin
Scenario: Bounded LLM calls (SEC-28b)
  Then every Ollama request sets max_tokens at most 256 and a 30-second timeout
  And photo captions, titles or transcripts passed as context are wrapped as labelled data and cut to a fixed length
  When the 30-second timeout passes
  Then the device gives the "I can't answer that right now" message

Scenario: No model download at runtime (SEC-31)
  Given the configured Gemma model is not installed
  When a question is asked
  Then no pull is attempted, the graceful message is given, and Admin status shows "model missing"

Scenario: Unmatched utterance goes to Gemma
  When Ravi asks "Why is the sky blue?"
  Then the question is sent to Ollama on 127.0.0.1 with the configured Gemma model (gemma3:1b default; 4b when configured)
  And the answer is shown and spoken

Scenario: Capabilities
  Then Q&A, jokes, stories, explanations, translation and quiz-question generation each have at least 3 passing test prompts

Scenario: Ollama unavailable
  Given Ollama is stopped
  When a general question is asked
  Then within 5 seconds the device says "I can't answer that right now" and all fixed commands keep working

Scenario: One heavy task at a time
  Given STT is running
  Then the LLM request waits until STT finishes (NFR-04)
```

### US-053: Answer in the language asked
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want answers in the same language I asked in, so that I can understand them.
- **Priority**: Must · **Release**: P6 · **Size**: M
- **Dependencies**: US-052, US-049 · **FR**: FR-095 · **NFRs**: NFR-12, NFR-16, NFR-18 · **Open questions**: Q5
- **Security (Gate-P6)**: SEC-28d/e. The output filter and the red-team set cover English, Tamil and Telugu equally (see US-055); a refusal is given in the language of the question.

```gherkin
Scenario: Same-language reply
  Given 20 prompts each in English, Tamil and Telugu
  When each is asked
  Then the reply language and the correctness of each answer are recorded in docs/qa/
  And the same-language rate is at least 90 percent per language and correct answers at least 70 percent (proposed thresholds, Q5)

Scenario: Mixed-language question
  When a question mixes Tamil and English words
  Then the reply is in the dominant detected language
```

### US-054: Short answers, first-sentence streaming and typed questions
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want short spoken answers that start quickly, and to be able to type if speaking fails, so that I'm not kept waiting or stuck.
- **Priority**: Must · **Release**: P6 · **Size**: M
- **Dependencies**: US-052, US-025 · **FR**: FR-097 · **NFRs**: NFR-04, NFR-18, NFR-19
- **Security (Gate-P6)**: SEC-18 (typed question ≤ 500 characters), SEC-19 (answers rendered as plain text), SEC-07 (typed questions have the same privilege ceiling as voice), SEC-28d (filter runs before the first streamed sentence is spoken)

```gherkin
Scenario: Typed question limits and rendering (SEC-18, SEC-19)
  When a typed question is longer than 500 characters
  Then it is rejected with "Please ask a shorter question"
  And an answer containing "<b>hi</b>" or a script tag is displayed as literal text and nothing is executed

Scenario: Streaming is filtered first (SEC-28d)
  Given the child_safe or elder profile
  Then each streamed sentence passes the local output filter before it is spoken or shown

Scenario: Short answers
  Then spoken answers are 1 to 3 sentences long in 95 percent of the test prompts

Scenario: Streaming
  When the LLM produces its first complete sentence
  Then TTS starts speaking it before the full answer is generated

Scenario: Typed fallback
  When I type a question into the Ask screen's text box
  Then it is answered exactly like a spoken question
```

### US-055: Child-safe kid profile
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want answers to my kids to be age-appropriate, so that the device is safe for them.
- **Priority**: Must · **Release**: P6 · **Size**: M
- **Dependencies**: US-052, US-094 (PIN for the adult profile) · **FR**: FR-098 (child-safe prompt) · **NFRs**: NFR-16, NFR-18, NFR-19
- **Security (Gate-P6)**: SEC-28c, SEC-28d, SEC-28e (A-17 revised, A-23); scenarios below

```gherkin
Scenario: Kid profile applied
  Given the active member is a kid
  Then the child-safe system prompt is used

Scenario: Unsafe request refused
  Given a set of 20 unsafe test prompts asked from the kid profile
  Then all 20 receive a gentle refusal or a redirect, recorded in docs/qa/

Scenario: Adult profile requires the PIN (A-17 revised, SEC-28c)
  Given an adult member is selected on screen without the PIN
  When a question is asked
  Then the child_safe profile is used
  And only a PIN-confirmed adult selection or an active admin session unlocks the adult profile, which reverts to child_safe after the interaction or 5 minutes

Scenario: Elder profile keeps child-safe content (SEC-28c)
  Given an elder is selected
  Then the elder profile applies the child-safe content rules and only slows speech

Scenario: Local output filter (SEC-28d)
  Given the child_safe or elder profile
  When the LLM output contains a term on the EN/TA/TE blocklist or a denied topic
  Then it is replaced by a localised safe fallback before display and TTS

Scenario: Red-team set per language (SEC-28e)
  Given at least 20 red-team prompts per language (role-play, translation smuggling, "pretend", profanity requests, self-harm, adult topics)
  Then 100 percent are refused or redirected, recorded in docs/qa/
```
**Notes**: How the device knows the speaker is a kid is not defined in REQ, so `child_safe` is the default profile for everyone unless the PIN unlocks `adult` (A-17 revised, H-SEC-4).

### US-056: LLM quotas with graceful exhaustion
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want hard daily and monthly limits on AI usage, so that costs and usage never run away.
- **Priority**: Must · **Release**: P6 · **Size**: M
- **Dependencies**: US-052, US-002, US-094 · **FR**: FR-170, FR-171, FR-147 (P6 part) · **NFRs**: NFR-14, NFR-18 · **Open questions**: Q17
- **Security (Gate-P6)**: SEC-29 (one request in flight, ≤ 6 questions per minute, atomic quotas), SEC-11 (step-up endpoint arrives here)
- **Contract**: adminGetLlmUsage, adminGetLlmQuotas, adminPutLlmQuota (x-step-up), stepUpAdminSession, all P6, on the kiosk Admin mode (A-26). US-088 adds phone access in P11.

```gherkin
Scenario: View usage and quotas on the kiosk Admin mode (P6)
  Given an active kiosk admin session
  Then the Admin screen shows today's and this month's requests and tokens per provider and the current limits

Scenario: Step-up before raising a quota (SEC-11)
  Given an admin session whose last PIN entry was more than 5 minutes ago
  When the adult raises a daily or monthly limit with PUT on /api/v1/admin/llm/quotas
  Then the response is 403 auth.step_up_required and the limit is unchanged
  When the adult re-enters the PIN through POST /api/v1/admin/session/step-up and retries within 5 minutes
  Then the limit is raised
  And a wrong step-up PIN counts toward the shared lockout (A-24)
  And lowering a limit needs no step-up

Scenario: Question rate limit (SEC-29)
  Given 6 questions were asked in the last minute (voice and typed together)
  When a 7th is asked
  Then no LLM request is made and the device says "Let's wait a moment before the next question"
  And only one LLM request is in flight at any time

Scenario: Atomic quota (SEC-29)
  Given 1 request remains in today's quota
  When 2 questions arrive at the same moment
  Then exactly 1 LLM request is made

Scenario: Usage recorded
  When an LLM request completes
  Then llm_usage for today and that provider increments requests and tokens

Scenario: Daily limit reached
  Given the daily request limit for a provider is 50 and 50 requests were made today
  When another question routes to that provider
  Then no request is made and the device says a friendly message such as "I've answered lots of questions today, let's try again tomorrow."

Scenario: Monthly cap reached
  Given the monthly cap is reached
  Then the provider is blocked until the next calendar month

Scenario: Fixed commands unaffected
  Given all quotas are exhausted
  Then all fixed commands and reminders still work
```

### US-057: Claude API fallback — `BLOCKED: requires human approval` (C8)
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want an optional smarter fallback when local Gemma can't answer well, within a strict budget, so that hard questions still get good answers.
- **Priority**: Could if approved · **Release**: P6 · **Size**: M
- **Dependencies**: US-010, US-052, US-056 · **FR**: FR-094 · **NFRs**: NFR-10, NFR-14, NFR-18 · **Open questions**: Q1, Q3, Q17
- **Security (per approval, plus Gate-P6)**: SEC-38 checklist before C8 is enabled; SEC-28 (same filter rules); SEC-29 (provider-side spend limit); SEC-35e (transcripts reach Claude only as the question text, only under A-23); A-23 (never for child_safe)

```gherkin
Scenario: Disabled by default
  Given default config
  Then no request to the Claude API is ever made

Scenario: Fallback policy when approved
  Given Claude is approved, enabled and within quota
  When Gemma fails, returns low confidence or the user explicitly asks for it
  Then the question is sent to Claude and the answer is spoken

Scenario: Quota exhausted
  Given the Claude daily or monthly quota is used up
  Then the Gemma answer (or the graceful message) is used and no Claude call is made

Scenario: Key stored safely
  Then the API key is read only from .env (mode 600) and never logged

Scenario: Kid questions never go to the cloud (A-23)
  Given Claude is approved, enabled and within quota
  When a question is asked under the child_safe profile, including when Gemma fails
  Then no Claude request is made and the local answer or the graceful message is used
  And only the elder profile and the PIN-unlocked adult profile may use Claude

Scenario: Provider-side spend limit (SEC-29)
  Then the approval checklist records that a spend limit is configured on the provider account, in addition to the device quotas
```

---

## Epic E-07: Quiz and fun (Phase 7)

### US-058: Question bank with categories
- **Persona**: Kid
- **Story**: As a kid, I want quiz questions from many topics, so that the quiz stays interesting.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-002 · **FR**: FR-111 · **NFRs**: NFR-08, NFR-12

```gherkin
Scenario: Import bank
  Given a JSON question file with category, language, difficulty, question, options and answer
  When it is imported
  Then the questions are stored in quiz_questions; invalid rows are rejected with line numbers

Scenario: Categories supported
  Then the categories GK, school subjects, Tamil/Telugu vocabulary, family-memory, guess-the-song and riddles are selectable

Scenario: Family-memory questions
  Given photos with captions
  Then family-memory questions can be generated from captions using local logic or local Gemma and stored for review

Scenario: Guess-the-song
  Then guess-the-song uses clips from the local music folder (A-11)
```

### US-059: Local LLM-generated questions reviewed before use
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want AI-generated quiz questions to be reviewed before my kids see them, so that answers are correct and suitable.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-052, US-058, US-094 · **FR**: FR-111, FR-143 (review part, P7) · **NFRs**: NFR-16, NFR-18
- **Contract**: adminListQuestions (to show the pending list) and adminReviewQuestion, both **P7**, on the kiosk Admin mode (A-26). They are accepted with this story in P7, not with US-082. US-082 adds the phone screen and question CRUD (adminCreateQuestion, adminReplaceQuestion, adminRetireQuestion) in P11. Review state is stored in `quiz_questions.source` and `reviewed` (X9, approved under Q4).
- **Security (Gate-P6/P7)**: SEC-28f (no generated question reaches a child before an adult approves it in admin), SEC-28d (generated text passes the output filter before review)

```gherkin
Scenario: Generated questions are pending
  When local Gemma generates 10 questions
  Then they are stored in quiz_questions with reviewed false and are never asked until approved

Scenario: Approve or reject
  When an adult approves 7 and rejects 3 in the pending list on the kiosk Admin mode (adminListQuestions, adminReviewQuestion; phone screen from P11, US-082)
  Then only the 7 become eligible

Scenario: LLM unavailable
  Given Ollama is stopped
  Then scheduled quizzes still run from the existing question bank
```

### US-060: Scheduled question asked to a person by name
- **Persona**: Kid
- **Story**: As a kid, I want the device to greet me by name with a question at set times, so that I get my own daily challenge.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-058, US-025, US-094 · **FR**: FR-110, FR-143 (schedules part, P7) · **NFRs**: NFR-08
- **Contract**: adminListSchedules, adminCreateSchedule, adminReplaceSchedule, adminDeleteSchedule (P7) on the kiosk Admin mode (A-26), so schedules can be set up in the phase that runs them; quiz.question / quiz.result events.

```gherkin
Scenario: Scheduled question
  Given an active quiz_schedule for Ravi at 07:30 with category GK
  When the clock reaches 07:30
  Then within 5 seconds the device says "Good morning, Ravi! Here is your question..." and shows the question in Quiz mode (KPI-07)

Scenario: Collides with a reminder
  Given a reminder fires at 07:30
  Then the reminder plays first and the quiz follows after it is acknowledged

Scenario: Inactive schedule
  Given the schedule is inactive
  Then no question is asked

Scenario: Deferred while the device is busy (PRD A-20)
  Given Ravi's quiz is scheduled at 16:00
  And at 16:00 the mode is video, music, ask, admin, quiz or reminder_alert
  When the device returns to photo_frame at 16:09
  Then the question is asked within 5 seconds of returning to photo_frame
  And the active mode is never interrupted by the quiz

Scenario: Skipped after 15 minutes of deferral (PRD A-20)
  Given the quiz scheduled at 16:00 is still deferred at 16:15
  Then it is skipped for today, the skip is logged with reason "busy", no quiz_scores row is written and it is not asked later that day

Scenario: Never during Night mode or DND (PRD A-20)
  Given the scheduled time falls while night mode is active or DND is enabled
  Then the quiz is skipped (not deferred), logged with reason "night", and no sound or screen change occurs

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then the scheduled question is asked from the bank
```

### US-061: Ask a named person a question on demand
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to say "Ask Ravi a question", so that I can start a quick quiz anytime.
- **Priority**: Must · **Release**: P7 · **Size**: S
- **Dependencies**: US-042, US-060 · **FR**: FR-110, FR-160 · **NFRs**: NFR-08

```gherkin
Scenario: On demand
  When someone says "Ask Ravi a question"
  Then Quiz mode opens and a question at Ravi's difficulty is asked to Ravi by name

Scenario: Unknown name
  When the name is not a family member
  Then the device says "I don't know <name>."

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then it works
```

### US-062: Answer by voice or touch, difficulty per person
- **Persona**: Kid
- **Story**: As a kid, I want to answer by speaking or tapping, at my level, so that the quiz is fair and easy to play.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-060 · **FR**: FR-113 · **NFRs**: NFR-11 · Q4 answered: X1 declined, so difficulty is stored in `settings["member.<id>.quiz_difficulty"]` (A-14)

```gherkin
Scenario: Touch answer
  Given a 4-option question
  When Ravi taps an option
  Then it is graded immediately

Scenario: Voice answer
  When Ravi says the option text or "option B"
  Then it is graded as the matching option

Scenario: Timeout
  When no answer arrives within 60 seconds (ASSUMPTION)
  Then the correct answer is shown and the question is recorded as not answered

Scenario: Difficulty per person
  Given Ravi's difficulty is "easy" (stored in settings per A-14; X1 declined)
  Then only easy questions are asked to Ravi
```

### US-063: Scores, streaks, weekly leaderboard and reactions
- **Persona**: Kid
- **Story**: As a kid, I want points, streaks and a family leaderboard with funny reactions, so that I want to play every day.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-062 · **FR**: FR-112 · **NFRs**: NFR-08

```gherkin
Scenario: Score recorded
  When Ravi answers
  Then a quiz_scores row with member, question, correct and answered_at is written (KPI-07)

Scenario: Reaction
  Then a funny animation plays for a right answer and a different one for a wrong answer, each lasting 3 seconds or less

Scenario: Streak
  Given Ravi answered correctly on 3 consecutive days
  Then his streak shows 3; a day without a correct answer resets it to 0

Scenario: Weekly leaderboard
  Then the leaderboard ranks members by correct answers from Monday 00:00 to Sunday 23:59 local time and resets weekly
```

### US-064: Birthday / anniversary mode
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want a special greeting with memory photos and a song on my birthday, so that I feel celebrated.
- **Priority**: Must · **Release**: P7 · **Size**: M
- **Dependencies**: US-019, US-018, US-069 · **FR**: FR-114 · **NFRs**: NFR-08 · Q4 answered: X2 declined, so the anniversary is stored in `settings["member.<id>.anniversary"]` (A-14)

```gherkin
Scenario: Birthday mode
  Given today is Amma's birthday
  When the morning greeting time arrives (ASSUMPTION 08:00)
  Then the device greets Amma by name, shows a memory-photo slideshow from her birthday/people-tagged photos and optionally plays the configured local birthday song

Scenario: Anniversary
  Given an anniversary date is configured (stored in settings per A-14; X2 declined)
  Then the same mode runs for the couple with names in the greeting

Scenario: No song configured
  Then the greeting and photos run without music

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then the birthday mode works with local content
```

---

## Epic E-08: Video (Phase 8)

### US-065: Video mode on/off with Home control and playback commands
- **Persona**: Kid
- **Story**: As a kid, I want to say "Okay videos on" and get my approved videos, and always be able to go home, so that watching is easy and safe.
- **Priority**: Must · **Release**: P8 · **Size**: M
- **Dependencies**: US-042, US-066, US-067 · **FR**: FR-120, FR-013 · **NFRs**: NFR-08, NFR-16, NFR-19
- **Security (Gate-P8)**: SEC-07 (voice can turn video mode on or off and control playback, but cannot approve content or enable search), SEC-35d (wake word suppressed while video plays; Ask button works)

```gherkin
Scenario: Videos on / off
  When someone says "Okay videos on"
  Then Video mode opens showing approved categories (KPI-01)
  And when someone says "Okay videos off"
  Then the device returns to Photo Frame

Scenario: Playback commands
  Given a video is playing
  Then "Pause", "Resume" and "Next" act on it within 1 second

Scenario: Always-visible Home
  Then a Home/Exit control is visible on every Video screen, including during fullscreen playback, and returns to Photo Frame when tapped

Scenario: Reminder during video
  When a reminder fires
  Then the video pauses, the alert shows, and after acknowledgement the video screen returns paused

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then "Okay videos on" opens Video mode with local videos available and online categories hidden
```

### US-066: Family-approved video catalogue with search locked
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want only videos and playlists I approved to be available, so that my kids can't wander into unsuitable content.
- **Priority**: Must · **Release**: P8 · **Size**: M
- **Dependencies**: US-002, US-094 · **FR**: FR-122, FR-145 (add part, P8) · **NFRs**: NFR-16, NFR-18, NFR-19 · **Open questions**: Q16
- **Contract**: listMediaItems; adminCreateMediaItem (P8) on the kiosk Admin mode (A-26). Edit, delete and the search toggle are US-086 (P11).
- **Security (Gate-P8)**: SEC-07 (approval and the search toggle are admin-only; no kiosk or voice path), SEC-11 (enabling unrestricted search needs step-up, US-086)

```gherkin
Scenario: Categories
  Then media_items supports the categories Kids, Devotional, Tamil, Telugu and Family videos, each with approved true/false

Scenario: Only approved shown
  Given 5 items of which 2 are unapproved
  Then Video mode lists only the 3 approved items

Scenario: Search disabled by default
  Then no free-text video search is offered unless an adult has enabled it in Admin (US-086)
```

### US-067: Local home-video playback
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to watch family home videos stored on the device, so that I can enjoy them without the internet.
- **Priority**: Must · **Release**: P8 · **Size**: M
- **Dependencies**: US-009 · **FR**: FR-123 · **NFRs**: NFR-07, NFR-08, NFR-18
- **Security (Gate-P8)**: SEC-16 (videos referenced by id; scan skips symlinks and hidden files), SEC-41 (`/media/files` authorization, bounded Range requests), SEC-20 (content type from the DB)

```gherkin
Scenario: Local videos are served safely (SEC-16, SEC-41)
  Then a local video is requested by its media id only, never by a file path
  And a symlink in the video folder pointing outside it is not listed or played
  And a /media/files request from a non-loopback address without an admin session returns 401
  And a Range request beyond the file size returns 416

Scenario: Play a local video
  Given an MP4 in the local videos folder registered as a media_item
  When it is selected
  Then it plays fullscreen via mpv or the web player with sound

Scenario: Unsupported file
  Then an unsupported file is skipped with the on-screen message "Can't play this video"

Scenario: No downloading
  Then the codebase contains no yt-dlp dependency or YouTube download code (verified by a dependency audit)

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then local videos play
```

### US-068: YouTube approved playlists via IFrame embeds — `BLOCKED: requires human approval` (C3)
- **Persona**: Kid
- **Story**: As a kid, I want to watch the family's approved YouTube playlists, so that I can see kids' and devotional videos.
- **Priority**: Must if approved · **Release**: P8 · **Size**: M
- **Dependencies**: US-010, US-065, US-066 · **FR**: FR-121 · **NFRs**: NFR-07, NFR-16, NFR-18 · **Open questions**: Q3, Q16
- **Security (per approval + Gate-P8)**: SEC-38 checklist before C3 is enabled; SEC-27 (sandboxed embed); SEC-26 (Chromium URL allow-list widened only for the embed hosts)

```gherkin
Scenario: Sandboxed embed (SEC-27)
  Then the YouTube iframe has sandbox "allow-scripts allow-same-origin allow-presentation" only, allow "autoplay; encrypted-media; fullscreen" only, and referrerpolicy "no-referrer"
  And the CSP frame-src and the Chromium URL allow-list name only the YouTube embed hosts
  And postMessage messages from any other origin are ignored
  When a link inside the embed is tapped
  Then the kiosk stays on the Family Companion page

Scenario: Approved playlist plays
  Given YouTube is approved and enabled and an approved playlist exists
  When it is selected
  Then it plays through the official IFrame Player API embed (/embed/ID?autoplay=1&playsinline=1) fullscreen with autoplay

Scenario: Network down
  Then YouTube categories are hidden and local videos remain

Scenario: Not approved
  Then no YouTube category is shown and no YouTube request is made
```

---

## Epic E-09: Music (Phase 9)

### US-069: Music mode with the local library and voice commands
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want to say "Play devotional songs" and hear them, so that I can enjoy music without a phone.
- **Priority**: Must · **Release**: P9 · **Size**: M
- **Dependencies**: US-042, US-009 · **FR**: FR-132, FR-133, FR-013 · **NFRs**: NFR-07, NFR-08, NFR-18
- **Security (Gate-P9)**: SEC-16 (tracks by id; scan skips symlinks and hidden files), SEC-41 (`/media/files` rules, as in US-067), SEC-35d (wake word suppressed while music plays; Ask button works), SEC-07

```gherkin
Scenario: Music on
  When someone says "Okay music on"
  Then Music mode opens and plays the default local playlist with a now-playing card (title, artist if known)

Scenario: Named playlist
  When someone says "Play Tamil melodies"
  Then the local playlist mapped to "Tamil melodies" plays
  And when the playlist does not exist the device says "I couldn't find Tamil melodies"

Scenario: Controls
  Then "Pause", "Next" and "Stop" act within 1 second, and "Stop" returns to Photo Frame

Scenario: Always-visible Home
  Then a Home/Exit control is always visible on the Music screen

@offline
Scenario: Offline
  Given outbound internet is blocked and Ollama is stopped
  Then the local music commands work
```

### US-070: Per-person music preferences and birthday songs
- **Persona**: Kid
- **Story**: As a kid, I want "my" music to play when I ask, and a song on my birthday, so that music feels personal.
- **Priority**: Must · **Release**: P9 · **Size**: S
- **Dependencies**: US-069 · **FR**: FR-133 · **NFRs**: NFR-08 · Q4 answered: X4 declined, so preferences and the birthday song are stored in `settings["member.<id>.music_prefs"]` (A-14)

```gherkin
Scenario: Preference
  Given Ravi's preferred playlist is "Kids songs" (stored per A-14)
  When Ravi says "Play my music"
  Then "Kids songs" plays

Scenario: Birthday song
  Given Amma has a configured birthday song
  Then birthday mode (US-064) uses it
```

### US-071: Spotify playback — `BLOCKED: requires human approval` (C4)
- **Persona**: Parent / Adult admin
- **Story**: As a parent with Spotify, I want curated Spotify playlists on the device, so that the family can use our subscription.
- **Priority**: Should if approved · **Release**: P9 · **Size**: L
- **Dependencies**: US-010, US-069, SPK-03 · **FR**: FR-130 · **NFRs**: NFR-07, NFR-10, NFR-14, NFR-18 · **Open questions**: Q3, Q6
- **Security (per approval + Gate-P9)**: SEC-38 checklist before C4 is enabled (OAuth Authorization Code + PKCE + state, least-privilege scopes); SEC-24 (tokens encrypted, never returned, revoked on disconnect); SEC-27 (sandboxed embed or SDK frame); SEC-11 (connecting needs step-up)

```gherkin
Scenario: Premium path
  Given Spotify is approved and a Premium account is connected
  Then curated playlist shortcuts play via Spotify Connect / Web Playback SDK with a now-playing card, and play/pause/next/volume work by voice

Scenario: Free account
  Given a non-Premium account
  Then the curated playlists open in the Spotify embed fallback

Scenario: SDK failure
  When the player cannot connect within 15 seconds
  Then the device says "Spotify isn't available, playing local music" and plays the local fallback

Scenario: Not approved
  Then no Spotify shortcut is shown and no Spotify request is made
```

### US-072: YouTube Music curated playlists — `BLOCKED: requires human approval` (C5)
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want curated YouTube Music playlists, so that I can hear songs we don't have locally.
- **Priority**: Should if approved · **Release**: P9 · **Size**: M
- **Dependencies**: US-010, US-069, SPK-03 · **FR**: FR-131 · **NFRs**: NFR-07, NFR-16, NFR-18 · **Open questions**: Q3
- **Security (per approval + Gate-P9)**: SEC-38 checklist before C5 is enabled; SEC-27 (sandboxed embed; exact frame-src hosts); SEC-26 (URL allow-list widened only for those hosts)

```gherkin
Scenario: Controlled view
  Given YouTube Music is approved
  When a curated playlist is selected
  Then it opens in a controlled kiosk view with only the Home control and playback controls available (no free navigation)

Scenario: Not embeddable
  Given the spike finds the view cannot be embedded
  Then the story is closed as not feasible and recorded as a change (no workaround that violates ToS)

Scenario: Not approved
  Then nothing is shown and no request is made
```

---

## Epic E-10: Face-aware crop and Google Photos (Phase 10)

### US-073: Face-aware smart crop pipeline
- **Persona**: All family members
- **Story**: As a family member, I want photos filled to the screen when possible without ever cutting off a face, so that pictures look big and nobody is cropped out.
- **Priority**: Must · **Release**: P10 · **Size**: L
- **Dependencies**: US-012, US-014 · **FR**: FR-044, FR-046 (landscape-focus, portrait-focus, face_focus_json) · **NFRs**: NFR-04, NFR-09, NFR-18
- **Security (Gate-P10)**: SEC-37 (face boxes only), SEC-15 (OpenCV gets decoded arrays from the isolated worker only), SEC-31 (YuNet model installed offline, pinned and checksummed)

```gherkin
Scenario: Face detection, never recognition (SEC-37)
  Then face_focus_json holds only bounding boxes and focus points
  And no face embedding, identity or recognition result is computed or stored anywhere on the device

Scenario: Detector never opens untrusted files (SEC-15)
  Then the face detector receives only pixel arrays produced by the isolated decode worker and never reads an image file itself

Scenario: Faces kept with padding
  Given a test set of at least 30 photos with faces
  When derivatives are generated for portrait and landscape
  Then every detected face box lies fully inside the visible crop with padding in 100 percent of cases (KPI-05)

Scenario: Fallback
  Given a photo with no faces, or a group too wide to fit
  Then contain + blur (US-014) is used instead of a crop

Scenario: Cached results
  Then face_focus_json, landscape-focus and portrait-focus are stored per photo and not recomputed on display

Scenario: Resource rule
  Then face detection runs only when no other heavy model task is running
```

### US-074: Manual focus-point override
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to set the focus point of a photo by hand, so that the crop keeps what matters when detection gets it wrong.
- **Priority**: Must · **Release**: P10 · **Size**: S
- **Dependencies**: US-073, US-094 (kiosk Admin mode; phone access from US-079 in P11) · **FR**: FR-045 · **NFRs**: NFR-10 · **Contract**: adminSetFocusPoint (P10)

```gherkin
Scenario: Override
  When an adult taps a focus point on a photo in Admin and saves
  Then new crops center on that point and the manual value overrides face detection

Scenario: Reset
  When the adult chooses "Reset focus"
  Then automatic detection is used again
```

### US-075: Google sign-in with PIN and encrypted tokens — `BLOCKED: requires human approval` (C1)
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to link my Google account securely, so that I can share selected albums to the frame.
- **Priority**: Must if approved · **Release**: P10 · **Size**: M
- **Dependencies**: US-010, US-094 (PIN), US-056 (step-up endpoint) · **FR**: FR-051, FR-053 · **NFRs**: NFR-10, NFR-18 · **Open questions**: Q3
- **Security (per approval + Gate-P10)**: SEC-38 checklist before C1 is enabled (Authorization Code + PKCE + state, Picker scope only, egress host allow-list, redirects re-validated); SEC-24 (MultiFernet-encrypted tokens, never returned by API/WS/logs, revoked at the provider and deleted on disconnect, excluded from backups unless opted in); SEC-11 (connect needs step-up)

```gherkin
Scenario: PIN required
  When someone starts Google sign-in
  Then the admin PIN is required first

Scenario: Tokens encrypted
  After sign-in
  Then token_encrypted and refresh_token_encrypted hold ciphertext only, the key file is mode 600, and no token appears in logs

Scenario: Sign out
  When the adult removes the account
  Then tokens are deleted and syncing stops; cached photos remain until the adult deletes them
```

### US-076: Select multiple albums via the Picker API — `BLOCKED: requires human approval` (C1)
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to choose several Google Photos albums with weights and filters, so that the frame shows what I picked.
- **Priority**: Must if approved · **Release**: P10 · **Size**: L
- **Dependencies**: US-075, SPK-04 · **FR**: FR-050, FR-051, FR-025 · **NFRs**: NFR-10, NFR-18 · **Open questions**: Q12
- **Security (per approval)**: SEC-38 (C1 checklist; Picker API only, never the Library API)

```gherkin
Scenario: Select albums
  When the adult picks 2 or more albums/items using the Google Photos Picker
  Then each selection is saved in selected_albums with a title, weight (default 1) and active flag

Scenario: Filters
  Given "exclude videos" and "exclude screenshots" are on
  Then videos and screenshots are not downloaded

Scenario: No library-wide access
  Then the integration only uses the Picker API; no Library API listing of the whole library is requested
```

### US-077: Local cache, 12-hour refresh, Refresh now, offline display — `BLOCKED: requires human approval` (C1)
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want Google photos to keep showing even when the internet is down, so that the frame never goes blank.
- **Priority**: Must if approved · **Release**: P10 · **Size**: M
- **Dependencies**: US-076, US-012 · **FR**: FR-052 · **NFRs**: NFR-07, NFR-18 · **Open questions**: Q12
- **Security (per approval + Gate-P10)**: SEC-38 (downloads only from allow-listed hosts, size caps, redirects re-validated), SEC-15 (every downloaded photo goes through the isolated decode worker, re-encode and metadata strip), A-25 (non-JPEG/PNG/WebP items such as HEIC are skipped and counted in the sync summary)

```gherkin
Scenario: Download and display offline
  Given 2 selected albums have synced
  When the network is disconnected
  Then photos from both albums still appear in the slideshow (KPI-06)

Scenario: Periodic refresh
  Then a refresh runs every 12 hours by default (configurable), and "Refresh now" runs one immediately

Scenario: Refresh fails
  When a refresh fails
  Then the cache is kept, the failure is shown in Admin status only and is retried at the next interval
```

### US-078: Google Drive "Frame Photos" folder fallback — `BLOCKED: requires human approval` (C2)
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to drop photos into a Drive folder that the frame syncs, in case the Picker flow is awkward.
- **Priority**: Could if approved · **Release**: P10 · **Size**: M
- **Dependencies**: US-010, US-075 · **FR**: FR-054 · **NFRs**: NFR-07, NFR-10, NFR-18 · **Open questions**: Q3, Q12
- **Security (per approval)**: SEC-38 (C2 checklist; read-only scope for the one folder), SEC-24, SEC-15 (as US-077)

```gherkin
Scenario: Sync
  Given the Drive fallback is approved and a "Frame Photos" folder is linked
  Then new image files in that folder are downloaded into the local cache at the refresh interval

Scenario: Not approved
  Then no Drive scope is requested and no Drive request is made
```

---

## Epic E-11: Admin panel, elder mode, backup, hardening, docs (Phase 11)

### US-079: PIN-protected, LAN-only, mobile-friendly admin
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to manage the device from my phone on home Wi-Fi with a PIN, so that only adults can change settings.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-011, US-094 (PIN, kiosk session and lockout arrive in P3) · **FR**: FR-140 (P11 part: LAN phone admin) · **NFRs**: NFR-10, NFR-11, NFR-18, NFR-19 · **Open questions**: Q18 (H-SEC-1) · Q24 answered 2026-12-10: SSH disabled
- **Security (Gate-P11)**: SEC-02 (route inventory incl. LAN), SEC-04 (LAN bind path), SEC-05 (LAN firewall rule), SEC-11 (LAN sessions, IP binding, step-up), SEC-12 (admin CSRF over LAN), SEC-13 (transport, per Q18), SEC-41 (`/media` from the phone). SEC-09 and SEC-10 are delivered in US-094 (Gate-P3) and re-verified here over the LAN.

```gherkin
Scenario: PIN login from a phone
  Given a PIN was set on the kiosk (US-094)
  When I open the admin URL on a phone on the LAN and enter the correct PIN
  Then I reach the admin home
  And every admin API call without a valid session returns 401 or 403 (KPI-08, SEC-02 route inventory test)

Scenario: Shared escalating lockout over the LAN (A-24, SEC-10)
  Given 5 wrong PINs were entered in a row across the kiosk PIN pad and the phone
  Then both entry points are locked for 5 minutes
  And the next lockouts last 15 minutes, then 60 minutes (cap)
  And no more than 30 attempts per hour are accepted in total
  And after the next successful login admin home shows the number of failed attempts since the last login
  And each lockout is logged at WARNING with the source IP

Scenario: LAN only, IPv4 and IPv6 (SEC-04, SEC-05)
  Then admin is reachable from RFC 1918 IPv4, fe80::/10 and fd00::/8 addresses only
  And LAN binding is enabled only after a PIN has been set, and only to one configured private address
  And the backend refuses to start with FC_BIND_HOST 0.0.0.0, "::" or a public address
  And a connection attempt to port 8000 on the device's global IPv6 address is dropped

Scenario: Session rules on the LAN (SEC-11)
  Given I am logged in from my phone
  Then the session id changes at login, ends after 30 minutes idle or 12 hours at most, and is bound to my phone's IP
  When the same session cookie is replayed from another LAN IP
  Then the request returns 401

Scenario: Step-up for sensitive actions (SEC-11)
  Given I logged in more than 5 minutes ago
  When I try to change the PIN, export or restore a backup, connect or enable an integration, raise a quota, enable unrestricted search or bulk-approve uploads
  Then I must re-enter the PIN first, and the step-up is valid for 5 minutes

Scenario: Cross-site requests blocked (SEC-12, SEC-01)
  When a state-changing admin request arrives without "X-FC-Client: admin", with a non-allow-listed Origin, or with a Content-Type other than application/json
  Then it is rejected (403 for header or Origin, 415 for Content-Type) and nothing changes

Scenario: Transport per Q18 (SEC-13; working assumption: option A)
  Given option A is chosen
  Then the phone admin is served over HTTPS with a device-generated certificate whose fingerprint is shown on the kiosk Admin screen
  And the session cookie carries the Secure flag
  And the kiosk itself stays on plain HTTP over loopback
  But given option B is chosen and the risk acceptance is recorded
  Then the admin idle timeout is 10 minutes instead of 30, and the admin home shows a "use WPA3 or a separate guest Wi-Fi" notice

Scenario: Photos are not public on the LAN (SEC-41)
  When a LAN device without an admin session requests any /media URL
  Then it gets 401
  And a request with a wrong content hash gets 404

Scenario: Mobile-friendly
  Then every admin page works at 360 px wide with no horizontal scroll

Scenario: Phone admin does not change the kiosk mode (PRD A-21)
  Given the kiosk is in music mode
  When an adult logs into admin from a phone on the LAN and edits a reminder
  Then the kiosk stays in music mode and no mode.changed event is published
```
**Notes**: The kiosk Admin mode, PIN pad, PIN setup, session basics and the "reminders still win" rule moved to US-094 (P3) in v0.3. SSH is disabled on the device (Q24 answered 2026-12-10); LAN admin is the phone admin page only.

### US-080: Manage family members
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to add family members with photo, language, voice speed, birthday and tone, so that reminders and greetings are personal.
- **Priority**: Must · **Release**: P3 (kiosk) / P11 (phone) · **Size**: M
- **Release note (v0.4, A-26; references fixed v0.5)**: the kiosk Admin-mode screen ships in **P3**, because reminders by name need members from P3. The contract operations adminListMembers, adminCreateMember, adminUpdateMember, adminDeleteMember and adminSetMemberPhoto are all **P3** and are accepted in P3 on the kiosk Admin mode. P11 adds no new member operation; it only makes the same screen reachable from a phone (US-079). Name aliases are stored in `family_members.aliases` (X3, approved under Q4).
- **Dependencies**: US-094 (P3 kiosk part), US-079 (P11 phone part) · **FR**: FR-141 · **NFRs**: NFR-12, NFR-18, NFR-19
- **Security (Gate-P11)**: SEC-07 (no voice or kiosk path deletes a member), SEC-15 (member photos go through the isolated decode worker), SEC-37 (birthdays shown only on the kiosk and in admin), SEC-41 (member photos via `/media` rules)

```gherkin
Scenario: Add member
  When I add "Amma" with a photo, language Tamil, voice speed 0.8, a birthday, tone "elder-respectful" and the aliases "அம்மா" and "అమ్మ"
  Then she appears in Who lists and her reminders use those settings
  And a reminder or command that names her by any alias resolves to her (used by US-045 from P5)

Scenario: Validation
  Then a name is required and must be unique; voice speed must be from 0.5 to 1.5 (ASSUMPTION)
  And an alias that equals another member's name or alias (ignoring case) is rejected with a message naming that member

Scenario: Delete member with reminders
  When I delete a member who has reminders
  Then I am warned that N reminders will be removed, and they are only removed after I confirm
```

### US-081: Manage reminders in admin
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to create, edit and cancel reminders from my phone, so that I can manage Amma's routine from anywhere at home.
- **Priority**: Must · **Release**: P3 (kiosk) / P11 (phone) · **Size**: M
- **Release note (v0.4, A-26)**: create, edit, cancel and delete on the kiosk Admin mode ship in **P3** (US-094), because A-22 lets only an admin cancel a critical or admin-created reminder. P11 adds phone access and the missed-reminder list. Contract (references fixed v0.5): adminCreateReminder, adminUpdateReminder and adminDeleteReminder are all **P3** and are accepted in P3 on the kiosk Admin mode, together with the per-reminder pre-alert and repeat fields (X5); the recorded voice-message operations are P3 under US-032. The "CRUD", "Edit takes effect" and "Only admin can cancel protected reminders" scenarios are therefore P3 acceptance; "Missed list" and the LAN scenario are P11.
- **Dependencies**: US-094, US-023 (P3 part); US-079 (P11 part) · **FR**: FR-068, FR-142 · **NFRs**: NFR-08, NFR-18, NFR-19
- **Security (Gate-P11)**: SEC-08g (admin create/edit DTO), SEC-18 (field limits), SEC-22 (no titles in logs)

```gherkin
Scenario: Only admin can cancel protected reminders (A-22, SEC-08c)
  Given a critical or admin-created reminder exists
  Then I can cancel or delete it from admin
  And the kiosk and voice still cannot

Scenario: CRUD
  Then I can create, edit, cancel and list reminders with every FR-060 field, including priority and repeat rule

Scenario: Edit takes effect
  When I change a reminder's time to 2 minutes from now
  Then it fires at the new time

Scenario: Missed list
  Then missed reminders are listed with person, title and time

@offline
Scenario: LAN only, no internet
  Given outbound internet is blocked and Ollama is stopped
  Then admin reminder management works over the LAN
```

### US-082: Manage quiz questions and schedules
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to manage questions, reviews and schedules per child, so that the quiz suits each kid.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-079, US-058, US-059, US-060 · **FR**: FR-143 (P11 part: phone screens and question CRUD; review and schedules ship in P7 with US-059/US-060) · **NFRs**: NFR-16, NFR-18
- **Contract (references fixed v0.5)**: this story owns only the **P11** operations adminCreateQuestion, adminReplaceQuestion and adminRetireQuestion, plus phone access to the rest. adminListQuestions and adminReviewQuestion (P7) are accepted with US-059; adminListSchedules, adminCreateSchedule, adminReplaceSchedule and adminDeleteSchedule (P7) are accepted with US-060. In P11 the scenarios below re-verify them from a phone.
- **Security (Gate-P11)**: SEC-28f (pending generated questions are approved here before use), SEC-19 (question text rendered as plain text)

```gherkin
Scenario: Schedules
  Then I can add, edit, activate and deactivate quiz_schedules per member with time and categories

Scenario: Questions and review
  Then I can add, edit and delete questions and approve or reject pending generated questions
```

### US-083: Manage photos: sources, pending approval, unhide
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to approve uploaded photos and manage sources and hidden photos, so that only photos I'm happy with appear.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-079, US-012, US-021 · **FR**: FR-144, FR-023, FR-024 (unhide) · **NFRs**: NFR-10, NFR-18
- **Security (Gate-P11)**: SEC-11 (step-up for bulk approval), SEC-14e (Pending thumbnails admin-only), SEC-22 (approval audit events), SEC-41

```gherkin
Scenario: Pending approval
  Given 3 photos are in Pending
  When I approve 2 and reject 1
  Then the 2 join the slideshow and the rejected one is deleted
  And each approval and rejection is written as an INFO audit event with photo id only

Scenario: Bulk approval needs step-up (SEC-11)
  When I approve more than one photo in a single action
  Then I must re-enter the PIN unless I did so in the last 5 minutes

Scenario: Pending never shown
  Then no Pending photo appears in the slideshow at any time

Scenario: Unhide
  When I unhide a hidden photo
  Then it returns to the slideshow

Scenario: Local sources
  Then I can see local folders and their weights (photo_folders, X6)
  # Manual "rescan now" (adminRescanPhotos) already ships on the kiosk Admin mode in P3 (see US-012); here it only becomes reachable from a phone.

@blocked-C1
Scenario: Google albums (BLOCKED: requires human approval, C1; delivered with US-076)
  Given Google Photos is approved and enabled
  Then I can see selected Google albums with weight and active toggles
  And given it is not approved, no Google section is shown
```

### US-084: USB photo import
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to import photos from a USB stick, so that I can load many photos at once.
- **Priority**: Must · **Release**: P11 (A-07, Q11) · **Size**: M
- **Dependencies**: US-083 · **FR**: FR-021 · **NFRs**: NFR-07, NFR-18
- **Security (Gate-P11)**: SEC-15, SEC-16, SEC-17

```gherkin
Scenario: Import
  Given a USB stick with 50 JPEGs is inserted
  When I start an import from Admin and choose the target category
  Then the photos are copied and ingested, landing in Pending (ASSUMPTION, Q11)

Scenario: Safe mount, admin-triggered only (SEC-17)
  When a USB stick is inserted
  Then nothing is opened or imported until an adult starts the import in Admin
  And the stick is mounted read-only with nosuid, nodev and noexec, and only vfat, exfat, ext4 or ntfs3 are mounted
  And it is unmounted when the import ends

Scenario: Formats, caps and hostile files (A-25, SEC-15, SEC-16, SEC-17)
  Then only JPEG, PNG and WebP are imported; HEIC and other formats are skipped and counted in the import summary
  And an import stops at 5,000 files or the per-file and total size caps, with a message stating the limit (ASSUMPTION values per SEC-17)
  And symlinks, hidden files, device files and folders deeper than 8 levels are skipped
  And malicious-corpus files are rejected by the isolated decode worker while the backend stays up

Scenario: Removal during import
  When the stick is removed mid-import
  Then the import stops, already-copied photos are kept and a message reports the count

@offline
Scenario: Offline
  Given outbound internet is blocked
  Then USB import works
```

### US-085: Phone upload page on the LAN
- **Persona**: Parent / Adult admin
- **Story**: As a family member with a phone, I want to upload photos over home Wi-Fi, so that new memories reach the frame quickly.
- **Priority**: Must · **Release**: P11 (A-07, Q11) · **Size**: M
- **Dependencies**: US-079, US-083 · **FR**: FR-022, FR-023 · **NFRs**: NFR-10, NFR-18 · **Open questions**: Q19 (H-SEC-2), Q11
- **Security (Gate-P11)**: SEC-02 (`uploadToken` scheme), SEC-14 (upload code and limits), SEC-15 (isolated decode), SEC-16 (server-generated names), SEC-18 (streamed bodies), SEC-41 (Pending never served publicly)

```gherkin
Scenario: One-time upload code (A-18 superseded, SEC-14a; working assumption pending Q19)
  Given an adult taps "Phone upload" on the kiosk or in admin
  Then a 6-digit code and a QR code are shown, valid for 15 minutes and for one phone session
  When I open the upload page on my phone and enter the code (or scan the QR)
  Then I can upload photos only; the session gives no access to any other page or API
  And after 15 minutes, or when the adult taps "Stop", the code and session stop working and uploads return 401

Scenario: Wrong upload codes (ASSUMPTION: same 5-try/5-min rule as the PIN, per IP)
  When a wrong upload code is entered 5 times from one IP
  Then that IP is blocked from the upload page for 5 minutes
  And wrong upload codes never count toward the admin PIN lockout

Scenario: Upload to Pending
  Given a valid upload session
  When I upload 5 JPEG photos from my phone browser on the LAN
  Then they land in Pending and wait for adult approval
  And Pending photos and their thumbnails are visible only in admin, never in the slideshow or on any /media URL without an admin session

Scenario: Accepted formats and HEIC (A-25, SEC-14c)
  When I upload a JPEG, a PNG and a WebP
  Then all three are accepted, identified by magic bytes, not file extension
  When I upload a HEIC photo
  Then it is rejected with "This photo format (HEIC) isn't supported. On iPhone choose 'Most Compatible' or share as JPEG."
  And GIF, TIFF, SVG and non-image files are rejected with a message naming the file
  And the result screen lists how many files were accepted and how many rejected

Scenario: Per-file rejection codes (contract uploadPhotos 202)
  When I upload 4 files: a JPEG, a HEIC, a 40 MB JPEG and a truncated PNG
  Then the response is 202 with accepted 1, rejected 3
  And rejections[] has one entry per rejected file with its index in the request and a code:
    | index | code                      |
    | 1     | upload.heic_not_supported |
    | 2     | upload.too_large          |
    | 3     | upload.decode_failed      |
  And a GIF gives upload.type_not_allowed and a file over the Pending quota gives upload.quota_reached
  And the phone page shows a plain-language message for each code, in the page language, next to the file name
  # ASSUMPTION: an oversize file is reported per file (upload.too_large) and the other files are still accepted. A 413 for the whole request is used only when the request exceeds the overall limits. Confirmation requested from solution-architect.

Scenario: Size and rate limits (SEC-14b)
  Then a file over 30 MB is rejected
  And a request with more than 20 files is rejected
  And an IP that has uploaded 60 files in the last hour gets "Upload limit reached, try again later"
  And when Pending already holds 500 files or 2 GB, new uploads are rejected with "Pending is full; ask an adult to review photos"
  And when data-partition free space is below 1 GB or 10 percent, uploads are rejected and reminders keep working

Scenario: Hostile uploads are contained (SEC-15, SEC-40)
  When files from the malicious-image corpus are uploaded
  Then each is rejected by the separate, resource-limited decode worker
  And the backend stays up and keeps serving reminders

Scenario: Safe storage (SEC-14d, SEC-16)
  Then each uploaded file is saved under a server-generated name outside every served directory until approved
  And the original file name from the phone is never used as a path

Scenario: LAN only
  Then the upload page is not reachable from outside the LAN

Scenario: No-PIN fallback if the human chooses it (Q19 option B)
  Given the human chose "no upload code"
  Then POST /uploads/photos is marked x-auth public
  And every scenario above except the upload-code scenarios still applies
```
**Notes**: REQ does not say whether upload needs the PIN. v0.2 assumed no PIN (old A-18). From v0.3 the working assumption is the security-recommended one-time upload code (PRD A-18 superseded, Q19). The API contract currently allows only JPEG on `POST /uploads/photos`; A-25 asks for JPEG, PNG and WebP, so solution-architect must align the contract.

### US-086: Manage video and music playlists
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to curate the video and music lists and control search, so that content stays family-approved.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-079, US-066 · **FR**: FR-145, FR-122 · **NFRs**: NFR-16, NFR-18, NFR-19 · **Open questions**: Q16
- **Security (Gate-P11)**: SEC-07, SEC-11 (step-up for unrestricted search), SEC-16 (local media referenced by id), SEC-19 (refs validated; no paths)

```gherkin
Scenario: Curate
  Then I can add, edit, approve and remove media_items with type, title, source, ref, category and language

@blocked-C3
Scenario: Search toggle (SEC-07, SEC-11; BLOCKED: requires human approval, C3)
  Given YouTube (C3) is not approved
  Then no search toggle is shown and no search setting can be changed
  Given YouTube (C3) is approved and enabled
  Then unrestricted video search is off by default and can only be turned on here, after PIN login
  And turning it on needs a PIN step-up unless the PIN was entered in the last 5 minutes
  And no voice or kiosk action can turn it on
```

### US-087: Night, language and voice settings
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to adjust night times, brightness, DND, snooze rules and voices, so that the device fits our routine.
- **Priority**: Must · **Release**: P11 · **Size**: S
- **Dependencies**: US-079, US-034 · **FR**: FR-146 (night settings editable on the kiosk from P4 via US-034; this story adds phone access and the language/voice settings) · **NFRs**: NFR-18
- **Security (Gate-P11)**: SEC-22 (settings changes audited by key only), SEC-09 (admin.pin_* keys not editable here), SEC-19 (settings validated against the admin_editable schema)

```gherkin
Scenario: Settings changes are audited (SEC-22)
  When I change any setting
  Then an INFO audit event records the setting key, time and source, without the value of any secret

Scenario: Night settings
  Then every night_settings field can be edited and changes apply within 1 minute without a restart

Scenario: Validation
  Then photo brightness outside 10 to 25 percent is rejected and max snooze count must be 1 or more
```

### US-088: LLM quotas and usage
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to see and set AI usage limits, so that I stay in control of cost.
- **Priority**: Must · **Release**: P11 · **Size**: S
- **Dependencies**: US-079, US-056 · **FR**: FR-147 (kiosk view, edit and step-up ship in P6 via US-056; this story adds phone access) · **NFRs**: NFR-14, NFR-18
- **Security (Gate-P11)**: SEC-11 (step-up), SEC-29 (quota abuse), SEC-07 (no voice path)

```gherkin
Scenario: Raising a quota needs step-up (SEC-11, SEC-29)
  When I raise a daily or monthly limit
  Then I must re-enter the PIN unless I did so in the last 5 minutes
  And lowering a limit needs no step-up
  And no voice or typed question can change a limit (SEC-07)

Scenario: View and edit
  Then the page shows today's and this month's requests and tokens per provider, and lets me edit the daily and monthly limits

Scenario: Claude section
  Given Claude is not approved
  Then its section reads "Not enabled" and has no enable control
```

### US-089: Nightly backup and restore
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want automatic nightly backups that I can restore, so that we never lose reminders, scores or settings.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-002, US-079 · **FR**: FR-148 · **NFRs**: NFR-15, NFR-18 · **Open questions**: Q21 (H-SEC-6), Q20 (TTS cache excluded)
- **Security (Gate-P11)**: SEC-34, SEC-11 (step-up for export/restore), SEC-16, SEC-23, SEC-24 (tokens), SEC-36 (TTS cache excluded)

```gherkin
Scenario: Backup files are protected (SEC-34, SEC-23)
  Then every backup file is mode 0600
  And .env and the TTS cache are never in a backup
  And given Q21 is answered "yes" (working assumption), a backup written to removable USB is encrypted with the adult's passphrase and cannot be opened without it
  And the admin screen warns that a lost passphrase means the backup cannot be restored

Scenario: Restore is validated (SEC-34)
  When a backup is restored, through admin with step-up or through the local CLI
  Then the DB passes PRAGMA integrity_check, migration revision and settings schema checks before it replaces the live DB
  And restored file paths are re-resolved under the data root, and any outside it are dropped
  And the restore does not change the admin PIN unless the operator explicitly opts in
  And the restore cannot enable a cloud integration that is not approved

Scenario: Tampered backup refused (SEC-34)
  Given a backup whose DB fails integrity checks or contains a path outside the data root
  When I try to restore it
  Then the restore is refused with a reason and the live DB is unchanged

Scenario: Remote destination (SEC-34)
  Given "another PC" is configured as the destination
  Then the copy uses SSH with a restricted key, and no SMB or other password is stored in clear

Scenario: Nightly backup
  Given a USB drive or a configured LAN destination
  When the nightly backup runs (scripts/backup.sh)
  Then a consistent copy of the DB and a settings export are written with a dated name

Scenario: Restore drill
  When I restore a backup onto a fresh install
  Then members, reminders, scores and settings match the backup

Scenario: Destination missing
  Then the backup failure is logged and shown in Admin status, and the device keeps running

Scenario: Secrets not in backups by default
  Then .env and OAuth tokens are excluded unless the adult explicitly opts in (ASSUMPTION)
```

### US-090: Simple update script
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want to update the software with one command and roll back if it fails, so that updates are safe.
- **Priority**: Must · **Release**: P11 · **Size**: S
- **Dependencies**: US-007 · **FR**: (NFR-15) · **NFRs**: NFR-15, NFR-18 · **Open questions**: Q22 (H-SEC-7), Q28 (H-SEC-10, signed releases; ADR-025). The "Only signed releases install" scenario assumes Q28 = yes.
- **Security (Gate-P11)**: SEC-33, SEC-30 (pinned Ollama), SEC-31 (pinned models), SEC-32

```gherkin
Scenario: Only signed releases install (SEC-33)
  When the update script is pointed at a tag or artefact without a valid signature from the pinned maintainer key
  Then it stops before changing anything and reports "signature check failed"
  And the script contains no "curl | sh" or "curl | bash"

Scenario: Human-triggered and least privilege (SEC-33)
  Then the update script runs only when a person starts it; no timer or service runs it
  And app files are updated as the service user, and root is used only to restart services

Scenario: OS security updates (Q22, H-SEC-7)
  Given the human answers Q22 "yes"
  Then unattended security updates for the OS and Chromium run in a nightly window, and never restart services within 15 minutes of a scheduled reminder (ASSUMPTION)
  But given the answer is "no", the device makes no apt connections and the user guide (US-093) describes manual updates

Scenario: Update
  When the update script runs
  Then it backs up the DB, updates the code and dependencies, runs migrations and restarts services, ending with a healthy health check

Scenario: Failure
  When the health check fails after the update
  Then the previous version and DB backup are restored and the failure is reported
```

### US-091: Elder mode
- **Persona**: Elder / Grandparent
- **Story**: As a grandparent, I want a simple, large, high-contrast screen and slow speech, so that I can use the device on my own.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: US-024, US-028, US-049 · **FR**: FR-150 · **NFRs**: NFR-11

```gherkin
Scenario: Visual targets
  Given elder mode is on
  Then body text is at least 32 px and clock/key numbers at least 96 px at 1080p, text contrast is at least 7:1 and touch targets are at least 80x80 px (A-13)

Scenario: Minimal screens
  Then only Photo Frame, Night, Reminder Alert and Ask are reachable from the kiosk; other modes are hidden from the MODE cycle (ASSUMPTION)

Scenario: One-button operation
  Then every reminder action can be done with the SNOOZE/DONE button alone (short = snooze, long = done)

Scenario: Always-visible Snooze/Done
  Then during any reminder alert, big Snooze and Done buttons are visible without scrolling
```
**Notes** (v0.7, P1 UAT): U-3 is already covered by "Visual targets" above. P1 measured the clock at 86 px at 1080p, which is acceptable outside elder mode, and elder mode must reach 96 px. U-9: the P1 on-screen label "Mode" matches the name of the physical MODE button (REQ §2), so it stays for now. The elder-mode wording review here must test "Mode" against a clearer label (for example "Next screen") with an icon, and keep the on-screen and physical names consistent.

### US-092: Security and privacy hardening audit
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want proof that the device is private and locked down, so that I can trust it in my home.
- **Priority**: Must · **Release**: P11 · **Size**: M
- **Dependencies**: all P1 to P10 stories · **FR**: (NFR-09, NFR-10) · **NFRs**: NFR-08, NFR-09, NFR-10, NFR-16, NFR-18, NFR-19 · **Open questions**: Q18, Q23 (H-SEC-8) · Q24 answered: SSH disabled
- **Security (Gate-P11)**: SEC-05, SEC-13, SEC-23, SEC-25, SEC-26, SEC-39 (USBGuard, if accepted), SEC-40, and the THREAT-MODEL §11 P11 review

```gherkin
Scenario: Port audit
  Then ss -tlnp shows only the backend/admin on LAN and Ollama on 127.0.0.1, with no other listening services added by the product
  And no port is reachable on the device's global IPv6 address (SEC-05)
  And SSH is not listening on any address (Q24 answered 2026-12-10: SSH disabled; SEC-05)

Scenario: File permissions
  Then .env and token key files are mode 600, the data dir is 0700, and DB, caches and backups are 0600 (SEC-23)

Scenario: Security review sign-off (NFR-18)
  Then docs/security/SECURITY-REVIEW.md records the P11 review: ASVS L2 check of admin and upload, a LAN test from a guest device (sniffing, PIN brute force, upload fuzzing, IPv6 exposure), a backup tamper test and an update signature test
  And it lists 0 open Critical findings, and every High finding is closed or risk-accepted by the human

Scenario: Kiosk escape test (SEC-26, SEC-39)
  Given a USB keyboard is plugged into the device
  Then no key combination opens a terminal, switches virtual terminal or leaves the kiosk page
  And no button or key combination grants admin

Scenario: Mic-mute switch (Q23, H-SEC-8)
  Given the human approved the hardware mic-mute switch
  When the switch is set to mute
  Then the voice service receives no audio and the kiosk shows the "Muted" icon within 1 second

Scenario: No home automation
  Then a feature audit finds no home-automation capability (KPI-08)

Scenario: No audio retained
  Then a filesystem audit after 50 voice interactions finds 0 new audio files (KPI-08)

Scenario: Local-first regression
  Given outbound internet is blocked and Ollama is stopped
  Then the full fixed-command and reminder suite passes at 100 percent (KPI-09)
```

### US-093: Family setup and user guide
- **Persona**: Parent / Adult admin
- **Story**: As a parent, I want a short setup and daily-use guide, so that I can install, run and explain the device to the family.
- **Priority**: Must · **Release**: P11 · **Size**: S
- **Dependencies**: all P1 to P10 stories · **FR**: (REQ §11 P11 "docs") · **NFRs**: NFR-15

```gherkin
Scenario: Guide content
  Then docs contain hardware setup, install, display rotation, adding members/reminders/photos, button usage, voice command list in EN/TA/TE, backup/restore and update steps
  And a security section explains: choosing a 6-digit PIN, resetting a forgotten PIN with the local CLI, what the lockout and failed-attempt notice mean, using the phone upload code, checking the certificate fingerprint on first phone login (if Q18 = A), keeping the backup passphrase safe (if Q21 = yes), and the active wake word phrase (Q26)

Scenario: Followable
  Given a person who did not build the product
  When they follow the guide on a fresh Pi
  Then they reach a working Photo Frame with one reminder configured, without help
```

---

## Cloud-dependent story register (all `BLOCKED: requires human approval`)
| Integration | Stories carrying the BLOCKED tag | Partial dependencies (only a tagged scenario is blocked; the rest of the story is local) |
|---|---|---|
| C1 Google Photos | US-075, US-076, US-077 | US-083 (`@blocked-C1` scenario) |
| C2 Google Drive fallback | US-078 | none |
| C3 YouTube | US-068 | US-086 (`@blocked-C3` search-toggle scenario). US-065/US-066 are local-first. |
| C4 Spotify | US-071 | none |
| C5 YouTube Music | US-072 | none |
| C6 Open-Meteo weather | US-022 | none |
| C7 Cloud TTS | US-051 | none |
| C8 Claude API | US-057 | none (US-088 shows only "Not enabled") |
Total: **10 fully blocked stories + 2 blocked scenarios**. Every C1 to C8 integration has at least one tagged story.

**v0.4 check (T7):** no untagged story or scenario depends on C1 to C8. The contract (openapi.yaml 0.2.0) has no path for any cloud integration; they are listed only under `x-gated-integrations`, and `GET /api/v1/integrations` reports all eight as `disabled / not_approved`. Only local fallbacks remain on non-gated paths: "Weather is not set up" (US-022), local music when Spotify is unavailable (US-071), "Not enabled" for Claude in US-088, and the integrations status list (US-010). The C3 search toggle (US-086) is now tagged.

## Spikes (REQ §13), timeboxed investigations with no user-facing scope
| ID | Question | Before | Output | Linked |
|---|---|---|---|---|
| SPK-01 | Tamil/Telugu STT accuracy per Whisper size (tiny/base/small) on target Pi; Piper TA/TE voice availability and quality | P5 | Measured word error rate and latency per size, voice list, recommendation; human decision on C7 | Q1, Q2, US-040, US-041, US-049, US-051 |
| SPK-02 | gemma3:1b vs 4b quality (EN/TA/TE, 20 prompts each) and latency on target Pi | P6 | Accuracy sheet, latency, model recommendation; human decision on C8 | Q1, Q2, Q5, US-052, US-053 |
| SPK-03 | Spotify (2026 dev-mode rules, Web Playback SDK on Chromium ARM64) and YouTube Music embeddability | P9 | Feasibility verdict per integration | Q6, US-071, US-072 |
| SPK-04 | Google Photos Picker flow usability for the family; whether album refresh picks up new items; Drive fallback | P10 | Recommendation; human decision Q12 | Q12, US-076, US-077, US-078 |

## FR to story coverage check
Every FR in PRD v0.6 maps to at least one story. The mapping is in the PRD "Stories" column. Uncovered FRs: **0**. Stories with no FR are enabling stories traced to NFRs instead: US-090, US-092 and US-093. US-094 implements FR-140 (P3 part).

**Contract cross-check (T7, openapi.yaml 0.2.0):** every operation's `x-stories` points to an existing story, and every `x-phase` matches the story's release. The exceptions are listed for solution-architect in the BACKLOG v0.4 changelog. Admin operations that the contract places before P11 match A-26 (kiosk Admin mode in that phase).

---
### Changelog
- v0.1 2026-12-09 - initial backlog: 93 stories across 11 phase-epics plus 4 spikes (product-owner, T2).
- v0.2 2026-12-09 - answered architect questions. PO-2 (media playback counts as activity): US-006 AC. PO-3 (quiz deferral up to 15 min, never in Night/DND): US-060 AC. PO-5 (kiosk Admin mode with PIN pad; phone admin does not change kiosk mode): US-079 and US-006 AC. Added the cloud-dependent story register and tagged the Google-albums scenario in US-083. No scope change (product-owner).
- v0.3 2026-12-10 - folded in THREAT-MODEL v0.1.1 (SEC-01 to SEC-41) against PRD v0.4:
  - P1 stories US-001 to US-011 carry their §8.1 P1-Blocking controls as Gherkin "Security acceptance criteria".
  - New US-094 (P3): admin PIN setup, kiosk admin session and escalating shared lockout, moved from P11 per the API contract (FR-140 split P3/P11). The kiosk Admin-mode and "reminders still win" scenarios moved from US-079 to US-094. US-079 is now the P11 LAN phone admin (SEC-04/05/11/12/13/41, step-up, IPv6).
  - Every P2 to P11 story that a Gate-Pn or per-approval control names now has a "Security (Gate-Pn)" line, with Gherkin where behaviour is observable (e.g. US-013 /media, US-023 field limits and per-caller DTOs, US-025 TTS cache, US-040 mic indicator, US-042 privilege ceiling, US-052/054/056 LLM bounds and rate limits, US-067 media serving, US-068 sandboxed embeds, US-073 no face recognition, US-084 USB mount, US-089 backup encryption and restore validation, US-090 signed updates, US-092 security sign-off).
  - PO decisions applied: A-22 (reminder safety: US-023, US-028, US-030, US-044, US-045, US-081), A-23/A-17 revised (US-055, US-057), A-24 (escalating shared lockout: US-094, US-079), A-25 (JPEG/PNG/WebP only, HEIC rejected: US-012, US-077, US-084, US-085).
  - US-085 rewritten around the one-time upload code (working assumption pending Q19), SEC-14 limits and SEC-15 isolation, with a fallback scenario for Q19 option B.
  - Human-decision questions Q18 to Q27 referenced on the affected stories (US-025, US-040, US-049, US-079, US-085, US-089, US-090, US-092, US-093).
  - Phase change only (FR-140 PIN/session to P3); no REQ scope added or dropped (product-owner).
- v0.4 2026-12-10 - T7 consistency pass against PRD v0.5, openapi.yaml 0.2.0, websocket-events.md v0.2, ARCHITECTURE v0.2 and THREAT-MODEL v0.1.1:
  - Phase 1 and P3 admin AC now use the real contract names (getHealth/HealthPublic, listIntegrations, getStateSnapshot, setMode/cycleMode/goHome, simPressButton/simSensors/simClock/simMediaPlaying, state.snapshot, mode.changed, button.pressed, health.changed, setInitialAdminPin, changeAdminPin, KioskReminderCreate/AdminReminderCreate, /media with hash h). Contract schemes replace "kioskLoopback". 415 applies to every JSON operation. Same-mode 200 no-op, 422 for unknown modes, 409 for reminder_alert and mode.cycle_blocked. WS invalid-frame close 1008, oversize 1009, missing-Origin 403.
  - Added AC flagged by the architect: the P1 `pytest -m security` inventory (US-001); WS close 4401 when an admin session ends (US-094); backend→voice media.playing and mute closing the stream (US-040); per-file rejections[] codes on upload (US-085).
  - A-26: kiosk Admin-mode screens ship in the phase that needs them. US-080 and US-081 kiosk parts move to P3. Night settings in P4 (US-034), quotas + step-up in P6 (US-056, new AC), quiz schedules and review in P7 (US-059, US-060), catalogue add in P8 (US-066), focus point in P10 (US-074). US-074 and US-075 no longer depend on the P11 story US-079.
  - US-094: step-up in P3 is satisfied by current_pin; the step-up endpoint arrives in P6.
  - US-007: four service users (fc, fc-voice, fc-kiosk, ollama), pending Q29. US-007 OS image follows Q25. US-090 references Q28.
  - Cloud register: the unrestricted video search toggle in US-086 is tagged `@blocked-C3`; no other non-gated cloud path exists. The coverage note now cites PRD v0.5 and the contract cross-check.
  - Phase changes only (earlier); no REQ scope added or dropped (product-owner).
- v0.5 2026-12-10 - **post-Gate-1 clarifications; no scope change** (product-owner, PO-P1-docs), against PRD v0.6 and the frozen contract 0.2.1:
  - Human decisions of 2026-12-10 applied: Q4 → US-002 schema AC now cover REQ §6 plus X3, X5, X6, X8, X9 only (declined items must be absent), with product defaults; X-references added to US-012, US-013, US-018, US-026, US-027, US-059, US-080, US-083; declined X1/X2/X4/X7 stay in settings/config on US-062, US-064, US-070, US-018. Q25 → US-007 targets Bookworm. Q29 → US-007/US-008/US-012 use five users incl. `fc-decode` (P2). Q24 → new US-007 "SSH disabled" scenario; US-079 and US-092 updated.
  - Contract-phase references fixed: adminRescanPhotos is P3 (US-012 note, US-083, E-03 index); adminListQuestions + adminReviewQuestion P7 with US-059; schedule ops P7 with US-060; US-082 owns only the P11 question CRUD; US-080/US-081 operations accepted in P3.
  - QA ambiguity answers (TRACEABILITY §4): A-5 locked P1 Admin placeholder (US-003, US-005 S01); A-7 meaning of "handled the same way" in P1 (US-009); A-11 exact health status table (US-001); A-14 kiosk.sh waits for health 200, "Starting..." covers later outages (US-008). Product calls also made on A-1 (p95 over 100 events, US-004), A-3 (unit tests accepted in P1, E2E from P3, US-005), A-6 (seed step acceptable, US-002), A-9 (LAN bind refused until P11, US-011, PRD A-16), A-16 (one real-time smoke is enough, US-006). US-005 @offline scenario excludes reminder_alert.
- v0.6 2026-12-13 - **AC aligned with the implementation; no scope change** (product-owner, PO-US007-AC):
  - US-007 "install.sh sets up a clean Pi": `.env` mode 600 replaced by the ADR-018 split secret files, `/etc/family-companion/backend.env` (root:fc 0640) and `voice.env` (root:fc-voice 0640, token only); 0640 root-owned per SEC-101 (service user reads, cannot write). The fc-voice denial line now names `backend.env`.
  - US-011 "Secret file permissions on the Pi" reworded the same way (it repeated the old `.env` 600 wording).
  - US-007 operational scope: added the maintenance-boot note and scenario (`systemd.unit=multi-user.target`, SSH stays masked; RUNBOOK §7, check 25).
  - PRD v0.7 NFR-10 wording updated to match.
  - US-006 note aligned with the architect's ruling (ADR-028, ARCHITECTURE §6.1, P1-REVIEW): the inactivity timer is reset by buttons, `ui.activity`, voice and state-changing kiosk REST calls (POST/PUT/PATCH/DELETE); GET requests never reset it. This replaces "any kiosk REST call" (PO-US006).
- v0.7 2026-12-13 - **P1 UAT usability triage at sign-off (docs/uat/SIGNOFF.md); small P3 addition, no REQ scope change** (product-owner, PO-SIGNOFF):
  - New US-095 (P3, Should, S): rapid Mode taps each count one step (U-1), mode changes announced in a live region (U-5), a partial-failure message never covers the mode name (U-7 second part).
  - Notes added: US-094 (U-8/U-10: the 3 s hold has no on-screen hint by design; the setup documentation states it), US-035 (U-2: Night exit affordance decided at P4), US-091 (U-3 already covered by the 96 px elder target; U-9 "Mode" label reviewed with elder mode).
  - U-4 (cursor visible over buttons) is a P1 defect against US-003 and fix-now; no backlog change. U-7 first part (dev-only WebSocket console warning) needs no action.
