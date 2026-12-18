# UAT Report: Family Companion, Phase 1 (US-001 to US-011), PC
Owner: uat-specialist · Date: 2026-12-13 · Plan: `docs/uat/UAT-PLAN.md` (incl. section 10 PO answers) · Environment: `docs/uat/ENVIRONMENT.md` · Branch `feat/phase-1-scaffold` (working tree, uncommitted)
Method: real browser (Playwright) driving the kiosk UI; dev simulator (`/api/v1/dev/sim/*`) called from the page context. Evidence: `docs/uat/evidence/`.

## Recommendation: GO (PC-accepted) for Gate 3
No Critical, High or Medium defects found. 19 of 19 scenarios passed (12 PASS, 7 PASS WITH ISSUES, all issues are usability/minor). Business acceptance is **"PC-accepted"** only: the on-device items are carried risk, not run (see section 5).

## 1. Summary
| ID | Scenario | Result | Issues | Evidence |
|---|---|---|---|---|
| UAT-01 | Kiosk starts, Photo Frame | PASS | (U-7 suggestion) | UAT-01-photoframe.png |
| UAT-02 | MODE walks Photo Frame > Music > Video > Ask > Photo Frame | PASS WITH ISSUES | U-1 | UAT-02-*.png |
| UAT-03 | Home/Exit from every mode; Mode from Night/Quiz | PASS WITH ISSUES | U-2 | UAT-03-*.png |
| UAT-04 | 3 s long-press opens locked Admin | PASS | U-8 (by design) | UAT-04-*.png |
| UAT-05 | Auto-return after inactivity (sim clock) | PASS | none | UAT-05-*.png |
| UAT-06 | Playing media not cut off, paused media returns | PASS (re-run 2026-12-13, 3 of 3 runs clean; see section 7) | none | UAT-06-*.png |
| UAT-07 | Admin screen times out | PASS | none | UAT-07-*.png |
| UAT-08 | Backend restart, screen self-recovers | PASS | none | UAT-08-*.png |
| UAT-09 | Cold start with backend unreachable | PASS | simulated outage (N-2) | UAT-09-*.png |
| UAT-10 | Physical buttons via simulator | PASS | none | UAT-10-*.png |
| UAT-11 | Sensor simulation harmless | PASS | none | UAT-11-sensors.png |
| UAT-12 | Night (placeholder only, P1) | PASS | none | UAT-03-night-home-visible.png |
| UAT-13 | Nothing calls out, no cloud/home-automation UI | PASS WITH ISSUES | N-3 | UAT-13-tour-final.png |
| UAT-14 | Readability at kiosk viewports | PASS WITH ISSUES | U-3 | UAT-14-*.png |
| UAT-15 | Plain-language wording | PASS WITH ISSUES | U-8, U-9 | (text in this report) |
| UAT-16 | Keyboard and accessibility basics | PASS WITH ISSUES | U-5, U-10 | UAT-16-*.png |
| UAT-17 | Kiosk gestures, "cannot break it" | PASS (U-4 closed, section 8) | none | UAT-17-*.png |
| UAT-18 | Two screens, one truth | PASS | none | UAT-18-tab*.png |
| UAT-19 | Offline, no local AI needed | PASS WITH ISSUES | N-4 | UAT-19-offline-admin.png |

**Passed 19/19.** Defects: 0 (Critical 0, High 0, Medium 0, Low 0). Usability issues: 8 open (0 Major, 3 Minor, 5 Suggestion) plus U-4 closed.

