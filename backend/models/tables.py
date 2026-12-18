"""ORM tables: REQ section 6 verbatim (revision 0001) plus approved X3/X5/X6/X8/X9 (revision 0002, ADR-027).

CHECK constraints and SQL defaults live in the migrations (they are the schema's source of truth); the
models carry columns, types, keys, indexes and server defaults so Alembic's drift test passes.
``night_settings`` is a single-row table with no primary key (X11 declined): Core ``Table`` only.
"""  # noqa: E501

from __future__ import annotations

from sqlalchemy import (
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Table,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base

NOW_UTC = "(strftime('%Y-%m-%dT%H:%M:%fZ','now'))"


class FamilyMember(Base):
    __tablename__ = "family_members"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    photo_path: Mapped[str | None] = mapped_column(Text)
    preferred_language: Mapped[str] = mapped_column(Text, nullable=False, server_default="en")
    voice_speed: Mapped[float] = mapped_column(Float, nullable=False, server_default="1.0")
    birthday: Mapped[str | None] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(Text, nullable=False, server_default="neutral")
    aliases: Mapped[str] = mapped_column(Text, nullable=False, server_default="[]")  # X3


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[str] = mapped_column(Text, nullable=False)
    repeat_rule: Mapped[str] = mapped_column(Text, nullable=False, server_default="once")
    priority: Mapped[str] = mapped_column(Text, nullable=False, server_default="normal")
    voice_message_path: Mapped[str | None] = mapped_column(Text)
    spoken_template: Mapped[str | None] = mapped_column(Text)
    snooze_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    snooze_until: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="scheduled")
    created_by: Mapped[str] = mapped_column(Text, nullable=False, server_default="kiosk")
    night_mode_enabled: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    pre_alert_minutes: Mapped[int | None] = mapped_column(Integer)  # X5
    max_repeats: Mapped[int] = mapped_column(Integer, nullable=False, server_default="3")  # X5
    repeat_interval_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="2"
    )  # X5
    __table_args__ = (
        Index("ix_reminders_status_due_at", "status", "due_at"),
        Index("ix_reminders_member_id", "member_id"),
    )


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(Text, nullable=False, server_default="easy")
    category: Mapped[str] = mapped_column(Text, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[str] = mapped_column(Text, nullable=False, server_default="[]")
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default="manual")  # X9
    reviewed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")  # X9


class QuizSchedule(Base):
    __tablename__ = "quiz_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False
    )
    time: Mapped[str] = mapped_column(Text, nullable=False)
    categories: Mapped[str] = mapped_column(Text, nullable=False, server_default="[]")
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    __table_args__ = (Index("ix_quiz_schedules_active_time", "active", "time"),)


class QuizScore(Base):
    __tablename__ = "quiz_scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("quiz_questions.id", ondelete="RESTRICT"), nullable=False
    )
    correct: Mapped[int] = mapped_column(Integer, nullable=False)
    answered_at: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (Index("ix_quiz_scores_member_id_answered_at", "member_id", "answered_at"),)


class MediaItem(Base):
    __tablename__ = "media_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    ref: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    approved: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    __table_args__ = (
        Index("ix_media_items_type_category_approved", "type", "category", "approved"),
    )


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    album_id: Mapped[str | None] = mapped_column(Text)
    local_path: Mapped[str] = mapped_column(Text, nullable=False)
    thumb_path: Mapped[str | None] = mapped_column(Text)
    blur_path: Mapped[str | None] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    orientation: Mapped[str | None] = mapped_column(Text)
    taken_at: Mapped[str | None] = mapped_column(Text)
    people: Mapped[str] = mapped_column(Text, nullable=False, server_default="[]")
    caption: Mapped[str | None] = mapped_column(Text)
    face_focus_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    hidden: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    imported_at: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text(NOW_UTC)
    )  # X8
    __table_args__ = (
        Index("ix_photos_status_hidden", "status", "hidden"),
        Index("ix_photos_album_id", "album_id"),
        Index("ix_photos_taken_at", "taken_at"),
        Index("ix_photos_imported_at", "imported_at"),
    )


class GoogleAccount(Base):
    """Created in P1 because FR-002 requires every table. No code writes to it until C1 is approved.
    ``token_encrypted`` and ``refresh_token_encrypted`` are ciphertext-only (Fernet, US-075)."""

    __tablename__ = "google_accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    token_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    refresh_token_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    last_synced_at: Mapped[str | None] = mapped_column(Text)


class SelectedAlbum(Base):
    __tablename__ = "selected_albums"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    google_account_id: Mapped[int] = mapped_column(
        ForeignKey("google_accounts.id", ondelete="CASCADE"), nullable=False
    )
    google_album_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float, nullable=False, server_default="1.0")
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    __table_args__ = (Index("ix_selected_albums_google_account_id", "google_account_id"),)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class LlmUsage(Base):
    __tablename__ = "llm_usage"
    date: Mapped[str] = mapped_column(Text, primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    requests: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class PhotoFolder(Base):
    """X6. ``path`` is set only by the backend or USB import, never from a client (SEC-16)."""

    __tablename__ = "photo_folders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    category: Mapped[str | None] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float, nullable=False, server_default="1.0")
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    __table_args__ = (Index("ix_photo_folders_active", "active"),)


night_settings = Table(
    "night_settings",
    Base.metadata,
    Column("enabled", Integer, nullable=False, server_default="1"),
    Column("start_time", Text, nullable=False, server_default="22:00"),
    Column("end_time", Text, nullable=False, server_default="06:00"),
    Column("photo_brightness", Float, nullable=False, server_default="0.2"),
    Column("clock_color", Text, nullable=False, server_default="amber"),
    Column("dnd_enabled", Integer, nullable=False, server_default="1"),
    Column("default_snooze_minutes", Integer, nullable=False, server_default="10"),
    Column("max_snooze_count", Integer, nullable=False, server_default="3"),
)

__all__ = [
    "FamilyMember",
    "GoogleAccount",
    "LlmUsage",
    "MediaItem",
    "Photo",
    "PhotoFolder",
    "QuizQuestion",
    "QuizSchedule",
    "QuizScore",
    "Reminder",
    "SelectedAlbum",
    "Setting",
    "night_settings",
]
