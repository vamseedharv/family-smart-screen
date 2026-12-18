# ADR-018: Service users, systemd sandboxing, kernel-level egress deny, binding and host firewall, per-service secrets
Date: 2026-12-10 · Status: Proposed (pending Gate 1; H-SEC-7 and H-SEC-9 pending human decision) · Deciders: solution-architect, security-reviewer, devops-engineer
Threat model: DF-02 (part), DF-06, DF-07, DF-08, DF-14 (installer part) · Controls: SEC-04, SEC-05, SEC-06, SEC-23, SEC-25, SEC-30, SEC-31, SEC-35 (systemd parts)

## Context
ADR-014 ran every unit as one `fc` user that loads one `.env`. The threat model found:
- **DF-08.** voice.service runs the most exposed native stack (PortAudio, ONNX Runtime, CTranslate2) and could read `FC_SECRET_KEY` and the DB.
- **DF-02.** The user that runs Chromium was undefined. On Pi OS the first user has passwordless sudo.
- **DF-07.** The app-level `OutboundHttp` guard does not cover library-internal downloads (huggingface_hub in faster-whisper, openWakeWord and Piper model fetchers, `ollama pull`), so "zero outbound" was not enforced below the app.
- **DF-06.** An IPv4-only "RFC 1918 allow-list" leaves the device's global IPv6 address open if the backend binds to `0.0.0.0`/`::`.
- **DF-14.** Ollama installed by `curl | sh` and unpinned model downloads.

## Options considered
1. **One user, app-level checks only.** Simple, but one native-library bug exposes every secret, and nothing stops library egress.
2. **Containers (Docker/Podman) per service.** Strong isolation, but GPIO, audio, Wayland and the Chromium kiosk in containers on a Pi add operational weight a small team does not need.
3. **Separate Unix users per service + systemd sandboxing directives + systemd `IPAddressDeny` egress + nftables.** Uses what Bookworm already ships; all of it is declarative in the unit files and auditable with `systemd-analyze security`.

## Decision
Option 3.

**Users (SEC-25)**
| User | Runs | Groups | Can read | Cannot read |
|---|---|---|---|---|
| `fc` | backend.service, backup.service | `gpio`, `audio`, `video`, `i2c` as needed | data dir (owner), `/etc/family-companion/backend.env`, `config/` | — |
| `fc-voice` | voice.service | `audio` only | `/etc/family-companion/voice.env` (or `LoadCredential=`), models dir | data dir, `backend.env` (`InaccessiblePaths=`) |
| `fc-kiosk` | kiosk.service (labwc + Chromium) | `video`, `render`, `input` | its own Chromium profile | data dir, both env files; **not** in `sudo`; not the Pi OS first user |
| `ollama` | ollama.service | — | models | data dir |
| `fc-decode` | `fc-decode@.service` (socket-activated image decoder, ADR-022, DF-24) | none | nothing on disk: input arrives over `/run/family-companion/decode.sock` | data dir, env files, network (`PrivateNetwork=yes`) |
No service user has a login shell or a password. The Pi OS first user is not used by any service.

**Secrets (SEC-23, SEC-06)**
- `install.sh` **generates** `FC_SECRET_KEY` (Fernet) and `FC_INTERNAL_TOKEN` (`secrets.token_urlsafe(32)`, ≥ 256 bits). They are never copied from `.env.example`.
- Split per service: `backend.env` (owner `root`, group `fc`, mode 0640) holds both; `voice.env` (`root:fc-voice`, 0640) holds **only** `FC_INTERNAL_TOKEN`. Root owns both files so a compromised service can read but never rewrite its configuration (SEC-101, amended 2026-12-13). In dev both come from the single gitignored `.env`.
- The backend and voice **refuse to start** if a secret is empty, shorter than its minimum, or equal to a `.env.example` placeholder.
- The internal token is sent only as `Authorization: Bearer`, compared with `hmac.compare_digest`, and never logged. One active voice connection at a time.

