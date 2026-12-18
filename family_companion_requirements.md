# Family Companion — Requirements for Coding Agent

## 1. Vision
A wall-mounted Raspberry Pi + slim monitor that acts as a family photo frame, night clock, personalized reminder announcer, multilingual (English/Tamil/Telugu) voice assistant, quiz/fun station and media player. **No home automation.** Usable by all ages (kids to grandparents). Local-first, offline-capable, minimal recurring cost.

## 2. Hardware
- Raspberry Pi 5 8GB (preferred) or Pi 4 4GB (minimum 2GB with gemma3:1b only)
- Slim monitor (already owned), configurable portrait/landscape
- USB microphone, USB/3.5mm speaker
- 2 large physical buttons: SNOOZE/DONE and MODE (Photo > Music > Video > Ask); optional mute button
- Optional: PIR sensor (wake screen), ambient light sensor, RTC module, webcam
- Budget cap for extras: INR 5,000

## 3. Tech Stack
| Layer | Choice |
|---|---|
| OS | Raspberry Pi OS Bookworm 64-bit, Chromium kiosk |
| Backend | Python 3.11+, FastAPI, APScheduler, SQLite |
| Frontend | React + Vite + Tailwind + Framer Motion |
| Realtime | WebSocket backend -> frontend events |
| Wake word | openWakeWord (default "Hey Family"; configurable) |
| STT | faster-whisper (tiny/base/small, int8, CPU), languages en/ta/te |
| LLM | Ollama + Gemma (gemma3:1b default; gemma3:4b on 4GB+). Bind to 127.0.0.1 |
| LLM fallback | Optional Claude API (off by default, daily/monthly quota) |
| TTS | Piper (local); pluggable adapter for cloud TTS if Tamil/Telugu quality poor |
| Media | YouTube IFrame embeds, Spotify Connect/Web Playback SDK, mpv for local files |
| Photos | Local folders + Google Photos Picker API cache |
| Image processing | Pillow, OpenCV (face-aware crop), EXIF orientation |
| Services | systemd units, watchdog, journald logs |

## 4. Architecture
```
Mic -> openWakeWord -> faster-whisper -> Intent Router (local rules)
   |- local commands -> Reminder / Photo / Media / Night engines
   |- general question -> Ollama+Gemma (-> optional Claude fallback)
   -> Piper TTS (speech queue) -> Speaker
Backend (FastAPI) <-WebSocket-> React kiosk UI (Chromium) -> Monitor
GPIO buttons -> backend events
```
Rule: **all fixed commands and reminders work locally with no LLM and no internet.**

## 5. Functional Requirements

### 5.1 Modes (state machine)
Photo Frame (default idle), Night, Video, Music, Ask, Reminder Alert, Quiz, Admin. Any mode auto-returns to Photo Frame/Night after configurable inactivity (default 30 min; Reminder alerts excepted). Physical MODE button cycles modes. Always-visible Exit/Home control on video/music screens.

### 5.2 Photo Frame
- Sources: local folders (everyday, birthdays, festivals, trips...), USB import, phone upload page (LAN), Google Photos selected albums.
- Slideshow interval configurable (default 10s), crossfade transitions, shuffle, per-folder/album weights.
- Overlay: clock, date, weather (free API e.g. Open-Meteo), today's reminders, birthday/festival greetings, optional quote/joke. Minimal text.
- Smart date logic: birthday photos on birthdays, festival folders on festival dates, recent uploads boosted.
- Uploads go to a Pending folder; adult approves in admin. "Hide this photo" supported.
- Voice: "Start photo frame", "Next/Previous photo", "Pause photo frame", "Show birthday/trip photos", "Photo frame off".

### 5.3 Orientation-aware display
- Detect display orientation (portrait/landscape/square) via viewport; UI layout adapts (overlay at side in landscape, bottom in portrait). Set physical rotation once in config (wlr-randr/xrandr/kernel config).
- Read and normalize EXIF orientation on ingest.
- Default fit: `object-fit: contain` + blurred darkened copy of same photo as background.
- Smart crop only when needed: detect faces (OpenCV/YuNet), keep all faces with padding; fall back to contain+blur if no faces or group too wide. Manual focus-point override in admin.
- Pre-generate and cache per photo: screen-size, thumbnail, blurred bg, landscape-focus, portrait-focus, face_focus_json.

### 5.4 Google Photos Integration
- Use Google Photos **Picker API** (user explicitly selects albums/items); note: Library API only exposes app-created content since March 2025, so no arbitrary library access.
- OAuth sign-in (adult PIN required), multiple albums selectable, per-album weight, include/exclude videos, exclude screenshots.
- Download to local cache, periodic refresh (default every 12h) + manual "Refresh now". Slideshow works offline from cache.
- Encrypt OAuth tokens at rest; restrictive file permissions.
- Fallback: Google Drive "Frame Photos" folder sync (optional).

