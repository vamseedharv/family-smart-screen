# WebSocket events: Family Companion
Owner: solution-architect · Status: v0.2.2 (2026-12-10; frozen with `openapi.yaml` 0.2.1 at Gate 1; v0.2.2 adds clarifying notes from ADR-028 only, no schema or event change) · Related: ADR-005, ADR-002, ADR-006, ADR-008, ADR-017, ADR-018, ADR-021

`openapi.yaml` is the single source for **payload schemas** (`components.schemas.Ws*`, `StateSnapshot`, `ReminderAlert`, ...) and the channel table (`x-websocket`). This document defines the **semantics**: connection lifecycle, ordering, auth, who sends what and when. If the two disagree, raise it with solution-architect. Do not pick one yourself.

## 1. Channels
| Channel | Peers | Auth | Phase |
|---|---|---|---|
| `/ws` | kiosk SPA (Chromium on the device), admin SPA (kiosk Admin mode from P3; phone from P11) | **Every upgrade** (ADR-017, SEC-01): `Host` must be in the configured Host allow-list (else 400), and `Origin` must be in the **configured constant** allowed-origin set (`http://127.0.0.1:8000`; `http://localhost:5173` only when `FC_ENV=dev`; the configured LAN origin from P11), else 403. The allowed origins are **never derived from the request's `Host`**: under DNS rebinding `Host` and `Origin` are both the attacker's name, so "Origin equals my own host" would pass. Then **one** of: **Kiosk**: TCP peer is loopback **and** query `?client=kiosk` (a non-loopback peer sending `client=kiosk` gets 403). Browsers cannot set custom headers on a WebSocket, so the Origin check replaces `X-FC-Client`. **Admin**: valid `fc_admin` cookie. Default deny (SEC-02): anything else gets 403. | P1 |
| `/internal/voice` | `voice.service` ↔ backend | Loopback peer only, plus `Authorization: Bearer $FC_INTERNAL_TOKEN` (header only, never the query string; ≥ 256 bits; constant-time compare with `hmac.compare_digest`; SEC-06). Refused with 403 otherwise. **Any request carrying an `Origin` header is rejected** (403), so no browser page can reach it (SEC-01d). **One active connection**: a new valid connection replaces the old one, logged at WARNING. The token reaches voice.service through its own credential file, never the backend `.env` (ADR-018, SEC-23). | P1 stub, P5 full |

**Limits (SEC-18, ADR-017):** uvicorn `ws_max_size=65536` (frames ≤ 64 KB in both directions); at most **8** concurrent `/ws` clients (the 9th handshake gets 403 `ws.too_many_clients`; this is an HTTP denial response before the upgrade, with an `application/problem+json` body carrying the code, never a close frame or close reason; ADR-028 D3); per-client send queue of 256 frames (§3 rule 4).

## 2. Envelope
Every frame is one JSON text message matching `WsEnvelope`:
```json
{ "v": 1, "type": "mode.changed", "id": "01JF0Y6Q3V8K2C9T4N7B5R1M0Z", "seq": 42,
  "boot_id": "7f1d6c2e-2b1c-4c0e-9d3a-0b6f2f1f4a10", "ts": "2026-12-09T06:30:00.012Z",
  "correlation_id": null, "payload": { "mode": "music", "previous": "photo_frame", "reason": "touch", "stack": [] } }
```
- `seq` and `boot_id` are set only on server→client frames. `seq` starts at 1 after each boot and is shared by all clients, so a client may legitimately see gaps when events are filtered for it (see §5). Only a **jump backwards or a new `boot_id`** forces a resync.
- `correlation_id` links related events: `rem-<id>-occ-<due_at>` for a reminder occurrence, the `interaction_id` for a voice interaction, and the `X-Request-ID` for events caused by a REST call.
- Frames are at most 64 KB. Larger data (photo lists, history) is fetched over REST.