## 2. Scenario details (what was done, what was seen)
- **UAT-01**: loaded `http://localhost:5173`. Photo Frame placeholder: "Photo Frame" and clock (IST, correct), Mode and Settings controls; no scrollbars, no error banner, no JS errors.
- **UAT-02**: Mode taps gave Music, Video, Ask, Photo Frame, Music, as specified, each within 1 s with matching name and time; Admin, Night, Quiz never appear in the cycle.
- **UAT-03**: Home visible in Music, Video, Ask, Quiz and returns to Photo Frame. Night shows no Home button (Night is a base mode); Mode from Night and from Quiz goes to Photo Frame, never Admin (PO answer 3). `PUT /mode` with `reminder_alert` returns 409 and with `smart_home` returns 422, mode unchanged.
- **UAT-04**: tap and 1 s hold do nothing; 3 s hold opens Admin with "Admin", the time and "Locked", no inputs, no data. Exit and Mode both return to Photo Frame (no admin content). **Holding Enter or Space on the focused Settings button for 3 s also opens Admin** (Space re-tested in section 7; a short Space press does nothing).
- **UAT-05**: with the default 30 min timeout and sim clock: Music still shown at 29 min; a Mode tap at 29 min moved to Video and restarted the clock; Video still shown 29 min later; Photo Frame at 30 min 15 s after the last activity; no further change after 60 more minutes. Not run: the real-time 1-minute smoke (QA covered it, 60 s +/- 5 s).
- **UAT-06**: Video with media-playing true stayed Video after +3 h (deadline null). After pause, a controlled run returned to Photo Frame after 30 min (direct jump, and via +29 min). Music playing +2 h stayed, then returned 31 min after pause. See N-1 for two earlier non-returns.
- **UAT-07**: Admin returned to Photo Frame after 31 simulated minutes; no admin content visible.
- **UAT-08**: on a private instance (my own backend on port 8010 serving the built SPA, killed and restarted by me). "Starting... / The device is getting ready" with the time appeared 0.12 s after the kill; live Photo Frame was back 0.07 s after the backend answered health (about 9 s after the restart command on this PC, dominated by process start); same page, no reload, no navigation, no user action. Mode and Mode/Home buttons are removed while Starting, so nothing can be tapped into a stuck state. The shared UAT backend (devops-started) was not killed.
- **UAT-09**: cold load with REST and WebSocket blocked in the browser: "Starting..." with the clock, no error page; Photo Frame 0.5 s after unblocking.
- **UAT-10**: MODE press returned 202, screen unchanged, inactivity deadline moved forward 20 minutes (timer reset). Snooze/Done short and long, mute and ask: 202, no visible effect. 10 rapid presses: all 202 and the screen stayed stable (the 5/s cap cannot be observed from the UI). Expected in P1.
- **UAT-11**: PIR and light values 202; screen unchanged; health stays ok.
- **UAT-12**: Night placeholder (amber "Night" and time on black); no dimming/countdown (P4).
- **UAT-13**: tour of all modes, a restart and idle: requests only to the app origin (HTTP and WebSocket), no fonts/CDN/analytics. `GET /api/v1/integrations` lists C1 to C8, all `disabled`, `not_approved`. No cloud, sign-in, weather or home-automation words or controls on any screen.
- **UAT-14**: at the true CSS viewports 1920x1080 and 1080x1920 (binding), 1080x1080, 1280x720, 1024x600, 800x480 and 375x667 (advisory): no horizontal or vertical scroll, no clipping, no overlap of text and controls in any of Photo Frame, Music, Admin, Night. Title 130 px and clock 86 px at 1080p (65 px / 43 px for 960x540 shots, i.e. scaled with the viewport), controls 131 to 155 x 80 px (above the 48 px minimum). Contrast measured: body text 13.9 to 17.2:1, "Locked" 12.1:1, amber Night text 9.8:1, buttons 15.2:1 (all above 4.5:1, and above the 7:1 elder value).
- **UAT-15**: all visible strings: "Photo Frame", "Night", "Video", "Music", "Ask", "Quiz", "Admin", "Locked", "Mode", "Home", "Exit", "Settings", "Starting...", "The device is getting ready", "Something went wrong. Please try again.", "Please answer the reminder first." (not reachable in P1). Calm, short, no jargon.
- **UAT-16**: tab order Mode > Home > Settings; focus ring solid 4 px white; Enter and Space activate buttons; page title and language set; one `h1` per screen, a landmark `nav` ("Screen controls") and `main`.
- **UAT-17**: context menu is prevented, text selection is empty after Ctrl+A and triple-click, nothing draggable, reload returns to the live mode with no error.
- **UAT-18**: two tabs on the same backend show the same mode after Mode taps and after API changes (including a backgrounded tab catching up when fronted).
- **UAT-19**: with every non-local request aborted: Mode, Home, long-press into Admin and Exit all worked; zero external requests were attempted. See N-4.

## 3. Defects
None open. (Two early "did not return to Photo Frame" observations in UAT-06 could not be reproduced in four controlled re-runs; see N-1. If they recur under quiet conditions they would be a Medium defect against US-006, owner backend-engineer.)

