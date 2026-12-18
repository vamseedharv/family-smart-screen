# UAT Plan: Family Companion, Phase 1 (US-001 to US-011, kiosk shell on the PC)
Owner: uat-specialist · Reviewed by: product-owner · Version 0.1 (plan only, not yet executed) · Date: 2026-12-13
Environment: see `docs/uat/ENVIRONMENT.md` (devops-engineer). Expected: UI <http://localhost:5173> (dev) or <http://localhost:8000> (built SPA), API <http://localhost:8000>, `FC_ENV=dev`, hardware profile `mock`.
Build: branch `feat/phase-1-scaffold`, commit/tag to be recorded in the report header at execution.
Sources: PRD v0.7 (section 3 personas, section 4 journeys, section 8.2 Phase 1 exit criteria), BACKLOG v0.6 US-001..011, REQ, `docs/qa/QA-REPORT.md` (GO for Gate 2), `docs/qa/ONDEVICE-P1.md`.

## 1. What a user can experience in Phase 1 (and what they cannot)
Phase 1 is a scaffold. A family member sees: a full-screen kiosk showing a **placeholder** for each of the 8 modes (mode name in large text plus the current time), an on-screen **Mode** button, a **Home/Exit** button (non-base modes only), a **Settings** control that opens a **locked Admin** screen after a 3 s hold, automatic return to Photo Frame after inactivity, and automatic recovery after the backend restarts ("Starting..." screen). There are no photos, reminders, voice, night clock, media or admin data yet. UAT therefore judges **behaviour, clarity, resilience and safety of the shell**, not feature content.

Personas used (PRD section 3): **Elder** (Amma/Thatha: low tech comfort, fears "breaking" it), **Parent/Adult admin** (sets the device up, cares about privacy and cost), **Kid** (Ravi: taps everything, mashes buttons). PRD journeys touched: J2 (ambient frame: placeholder only), J3 (night: placeholder only), J7 (admin entry: locked screen only).

## 2. Scope
### In UAT scope (PC, browser, mock hardware)
Kiosk start and default screen (US-003), on-screen Mode cycling and Home/Exit (US-005), 3 s admin entry and locked Admin screen (US-003, US-005), inactivity auto-return with the dev clock (US-006), backend restart and cold-start recovery (US-003, US-004, US-008 behaviour as seen on screen), live sync of screen with backend state (US-004), physical-button simulation via `/api/v1/dev/sim/buttons/*` (US-009), sensor simulation does not break the UI (US-009), no cloud features visible and no external traffic (US-010), kiosk gestures disabled and no secrets or bind surprises visible (US-003, US-011), readability at kiosk viewports, plain-language copy, keyboard and basic accessibility.

### Out of UAT scope
| Item | Why | Where covered |
|---|---|---|
| On-device US-007 (systemd units, watchdog, install.sh) and US-008 (Chromium kiosk on Pi: flags, policy, USB-keyboard escape, 60 min no-blanking, boot time, backend-masked boot) | Need a Raspberry Pi | `docs/qa/ONDEVICE-P1.md`, RUNBOOK section 4 (checks 1 to 25) |
| GPIO chip failure, optional PIR/ALS absent on hardware (T-009-F05/F06), tcpdump zero-egress (T-010-S01), file modes (T-002-S03, T-011-F02) | Pi / OS level | ONDEVICE-P1.md |
| Reminder-alert pre-emption (US-005 "alert has priority", cycle blocked while alert, US-006 alert exempt from timeout) | Nothing in P1 can enter `reminder_alert`; no UI or dev hook exists (ADR-028 D5). Black-box coverage starts in P3 (US-023, US-024). | Backend in-process and frontend Vitest tests only. **Not UAT-able in P1**; re-plan for P3. |
| Real Night mode (amber clock, dim photo, DND, brightness, PIR wake), night-window targets of auto-return | Starts in P4 (US-034..039) | P4 UAT |
| Real Photo Frame content, overlays, EXIF, orientation-aware overlay position | P2 | P2 UAT |
| Reminders, TTS, snooze/done effect, MODE button physically cycling | P3 (US-029 wires the physical MODE button to cycle; in P1 a button press only resets the inactivity timer) | P3 UAT |
| PIN pad, admin sessions, admin data screens, phone/LAN admin | P3 (US-094), P11 | P3/P11 UAT |
| Voice, wake word, STT, Gemma Q&A, quiz, video, music, Google Photos, YouTube, Spotify, weather, cloud TTS, Claude fallback | P5 to P10, all cloud items GATED | Later phases |
| Tamil/Telugu UI strings and fonts | i18n arrives with later stories (QA: assertion waits for it) | Later phases |
| Penetration, load and automated a11y scans | Owned by security-reviewer and qa-engineer | `docs/security/`, `docs/qa/` |

