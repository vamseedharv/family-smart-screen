# PRD: Family Companion
Version: 0.7 · Owner: product-owner · Status: Approved at Gate 1 (2026-12-10, baseline v0.5) · v0.6 and v0.7 = post-Gate-1 clarifications, no scope change

> **Source of truth.** This PRD restates `family_companion_requirements.md` (repo root, referred to as **REQ**) and the human's constraints in `docs/idea.md`. It adds **no scope** and drops **no scope**. Where REQ is silent or ambiguous, the PRD either marks an `ASSUMPTION:` (visible, reversible) or raises an **Open question** (section 11). Section 12 traces every REQ section to PRD IDs.
>
> **Legend.**
> - **Phase** = delivery phase from REQ §11 (P1 to P11).
> - **GATED** = cloud-dependent. **REQUIRES HUMAN APPROVAL before build.** It must be built as a pluggable adapter that is absent or disabled by default. While it is unapproved, the product must work fully without it, and the UI must hide the feature or show a neutral "not configured" state. It must never show an error.
> - Stories column: user story IDs in `docs/backlog/BACKLOG.md` (v0.5). Phases agree with `x-phase` in `docs/architecture/api/openapi.yaml` 0.2.1 (frozen at Gate 1). Admin FRs are split per A-26: the kiosk Admin-mode screen ships in the phase that first needs it, and phone access ships in P11.

---

## 1. Problem statement
Multi-generational households (kids, working parents, grandparents) share one home but not one rhythm. Today:
- **Elders miss medication, BP checks, water and walks.** Reminders live on a parent's phone, so the elder is not reminded directly, by name, in their own language (Tamil/Telugu). Phone alarms are small, English-only and easy to dismiss by mistake.
- **Family photos are trapped in phones and Google Photos.** Nobody sees them day to day. Off-the-shelf digital frames crop faces badly on portrait/landscape screens and can't do date-aware shows (birthdays, festivals).
- **Commercial smart displays (Echo Show, Nest Hub) are a poor fit.** They are cloud-first, always-online and data-hungry. Tamil/Telugu support is weak or absent. They push home-automation and shopping features the family doesn't want. Kids can reach unrestricted video.
- **Kids' learning and family fun are passive.** There is no personalised, scheduled, by-name quiz or family leaderboard.

Family Companion is a wall-mounted Raspberry Pi and monitor. It acts as a photo frame, night clock, by-name multilingual reminder announcer, local voice assistant, quiz station and curated media player. It is local-first, works offline, has minimal recurring cost and **no home automation** (REQ §1).

