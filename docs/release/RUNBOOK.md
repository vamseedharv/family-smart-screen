# Family Companion: deployment runbook (Phase 1 baseline)

Owner: devops-engineer · Status: Draft for Gate 2 · Applies to: Raspberry Pi 5 (8 GB), Raspberry Pi OS Bookworm 64-bit · Related: ADR-018, ADR-019, ADR-025, US-007, US-008

> Nothing here is run by an agent. A human installs, updates and rolls back, at the device. Pushing, tagging and deploying always need explicit human approval. `scripts/update.sh` (signed releases, automatic rollback) arrives in P11 (US-090); until then, updates are "re-run `install.sh` from a verified checkout".

## 1. Layout on the device

| Path | Owner | Mode | Content |
|---|---|---|---|
| `/opt/family-companion/app` | root | 755 | Code, `config/`, built `frontend/dist`, `scripts/`, `systemd/` |
| `/opt/family-companion/venv`, `/tools` | root | 755 | Python env (frozen, hash-checked), uv bootstrap |
| `/opt/family-companion/models` | root | 755 | Models (placed by the installer only; none in P1) |
| `/etc/family-companion/backend.env` | root:fc | 640 | `FC_ENV=prod`, bind, paths, `FC_SECRET_KEY`, `FC_INTERNAL_TOKEN` |
| `/etc/family-companion/voice.env` | root:fc-voice | 640 | `FC_INTERNAL_TOKEN` only |
| `/var/lib/family-companion` | fc | 700 | `family.db`, caches, backups |
| `/etc/chromium/policies/managed/fc.json` | root | 644 | Chromium kiosk policy |
| `/etc/family-companion-kiosk/labwc/` | root | 755 | labwc config without keybinds |
| `/etc/family-companion/nftables.nft` | root | 644 | Host firewall, included from `/etc/nftables.conf` |

Users (all system users, no shell, no password, none in `sudo`): `fc`, `fc-voice`, `fc-kiosk`, `fc-decode`, `ollama`. Units: `backend.service`, `voice.service`, `kiosk.service`, `ollama.service` (+ drop-in), `fc-decode.socket` / `fc-decode@.service` (enabled from P2).

## 2. Install

See README "Install on the Raspberry Pi". Summary: build `frontend/dist` on a PC, copy the repo to the Pi, `sudo bash scripts/install.sh --frontend-dist <dir>`, `sudo reboot`.

