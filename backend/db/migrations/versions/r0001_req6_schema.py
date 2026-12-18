"""REQ section 6 schema verbatim plus the night_settings default row (ADR-003, ADR-028 D6).

Revision ID: 0001
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _ck(name: str, expr: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expr, name=name)


def upgrade() -> None:
    op.create_table(
        "family_members",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("photo_path", sa.Text),
        sa.Column("preferred_language", sa.Text, nullable=False, server_default="en"),
        sa.Column("voice_speed", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("birthday", sa.Text),
        sa.Column("tone", sa.Text, nullable=False, server_default="neutral"),
        _ck("preferred_language_valid", "preferred_language IN ('en','ta','te')"),
        _ck("voice_speed_range", "voice_speed >= 0.5 AND voice_speed <= 2.0"),
    )
    op.create_table(
        "reminders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("family_members.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("due_at", sa.Text, nullable=False),
        sa.Column("repeat_rule", sa.Text, nullable=False, server_default="once"),
        sa.Column("priority", sa.Text, nullable=False, server_default="normal"),
        sa.Column("voice_message_path", sa.Text),
        sa.Column("spoken_template", sa.Text),
        sa.Column("snooze_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("snooze_until", sa.Text),
        sa.Column("status", sa.Text, nullable=False, server_default="scheduled"),
        sa.Column("created_by", sa.Text, nullable=False, server_default="kiosk"),
        sa.Column("night_mode_enabled", sa.Integer, nullable=False, server_default="0"),
        _ck("priority_valid", "priority IN ('normal','high','critical')"),
        _ck("status_valid", "status IN ('scheduled','active','snoozed','done','missed')"),
        _ck(
            "repeat_rule_valid",
            "repeat_rule IN ('once','daily','weekdays','weekly') OR repeat_rule LIKE 'custom:%'",
        ),
        _ck("created_by_valid", "created_by IN ('kiosk','voice','admin')"),
        _ck("night_mode_enabled_bool", "night_mode_enabled IN (0,1)"),
        _ck("snooze_count_nonneg", "snooze_count >= 0"),
    )
    op.create_index("ix_reminders_status_due_at", "reminders", ["status", "due_at"])
    op.create_index("ix_reminders_member_id", "reminders", ["member_id"])

    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("language", sa.Text, nullable=False),
        sa.Column("difficulty", sa.Text, nullable=False, server_default="easy"),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("options", sa.Text, nullable=False, server_default="[]"),
        sa.Column("answer", sa.Text, nullable=False),
        _ck("language_valid", "language IN ('en','ta','te')"),
        _ck("options_json_array", "json_valid(options) AND json_type(options) = 'array'"),
    )
    op.create_table(
        "quiz_schedules",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("family_members.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("time", sa.Text, nullable=False),
        sa.Column("categories", sa.Text, nullable=False, server_default="[]"),
        sa.Column("active", sa.Integer, nullable=False, server_default="1"),
        _ck("active_bool", "active IN (0,1)"),
        _ck("categories_json_array", "json_valid(categories) AND json_type(categories) = 'array'"),
    )
    op.create_index("ix_quiz_schedules_active_time", "quiz_schedules", ["active", "time"])
    op.create_table(
        "quiz_scores",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("family_members.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer,
            sa.ForeignKey("quiz_questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("correct", sa.Integer, nullable=False),
        sa.Column("answered_at", sa.Text, nullable=False),
        _ck("correct_bool", "correct IN (0,1)"),
    )
    op.create_index(
        "ix_quiz_scores_member_id_answered_at", "quiz_scores", ["member_id", "answered_at"]
    )
    op.create_table(
        "media_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("ref", sa.Text, nullable=False),
        sa.Column("category", sa.Text),
        sa.Column("language", sa.Text),
        sa.Column("approved", sa.Integer, nullable=False, server_default="0"),
        _ck("type_valid", "type IN ('video','music','playlist')"),
        _ck("source_valid", "source IN ('local','youtube','spotify','ytmusic')"),
        _ck("approved_bool", "approved IN (0,1)"),
    )
    op.create_index(
        "ix_media_items_type_category_approved", "media_items", ["type", "category", "approved"]
    )
    op.create_table(
        "photos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("album_id", sa.Text),
        sa.Column("local_path", sa.Text, nullable=False),
        sa.Column("thumb_path", sa.Text),
        sa.Column("blur_path", sa.Text),
        sa.Column("width", sa.Integer),
        sa.Column("height", sa.Integer),
        sa.Column("orientation", sa.Text),
        sa.Column("taken_at", sa.Text),
        sa.Column("people", sa.Text, nullable=False, server_default="[]"),
        sa.Column("caption", sa.Text),
        sa.Column("face_focus_json", sa.Text),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column("hidden", sa.Integer, nullable=False, server_default="0"),
        _ck("source_valid", "source IN ('local','usb','upload','google')"),
        _ck(
            "orientation_valid",
            "orientation IS NULL OR orientation IN ('portrait','landscape','square')",
        ),
        _ck("status_valid", "status IN ('pending','ready','rejected','error')"),
        _ck("hidden_bool", "hidden IN (0,1)"),
    )
    op.create_index("ix_photos_status_hidden", "photos", ["status", "hidden"])
    op.create_index("ix_photos_album_id", "photos", ["album_id"])
    op.create_index("ix_photos_taken_at", "photos", ["taken_at"])
    # Ciphertext only (Fernet, US-075). No code writes here until C1 is approved.
    op.create_table(
        "google_accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.Text, nullable=False),
        sa.Column("token_encrypted", sa.LargeBinary),
        sa.Column("refresh_token_encrypted", sa.LargeBinary),
        sa.Column("last_synced_at", sa.Text),
    )
    op.create_table(
        "selected_albums",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "google_account_id",
            sa.Integer,
            sa.ForeignKey("google_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("google_album_id", sa.Text, nullable=False),
        sa.Column("title", sa.Text),
        sa.Column("weight", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("active", sa.Integer, nullable=False, server_default="1"),
        _ck("active_bool", "active IN (0,1)"),
        _ck("weight_range", "weight >= 0 AND weight <= 10"),
    )
    op.create_index(
        "ix_selected_albums_google_account_id", "selected_albums", ["google_account_id"]
    )
    op.create_table(
        "night_settings",
        sa.Column("enabled", sa.Integer, nullable=False, server_default="1"),
        sa.Column("start_time", sa.Text, nullable=False, server_default="22:00"),
        sa.Column("end_time", sa.Text, nullable=False, server_default="06:00"),
        sa.Column("photo_brightness", sa.Float, nullable=False, server_default="0.2"),
        sa.Column("clock_color", sa.Text, nullable=False, server_default="amber"),
        sa.Column("dnd_enabled", sa.Integer, nullable=False, server_default="1"),
        sa.Column("default_snooze_minutes", sa.Integer, nullable=False, server_default="10"),
        sa.Column("max_snooze_count", sa.Integer, nullable=False, server_default="3"),
        _ck("photo_brightness_fraction", "photo_brightness >= 0.0 AND photo_brightness <= 1.0"),
        _ck("enabled_bool", "enabled IN (0,1)"),
        _ck("dnd_enabled_bool", "dnd_enabled IN (0,1)"),
    )
    op.create_table(
        "settings",
        sa.Column("key", sa.Text, primary_key=True),
        sa.Column("value", sa.Text, nullable=False),
    )
    op.create_table(
        "llm_usage",
        sa.Column("date", sa.Text, primary_key=True),
        sa.Column("provider", sa.Text, primary_key=True),
        sa.Column("requests", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens", sa.Integer, nullable=False, server_default="0"),
    )
    # Required singleton (US-002): PRD defaults. Idempotent re-runs are the seed step's job.
    op.execute(
        "INSERT INTO night_settings (enabled, start_time, end_time, photo_brightness, clock_color,"
        " dnd_enabled, default_snooze_minutes, max_snooze_count)"
        " VALUES (1, '22:00', '06:00', 0.20, 'amber', 1, 10, 3)"
    )


def downgrade() -> None:
    for table in (
        "llm_usage",
        "settings",
        "night_settings",
        "selected_albums",
        "google_accounts",
        "photos",
        "media_items",
        "quiz_scores",
        "quiz_schedules",
        "quiz_questions",
        "reminders",
        "family_members",
    ):
        op.drop_table(table)