## 3. Entry and exit criteria
**Entry**: Gate 2 approved (done 2026-12-13); backend and frontend running per ENVIRONMENT.md; `GET /api/v1/health` returns HTTP 200 with `hardware_profile: "mock"`; dev simulator reachable (cheat sheet in ENVIRONMENT.md); open Critical/High QA bugs = 0; fresh database (first-time-user state); Playwright browser available.
**Exit (UAT complete)**: every scenario in section 5 executed once, failed ones re-run after the fix; every FAIL/PASS WITH ISSUES has an issue entry with severity and evidence; `docs/uat/UAT-REPORT.md` written with a GO/NO-GO recommendation to product-owner.
**GO** = no open Critical or High defects, no more than 2 open Medium defects with agreed workarounds, and the carried risk (on-device checks not run) is acknowledged by the human. **NO-GO** = any open Critical/High defect, or any PRD section 8.2 exit criterion not demonstrable in the running app.

## 4. Severity scales
**Defects** (behaviour contradicts PRD or an acceptance criterion; gaps count here):
| Severity | Definition (Phase 1 examples) |
|---|---|
| Critical | Device unusable or unsafe: blank/error screen with no self-recovery, admin data exposed, cloud call made, user stuck in a mode with no way out |
| High | A PRD section 8.2 exit criterion or a core acceptance criterion fails (mode order wrong, no auto-return, no recovery after restart, locked Admin shows data) |
| Medium | Wrong but recoverable behaviour, or a requirement met only partly (e.g. timing outside tolerance, clipped text at a kiosk viewport) |
| Low | Cosmetic or minor deviation with no effect on the outcome |

**Usability issues** (tracked separately, never merged into defects): *Major* = a real user would likely fail or give up (had to guess, unclear control, scary message); *Minor* = slows or confuses but user succeeds; *Suggestion* = polish. Wording, tone, contrast, touch-target size and consistency findings go here unless they violate an NFR number (NFR-11), in which case they are Defects.

Result per scenario: **PASS / FAIL / PASS WITH ISSUES** (issues listed, none blocking).

## 5. Scenarios
Conventions: "sim" = the dev simulator, called from the page context (Playwright `evaluate` / `fetch` with header `X-FC-Client: kiosk`, `Content-Type: application/json`) per the ENVIRONMENT.md cheat sheet; the real user never sees it. Evidence files go in `docs/uat/evidence/` named `UAT-xx-<step>.png`. Default viewport 1920x1080 unless stated. Reset state between scenarios (mode photo_frame, clock offset 0, media-playing false).

### UAT-01 Kiosk starts and shows the Photo Frame
- **Persona**: Elder. **Outcome**: the device turns on and shows one calm, understandable screen with nothing to break (J2, PRD 8.2).
- **Preconditions**: backend and frontend running, fresh DB, mode `photo_frame`.
- **Steps**: 1. Open the kiosk URL in a fresh browser profile. 2. Look at the screen without touching anything for 10 s. 3. Try scrolling and resizing.
- **Expected**: Photo Frame placeholder fills the screen: mode name "Photo Frame" in large text and the correct current local time (ticking). No scrollbars, no browser chrome in kiosk window, cursor hidden, no error banner, nothing clipped. Console has no errors. First-time user sees something self-explanatory (note if a placeholder looks like a fault).
- **Evidence**: `UAT-01-photoframe.png`, `UAT-01-console.png` (console log).
- **Stories**: US-001, US-003, US-004.

