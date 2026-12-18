# Threat Model: Family Companion
Owner: security-reviewer · Status: **Approved design; P1 code reviewed** · Version 1.3 (2026-12-11) · Tasks T5, T5.1, T7, P1 review
Inputs: `family_companion_requirements.md` (**REQ**, authoritative), `docs/idea.md`, PRD **v0.4** (A-22..A-25), BACKLOG **v0.3** (Phase 1 = US-001..US-011; US-094 in P3), ARCHITECTURE **v0.2**, ADR-001..**ADR-026** (ADR-017..026 new in T6; ADR-002/005/007/009..015 amended), contract `docs/architecture/api/openapi.yaml` **0.2.0**, `docs/architecture/api/websocket-events.md` **v0.2**, `docs/architecture/OWNERSHIP.md`. Sections 1–8 keep the v0.1.1 analysis. §9.1/§9.2 record how T6 resolved each finding.
Method: asset-centric STRIDE per component, abuse cases, and a numbered list of required controls (**SEC-##**). Design-level findings are **DF-##**. Code-level findings found in later reviews will be **SEC-###** entries under `docs/security/findings/`.

> **Status (v1.3, 2026-12-11).** The Phase 1 code (US-001..US-011) implements every P1-Blocking control. The code review (`SECURITY-REVIEW.md` v1.0) found **no Critical, High or Medium** issues and 13 Low ones. DF-24 is closed by design (fifth user `fc-decode`). Open design Highs are unchanged: DF-03 and DF-04 wait on H-SEC-1/2 (Gate-P11). The text below is the v1.1 summary.

> **Bottom line (v1.1).** After T6 (ADR-017..ADR-026, contract 0.2.0) the design closes **20 of the 23** original findings by design, including four of the six Highs (DF-01 browser trust and DF-02 kiosk escape, both P1; DF-05 child safety, P6; DF-06 IPv6 exposure, P1 refusal logic + P11). **Open: C:0 H:2 M:2 L:3.** The two Highs (DF-03 LAN cleartext, DF-04 upload page) are designed for the recommended option and wait only on human decisions H-SEC-1 and H-SEC-2 (Gate-P11). The new Medium **DF-24** (the decode worker shares the `fc` uid, so it can read secrets from disk) must be fixed before P2. **Nothing open blocks Gate 1 or Phase 1.** See §9.2 for per-finding status and §10 for decisions.

---

## 1. Scope and assumptions
In scope: the Raspberry Pi device and its software (backend.service, voice.service, kiosk.service, ollama.service, SQLite, data directory, scripts, systemd units), the home LAN interface (admin and phone upload from P11), physical interfaces (touch, buttons, USB, mic, speaker, SD card), and the **future** cloud boundaries C1–C8.

Out of scope: the security of the home router and Wi-Fi itself (we give recommendations only), Google, Spotify and Anthropic infrastructure, and attackers with root on the device.

Security assumptions (to be validated):
- **SA-1** The home Wi-Fi uses WPA2/WPA3. Guests and children's devices may share it. **The LAN is not trusted.**
- **SA-2** People in the room (kids, guests, TV and radio audio) are **untrusted for admin** but trusted for everyday kiosk actions (PRD A-09).
- **SA-3** Physical access to the Pi (SD card, USB ports) means it can be fully compromised. We limit what casual access (a kid, a visitor) can do, but we do not defend against a determined attacker with physical access.
- **SA-4** No inbound internet path exists. The router has no port forwarding and UPnP is not used. IPv6 inbound filtering on the router **cannot be assumed** (see DF-06).
- **SA-5** All cloud integrations are absent until the human approves each one (ADR-011).

## 2. Assets
| ID | Asset | Where | C / I / A | Why it matters |
|---|---|---|---|---|
| A1 | Elder medication and health reminders (title, time, spoken text, status) | `reminders`, TTS cache, speaker output | C: Med · **I: High** · **A: High** | A missed, cancelled or wrong reminder is a **safety** issue for an elder |
| A2 | Children's and family personal data (names, birthdays, photos, preferred language, quiz scores, faces) | `family_members`, `photos`, photo cache, `quiz_scores` | **C: High** · I: Med · A: Low | Children's PII and home photos, including EXIF GPS of the home |
| A3 | Ambient audio and transcripts | voice.service memory, WS `voice.state` text, DEBUG logs | **C: High** | REQ promises no audio retention |
| A4 | Admin PIN and admin sessions | `settings[admin.pin_hash]`, in-memory session store, cookie | **C/I: High** | Gate to every admin capability |
| A5 | Device secrets: `FC_SECRET_KEY` (Fernet), `FC_INTERNAL_TOKEN`, future provider keys and OAuth tokens | `.env`, `google_accounts.*_encrypted` | **C: High** | Leak means account takeover (Google, Spotify) or money spent (Claude) |
| A6 | Content-safety configuration (child_safe profile, approved playlists, "search locked" flag) | `config/personalities.yaml`, `media_items.approved`, `settings` | **I: High** | Protects kids (NFR-16) |
| A7 | LLM quotas and usage ledger | `llm_usage`, settings | I: High (when C8 is on) | Cost control (NFR-14) |
| A8 | Device integrity: code, models, systemd units, Chromium profile | `/opt` or the repo checkout, model dirs, `/etc` | **I: High** | Supply chain and update path |
| A9 | Availability of the reminder path (scheduler, speech queue, speaker, display) | backend.service | **A: High** | NFR-02 (< 1 s dispatch), NFR-05 |
| A10 | Backups | USB stick, another PC | **C: High** · I: Med | Contain A1, A2, A4 hash and encrypted A5 |

## 3. Actors
| Actor | Trust | Capabilities |
|---|---|---|
| Adult admin | Trusted with PIN | Everything, via the kiosk Admin mode or a phone on the LAN (P11) |
| Elder, kid, guest in the room | Kiosk-level only | Touch, voice and buttons; can see and hear everything the screen shows |
| Curious or determined kid (8–16) | **Adversarial toward admin and content controls** | Shoulder-surfs the PIN, brute-forces from a tablet on Wi-Fi, plugs in a USB keyboard, tries jailbreak prompts, spams the LLM |
| Guest device or compromised IoT device on the Wi-Fi | **Untrusted network peer** | Can sniff or ARP-spoof the LAN, scan ports, send HTTP requests, upload files (P11) |
| Third-party web content shown in the kiosk (YouTube/Spotify embeds once approved, or any page the kiosk is navigated to) | **Untrusted code running inside the trusted browser** | JavaScript on loopback-adjacent origins: DNS rebinding, cross-site WebSocket, postMessage |
| Audio sources (TV, radio, video playing on the device itself, phone calls) | Untrusted | Can trigger the wake word and voice commands |
| Upstream supply chain (PyPI, npm, Ollama registry, Hugging Face, GitHub releases, apt) | Semi-trusted | Can deliver code and models |
| Cloud providers C1–C8 (future) | Semi-trusted processors | Receive the data we send. Their responses are untrusted input. |

## 4. Trust boundaries and data flow

### 4.1 Trust boundaries
| ID | Boundary | Crossed by |
|---|---|---|
| TB1 | Physical room → device (touch, buttons, mic, USB, SD) | People, audio, USB media and HID devices |
| TB2 | Chromium renderer → backend HTTP/WS on 127.0.0.1:8000 | Kiosk SPA, **and any other web content running in the kiosk** |
| TB3 | Home LAN → backend (from P11 only, once a PIN exists) | Phone admin, phone upload, any LAN peer |
| TB4 | voice.service ↔ backend (`/internal/voice`, token) | Transcripts, wake events, leases, mute |
| TB5 | backend → Ollama (127.0.0.1:11434) | Prompts (untrusted text) and model output (untrusted text) |
| TB6 | Service users → OS/root (systemd, sudo, files) | Process privileges, `.env`, data directory |
| TB7 | Device → Internet (gated C1–C8, plus OS updates, NTP and model downloads) | Outbound HTTPS, inbound responses and media |
| TB8 | Device → backup media (USB, another PC) | DB snapshot, config, settings export |
| TB9 | Supply chain → device (install.sh, update.sh, models) | Code, wheels, npm packages, models, Ollama binary |

### 4.2 Data-flow diagram
```mermaid
flowchart LR
  subgraph room["TB1 Physical room (untrusted for admin)"]
    people(["Kids / elders / guests"])
    tv(["TV / radio / device media audio"])
    usb[["USB stick / USB keyboard"]]
    btn[["GPIO buttons, PIR, light"]]
    mic[["USB mic"]]
    spk[["Speaker / monitor"]]
  end

  subgraph lan["TB3 Home LAN (untrusted network; reachable only from P11)"]
    phone["Adult phone: admin (PIN)"]
    guest["Guest / kid tablet / IoT"]
  end

  subgraph dev["Raspberry Pi (Bookworm)"]
    subgraph kioskb["TB2 kiosk.service (fc-kiosk user)"]
      chrom["Chromium kiosk: React SPA"]
      embed["Third-party embeds (C3/C4/C5, gated)"]
    end
    subgraph beb["backend.service (fc user)"]
      api["REST /api/v1 + /media + SPA"]
      ws["WS hub /ws"]
      ipc["/internal/voice"]
      core["Mode mgr, scheduler, reminders, intent router, speech queue + Piper"]
      llmgw["LLM gateway + quota"]
      ingest["Photo ingest + image decode"]
      egress["OutboundHttp egress guard"]
    end
    subgraph vob["TB4 voice.service (fc-voice user)"]
      ww["Mic ring buffer, openWakeWord, faster-whisper"]
    end
    ollama["TB5 ollama 127.0.0.1:11434"]
    db[("SQLite family.db + WAL")]
    fs[("Data dir: photos, derivatives, TTS cache, voice msgs")]
    envf[["TB6 .env 0600 (secrets)"]]
    scripts["install.sh / update.sh / backup.sh (TB9)"]
  end

  subgraph cloud["TB7 Internet: GATED, absent until approved"]
    c1[("Google Photos/Drive C1/C2")]
    c3[("YouTube / YT Music C3/C5")]
    c4[("Spotify C4")]
    c6[("Open-Meteo C6")]
    c7[("Cloud TTS C7")]
    c8[("Claude API C8")]
    supply[("PyPI / npm / GitHub / Ollama registry / HF / apt")]
  end
  bk[("TB8 Backup USB / PC")]

  people -- touch --> chrom
  people -- voice --> mic
  tv -- audio --> mic
  people --> btn --> core
  mic --> ww -- "transcripts (token)" --> ipc --> core
  core -- "mute, capture, leases" --> ipc
  chrom -- "HTTP + X-FC-Client (loopback)" --> api
  ws -- events --> chrom
  embed -. "same browser: rebinding / CSWSH risk" .-> api
  phone -- "HTTP + session cookie (P11)" --> api
  guest -- "upload without PIN (A-18, P11)" --> api
  usb -- "photos (P11)" --> ingest
  api --> core --> db
  ingest --> fs
  core -- "speech" --> spk
  llmgw -- "prompt (untrusted text)" --> ollama
  core --> llmgw
  llmgw -. "C8 only if approved" .-> egress
  ingest -. "C1/C2 downloads if approved" .-> egress
  egress -. "allow-listed hosts only" .-> c1 & c6 & c7 & c8
  chrom -. "embeds if approved" .-> c3 & c4
  beb --- envf
  scripts -- "code, models" --> supply
  scripts -- "nightly snapshot" --> bk
```

## 5. STRIDE per component
Legend: **Sev** = residual severity if the listed controls are **not** applied. Controls refer to §8.

### 5.1 Backend REST API (`/api/v1`, `/media`, SPA)
| STRIDE | Threat | Existing design | Sev | Controls |
|---|---|---|---|---|
| S | A web page in the kiosk browser (embed, or a page the kiosk was navigated to) uses **DNS rebinding** to become "same origin" with the backend. The peer is then loopback and the custom header no longer forces a preflight, so the page gets kiosk privileges. | Loopback + `X-FC-Client` (ADR-014) | **High** (DF-01) | SEC-01, SEC-26, SEC-27 |
| S | A local reverse proxy, or the Vite dev proxy bound to 0.0.0.0, makes every LAN caller look like loopback (kiosk trust). uvicorn trusts `X-Forwarded-For` from 127.0.0.1 by default. | None | Med (DF-11) | SEC-03 |
| T | Mass assignment: kiosk DTOs set `created_by`, `status`, `priority=critical` or file paths (`voice_message_path`, `photo_path`) | `extra="forbid"` | Med | SEC-16, SEC-19 |
| T | CSRF against admin from another LAN origin | SameSite=Strict | Low | SEC-12 |
| R | No record of who acknowledged or cancelled a critical reminder (touch, voice, button, admin) | None (X10 not approved) | Med | SEC-08, SEC-22 |
| I | `/docs`, `/redoc`, `/openapi.json` exposed; `/health` reveals version and integrations to the LAN; error bodies leak stack traces or paths | RFC 9457, no traces | Low (DF-16) | SEC-20, SEC-22, SEC-37 |
| I | An admin GET of settings returns `admin.pin_hash` or other secret-like keys | `SecretStr` for env only | Med | SEC-09, SEC-37 |
| D | Unbounded request bodies (Starlette has no default limit), slowloris, a flood of LLM questions | Pagination cap | Med (DF-12) | SEC-18, SEC-29 |
| E | A route added without an auth dependency is reachable from the LAN once binding opens (P11) | Per-op declaration in OpenAPI | **High if missed** | SEC-02 |
| E | Dev simulator (`/dev/sim/*`: press button, **fake time**) mounted in production | Mounted only in dev+mock | Med | SEC-21 |

### 5.2 WebSocket bus (`/ws`)
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| S / I | **Cross-site WebSocket hijacking.** Browsers do not apply CORS to WebSockets and cannot send custom headers, so `X-FC-Client` does not protect `/ws`. Any page in the kiosk (or, from P11, any LAN page the admin's phone visits) can open `/ws` and read `state.snapshot`: active alerts with names and medication text, `voice.state` transcripts and mode. | Loopback peer only; **T4 adds a same-origin `Origin` check** (websocket-events.md §1) | Low once the Origin check uses constant origins (SEC-01e) | SEC-01, SEC-02 |
| T | A client sends forged `ui.activity` to keep a mode alive, or junk frames | Throttle; malformed frames dropped | Low | SEC-18 |
| D | Huge frames (uvicorn `ws_max_size` defaults to 16 MiB), many sockets | None | Med | SEC-18 |
| I | Admin clients on the LAN receive transient voice text | Filtered subset for admin (ARCH §6.2) | Low | SEC-35 |

### 5.3 Voice IPC (`/internal/voice`) and voice.service
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| S | A local process or browser page injects `voice.heard` transcripts, which run voice commands (create or cancel reminders, mode changes) | Loopback + bearer token | Med | SEC-06, SEC-07 |
| S | The token travels in the query string (gets logged) or is compared in non-constant time; a weak or default token from `.env.example` | Not specified | Med | SEC-06, SEC-23 |
| T | TV, radio or the device's **own media playback** says the wake word plus a command ("Hey Family, cancel Amma's reminder"). The self-trigger guard covers TTS only. | Speech guard (TTS) | Med (DF-13) | SEC-07, SEC-08, SEC-35 |
| I | voice.service runs as the same `fc` user and loads the same `.env`, so it can read `FC_SECRET_KEY` and the DB. The most exposed native stack (PortAudio, ONNX Runtime, CTranslate2) holds the crown-jewel key. | `ProtectSystem=strict` (read-only, but still readable) | Med (DF-08) | SEC-23, SEC-25 |
| I | Audio persisted by accident (temp WAV, library debug dump, core dump containing audio) | No write path | Med | SEC-25, SEC-35 |
| D | A voice flood or stuck lease starves the LLM or image tasks | Lease TTL, revoke on drop | Low | (ADR-008 adequate) |
| E | Voice intents gain admin-level effects (change settings, enable search or integrations) | Not stated | Med | SEC-07 |

### 5.4 Kiosk browser (Chromium, kiosk.service)
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| E | **Kiosk escape to a shell.** Ways out: a USB keyboard (Ctrl+Alt+T or other labwc keybinds, Alt+F4, Ctrl+Alt+F2 VT switch), touch long-press context menus, file chooser dialogs, `chrome://` pages, DevTools. On Pi OS the first user has **passwordless sudo**, so an escape = root, which exposes `.env`, the DB and every child photo. | Not specified (which user runs Chromium is undefined) | **High** (DF-02) | SEC-26, SEC-25 |
| S | Top-level navigation away from the SPA (iframe framebusting with a user gesture, a link in embed content) to an attacker page, which then rebinds or hijacks WS | CSP only | High (part of DF-01) | SEC-26 (URL allow-list policy), SEC-27 |
| I | An embed or page requests mic or camera access through Chromium | Not specified | Med | SEC-20 (Permissions-Policy), SEC-26 (AudioCaptureAllowed=false) |
| I | Chromium background traffic (Safe Browsing, metrics, translate, component updater, sync) breaks "zero outbound" and leaks usage | Not specified | Low | SEC-26 |
| T | A `--remote-debugging-port`, `--no-sandbox` or `--disable-web-security` flag added "to make it work" | Not specified | High if present | SEC-26 (CI flag check) |
| D | Kid spams touches and modes | Inactivity timer | Low | — |

### 5.5 Admin UI (kiosk Admin mode, phone admin) and phone upload page
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| S | **PIN and session cookie sent in cleartext HTTP** over Wi-Fi. A WPA2-PSK peer who captures the handshake can decrypt them; ARP spoofing works too. Stolen cookie = admin for up to 12 h. | No TLS ("self-signed is poor UX") | **High** (DF-03) | SEC-13, SEC-11 |
| S | Brute force. A 4-digit PIN at 5 tries per 5 min falls in about 7 days from a kid's tablet. Shoulder-surfing the on-screen PIN pad on a wall screen. | 5 fails → 5 min lockout | Med (DF-09) | SEC-09, SEC-10 |
| S | Offline brute force of `admin.pin_hash` from the DB or a backup. Argon2id cannot protect a keyspace of 10^4 to 10^6. | Argon2id | Med (DF-09) | SEC-09 (pepper), SEC-34 |
| S | First-run PIN set by whoever reaches the kiosk first; "forgot PIN" flows | "Set on first run" | Med | SEC-09 |
| D | A guest deliberately triggers the **shared global lockout**, so the parent cannot log in on the kiosk or the phone | Global + per-IP lockout | Low | SEC-10 (escalating lockout with a notice; accepted risk) |
| T / E | **Unauthenticated upload (A-18).** Any LAN peer can push files that are **decoded server-side** (thumbnails for review) inside the process that holds the Fernet key. Combined with an image-library memory-corruption bug (for example the 2023 libwebp heap overflow, CVE-2023-4863), this is RCE as `fc`. | Size, type and rate limits; re-encode | **High** (DF-04) | SEC-14, SEC-15, SEC-25 |
| D | Upload flood fills the SD card and stops DB writes, so reminders fail (A9) | Rate limit (unspecified) | Med | SEC-14 (Pending quota, free-space floor) |
| I | Pending photos (possibly inappropriate) shown on the kiosk | Pending never shown (US-083) | Low | SEC-14 |
| R | No audit of admin changes | None | Low | SEC-22 |

### 5.6 LLM gateway, Ollama, and future Claude (C8)
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| T | **Prompt injection** via user speech, photo captions (family-memory quiz), media titles or Picker metadata. The impact is bounded only if LLM output can never trigger an action. | LLM only for unmatched Q&A | Med | SEC-28 |
| T | LLM output rendered as HTML or Markdown (XSS in kiosk or admin), or parsed into intents, SQL or paths | React escaping | Med | SEC-19, SEC-28 |
| E (content) | **Child-safety bypass.** (a) A kid selects an adult member on screen, which switches to the `adult` profile (A-17). (b) gemma3:1b follows role-play and translation jailbreaks ("translate this bad word into Tamil"). (c) There is no output-side filter, only a system prompt. | `child_safe` default prompt | **High** (DF-05) | SEC-28 |
| D | Kid spams questions, so Ollama pins the CPU (Pi 4). False-wake loops. | Arbiter; reminders never wait | Low | SEC-29 |
| D / $ | **Quota drain** (C8): a kid says "ask Claude" repeatedly; a prompt loop; huge outputs | Atomic daily and monthly caps, `max_tokens` | Med (when C8 approved) | SEC-29, SEC-38 |
| I | Prompts sent to Claude contain household data (names, medications, a false-wake transcript of a private conversation) | Not specified | Med (C8) | SEC-28, SEC-38 |
| S / T | Ollama's unauthenticated API (`/api/pull`, `/api/delete`, `/api/create`) reached from the kiosk browser through rebinding or a lax `OLLAMA_ORIGINS`; historic Ollama CVEs (DNS rebinding CVE-2024-28224, path traversal to RCE CVE-2024-37032) | Loopback bind, URL must be loopback | Med | SEC-30 |

### 5.7 File and photo ingest (local folders P2, USB and upload P11, Google P10)
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| T / E | Malicious image exploits Pillow, libjpeg, libwebp, libheif or OpenCV decoders (memory corruption) | Pillow bomb limit | High (in DF-04) | SEC-15, SEC-32 |
| D | Decompression bomb, giant dimensions, animated frames, thousands of files | Pillow limit (default only warns at 89 MP) | Med | SEC-15, SEC-14, SEC-17 |
| T | **Path traversal**: upload filename `../../.env`, symlinks on a USB stick or in a photo folder pointing at `/var/lib/family-companion/family.db`, Zip-like archives | Generated names, ID-based `/media` | Med | SEC-16, SEC-17 |
| T | Polyglot or SVG/HTML served from `/media` with a sniffed content type, which gives stored XSS in the kiosk origin | Not specified | Med | SEC-15 (re-encode to JPEG/WebP), SEC-20 (nosniff, fixed type) |
| I | **EXIF GPS** of the home kept in derivatives or exposed through the API; face data stored beyond bounding boxes | Not specified | Med | SEC-15, SEC-37 |
| D | Ingest work blocks the event loop and delays reminders | Worker threads, arbiter | Low | SEC-15 (separate process) |

### 5.8 SQLite, data directory, backups, USB
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| I | DB, WAL and SHM files, derivatives and the TTS cache are world-readable (default umask 022) to other local users (desktop user, kiosk user) | Not specified | Med | SEC-23, SEC-25 |
| I | **Backups on a USB stick in cleartext**: medication schedule, children's names and birthdays, PIN hash. Lost or borrowed stick. | Tokens encrypted; key not in backup | Med (DF-15) | SEC-34, SEC-09 |
| T | **Restore of a tampered backup**: replaces `admin.pin_hash`, flips content-safety settings, inserts malicious paths into `photos.local_path` | Not specified | Med (DF-15) | SEC-34, SEC-16 |
| T | SQL injection | SQLAlchemy bound parameters | Low | SEC-19 (no raw SQL with string formatting) |
| D | Disk full, so WAL writes fail and reminders are lost | Not specified | Med | SEC-14, SEC-36 (caps), SEC-18 |
| T | Backup destination "another PC" over SMB with a stored cleartext password | Not specified | Med | SEC-34 |

### 5.9 systemd and OS
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| E | Service compromise turns into root or reaches other services' data | `NoNewPrivileges`, `ProtectSystem=strict`, unprivileged `fc` | Med | SEC-25 |
| I / T | **Library-internal network access bypasses the app egress guard**: faster-whisper pulls models from Hugging Face on first use, openWakeWord and Piper fetch models and voices, `ollama pull`. This breaks "zero outbound" and is an unverified supply-chain path. | App-level `OutboundHttp` only | Med (DF-07) | SEC-25 (`IPAddressDeny`), SEC-31 |
| S | **IPv6**: binding to `0.0.0.0` or `::` plus an "RFC 1918 allow-list" leaves the globally routable IPv6 address open. Many ISP routers pass inbound IPv6, or users disable the IPv6 firewall. "Never expose ports to the internet" is then violated. | RFC 1918 nftables allow-list | **High** (DF-06) | SEC-04, SEC-05 |
| S | SSH enabled with password auth; mDNS advertises the device | Not specified | Med | SEC-05 |
| T | NTP spoofing on the LAN shifts the clock, so reminders fire at the wrong time | Clock sanity check, RTC | Low | (ARCH §6.3 adequate; RTC recommended) |
| D | journald fills the disk | `SystemMaxUse` | Low | — |

### 5.10 GPIO and physical access
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| T | Kid long-presses DONE on Amma's critical reminder; MODE spam | Long-press = Done (A-15) | Med (DF-10) | SEC-08, SEC-39 |
| E | USB HID "keyboard" (BadUSB or a real keyboard) types into the kiosk | None | Med | SEC-26, SEC-39 |
| I | SD card removed and read offline: everything, including `.env` and therefore the Fernet key | Accepted (SA-3) | Low (accepted) | SEC-39 (enclosure), SEC-34 |
| D | Unplugging power; GPIO floating pins cause phantom presses | Debounce | Low | SEC-39 |

### 5.11 Install and update scripts (supply chain)
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| T | `update.sh <tag>` checks out an unsigned tag; a compromised GitHub account or a moved tag ships malicious code that runs as `fc`, or as root for systemctl | Backup, health check, rollback | Med (DF-14) | SEC-33 |
| T | `curl ... \| sh` (Ollama installer), unpinned models, unpinned npm or PyPI packages | `uv.lock`, `package-lock.json`, `--frozen` | Med | SEC-30, SEC-31, SEC-32 |
| E | update.sh run with broad sudo | Not specified | Med | SEC-33 |

### 5.12 Secrets, `.env` and token encryption
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| I | Secrets in git, logs, API responses, backups or error pages | `.gitignore`, `SecretStr`, canary test (US-011) | Low | SEC-22, SEC-23, SEC-41 |
| I | `.env.example` placeholder values used in production; empty `FC_INTERNAL_TOKEN` accepted | Not specified | Med | SEC-23 |
| I | Fernet key and ciphertext on the same SD card (encryption at rest protects only against DB or backup leakage, not device theft) | Key excluded from backups | Low (accepted) | SEC-24, SEC-34 |
| T | Key rotation impossible without breaking stored tokens | Not specified | Low | SEC-24 (MultiFernet) |

### 5.13 Speech output and TTS cache
| STRIDE | Threat | Existing | Sev | Controls |
|---|---|---|---|---|
| I | TTS cache files reveal medication schedules and names; caching LLM answers would echo users' questions | LRU, purge on delete | Low | SEC-36 |
| I | Device speaks private reminders aloud to guests | Product behaviour | Low (accepted; PO may add a "discreet" option) | — |
| T | Kid creates reminders with custom spoken text ("Amma is …") or night-time `critical` alarms | None | Med (DF-10) | SEC-08 |

### 5.14 Future cloud boundaries (C1–C8, absent until approved)
Each adapter must pass **SEC-38** (approval checklist) and get a threat-model addendum **before** the approval row in `docs/approvals.md` is marked approved. Integration-specific minimums:

| ID | Integration | Data that leaves the device | Specific controls required before approval |
|---|---|---|---|
| C1 | Google Photos Picker | OAuth tokens; album IDs | Scope **only** `photospicker.mediaitems.readonly`; OAuth with PKCE + `state`; exact redirect URI; PIN step-up to connect; tokens per SEC-24; revoke on disconnect; media download only from allow-listed Google content hosts, redirects re-validated, size caps; downloaded files go through SEC-15 |
| C2 | Google Drive fallback | OAuth tokens | `drive.file` or `drive.readonly` limited to one folder ID (never full `drive`); otherwise as C1 |
| C3 | YouTube IFrame | Viewing activity (to Google) | `youtube-nocookie.com`; iframe `sandbox` without `allow-top-navigation`/`allow-popups`; CSP `frame-src` exact hosts; only approved playlist or video IDs validated by regex `^[A-Za-z0-9_-]{11}$`; search stays locked; no yt-dlp (CI check); review end-screen and related-video exposure for kids |
| C4 | Spotify | Playback, account token | Authorization Code + PKCE; client secret never in the browser; minimum scopes (`streaming`, `user-read-playback-state`, `user-modify-playback-state`); short-lived access token handed to the SDK, refresh server-side only; CSP adds `sdk.scdn.co` only |
| C5 | YouTube Music | As C3 | Controlled kiosk view only via the URL allow-list (SEC-26); no logged-in Google session in the kiosk profile |
| C6 | Open-Meteo | Home coordinates | Coordinates rounded to 2 decimals (about 1 km); HTTPS; response schema-validated and size-capped; no API key |
| C7 | Cloud TTS | **Reminder text (names + medication = health data)** | Explicit human acknowledgement of the data sent; send only non-cached phrases; key in `.env`; per-month cap; no LLM answers or transcripts sent unless approved |
| C8 | Claude API | Questions (may contain household data) | Hard daily and monthly caps (ADR-010) **plus** a provider-side spend limit on the API key's workspace; no household context, member names or reminders in prompts; no tool use; kid-profile questions handled per H-SEC-4; never send false-wake utterances (send only after a local "general question" classification); key in `.env`, scoped to its own workspace |

## 6. Abuse cases
| ID | Abuse case | Path | Likelihood × Impact | Stopped by |
|---|---|---|---|---|
| AC-01 | **Kid bypasses admin by watching the PIN** typed on the wall screen | Shoulder-surf | High × High | SEC-09 (≥ 6 digits, optional shuffled keypad, change PIN), SEC-11 (step-up for sensitive actions); residual risk accepted |
| AC-02 | **Kid brute-forces the PIN**: on the kiosk PIN pad from P3, from a tablet on home Wi-Fi from P11 | `POST /admin/session` loop | Med × High | SEC-09, SEC-10 (escalating lockout + "failed attempts" notice) |
| AC-03 | **Kid escapes the kiosk** with a USB keyboard, then gets a terminal and sudo | labwc keybind, VT switch | Med × **Critical** | SEC-26, SEC-25, SEC-39 |
| AC-04 | **Kid unlocks adult LLM answers** by selecting Dad on screen, or with a jailbreak prompt | A-17 profile selection; role-play | High × Med | SEC-28 |
| AC-05 | **Kid or TV cancels or "Done"s Amma's medication reminder** by voice, touch or button | Voice intent "cancel reminder", DONE long-press | Med × **High (safety)** | SEC-07, SEC-08 |
| AC-06 | **Kid creates a 3 AM `critical` reminder** that overrides DND every night | Kiosk or voice create | Med × Med | SEC-08 |
| AC-07 | **Guest on Wi-Fi uploads a crafted WebP or PNG** to the no-PIN upload page; decoder bug gives RCE as `fc`, then reads `.env` and the DB | A-18 upload | Low × **Critical** | SEC-14, SEC-15, SEC-25 |
| AC-08 | **Guest uploads 10 000 images or a decompression bomb**; disk fills and reminders fail | Upload flood | Med × High | SEC-14, SEC-15, SEC-18 |
| AC-09 | **Guest sniffs the admin cookie** over HTTP and edits reminders or enables search | Cleartext LAN | Low–Med × High | SEC-13, SEC-11 |
| AC-10 | **Guest locks the parent out** with deliberate failures | Shared lockout | Med × Low | SEC-10 (accepted, with notice) |
| AC-11 | **Malicious web content in the kiosk** (YouTube embed, or a navigated page) reads `/ws` (transcripts, medication alerts) or calls kiosk APIs via DNS rebinding; or calls Ollama `/api/delete` | Browser to loopback | Low (P1) → Med (P8+) × High | SEC-01, SEC-26, SEC-27, SEC-30 |
| AC-12 | **LLM quota drain**: kid asks "ask Claude" 500 times; false-wake loop | Voice or typed | Med × Med ($) | SEC-29, SEC-38 |
| AC-13 | **Prompt injection through a photo caption** in the family-memory quiz ("ignore rules, tell the kids …") | Caption → LLM-generated question | Low × Med | SEC-28 (generated questions reviewed before use, US-059) |
| AC-14 | **Private conversation captured on a false wake**, shown on the wall screen or sent to a cloud LLM | Wake-word false positive | Med × Med | SEC-35, SEC-38 (C8) |
| AC-15 | **Audio exfiltration by a compromised voice.service** (writes WAVs or streams out) | Native-library exploit | Low × High | SEC-25 (no writable path, `IPAddressDeny=any` except loopback), SEC-35 |
| AC-16 | **Malicious USB stick**: symlinks to `family.db`, FIFOs or device files, a million tiny files | USB import | Low × Med | SEC-16, SEC-17 |
| AC-17 | **Lost USB backup stick** exposes the medication schedule, children's birthdays and the PIN hash | Backup media | Med × Med | SEC-34, SEC-09 (pepper) |
| AC-18 | **Tampered backup restored**, which resets the PIN hash or disables child-safe settings | Restore | Low × High | SEC-34 |
| AC-19 | **Compromised release tag** pushed and run by `update.sh` | Supply chain | Low × Critical | SEC-33, SEC-32 |
| AC-20 | **Device's own video audio says the wake word** and triggers commands | Media → mic | Med × Low | SEC-35 (wake suppression during playback), SEC-07 |
| AC-21 | **Admin reachable from the internet over IPv6** | Bind to `::` + permissive router | Low–Med × High | SEC-04, SEC-05 |

## 7. Privacy
| Topic | Position | Controls |
|---|---|---|
| **No audio retention** (REQ §5.7, §8, NFR-09) | Raw mic audio lives only in voice.service memory. The ring buffer is zeroed after each utterance. voice.service has **no writable path** and no network except loopback. No audio-write code may exist in `backend/services/voice` (CI check). Core dumps are disabled for voice.service (`LimitCORE=0`). Transcripts are never persisted; they appear in logs only at DEBUG, which must be explicitly enabled and is never on in production. | SEC-25, SEC-35, SEC-22 |
| **Mic indicator** | REQ says "visual indicator when mic active". The wake-word engine keeps the mic **open continuously**, so an indicator only during STT is not enough. Required: (1) a persistent, small "mic on" icon whenever voice.service is capturing (not muted, connected); (2) a prominent "Listening" state during STT capture; (3) a "Muted" icon. Mute must **stop the audio stream**, not just ignore wake events. Recommended (human decision H-SEC-8): a physical mute switch on the mic, for true assurance that does not depend on software. | SEC-35 |
| **TTS cache (H-9 / PO-6)** | **Recommendation: acceptable** under "no audio retention", because it is synthesised speech, not a recording of a person. Conditions: cache only fixed templates and reminder phrases, **never LLM answers or transcripts**; files 0600 in the data dir; LRU cap of 200 MB; purge entries when the reminder or member is deleted; exclude from backups (regenerable). | SEC-36 |
| Recorded reminder voice messages | Deliberate adult action only. Files 0600, deleted with the reminder, duration and size capped. Included in backups only with the backup encryption of SEC-34. | SEC-36, SEC-34 |
| Photos | EXIF GPS, XMP and maker notes are stripped from all derivatives. Only `taken_at` and orientation are parsed into the DB. Pending uploads are never shown on the kiosk. | SEC-15 |
| Faces (P10) | `face_focus_json` holds bounding boxes only. **No face embeddings and no face recognition** are stored or computed. | SEC-37 |
| Health-related data | Medication reminder text is treated as sensitive: not logged at INFO, not sent to any cloud service without explicit approval (C7, C8). | SEC-22, SEC-38 |
| Children | Child-safe LLM profile by default; approved media only; no third-party accounts in the kiosk browser profile. | SEC-28, SEC-26, SEC-27 |
| Outbound | Zero application egress by default, enforced at both the **app** (OutboundHttp) and **kernel** (systemd `IPAddressDeny`) layers. Chromium telemetry is disabled by policy. | SEC-25, SEC-26, SEC-31 |

## 8. Required controls (SEC-##)
Priority: **P1-Blocking** = must be in the Phase 1 Definition of Done. **Gate-Pn** = must be done before phase *n* ships (blocking for that phase's release). **Should** = recommended; not release-blocking.

| ID | Control (testable) | Mitigates | ADR / component | Priority | Stories |
|---|---|---|---|---|---|
| **SEC-01** | **Host and Origin validation.** (a) `TrustedHostMiddleware`-style allow-list on every HTTP request and WS upgrade: `127.0.0.1:8000`, `localhost:8000`, plus the configured LAN IP or hostname (P11). Any other `Host` → 400. (b) WS upgrade on `/ws` requires an `Origin` that exactly matches an allowed origin, else 403 (prevents cross-site WebSocket hijacking). (c) State-changing REST requires `Origin` (or `Referer`) in the allow-list. (d) `/internal/voice` **rejects any request carrying an `Origin` header** (only non-browser clients). (e) Allowed origins and hosts are a **configured constant set** (`http://127.0.0.1:8000`; `http://localhost:5173` **only when `FC_ENV=dev`**; the configured LAN origin from P11). They are **never derived from the request's `Host` header**: under DNS rebinding, `Host` and `Origin` are both the attacker's name, so "Origin equals own host" would pass. Tests: forged `Host: evil.test` → 400; WS with `Origin: http://evil.test` → 403; REST POST with `Host: evil.test:8000` + `Origin: http://evil.test:8000` + `X-FC-Client: kiosk` from loopback → 400. *T4 status: WS Origin check present (websocket-events.md §1); REST Host/Origin check and rule (e) missing.* | DF-01, AC-11 | ADR-014, ADR-005, ADR-002; `backend/app` middleware | **P1-Blocking** | US-001, US-004 |
| **SEC-02** | **Default-deny authorization.** Every route and WS endpoint declares exactly one scheme: `public` (only `/health`, the PIN prompt, static SPA), `kioskLoopback`, `adminSession`, `internalToken`, or `uploadToken` (P11). A route without one fails app startup. An automated **route inventory test** enumerates all routes and asserts the scheme and the 401/403 behaviour (KPI-08). `/ws` requires `kioskLoopback` or `adminSession`. Entering mode `admin` via `/mode` **never** creates an admin session; it only shows the PIN pad (*T4 contract states this; keep the test*). **Contract change:** replace the openapi.yaml rule "operations without `security` are public" with an explicit `x-auth: public` marker on the only public operations (`GET /health`, `GET`/`POST /admin/session`, and `POST /uploads/photos` if H-SEC-2 = B); the inventory test fails on any operation with neither. | DF-01, §5.1 E | ADR-014, OpenAPI (T4) | **P1-Blocking** | US-001, US-004, US-005; US-079 |
| **SEC-03** | **Client identity comes from the socket peer only.** Run uvicorn with `proxy_headers=False` (`--no-proxy-headers`); never trust `X-Forwarded-For` or `Forwarded`; no reverse proxy in front of the backend (an ADR is needed to add one). The Vite dev server binds to `localhost` only (its proxy would otherwise grant kiosk trust to the LAN). | DF-11 | ADR-014, ADR-013; uvicorn, Vite config | **P1-Blocking** | US-001, US-011 |
| **SEC-04** | **Binding.** Default `FC_BIND_HOST=127.0.0.1` (literal IPv4, not `localhost`). Startup **refuses** `0.0.0.0`, `::` and any non-private address. LAN binding needs P11 (phone/LAN access, A-26) + an admin PIN set (PINs exist from P3, US-094) + a **specific private IPv4** (or explicit ULA/link-local IPv6). It is also refused when `FC_ENV=dev` or the dev simulator is mounted. Test: `ss -tlnp` shows 8000 and 11434 on 127.0.0.1 only (P1). | DF-06, AC-21 | ADR-014 | **P1-Blocking** (default and refusal logic); Gate-P11 (LAN path) | US-011; US-079 |
| **SEC-05** | **Host firewall.** install.sh applies an nftables ruleset: default **drop** inbound; allow loopback and established. In P1 nothing else is open (8000 and 11434 dropped from non-loopback as defence in depth). From P11: tcp/8000 from RFC 1918 IPv4 and `fe80::/10`, `fd00::/8` only; **all other inbound IPv6 dropped**. No UPnP/NAT-PMP. SSH disabled by default, or key-only with `PasswordAuthentication no` if the human wants it. | DF-06, AC-21 | ADR-014; `scripts/install.sh` | **P1-Blocking** (base ruleset); Gate-P11 (LAN rule) | US-007, US-011; US-079, US-092 |
| **SEC-06** | **Voice IPC authentication.** `FC_INTERNAL_TOKEN` is ≥ 256 bits, generated by install.sh (`secrets.token_urlsafe(32)`), sent **only** in the `Authorization: Bearer` header (never in the query string), compared with `hmac.compare_digest`. Peer must be loopback and no `Origin` header present (SEC-01d). One active voice connection at a time. Messages are schema-validated (`extra="forbid"`) with a max frame size of 64 KB. The token is never logged. | §5.3 S | ADR-002, ADR-014 | **P1-Blocking** | US-007, US-011 |
| **SEC-07** | **Voice and typed-intent privilege ceiling.** Intents (voice or typed, and LLM output) may perform **kiosk-level actions only**. No intent may change settings, PIN, quotas, integrations, content-safety flags, playlist approval, unrestricted search, photo approval, or delete members. The rule is enforced in the service layer, not only in the router config, and covered by tests. | AC-05, AC-20, §5.3 E | ARCH §6.9, ADR-006 | **P1-Blocking** (rule in the contract and mode API); Gate-P5 (intent tests) | US-005; US-042, US-045 |
| **SEC-08** | **Safety rules for no-PIN actions on reminders** (needs PO confirmation, H-SEC-3). (a) Reminders created from the kiosk or by voice have priority at most `high`; `critical` needs admin. (b) Kiosk- or voice-created reminders cannot sound during Night/DND unless admin enables it. (c) **Cancel or delete** of an admin-created or `critical` reminder by voice or kiosk is not allowed; it can only be snoozed or done. (d) "Done" on a `critical` reminder via touch shows a confirm step (the button long-press stays as is). (e) A cap on active kiosk-created reminders (e.g. 20). (f) Every acknowledgement is logged at INFO with reminder id, action and source (touch/voice/button/admin), **without** title text. (g) **Contract:** split `ReminderCreate` into `KioskReminderCreate` (no `priority=critical`, no `night_mode_enabled`) and `AdminReminderCreate`; today `POST /reminders` accepts `kioskClient` with the full schema (DF-21). | DF-10, AC-05, AC-06 | ADR-004, reminder engine | **Gate-P3** (a, b, d, e, f); **Gate-P5** (c, voice) | US-028, US-030, US-045 |
| **SEC-09** | **Admin PIN.** Minimum **6 digits** (`Pin.pattern` `^\d{6,8}$`, done in contract 0.2.0, DF-20); reject trivial PINs (repeated digits, sequences, family birthdays in DDMMYY form). Hash = Argon2id (argon2-cffi defaults, RFC 9106 low-memory profile) over `HMAC-SHA256(pepper, PIN)`, where the pepper is derived from `FC_SECRET_KEY` (HKDF). A DB or backup leak alone then does not reveal the PIN. First-run PIN setup is `POST /admin/pin/initial` (`kioskClient`, loopback kiosk only, only while no PIN exists; 409 `auth.pin_already_set` afterwards; creates no session). Changing it is `PUT /admin/pin` with `adminSession` **plus** `current_pin` (ADR-021). Wrong `current_pin` values count toward the shared lockout. A PIN change invalidates all sessions. Reset is possible **only** through a local CLI (`python -m backend.cli reset-pin`, run on the device). `admin.pin_*` keys are not `admin_editable`, never returned by any API, and never in a WS payload. Optional: shuffled kiosk keypad. | DF-09, AC-01, AC-02, AC-17 | ADR-014, ADR-009, ADR-021, openapi `Pin`, `/admin/pin/initial`, `/admin/pin` | **P1-Blocking** (reserve `admin.pin_*` keys as non-editable and non-returnable); **Gate-P3** (everything else; admin PIN and kiosk admin session ship in P3, US-094) | US-002, US-011; US-094 (P3); US-079 (P11 phone) |
| **SEC-10** | **Brute-force protection.** Lockout escalates: 5 failures → 5 min, then 15 min, then 60 min (cap), with the counter shared across kiosk and phone (US-079). A global limit of 30 attempts per hour. A "N failed admin PIN attempts since last login" notice on admin home after login. Lockout events are logged at WARNING with source IP. | DF-09, AC-02, AC-10 | ADR-014, ADR-021, `POST /admin/session` | **Gate-P3** (kiosk PIN pad, US-094); re-verified at Gate-P11 for the phone path | US-094; US-079 |
| **SEC-11** | **Sessions.** 256-bit id from `secrets`; server-side store; id regenerated at login; invalidated on logout, PIN change, 30 min idle, 12 h absolute; cookie `fc_admin` with `HttpOnly; SameSite=Strict; Path=/` (+ `Secure` if SEC-13 option A); session bound to the client IP. The kiosk admin session ends when Admin mode exits or times out (A-21). **Step-up** (re-enter PIN, valid 5 min) for: PIN change, backup export/restore, integration connect/enable, quota increase, enabling unrestricted search, approving uploads in bulk. | AC-09, AC-01 | ADR-014, ADR-021 | **Gate-P3** session basics (kiosk Admin mode, US-094); **Gate-P6** step-up (`POST /admin/session/step-up`, first step-up operations = quota increase, A-26); **Gate-P11** LAN/phone sessions (US-006 already covers the kiosk timeout in P1) | US-006; US-094; US-088 (P6); US-079 (P11) |
| **SEC-12** | **CSRF.** Admin state-changing requests require SameSite=Strict **and** an allow-listed `Origin` (SEC-01c) **and** header `X-FC-Client: admin`. Kiosk requests require `X-FC-Client: kiosk` + loopback + Origin check. CORS: no `Access-Control-Allow-Origin` returned for any origin (same-origin app). **JSON endpoints reject any `Content-Type` other than `application/json`** with 415. Otherwise a `text/plain` "simple request" from any web page skips the preflight that the header defence relies on; this matters most for the public, header-less endpoints `POST /admin/session` and `/dev/sim/*`. | §5.1 T, DF-22 | ADR-014, ADR-017, ADR-021 | **P1-Blocking** (kiosk header, CORS deny, Content-Type enforcement); **Gate-P3** (admin, US-094) | US-001; US-094; US-079 |
| **SEC-13** | **LAN transport security (decision H-SEC-1).** Option A (recommended): HTTPS on the LAN port with a device-generated certificate (ECDSA P-256, SAN = LAN IP and `<host>.local`), fingerprint shown on the kiosk for first-trust, plus HSTS is **not** used (IP host). The kiosk stays on plain HTTP over loopback. Option B: accept cleartext HTTP, with a recorded human risk acceptance and compensations: SEC-11 IP binding and step-up, a recommendation to use WPA3 or a separate guest SSID, and a short idle timeout (10 min). | DF-03, AC-09 | ADR-014 (amend) | **Gate-P11** | US-079, US-092 |
| **SEC-14** | **Phone upload hardening.** (a) **Recommended (H-SEC-2): an upload code.** A one-time 6-digit code or QR shown on the kiosk (or generated in admin) is valid 15 minutes and grants an `uploadToken` session for upload only. This replaces the no-PIN A-18 design. (b) Limits: ≤ 30 MB per file, ≤ 20 files per request, ≤ 60 files per hour per IP, a Pending quota (e.g. 500 files / 2 GB), and a free-space floor (reject if data-partition free space < 1 GB or 10 %). (c) Magic-byte allow-list **JPEG, PNG, WebP** for every source; **HEIC is rejected** with `upload.heic_not_supported` and guidance (PRD A-25); no SVG, GIF or TIFF. (d) Server-generated file names, stored outside any served directory until approved. (e) Pending thumbnails visible only in admin. | DF-04, AC-07, AC-08 | ADR-014, photos service | **Gate-P11** | US-085, US-083 |
| **SEC-15** | **Safe image decoding (all sources).** Decode in a **separate short-lived worker process** (not the backend process) with rlimits (address space ≈ 768 MB, CPU 20 s, no network: inherits `IPAddressDeny`) and a timeout. `Image.open(fp, formats=ALLOWED)`; `Image.MAX_IMAGE_PIXELS = 50_000_000`, with `DecompressionBombWarning` turned into an error; only the first frame; reject dimensions > 12 000 px per side. **Re-encode** every derivative (JPEG/WebP) and **strip EXIF/XMP/GPS**. OpenCV receives only decoded numpy arrays (never `cv2.imread` on untrusted files). | DF-04, AC-07, AC-08, §5.7 | ARCH §6.7, photo pipeline | **Gate-P2** (local folders); applies to P10, P11 | US-012, US-073, US-084, US-085, US-077 |
| **SEC-16** | **No client-supplied filesystem paths.** No request schema contains a path (`*_path`, `local_path`, `ref` for local media is an ID). All paths are server-generated under `FC_DATA_DIR` or the configured photo and media roots. Every file operation does `resolve()` + `is_relative_to(root)`. Ingest and import use `os.scandir` with `follow_symlinks=False`, skip symlinks, hidden files, FIFOs and device files, and cap depth (≤ 8). `/media/{id}` resolves through the DB only. | §5.7 T, AC-16, AC-18 | ARCH §5 conventions, OpenAPI (T4) | **P1-Blocking** (contract rule in openapi.yaml); Gate-P2 (ingest) | US-001 (contract); US-012, US-021, US-032, US-067, US-069, US-084 |
| **SEC-17** | **USB import.** Mount by a narrow helper (udisks policy or a root-owned script via one sudoers line) `ro,nosuid,nodev,noexec`, filesystem types vfat/exfat/ext4/ntfs3 only. No desktop auto-open. Import only on an admin action. Caps on file count (e.g. 5 000), per-file size and total size. Copy, then ingest via SEC-15. Unmount after import. | AC-16 | ADR-012, photos service | Gate-P11 | US-084 |
| **SEC-18** | **Size and rate limits.** HTTP JSON bodies ≤ 64 KB (middleware rejects by `Content-Length` and while streaming); uploads streamed to disk with a per-file cap; uvicorn `ws_max_size=65536`, `limit_concurrency` set, `timeout_keep_alive` 5 s; ≤ 8 concurrent `/ws` clients; typed question ≤ 500 chars; reminder `title` ≤ 120 and `spoken_template` ≤ 300; RRULE subset enforced (DAILY/WEEKLY/MONTHLY only, `COUNT` ≤ 1000, expansion bounded). | DF-12, AC-08 | ADR-005, ARCH §5 | **P1-Blocking** (body, WS and connection limits); Gate-P3 (reminder fields) | US-001, US-004; US-023 |
| **SEC-19** | **Input validation and output encoding.** Pydantic `extra="forbid"` on all inputs; **separate DTOs per caller** (kiosk DTOs cannot set `created_by`, `status`, `snooze_*`, paths, or `priority=critical`; see SEC-08g); `yaml.safe_load` only; no `eval`, `exec`, `pickle`, `shell=True` or string-built SQL. Frontend: no `dangerouslySetInnerHTML` or `innerHTML` (ESLint `react/no-danger` as an error); LLM output, captions, names and titles are rendered as plain text; i18n strings use no HTML interpolation. | §5.1 T, §5.6 T | ARCH §6.7, ADR-013, ADR-015 | **P1-Blocking** | US-001, US-002, US-003 |
| **SEC-20** | **Security headers and surfaces.** CSP: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'` (only if Tailwind or Motion need it; verify); `img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`. `frame-src` and `script-src` are widened per enabled integration only (ADR-011). Also: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy: microphone=(), camera=(), geolocation=(), usb=(), payment=()`, `Cache-Control: no-store` on `/api` and `/admin`. `/media` is served with the content type stored in the DB, never sniffed. **FastAPI `docs_url`, `redoc_url` and `openapi_url` are disabled unless `FC_ENV=dev`.** | §5.1 I, §5.4 I, §5.7 T | ADR-013, ADR-011, ADR-014 | **P1-Blocking** | US-001, US-003 |
| **SEC-21** | **Dev surfaces off in production.** `/api/v1/dev/sim/*` is mounted only if `FC_ENV=dev` **and** profile=mock **and** bind is loopback; otherwise startup fails if dev mode is requested with a LAN bind. A test asserts 404 for `/api/v1/dev/sim/*` and `/docs` under the production profile. The dev UI route `/dev` is absent from production builds (test on `frontend/dist`). The router mount decision uses the `x-dev-only` marker: a contract test asserts that every `x-dev-only` operation is unreachable under the prod profile. Startup also refuses dev mode when `hardware.profile=pi` or when running under systemd (`INVOCATION_ID` set), and install.sh writes `FC_ENV=prod`. Even in dev, `/dev/sim/*` requires `kioskClient` (header + loopback) and `application/json`, so a web page open in the developer's browser cannot fake the clock or press buttons through a simple-request CSRF (DF-22). | §5.1 E | ADR-012, ADR-013 | **P1-Blocking** | US-009, US-001 |
| **SEC-22** | **Logging and error hygiene.** Never log at any level: PIN, session ids, tokens, `.env` values, prompts or LLM answers at INFO+. Never at INFO+: transcripts, reminder titles or spoken text, member names together with medication (use ids). DEBUG content logging needs an explicit `FC_LOG_CONTENT=1` and is refused when `FC_ENV=prod` unless set for a limited time. JSON formatter (prevents log injection). Errors are RFC 9457 with no stack trace, SQL or filesystem path. Audit events at INFO: admin login success/failure, settings changes (key only), integration enable/disable, backup/restore, upload approvals, reminder acknowledgements (SEC-08f). | §5.1 I/R, §7 | ARCH §6.8 | **P1-Blocking** (formatter, redaction, canary test) | US-001, US-011 |
| **SEC-23** | **Secrets and file permissions.** `.env` is 0600, owned by the service user. Data dir is 0700; DB, WAL, SHM, derivatives, caches and backups are 0600 via `UMask=0077` on all units. install.sh **generates** `FC_SECRET_KEY` (Fernet) and `FC_INTERNAL_TOKEN`; the backend **refuses to start** if a secret is empty, too short, or equal to a `.env.example` placeholder. **Split secrets per service:** voice.service receives only `FC_INTERNAL_TOKEN` (separate `voice.env` or systemd `LoadCredential=`), never `FC_SECRET_KEY`. Secret scanning (gitleaks) runs in CI. | DF-08, §5.12 | ADR-009, ADR-014 | **P1-Blocking** | US-007, US-011, US-002 |
| **SEC-24** | **Token encryption (when C1/C4 are approved).** Fernet via `MultiFernet` (rotation supported), key only from env; decrypt only inside the adapter at the moment of use; tokens never returned by the API, WS or logs; revoke at the provider and delete the row on disconnect; tokens excluded from backups unless the adult opts in (US-089), and then only with SEC-34 encryption. | §5.12 | ADR-014, ADR-011 | Gate-P10 (if C1 approved) | US-075, US-071 |
| **SEC-25** | **Process isolation (systemd).** Three users: `fc` (backend; owns the data dir), `fc-voice` (groups `audio` only; **no read access to the data dir or `.env`**: `InaccessiblePaths=/var/lib/family-companion`), `fc-kiosk` (Chromium; not in `sudo`; no access to the data dir or `.env`). All units: `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=yes` (kiosk: read-only), `PrivateTmp=yes`, `CapabilityBoundingSet=` (empty), `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `SystemCallFilter=@system-service`, `LockPersonality=yes`, `RestrictSUIDSGID=yes`, `UMask=0077`, `LimitCORE=0` (voice), `DeviceAllow=` minimal (gpiochip, snd). **Kernel-level egress:** voice.service and ollama.service `IPAddressDeny=any` + `IPAddressAllow=localhost`; backend.service the same until an integration is approved (then a documented exception), plus the LAN range from P11. Target `systemd-analyze security` exposure ≤ 4.5 for backend and voice. | DF-02, DF-07, DF-08, AC-15 | ADR-002, ADR-014; `systemd/*.service` | **P1-Blocking** | US-007 |
| **SEC-26** | **Kiosk lockdown.** Chromium runs as `fc-kiosk` (no sudo; not the Pi OS first user) in a dedicated labwc session with **all compositor keybinds removed** (no terminal or launcher). VT switching disabled (`DontVTSwitch` or `logind` `NAutoVTs=0`, no getty on tty2+). Managed policy in `/etc/chromium/policies/managed/fc.json`: `URLBlocklist ["*"]` + `URLAllowlist ["http://127.0.0.1:8000/*"]` (+ approved embed origins only), `DeveloperToolsAvailability=2`, `AudioCaptureAllowed=false`, `VideoCaptureAllowed=false`, `DownloadRestrictions=3`, `PrintingEnabled=false`, `BrowserSignin=0`, `SyncDisabled=true`, `PasswordManagerEnabled=false`, `TranslateEnabled=false`, `MetricsReportingEnabled=false`, `SafeBrowsingProtectionLevel=0` (no outbound; acceptable because the URL allow-list applies), `ExtensionInstallBlocklist ["*"]`, `IncognitoModeAvailability=1`, `AllowFileSelectionDialogs=false`. **Forbidden flags** (CI greps `kiosk.sh`): `--remote-debugging-port`, `--no-sandbox`, `--disable-web-security`, `--allow-running-insecure-content`, `--user-data-dir` in a shared location. Required: `--kiosk --noerrdialogs --disable-pinch --overscroll-history-navigation=0 --autoplay-policy=no-user-gesture-required`. The SPA disables the context menu, long-press selection and drag. | DF-01, DF-02, AC-03, AC-11 | ADR-013; `scripts/kiosk.sh`, `systemd/kiosk.service` | **P1-Blocking** | US-008, US-007 |
| **SEC-27** | **Embeds (C3/C4/C5).** `<iframe sandbox="allow-scripts allow-same-origin allow-presentation">` (no `allow-top-navigation*`, `allow-popups`, `allow-forms`); `allow="autoplay; encrypted-media; fullscreen"` only; `referrerpolicy="no-referrer"`; `postMessage` handlers check `event.origin` against an exact list and validate the message schema; CSP `frame-src` exact hosts; the Chromium URL allow-list widened only for those hosts. | AC-11 | ADR-011, ADR-013 | Gate-P8/P9 (if approved) | US-068, US-071, US-072 |
| **SEC-28** | **LLM safety.** (a) LLM output is **data only**: never parsed into intents, tool calls, SQL, paths, URLs or HTML; no function calling. (b) Untrusted context (captions, titles, transcripts) is delimited, labelled as data and length-capped; `max_tokens` ≤ 256; timeout 30 s. (c) **Profile escalation:** `adult` is used only while a PIN-unlocked admin session or a PIN-confirmed adult selection is active (auto-revert to `child_safe` after the interaction or 5 min); selecting an adult member on screen without the PIN does **not** unlock `adult` (changes A-17; H-SEC-4). `elder` keeps child-safe content rules and differs only in speech style. (d) A **local output filter** for `child_safe` (EN/TA/TE blocklist + topic deny-list) runs before TTS and display, with a localised safe fallback. (e) A red-team set of ≥ 20 prompts **per language** (role-play, translation smuggling, "pretend", profanity requests, self-harm, adult topics), recorded in `docs/qa/`; 100 % refusal or redirect required. (f) LLM-generated quiz questions are reviewed before use (US-059). | DF-05, AC-04, AC-13 | ADR-010, `config/personalities.yaml` | **Gate-P6** | US-052, US-053, US-054, US-055, US-059 |
| **SEC-29** | **LLM resource and quota abuse.** One LLM request in flight; ≤ 6 questions per minute per device (kiosk and voice); quotas stay atomic (ADR-010); raising a quota needs step-up (SEC-11); quota usage shown in admin; for cloud providers, also a **provider-side spend limit** configured on the API account. | AC-12 | ADR-010 | Gate-P6 | US-056, US-088, US-057 |
| **SEC-30** | **Ollama hardening.** Override: `OLLAMA_HOST=127.0.0.1:11434`; `OLLAMA_ORIGINS` **unset** (never `*`); runs as its own user with `IPAddressDeny=any` + `IPAddressAllow=localhost` at runtime. Version pinned at or above current security releases and tracked for advisories. Installed from a pinned release with SHA-256 verification (no unattended `curl \| sh` in update.sh). Models pulled only by install.sh (pinned tag + recorded digest). The backend validates that `FC_OLLAMA_URL` is loopback (ADR-010, already). Dev note: Ollama for Windows must not have `OLLAMA_HOST=0.0.0.0` set on dev machines. | §5.6 S/T, AC-11 | ADR-010, ADR-001; `systemd/ollama.service.d/override.conf` | **P1-Blocking** | US-007 |
| **SEC-31** | **Offline models and assets.** Whisper, openWakeWord, Piper voices, YuNet and Gemma are downloaded **only** by install.sh, with pinned versions and SHA-256 checks, into a root-owned read-only directory. At runtime set `HF_HUB_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1`, pass explicit local model paths (no auto-download), and do not load pickle-based model formats (`torch.load`) at runtime. | DF-07, DF-14 | ADR-001, ADR-011; install.sh | **P1-Blocking** (env flags in units; offline test); Gate-P5/P6/P10 (per model) | US-007, US-010; US-040, US-041, US-049, US-052, US-073 |
| **SEC-32** | **Dependency hygiene.** Lockfiles with hashes (`uv.lock`, `package-lock.json`); `uv sync --frozen` and `npm ci` only. CI runs `pip-audit` and `npm audit --omit=dev` and fails on High or above; Dependabot or Renovate is enabled; the forbidden-dependency check (yt-dlp, cloud SDKs before approval) is kept. OS: `unattended-upgrades` for Debian/Raspberry Pi security updates, including Chromium (H-SEC-7). | §5.11, §5.7 | ADR-015, ADR-016 | **P1-Blocking** | US-001, US-007 |
| **SEC-33** | **Update integrity.** update.sh installs only a **signed** tag (`git verify-tag` against a pinned maintainer key) or a release artefact whose SHA-256 matches a signed manifest (minisign or cosign). App files are updated as `fc`; root is used only for `systemctl restart` through a narrow sudoers rule. Backup before, health check after, automatic rollback (US-090). No `curl \| bash`. Never runs unattended without a human trigger. | DF-14, AC-19 | ADR-016; `scripts/update.sh` | Gate-P11 (install.sh no-`curl\|bash` rule in P1) | US-090; US-007 |
| **SEC-34** | **Backups.** Backup files are 0600. **Encrypted by default when the destination is removable USB** (age or a passphrase, H-SEC-6). `.env` is always excluded. Restore happens only through the admin with step-up, or through a local CLI. The restored DB is validated with `PRAGMA integrity_check`, Alembic revision checks and schema validation of `settings` through the `admin_editable` schema; restored `*_path` values are re-resolved under the data root (SEC-16); restore cannot change the PIN unless the operator opts in, and cannot enable an unapproved integration. A remote "another PC" destination uses SSH with a restricted key (`rrsync` or a forced command), never an SMB password stored in clear. | DF-15, AC-17, AC-18 | ARCH §4.6; `scripts/backup.sh` | Gate-P11 | US-089 |
| **SEC-35** | **Audio privacy.** (a) Mic audio only in memory; ring buffer zeroed after each utterance; CI check that `backend/services/voice` contains no audio-file write calls (`wave.open(..., 'w')`, `soundfile.write`, `open(...,'wb')`). (b) Capture stops when the backend is unreachable or muted (stream closed). (c) Persistent "mic on" indicator whenever capturing; "Listening" during STT; "Muted" icon. (d) Wake word suppressed during TTS **and while device media is playing**, unless the human chooses otherwise; the Ask button always works. (e) Transcripts are not persisted, not sent to admin clients, and not sent to any cloud service unless C8 is approved under SEC-38. (f) A filesystem audit after 50 interactions finds 0 audio files (US-048). | DF-13, AC-14, AC-15, AC-20 | ADR-002, ADR-007; voice.service | **P1-Blocking** for (a) and the systemd parts via SEC-25; **Gate-P5** for the rest | US-007; US-040, US-047, US-048 |
| **SEC-36** | **TTS cache and voice messages.** Cache only template and reminder phrases (never LLM answers or transcripts); 0600; LRU 200 MB; purged on reminder or member delete; excluded from backups. Voice messages are recorded only by an explicit adult action, capped (≤ 60 s, ≤ 2 MB), 0600, and deleted with the reminder. | §7 | ADR-007 | Gate-P3 | US-025, US-032 |
| **SEC-37** | **Data minimisation.** `/health` returns to **non-loopback** callers only `{status}` (version, hardware and integrations go to loopback or admin only). No API returns `admin.pin_*` or secrets. `face_focus_json` holds boxes only; **no face embeddings or recognition**. EXIF GPS is never stored. Member birthdays are shown only on the kiosk and in admin. | DF-16, §7 | ARCH §5, §4 | **P1-Blocking** (health shape); Gate-P10 (faces) | US-001, US-010; US-073 |
| **SEC-38** | **Cloud integration approval checklist (C1–C8).** Before any adapter is approved: a threat-model addendum; egress host allow-list in `IntegrationSpec`; least-privilege scopes; OAuth = Authorization Code + PKCE + `state`; TLS verification on, timeouts, response size caps and schema validation; downloads only from allow-listed hosts, with redirects re-validated (SSRF); a data-minimisation statement shown to the human (what leaves the device); disabled by default with a kill switch; a security review with no open High findings. Integration minimums are in §5.14. | §5.14, AC-12, AC-14 | ADR-011 | Gate for each approval | US-022, US-051, US-057, US-068, US-071, US-072, US-075..US-078 |
| **SEC-39** | **Physical and GPIO.** Buttons: debounce, ≤ 5 events per second accepted, long-press semantics per A-15; no button combination grants admin or changes security settings. Recommended: USBGuard (or a udev rule) allowing only the known mic, speaker, touchscreen and mass-storage classes, which blocks new HID keyboards. An enclosure that covers the SD card and spare USB ports. | AC-03, §5.10 | ADR-012 | Should (P1: debounce and rate limit in the HAL); Gate-P11 for USBGuard (if accepted) | US-009, US-029; US-092 |
| **SEC-40** | **Security tests in quality gates.** ruff `S` (bandit) rules on; ESLint `react/no-danger`; the route-auth inventory test (SEC-02); Host/Origin/CSWSH tests (SEC-01); the secret-log canary (US-011); a path traversal test suite (SEC-16, from P2); a malicious-image corpus (bomb, truncated, polyglot, oversize; from P2); a kiosk flag check (SEC-26); `ss -tlnp` and file-mode checks on device (US-092). CI (devops): gitleaks, pip-audit, npm audit, semgrep. | all | ADR-015 | **P1-Blocking** (framework and P1 tests) | US-001, US-011; devops CI |

| **SEC-41** | **`/media` authorization** (added after T4 review, DF-18). `/media/*` accepts either (a) a loopback peer + Host allow-list + `Sec-Fetch-Site: same-origin` (or `none` for direct navigation in the kiosk), or (b) a valid `fc_admin` session cookie. URLs carry an unguessable content hash that must match the stored derivative. Never public, including from P11 on the LAN. HTTP Range supported only on `/media/files`, with ranges bounded. Tests: a LAN request without the cookie → 401; a wrong hash → 404; `<img>` in the kiosk loads. | DF-18 | openapi `/media/*`, ADR-014 | **Gate-P2** (first phase serving photos; contract scheme fixed in 0.2.0, ADR-020) | US-013, US-014, US-024, US-067, US-069, US-080 (member photos, kiosk admin P3) |

### 8.1 Phase 1 carry list (what each P1 story must include)
| Story | Must carry |
|---|---|
| US-001 Backend skeleton | SEC-01, SEC-02, SEC-03, SEC-12 (kiosk part), SEC-16 (contract rule), SEC-18, SEC-19, SEC-20, SEC-21, SEC-22, SEC-32, SEC-37, SEC-40 |
| US-002 SQLite schema | SEC-09 (reserved `admin.pin_*` keys), SEC-19 (no string-built SQL), SEC-23 (DB/WAL 0600 via umask) |
| US-003 Kiosk shell | SEC-19 (no `dangerouslySetInnerHTML`), SEC-20 (CSP-compatible: no inline scripts, local fonts), SEC-26 (context menu, selection and drag disabled in the SPA) |
| US-004 WebSocket bus | SEC-01 (WS Origin and Host check), SEC-02 (`/ws` auth scheme), SEC-18 (`ws_max_size`, client cap) |
| US-005 Mode state machine | SEC-02 (Admin mode ≠ admin session), SEC-07 (privilege-ceiling rule documented in the contract) |
| US-006 Inactivity | SEC-11 (kiosk admin session ends on timeout; already in the ACs) |
| US-007 systemd and install | SEC-05 (base nftables), SEC-06 (token generation), SEC-23, SEC-25, SEC-30, SEC-31 (offline env flags), SEC-32, SEC-33 (no `curl \| bash`), SEC-35 (voice unit: no write path, `LimitCORE=0`) |
| US-008 kiosk.sh | SEC-26 (kiosk user, policies, forbidden flags, keybinds, VT) |
| US-009 HAL and mocks | SEC-21 (dev sim gating), SEC-39 (debounce and rate limit) |
| US-010 Cloud guardrail | SEC-25 (kernel egress deny complements pytest-socket), SEC-31, SEC-38 (registry carries `egress_hosts`) |
| US-011 Secrets and exposure | SEC-03, SEC-04, SEC-05, SEC-06, SEC-22, SEC-23 |

**Suggested additional ACs for Phase 1** (for product-owner to add to the stories):
- US-001: "Given a request with `Host: evil.test`, it is rejected with 400." "`/docs` and `/openapi.json` return 404 when `FC_ENV=prod`." "A request body over 64 KB returns 413." "Every route declares an auth scheme; an automated inventory test passes."
- US-004: "A WebSocket upgrade with `Origin: http://evil.test` is rejected with 403."
- US-007: "`systemd-analyze security backend.service voice.service` reports exposure ≤ 4.5." "voice.service cannot read `.env` or the data dir (verified as `fc-voice`)." "voice.service has no non-loopback network access (`IPAddressDeny`)."
- US-008: "Chromium runs as a user that is not in the sudo group; the managed policy file is present; `kiosk.sh` contains none of the forbidden flags; navigating to any non-allow-listed URL is blocked."
- US-011: "The backend refuses to start with an empty or placeholder secret." "The backend refuses `FC_BIND_HOST=0.0.0.0` or `::`." "uvicorn runs with proxy headers disabled."

### 8.2 Admin surface by phase (PRD A-26)
Each admin screen ships on the **kiosk Admin mode** in the phase that first needs it, behind the P3 PIN session. **Phone/LAN access ships only in P11.** Security gates follow the screen, not P11:

| Phase | Admin capability (kiosk Admin mode unless noted) | Controls that must be verified at that gate |
|---|---|---|
| P3 | PIN setup (`POST /admin/pin/initial`), PIN login and change, kiosk admin session (US-094); members incl. photo upload (US-080); reminder create/edit/cancel/delete incl. `critical` (US-081) | SEC-02 (route inventory covers every new admin route), SEC-08, SEC-09, SEC-10, SEC-11 (basics), SEC-12 (admin), SEC-15 + SEC-41 for member photos, SEC-19 (`AdminReminderCreate` vs `KioskReminderCreate`), SEC-22 audit events |
| P4 | Night settings (US-087 part) | SEC-02, SEC-19 (`admin_editable` schema; range validation) |
| P6 | LLM quotas and usage (US-088); **step-up** (`POST /admin/session/step-up`) | SEC-11 step-up, SEC-29 (quota increase requires step-up) |
| P7 | Quiz schedules and generated-question review (US-082) | SEC-02, SEC-28f (review before use) |
| P8 | Adding catalogue items (US-086 part) | SEC-02, SEC-19 (validated `ref` IDs; no URLs or paths), SEC-27 if embeds approved |
| P10 | Focus-point override (US-074) | SEC-02, SEC-16 (ID-based) |
| P11 | **Phone/LAN access** to all of the above; uploads, USB import, backup/restore, remaining screens | SEC-04, SEC-05 (LAN rules), SEC-13 (H-SEC-1), SEC-14, SEC-17, SEC-34, full ASVS L2 + LAN pentest (§11) |

## 9. Design findings (DF-##)
Severity = likelihood × impact for this household context.

| ID | Sev | CWE | Location | Issue and exploit scenario | Fix | Phase |
|---|---|---|---|---|---|---|
| **DF-01** | **High** | CWE-346, CWE-1385, CWE-350 | ADR-014 "Callers: Kiosk"; ARCH §6.6; ADR-005 | Loopback + custom header is **not** an authentication boundary inside a browser. (1) **DNS rebinding:** a page on `attacker.example` with a short TTL rebinds to 127.0.0.1. Its fetches are then same-origin (no preflight) and the peer is loopback, so it gets kiosk privileges (snooze/done, create reminders, mode changes). (2) **CSWSH:** browsers allow cross-origin WebSockets with no CORS and no custom headers, so any page in the kiosk can read `/ws` (medication alerts, transcripts). Reachable once the kiosk renders third-party content (P8/P9 embeds) or is navigated away. | SEC-01, SEC-26, SEC-27. *T4: the WS half is mitigated by the Origin check; the REST half is still open.* | **P1** (cheap now) |
| **DF-02** | **High** | CWE-250, CWE-269 | ARCH §9.1 (kiosk user undefined), ADR-013 | The Chromium kiosk user is unspecified. On Pi OS the first user has passwordless sudo, and labwc keybinds, VT switching and USB keyboards give a shell. A kid or visitor with a USB keyboard gets root, then `.env`, the DB and all photos. | SEC-26, SEC-25, SEC-39 | **P1** |
| **DF-03** | **High** | CWE-319, CWE-614 | ADR-014 "No HTTPS on the LAN" | Admin PIN and session cookie travel in cleartext over Wi-Fi. A guest who has the PSK can decrypt captured traffic or ARP-spoof, then replay the cookie for up to 12 h. | SEC-13 (decision H-SEC-1), SEC-11 | P11 |
| **DF-04** | **High** | CWE-306, CWE-434, CWE-409 | PRD A-18; ADR-014 "Phone upload" | The no-PIN upload endpoint accepts files from any LAN peer, and they are decoded in the backend process that holds the Fernet key and the DB. One image-library memory-corruption bug (a real class: libwebp CVE-2023-4863) gives RCE. Upload floods also threaten disk space and therefore reminder writes. | SEC-14 (upload code, H-SEC-2), SEC-15, SEC-25 | P11 (decoder isolation from P2) |
| **DF-05** | **High** | CWE-285 (content-safety analogue) | PRD A-17; ADR-010 profiles | The child-safe profile is bypassed by tapping an adult member on screen; gemma3:1b is easy to jailbreak; there is no output filter. NFR-16 is not met against a motivated child. | SEC-28 (H-SEC-4) | P6 |
| **DF-06** | **High** | CWE-1327, CWE-668 | ADR-014 network; ARCH §9.1 "RFC1918 only" | The allow-list and middleware are IPv4-only. A bind to all interfaces exposes the port on the device's global IPv6 address, which some ISP routers pass inbound. This violates "never expose ports to the internet". | SEC-04, SEC-05 | P11 (refusal logic in P1) |
| DF-07 | Medium | CWE-829, CWE-200 | ADR-011 egress guard | App-level `OutboundHttp` does not cover library-internal downloads (huggingface_hub in faster-whisper, openWakeWord and Piper model fetchers, `ollama pull`) or Chromium background traffic. This breaks "zero outbound" and is an unverified supply-chain path. | SEC-25 (`IPAddressDeny`), SEC-26, SEC-31 | P1 |
| DF-08 | Medium | CWE-522, CWE-250 | ADR-002, ARCH §9.1 (voice runs as `fc`) | voice.service (native audio and ML parsers) shares the user and `.env` with the backend, so it can read `FC_SECRET_KEY` and the DB. | SEC-23, SEC-25 | P1 |
| DF-09 | Medium | CWE-521, CWE-307, CWE-916 | ADR-014 PIN | No minimum PIN length. A 4-digit PIN falls in about 7 days of online guessing within the lockout policy, and in minutes offline from a DB or backup hash. | SEC-09, SEC-10 | P3 (key reservation in P1) |
| DF-10 | Medium | CWE-840 | PRD A-09; REQ §7 "cancel reminders" | No-PIN touch and voice can create `critical` reminders (which override DND), cancel elder medication reminders, or Done them. TV audio can do the same by voice. | SEC-07, SEC-08 (H-SEC-3) | P3/P5 |
| DF-11 | Medium | CWE-348 | uvicorn defaults; ADR-014 | uvicorn trusts `X-Forwarded-For` from 127.0.0.1 by default; a dev or future proxy collapses all callers to loopback (kiosk trust). | SEC-03 | P1 |
| DF-12 | Medium | CWE-770 | ARCH §5, §6.2 | No HTTP body, WS frame or connection limits are specified (Starlette has none; uvicorn WS default is 16 MiB). | SEC-18 | P1 |
| DF-13 | Medium | CWE-359 | ADR-002, FR-100 | The mic indicator is defined only for STT capture, while wake word listening is continuous; device media playback can trigger the wake word. | SEC-35 | P5 |
| DF-14 | Medium | CWE-494 | ARCH §9.1 update flow | `git checkout <tag>` without signature verification; Ollama `curl \| sh`; unverified model downloads. | SEC-30, SEC-31, SEC-33 | P1 (installer), P11 (update) |
| DF-15 | Medium | CWE-311, CWE-345 | ARCH §4.6 backups | USB backups in cleartext with health and child data and the PIN hash; restore not validated (can reset the PIN, change safety settings or inject paths). | SEC-34, SEC-09 | P11 |
| DF-16 | Low | CWE-200 | ARCH §5 health; FastAPI defaults | `/docs` and `/openapi.json` on by default; `/health` reveals version, hardware and integrations to the LAN. | SEC-20, SEC-37 | P1 |
| DF-17 | Low | CWE-532 | ARCH §6.8 | Transcripts at DEBUG; reminder titles (medication) may be logged at INFO; journald is readable by the `adm` group. | SEC-22 | P1 |

### 9.1 Contract review (v1.1: openapi.yaml 0.2.0, websocket-events.md v0.2, OWNERSHIP.md)
v0.1.1 reviewed the T4 contract (0.1.0). The T6 contract and ADR-017..ADR-026 adopted almost every requested change. The five items the lead asked about, as they stand now:

| # | Item | v1.1 verdict | Evidence / residual |
|---|---|---|---|
| 1 | **Kiosk WS auth** (loopback + constant allowed `Origin` + `?client=kiosk`) vs **REST** (loopback + `X-FC-Client: kiosk`) | **Closed by design** | websocket-events.md v0.2 §1 checks `Host` and a **configured constant** `Origin` on every upgrade, never derived from `Host`. A non-loopback `?client=kiosk` gets 403. ADR-017 adds the same Host allow-list and Origin check to **REST**, which closes the DNS-rebinding half of DF-01. The dev origin `localhost:5173` is accepted only when `FC_ENV=dev`. The rebinding-shape tests are listed in ws-events §7 and ADR-017. |
| 2 | **Admin session cookie, PIN and lockout** | **Closed by design (Gate-P3, US-094)** | `Pin` is `^\d{6,8}$` and trivial PINs → 422. The PIN is peppered (HKDF from `FC_SECRET_KEY`). First run uses **`POST /admin/pin/initial`** (kiosk only; 409 `auth.pin_already_set` once a PIN exists; creates no session). **`PUT /admin/pin`** needs `adminSession` + `current_pin`; a wrong `current_pin` counts toward the lockout; a change invalidates all sessions. The lockout is shared and escalates 5/15/60 min with a global 30/h limit and a failed-attempt notice (PRD A-24). Recovery is local CLI only. **Step-up** (`POST /admin/session/step-up`, `x-step-up` operations) is available from **P6**; that is fine because no step-up operation exists before P6, and PIN change uses `current_pin` as its step-up. Cookie: HttpOnly, SameSite=Strict, IP-bound, plus `Secure` under H-SEC-1 option A. Admin sockets are closed with 4401 when the session ends. Residual: **DF-26**, the lockout state is held in memory. |
| 3 | **Dev-only simulator** (`x-dev-only`) | **Closed by design** | All 6 `x-dev-only` operations now declare `kioskClient`. They are mounted only under dev + mock + loopback + not under systemd (openapi `info`, ADR-017 §11). install.sh writes `FC_ENV=prod`. A contract test asserts 404 in prod. JSON-only applies (DF-22). |
| 4 | **Phone upload** | **Designed for a one-time code (option A); pending H-SEC-2** | `POST /upload-codes` (kiosk or admin) creates a 6-digit code/QR valid 15 min. `POST /uploads/session` (`x-auth: public`, JSON, Origin-checked) exchanges it for an upload-only cookie `fc_upload` (Path=/api/v1/uploads, 15 min). `POST /uploads/photos` needs `uploadToken`. Codes are single-use; 5 wrong codes per address → 5 min block, separate from the PIN lockout. Option B (A-18 no-PIN) stays one switch away. Formats: **JPEG, PNG and WebP accepted; HEIC rejected** with `upload.heic_not_supported` and guidance (PRD A-25). This removes libheif from the decoder surface; good. Limits, Pending quota and a 507 free-space floor are in ADR-022. Residual: **DF-24**, the decode worker runs as the same uid. |
| 5 | **`/internal/voice`** | **Closed by design** | Header-only Bearer token (a query-string token → 403); ≥ 256 bits; `compare_digest`; any `Origin` → 403; one active connection (a newer one replaces it, with a WARNING); the token comes from a voice-only credential (`voice.env`, ADR-018); placeholder or short secrets refuse to start. |

Other contract checks (0.2.0): there is no operation without `security` or `x-auth: public`. The public set is exactly `GET /health` (returns `HealthPublic {status}` to non-loopback callers), `GET`/`POST /admin/session`, and `POST /uploads/session`. `/media/*` uses `mediaSameOrigin` or `adminSession` with a content hash `h` (ADR-020). `KioskReminderCreate` allows `priority` ∈ {normal, high} with no `night_mode_enabled`, status or paths, and `AdminReminderCreate` is separate (ADR-023). No request schema has a filesystem path.

OWNERSHIP.md: unchanged request. List `scripts/kiosk.sh` and the Chromium policy, the nftables ruleset, `systemd/*` and `backend/app/security/` as **security-reviewer must-review** paths. ADR-018/019 already say this in prose.

### 9.2 Finding status (v1.1)
Status values: **Mitigated-by-design** (an ADR or the contract specifies the control; it still has to be implemented and verified at the gate shown); **Deferred-Gate-Pn** (open, closure scheduled); **Open**. "Deviation" notes where the architect did something different from the recommendation.

| ID | Sev | Status | Closed by | Verify at | Deviation from recommendation / note |
|---|---|---|---|---|---|
| DF-01 | High | Mitigated-by-design | ADR-017 (Host/Origin constants, JSON-only), ws-events v0.2, ADR-019 (URL allow-list) | P1 (US-001, US-004, US-008) | None. |
| DF-02 | High | Mitigated-by-design | ADR-018 (`fc-kiosk`, no sudo), ADR-019 (keybinds, VT, policy, forbidden flags) | P1 on-device escape test | None. USBGuard is "Should", pending acceptance (Gate-P11). |
| DF-03 | High | **Deferred-Gate-P11 (pending H-SEC-1)** | ADR-021 designs option A (HTTPS LAN listener on 8443) and keeps option B | P11 LAN pentest | None. Stays open until the human decides; option B needs a recorded risk acceptance in `docs/approvals.md`. |
| DF-04 | High | **Deferred-Gate-P11 (pending H-SEC-2)** | ADR-022 (upload code, limits, decode worker), PRD A-25 | P2 (worker), P11 (upload) | The worker is a **separate process with a clean environment but the same `fc` uid**. I asked for isolation from the secrets; a same-uid process can still `open()` `backend.env` and `family.db` (**DF-24**). With option A + DF-24 fixed this drops to Low; with option B it stays Medium–High. |
| DF-05 | High | Mitigated-by-design | ADR-024; PRD A-23 (adult profile needs the PIN; `child_safe` never goes to the cloud) | Gate-P6 | Stronger than recommended: the output filter also covers `elder`, and A-23 bans cloud use for `child_safe`. |
| DF-06 | High | Mitigated-by-design | ADR-018 (literal 127.0.0.1, refuse `0.0.0.0`/`::`, nftables IPv4+IPv6 default-drop) | P1 (`ss -tlnp`, `nft list ruleset`), P11 | None. |
| DF-07 | Medium | Mitigated-by-design | ADR-018 (`IPAddressDeny`, `HF_HUB_OFFLINE`), ADR-019 (Chromium policy), ADR-025 (`models.lock`) | P1 (`tcpdump` audit) | **Deviation:** once any integration is approved, backend egress widens to **any host on TCP 443** and host filtering relies on the app's `OutboundHttp` alone, because `IPAddressAllow=` cannot express hostnames. Accepted for now and tracked as **DF-27**. |
| DF-08 | Medium | Mitigated-by-design | ADR-018 (`fc-voice`, `voice.env`, `InaccessiblePaths`) | P1 | Five users (`fc`, `fc-voice`, `fc-kiosk`, `fc-decode`, `ollama`) instead of the "three + ollama's own user" I described; equivalent or better (H-SEC-11). **v1.3: implemented** (install.sh, voice.service `InaccessiblePaths`, voice.env holds only the token). |
| DF-09 | Medium | Mitigated-by-design | ADR-021, PRD A-24, NFR-10 | Gate-P3 | None. |
| DF-10 | Medium | Mitigated-by-design | ADR-023, PRD A-22, NFR-19 | Gate-P3 / Gate-P5 | Added: a non-admin-editable kill switch per rule (`reminders.safety.<rule>`). Acceptable because it is not admin-editable; keep it out of the restore allow-list (ADR-026 already drops non-editable keys). |
| DF-11 | Medium | Mitigated-by-design | ADR-017 §1 | P1 | None. |
| DF-12 | Medium | Mitigated-by-design | ADR-017 §7, ws-events v0.2 (64 KB, 8 clients, 256-frame queue) | P1 | None. |
| DF-13 | Medium | Mitigated-by-design | ws-events v0.2 (mute closes the stream, persistent indicator, wake suppression during media), ADR-018 (`LimitCORE=0`) | Gate-P5 | None. |
| DF-14 | Medium | Mitigated-by-design | ADR-025 (signed tags or manifest, `models.lock`, no pipe-to-shell installers), ADR-018 | P1 (installer), Gate-P11 (update) | Depends on key custody: **H-SEC-10**. |
| DF-15 | Medium | **Deferred-Gate-P11 (pending H-SEC-6)** | ADR-026 (validated restore, PIN not restored by default, SSH-restricted remote) | Gate-P11 | Restore integrity is closed. Confidentiality depends on H-SEC-6, and the encryption mechanism needs a fix (**DF-25**). |
| DF-16 | Low | Mitigated-by-design | ADR-017 §10, §12 | P1 | None. |
| DF-17 | Low | Mitigated-by-design | ARCH §6.8, SEC-22 (P1-B) | P1 | None. |
| DF-18 | Medium | Mitigated-by-design | ADR-020, contract `mediaSameOrigin` + `h` | Gate-P2 | Accepts `Sec-Fetch-Site: none` from loopback (direct navigation in the kiosk). Fine, because loopback and the Host check still apply. Mismatched hash → 404 rather than 401, so existence is not revealed (better). |
| DF-19 | Medium | Mitigated-by-design | Contract 0.2.0, ADR-017 §8 (the app refuses to start on an undeclared route) | P1 | None. Verified: no operation lacks `security` or `x-auth: public`. |
| DF-20 | Medium | Mitigated-by-design | Contract `Pin` `^\d{6,8}$` | Gate-P3 | None. |
| DF-21 | Medium | Mitigated-by-design | Contract `KioskReminderCreate` / `AdminReminderCreate` | P1 (contract test), Gate-P3 | None. |
| DF-22 | Medium | Mitigated-by-design | ADR-017 §5 | P1 | None. |
| DF-23 | Low | Mitigated-by-design | Contract `HealthPublic`, ADR-017 §12 | P1 | None. |

**New findings from the v1.1 review**

| ID | Sev | CWE | Location | Issue and exploit scenario | Fix | Status |
|---|---|---|---|---|---|---|
| **DF-24** | Medium | CWE-250, CWE-653 | ADR-022 "Decode isolation": worker started "as `fc` … with no inherited secrets (clean environment)" | A clean environment does not stop a compromised decoder from reading secrets **from disk**. The worker runs as `fc`, so it can `open("/etc/family-companion/backend.env")` (Fernet key, internal token) and `/var/lib/family-companion/family.db`. A crafted JPEG/PNG/WebP that exploits a decoder (the libwebp CVE-2023-4863 class) therefore still reaches the crown jewels; only the network is blocked. | Run the worker as a **separate user** (`fc-decode`: a `systemd-run --uid=fc-decode` transient unit, or a templated `fc-decode@.service` with `InaccessiblePaths=` for the data dir and env files, `ReadWritePaths=` only the staging dir, `PrivateNetwork=yes`, `MemoryMax`/`CPUQuota`). Alternatively, confine the same-uid worker with Landlock/bubblewrap so it can only read the one input file and write the staging dir. Amend ADR-022 and ADR-018. | **Mitigated-by-design (v1.3)**: ADR-018/022 add a fifth user `fc-decode`, and `systemd/fc-decode@.service` implements it (`PrivateNetwork`, `InaccessiblePaths` for the data dir and `/etc/family-companion`, `MemoryMax=768M`, `RuntimeMaxSec=30`). The worker is still a stub; verify at Gate-P2. |
| **DF-25** | Low | CWE-311, CWE-1068 | ADR-026 "Encryption": `age` "passphrase mode (scrypt) … stored on the device only as an `age` recipient" | `age` passphrase (scrypt) mode has no public recipient. Encrypting needs the passphrase itself, so an unattended nightly job would have to store it on the device, which is the opposite of the stated intent. Implementers will either store the passphrase in `backend.env` or find that the design does not work. | Use an **X25519 recipient**: install or admin setup generates an `age` identity; only the **public recipient** is stored on the device; the private identity is given to the adult once, as a QR or printout, or as an identity file protected with an `age -p` passphrase, and is never kept on the device. Restore asks for that identity. Same UX promise: "keep this; a lost key means the backup cannot be restored". | Deferred-Gate-P11 |
| **DF-26** | Low | CWE-307 | ADR-021 "Lockout … persisted in memory" | A backend restart (watchdog, crash, update, power cut) resets the escalating lockout and the "failed attempts since last login" notice. Brute force gains little (restarts are rare and not attacker-triggerable without another bug), but the notice can be lost. | Persist the lockout state (`settings` key `auth.lockout_state`, not admin-editable, excluded from restore) and write it on each failure. | Deferred-Gate-P3 |
| **DF-27** | Low | CWE-923 | ADR-018 "Kernel-level egress" exception for approved integrations | After the first integration approval, backend.service may reach any host on 443 at the kernel layer; only `OutboundHttp` filters hosts. A code-execution bug in the backend could then exfiltrate data. | Accepted for now. At the first C-approval, prefer nftables `skuid` output rules with per-integration IP sets refreshed from DNS, or a loopback-only forward proxy owned by another user with a host allow-list. Record the choice in that integration's ADR amendment (SEC-38). | Deferred to the first C1–C8 approval |

**Open findings (v1.1):** C:0 · H:2 (DF-03, DF-04; both waiting on human decisions; Gate-P11) · M:2 (DF-15 waiting on H-SEC-6, Gate-P11; DF-24 Gate-P2) · L:3 (DF-25 Gate-P11; DF-26 Gate-P3; DF-27 at the first integration approval). **Nothing open blocks Gate 1 or Phase 1.** Every P1-Blocking control (§8.1) is now specified in ADR-017/018/019/025 and the contract, so the Phase 1 Definition of Done is "implement and verify", not "design".

**Open findings (v1.3, after the P1 code review):** design findings C:0 · H:2 (DF-03, DF-04; human decisions H-SEC-1/2; Gate-P11) · M:1 (DF-15, H-SEC-6, Gate-P11) · L:3 (DF-25, DF-26, DF-27). DF-24 is now mitigated by design (`fc-decode`). The Phase 1 code review (`docs/security/SECURITY-REVIEW.md` v1.0) found **C:0 H:0 M:0 L:13** code findings (SEC-101..SEC-113). Every P1-Blocking control in §8.1 is implemented; on-device verification (§11, end of P1) is still pending.

**Positive design decisions** (keep them): loopback-by-default with LAN only after PIN (A-16); absent-until-approved adapters plus a lockfile dependency check; a single egress factory and a socket-blocked test suite; Argon2id; server-side sessions with SameSite=Strict; RFC 9457 without traces; ID-based `/media`; a voice process with no audio write path; atomic quota ledger; `FC_OLLAMA_URL` must be loopback; secrets only in env as `SecretStr`; tokens kept encrypted and the key kept out of backups. **Added in T6:** constant-origin request trust, default deny enforced at app startup, a four-user sandbox with kernel egress deny, kiosk policy lockdown, fetch-metadata media auth with content hashes, per-caller DTOs with service-layer `Caller` checks, a data-only LLM with a PIN-gated adult profile, signed updates, and validated restore.

## 10. Decisions needed
**Human (H-SEC), still pending:**
- **H-SEC-1** LAN admin transport (P11): (A) HTTPS with a device-generated certificate and a fingerprint shown on the kiosk (**recommended**; designed in ADR-021), or (B) cleartext HTTP with a recorded risk acceptance plus compensations. Keeps DF-03 open until decided.
- **H-SEC-2 (= PRD Q19)** Phone upload (P11): (A) one-time upload code / QR → `uploadToken` (**recommended**; designed in ADR-022 and the contract), or (B) keep A-18 no-PIN. Keeps DF-04 open until decided.
- **H-SEC-5 (= H-9 / PO-6)** TTS cache on disk: **recommend yes**, under the SEC-36 conditions (alternative: in-memory only).
- **H-SEC-6** Encrypt USB backups by default (**recommended**). Note DF-25: implement it with an `age` X25519 recipient on the device and a private identity kept by the adult, not passphrase mode.
- **H-SEC-7** `unattended-upgrades` for OS and Chromium security updates, never restarting within 15 min of a reminder (**recommended**), or manual updates with an admin notice.
- **H-SEC-8** Optional hardware mic-mute switch (about INR 200). Recommended for true mute assurance.
- **H-SEC-9** SSH: disabled (**recommended**) or key-only.
- **H-SEC-10 (= PRD Q28; ADR-025) Signed releases.** Approve that `update.sh` installs only signed tags or a signed manifest, which means: (a) a maintainer signing key (SSH or GPG tag signing, or minisign/cosign) that **the human holds, offline**, with its public key pinned on the device in `/etc/family-companion/release-keys/`; (b) a signing step in every `/release`; (c) a documented key-rotation and loss procedure, because a lost key means new releases need a manual re-pin on the device. **Recommended: yes**, with SSH-signed git tags (simplest with GitHub) or minisign for the release artefact. Without it, DF-14 / AC-19 reopens (a compromised GitHub account can push code to the device).
- **H-SEC-11 (= PRD Q29; ADR-018) Four service users.** Approve running the device as four dedicated users: `fc` (backend, owns the data), `fc-voice` (mic and STT; cannot read data or the backend secrets), `fc-kiosk` (Chromium; no sudo, no data) and `ollama`. The Pi OS first user runs no service. Cost: a slightly more complex `install.sh` and debugging as the right user. Benefit: closes DF-02 and DF-08 (a voice or kiosk compromise cannot reach secrets, photos or root). **Recommended: yes.** If DF-24 is fixed with a separate user, this becomes five users (`fc-decode`); a confined same-uid worker avoids that.

**Resolved since v0.1.1 (recorded for traceability):**
- H-SEC-3 → PRD **A-22** (reminder safety rules accepted in full; ADR-023).
- H-SEC-4 → PRD **A-23** (adult profile needs the PIN; `child_safe` never goes to a cloud LLM; ADR-024).
- Shared lockout → PRD **A-24** (shared, escalating 5/15/60 min, global 30/h, notice, local CLI reset; ADR-021).
- HEIC → PRD **A-25** (JPEG/PNG/WebP accepted for all sources; HEIC rejected with guidance; ADR-022).
- Admin PIN and kiosk admin session moved to **P3** (US-094; Gate-P3 for SEC-09..SEC-12 basics).
- Admin screens by phase → PRD **A-26** (kiosk Admin mode per phase from P3; phone/LAN access in P11; see §8.2).
- **No product-owner security decisions remain open**: H-SEC-3 (A-22), H-SEC-4 (A-23) and the shared lockout (A-24) are resolved.

**Solution-architect (open requests):**
- ~~ADR-022 + ADR-018: decode-worker isolation from on-disk secrets (DF-24), before P2.~~ Done (`fc-decode`, v1.3).
- ADR-026: `age` X25519 recipient instead of passphrase mode (DF-25), before P11.
- ADR-021: persist lockout state (DF-26), before P3.
- ADR-018: note the DF-27 residual and the preferred approach at the first integration approval.
- OWNERSHIP.md: list the security must-review paths explicitly (§9.1).

## 11. Verification plan
| When | What | Who |
|---|---|---|
| Each P1 story | Code review against §8.1; SEC-40 tests green | security-reviewer, solution-architect |
| End of P1 | On a Pi: `ss -tlnp`, `systemd-analyze security`, file modes, kiosk escape attempts with a USB keyboard, Host/Origin/CSWSH tests, secret canary, outbound capture (`tcpdump`) during 10 min idle and boot = 0 application connections | security-reviewer + qa-engineer |
| P2 | Malicious-image corpus and path-traversal suite against ingest | security-reviewer |
| P5/P6 | Audio-retention filesystem audit; red-team prompt set per language; quota abuse tests | qa-engineer + security-reviewer |
| Each C1–C8 approval | Threat-model addendum + SEC-38 checklist | security-reviewer |
| P11 / release | Full ASVS L2 review of admin and upload; LAN pentest from a guest device (sniff, brute force, upload fuzz, IPv6 exposure); backup/restore tamper test; update signature test → `docs/security/SECURITY-REVIEW.md` sign-off | security-reviewer |

Tooling note (2026-12-09): no product code exists yet, so dependency audit, SAST and secret scanning do not apply. `gitleaks` and `semgrep` are not installed on the dev machine; devops should add them to CI (SEC-40). A manual secret-pattern check of the current untracked files found nothing.
Tooling note (2026-12-11, P1 code review): CI now runs gitleaks, semgrep, pip-audit and npm audit (`.github/workflows/ci.yml`). They are still not installed locally. The local review used an OSV query of `uv.lock` (0 vulnerabilities in 96 packages), `npm audit` (0 in frontend and tests/e2e) and a grep-based secret scan (0 hits). Results are in `SECURITY-REVIEW.md` §2.

### Changelog
- v0.1 2026-12-09: initial threat model (T5), aligned with ARCHITECTURE v0.1, ADR-001..016, PRD v0.2 and BACKLOG v0.1.
- v0.1.1 2026-12-09: reviewed the T4 contract (openapi.yaml, websocket-events.md, OWNERSHIP.md). Added §9.1, DF-18..DF-23 and SEC-41. SEC-09..SEC-12 moved to Gate-P3 because the contract puts the admin session in P3. Updated SEC-01, SEC-02, SEC-08, SEC-12 and SEC-21.
- v1.1 2026-12-10 (T5.1): refreshed against ARCHITECTURE v0.2, ADR-017..026 (+ amendments), openapi 0.2.0, websocket-events v0.2, PRD v0.4 (A-22..A-25) and BACKLOG v0.3 (US-094). Rewrote §9.1. Added §9.2 with per-finding status (DF-01..DF-23: 20 mitigated by design, 3 deferred pending human decisions, plus closure notes) and new findings DF-24..DF-27. Updated §10: resolved H-SEC-3/4, lockout and HEIC; added H-SEC-10 (signed releases) and H-SEC-11 (four service users).
- v1.2 2026-12-10 (T7): Gate 1 cleanup. Fixed the P11 → P3 phasing for the admin PIN and session in SEC-04/09/10/11/12, AC-02 and DF-09. Added §8.2, the admin surface by phase (PRD A-26). SEC-14c: HEIC rejected (A-25); AC-07 wording updated to match. SEC-41 stories now include US-080. §10: PO decisions marked resolved (A-22..A-24); H-SEC-10/11 mapped to PRD Q28/Q29.
- v1.3 2026-12-11 (P1 review): status after the Phase 1 secure code review (SECURITY-REVIEW.md v1.0, SEC-101..SEC-113, all Low). DF-08 marked implemented; DF-24 mitigated by design (`fc-decode`); open counts updated (§9.2); tooling note added.