## 3. Lifecycle (`/ws`)
```mermaid
sequenceDiagram
  participant C as Client (kiosk)
  participant S as Backend /ws
  C->>S: WS handshake (?client=kiosk, Origin check)
  S-->>C: state.snapshot (seq = current)
  C->>S: hello {client: kiosk, last_boot_id, last_seq}
  loop every 20 s
    S-->>C: ping
    C->>S: pong
  end
  S-->>C: events (mode.changed, reminder.alert, ...)
  Note over C: socket closes / 45 s silence
  C->>S: reconnect after 250 ms, 500 ms, 1 s, 2 s, 2 s ... (±20 % jitter)
  S-->>C: state.snapshot (replaces all local state)
```
Rules:
1. **The first server frame is always `state.snapshot`.** The client replaces its whole live state with it. US-004 requires this to be received on every connect and reconnect.
2. The UI is a **projection** of server state. It never assumes a REST call succeeded until the matching event, or the REST response, arrives.
3. **Delivery** is at-most-once. There is no replay buffer, and recovery is by snapshot.
4. **Latency target:** publish → client receipt ≤ 200 ms on the device (US-004). The backend sends to each client through a bounded queue (256 frames). A client whose queue overflows is disconnected; it reconnects and gets a snapshot. One slow client can never block the others.
5. **Reconnect:** the kiosk is back within 5 s of the backend being healthy (backoff cap 2 s). While disconnected, the kiosk shows the "Starting..." clock state (US-003).
6. **Client → server frames** are only `hello`, `pong`, `ui.activity` (at most 1 per 10 s per client) and `ui.media` (P8; on each play/pause/end change).
   - `ui.activity` above the rate (ADR-028 D4): the first frame is accepted, then at most one per 10 s measured from the last **accepted** frame. Extra frames are dropped silently (no timer reset, DEBUG log, at most one WARNING per client per minute) and do **not** count as invalid frames.
   - Anything else, non-JSON, or schema-invalid input is dropped with a WARNING log line. The connection stays open (US-004).
   - More than 20 invalid frames per minute from one client closes that socket with code 1008.
7. **No commands over `/ws`.** Client frames never change server state except `ui.activity` (inactivity timer) and `ui.media` (inactivity suspension). Everything else goes through REST, where auth, Origin, Content-Type and body limits apply (ADR-017).
8. **Admin sessions over `/ws`:** when the admin session behind a socket ends (logout, PIN change, idle/absolute timeout, kiosk Admin mode exit), the server closes that socket with code 4401. The client reconnects as `kiosk` (on the device) or shows the PIN prompt (phone).

## 4. Event catalogue (server → client on `/ws`)
Payload schemas are in `openapi.yaml`. "Kiosk/Admin" shows which client types receive the event.

| Type | Emitted when | Kiosk | Admin | Phase / stories |
|---|---|---|---|---|
| `state.snapshot` | On connect; after a restore | ✔ | ✔ (no voice text) | P1 US-004 |
| `ping` | Every 20 s | ✔ | ✔ | P1 |
| `mode.changed` | Any kiosk mode transition (≤ 100 ms after the cause). **Never** for phone admin sessions (A-21). | ✔ | ✔ | P1 US-005/006 |
| `settings.changed` | Effective settings changed (Admin save, YAML reload) | ✔ | ✔ | P1 |
| `capabilities.changed` | A capability flips (device plugged in/removed, integration enabled) | ✔ | ✔ | P1 US-009/010 |
| `health.changed` | A subsystem changes ok/degraded/absent | ✔ | ✔ | P1 US-009 |
| `system.notice` | Localisable notices: `clock_unsynced`, `config_rejected`, `voice_unavailable`, `llm_quota_exhausted`, ... | ✔ | ✔ | P1 |
| `button.pressed` | A physical or mock button press (identical payload for both, US-009). Sent for UI feedback; the backend has already acted on it. | ✔ | – | P1 (mock) / P3 |
| `photo.command` | Voice/remote photo control: next, previous, pause, resume, show {category} | ✔ | – | P2/P5 US-043 |
| `photo.playlist.changed` | New import, hide, date rule at midnight → the client refetches the playlist | ✔ | – | P2 |
| `reminder.prealert` | Optional pre-alert | ✔ | ✔ | P3 US-026 |
| `reminder.alert` | Occurrence fires, and each repeat attempt (`attempt` increments) | ✔ | ✔ | P3 US-024/027 |
| `reminder.updated` | Any status, snooze or due change, including missed | ✔ | ✔ | P3 |
| `speech.started` / `speech.ended` | Each utterance; the UI ducks/pauses media; `interrupted=true` when pre-empted | ✔ | – | P3 US-025 |
| `night.state` | Night enter/leave, brightness steps (dimming/brightening) | ✔ | ✔ | P4 US-034/036 |
| `display.state` | Screen off/on (inactivity, PIR, reminder, touch) | ✔ | – | P4 US-037 |
| `mic.state` | Mic availability, capturing or muted changes (drives the mic indicator) | ✔ | ✔ | P5 US-048 |
| `voice.state` | idle → listening → heard (with `text`) → thinking → speaking | ✔ | state only, never `text` | P5 US-047 |
| `assistant.answer` | Streaming answer deltas; `done=true` at the end | ✔ | – | P6 US-054 |
| `quiz.question` / `quiz.result` | Scheduled or on-demand question; answer result | ✔ | ✔ (result) | P7 US-060..063 |
| `media.command` / `media.state` | Voice/button playback control; now playing | ✔ | – | P8/P9 |