### UAT-02 MODE button walks through the modes in the agreed order
- **Persona**: Kid (taps repeatedly), Parent. **Outcome**: each press moves to the next mode in the order Photo Frame > Music > Video > Ask > Photo Frame and the screen always says where we are (PRD FR-010, FR-012 order).
- **Preconditions**: mode `photo_frame`.
- **Steps**: 1. Tap **Mode** once; note screen. 2. Tap again, again, again (4 taps total), then a fifth. 3. After each tap check the screen text and time. 4. Repeat starting from Photo Frame but tap quickly 8 times.
- **Expected**: Music, Video, Ask, Photo Frame, Music. Each screen shows its own name and time within 1 s. Admin, Night, Quiz and Reminder Alert never appear in the cycle. Rapid taps end on the predictable mode (8 taps = Photo Frame > ... back to Photo Frame) with no flicker, no stuck "pending" state or error.
- **Evidence**: `UAT-02-music.png`, `-video.png`, `-ask.png`, `-wrap-photoframe.png`, `UAT-02-rapid.png`.
- **Stories**: US-005, US-003.

### UAT-03 Home/Exit always gets me back
- **Persona**: Elder. **Outcome**: from any mode I can get back to the start in one press and I can find the control without help.
- **Preconditions**: mode `photo_frame`.
- **Steps**: 1. In Photo Frame confirm there is no Home button (already home). 2. Move to Music via **Mode**; press **Home**. 3. Repeat from Video and Ask. 4. Use the sim `PUT /api/v1/mode` to put the device in Night and Quiz (placeholders) and press **Home** there. 5. Enter Admin (UAT-04) and press **Exit**.
- **Expected**: Home/Exit visible in every non-base mode, labelled in plain words ("Home", "Exit" in Admin), large enough to hit; each returns to Photo Frame within 1 s. Note where the device goes from Night (Photo Frame in P1; Night target arrives P4).
- **Evidence**: `UAT-03-home-visible-music.png`, `-after-home.png`, `-night-placeholder.png`, `-quiz-placeholder.png`.
- **Stories**: US-005, US-003.

### UAT-04 Adult enters Admin by long-press and sees a locked screen
- **Persona**: Parent. **Outcome**: an adult can reach Admin deliberately; a child tapping by accident cannot, and nothing private is shown (A-21, SEC-02).
- **Preconditions**: mode `photo_frame`.
- **Steps**: 1. Quick-tap **Settings**: nothing should happen (observe for 5 s). 2. Press and hold **Settings** for 1 s, release: nothing. 3. Press and hold for 3 s (use Playwright mouse down, wait 3.2 s, mouse up; repeat with touch emulation). 4. Read the screen. 5. Press **Exit**. 6. Check Admin is not reachable by the **Mode** button after 10 taps.
- **Expected**: Admin appears only after the full hold; the control tells the user how ("Press and hold for 3 seconds" as accessible name/hint; note if visible). Screen shows "Admin", the time and "Locked"; no menus, members, reminders, photos, system data and no input field. Exit returns to Photo Frame. Admin never appears in the Mode cycle. Note whether a user who does not know the trick can discover it (usability, expected by design).
- **Evidence**: `UAT-04-tap-no-effect.png`, `-hold-1s.png`, `-admin-locked.png`, `-exit.png`.
- **Stories**: US-003, US-005, US-094 (P3 PIN pad later).

