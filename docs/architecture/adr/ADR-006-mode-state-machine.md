# ADR-006: Mode state machine owned by the backend
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
REQ §5.1 defines:
- the modes: Photo Frame (default idle), Night, Video, Music, Ask, Reminder Alert, Quiz, Admin;
- auto-return after inactivity (30 min; Reminder Alert exempt).

REQ §2 adds the MODE button, which cycles Photo > Music > Video > Ask. Mode changes come from voice, GPIO, touch, schedules and reminders, and most of these sources are not the UI. US-005 and US-006 give testable rules, including snake_case ids, `mode.changed` within 100 ms, 4xx for unknown modes, and no event when the timer expires in a base mode.

## Options considered
1. **The frontend owns the mode.** Pros: simple UI. Cons: GPIO, voice and the scheduler are in the backend; races on reconnect; state is lost on browser reload.
2. **A backend `ModeManager` owns the mode with an explicit transition table; the UI is a projection.** Pros: one source of truth, testable without a browser, survives UI reloads. Cons: the UI must round-trip for changes (local, ms).
3. **A state-machine library** (e.g. `transitions`). Pros: features. Cons: an extra dependency for 8 states.

## Decision
Option 2, hand-written (a small table plus tests).

**Mode ids**: `photo_frame, night, video, music, ask, reminder_alert, quiz, admin`.

**Mode classes**:
- **Base mode**: `night` inside the night window (from P4), else `photo_frame`.
- **Replace modes**: `music, video, quiz, admin`.
- **Transient modes**: `ask, reminder_alert`. They are pushed on a return stack (max depth 3) and popped when finished.

**Reminder alerts**:
- `reminder_alert` pre-empts every mode and is exempt from inactivity.
- On resolve, the device pops to the remembered mode, or to the base mode if that mode's inactivity expired in the meantime.

**Night entry** changes the base mode and never interrupts an active replace mode.

**MODE button**:
- It cycles `photo_frame → music → video → ask`, skipping modes whose capability is absent (no skipping in P1).
- It is ignored while an alert is shown, because SNOOZE/DONE acts then: short press = snooze, long press ≥ 2 s = done (PRD A-15).

**Inactivity timer**:
- It lives in the backend.
- It is reset by touch (`ui.activity`), voice commands, buttons and API interactions.
- It is suspended while media is actively playing (`ui.media {playing:true}`); paused/ended does not count (PRD A-19).

**Scheduled quiz** (PRD A-20): deferred while in video, music, ask, admin, quiz or reminder_alert. It is asked within 5 s of returning to `photo_frame` if within 15 min of the schedule, otherwise skipped (`busy`). It is skipped silently in night/DND (`night`).

**Events and errors**:
- Every transition emits `mode.changed {mode, previous, reason, stack}`.
- An unknown id returns 422 listing the allowed ids; a disallowed transition returns 409.

**Admin** (PRD A-21): on the kiosk it is a mode entered by a 3 s long-press on the settings control (not in the MODE cycle), with an on-screen PIN pad. It ends, along with the kiosk admin session, on exit, on inactivity (→ `photo_frame`), or when pre-empted by `reminder_alert` (after acknowledgement → `photo_frame`, reason `admin_session_ended`). Phone admin (P11) never changes the kiosk mode or emits `mode.changed`.

## Consequences
- Mode logic is deterministic and unit-testable, and reconnecting UIs always render the right screen.
- The PO answers (A-19, A-20, A-21) are parameters of the table and the timer, not structural changes.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **Admin mode is not an admin session (SEC-02, P1-B).** `PUT /mode {mode: admin}` only shows the PIN pad; every admin action still needs `adminSession` (ADR-021). The admin PIN and kiosk admin session are delivered in P3 (US-094).
- **Privilege ceiling (SEC-07, P1-B rule).** Mode changes requested by voice or typed intents are kiosk-level; no intent enters `admin` with a session or changes security settings (ADR-023).
- The shared lockout escalates 5 → 15 → 60 min (PRD A-24); the "5 tries → 5 min" wording elsewhere in v0.1 documents is superseded.