### 4.1 Ordering guarantees
- Events caused by one action are published in causal order. Example for a reminder: `mode.changed (→ reminder_alert)` → `reminder.alert` → `speech.started` → `speech.ended`.
- On acknowledgement: `reminder.updated` → `mode.changed (pop)`.
- No ordering is guaranteed across unrelated sources.

## 5. Behavioural rules tied to events (PRD A-19..A-21)
- **Media activity (A-19):** while `ui.media {playing:true}` is the latest report (or the P1 dev hook `PUT /api/v1/dev/sim/media-playing`), the inactivity timer is suspended and `ModeState.inactivity_deadline` is `null`. On paused or ended, the timer restarts from that moment.
- **Quiz deferral (A-20):** a scheduled quiz that comes due while the mode is video, music, ask, admin, quiz or reminder_alert does **not** interrupt and emits nothing.
  - If the device returns to `photo_frame` within 15 min of the scheduled time, `quiz.question` is emitted within 5 s of the `mode.changed` to `photo_frame` (`mode.changed.reason` is unchanged; the quiz itself enters `quiz` with reason `quiz_schedule`).
  - Otherwise the quiz is skipped for the day with log reason `busy`.
  - During night/DND it is skipped (log reason `night`), with no sound and no screen change.
  - A skipped quiz writes no `quiz_scores` row and emits no event.
- **Kiosk admin (A-21):**
  - Kiosk admin is entered by a 3 s long-press on the settings control (`PUT /api/v1/mode {mode: admin}`); it is not in the MODE cycle.
  - When it ends (exit, inactivity timeout, or pre-emption by `reminder_alert`), the kiosk admin session is invalidated.
  - After the alert is acknowledged, the mode goes to `photo_frame` with `mode.changed.reason = admin_session_ended`.
  - Phone admin sessions never cause `mode.changed`.
  - The PIN lockout counter is shared between kiosk and phone and **escalates**: 5 consecutive failures → 5 min, then 15 min, then 60 min (cap), plus a global limit of 30 attempts per hour (SEC-10, ADR-021). Wrong `current_pin` values on `PUT /api/v1/admin/pin` and wrong step-up PINs count too.
  - Entering Admin mode never creates an admin session; it only shows the PIN pad (SEC-02).

## 6. `/internal/voice` protocol (voice.service ↔ backend)
Same envelope. `seq`/`boot_id` are set by the backend only. Schemas are in `openapi.yaml` (`VoiceWake`, `VoiceHeard`, `VoiceError`, `LeaseRequest`, `LeaseReply`, `CaptureStart`, `MicState`, `WsSpeech`).

| Direction | Type | Meaning |
|---|---|---|
| voice → backend | `hello {service: voice, version}` | First frame after every connect **and reconnect**. The backend replies, in this order, with `mute.set` (current mute state) and `media.playing` (current effective media-playing flag), so a restarted voice.service never starts with the wake word un-suppressed while media plays. |
| voice → backend | `voice.wake {source, score}` | Wake word / button / PTT accepted. The backend enters `ask` (push) and ducks media. |
| voice → backend | `lease.request {lease_id, kind: stt}` | Asks the heavy-task arbiter for an STT lease (ADR-008). |
| backend → voice | `lease.granted / lease.denied / lease.revoked {lease_id, ttl_ms, reason}` | Arbiter reply. On revoked, voice aborts STT immediately. |
| voice → backend | `voice.listening {interaction_id}` | Capturing the utterance (UI "Listening"). |
| voice → backend | `voice.heard {interaction_id, text, lang, lang_prob, duration_ms}` | Final transcript. The backend runs the intent router, then the LLM if unmatched (P6). |
| voice → backend | `voice.error {code, interaction_id}` | no_speech, stt_failed, mic_error, lease_denied or timeout. The backend pops `ask`. |
| voice → backend | `lease.release {lease_id}` | STT done. |
| voice → backend | `mic.state {available, capturing, muted}` | Mirrored to `/ws` as `mic.state`. |
| backend → voice | `capture.start {source, lang_hint}` / `capture.cancel` | Physical Ask button, on-screen Ask, PTT, Stop. |
| backend → voice | `mute.set {muted}` | Mute button or software mute. While muted, voice runs **neither** wake-word detection **nor** capture: the audio input stream is **closed**, not just ignored (SEC-35b). |
| backend → voice | `speech.started / speech.ended` | Wake word is suppressed while the device speaks (self-trigger guard). |
| backend → voice | `media.playing {playing}` | Wake word is also suppressed while device media is playing (SEC-35d; TV-style self-trigger, AC-20). The Ask button and push-to-talk still work. Sent on every change of the effective media-playing flag and once after each voice `hello` (P5; P8 when media exists). |
| both | `ping` / `pong` | Every 20 s. 45 s of silence counts as disconnected. |