### UAT-05 Elder walks away: auto-return after inactivity
- **Persona**: Elder. **Outcome**: if nobody uses the screen, it goes back to the Photo Frame by itself so Amma never has to "exit" (PRD 8.2, FR-011).
- **Preconditions**: set a short timeout per ENVIRONMENT.md (2 min) or use the default 30 min with the sim clock; mode `photo_frame`.
- **Steps**: 1. Tap **Mode** to Music. 2. Advance the sim clock to 1 min 30 s; tap **Mode** to Video (activity). 3. Advance a further 1 min 30 s (3 min total): still Video. 4. Advance to 3 min 40 s after the tap. 5. Repeat with default 30 min: Music, advance 29 min (still Music), advance to 30 min 10 s. 6. In Photo Frame advance 60 min.
- **Expected**: Activity restarts the countdown (Video still shown at step 3); Photo Frame after the timeout (plus or minus 5 s) without any user action, shown on screen immediately (no reload). Photo Frame stays Photo Frame, no flicker or redundant transition. Any countdown indicator (if displayed) is not alarming. One real-time smoke at 1 minute timeout (QA QR-4 / A-16): return at 60 s plus or minus 5 s.
- **Evidence**: `UAT-05-before.png`, `-video-still-3min.png`, `-auto-returned.png`, notes with timestamps.
- **Stories**: US-006, US-004.

### UAT-06 Playing media does not get cut off; paused media does
- **Persona**: Kid. **Outcome**: a video or song is never interrupted while "playing"; when it stops, the screen eventually returns home (A-19).
- **Preconditions**: timeout 2 min; mode `video`; sim `PUT /api/v1/dev/sim/media-playing` `true`.
- **Steps**: 1. With playing=true advance sim clock 10 min. 2. Set playing=false; advance 1 min 50 s (still Video), then to 2 min 10 s. 3. Repeat in Music.
- **Expected**: Still Video after 10 min while playing; returns to Photo Frame within tolerance after pause. No error text shown to the user.
- **Evidence**: `UAT-06-playing-10min.png`, `-paused-return.png`.
- **Stories**: US-006. (Note: playback signal is simulated; real media is P8/P9.)

### UAT-07 Admin screen also times out
- **Persona**: Parent. **Outcome**: a forgotten admin screen does not stay open on the wall (A-21, SEC-11 kiosk part).
- **Preconditions**: timeout 2 min; admin placeholder open via long-press.
- **Steps**: 1. Open Admin. 2. Advance the sim clock 2 min 10 s without activity.
- **Expected**: Returns to Photo Frame. (PIN re-entry check is P3.)
- **Evidence**: `UAT-07-admin-open.png`, `-returned.png`.
- **Stories**: US-006, US-005.

### UAT-08 Backend restart: the screen recovers by itself
- **Persona**: Elder, Parent. **Outcome**: if the software restarts (update, crash), the elder sees a friendly "Starting..." and the picture comes back with no one touching it (PRD 8.2, NFR-05 behaviour on the UI side).
- **Preconditions**: kiosk open in Music (so the restored mode is observable); do **not** reload the page afterwards.
- **Steps**: 1. Stop the backend (devops provides the stop/start command in ENVIRONMENT.md). 2. Watch the screen for 10 s. 3. Try tapping **Mode** and **Home** while the backend is down. 4. Start the backend. 5. Time how long until live content returns. 6. Confirm mode shown equals the backend's mode (`GET /api/v1/state`). 7. Repeat three times, including a restart while on Admin.
- **Expected**: Within a moment of the outage the screen shows a full-screen "Starting..." with the current local time, never a blank page, browser error page or technical text. Buttons do not leave the UI stuck. After the backend is healthy the live mode returns within 5 s with no reload and no manual action. Mode shown is correct (Photo Frame after a fresh boot). Console free of error loops (note reconnect storm if any).
- **Evidence**: `UAT-08-starting.png`, `-recovered.png`, `-recovery-time.txt` (3 timings).
- **Stories**: US-003, US-004, US-008.

