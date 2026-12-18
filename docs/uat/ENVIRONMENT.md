# UAT environment (Phase 1)

Owner: devops-engineer · Set up: 2026-12-13 · Host: the Windows dev PC, repo `C:\Vamseedhar\family-smart-screen`

## What is running

| Item | Value |
|---|---|
| Kiosk UI (Vite dev server) | <http://localhost:5173> (use `localhost`, not `127.0.0.1`) |
| Backend API | <http://127.0.0.1:8000> (health: <http://127.0.0.1:8000/api/v1/health>) |
| Profile | `FC_ENV=dev`, `hardware.profile=mock`, timezone `Asia/Kolkata`, bind `127.0.0.1` only |
| Data dir (isolated from QA and dev) | `.uat-data\data\` (SQLite), gitignored |
| Logs | `.uat-data\backend.err.log` (uvicorn writes to stderr), `.uat-data\frontend.log` |
| PIDs | `.uat-data\pids.json`. Restarted 2026-12-18: backend **8348**, frontend (node/vite) **12924**. They change after every start, so always read the file |
| Port note | 8000 and 5173 were free, so the defaults are used (`FC_BACKEND_PORT` is only needed if you start with `-BackendPort`) |

Seeded data: the Phase 1 seed inserts one `night_settings` row (enabled, 22:00 to 06:00, brightness 0.20, amber clock, DND on, snooze 10 min, max 3). Nothing else exists to seed in P1 (no family members, photos or reminders; those arrive with P2+ stories), so none was invented. The Photo Frame placeholder, clock and mode switching are what P1 shows.

## Start, stop, status, reset

Run from the repo root. The processes are started detached and keep running after the shell closes.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 start     # migrate + seed, start backend and Vite, wait until both answer
powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 status    # pids and HTTP status of both
powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 stop      # stops only the PIDs recorded in pids.json
powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 reset     # stop, delete .uat-data\data, migrate + seed, start
powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 start -BackendPort 8010   # if 8000 is taken by something else
```

`start` drops a stale `pids.json` by itself (recorded PIDs gone or recycled by another program after a reboot; `uat.ps1 prune` does only that) and keeps the data. It refuses to run only if a recorded process is still ours and alive, or if the ports are busy (it never kills a process it did not start). With a non-default backend port the script sets `FC_BACKEND_PORT` for Vite itself.

Manual equivalent (Git Bash): `FC_DATA_DIR=.uat-data/data FC_ENV=dev bash scripts/dev/run.sh --no-reload` (this runs in the foreground and uses your `.env`).

## Reset the data

- Full reset: `uat.ps1 reset` (see above). The database is recreated and seeded; the dev clock offset and any simulated state return to defaults because the backend restarts.
- Clock only: `PUT /api/v1/dev/sim/clock` with `{"offset_seconds":0}` (see below).
- Never point UAT at `.\data\` (dev) or QA's data directories.

## Dev-simulator cheat sheet (curl)

The backend's request-trust rules apply even in dev (ADR-017):
- every call needs `X-FC-Client: kiosk`;
- `Host` must be `127.0.0.1:8000` or `localhost:8000` (or `localhost:5173` through Vite);
- state-changing calls (POST, PUT) also need an `Origin` header that matches (`http://127.0.0.1:8000`, or `http://localhost:5173` when going through Vite) and `Content-Type: application/json`; without `Origin` they return 403 `request.bad_origin`;
- the `/dev/sim/*` routes exist only in the dev profile with the mock hardware.

Set these once in Git Bash:

```bash
B=http://127.0.0.1:8000/api/v1
H=(-H "Host: 127.0.0.1:8000" -H "Origin: http://127.0.0.1:8000" -H "X-FC-Client: kiosk" -H "Content-Type: application/json")
```

| Do this | Command | Expected |
|---|---|---|
| Health | `curl -s "${H[@]}" $B/health` | 200, `status: ok`, `hardware_profile: mock` |
| Current mode | `curl -s "${H[@]}" $B/mode` | 200 JSON (`mode`, `stack`, `inactivity_deadline`, `media_playing`) |
| Press the Mode button (short) | `curl -s -X POST "${H[@]}" $B/dev/sim/buttons/mode -d '{"press":"short"}'` | 202 |
| Long-press Snooze/Done (= Done) | `curl -s -X POST "${H[@]}" $B/dev/sim/buttons/snooze_done -d '{"press":"long"}'` | 202 |
| Other buttons | `buttons/ask`, `buttons/mute` (body optional, default short) | 202 |
| PIR motion and light level | `curl -s -X POST "${H[@]}" $B/dev/sim/sensors -d '{"pir_motion":true,"light_lux":120}'` | 202 (at least one field required) |
| Advance the clock by one hour | `curl -s -X PUT "${H[@]}" $B/dev/sim/clock -d '{"offset_seconds":3600}'` | 200 `{"now": ...}` |
| Jump to a time (UTC) | `curl -s -X PUT "${H[@]}" $B/dev/sim/clock -d '{"set_to":"2026-12-13T16:30:00Z"}'` | 200 |
| Reset the clock | `curl -s -X PUT "${H[@]}" $B/dev/sim/clock -d '{"offset_seconds":0}'` | 200 |
| Pretend media is playing (counts as activity) | `curl -s -X PUT "${H[@]}" $B/dev/sim/media-playing -d '{"playing":true}'` (then `false`) | 204, `media_playing` in `/mode` follows |
| Back to Photo Frame | `curl -s -X POST "${H[@]}" $B/mode/home` | 200 |
| Utterance injection | `POST $B/dev/sim/utterance {"text":"..."}` | Voice is a P5 story: not expected to do anything in P1 |

Through the Vite proxy (what the browser does) use `localhost:5173` instead:

```bash
curl -s -X POST -H "Origin: http://localhost:5173" -H "X-FC-Client: kiosk" -H "Content-Type: application/json" \
  http://localhost:5173/api/v1/dev/sim/buttons/mode -d '{"press":"short"}'
```

ARCHITECTURE section 9.2 also describes a `/dev` simulator panel in the Vite dev server (<http://localhost:5173/dev>); I did not exercise it.

## Checks done at setup (2026-12-13)

- `http://localhost:5173` renders the kiosk ("Photo Frame", clock, Mode and Settings controls).
- `GET /api/v1/health` returns 200 with `hardware_profile: mock`, all integrations `disabled`.
- Simulator: button press 202, sensors 202, clock shift and reset 200, media-playing 204 (and `/mode` shows `media_playing: true` while on), `/mode/home` 200. All of them 403 without a matching `Origin`, as designed.
- Through the Vite proxy: mode read 200 and a simulated button press 202.
- Not exercised: voice, photos, reminders, Ollama (P2+ or optional; Ollama shows `ok` in the health body only because it is not required in P1).

## Known limits

- This is a dev PC environment, not the Pi: no systemd, no kiosk browser lockdown, no nftables. Pi-only checks are in `docs/release/RUNBOOK.md` section 4.
- Vite and uvicorn run without auto-reload (stable for UAT). If you change code, run `uat.ps1 stop` then `start`.
- If the PC sleeps or reboots the processes end; run `uat.ps1 status`, then `start`.
