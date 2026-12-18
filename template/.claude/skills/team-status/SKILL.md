---
name: team-status
description: Summarise the current state of the agent team and delivery - tasks by status and owner, blockers, open bugs/findings, gate status. Run as /team-status.
disable-model-invocation: true
---

Give the human a concise status report. Do not start new work.

1. Read the shared task list: count tasks by status (pending / in progress / blocked / completed), grouped by owner.
2. List **blockers**: blocked tasks, teammates waiting on someone, and stale in-progress tasks with no recent activity.
3. Count open bugs in `docs/qa/bugs/` and open security findings in `docs/security/` by severity.
4. Show the gate status from `docs/approvals.md` (Gate 1 / 2 / 3: approved on <date> or pending).
5. Give the next 3 actions you recommend, and say which of them need the human.
Keep it under 25 lines.