### UAT-09 Cold start: open the screen before the backend is ready
- **Persona**: Parent (power-on). **Outcome**: switching everything on in any order ends in a working screen.
- **Preconditions**: backend stopped.
- **Steps**: 1. Open the kiosk URL. 2. Observe. 3. Start the backend. 4. Observe without reloading.
- **Expected**: "Starting..." with a clock instead of an error; switches to Photo Frame within 5 s of the backend becoming available.
- **Evidence**: `UAT-09-starting-cold.png`, `-live.png`.
- **Stories**: US-003, US-004.

### UAT-10 Physical buttons via the simulator
- **Persona**: Elder (hardware buttons), tester. **Outcome**: buttons produce a recognised press and keep the screen awake; P1 buttons must not do anything surprising (US-009 as clarified by PO answer A-7).
- **Preconditions**: profile `mock`; mode `music`; timeout 2 min.
- **Steps**: 1. Sim `POST /api/v1/dev/sim/buttons/mode`; observe screen. 2. Advance clock 1 min 30 s, press again, advance another 1 min 30 s: expect still Music. 3. Sim SNOOZE/DONE short and long press: observe. 4. Press MODE 10 times within 1 s. 5. Confirm no button sequence opens Admin or changes anything visible.
- **Expected**: No mode change from the MODE button in P1 (physical MODE cycling is US-029, P3: record as expected, not a defect) and no error shown; each press extends the inactivity countdown; SNOOZE/DONE has no visible effect; burst presses do not freeze or flood the screen (max 5 accepted per second). **Flag to PO**: in P1 the PRD FR-012 sentence "physical MODE button cycles modes" is not yet true on the device, only the on-screen Mode button cycles; confirm the plan treats the on-screen button as the P1 acceptance path.
- **Evidence**: `UAT-10-after-mode-press.png`, `-snooze-no-effect.png`, `UAT-10-api-responses.txt`.
- **Stories**: US-009, US-006.

### UAT-11 Sensors and display simulation do not disturb the screen
- **Persona**: tester. **Outcome**: simulated PIR/light readings are accepted and the P1 screen stays stable.
- **Steps**: sim `POST /api/v1/dev/sim/sensors` with `pir_motion` true, then `light_lux` 2, 50, 400.
- **Expected**: HTTP success; the screen does not change, flash or show an error in P1 (night brightness and PIR wake are P4).
- **Evidence**: `UAT-11-sensors.png`.
- **Stories**: US-009.

### UAT-12 Night mode (limited to what exists in P1)
- **Persona**: Elder. **Outcome**: confirm the Night screen exists as a placeholder and that the real feature is clearly not claimed as done.
- **Steps**: 1. Put the device in `night` via the mode API (sim path; reason `touch`). 2. Observe, press **Home**. 3. Advance sim clock past 22:00 local if a clock simulation by date is available and note that P1 still returns Photo Frame.
- **Expected**: placeholder with "Night" and time; no amber clock, countdown or dimming yet (P4). **Record as out of scope for functionality**; judge only that it renders cleanly and Home works. If the shell shows a real dim/amber design, report it as a surprise to PO.
- **Evidence**: `UAT-12-night-placeholder.png`.
- **Stories**: US-003, US-005 (US-034..039 are P4).

### UAT-13 Nothing calls out; no cloud or home-automation features are visible
- **Persona**: Parent (privacy and cost). **Outcome**: trust that the device is private and free by default (G2, G6, FR-008, KPI-08).
- **Steps**: 1. Open dev tools network view (Playwright `read_network_requests`) from page load through a full tour of all 8 modes, a restart (UAT-08) and 5 min idle. 2. Record every request host. 3. Call `GET /api/v1/integrations`. 4. Read every screen for words such as Google, YouTube, Spotify, Weather, Sign in, Connect, Lights, Plug, Smart home. 5. Check `/docs`, `/redoc`, `/openapi.json` return 404 in the production build (if ENVIRONMENT.md provides one).
- **Expected**: only requests to the app origin (localhost / 127.0.0.1); no web fonts, analytics or CDN. The eight integrations C1..C8 all show disabled / not approved; no screen offers a cloud feature, a sign-in, an error about a missing cloud service, or any home-automation control.
- **Evidence**: `UAT-13-network.txt`, `-integrations.json`, `-tour-contact-sheet.png`.
- **Stories**: US-010, US-011, US-003.

