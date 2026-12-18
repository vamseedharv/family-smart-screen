## What and why
<!-- Story id (US-###), one or two sentences. -->

## Checklist
- [ ] Branch is `feat/US-###-<slug>`; Conventional Commits; no push to `main`
- [ ] `.claude/quality-gates.txt` passes locally (`bash scripts/ci/run-gates.sh`)
- [ ] Contract unchanged, or an ADR plus a heads-up to backend, frontend and QA
- [ ] No secrets; new `FC_*` variables are in `.env.example` and announced to devops
- [ ] Docs updated (README, runbook, user guide where relevant)
- [ ] Touches `systemd/`, `scripts/install.sh`, `scripts/kiosk.sh`, nftables or `.github/` security scans: security-reviewer has reviewed it

## How I tested it
<!-- Commands and results. On-device checks that still need a Pi: list them. -->
