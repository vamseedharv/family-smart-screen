---
name: uat
description: Phase 4 of product delivery - runs User Acceptance Testing with the uat-specialist acting as the end user in a real browser, routes defects to engineers, and gets business sign-off from the product-owner. Run as /uat [optional scenario filter].
disable-model-invocation: true
argument-hint: "[optional: scenario IDs or persona to focus on]"
---

You are the **team lead / engineering manager** running UAT. You coordinate; the UAT specialist and product owner make the calls.

Focus: $ARGUMENTS (if empty, run the full UAT plan)

## Preconditions
- `docs/approvals.md` records Gate 2 approval and `docs/qa/QA-REPORT.md` says GO. Otherwise, tell the human what's missing and stop.

## Steps
1. **Team**: create (or reuse) an agent team with `uat-specialist`, `product-owner`, `devops-engineer`, `frontend-engineer`, `backend-engineer` and `qa-engineer`, named exactly like their agent types. Spawn the engineers only when a defect needs fixing.
2. **Environment**: `devops-engineer` starts the app locally with realistic seed data per `CLAUDE.md` and confirms the URLs work.
3. **Plan**: `uat-specialist` writes or updates `docs/uat/UAT-PLAN.md` from the PRD personas and journeys. `product-owner` reviews the plan to confirm it covers every MVP business outcome.
4. **Execute**: `uat-specialist` runs every scenario through the real UI with the Playwright browser tools, saving evidence to `docs/uat/evidence/`, and writes `docs/uat/UAT-REPORT.md`.
5. **Fix loop**: each defect becomes a task for its owning engineer. `qa-engineer` adds a regression test for it, then `uat-specialist` re-runs the failed scenarios. Usability issues go to `product-owner`, who decides whether to fix them now or log them in the backlog.
6. **Business sign-off**: `product-owner` reviews the report and writes `docs/uat/SIGNOFF.md` with ACCEPTED or REJECTED and the reasons.
7. **Gate 3 - stop and report to the human**: scenarios passed/total, open defects, usability backlog, the PO decision and a Go/No-Go recommendation. **STOP**. When the human approves, record it in `docs/approvals.md` and tell them to run `/release`.