### 5.5 Reminders
- Fields: person, title, due time, repeat rule (once/daily/weekdays/weekly/custom), priority (normal/high/critical), spoken message template, optional recorded voice message, status (scheduled/active/snoozed/done/missed).
- At due time: wake screen, show person's photo + large text, speak by name in their preferred language, e.g. "Amma, it is 12:00 AM. Time to take your BP tablet."
- Pre-alert (optional 5-10 min), repeat up to N times if unacknowledged, then mark missed and keep visible.
- Snooze (default 10 min, max snooze count configurable), done, dismiss via voice, touch, or physical buttons.
- Create via voice ("Remind Amma at 8 AM to take tablets"), touch UI (Who/What/When/Repeat/Voice message) with elder-friendly templates (take tablet, drink water, walk, prayer, BP check, bedtime), or admin web page.
- Speech queue so announcements never overlap; critical reminders can interrupt.
- Funny/personality templates with variations (configurable per person; kid-friendly, elder-respectful tone).

### 5.6 Night Mode
- Auto-enter at configured time (default 10 PM), exit at morning time with gradual brightening.
- Large warm-amber clock (>= 25% screen height), date, dimmed photo background (10-25% brightness, slow 30-60s crossfade), next reminder with countdown, tomorrow's first reminders.
- Ambient light sensor (if present) drives brightness; otherwise schedule. Optional screen-off after inactivity; PIR wakes screen.
- Do Not Disturb: suppress non-critical sounds; critical reminders still sound.
- Voice: "Snooze", "Snooze 10/30 minutes", "Done", "Stop", "What are my reminders?", "What time is it?", "Good night", "Wake up".

### 5.7 Voice Assistant
- Wake word + physical Ask button. Push-to-talk fallback.
- Languages: English, Tamil, Telugu (auto-detect or per-person preferred language). Answers in the language asked.
- Pipeline: local intent matcher first (regex/fuzzy per language); unmatched -> Gemma via Ollama; optional Claude fallback by policy (Gemma fails/low confidence/explicit request, with quotas).
- UX: show "Listening / Heard: <text> / Thinking" states; short 1-3 sentence spoken answers; stream first sentence to TTS; "Stop" interrupts; typed-question fallback.
- Child-safe system prompt/profile for kids; elder profile uses slower speech.
- Capabilities: Q&A, jokes, stories, explanations, translation, quiz generation, time/date/weather, reminder queries.
- Mute button / software mute; visual indicator when mic active; no audio stored by default.

### 5.8 Quiz & Fun
- Scheduled random question to a specific person by name at configured times ("Good morning, Ravi! Here is your question...").
- Categories: GK, school subjects, Tamil/Telugu vocabulary, family-memory (from photo captions), guess-the-song, riddles. Question bank (JSON/DB) + LLM-generated questions (reviewed/cached).
- Scoring, streaks, weekly family leaderboard, funny animated reactions for right/wrong answers.
- Voice answers or touch options; difficulty per person.
- Birthday/anniversary mode: greeting by name, memory photos, optional song.

### 5.9 Video (YouTube)
- Voice "Okay videos on" opens Video Mode; "Okay videos off" returns to Photo Frame; pause/resume/next.
- Use official YouTube IFrame Player API embeds (`/embed/ID?autoplay=1&playsinline=1`), fullscreen via kiosk + allowfullscreen. Chromium flag `--autoplay-policy=no-user-gesture-required`.
- Family-approved playlists/categories stored in DB (Kids, Devotional, Tamil, Telugu, Family videos). Unrestricted search disabled by default (adult approval in admin).
- Local video playback via mpv/web player for home videos. Do NOT use yt-dlp/download YouTube content.

### 5.10 Music
- Spotify (Premium): Spotify Connect + Web Playback SDK; curated playlist shortcuts, now-playing card, play/pause/next/volume by voice. Free account: embed fallback.
- YouTube Music: open curated playlists in controlled kiosk view.
- Local music folder as offline fallback.
- Commands: "Okay music on", "Play Tamil melodies", "Play devotional songs", "Pause", "Next", "Stop". Per-person preferences and birthday songs.

### 5.11 Admin Panel (PIN-protected, LAN only)
Manage family members (name, photo, language, voice speed, birthday), reminders, quiz questions/schedules, photo sources/albums/pending approvals, video/music playlists, night settings, language/voice settings, LLM quotas, backups. Mobile-friendly.

### 5.12 Accessibility / Elder Mode
Large fonts, high contrast, slow speech, one-button operation, minimal screens, always-visible big Snooze/Done.

