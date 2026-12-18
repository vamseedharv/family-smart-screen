# ADR-003: Persistence: SQLite (WAL) + SQLAlchemy 2.0 + Alembic, REQ §6 schema verbatim
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
SQLite is fixed (REQ §3), and so is the table and column list (REQ §6, FR-002, US-002). Still open:
- the access layer and the migration tool;
- durability settings;
- how to handle the §6 tables without an obvious key (`night_settings`, `settings`, `llm_usage`);
- types for dates and JSON.

Reminders must survive a killed process and a power loss (NFR-06, US-002). Whether extra columns are allowed is human question Q4.

## Options considered
1. **Raw `sqlite3` + hand-written SQL migrations.** Pros: no dependency. Cons: no drift detection, more boilerplate, weak typing.
2. **SQLAlchemy 2.0 (typed ORM + Core) + Alembic.** Pros: industry standard, typed, reversible migrations, autogenerate + drift check, batch mode for SQLite ALTERs. Cons: a learning curve and one more layer.
3. **SQLModel / Peewee / Tortoise.** Pros: less code. Cons: smaller ecosystems or thinner migration support.

## Decision
Option 2. The app uses SQLAlchemy 2.0 async with `aiosqlite`. Migrations use Alembic (sync driver, `render_as_batch=True`) in `backend/db/migrations/`.

Pragmas on every connection: `journal_mode=WAL`, `synchronous=FULL` (durable commits for reminders; writes are rare), `foreign_keys=ON`, `busy_timeout=5000`. The backend is the **only** writer; voice.service has no DB access.

Schema rules:
- **Columns exactly as REQ §6.** Only constraints and indexes are added on existing columns (PKs, FKs, CHECKs and indexes, listed in ARCHITECTURE §4.3).
  - The `repeat_rule` CHECK allows `once|daily|weekdays|weekly|custom:<RRULE body>`.
- **Keys for the awkward tables:**
  - `settings.key` is the PK.
  - `llm_usage` has a composite PK `(date, provider)`.
  - `night_settings` has no PK. It is a single-row table accessed with SQLAlchemy Core, and its repository enforces the single row. Revision 0001 inserts that row with the PRD defaults.
- **Types:**
  - Timestamps are ISO-8601 UTC text.
  - Wall-clock values are local, in the configured IANA time zone.
  - JSON columns are TEXT validated by Pydantic.
  - Booleans are INTEGER 0/1.
- **Migration discipline:**
  - Every migration has a tested `downgrade()`.
  - A test checks for drift between the ORM and the migrations.
  - Migrations run in the install/update scripts after a backup, and as an idempotent `ExecStartPre`. The app never creates tables itself.
- **Not baked in:** the proposed additive changes (X1–X12) are listed separately in ARCHITECTURE §4.7.

## Consequences
- The schema is durable, reversible and testable, and a good fit for a small team.
- `synchronous=FULL` costs a little write latency, which is negligible at household scale.
- Until Q4 is decided, missing fields are stored in `settings`. That interim code may need migrating later.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **File modes (SEC-23, P1-B; US-002).** The data dir is 0700 and `family.db`, `-wal` and `-shm` are 0600, via `UMask=0077` on the units and an explicit `os.umask(0o077)` at backend start (so dev and tests match).
- **No string-built SQL (SEC-19).** Bound parameters only; ruff `S608` on.
- **Reserved settings keys (SEC-09).** `admin.pin_*` keys are reserved and never `admin_editable` (ADR-021).
- **Restore validation (SEC-34)** lives in ADR-026.

## Amendment 2026-12-10 (Q4 decision)
The human approved schema extensions X3, X5, X6, X8 and X9 (`docs/approvals.md`). They are added by revision 0002 with the types and defaults in ADR-027; revision 0001 stays REQ §6 verbatim. The `night_settings` default row is inserted by 0001 and ensured (insert-if-empty) by the seed command; `photo_brightness` is a REAL fraction (ADR-028 D6).
