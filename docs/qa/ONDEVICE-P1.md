# On-device checklist, Phase 1 (manual / deferred)
Owner: qa-engineer · Status: Not run (no Pi available) · Source of the check list: `docs/release/RUNBOOK.md` section 4 (20 checks) and TRACEABILITY section 3.

Scenarios US-007 and US-008 on the device, plus the hybrid rows (T-002-S03, T-009-F05/F06, T-010-S01, T-011-F02/F03), are proven only on a Pi. The automated half (static unit/policy/flag assertions) is in `tests/integration/test_us007_us008_static.py`. Record for each check: date, Pi model, `systemctl --version` (Bookworm = systemd 252, ADR-028 D9), command transcript or photo, result.

| Run | Check (RUNBOOK section 4 #) | Scenario IDs | Result | Evidence |
|---|---|---|---|---|
| | 1 install.sh clean + re-run | T-007-F02, T-011-F02 | Not run | |
| | 2 systemd-analyze security <= 4.5 (backend, voice) | T-007-S03 | Not run | |
| | 3 fc-voice denied on backend.env and data dir | T-007-S03, T-007-S02 | Not run | |
| | 4 five service users, none in sudo/adm | T-007-S03 (Q29) | Not run | |
| | 5 kill -9 backend/voice/Chromium recover <= 15 s | T-007-F03, T-008-F03 | Not run | |
| | 6 SIGSTOP backend: watchdog restart | T-007-F04 | Not run | |
| | 7 five cold boots to Photo Frame (Pi 5 <= 60 s, Pi 4 <= 90 s) | T-007-F06 | Not run | |
| | 8 nmap from LAN host (v4 and v6) | T-007-S01, T-011-F03 | Not run | |
| | 9 SSH disabled, survives re-install | Q24 | Not run | |
| | 10 tcpdump boot + 10 min idle, zero non-local | T-010-S01 | Not run | |
| | 11 USB keyboard escape matrix | T-008-S04 | Not run | |
| | 12-14 URL allow-list, user, chrome://policy | T-008-S01/S02 | Not run | |
| | 15 60 min idle: no screen blanking | T-008-F04 | Not run | |
| | 16 boot with backend masked: black screen, WARNING per 60 s, Chromium <= 5 s after health | T-008-F02 (A-14) | Not run | |
| | 18 Ollama 127.0.0.1:11434, user ollama | T-007-F05, S05 | Not run | |
| | 19-20 systemd-analyze verify; labwc/ProtectSystem | T-007 | Not run | |
| | GPIO chip failure + optional device absent on hardware | T-009-F05/F06 | Not run | |
| | 21 voice.service sees /tmp, /var/tmp, /dev/shm read-only | T-007-S03 | Not run | |
| | 22 service user cannot write its env file (root:fc 0640) | T-007-S02, T-011-F02 (SEC-101) | Not run | |
| | 23 fc-kiosk not in `input`; keyboard and touch work | T-008-S01 (SEC-108) | Not run | |
| | 24 first user needs sudo password; sysrq 0; serial getty state | T-007-S03 | Not run | |
| | 25 maintenance boot (`systemd.unit=multi-user.target`): kiosk off, backend and voice still running, tty1 login first user only, SSH masked; leave and re-check section 7 | T-007-F08 (BACKLOG v0.6) | Not run | |