### UAT-14 Readability at kiosk viewports
- **Persona**: Elder (low vision, across the room). **Outcome**: the name and the time can be read from the sofa on the real screens; nothing is cut off.
- **Viewports** (the PRD names no physical display size or 7" panel; see Q1): 1920x1080 landscape, 1080x1920 portrait, plus stand-ins 1280x720, 1024x600 and 800x480 (typical 7" panels) as best-effort checks, and 1080x1080 square (PRD 5.3).
- **Steps**: for each viewport load the kiosk, visit every mode placeholder via Mode/sim, open Admin, open "Starting..." state. Measure: title and clock font size, contrast (zoom screenshot), control size, any clipping or horizontal scroll. Rotate the viewport live from landscape to portrait and back.
- **Expected**: no clipped text or horizontal scroll at 1080x1920 and 1920x1080 (acceptance criterion); controls not hidden behind content and not overlapping the title/clock; text sizes sensible for elder reading (compare with NFR-11 targets: body at least 32 px, clock at least 96 px at 1080p, contrast at least 7:1 elder / 4.5:1 normal, touch targets at least 48 px, 80 px in elder mode). Findings below the NFR-11 numbers are logged and classified with PO (elder mode itself ships in P11). Small-panel stand-ins: report as Usability unless clipping occurs.
- **Evidence**: `UAT-14-<WxH>-<mode>.png` per viewport and mode, `UAT-14-measurements.md`.
- **Stories**: US-003, NFR-11, NFR-13.

### UAT-15 Plain-language messages and wording
- **Persona**: Elder, Kid. **Outcome**: every word on screen is understandable by a non-technical user.
- **Steps**: 1. Collect all visible text and accessible names across scenarios (read_page snapshot). 2. Trigger the error states: press Mode while backend is down; produce the "cycle blocked" message only if reachable (not in P1). 3. Check for jargon (WebSocket, 401, mode.changed, "pending").
- **Expected**: labels are short and consistent ("Mode", "Home", "Exit", "Settings", "Locked", "Starting..."); error text like "Something went wrong. Please try again." is calm and actionable; no technical terms or stack traces; capitalisation, punctuation and terminology consistent across screens (for example mode names equal PRD names: Photo Frame, Night, Video, Music, Ask, Reminder Alert, Quiz, Admin).
- **Evidence**: `UAT-15-wording-inventory.md`, `UAT-15-error-state.png`.
- **Stories**: US-003, US-005.

### UAT-16 Accessibility basics and keyboard-only use
- **Persona**: Elder, Parent. **Outcome**: the shell can be operated without a mouse and a screen reader announces what changed.
- **Steps**: 1. Tab through the page; confirm visible focus on Mode, Home/Exit, Settings. 2. Activate Mode with Enter and Space. 3. Try to trigger the admin long-press with the keyboard (hold Enter/Space 3 s) and note whether this works. 4. Check the page title, heading hierarchy, landmark (nav "Screen controls"), live-region announcement on mode change (read_page). 5. Zoom text to 200%. 6. Check reduced-motion preference does not break the display.
- **Expected**: focus order logical, focus ring clearly visible, all controls reachable and operable by keyboard (a gap here for the admin entry is a Usability issue to PO, as kiosks are touch-first); mode name exposed to assistive tech as a heading; no focus trap; layout survives 200% zoom.
- **Evidence**: `UAT-16-focus-<n>.png`, `UAT-16-a11y-tree.txt`.
- **Stories**: US-003, NFR-11.

