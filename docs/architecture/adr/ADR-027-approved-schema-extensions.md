# ADR-027: Approved schema extensions X3, X5, X6, X8, X9: column types, defaults and migration layout
Date: 2026-12-10 · Status: Accepted (human decision Q4/H-4 of 2026-12-10, `docs/approvals.md`) · Deciders: solution-architect (+ human for the scope, product-owner for the default values)
Amends: ADR-003 (§4.3 "the architecture adds no columns or tables" no longer holds for these five items) · Traces to: FR-002, US-002, US-018, US-026, US-027, US-058, US-059, US-080, US-083; PRD A-03, A-14

## Context
REQ §6 fixes the schema. ARCHITECTURE §4.7 proposed twelve additive extensions; on 2026-12-10 the human approved **X3, X5, X6, X8 and X9** and declined X1, X2, X4, X7, X10, X11 and X12 (their data stays in `settings`/config, PRD A-14). US-002 builds the approved ones in P1 and its schema test must fail if any declined item exists. product-owner set the product defaults (US-002 "Extension columns are optional for existing rows"): pre-alert off, 3 repeats, 2-minute interval, aliases empty, `imported_at` set on insert, LLM questions unreviewed. The column types, enum values and SQL defaults were left to the architect.

## Options considered
1. **Fold the extensions into revision 0001.** One migration, but the REQ §6 fidelity check and the extension check become one blob, and the extensions cannot be downgraded on their own.
2. **0001 = REQ §6 verbatim, 0002 = approved extensions (both in US-002).** Each revision has one purpose and is reversible on its own; the schema test compares 0001 with REQ §6 and head with REQ §6 + this ADR.
3. **One migration per extension.** Five tiny revisions; more churn, no benefit.

## Decision
Option 2. Both revisions ship in US-002 (backend-engineer), use batch mode, and are tested up → down → up.

Conventions from ADR-003 still apply: TEXT timestamps in UTC ISO-8601 (`...Z`), booleans INTEGER 0/1, JSON in TEXT validated by Pydantic, named constraints (`backend/db/base.py` naming convention).

| Ext | Object | Column | SQL type | Null / default | Constraint | Product rule |
|---|---|---|---|---|---|---|
| X3 | `family_members` | `aliases` | TEXT (JSON array of strings) | `NOT NULL DEFAULT '[]'` | `CHECK (json_valid(aliases) AND json_type(aliases) = 'array')` | Names in any script ("Amma", "அம்மா", "అమ్మ"). Pydantic: ≤ 10 items, each 1..40 chars, NFC-normalised, de-duplicated case-insensitively. |
| X5 | `reminders` | `pre_alert_minutes` | INTEGER | `NULL` (no default) | `CHECK (pre_alert_minutes IS NULL OR pre_alert_minutes BETWEEN 1 AND 120)` | `NULL` = pre-alert off (US-026). |
| X5 | `reminders` | `max_repeats` | INTEGER | `NOT NULL DEFAULT 3` | `CHECK (max_repeats BETWEEN 0 AND 10)` | Repeat attempts after the first alert (A-03). |
| X5 | `reminders` | `repeat_interval_minutes` | INTEGER | `NOT NULL DEFAULT 2` | `CHECK (repeat_interval_minutes BETWEEN 1 AND 30)` | Minutes between attempts (A-03). |
| X6 | new table `photo_folders` | `id` | INTEGER | PK | | |
| X6 | | `path` | TEXT | `NOT NULL` | `UNIQUE` | Absolute path **inside the configured photo roots**, set only by the backend/USB import; never from a client request (SEC-16, ADR-022). |
| X6 | | `category` | TEXT | `NULL` | | Free label (e.g. `family`, `festival`); `NULL` = uncategorised. |
| X6 | | `weight` | REAL | `NOT NULL DEFAULT 1.0` | `CHECK (weight >= 0 AND weight <= 10)` | Relative pick weight; 0 = never picked. |
| X6 | | `active` | INTEGER | `NOT NULL DEFAULT 1` | `CHECK (active IN (0, 1))` | |
| X8 | `photos` | `imported_at` | TEXT (UTC ISO-8601) | `NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))` | | Set when the row is created, never updated (US-018 recency boost). |
| X9 | `quiz_questions` | `source` | TEXT | `NOT NULL DEFAULT 'manual'` | `CHECK (source IN ('bank', 'manual', 'llm'))` | `bank` = curated JSON bank (US-058), `manual` = adult-entered (US-082), `llm` = locally generated (US-059). |
| X9 | `quiz_questions` | `reviewed` | INTEGER | `NOT NULL DEFAULT 0` | `CHECK (reviewed IN (0, 1))` | Fail-safe default: a row is **never asked** until `reviewed = 1`. The service sets `reviewed = 1` for `bank` and `manual` rows at insert; `llm` rows stay 0 until an adult approves them (US-059). |

Additional rules:
- Index `photo_folders(active)` and `photos(imported_at)` (the recency boost queries by it).
- Migration 0002 backfills existing rows on upgrade: `quiz_questions.reviewed = 1` and `source = 'manual'` (every pre-0002 row was entered by a person), `photos.imported_at` = the migration time. `downgrade()` drops the five columns and the table (batch mode).
- SQLite cannot `ADD COLUMN` with a non-constant default, so 0002 alters `photos` with `batch_alter_table(..., recreate="always")` (copy-and-move), which also keeps the downgrade symmetric.
- `photo_folders` is owned by `services/photos` (sole writer), like `photos` (ARCHITECTURE §4.4).
- The question picker filters `reviewed = 1` **in SQL**, not in Python, so an unreviewed question can never leak through a code path that forgets the filter.
- **API exposure** is not part of P1. `openapi.yaml` 0.2.1 does not carry these fields; each is added to the contract by an ADR-027 amendment in the phase whose story exposes it (P3: `aliases`, X5 fields on `AdminReminderCreate/Update`; P2/P3: `photo_folders` read-only list; P7: `source`/`reviewed` on admin question operations), announced to backend, frontend and QA (CLAUDE.md rule 3). Until then the defaults above apply.

## Consequences
- US-002's schema test compares head with REQ §6 plus exactly this table, and fails on any declined item (X1, X2, X4, X7, X10, X11, X12).
- Product defaults live in the DB, so a reminder created by any path (kiosk, voice, admin) gets the A-03 behaviour without code duplication.
- Revisit if the human approves a declined item; that needs a new migration and an amendment here.