## 6. Data Model (SQLite)
- family_members(id, name, photo_path, preferred_language, voice_speed, birthday, tone)
- reminders(id, member_id, title, due_at, repeat_rule, priority, voice_message_path, spoken_template, snooze_count, snooze_until, status, created_by, night_mode_enabled)
- quiz_questions(id, language, difficulty, category, question, options, answer)
- quiz_schedules(id, member_id, time, categories, active)
- quiz_scores(id, member_id, question_id, correct, answered_at)
- media_items(id, type, title, source, ref, category, language, approved)
- photos(id, source, album_id, local_path, thumb_path, blur_path, width, height, orientation, taken_at, people, caption, face_focus_json, status, hidden)
- google_accounts(id, email, token_encrypted, refresh_token_encrypted, last_synced_at)
- selected_albums(id, google_account_id, google_album_id, title, weight, active)
- night_settings(enabled, start_time, end_time, photo_brightness, clock_color, dnd_enabled, default_snooze_minutes, max_snooze_count)
- settings(key, value); llm_usage(date, provider, requests, tokens)

## 7. Intent Commands (local router, multilingual)
start/stop photo frame, next/previous/pause photo, videos on/off, music on/off, play <playlist>, pause/resume/next, volume up/down, snooze [N minutes], done, dismiss, create/cancel/list reminders, ask <name> a question, what time is it, good night/wake up. Provide EN/TA/TE phrase tables in editable config; fuzzy matching.

## 8. Non-Functional Requirements
- Boot straight to Photo Frame/Night within ~60s; auto-restart services via systemd; watchdog.
- Reminder dispatch latency < 1s of due time; reminders survive reboot/power loss (persist in SQLite; RTC recommended).
- Fully functional offline except: Google Photos sync, YouTube, Spotify, cloud LLM/TTS fallbacks.
- Privacy: local processing default, no audio retention, mic indicator, tokens encrypted, `.env` secrets 600 perms, Ollama bound to localhost, admin PIN, never expose ports to internet.
- Performance: only one heavy model task at a time; lazy-load models; swap configured (4GB); cache TTS for repeat phrases.
- Logging, backup (nightly DB + settings export to USB/another PC), simple update script.

## 9. Cost Policy
Core features free/local. Optional paid: Spotify Premium (~INR 139/mo), Claude API (usage-based, hard cap, disabled by default), YouTube Premium (not needed). Enforce LLM quotas (daily request limit, monthly cap) with graceful message on exhaustion.

## 10. Project Structure
```
family-companion/
  backend/ (app/, routers/, services/{voice,intent,reminders,photos,google_photos,media,quiz,night,llm,tts,gpio}, models, db, config)
  frontend/ (src/modes/{PhotoFrame,Night,Video,Music,Ask,ReminderAlert,Quiz,Admin}, components, hooks/useWebSocket)
  config/ (intents.yaml, personalities.yaml, settings.yaml)
  scripts/ (install.sh, kiosk.sh, backup.sh)
  systemd/ (backend.service, voice.service, kiosk.service, ollama override)
  docs/
```

## 11. Delivery Phases (agent task order)
1. Scaffold: FastAPI + SQLite schema + React kiosk shell + WebSocket + systemd/kiosk scripts.
2. Photo frame (local folders), clock overlay, orientation handling, blur-contain, EXIF.
3. Reminder engine + TTS queue + spoken name alerts + snooze/done (touch + GPIO buttons).
4. Night Mode (clock, dim photos, DND, brightness schedule).
5. Voice pipeline: wake word, faster-whisper, local intent router (EN/TA/TE), Piper.
6. Ollama+Gemma Q&A, language handling, quotas, optional Claude fallback.
7. Quiz engine, scheduled per-person questions, scoring, birthday mode.
8. YouTube video mode (approved playlists) and local video.
9. Music mode (Spotify Connect/embed, YouTube Music, local).
10. Google Photos Picker sync + cache + face-aware crop pipeline.
11. Admin panel, elder mode, backup, hardening, docs.

## 12. Acceptance Criteria
- Saying "Start photo frame" shows slideshow within 2s; "Okay videos on" opens video mode; both work offline-first for local actions.
- Reminder for "Amma" at set time speaks her name and task; "Snooze 10 minutes" reschedules; survives reboot.
- Night mode shows clock + dim photo + upcoming reminders; button snooze works without voice.
- Questions in English, Tamil, Telugu get answers in the same language (tested with 20 prompts each; record accuracy).
- Portrait and landscape setups both render photos without cropping faces.
- Multiple Google Photos albums selectable and shown from cache offline.
- Random question asked to a specified person at configured time; score recorded.
- No home-automation features; no audio stored; admin protected by PIN.

## 13. Open Questions / Early Spikes
- Test Tamil/Telugu STT accuracy (Whisper size), Gemma output quality, and Piper voice availability; decide cloud TTS/LLM fallback.
- Confirm Pi model/RAM and actual latency; choose gemma3:1b vs 4b.
- Confirm Google Photos Picker flow usability for family; Drive-folder fallback.
- Confirm Spotify Premium availability.