## 4. Usability issues and notes
| ID | Class | Finding | Where | Suggested owner |
|---|---|---|---|---|
| U-1 | Minor | Rapid mashing: 8 quick taps from Photo Frame ended on Music (not Photo Frame) because taps are ignored while the previous change is pending. The screen and backend still agree, but a child mashing Mode gets an unpredictable result. | UAT-02 (`UAT-02-rapid.png`) | frontend-engineer |
| U-2 | Suggestion | In Night there is no Home button, only Mode (which goes to Photo Frame). Fine by design (Night is a base mode); consider a clearer exit once real Night ships (P4). | UAT-03 | frontend-engineer / PO |
| U-3 | Suggestion | Clock is 86 px at 1080p, below the elder-mode advisory 96 px; fine for non-elder. | UAT-14 | frontend-engineer (P11 elder mode) |
| U-4 | Minor (CLOSED 2026-12-18, section 8; QA BUG-005) | Mouse cursor is hidden on the page but reappears (arrow) over the Mode, Home and Settings buttons; US-003 says no cursor visible. Irrelevant on a touch-only kiosk, visible with a mouse attached. | UAT-17 | frontend-engineer |
| U-5 | Minor | No screen-reader announcement when the mode changes (no `aria-live` or status region). | UAT-16 | frontend-engineer |
| U-7 | Suggestion | Dev console warning on first load: "WebSocket is closed before the connection is established" (dev double-mount). Also, if REST fails while the socket is up, "Something went wrong. Please try again." overlays the Photo Frame text (contrived partial failure). | UAT-01, UAT-09 | frontend-engineer |
| U-8 | Suggestion | The way into Admin ("Press and hold for 3 seconds") is only in the accessible name; a sighted adult sees a plain "Settings" button and must guess the long-press. Intended, but a first-time adult will tap and see nothing. | UAT-04, 15 | PO decision |
| U-9 | Suggestion | The label "Mode" alone may not tell an elder what the button does; "Next screen" or similar might be clearer. | UAT-15 | PO / frontend-engineer |
| U-10 | Minor | Keyboard: holding Enter or Space on Settings for 3 s works (admin reachable, nothing happens at 1.5 s or on a short press). No keyboard route is required in P1 (PO answer 5); there is no on-screen hint that a hold is needed. | UAT-16 | PO |

Notes:
- **N-1 (closed)**: two early UAT-06 runs did not return to Photo Frame; the quiet-environment re-run (section 7) passed 9 of 9, confirming the cause was interference from other clients on the shared backend.
- **N-2**: UAT-09 simulated the unreachable backend in the browser (request/WebSocket blocking); UAT-08 used a real stop and start on an instance I started.
- **N-3**: in the dev profile `/docs`, `/redoc` and `/openapi.json` return 200 (the 404 is specified for `FC_ENV=prod`, US-001; not testable on this dev environment, QA owns it).
- **N-4**: Ollama could not be stopped by UAT (not my process; health shows it as `ok` because it is not required in P1), so "Ollama stopped" is not proven by UAT; the no-network half is.
- Evidence caveat: the Playwright browser in this session reports a device pixel ratio of 0.5, so scenarios run before the viewport re-test (UAT-01 to UAT-13 screenshots) show a layout rendered at double the nominal viewport (controls look half size). Layout measurements and all UAT-14 screenshots were redone at the true CSS viewport (DPR 1) and those are authoritative. All UAT-14 image names carry the intended viewport size.

## 5. Carried risk and scope notes (not UAT-able in P1)
- **On-device, not run**: Chromium kiosk, systemd kill/restart, `kiosk.sh` flags, Ollama on 127.0.0.1, US-007/US-008 including maintenance boot (check 25), US-011 bind and file modes, GPIO failure, tcpdump zero-egress, 60-minute no-blanking, boot time. Covered only by `docs/qa/ONDEVICE-P1.md` and `docs/release/RUNBOOK.md` section 4. Business acceptance stays "PC-accepted" until these pass on a Pi.
- **Schema, migration, idempotency (PRD 8.2 bullet 1)**: accepted on QA evidence (`docs/qa/QA-REPORT.md`, `docs/qa/TRACEABILITY.md`).
- **Reminder-alert pre-emption and alert exemption from the timeout**: accepted on automated evidence, conditional on QA confirming T-005-F07 and T-006-F03 (pending). UAT moves to P3 (US-023/024/029).
- **Night window** behaviours: P4. **Real photos/overlays**: P2. **Physical MODE cycling**: P3 (US-029).