### UAT-17 Kiosk gestures and "I cannot break it"
- **Persona**: Kid. **Outcome**: a child tapping, long-pressing, dragging or selecting text cannot leave the kiosk screen or expose menus (SEC-26).
- **Steps**: 1. Right-click and long-press on each screen. 2. Try text selection (triple click, Ctrl+A) and drag of text. 3. Pinch/double-tap zoom (touch emulation). 4. Press browser Back/Forward and F5 (known kiosk behaviour: reload returns to the live mode). 5. Mash all three controls at once (multi-touch emulation).
- **Expected**: no context menu, no text selection, no drag ghost, no zoom; reload returns to the same live state with no error; the device never ends up in an undefined state; quick double taps on Mode move one step per tap (or are handled predictably) and the UI recovers.
- **Evidence**: `UAT-17-contextmenu.png`, `-selection.png`, `-after-reload.png`.
- **Stories**: US-003 (SEC-26).

### UAT-18 Screen always matches the device (two screens, one truth)
- **Persona**: Parent. **Outcome**: if a second screen/tab or the buttons change the mode, every kiosk view updates immediately and stays consistent (J1 principle "what I see matches what the device is doing").
- **Steps**: 1. Open the kiosk in two browser tabs. 2. Change mode in tab A with the Mode button; watch tab B. 3. Change the mode through sim `PUT /api/v1/mode`; watch both. 4. Put tab B to sleep (background) and bring it forward after 2 min.
- **Expected**: both tabs show the same mode within 1 s; background tab catches up on return with no stale display.
- **Evidence**: `UAT-18-tabA.png`, `-tabB.png`.
- **Stories**: US-004, US-005.

### UAT-19 Everything works with Ollama stopped and the network off
- **Persona**: Parent. **Outcome**: Phase 1 is fully usable offline and without any local AI (G2, NFR-08, KPI-09).
- **Preconditions**: Ollama not running (it is not required in P1); disconnect the PC network or block outbound (agree method with devops; if not possible, rely on UAT-13 network log and state that limitation in the report).
- **Steps**: repeat the happy paths of UAT-01, 02, 03, 04, 05, 08 once.
- **Expected**: identical behaviour; no messages about missing network or AI.
- **Evidence**: `UAT-19-offline-<step>.png`.
- **Stories**: US-010, US-005, NFR-07, NFR-08.

**Total: 19 scenarios** (UAT-12 is a limited-scope check; reminder-alert and on-device scenarios are listed as not executable in section 2).

## 6. Cross-cutting checks (done while running the scenarios)
- [ ] First-time user experience: fresh DB and browser profile, nothing configured, screen is self-explanatory (UAT-01, 04)
- [ ] Error recovery: backend down/up, rapid/mis-taps, reload (UAT-08, 09, 17)
- [ ] Empty states and onboarding copy: placeholders understandable and not mistaken for a fault (UAT-01, 12, 15)
- [ ] Kiosk viewports 1080x1920, 1920x1080, small-panel stand-ins; note the 375 px phone width is **not** a P1 target (phone admin is P11) but confirm nothing breaks (UAT-14)
- [ ] Keyboard-only navigation (UAT-16)
- [ ] Wording, tone and consistency with PRD mode names and personas (UAT-15)
- [ ] Privacy and cost promises: no outbound traffic, nothing paid, no cloud UI (UAT-13, 19)
- [ ] Safety: nothing admin visible without a PIN session (UAT-04)

