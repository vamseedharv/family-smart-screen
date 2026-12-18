# ADR-004: Reminder scheduling with APScheduler 3.x, DB as source of truth, boot reconciliation
Date: 2026-12-09 · Status: Proposed (pending Gate 1) · Deciders: solution-architect

## Context
APScheduler is fixed (REQ §3). Reminders must:
- fire < 1 s after they are due (NFR-02);
- survive reboot and power loss (NFR-06);
- repeat if unacknowledged, and support snooze limits and repeat rules (FR-060..064);
- handle reminders that came due while the device was off (PRD A-05).

APScheduler 4.0 is still a pre-release with breaking changes.

## Options considered
1. **APScheduler with a persistent SQLAlchemy job store** (pickled jobs in SQLite). Pros: built in. Cons: two sources of truth (jobs vs `reminders`); pickles break across code changes; misfire semantics are hard to reason about.
2. **APScheduler 3.x with an in-memory job store, the `reminders` table as the only truth, and reconciliation on startup and on every change.** Pros: one truth, simple, testable. Cons: we write the reconciliation (small).
3. **APScheduler 4.0 alpha.** Rejected: unstable API.
4. **Own asyncio timer loop.** Pros: tiny. Cons: REQ fixes APScheduler, and the cron-like jobs (night, quiz, sync, backup) benefit from it.

## Decision
Option 2, with `AsyncIOScheduler` + `MemoryJobStore`, wrapped in `services/reminders/scheduler.py`.

**Jobs per active reminder**:
- one date job for its next fire time (`snooze_until` if snoozed, else `due_at`);
- a pre-render job 2 min before (TTS warm-up);
- an optional pre-alert job.

**Firing and repeats**:
- Firing uses a **compare-and-set** UPDATE, so an occurrence fires exactly once.
- Unacknowledged alerts repeat N times (default 3, every 2 min), then become `missed`.

**Done on a repeating reminder**: rolls `due_at` to the next occurrence and sets `scheduled`. The next occurrence comes from `repeat_rule` (once/daily/weekdays/weekly/`custom:` RRULE subset via python-dateutil), computed in the configured time zone.

**On startup**:
- A reminder overdue by less than `missed_grace_minutes` (30) fires now; anything older becomes `missed`.
- A wall-clock heartbeat detects an unsynced clock after power loss.

**Other jobs**: night, quiz, Google sync (if approved), backup triggers and pruning use cron jobs in the same scheduler.

## Consequences
- A restart means reconciling from the DB; there is nothing to migrate in a job store.
- In-memory repeat attempt counters are lost on reboot (A-05 covers this).
- Moving to APScheduler 4 later touches one module.
