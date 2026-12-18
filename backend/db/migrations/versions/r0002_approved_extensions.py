"""Approved schema extensions X3, X5, X6, X8, X9 (ADR-027).

ADD/DROP COLUMN run as plain SQLite DDL (SQLite 3.35+) so no table is recreated, and so no
ON DELETE CASCADE can fire while foreign keys are on. ``photos`` is recreated through batch mode
because ``imported_at`` needs a non-constant default.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NOW_UTC = "(strftime('%Y-%m-%dT%H:%M:%fZ','now'))"


def upgrade() -> None:
    # X3
    op.execute(
        "ALTER TABLE family_members ADD COLUMN aliases TEXT NOT NULL DEFAULT '[]'"
        " CONSTRAINT ck_family_members_aliases_json_array"
        " CHECK (json_valid(aliases) AND json_type(aliases) = 'array')"
    )
    # X5
    op.execute(
        "ALTER TABLE reminders ADD COLUMN pre_alert_minutes INTEGER"
        " CONSTRAINT ck_reminders_pre_alert_minutes_range"
        " CHECK (pre_alert_minutes IS NULL OR pre_alert_minutes BETWEEN 1 AND 120)"
    )
    op.execute(
        "ALTER TABLE reminders ADD COLUMN max_repeats INTEGER NOT NULL DEFAULT 3"
        " CONSTRAINT ck_reminders_max_repeats_range CHECK (max_repeats BETWEEN 0 AND 10)"
    )
    op.execute(
        "ALTER TABLE reminders ADD COLUMN repeat_interval_minutes INTEGER NOT NULL DEFAULT 2"
        " CONSTRAINT ck_reminders_repeat_interval_minutes_range"
        " CHECK (repeat_interval_minutes BETWEEN 1 AND 30)"
    )
    # X9: every pre-0002 row was entered by a person, so it is manual and reviewed.
    op.execute(
        "ALTER TABLE quiz_questions ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'"
        " CONSTRAINT ck_quiz_questions_source_valid CHECK (source IN ('bank','manual','llm'))"
    )
    op.execute(
        "ALTER TABLE quiz_questions ADD COLUMN reviewed INTEGER NOT NULL DEFAULT 0"
        " CONSTRAINT ck_quiz_questions_reviewed_bool CHECK (reviewed IN (0,1))"
    )
    op.execute("UPDATE quiz_questions SET reviewed = 1")
    # X6
    op.create_table(
        "photo_folders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("category", sa.Text),
        sa.Column("weight", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("active", sa.Integer, nullable=False, server_default="1"),
        sa.UniqueConstraint("path", name="uq_photo_folders_path"),
        sa.CheckConstraint("weight >= 0 AND weight <= 10", name="weight_range"),
        sa.CheckConstraint("active IN (0, 1)", name="active_bool"),
    )
    op.create_index("ix_photo_folders_active", "photo_folders", ["active"])
    # X8 (backfill: existing rows get the migration time through the column default)
    with op.batch_alter_table("photos", recreate="always") as batch:
        batch.add_column(
            sa.Column("imported_at", sa.Text, nullable=False, server_default=sa.text(NOW_UTC))
        )
    op.create_index("ix_photos_imported_at", "photos", ["imported_at"])


def downgrade() -> None:
    op.drop_index("ix_photos_imported_at", table_name="photos")
    with op.batch_alter_table("photos", recreate="always") as batch:
        batch.drop_column("imported_at")
    op.drop_index("ix_photo_folders_active", table_name="photo_folders")
    op.drop_table("photo_folders")
    op.execute("ALTER TABLE quiz_questions DROP COLUMN reviewed")
    op.execute("ALTER TABLE quiz_questions DROP COLUMN source")
    op.execute("ALTER TABLE reminders DROP COLUMN repeat_interval_minutes")
    op.execute("ALTER TABLE reminders DROP COLUMN max_repeats")
    op.execute("ALTER TABLE reminders DROP COLUMN pre_alert_minutes")
    op.execute("ALTER TABLE family_members DROP COLUMN aliases")