## 7. Traceability (scenario to PRD 8.2 Phase 1 exit criteria)
| Exit criterion | Scenarios |
|---|---|
| Backend starts; health responds; all REQ section 6 tables plus approved extensions exist after migration; migration idempotent (US-001 health, US-002) | Entry check, UAT-01, 09 (health seen in the UI path). Schema, migration and idempotency are **accepted on QA evidence**: `docs/qa/QA-REPORT.md` (US-001 23/23, US-002 9/9) and `docs/qa/TRACEABILITY.md` |
| Kiosk shows Photo Frame placeholder; mode.changed switches the placeholder within 1 s; reconnects after restart | UAT-01, 02, 08, 09, 18 |
| Inactivity auto-return, configurable | UAT-05, 06, 07 |
| systemd units, kill-restart, kiosk.sh flags, Chromium kiosk, Ollama on 127.0.0.1, US-007/008 incl. maintenance boot (check 25), US-011 bind and file modes | **Carried risk, not run**: covered only by `docs/qa/ONDEVICE-P1.md` and `docs/release/RUNBOOK.md` section 4. Business acceptance is "PC-accepted" until these pass on a Pi. |
| Hardware mocks selectable; no outbound calls | UAT-10, 11, 13, 19 |
| Ollama bound to 127.0.0.1 and not required | UAT-19 (not required); bind is on-device |

## 8. Evidence and reporting rules
- Screenshots under `docs/uat/evidence/`, named `UAT-<id>-<what>.png`; text evidence as `.txt`/`.md`; every FAIL and every issue has at least one screenshot and the exact repro steps.
- Defects go to the owning engineer (frontend for UI, backend for API/state) and qa-engineer with repro steps; re-run after the fix and record both runs.
- Results table (filled at execution in `UAT-REPORT.md`): ID, Result, Issues (D-n defects, U-n usability), Evidence links.

## 9. Open questions for product-owner
1. **Display size**: PRD and REQ name no physical display or 7" panel. Which sizes must P1 look right on? Plan assumes 1920x1080 and 1080x1920 are binding, the rest advisory.
2. **MODE button in P1**: PRD FR-012 says the physical MODE button cycles modes, but the backlog schedules wiring in P3 (US-029) and US-009 says a P1 press only resets the timer. Confirm UAT should accept the on-screen **Mode** button as the P1 path and treat the physical button having no effect as expected.
3. **Cycle order from non-cycle modes**: from Night, Quiz or Admin (reached only via API or long-press), what should **Mode** do? Plan only checks it does not crash.
4. **Placeholder acceptability**: is a name-and-time placeholder acceptable to the business for Photo Frame and Night in P1, with no visible hint such as "Coming soon"? UAT will log wording/first-impression findings as Usability.
5. **Keyboard access to admin entry**: the 3 s long-press is pointer/touch. Is a keyboard route required in P1 (otherwise Usability only)?
6. **NFR-11 sizes in P1**: should UAT hold the placeholders to the NFR-11 numbers (32 px text, 96 px clock) now, or only from elder mode in P11?
7. **Reminder-alert and Night-window behaviours** are not UAT-able in P1; confirm they are accepted on automated-test evidence and scheduled into P3/P4 UAT.

## 10. PO answers (received 2026-12-13) and resulting rules
1. 1920x1080 and 1080x1920 are binding: clipped text or horizontal scroll there is a Defect (Medium; High if the mode name or time is unreadable). 1080x1080, 1280x720, 1024x600, 800x480 and phone widths are advisory: findings are Usability.
2. The on-screen Mode button is the P1 path. A physical MODE press that changes nothing is expected (it only resets inactivity until P3).
3. Mode from Night, Quiz or Admin goes to Photo Frame; it must never go to Admin and returns 409 only during an alert. Anything else is a Defect (Medium). Leaving Admin must show no admin content.
4. Name-plus-time placeholder is acceptable with no "Coming soon" hint. Wording findings are Usability.
5. A keyboard route to admin is not required in P1: a gap is Usability (Minor). Record whether holding Enter or Space works.
6. Elder-mode NFR-11 values (32/96 px, 7:1, 80 px) are advisory (Usability). Non-elder values bind: contrast at least 4.5:1 and touch targets at least 48 px; missing either is a Defect (Medium).
7. Reminder-alert and Night-window behaviours are accepted on automated evidence; UAT moves to P3 (US-023/024/029) and P4. Acceptance of the reminder-alert behaviours depends on QA confirming T-005-F07 and T-006-F03 (pending).