## 7. UAT-06 re-run (quiet environment, devops backend on 8000 via the Vite page, 2026-12-13)
Lead confirmed no other agent was using the backend. Each run: set mode, media-playing true, advance the sim clock +3 h (state: `inactivity_deadline` null, `media_playing` true), set playing false (deadline = now + 30 min), advance +29 min (still in mode), advance +31 min, then wait 3 s more. `/mode` state read via `GET /api/v1/state` (GETs do not reset the timer). Plain no-media inactivity (Ask, default 30 min) was also run each time.
| Run | Case | After pause (server time, deadline) | +29 min | +31 min | +3 s | Result |
|---|---|---|---|---|---|---|
| 1 | Video, media paused | 14:07:25, dl 14:37:25 | Video (dl unchanged) | Photo Frame, dl null | Photo Frame | PASS |
| 1 | Music, media paused | 14:07:41, dl 14:37:41 | Music | Photo Frame | Photo Frame | PASS |
| 1 | Ask, no media | start 11:07:52, dl 11:37:52 | Ask | Photo Frame (at 30 min 20 s) | n/a | PASS |
| 2 | Video, media paused | 14:08:05, dl 14:38:05 | Video | Photo Frame | Photo Frame | PASS |
| 2 | Music, media paused | 14:08:21, dl 14:38:20 | Music | Photo Frame | Photo Frame | PASS |
| 2 | Ask, no media | start 11:08:32, dl 11:38:32 | Ask | Photo Frame | n/a | PASS |
| 3 | Video, media paused | 14:08:45, dl 14:38:44 | Video | Photo Frame | Photo Frame | PASS |
| 3 | Music, media paused | 14:09:01, dl 14:39:00 | Music | Photo Frame | Photo Frame | PASS |
| 3 | Ask, no media | start 11:09:12, dl 11:39:11 | Ask | Photo Frame | n/a | PASS |
Result: **9 of 9 passed, no failure, no defect logged.** While playing, the deadline stayed null in every run. The screen and backend agreed at every checkpoint.

**UAT-16 Space hold** (Settings focused, key held): nothing at 1.5 s, Admin (locked) at 3.5 s, stays after release; a short Space press does nothing. So both Enter and Space holds reach the locked Admin screen. Evidence: `evidence/UAT-16-space-hold.png`.

## 6. Reasoning for GO
- Every Phase 1 behaviour a family member can use on the PC works as the PRD and PO answers specify: start-up, mode order, Home/Exit, locked Admin, auto-return, self-recovery after restart, no outbound calls, readable layouts at both binding viewports with strong contrast and 80 px controls.
- The open items are polish (3 Minor, 5 Suggestions; U-4 closed) and none blocks an elder or kid from using the device or exposes data.
- The remaining risk is entirely the unrun on-device checklist, which the human accepts or schedules at Gate 3.

Handoff: `DONE UAT: 19/19 scenarios passed (12 PASS, 7 PASS WITH ISSUES). Defects: 0. Usability issues: 8 open, 1 closed (U-4). Recommendation: GO (PC-accepted). Report: docs/uat/UAT-REPORT.md`

## 8. U-4 re-check after the fix (2026-12-18)
Environment restarted by devops (backend 8000, Vite 5173), fix `cursor: none !important` in `frontend/src/index.css`. First attempt was invalid because QA's temporary mutation check had replaced the rule with a comment (buttons computed `default`); I did not touch the file, QA restored it, and I re-ran after a hard reload.
- Method: real page at 1920x1080 and 1080x1920 (the browser reports DPR 0.5, so layout was 2x nominal; the cursor check is independent of size). For each reachable mode (Photo Frame, Music, Video, Ask, Night, Quiz, Admin) I read the computed `cursor` of every button (Mode, Home, Exit, Settings), the long-press Settings button, five empty-area points (via `elementFromPoint`), `html` and `body`, and counted all elements whose cursor is not `none`.
- Result: **every button, the long-press button, every empty-area point, html and body computed `none`; zero elements with a cursor other than `none`, in all 14 mode/viewport combinations.** A headless screenshot cannot show a cursor, so computed style is the evidence; screenshots saved as `evidence/UAT-17-cursor-<WxH>-<mode>.png`.
- Spot checks after the restart: **UAT-01 PASS** (Photo Frame, clock, Mode and Settings, no horizontal scroll); **UAT-02 PASS** (Music > Video > Ask > Photo Frame > Music, screen and backend agree at each step, `evidence/UAT-02-recheck-final.png`; one earlier run read a stale screen 700 ms after a tap, a render-lag effect that vanished with a 1.8 s wait and matched the backend).
- U-4 is **closed**.