## 2. Goals and non-goals
| Goals (measurable) | Non-goals |
|---|---|
| G1. Reminders are delivered by name, in the person's language, within **< 1 s** of due time, and survive reboot (REQ §8, §12). | No home-automation features of any kind (REQ §1, §12). |
| G2. All fixed commands and reminders work with **no LLM and no internet** (REQ §4 rule; idea.md #4). | No downloading of YouTube content; no yt-dlp (REQ §5.9). |
| G3. The display boots straight to Photo Frame/Night in **≤ ~60 s** and recovers automatically from service crashes (REQ §8). | No arbitrary Google Photos library access. Picker API selection only (REQ §5.4). |
| G4. Voice questions in EN/TA/TE are answered in the same language. Accuracy is recorded over 20 prompts per language (REQ §12). | No audio retention by default (REQ §5.7, §8). |
| G5. Photos render in portrait and landscape **without cropping faces** (REQ §12). | No internet exposure of any port; no remote access (REQ §8). |
| G6. The core product has **no mandatory recurring cost**. Paid/cloud items are optional, off by default and quota-capped (REQ §9). | No cloud integration built without explicit human approval (idea.md #5). |
| G7. The product is usable by all ages, including an elder-mode one-button flow (REQ §5.12). | No unrestricted YouTube search by default (REQ §5.9). |

## 3. Personas
| Persona | Context | Primary jobs-to-be-done | Pain points |
|---|---|---|---|
| **Elder / Grandparent** (e.g. "Amma", "Thatha") | Home most of the day. Prefers Tamil or Telugu. May have low vision or hearing and limited tech comfort. Takes regular medication. | Be reminded to take tablets, check BP, drink water, walk, pray. Acknowledge with one press or one word. See family photos. Know the time at night. | Small phone text. English-only alarms. Can't tell which alarm is for what. Fear of "breaking" the device. |
| **Parent / Adult admin** | Working adult who sets up and manages the device from a phone on home Wi-Fi. Owns the Google/Spotify accounts. | Set reminders for elders and kids. Curate photos, videos and music. Approve uploads. Control cost and privacy. Back up. | Remote nagging by phone. Unsafe or unbounded content for kids. Cloud-device privacy. Subscription creep. |
| **Kid** (e.g. "Ravi") | School-age child. Uses voice and touch. Speaks English and the home language. | Ask questions, hear jokes and stories, take quizzes and compete on the leaderboard, watch approved videos, play music. | Adult-gated devices are boring. Unrestricted content is unsafe. No fun learning at home. |

## 4. User journeys
**J1. Elder medication reminder (core).** The due time arrives. The screen wakes, even from Photo or Night mode. The UI shows Amma's photo, large text and big Snooze/Done buttons. TTS says "Amma, it is 12:00 AM. Time to take your BP tablet." in her preferred language. Amma presses the physical SNOOZE/DONE button, taps Done, or says "Done", and the status changes to done. If she does nothing, the announcement repeats up to N times, then the reminder is marked missed and stays visible.
```mermaid
flowchart LR
A[Due time] --> B[Wake screen + ReminderAlert mode]
B --> C[Speak by name, preferred language]
C --> D{Acknowledged?}
D -- Done --> E[status=done -> back to Photo/Night]
D -- Snooze --> F[snooze_until = now+10m, snooze_count++] --> A
D -- No response --> G{repeats < N?}
G -- yes --> C
G -- no --> H[status=missed, keep visible]
```
**J2. Ambient photo frame.** The device is idle in Photo Frame mode. Photos crossfade every 10 s with a clock/date overlay and today's reminders. On a family birthday, birthday photos and a greeting are shown. Someone says "Start photo frame" or "Next photo" and the slideshow responds within 2 s.

**J3. Night.** Night mode starts at 22:00. It shows a large amber clock, a dimmed photo background, the next reminder with a countdown and tomorrow's first reminders. DND mutes non-critical sounds. A critical reminder still sounds. Snooze works from the physical button with no voice. Morning brings a gradual brightening.

**J4. Ask a question.** A family member says "Hey Family" or presses Ask. The UI shows Listening, then Heard: <text>, then Thinking. The local intent router handles fixed commands. Anything else goes to local Gemma. The answer is 1 to 3 sentences, in the language asked. "Stop" interrupts.

**J5. Scheduled quiz.** At a configured time the device says "Good morning, Ravi! Here is your question...". Ravi answers by voice or touch. He gets an animated reaction, and his score and streak are recorded on the weekly leaderboard.

**J6. Curated media.** A kid says "Okay videos on" and sees family-approved playlists only. "Okay videos off" returns to Photo Frame. "Okay music on" or "Play devotional songs" plays curated or local music. An always-visible Home control is on screen.

**J7. Adult admin.** A parent opens the admin page on a phone over the LAN and enters the PIN. They manage members, reminders, quizzes, photo approvals, playlists, night settings, LLM quotas and backups.

## 5. Functional requirements
Priority: **Must** = in REQ as mandatory. **Should** = REQ marks optional or "fallback" behaviour that must still be built. **Could** = REQ says "optional" for the feature itself. GATED items are Must/Should/Could *if approved*. Without approval they are not built.

### 5.0 Platform foundation (REQ §3, §4, §6, §10, §11 P1)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-001 | Backend: Python 3.11+, FastAPI, APScheduler, SQLite, laid out per REQ §10 (`backend/app, routers, services/{voice,intent,reminders,photos,google_photos,media,quiz,night,llm,tts,gpio}, models, db, config`). | Must | P1 | US-001 |
| FR-002 | SQLite schema creates **all** REQ §6 tables and columns exactly (family_members, reminders, quiz_questions, quiz_schedules, quiz_scores, media_items, photos, google_accounts, selected_albums, night_settings, settings, llm_usage) through a repeatable migration, **plus only the additive extensions the human approved under Q4 on 2026-12-10: X3, X5, X6, X8, X9** (ARCHITECTURE §4.7). No REQ §6 column is renamed or dropped. Data for the declined extensions stays in `settings`/config (A-14). | Must | P1 | US-002 |
| FR-003 | Frontend: React + Vite + Tailwind + Framer Motion kiosk shell with `src/modes/{PhotoFrame,Night,Video,Music,Ask,ReminderAlert,Quiz,Admin}`, `components`, `hooks/useWebSocket` (REQ §10). Modes not yet built show a placeholder. | Must | P1 | US-003 |
| FR-004 | WebSocket event bus from backend to frontend (REQ §3 Realtime). The frontend reconnects automatically after a backend restart. | Must | P1 | US-004 |
| FR-005 | Ops scripts and units per REQ §10: `scripts/{install.sh,kiosk.sh,backup.sh}`, `systemd/{backend.service,voice.service,kiosk.service,ollama override}`. The Chromium kiosk uses `--autoplay-policy=no-user-gesture-required`. Services auto-restart, and a watchdog is configured. | Must | P1 | US-007, US-008 (backup.sh: US-089) |
| FR-006 | Config files `config/{intents.yaml,personalities.yaml,settings.yaml}` plus `.env` for secrets (REQ §10, §8). | Must | P1 | US-001, US-011 |
| FR-007 | Hardware abstraction for GPIO buttons, mic, speaker, PIR, ambient light sensor and display, with mock/stub implementations so the full stack runs on Windows 11 dev without a Pi (idea.md #7). | Must | P1 | US-009 |
| FR-008 | Cloud-integration guardrail: every cloud-dependent capability (list in §8.3) sits behind a pluggable adapter interface. It is disabled/absent by default, and the default build runs with no outbound internet calls (idea.md #4, #5). | Must | P1 | US-010 |

### 5.1 Modes / state machine (REQ §5.1)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-010 | The mode state machine has exactly these modes: Photo Frame (default idle), Night, Video, Music, Ask, Reminder Alert, Quiz, Admin. Mode changes are broadcast over WebSocket. | Must | P1 (shell); each mode's content in its phase | US-005, US-003 |
| FR-011 | Any mode auto-returns to Photo Frame (or Night inside the night window) after configurable inactivity, **default 30 min**. Reminder Alert is excepted. | Must | P1 (Night target from P4) | US-006 |
| FR-012 | The physical MODE button cycles Photo > Music > Video > Ask (REQ §2). Modes not yet delivered are skipped. | Must | P3 (GPIO) | US-029 |
| FR-013 | An Exit/Home control is always visible on Video and Music screens. | Must | P8, P9 | US-065, US-069 |

### 5.2 Photo Frame (REQ §5.2)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-020 | Photo source: local folders by category (everyday, birthdays, festivals, trips, ...). | Must | P2 | US-012 |
| FR-021 | Photo source: USB import. | Must | P11 (ASSUMPTION A-07) | US-084 |
| FR-022 | Photo source: phone upload page on the LAN. Uploads land in a **Pending** folder. | Must | P11 (ASSUMPTION A-07) | US-085 |
| FR-023 | An adult approves or rejects Pending photos in Admin. Pending photos never appear in the slideshow. | Must | P11 | US-083, US-085 |
| FR-024 | "Hide this photo": a hidden photo is excluded from the slideshow (`photos.hidden`). Unhide is in Admin. | Must | P2 (hide) / P11 (unhide UI) | US-021, US-083 |
| FR-025 | Photo source: Google Photos selected albums (see 5.4). **GATED.** | Must if approved | P10 | US-076 |
| FR-026 | Slideshow interval configurable (**default 10 s**), crossfade transitions, shuffle, per-folder/album weights. | Must | P2 | US-013 |
| FR-027 | Overlay: clock and date. Minimal text. | Must | P2 | US-017 |
| FR-028 | Overlay: weather from a free API (e.g. Open-Meteo). **GATED. REQUIRES HUMAN APPROVAL before build.** Hidden when not approved or offline. | Should if approved | Not assigned in REQ §11 (Open question Q7) | US-022 |
| FR-029 | Overlay: today's reminders. | Must | P3 | US-033 |
| FR-030 | Overlay: birthday/festival greetings. | Must | P2 | US-019 |
| FR-031 | Overlay: optional quote/joke from a local list. Can be turned off. | Could | P2 | US-020 |
| FR-032 | Smart date logic: birthday photos on a member's birthday, the festival folder on festival dates, recent uploads boosted. | Must | P2 | US-018 |
| FR-033 | Voice: "Start photo frame", "Next/Previous photo", "Pause photo frame", "Show birthday/trip photos", "Photo frame off". | Must | P5 | US-043 |

### 5.3 Orientation-aware display (REQ §5.3)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-040 | Detect portrait/landscape/square from the viewport. The overlay sits at the side in landscape and at the bottom in portrait. | Must | P2 | US-015 |
| FR-041 | Physical rotation is set once in config (wlr-randr/xrandr/kernel config) through the install/kiosk scripts. | Must | P2 | US-016 |
| FR-042 | Read and normalise EXIF orientation on ingest. | Must | P2 | US-012 |
| FR-043 | Default fit: `object-fit: contain` over a blurred, darkened copy of the same photo. | Must | P2 | US-014 |
| FR-044 | Smart crop only when needed. Face detection uses OpenCV/YuNet and keeps all faces with padding. It falls back to contain+blur when there are no faces or the group is too wide. | Must | P10 | US-073 |
| FR-045 | Manual focus-point override in Admin. | Must | P10 | US-074 |
| FR-046 | Pre-generate and cache per photo. Screen-size, thumbnail and blurred background are built in P2. Landscape-focus, portrait-focus and `face_focus_json` are built in P10. | Must | P2 / P10 | US-012, US-073 |

### 5.4 Google Photos integration (REQ §5.4). All items GATED: REQUIRES HUMAN APPROVAL before build
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-050 | Use the Google Photos **Picker API** only: the user explicitly selects albums/items. No Library API arbitrary access. | Must if approved | P10 | US-076 |
| FR-051 | OAuth sign-in requires the adult PIN. Multiple albums can be selected, each with a per-album weight. Include/exclude videos. Exclude screenshots. | Must if approved | P10 | US-075, US-076 |
| FR-052 | Download to a local cache. Periodic refresh (**default every 12 h**) plus manual "Refresh now". The slideshow works offline from the cache. | Must if approved | P10 | US-077 |
| FR-053 | OAuth tokens are encrypted at rest, with restrictive file permissions. | Must if approved | P10 | US-075 |
| FR-054 | Fallback: Google Drive "Frame Photos" folder sync. **Separately GATED.** | Could if approved | P10 | US-078 |

### 5.5 Reminders (REQ §5.5)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-060 | Reminder fields: person, title, due time, repeat rule (once/daily/weekdays/weekly/custom), priority (normal/high/critical), spoken message template, optional recorded voice message, status (scheduled/active/snoozed/done/missed). | Must | P3 | US-023 |
| FR-061 | At due time the screen wakes and shows the person's photo and large text. The device speaks by name in the person's preferred language, e.g. "Amma, it is 12:00 AM. Time to take your BP tablet." | Must | P3 (EN voice); TA/TE voices P5 (ASSUMPTION A-08) | US-024 |
| FR-062 | Optional pre-alert 5 to 10 min before due time. | Should | P3 | US-026 |
| FR-063 | If unacknowledged, the announcement repeats up to N times. Then the reminder is marked missed and stays visible. | Must | P3 | US-027 |
| FR-064 | Snooze (**default 10 min**, max snooze count configurable), Done and Dismiss via touch and the physical SNOOZE/DONE button. | Must | P3 | US-028 |
| FR-065 | Snooze, Done and Dismiss by voice. | Must | P5 | US-044 |
| FR-066 | Create on the touch UI (Who/What/When/Repeat/Voice message) with elder-friendly templates: take tablet, drink water, walk, prayer, BP check, bedtime. | Must | P3 | US-030 |
| FR-067 | Create by voice, e.g. "Remind Amma at 8 AM to take tablets", parsed by the local router with no LLM. | Must | P5 | US-045 |
| FR-068 | Create, edit and cancel in the admin web page. | Must | P3 (kiosk Admin mode, A-26) / P11 (phone) | US-081 (create also US-030) |
| FR-069 | Speech queue: announcements never overlap. Critical reminders can interrupt. | Must | P3 | US-025 |
| FR-070 | Funny/personality templates with variations, configurable per person (`family_members.tone`). Kid-friendly and elder-respectful. | Must | P3 | US-031 |
| FR-071 | Play the optional recorded voice message (`voice_message_path`) as part of the alert. | Should | P3 (playback); capture method is Open question Q10 | US-032 |

### 5.6 Night mode (REQ §5.6)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-080 | Auto-enter at the configured time (**default 22:00**). Exit at the configured morning time with gradual brightening. | Must | P4 | US-034 |
| FR-081 | Night screen: large warm-amber clock **≥ 25 % of screen height**, date, dimmed photo background at **10 to 25 % brightness** with a slow **30 to 60 s** crossfade, next reminder with countdown, tomorrow's first reminders. | Must | P4 | US-035 |
| FR-082 | Brightness follows the ambient light sensor if present, otherwise the schedule. | Must (sensor path: Could) | P4 | US-036 |
| FR-083 | Optional screen-off after inactivity. The PIR sensor wakes the screen. | Could | P4 | US-037 |
| FR-084 | Do Not Disturb suppresses non-critical sounds. Critical reminders still sound. | Must | P4 | US-038 |
| FR-085 | Physical-button snooze works in Night mode with no voice. | Must | P4 | US-039 |
| FR-086 | Voice: "Snooze", "Snooze 10/30 minutes", "Done", "Stop", "What are my reminders?", "What time is it?", "Good night", "Wake up". | Must | P5 | US-046, US-044, US-045 |

### 5.7 Voice assistant (REQ §5.7, §3, §4)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-090 | Wake word via openWakeWord (default "Hey Family", configurable), the physical Ask button, and push-to-talk fallback. | Must | P5 | US-040 |
| FR-091 | STT via faster-whisper (tiny/base/small, int8, CPU) for en/ta/te. Language is auto-detected or taken from the person's preferred language. | Must | P5 | US-041 |
| FR-092 | Local intent router runs first (regex/fuzzy per language), using editable EN/TA/TE phrase tables in `config/intents.yaml`. It covers every REQ §7 intent (see 5.13). | Must | P5 | US-042 |
| FR-093 | Unmatched utterances go to Gemma via Ollama (gemma3:1b default; gemma3:4b on 4 GB+), bound to 127.0.0.1. | Must | P6 | US-052 |
| FR-094 | Optional Claude API fallback by policy (Gemma fails, low confidence, or explicit request), with daily/monthly quotas. **GATED. REQUIRES HUMAN APPROVAL before build. Disabled by default.** | Could if approved | P6 | US-057 |
| FR-095 | Answer in the language the question was asked in (EN/TA/TE). | Must | P6 | US-053 |
| FR-096 | UX states: "Listening", "Heard: <text>", "Thinking". "Stop" interrupts speech. | Must | P5 | US-047 |
| FR-097 | Short 1 to 3 sentence spoken answers. The first sentence streams to TTS. Typed-question fallback. | Must | P6 | US-054 |
| FR-098 | Child-safe system prompt/profile for kids. The elder profile uses slower speech (`family_members.voice_speed`). | Must | P6 (prompt) / P5 (speed) | US-055, US-049 |
| FR-099 | Capabilities: Q&A, jokes, stories, explanations, translation, quiz generation (P6). Time/date and reminder queries are local (P5). Weather queries are **GATED** (same adapter as FR-028). | Must | P5 / P6 | US-046, US-052, US-022 (weather) |
| FR-100 | Mute button / software mute. Visual indicator whenever the mic is active. No audio stored by default. | Must | P5 | US-048 |
| FR-101 | TTS via local Piper in EN/TA/TE, with a cache for repeat phrases. A pluggable cloud TTS adapter exists for poor TA/TE quality, **GATED. REQUIRES HUMAN APPROVAL before build. Off by default.** | Must (Piper) / Could (cloud) | P3 (Piper + queue) / P5 (TA/TE voices) | US-025, US-049, US-051 |

### 5.8 Quiz and fun (REQ §5.8)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-110 | A random question is asked to a specific person by name at configured times (`quiz_schedules`), e.g. "Good morning, Ravi! Here is your question...". Also on demand via "ask <name> a question". | Must | P7 | US-060, US-061 |
| FR-111 | Categories: GK, school subjects, Tamil/Telugu vocabulary, family-memory (from photo captions), guess-the-song, riddles. Questions come from a JSON/DB question bank plus local LLM-generated questions, which are reviewed and cached before use. | Must | P7 | US-058, US-059 |
| FR-112 | Scoring (`quiz_scores`), streaks, weekly family leaderboard, funny animated reactions for right and wrong answers. | Must | P7 | US-063 |
| FR-113 | Answer by voice or by touch options. Difficulty is set per person. | Must | P7 | US-062 |
| FR-114 | Birthday/anniversary mode: greeting by name, memory photos, optional song. | Must | P7 | US-064 |

### 5.9 Video (REQ §5.9)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-120 | Voice "Okay videos on" opens Video mode. "Okay videos off" returns to Photo Frame. Pause, resume, next. | Must | P8 | US-065 |
| FR-121 | YouTube playback only via official IFrame Player API embeds (`/embed/ID?autoplay=1&playsinline=1`), fullscreen via kiosk + `allowfullscreen`. **GATED. REQUIRES HUMAN APPROVAL before build.** | Must if approved | P8 | US-068 |
| FR-122 | Family-approved playlists/categories (Kids, Devotional, Tamil, Telugu, Family videos) stored in `media_items` with `approved`. Unrestricted search is disabled by default and can only be enabled by an adult in Admin. | Must | P8 | US-066, US-086 |
| FR-123 | Local home-video playback via mpv/web player. Never download YouTube content and never use yt-dlp. | Must | P8 | US-067 |

### 5.10 Music (REQ §5.10)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-130 | Spotify (Premium) via Spotify Connect + Web Playback SDK: curated playlist shortcuts, now-playing card, play/pause/next/volume by voice. Free account falls back to embed. **GATED. REQUIRES HUMAN APPROVAL before build.** | Should if approved | P9 | US-071 |
| FR-131 | YouTube Music: open curated playlists in a controlled kiosk view. **GATED. REQUIRES HUMAN APPROVAL before build.** | Should if approved | P9 | US-072 |
| FR-132 | Local music folder as offline fallback. | Must | P9 | US-069 |
| FR-133 | Commands: "Okay music on", "Play Tamil melodies", "Play devotional songs", "Pause", "Next", "Stop". Per-person preferences and birthday songs. | Must | P9 | US-069, US-070 |

### 5.11 Admin panel (REQ §5.11)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-140 | Admin is PIN-protected, LAN-only and mobile-friendly. | Must | P3 (admin PIN setup + kiosk admin session, per contract) / P6 (PIN step-up for sensitive actions) / P11 (LAN phone admin panel) | US-094 (P3), US-056 (P6 step-up), US-079 (P11); P1 localhost-only binding: US-011 |
| FR-141 | Manage family members: name, photo, language, voice speed, birthday (plus `tone`, per REQ §6). | Must | P3 (kiosk, A-26) / P11 (phone) | US-080 |
| FR-142 | Manage reminders. | Must | P3 (kiosk, A-26) / P11 (phone, missed list) | US-081, US-030 |
| FR-143 | Manage quiz questions and schedules, including review of LLM-generated questions. | Must | P7 (schedules + review, kiosk) / P11 (question CRUD, phone) | US-059, US-060, US-082 |
| FR-144 | Manage photo sources, albums and pending approvals. | Must | P11 (local folders are rescanned automatically from P2, US-012) | US-083 |
| FR-145 | Manage video and music playlists. | Must | P8 (add to catalogue, kiosk) / P11 (edit, delete, phone) | US-066, US-086 |
| FR-146 | Manage night settings and language/voice settings. | Must | P4 (night settings, kiosk) / P11 (language/voice, phone) | US-034, US-087 |
| FR-147 | Manage LLM quotas and view usage (`llm_usage`). Raising a quota needs PIN step-up. | Must | P6 (kiosk + step-up) / P11 (phone) | US-056, US-088 |
| FR-148 | Manage backups: nightly DB + settings export to USB or another PC, plus restore. | Must | P11 | US-089 |

### 5.12 Accessibility / Elder mode (REQ §5.12)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-150 | Elder mode: large fonts, high contrast, slow speech, one-button operation, minimal screens, always-visible big Snooze/Done (measurable targets in NFR-11). | Must | P11 (big Snooze/Done on alerts from P3) | US-091 (US-028) |

### 5.13 Intent commands (REQ §7)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-160 | The local router supports: start/stop photo frame, next/previous/pause photo, videos on/off, music on/off, play <playlist>, pause/resume/next, volume up/down, snooze [N minutes], done, dismiss, create/cancel/list reminders, ask <name> a question, what time is it, good night/wake up. EN/TA/TE phrase tables live in editable config with fuzzy matching. Intents whose mode is not yet delivered reply with a polite local "not available yet". | Must | P5 (router + photo/reminder/night/time intents); media intents active in P8/P9; quiz intent P7 | US-042, US-050 (intents per area: US-043 to US-046, US-061, US-065, US-069) |

### 5.14 Cost policy and LLM quotas (REQ §9)
| ID | Requirement | Priority | Phase | Stories |
|---|---|---|---|---|
| FR-170 | Enforce LLM quotas: daily request limit and monthly cap per provider. Usage is recorded in `llm_usage(date, provider, requests, tokens)`. On exhaustion the user hears a graceful spoken/visual message and no call is made. | Must | P6 | US-056 |
| FR-171 | Core features are free and local. Paid options (Spotify Premium, Claude API) are optional, and Claude is disabled by default with a hard cap. | Must | All | US-010, US-056 |

## 6. Non-functional requirements
| ID | Category | Requirement (measurable) | How verified |
|---|---|---|---|
| NFR-01 | Performance / boot | From power-on to Photo Frame (or Night within the night window) visible: **≤ 60 s** on Pi 5 8GB (REQ §8 "~60s"). ASSUMPTION: ≤ 90 s on Pi 4 4GB. | 5 cold boots on target hardware, stopwatch/journald timestamps; max reported. |
| NFR-02 | Performance / reminders | Reminder dispatch: the `reminder.alert` event is emitted and the ReminderAlert screen starts rendering **< 1 s** after `due_at` (REQ §8). ASSUMPTION: TTS audio starts **≤ 3 s** after `due_at` with a cached or warm Piper voice. | Automated test with 20 reminders and timestamped logs; p100 < 1 s for dispatch. |
| NFR-03 | Performance / voice command | "Start photo frame" shows the slideshow **within 2 s** (REQ §12). ASSUMPTION: measured from end of user speech (VAD end) to first slide visible, local path, no LLM. | 20 trials on target hardware; p95 ≤ 2 s. |
| NFR-04 | Performance / resources | Only one heavy model task (STT, LLM, face detection) runs at a time. Models are lazy-loaded. Swap is configured on 4 GB devices. TTS caches repeat phrases. Repeat phrase served from cache: no Piper synthesis call. | Code review + log inspection + test asserting cache hit. |
| NFR-05 | Availability | All services run as systemd units with auto-restart and watchdog. ASSUMPTION: a killed backend/voice/kiosk process is running again in **≤ 15 s** and the UI reconnects without manual action. | Kill-process test per service. |
| NFR-06 | Durability | Reminders persist in SQLite and survive reboot and power loss. After restart, all scheduled reminders are re-armed. Reminders whose due time passed during downtime are handled per ASSUMPTION A-05. RTC module recommended. | Power-cut test: create reminder, pull power, restore, verify the alert fires. |
| NFR-07 | Offline | With the network disconnected, everything works except Google Photos sync, YouTube, Spotify, YouTube Music, weather and cloud LLM/TTS fallbacks (REQ §8). Cached Google photos still display. | Run the §7 KPI suite with Wi-Fi off. |
| NFR-08 | Local-first (hard) | **All fixed commands (FR-160) and all reminder functions work with Ollama stopped AND no internet** (REQ §4; idea.md #4). | Automated suite run with Ollama service stopped and outbound network blocked; 100 % pass required. |
| NFR-09 | Privacy | No audio is stored by default. Mic audio exists only in memory for processing, and no audio files are written. The only exception is a recorded reminder voice message an adult deliberately saves. A mic-active indicator is visible whenever the mic is capturing. Processing is local by default. | Filesystem audit after 50 voice interactions (no new audio files); UI check. |
| NFR-10 | Security | Admin requires a PIN. Ports are bound to LAN/localhost only and never exposed to the internet (no UPnP/port-forward). Ollama listens on 127.0.0.1 only. On the Pi, secrets live in `/etc/family-companion/backend.env` (root:fc, 0640) and `voice.env` (root:fc-voice, 0640, token only), readable but not writable by the service user (ADR-018, SEC-101); the dev `.env` is gitignored. OAuth tokens are encrypted at rest with restrictive file perms. The admin PIN is at least 6 digits (SEC-09). Lockout escalates per A-24: 5 failures → 5 min → 15 min → 60 min cap, with a global limit of 30 attempts per hour. Detailed controls: NFR-18. | `ss -tlnp` port audit, file-perm check, security review by `security-reviewer`. |
| NFR-11 | Accessibility (elder mode) | ASSUMPTION (REQ gives no numbers): elder-mode body text **≥ 32 px** and key numbers/clock **≥ 96 px** at 1080p. Text contrast **≥ 7:1** in elder mode and **≥ 4.5:1** elsewhere (WCAG 2.2 AA). Touch targets **≥ 80 × 80 px** in elder mode and ≥ 48 px elsewhere. Snooze/Done are always visible on alerts. Speech rate follows `voice_speed`. Every reminder action is possible with a single physical button press. | axe scan + manual check on target screen; button-only test script. |
| NFR-12 | i18n | UI strings, intents, TTS and greetings in English, Tamil and Telugu. Tamil/Telugu fonts are bundled or installed locally (no web fonts). The language a question is asked in is the language of the reply. | 20-prompt suite per language (KPI-04); visual check of TA/TE rendering offline. |
| NFR-13 | Device / platform support | Raspberry Pi 5 8GB (preferred), Pi 4 4GB (min. 2 GB with gemma3:1b only). **Raspberry Pi OS Bookworm 64-bit** per REQ §3 (Q25 answered 2026-12-10: Bookworm; Trixie is not a target), Chromium kiosk. SSH is disabled on the device (Q24 answered 2026-12-10). Portrait, landscape and square displays. USB mic, USB/3.5 mm speaker, 2 GPIO buttons (+ optional mute), optional PIR/ALS/RTC/webcam. Dev and tests run on Windows 11 with hardware mocked (idea.md #7). | Smoke tests on Pi 5 and Pi 4 (if available) and on Windows dev with mocks. |
| NFR-14 | Cost | No mandatory recurring cost. Hardware extras ≤ INR 5,000. Claude API disabled by default with a daily request limit and monthly cap (REQ §9). | Config review; quota test (FR-170). |
| NFR-15 | Operability | Logs go to journald. Nightly backup of DB + settings export to USB/another PC. Simple update script (REQ §8). | Restore-from-backup drill; update script dry run. |
| NFR-16 | Content safety | Child-safe LLM profile for kids. YouTube only from approved playlists by default. No YouTube downloads. | Test prompts from the kid profile; config audit. |
| NFR-17 | Audio UX | Announcements never overlap. A critical reminder interrupts lower-priority speech within ASSUMPTION ≤ 1 s. | Automated speech-queue tests. |
| NFR-18 | Security controls | Every control SEC-01 to SEC-41 in `docs/security/THREAT-MODEL.md` §8 is met by its gate. "P1-Blocking" controls are part of the Phase 1 Definition of Done. A "Gate-Pn" control must pass before phase n ships, and a per-approval gate (SEC-38) before any cloud adapter C1 to C8 is enabled. The threat model has 0 open Critical findings, and every High finding is closed or risk-accepted by the human before the phase it affects ships. | Security tests in quality gates (SEC-40); security-reviewer verification per THREAT-MODEL §11. |
| NFR-19 | Safety of no-PIN actions | Without an admin PIN session (kiosk touch, voice, typed questions), nobody can: create a `critical` reminder; make a kiosk/voice-created reminder sound during Night/DND; cancel or delete an admin-created or critical reminder; change any setting, quota, integration, approval or content-safety flag; or unlock the adult LLM profile (A-22, A-23; SEC-07, SEC-08, SEC-28). | Route/DTO tests and intent privilege-ceiling tests. |

## 7. Success metrics
The REQ §12 acceptance criteria are the release KPIs. Baseline is "n/a" (new product).
| KPI | Source | Target | Measured by |
|---|---|---|---|
| KPI-01 Photo-frame voice response | §12.1 | "Start photo frame" shows the slideshow ≤ 2 s (p95, 20 trials). "Okay videos on" opens Video mode. Both local actions work with internet off. | NFR-03 test, offline run. |
| KPI-02 By-name reminder | §12.2 | A reminder for "Amma" speaks her name and task at the set time. Dispatch < 1 s. "Snooze 10 minutes" sets `snooze_until = now + 10 min`. Survives reboot: **100 %** of 20 runs. | NFR-02, NFR-06 tests. |
| KPI-03 Night mode | §12.3 | Shows clock (≥ 25 % height), dim photo and upcoming reminders. Physical-button snooze works with the mic muted: 10/10. | Night-mode test script. |
| KPI-04 Multilingual Q&A | §12.4 | 20 prompts each in EN, TA, TE. Reply language matches the question language. Accuracy is recorded per language. Pass threshold: **Open question Q5** (proposed: ≥ 90 % language match, ≥ 70 % judged-correct answers). | Recorded test sheet in `docs/qa/`. |
| KPI-05 Face-safe rendering | §12.5 | On a test set of ≥ 30 photos with faces, rendered in portrait and landscape: **0** faces cut off (each face bounding box fully inside the visible frame). | Automated bbox check + visual review. |
| KPI-06 Google Photos offline | §12.6 (GATED) | ≥ 2 albums selected and shown from cache with the network off. | Offline test after sync. |
| KPI-07 Scheduled quiz | §12.7 | A question is asked to the named person within ASSUMPTION ≤ 5 s of the scheduled time, and a `quiz_scores` row is written on answer: 10/10. | Automated scheduler test. |
| KPI-08 Safety/privacy | §12.8 | 0 home-automation features. 0 audio files retained (NFR-09). Admin endpoints return 401/403 without a valid PIN session: 100 % of admin routes. | Feature audit, filesystem audit, API auth test. |
| KPI-09 Local-first | idea.md #4 | 100 % of fixed commands and reminder flows pass with Ollama stopped and no internet. | NFR-08 suite. |

## 8. MVP scope and release plan
### 8.1 Definition of "MVP" for this product
The human wants the full REQ product delivered **incrementally, in the 11 phases of REQ §11**. Each phase is a shippable increment and must pass the team Definition of Done. "MVP" here is the **release plan across phases**. **Phase 1 is the first increment.**

| Phase | Increment (REQ §11) | FRs | GATED items in phase (build only if approved) |
|---|---|---|---|
| **P1 (first increment)** | Scaffold: FastAPI + SQLite schema + React kiosk shell + WebSocket event bus + systemd/kiosk scripts | FR-001 to FR-008, FR-010, FR-011 | none |
| P2 | Photo frame (local folders), clock overlay, orientation, blur-contain, EXIF | FR-020, FR-024, FR-026, FR-027, FR-030, FR-031, FR-032, FR-040 to FR-043, FR-046 (part) | FR-028 weather (phase TBD, Q7) |
| P3 | Reminder engine + TTS queue + spoken name alerts + snooze/done (touch + GPIO), plus admin PIN setup and kiosk admin session (needed for `critical` reminders, A-22), and kiosk admin for members and reminder edit/cancel (A-26) | FR-012, FR-029, FR-060 to FR-064, FR-066, FR-069 to FR-071, FR-101 (Piper + queue), FR-140 (PIN + kiosk session), FR-068/FR-141/FR-142 (kiosk part) | none |
| P4 | Night mode (clock, dim photos, DND, brightness schedule), plus kiosk admin for night settings | FR-080 to FR-085, FR-146 (night part) | none |
| P5 | Voice pipeline: wake word, faster-whisper, local intent router EN/TA/TE, Piper | FR-033, FR-065, FR-067, FR-086, FR-090 to FR-092, FR-096, FR-098 (speed), FR-099 (local), FR-100, FR-101 (TA/TE), FR-160 | Cloud TTS adapter (FR-101) |
| P6 | Ollama+Gemma Q&A, language handling, quotas, optional Claude, plus kiosk admin for quotas and PIN step-up | FR-093 to FR-095, FR-097, FR-098 (prompt), FR-099, FR-170, FR-147 (kiosk part), FR-140 (step-up) | Claude API (FR-094) |
| P7 | Quiz engine, scheduled per-person questions, scoring, birthday mode, plus kiosk admin for schedules and question review | FR-110 to FR-114, FR-143 (schedules + review) | none |
| P8 | YouTube video mode (approved playlists) and local video, plus kiosk admin to add catalogue items | FR-013, FR-120, FR-122, FR-123, FR-145 (add part) | YouTube (FR-121); unrestricted search toggle (C3) |
| P9 | Music (Spotify, YouTube Music, local) | FR-013, FR-132, FR-133 | Spotify (FR-130), YouTube Music (FR-131) |
| P10 | Google Photos Picker sync + cache + face-aware crop | FR-044, FR-045, FR-046 (part) | Google Photos (FR-050 to FR-053, FR-025), Drive fallback (FR-054) |
| P11 | Admin panel (LAN/phone) and remaining admin screens, elder mode, backup, hardening, docs | FR-021 to FR-023, FR-068 (phone), FR-140 (LAN panel), FR-141 to FR-147 (phone and remaining parts), FR-144, FR-148, FR-150 | none |

If a GATED item is not approved, its phase still ships the non-gated FRs. For example, P8 ships local video plus the approved-playlist data model, and P9 ships local music.

### 8.2 Phase 1 exit criteria (first increment)
- `backend` starts on Windows dev and on the Pi. A health endpoint responds. All REQ §6 tables, plus the approved extensions X3, X5, X6, X8 and X9 (Q4), exist after migration on an empty DB, and the migration is idempotent.
- The kiosk shell opens in Chromium kiosk mode and shows the Photo Frame placeholder. It receives a backend `mode.changed` event over WebSocket and switches the placeholder mode within 1 s. It reconnects after a backend restart.
- Inactivity auto-return to Photo Frame works with a configurable timeout (default 30 min; testable with a short value).
- systemd units (`backend`, `voice` stub, `kiosk`, ollama override) install with `install.sh`. A killed service auto-restarts (NFR-05). `kiosk.sh` launches Chromium with `--autoplay-policy=no-user-gesture-required`.
- Hardware mocks (GPIO/mic/speaker/sensors) are selectable by config. No outbound internet calls occur (FR-008).
- Ollama, if installed, is bound to 127.0.0.1 via the override. Ollama is not required for P1.

### 8.3 Cloud-dependent integrations: each REQUIRES HUMAN APPROVAL before build
| # | Integration | FR | Default | Paid? |
|---|---|---|---|---|
| C1 | Google Photos Picker API (OAuth) | FR-025, FR-050 to FR-053 | Absent/disabled | Free |
| C2 | Google Drive "Frame Photos" folder sync | FR-054 | Absent/disabled | Free |
| C3 | YouTube IFrame embeds | FR-121 | Absent/disabled | Free |
| C4 | Spotify Connect / Web Playback SDK / embed | FR-130 | Absent/disabled | Premium ~INR 139/mo |
| C5 | YouTube Music kiosk view | FR-131 | Absent/disabled | Free (Premium not needed) |
| C6 | Open-Meteo weather | FR-028, FR-099 | Absent/disabled | Free |
| C7 | Cloud TTS adapter | FR-101 | Absent/disabled | Provider-dependent |
| C8 | Claude API fallback | FR-094 | Disabled, quota-capped | Usage-based, hard cap |

### 8.4 Out of scope (explicit)
- Home automation of any kind (smart plugs, lights, IoT control).
- Downloading YouTube content; yt-dlp.
- Google Photos Library API / arbitrary library access.
- Unrestricted YouTube search unless an adult enables it in Admin.
- Internet-exposed ports, remote/cloud access to the device or admin, UPnP.
- Storing voice audio (other than deliberately recorded reminder messages).
- Any cloud integration in 8.3 until the human approves it.
- YouTube Premium (REQ §9: not needed).
- Features for the optional **webcam**. REQ §2 lists the hardware but defines no feature for it, so the PRD adds none (see Q14).

## 9. Assumptions
- ASSUMPTION A-01: "MVP" = full REQ scope delivered across the 11 phases. Phase 1 is the first increment (lead instruction).
- ASSUMPTION A-02: Night-mode morning exit time default = **06:00** (REQ gives only the 22:00 start). Configurable.
- ASSUMPTION A-03: Unacknowledged reminder repeat: **N = 3** repeats, **2 min** apart. Default max snooze count = **3**. Pre-alert off by default; when on, default **10 min**. All configurable.
- ASSUMPTION A-04: "Snooze" with no number uses `night_settings.default_snooze_minutes` (default 10).
- ASSUMPTION A-05: A reminder whose due time passed while the device was off fires immediately on boot if it is less than 30 min overdue. Otherwise it is marked `missed` and shown.
- ASSUMPTION A-06: Festival dates come from a locally editable festival calendar in config, with no internet lookup.
- ASSUMPTION A-07: USB import and the phone upload page are delivered in P11 together with Pending approval, since REQ §11 P2 names only "local folders".
- ASSUMPTION A-08: Piper TTS (English voice at minimum) is introduced in P3, because §11 P3 requires spoken alerts before the full voice pipeline in P5. Tamil/Telugu Piper voices are completed in P5, subject to the Q1 spike.
- ASSUMPTION A-09 (revised v0.4): The admin PIN and kiosk admin session arrive in P3 (contract). From P3, every admin action needs a PIN session. On-kiosk touch actions (create a non-critical reminder, hide photo, snooze/done) need no PIN, within the limits of A-22.
- ASSUMPTION A-10: `reminders.night_mode_enabled` = whether the reminder may sound during Night/DND. Critical-priority reminders always sound regardless (REQ §5.6).
- ASSUMPTION A-11: Guess-the-song uses local audio clips from the local music folder (no streaming dependency).
- ASSUMPTION A-12: Brightness/dimming is done in software (CSS) unless the monitor supports hardware backlight control. Photo brightness 10 to 25 % refers to the rendered image.
- ASSUMPTION A-13: Numeric targets in NFR-01 (Pi 4), NFR-02 (TTS start), NFR-03 (measurement point), NFR-05, NFR-10 (lockout), NFR-11, NFR-17 and KPI-07 are inferred, because REQ gives no number.
- ASSUMPTION A-15 (added in T2): SNOOZE/DONE button short press = snooze, long press (≥ 2 s) = done (US-028). Confirm under Q8.
- ASSUMPTION A-16 (added in T2; clarified v0.6): Until P11, the backend binds to 127.0.0.1 only. LAN binding is enabled only once an admin PIN is set (US-011, US-079). PO clarification v0.6 (QA A-9): in P1 to P10 the backend refuses to start with **any** FC_BIND_HOST other than 127.0.0.1, including private LAN addresses such as 192.168.x.y; a private LAN bind becomes possible only with US-079 in P11.
- ASSUMPTION A-17 (revised v0.4, H-SEC-4): The speaker's *language* comes from the member selected on screen, else auto-detect. The LLM *profile* is `child_safe` by default. Selecting an elder gives the `elder` profile, which has the same child-safe content rules and only adds slower speech. The `adult` profile is unlocked only by a PIN-confirmed adult selection or an active admin session. It reverts to `child_safe` after the interaction or 5 min, whichever comes first. Selecting an adult on screen without the PIN does not unlock it (US-041, US-055).
- ~~ASSUMPTION A-18~~ **(superseded in v0.4; wording fixed v0.6)**: The original rule was that the phone upload page needs no PIN. A-18 no longer applies. The **working assumption, pending Q19 / H-SEC-2, is the one-time upload code: a 6-digit code or QR shown on the kiosk, valid 15 min** (SEC-14a). If the human chooses no-PIN under Q19, the SEC-14b to e limits and SEC-15 isolation still apply (US-085).
- ASSUMPTION A-19 (architect PO-2): Active video/music playback counts as activity for the inactivity auto-return (FR-011). Paused or finished media does not (US-006).
- ASSUMPTION A-20 (architect PO-3): A scheduled quiz that falls due while the mode is Video, Music, Ask, Admin, Quiz or Reminder Alert is deferred. It is asked within 5 s of returning to Photo Frame if that happens within 15 min of the scheduled time; otherwise it is skipped and logged. During Night mode or DND it is skipped, never deferred (US-060).
- ASSUMPTION A-21 (architect PO-5): Admin on the kiosk is the Admin mode with an on-screen PIN pad, entered by a 3 s long-press on a settings control, not via the MODE cycle. Admin from a phone is a separate LAN session and never changes the kiosk mode. The PIN lockout counter is shared across the kiosk and phone. Kiosk admin sessions end on inactivity auto-return or when a reminder alert takes over (US-079, US-006).
- ASSUMPTION A-22 (H-SEC-3, PO decision v0.4): reminder safety rules for no-PIN actions (SEC-08). Kiosk- and voice-created reminders have priority at most `high`. `critical` and `night_mode_enabled = true` need an admin PIN session. Voice or kiosk can never cancel or delete an admin-created or `critical` reminder; such reminders can only be snoozed or marked done. Kiosk/voice may still cancel reminders that were kiosk/voice-created (REQ §7). Touch "Done" on a `critical` reminder shows a confirm step; the physical long-press stays one action. At most 20 active kiosk/voice-created reminders. Every acknowledgement is logged with id, action and source, without the title. Because the device cannot tell a kid from an adult without the PIN, these rules apply to every no-PIN caller.
- ASSUMPTION A-23 (H-SEC-4, PO decision v0.4): Questions asked under the `child_safe` profile **never** go to a cloud LLM (C8), even if C8 is approved. If C8 is approved, only the `elder` and PIN-unlocked `adult` profiles may use it. A local output filter and a red-team set (≥ 20 prompts per language, 100 % refusal/redirect) apply to `child_safe` and `elder` (SEC-28).
- ASSUMPTION A-24 (PO decision v0.4): Keep the PIN lockout shared between kiosk and phone. It escalates 5 failures → 5 min, then 15 min, then 60 min (cap), with a global limit of 30 attempts per hour. After login, admin home shows "N failed PIN attempts since last login". The local CLI PIN reset always works. We accept that a guest can temporarily lock the parent out (SEC-10). This supersedes the flat 5-min lockout in NFR-10/A-13.
- ASSUMPTION A-25 (PO decision v0.4): Accepted photo formats for all sources are JPEG, PNG and WebP. **HEIC is rejected** with a helpful message: "This photo format (HEIC) isn't supported. On iPhone choose 'Most Compatible' or share as JPEG." iOS Safari normally converts to JPEG on web upload anyway. Rejected files are counted and reported, not silently dropped. HEIC conversion can be added later as a change request; it is not REQ scope and would add a decoder surface.
- ASSUMPTION A-26 (PO decision v0.5, T7 contract alignment): An admin screen that a phase needs ships in that phase on the kiosk Admin mode, behind the P3 PIN session. P11 adds phone/LAN access and the remaining screens. Concretely: members and reminder edit/cancel/delete in **P3** (reminders by name need members, and under A-22 only an admin can cancel a critical or admin-created reminder); night settings in **P4**; LLM quotas and the PIN step-up in **P6**; quiz schedules and question review in **P7**; adding catalogue items in **P8**; the focus point in **P10**. This moves parts of FR-068 and FR-141 to FR-147 earlier. No REQ scope is added or dropped.
- ASSUMPTION A-14 (updated v0.6 after the Q4 decision of 2026-12-10): The human approved the additive schema extensions **X3** (`family_members.aliases`), **X5** (`reminders.pre_alert_minutes`, `max_repeats`, `repeat_interval_minutes`), **X6** (table `photo_folders`), **X8** (`photos.imported_at`) and **X9** (`quiz_questions.source`, `reviewed`), as defined in ARCHITECTURE §4.7. The declined items stay in interim storage, permanently unless the human revisits Q4: **X1** quiz difficulty per person and **X2** anniversary → `settings["member.<id>.*"]`; **X4** music preferences and birthday song → `settings["member.<id>.music_prefs"]`; **X7** festival calendar → `config/festivals.yaml`; **X10** no reminder history table (admin sees current status only); **X11** night_settings single row enforced by the repository; **X12** no audit timestamp columns.

## 10. Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| R1 Tamil/Telugu STT accuracy (Whisper tiny/base on CPU) is too low for elders. | High | High | §13 spike first. Per-person preferred-language hint. Touch/button fallback for every reminder action. |
| R2 Piper TA/TE voice availability/quality is poor. | Med | High | Spike. Pre-recorded voice messages (FR-071). Cloud TTS adapter only if approved (C7). |
| R3 Gemma (1b) TA/TE answer quality is poor; latency on Pi 4. | High | Med | Spike. gemma3:4b on 8 GB. Short answers. Optional Claude only if approved. |
| R4 **Spotify 2026 developer-mode changes**: the app owner must have Premium, the user cap is small, endpoints are restricted, and there are community reports of Web Playback SDK `connect()` hanging in dev mode. | High | Med | Treat C4 as a spike before committing. Local music is the guaranteed path. Embed fallback. |
| R5 Google Photos Picker API is item/session-based. Media base URLs expire after ~60 min. "Periodic 12 h refresh" of a *selected album* may not pick up new photos without the user re-picking. | Med | Med | Spike in P10 (Q12). Download bytes promptly into the cache. Drive fallback (C2) if approved. |
| R6 YouTube Music may not be embeddable in a kiosk view (frame restrictions/ToS). | Med | Low | Spike in P9. Local music fallback. |
| R7 Pi 4 RAM pressure with STT + LLM + Chromium. | Med | High | One heavy task at a time, lazy load, swap (NFR-04). Pi 5 8 GB preferred. |
| R8 Reminder missed due to clock drift or no network time after power loss. | Med | High | RTC module recommended (REQ §8). SQLite persistence. Boot reconciliation (A-05). |
| R9 Windows dev diverges from Pi runtime (GPIO, audio, Wayland rotation). | Med | Med | Hardware abstraction + mocks (FR-007). Smoke test on Pi each phase. |
| R10 REQ §6 schema lacks fields that REQ features need (Q4). | Low (Q4 answered) | Med | Human approved X3, X5, X6, X8, X9 on 2026-12-10; the rest use settings/config (A-14). |
| R11 Brightness control on an external monitor may not be possible in hardware. | Med | Low | Software dimming (A-12). |
| R12 **(Security, DF-01, High, P1)** A web page shown in the kiosk (DNS rebinding) or another site (cross-site WebSocket) gets kiosk privileges: it could snooze or complete medication reminders, create reminders, or read reminder and transcript events. | Med | High | SEC-01 Host allow-list + constant allowed origins on REST and `/ws`, SEC-26 kiosk URL allow-list, SEC-27 sandboxed embeds; P1 security tests (US-001, US-004). |
| R13 **(Security, DF-02, High, P1)** A kid or visitor with a USB keyboard escapes the kiosk and gets a shell or root, then `.env`, the DB and all photos. | Med | High | SEC-26 kiosk lockdown, `fc-kiosk` user without sudo and the approved five-user layout (SEC-25, Q29 answered), SSH disabled (Q24 answered), SEC-39 USBGuard (optional); end-of-P1 escape test on a real Pi (US-008). |
| R14 **(Security, DF-03, High, P11)** The admin PIN and session cookie travel in cleartext on home Wi-Fi; a guest with the Wi-Fi password can capture and replay them. | Med | High | Q18 (HTTPS with a device certificate recommended), SEC-11 session IP binding + step-up (US-079). |
| R15 **(Security, DF-04, High, P11; decoder isolation from P2)** A malicious image from the phone upload page (or any source) exploits the image decoder; upload floods fill the disk and threaten reminder writes. | Med | High | Q19 one-time upload code (SEC-14), isolated decode worker (SEC-15, from P2), size, rate and free-space limits (US-012, US-085). |
| R16 **(Security, DF-05, High, P6)** A child gets unsafe answers: by tapping an adult on screen, by jailbreaking the small local model, or because there is no output filter. | High | High | A-17 revised and A-23 (adult profile only with the PIN, no cloud LLM for child_safe), SEC-28 output filter + red-team set per language (US-055). |
| R17 **(Security, DF-06, High, P11; refusal logic P1)** Binding to all interfaces exposes the admin port on the device's global IPv6 address, which some ISP routers pass inbound. | Low | High | SEC-04 bind refusal (US-011), SEC-05 nftables drops inbound IPv6 except link-local/ULA (US-079, US-092). |
| R18 Accepted residual risk: a guest can lock the parent out of admin for up to an hour (shared lockout, A-24). | Med | Low | Failed-attempt notice; local CLI reset; recorded in ADR-021. |

## 11. Open questions (need a human decision)
Status at v0.6: **Q4, Q24, Q25 and Q29 are answered** (human, 2026-12-10, recorded in `docs/approvals.md`). All others remain open; every cloud integration C1 to C8 stays disabled until Q3 is answered per item.
1. **Q1 (REQ §13 spike): Tamil/Telugu speech.** After the spike measures Whisper size accuracy, Gemma output quality and Piper TA/TE voice availability, do we proceed fully local, or do you want to approve a cloud TTS (C7) and/or Claude (C8) fallback?
2. **Q2 (REQ §13): Hardware.** Which Pi model and RAM will you use (Pi 5 8 GB / Pi 4 4 GB / 2 GB)? This decides gemma3:1b vs 4b and the Whisper size. Is an RTC module being fitted?
3. **Q3: Cloud approvals.** Please approve or decline each item separately: C1 Google Photos, C2 Google Drive fallback, C3 YouTube embeds, C4 Spotify, C5 YouTube Music, C6 Open-Meteo weather, C7 cloud TTS, C8 Claude API. Until you decide, none is built.
4. **Q4: Data model gaps. ANSWERED 2026-12-10 (docs/approvals.md): approve X3, X5, X6, X8, X9; decline X1, X2, X4, X7, X10, X11, X12 (interim storage per A-14).** Original question: REQ §6 has no column for: per-person quiz difficulty (§5.8), anniversary date (§5.8), per-person music preferences/birthday song (§5.10), per-folder photo weights (§5.2), pre-alert minutes and repeat count per reminder (§5.5), festival calendar (§5.2). May the architect add **additive** columns/tables? Or should this data stay in `settings`/config to keep §6 exact (A-14)? **Architect H-4 is the same decision:** the architecture proposes additive schema extensions **X1 to X12** (listed in `docs/architecture/ARCHITECTURE.md` §4.7; the architect's recommended minimum is X3, X5, X6, X8 and X9). Please approve or decline each one individually; any declined item falls back to A-14.
5. **Q5: Multilingual accuracy threshold.** REQ §12 says "record accuracy" with no pass mark. Proposed: ≥ 90 % same-language replies and ≥ 70 % correct answers per language. Accept, change, or record only (no gate)?
6. **Q6 (REQ §13): Spotify Premium.** Is a Spotify Premium account available? Given Spotify's 2026 dev-mode restrictions (R4), is local music + embed acceptable if the SDK route fails?
7. **Q7: Weather placement.** REQ §11 assigns weather (overlay + voice) to no phase. If approved (C6), which phase: P2 overlay or P11?
8. **Q8: Night defaults.** Confirm morning exit time (A-02 proposes 06:00), and reminder repeat N/interval and max snooze defaults (A-03 proposes 3 / 2 min / 3).
9. **Q9: Missed-while-off reminders.** Confirm A-05 (fire if < 30 min overdue, else mark missed).
10. **Q10: Recorded voice message capture.** How should adults record a reminder voice message: on the kiosk mic, or uploaded from a phone via Admin, or both? Note that capture conflicts with "no audio stored by default" unless it is an explicit, deliberate save.
11. **Q11: Phase placement of photo uploads.** Confirm USB import + phone upload + Pending approval in P11 (A-07), or should they move earlier to P2?
12. **Q12 (REQ §13): Google Photos Picker usability.** If the spike shows the Picker cannot auto-refresh new photos added to an album, is periodic manual re-picking acceptable, or do you prefer the Drive-folder fallback (C2)?
13. **Q13: Festival calendar.** Which festivals and region/calendar should ship by default (Tamil, Telugu, national)? Who maintains the dates yearly?
14. **Q14: Webcam.** REQ §2 lists an optional webcam but defines no feature. Confirm it is out of scope.
15. **Q15: "Hide this photo" permissions.** Can anyone hide a photo from the kiosk (proposed), with unhide in Admin only?
16. **Q16: Unrestricted YouTube search.** If an adult enables it in Admin, should it also apply to kid profiles, or only to adult-initiated sessions?
17. **Q17: Claude quotas (if C8 approved).** What daily request limit and monthly cap (requests and/or INR)?
18. **Q18 (H-SEC-1): LAN admin transport (P11).** (A) HTTPS with a device-generated certificate and a fingerprint shown on the kiosk (security recommends this), or (B) cleartext HTTP on the home Wi-Fi with a recorded risk acceptance and compensating controls (SEC-13)?
19. **Q19 (H-SEC-2): Phone upload access (P11).** A one-time upload code/QR shown on the kiosk (recommended; this is the current working assumption and it replaces the superseded A-18), or no PIN and accept the upload risk (DF-04)? Open; needed before P11 (US-085).
20. **Q20 (H-SEC-5 = architect H-9/PO-6): TTS cache on disk.** PO view: REQ §8 already requires "cache TTS for repeat phrases", and the cache holds *synthesised* speech, never microphone audio, so it does not breach "no audio retention". Proposed: yes, with SEC-36 limits (template/reminder phrases only, 0600, 200 MB, purged on delete, excluded from backups). Please confirm.
21. **Q21 (H-SEC-6): Encrypt USB backups by default** with a passphrase you keep? A lost passphrase means the backup cannot be restored.
22. **Q22 (H-SEC-7): Unattended OS and Chromium security updates** (`unattended-upgrades`)? This makes outbound apt connections, which is a deliberate exception to "no internet by default". It would run in a nightly window outside reminder times.
23. **Q23 (H-SEC-8): Hardware mic-mute switch** (about INR 200, within the INR 5,000 budget) in addition to software mute?
24. **Q24 (H-SEC-9): SSH on the device. ANSWERED 2026-12-10: SSH disabled.** Maintenance is done with a keyboard and a separate local login on the device. Original question: Disabled (recommended for a family device), or key-only with passwords off?
25. **Q25 (architect H-1): OS release. ANSWERED 2026-12-10: Raspberry Pi OS Bookworm 64-bit**, as REQ §3 specifies (NFR-13). Original question: Stay on Raspberry Pi OS Bookworm as REQ §3 says, or target Trixie, which has been the current Raspberry Pi OS release since October 2025? Bookworm matches REQ; Trixie gets security updates for longer.
26. **Q26 (architect H-2): Wake word.** Is it OK to ship a pre-trained wake word as a placeholder until a custom "Hey Family" model is trained and validated? REQ says "Hey Family" by default, so the placeholder would be a temporary deviation.
27. **Q27 (architect H-3): Piper licence.** Piper is GPL-3.0. No action is needed for private family use; this needs a decision only if the product is ever distributed. Please acknowledge.
28. **Q28 (H-SEC-10): Signed releases (ADR-025, P11).** Do you approve signing each release with a maintainer key kept offline (minisign or `git tag -s`), so that `update.sh` installs only signed tags from P11? Someone must keep the key safe; without it, no update can be installed (US-090).
29. **Q29 (H-SEC-11): Device user layout (ADR-018, ADR-022). ANSWERED 2026-12-10: five service users approved**: `fc` (backend), `fc-voice` (voice), `fc-kiosk` (Chromium), `fc-decode` (isolated image decoder, used from P2, DF-24) and `ollama` (LLM). No service runs as the Raspberry Pi OS first user. Maintenance uses a separate local login (SSH is disabled, Q24) (US-007, US-008, US-012). Original question: do you accept separate system users (four, plus `fc-decode` added by the DF-24 fix) and that no service runs as the first user?

## 12. Traceability: REQ section to PRD
| REQ section | Topic | PRD IDs |
|---|---|---|
| §1 | Vision, no home automation | §1, G1 to G7, §8.4, KPI-08 |
| §2 | Hardware (Pi, monitor, mic/speaker, 2 buttons + mute, PIR/ALS/RTC/webcam, INR 5,000) | NFR-13, NFR-14, FR-007, FR-012, FR-064, FR-082, FR-083, FR-100, Q2, Q14 |
| §3 | Tech stack | FR-001, FR-003 to FR-005, FR-090, FR-091, FR-093, FR-094, FR-101, FR-121, FR-130, FR-123, FR-044, FR-042 |
| §4 | Architecture + local-first rule | FR-004, FR-008, FR-092, FR-093, NFR-08, KPI-09 |
| §5.1 | Modes / state machine | FR-010 to FR-013 |
| §5.2 | Photo Frame | FR-020 to FR-033 |
| §5.3 | Orientation-aware display | FR-040 to FR-046, KPI-05 |
| §5.4 | Google Photos | FR-025, FR-050 to FR-054, KPI-06, C1, C2 |
| §5.5 | Reminders | FR-060 to FR-071, FR-029, NFR-02, NFR-06, NFR-17, KPI-02 |
| §5.6 | Night mode | FR-080 to FR-086, KPI-03 |
| §5.7 | Voice assistant | FR-090 to FR-101, NFR-09, KPI-04 |
| §5.8 | Quiz & fun | FR-110 to FR-114, KPI-07 |
| §5.9 | Video | FR-013, FR-120 to FR-123, NFR-16, C3 |
| §5.10 | Music | FR-013, FR-130 to FR-133, C4, C5 |
| §5.11 | Admin panel | FR-140 to FR-148 |
| §5.12 | Accessibility / elder mode | FR-150, NFR-11 |
| §6 | Data model | FR-002 (all tables), Q4, A-14 |
| §7 | Intent commands | FR-092, FR-160, FR-033, FR-065, FR-067, FR-086, FR-120, FR-133 |
| §8 | NFRs | NFR-01 to NFR-10, NFR-15, NFR-18, NFR-19, FR-005, FR-148 |
| §9 | Cost policy | FR-170, FR-171, NFR-14, §8.3 |
| §10 | Project structure | FR-001, FR-003, FR-005, FR-006 |
| §11 | Delivery phases | §8.1 phase table; Phase column in every FR table |
| §12 | Acceptance criteria | KPI-01 to KPI-08 |
| §13 | Open questions / spikes | Q1, Q2, Q6, Q12, R1 to R6 |

---
### Changelog
- v0.1 2026-12-09 - initial draft from family_companion_requirements.md and docs/idea.md (product-owner, T1).
- v0.2 2026-12-09 - filled the Stories column (FR to US mapping) from BACKLOG v0.1. Added assumptions A-15 to A-18 surfaced while writing acceptance criteria. No scope change (product-owner, T2).
- v0.3 2026-12-09 - added A-19 to A-21 answering architect questions PO-2, PO-3 and PO-5 (clarifications of FR-011, FR-110 and FR-140). No scope change (product-owner).
- v0.4 2026-12-09 - folded in THREAT-MODEL v0.1.1 (SEC-01 to SEC-41):
  - Added NFR-18 (security controls by gate) and NFR-19 (no-PIN safety).
  - The admin PIN and kiosk admin session move to P3 per the contract (FR-140 split P3/P11, new US-094).
  - PO decisions: A-22 (H-SEC-3 reminder safety), A-23 (H-SEC-4: no cloud LLM for child_safe), A-24 (escalating shared lockout), A-25 (HEIC rejected).
  - Revised A-09 and A-17. A-18 is superseded by the upload-code working assumption.
  - Appended Q18 to Q27 (H-SEC-1, 2, 5, 6, 7, 8, 9 and architect H-1, 2, 3). Architect H-4 (schema extensions X1 to X12) is cross-referenced in Q4 rather than given a new number. NFR-13 points to Q25 for the OS release.
  - Phase change only (FR-140 partly earlier); no REQ scope added or dropped (product-owner).
- v0.5 2026-12-10 - T7 consistency pass against ARCHITECTURE v0.2, ADR-001 to ADR-026, openapi.yaml 0.2.0, websocket-events.md v0.2, OWNERSHIP v0.2 and THREAT-MODEL v0.1.1:
  - Added A-26: each admin screen ships on the kiosk Admin mode in the phase that needs it, and phone access ships in P11. Phases for FR-068 and FR-141 to FR-147 now match the contract's `x-phase`. FR-140 gains the P6 step-up.
  - Phase table §8.1 updated; P8 lists the unrestricted-search toggle as C3-dependent.
  - Added risks R12 to R17 (THREAT-MODEL High findings DF-01 to DF-06) and R18 (accepted guest lockout).
  - Appended Q28 (H-SEC-10, signed releases) and Q29 (H-SEC-11, four-user device layout).
  - Phase changes only (earlier); no REQ scope added or dropped (product-owner).
- v0.6 2026-12-10 - **post-Gate-1 clarifications; no scope change** (product-owner, PO-P1-docs):
  - Recorded the human decisions of 2026-12-10 (docs/approvals.md): Q25 Bookworm (NFR-13); Q4 approve X3, X5, X6, X8, X9 and decline the rest (FR-002, A-14 rewritten, R10); Q29 five service users `fc`, `fc-voice`, `fc-kiosk`, `fc-decode`, `ollama` (R13); Q24 SSH disabled (NFR-13, R13). Q4, Q24, Q25, Q29 marked answered in §11.
  - Gate 1 wording fixes: Q29 names five users including `fc-decode`; Q19 states the one-time upload code is the working assumption and replaces the superseded A-18 (A-18 struck through).
  - A-16 clarified for QA A-9: any FC_BIND_HOST other than 127.0.0.1 is refused until P11.
  - References now point to BACKLOG v0.5 and openapi.yaml 0.2.1.
- v0.7 2026-12-13 - **wording aligned with the implementation; no scope change** (product-owner, PO-US007-AC): NFR-10 `.env` 600 replaced by the ADR-018 split secret files (`backend.env` root:fc 0640, `voice.env` root:fc-voice 0640) per SEC-101. Backlog now v0.6.