**systemd sandbox (all units unless noted)**
`NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=yes` (kiosk: `read-only`), `PrivateTmp=yes`, `PrivateDevices=` off only where hardware is needed with `DeviceAllow=` minimal (`/dev/gpiochip*`, `/dev/snd/*`, `/dev/i2c-*`), `CapabilityBoundingSet=` (empty), `AmbientCapabilities=` (empty), `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `SystemCallFilter=@system-service`, `SystemCallArchitectures=native`, `LockPersonality=yes`, `RestrictSUIDSGID=yes`, `RestrictNamespaces=yes`, `ProtectKernelTunables=yes`, `ProtectKernelModules=yes`, `ProtectControlGroups=yes`, `UMask=0077`.
- backend: `ReadWritePaths=/var/lib/family-companion`.
- voice: **no** `ReadWritePaths`, `InaccessiblePaths=/var/lib/family-companion /etc/family-companion/backend.env`, `LimitCORE=0` (no core dumps that could contain audio; SEC-35).
- Target: `systemd-analyze security` exposure ≤ 4.5 for backend and voice.

**Kernel-level egress (SEC-25, SEC-31; second layer behind ADR-011's `OutboundHttp`)**
- voice.service and ollama.service: `IPAddressDeny=any` + `IPAddressAllow=localhost`, permanently.
- backend.service: the same until an integration is approved. Each approval adds a documented exception in a drop-in (`IPAddressAllow=` cannot express hostnames, so an approved integration widens backend egress to `any` for TCP 443 and relies on `OutboundHttp` for host filtering; this is recorded in that integration's ADR amendment). From P11, `IPAddressAllow=` also includes the LAN ranges so replies reach phones.
- Runtime model env: `HF_HUB_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`; explicit local model paths; no auto-download; no pickle-based model loading (`torch.load`) at runtime.

**Models and Ollama (SEC-30, SEC-31)**
- Whisper, openWakeWord, Piper voices, YuNet and Gemma are downloaded **only** by `install.sh` from pinned versions with SHA-256 checks, into a root-owned read-only directory (`/opt/family-companion/models`).
- Ollama override: `OLLAMA_HOST=127.0.0.1:11434`, `OLLAMA_ORIGINS` **unset** (never `*`), own user, egress deny at runtime. Installed from a pinned release with SHA-256 verification; no `curl | sh` in `install.sh` or `update.sh`. Version tracked for advisories (CVE-2024-28224, CVE-2024-37032 class). Models pulled by `install.sh` only, with a pinned tag and a recorded digest. The backend validates that `FC_OLLAMA_URL` is loopback (ADR-010). Dev machines must not set `OLLAMA_HOST=0.0.0.0`.

**Binding (SEC-04)**
- Default `FC_BIND_HOST=127.0.0.1` (a literal IPv4, not `localhost`).
- Startup **refuses** `0.0.0.0`, `::` and any non-private address.
- A LAN bind needs P11 + a PIN set + a **specific private IPv4** (or an explicit ULA/link-local IPv6). It is also refused when `FC_ENV=dev` or the dev simulator is mounted.

**Host firewall (SEC-05)**
- `install.sh` applies an nftables ruleset: default **drop** inbound for IPv4 and IPv6; allow loopback and established/related.
- P1: nothing else is open; 8000 and 11434 are dropped from non-loopback as defence in depth.
- From P11: tcp/8000 from RFC 1918 IPv4 and `fe80::/10`, `fd00::/8` only; all other inbound IPv6 dropped. No UPnP/NAT-PMP.
- SSH: **disabled by default** (recommended), or key-only with `PasswordAuthentication no` if the human wants it. **Pending human decision H-SEC-9**; both options are one `install.sh` flag (`--ssh=off|key`), so neither blocks the design.
- mDNS: not advertised in P1; from P11, only `<host>.local` for the admin URL.

**OS updates (SEC-32 OS part) — pending human decision H-SEC-7.** Recommended: `unattended-upgrades` for Debian and Raspberry Pi security updates (including Chromium), in a nightly window that never restarts services within **15 minutes of a reminder** (PRD v0.4 assumption; the maintenance script asks the backend over loopback for the next due time and defers otherwise). Alternative kept viable: manual `apt` updates via `update.sh`, with a "security updates pending" admin notice. This is OS-level egress (apt), not application egress, and is listed in the egress inventory.

## Consequences
- A compromised voice.service cannot read the Fernet key, the DB or photos, cannot write audio anywhere, and cannot reach the network.
- A kiosk escape lands as `fc-kiosk`: no sudo and no data access (ADR-019 closes the escape itself).
- Library-internal downloads fail closed instead of silently reaching the internet; model updates happen only through `install.sh`/`update.sh`.
- On Windows/macOS dev machines none of this applies; the same code runs, and the unit files are verified on the Pi and by a CI lint of the unit files (`systemd-analyze verify` on the ubuntu runner).
- devops-engineer owns the unit files and `install.sh`; security-reviewer must review them (OWNERSHIP.md).

## Verification
`ss -tlnp` shows 8000 and 11434 on 127.0.0.1 only (P1); `systemd-analyze security backend.service voice.service` ≤ 4.5; `sudo -u fc-voice cat /etc/family-companion/backend.env` and reading the data dir fail; `id fc-kiosk` shows no `sudo`; a 10-minute `tcpdump` during idle and boot shows 0 application connections; the backend refuses `FC_BIND_HOST=0.0.0.0` and `::` and placeholder secrets; `nft list ruleset` matches the expected ruleset.

## Amendment 2026-12-10 (T6.1, threat model v1.1)
- **DF-24 (Gate-P2):** a fifth system user, `fc-decode`, runs the image decoder through `fc-decode.socket` (owned by `fc`, mode 0660) and `fc-decode@.service` (`PrivateNetwork=yes`, `InaccessiblePaths=` for the data dir and `/etc/family-companion`, no writable path, `MemoryMax=768M`, `RuntimeMaxSec=30`). See ADR-022. PRD Q29 (H-SEC-11) asked about four users; with this fix the layout is five. If the human prefers four, the Landlock-confined same-uid worker in ADR-022 is the alternative.
- **DF-27 (Low, deferred to the first C1–C8 approval):** the egress exception above (backend widened to any host on TCP 443 once an integration is approved) is a tracked residual. At the first approval, prefer nftables output rules matched on the backend uid (`meta skuid fc`) with per-integration IP sets refreshed from DNS, or a loopback forward proxy run by another user with a host allow-list. Record the choice in that integration's ADR-011 amendment (SEC-38).