Failure rules:
- Backend unreachable → voice stops all capture and **closes the mic within 5 s** of the backend stopping (PRD v0.4 assumption; on loopback a stopped or killed backend closes the socket at once, so detection is immediate; the 45 s heartbeat is only a backstop), then retries with backoff 250 ms → 5 s.
- Voice disconnected → the backend revokes its lease, emits `mic.state {available:false}` and `health.changed {subsystem: voice, status: absent}`. Reminders and buttons are unaffected.
- **Privacy:** no frame ever carries audio. Transcripts travel only on this loopback channel and to the kiosk `voice.state`. They are never persisted, never sent to admin clients, and are logged only at DEBUG with `FC_LOG_CONTENT=1` (refused in prod; SEC-22, SEC-35e).
- **Mic indicator (SEC-35c):** the kiosk shows a small persistent "mic on" icon whenever `mic.state.capturing` is true (wake-word listening counts as capturing), a prominent "Listening" state during STT, and a "Muted" icon when muted.
- **Privilege ceiling (SEC-07, ADR-023):** `voice.heard` can only lead to kiosk-level actions. No intent changes settings, PIN, quotas, integrations, content-safety flags or approvals, and no intent cancels or deletes an admin-created or `critical` reminder.

## 7. Testing hooks
- Integration tests connect with the FastAPI TestClient WebSocket and assert snapshot-first, ordering, the ≤ 200 ms publish→receive budget, fan-out to 2 clients, and malformed-frame tolerance (US-004).
- The dev simulator endpoints (`/api/v1/dev/sim/*`, dev only, `kioskClient` + JSON required even in dev; SEC-21) drive `button.pressed`, sensors, utterances, the clock and the media-playing flag, so E2E tests can exercise every event without hardware.
- **Security tests (SEC-40, P1):** handshake with `Host: evil.test` → 400; `Origin: http://evil.test` → 403; rebinding shape (`Host: evil.test:8000` + `Origin: http://evil.test:8000` from loopback) → 400; `?client=kiosk` from a non-loopback peer → 403; no Origin → 403; 9th client → 403; a 70 KB frame closes the socket (1009); `/internal/voice` with any `Origin` → 403, with the token in the query string → 403, with a wrong token → 403.

## Changelog
- v0.1 2026-12-09 (T4): initial semantics.
- v0.2 2026-12-10 (T6): threat-model controls. Constant allowed origins and the Host allow-list (SEC-01, ADR-017); default deny and the 8-client / 64 KB limits (SEC-02, SEC-18); `/internal/voice` rejects `Origin`, has one active connection and gets its token from a voice-only credential (SEC-06, SEC-23, ADR-018); admin socket closed (4401) when its session ends; escalating shared lockout (SEC-10); mute closes the stream, wake word suppressed during media playback, persistent mic indicator (SEC-35); the intent privilege ceiling (SEC-07); WS security test list.
- v0.2.2 2026-12-10 (scaffold, ADR-028): clarified the 9th-client refusal (HTTP denial response with problem body, D3) and `ui.activity` rate overflow (dropped, not counted as invalid, D4). Check order for upgrades per ADR-028 D1. No schema change.
- v0.2.1 2026-12-10 (T6.1): the backend sends the current `media.playing` (after `mute.set`) in reply to every voice `hello`, including reconnects.