Prerequisite for Ollama (optional in P1): pin it once in `scripts/models.lock` (URL + SHA-256 verified by a human against the publisher's release page), then re-run the installer. Without a pin the installer skips Ollama with a warning and the backend runs without it. `--require-ollama` makes the missing pin an error.

## 3. Smoke checks after install (5 minutes)

```bash
systemctl is-active backend voice            # active active
curl -fsS http://127.0.0.1:8000/api/v1/health # HTTP 200
ss -tlnp                                      # 8000 (and 11434) on 127.0.0.1 only; nothing on :22
sudo nft list table inet fc_filter            # policy drop on input and forward
journalctl -u backend -u voice -u kiosk -b --no-pager | tail -50
```

## 4. On-device acceptance checks (cannot be run on a PC; none has been run yet)

These close US-007, US-008, US-010 and US-011 security criteria. Record results in `docs/qa/` (qa-engineer) with the date and the Pi model.

| # | Check | Expected | Story / control |
|---|---|---|---|
| 1 | Clean Bookworm 64-bit image, `sudo bash scripts/install.sh ...`, then run it a second time | Exit 0 both times, no duplicated users, env lines or include lines | US-007 |
| 2 | `systemd-analyze security backend.service voice.service` | Exposure 4.5 or lower for both (tune `DeviceAllow`, `SystemCallFilter` if higher) | SEC-25 |
| 3 | `sudo -u fc-voice cat /etc/family-companion/backend.env` and `ls /var/lib/family-companion` | Permission denied | SEC-25, SEC-23 |
| 4 | `id fc fc-voice fc-kiosk fc-decode ollama`; `getent passwd \| awk -F: '$3>=1000'` | None in `sudo`, `adm`; only the Pi first user has uid 1000; no unexpected extra users | Q29, US-007 |
| 5 | `sudo kill -9 $(systemctl show -p MainPID --value backend)`; same for voice and for Chromium | Health 200 again within 15 s; kiosk visible again within 15 s | NFR-05, US-007, US-008 |
| 6 | Hang the backend (`sudo kill -STOP <pid>`) | Watchdog restarts it within about 30 s; journald shows the watchdog restart | US-007 |
| 7 | Power-cycle 5 times; time to Photo Frame | At most 60 s on a Pi 5 (90 s on a Pi 4); report the maximum | A-13 |
| 8 | From another LAN host: `nmap -p 22,8000,11434 <pi>` and the same over IPv6 | All filtered or closed | SEC-05, DF-06 |
| 9 | `sudo systemctl status ssh`; reboot; `ss -tlnp \| grep :22`; re-run the installer | masked / inactive, nothing on 22, still disabled | Q24 |
| 10 | 10-minute `tcpdump -i any not host 127.0.0.1 and not ::1` across boot and idle | No application connections (apt/NTP/DHCP excluded and listed) | US-010, SEC-25 |
| 11 | Kiosk escape test with a USB keyboard: compositor shortcuts, Ctrl+Alt+F2..F6, Ctrl+L, Ctrl+T, F12, Alt+F4 | Nothing opens; no VT; no address bar; devtools unavailable | SEC-26, ADR-019 |
| 12 | In Chromium navigate (via a test page link or policy test) to a non-allow-listed URL | Blocked by `URLBlocklist` | SEC-26 |
| 13 | `ps -o user= -C chromium-browser,chromium \| sort -u`; `id fc-kiosk` | `fc-kiosk`, not in `sudo` | US-008 |
| 14 | `chrome://policy` (from the dev shell or a maintenance boot) | Shows the policies from `fc.json` as applied | US-008 |
| 15 | 60 minutes idle in Photo Frame | Screen never blanks (no DPMS) | US-008 |
| 16 | Boot with the backend stopped (`systemctl mask backend` for the test), watch the screen and journal | Black screen, one WARNING per 60 s from `kiosk.sh`, no browser opened; backend started later: Chromium within 5 s | US-008 |
| 17 | `sudo systemctl start fc-decode.socket` (from P2) and send a file | Worker runs as `fc-decode`, cannot read data dir or env files, dies within 30 s | DF-24 |
| 18 | `ss -tlnp`, `ps`, `systemctl status ollama` with Ollama installed | 11434 on 127.0.0.1 only; runs as `ollama`; `OLLAMA_ORIGINS` unset | SEC-30 |
| 19 | `systemd-analyze verify /etc/systemd/system/*.service` | No errors (CI does this against stubs; confirm the real paths) | SEC-32 |
| 20 | Confirm `labwc -S` exits when Chromium exits and `kiosk.service` restarts the session; confirm `ProtectSystem=strict` lets labwc create the Wayland socket in `/run/user/<uid>` | Session returns each time; if not, relax to `ProtectSystem=full` in `kiosk.service` and tell security-reviewer | ADR-019 |
| 21 | `sudo nsenter -t $(systemctl show -p MainPID --value voice) -m -- sh -c "touch /tmp/x /var/tmp/x /dev/shm/x"` | All three fail (read-only) | SEC-107 |
| 22 | `sudo -u fc sh -c "echo x >> /etc/family-companion/backend.env"` | Permission denied (root-owned, 0640) | SEC-101 |
| 23 | `id fc-kiosk`; use a USB keyboard and the touchscreen in the kiosk | No `input` group; keyboard and touch still work | SEC-108 |
| 24 | As the first user: `sudo -k; sudo true`; `cat /proc/sys/kernel/sysrq`; `systemctl is-enabled serial-getty@ttyAMA10` | Password asked; `0`; `masked` | SEC-111 |
| 25 | Enter and leave maintenance mode (section 7) | Login on tty1 while in it; all section 7 checks pass after leaving | Review section 5 |

## 5. Update (until P11's `update.sh`)

1. Back up: stop nothing; copy `/var/lib/family-companion` to a USB stick as root (`sudo cp -a`), or note that P11's encrypted `backup.sh` does not exist yet.
2. Obtain the new version from a source you trust, verify the signed tag on your PC (`git verify-tag <tag>`), build `frontend/dist` on the PC, copy both to the Pi.
3. `sudo bash scripts/install.sh --frontend-dist <dir>`. It preserves secrets and data, re-applies units and policy, migrates the database and restarts backend and voice.
4. Run the smoke checks in section 3.

## 6. Rollback

- Code: re-run `install.sh` from the previous verified checkout (and its `frontend/dist`). Units, policy and firewall are re-applied; secrets are kept.
- Database: migrations are reversible per story; for a bad migration restore the copy taken in "Update" step 1 with the backend stopped: `sudo systemctl stop backend voice && sudo cp -a <backup>/. /var/lib/family-companion/ && sudo chown -R fc:fc /var/lib/family-companion && sudo systemctl start backend voice`.
- Emergency access to a shell: use the maintenance boot in section 7.

## 7. Maintenance without SSH (maintenance boot)

SSH is disabled and masked (Q24) and is **never unmasked**, not even for maintenance. Service users have no shell, VT switching is off (`NAutoVTs=0`, `ReserveVT=0`), the serial console and Magic SysRq are closed, and the installer removes tty1 autologin and the first user's passwordless sudo. The one sanctioned local login is the **maintenance boot**.

**One-time prerequisite.** The Pi OS first user is the only account with a password and sudo. Set a strong password (`passwd`), write it down and keep it **offline** (not in the repository, chat or the device). The installer refuses to run while that user has no usable password, because it removes passwordless sudo.

**Enter maintenance mode**
1. Shut the Pi down and remove the SD card. Put it in a PC and open `cmdline.txt` on the boot partition (a single line).
2. Append ` systemd.unit=multi-user.target` to that line. Save, eject, put the card back, power on.
3. The kiosk (WantedBy `graphical.target`) does not start; backend and voice do (reminders still sound). tty1 shows a login prompt. Log in as the first user; `sudo` asks for the password.

**Leave maintenance mode (do not skip)**
1. Shut down, remove the card, delete ` systemd.unit=multi-user.target` from `cmdline.txt`, put the card back, boot.
2. Verify:

| Check | Expected |
|---|---|
| `cat /proc/cmdline` | no `systemd.unit=` |
| `systemctl is-active kiosk.service` | `active` |
| `systemctl is-enabled ssh.service` | `masked` |
| `sudo nft list table inet fc_filter` | contains `policy drop` |
| `cat /proc/sys/kernel/sysrq` | `0` |

If maintenance changed the installation, re-run `sudo bash scripts/install.sh` from a verified checkout; `verify_install` prints a WARNING while `systemd.unit=` is still on the kernel command line.

## 8. Releases (devops, human approved)

Semantic versioning, `CHANGELOG.md` (Keep a Changelog), a signed git tag, release notes in `docs/release/`. The tag signature or a signed manifest is what `update.sh` will verify on the device (ADR-025, Gate-P11). `frontend/dist` is attached as a release artefact with its SHA-256 in the notes (the installer verifies a tarball against `--frontend-sha256`). Not done in Phase 1.

## 9. Open items for the human or other owners

| Item | Owner |
|---|---|
| Pin Ollama (URL and SHA-256) in `scripts/models.lock` | human + devops |
| Kiosk `ProtectSystem=strict` (check 20) | security-reviewer |
| Unattended OS updates (Q22 / H-SEC-7) not implemented | human decision |
| Hardware mic-mute switch (H-SEC-8) | human decision |
| `update.sh`, `backup.sh`, backup timer. `update.sh` must also back up the database before running migrations (architect review N-5; not in `install.sh` today, so step 1 of section 5 stays manual) | P11 (US-089, US-090) |
| Real `decode_worker` module path for `fc-decode@.service` | backend-engineer (P2) |
