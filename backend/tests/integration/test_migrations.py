"""US-002: REQ section 6 schema + approved extensions, idempotency, reversibility, durability."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine

import backend.models  # noqa: F401
from backend.db.base import Base
from backend.db.engine import make_sync_engine
from backend.db.seed import seed

pytestmark = [pytest.mark.integration, pytest.mark.offline]

REPO = Path(__file__).resolve().parents[3]

REQ6: dict[str, set[str]] = {
    "family_members": {
        "id",
        "name",
        "photo_path",
        "preferred_language",
        "voice_speed",
        "birthday",
        "tone",
    },
    "reminders": {
        "id",
        "member_id",
        "title",
        "due_at",
        "repeat_rule",
        "priority",
        "voice_message_path",
        "spoken_template",
        "snooze_count",
        "snooze_until",
        "status",
        "created_by",
        "night_mode_enabled",
    },
    "quiz_questions": {"id", "language", "difficulty", "category", "question", "options", "answer"},
    "quiz_schedules": {"id", "member_id", "time", "categories", "active"},
    "quiz_scores": {"id", "member_id", "question_id", "correct", "answered_at"},
    "media_items": {"id", "type", "title", "source", "ref", "category", "language", "approved"},
    "photos": {
        "id",
        "source",
        "album_id",
        "local_path",
        "thumb_path",
        "blur_path",
        "width",
        "height",
        "orientation",
        "taken_at",
        "people",
        "caption",
        "face_focus_json",
        "status",
        "hidden",
    },
    "google_accounts": {
        "id",
        "email",
        "token_encrypted",
        "refresh_token_encrypted",
        "last_synced_at",
    },
    "selected_albums": {"id", "google_account_id", "google_album_id", "title", "weight", "active"},
    "night_settings": {
        "enabled",
        "start_time",
        "end_time",
        "photo_brightness",
        "clock_color",
        "dnd_enabled",
        "default_snooze_minutes",
        "max_snooze_count",
    },
    "settings": {"key", "value"},
    "llm_usage": {"date", "provider", "requests", "tokens"},
}
EXTENSIONS: dict[str, set[str]] = {
    "family_members": {"aliases"},
    "reminders": {"pre_alert_minutes", "max_repeats", "repeat_interval_minutes"},
    "photos": {"imported_at"},
    "quiz_questions": {"source", "reviewed"},
}
EXTRA_TABLES = {"photo_folders": {"id", "path", "category", "weight", "active"}}


def config_for(db_file: Path) -> Config:
    cfg = Config(str(REPO / "backend" / "db" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO / "backend" / "db" / "migrations"))
    cfg.attributes["db_url"] = f"sqlite:///{db_file.as_posix()}"
    return cfg


@pytest.fixture
def migrated(isolated_env: Path, tmp_path: Path) -> Callable[[str], Path]:
    db_file = tmp_path / "t.db"

    def to(revision: str) -> Path:
        command.upgrade(config_for(db_file), revision)
        return db_file

    return to


def schema(db_file: Path) -> dict[str, set[str]]:
    with sqlite3.connect(db_file) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                "AND name <> 'alembic_version'"
            )
        ]
        return {t: {r[1] for r in conn.execute(f"PRAGMA table_info({t})")} for t in tables}


def test_head_is_req6_plus_approved_extensions_exactly(migrated: Callable[[str], Path]) -> None:
    expected = {t: cols | EXTENSIONS.get(t, set()) for t, cols in REQ6.items()} | EXTRA_TABLES
    assert schema(migrated("head")) == expected


def test_revision_0001_is_req6_verbatim(migrated: Callable[[str], Path]) -> None:
    assert schema(migrated("0001")) == REQ6


def test_declined_extensions_are_absent(migrated: Callable[[str], Path]) -> None:
    live = schema(migrated("head"))
    assert "reminder_events" not in live
    assert "festivals" not in live
    assert "quiz_difficulty" not in live["family_members"]
    assert "anniversary" not in live["family_members"]
    assert "music_prefs" not in live["family_members"]
    assert not {"created_at", "updated_at"} & set().union(*live.values())
    assert "id" not in live["night_settings"]


def test_idempotent_upgrade(migrated: Callable[[str], Path]) -> None:
    db_file = migrated("head")
    before = schema(db_file)
    command.upgrade(config_for(db_file), "head")
    assert schema(db_file) == before
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM night_settings").fetchone()[0] == 1


def test_up_down_up(migrated: Callable[[str], Path]) -> None:
    db_file = migrated("head")
    cfg = config_for(db_file)
    command.downgrade(cfg, "0001")
    assert schema(db_file) == REQ6
    command.downgrade(cfg, "base")
    assert schema(db_file) == {}
    command.upgrade(cfg, "head")
    assert "photo_folders" in schema(db_file)


def test_up_down_up_keeps_seeded_data(migrated: Callable[[str], Path]) -> None:
    db_file = migrated("0001")
    with sqlite3.connect(db_file) as conn:
        conn.execute("INSERT INTO family_members (name) VALUES ('Amma')")
        conn.execute(
            "INSERT INTO reminders (member_id, title, due_at) VALUES (1, 'BP tablet', '2026-12-10T10:00:00Z')"  # noqa: E501
        )
        conn.execute(
            "INSERT INTO quiz_questions (language, category, question, answer) VALUES ('en','gk','q','a')"  # noqa: E501
        )
        conn.execute("INSERT INTO photos (source, local_path) VALUES ('local', '/x.jpg')")
    cfg = config_for(db_file)
    command.upgrade(cfg, "head")
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0] == 1  # no cascade loss
        assert conn.execute("SELECT aliases FROM family_members").fetchone()[0] == "[]"
        assert conn.execute("SELECT reviewed, source FROM quiz_questions").fetchone() == (
            1,
            "manual",
        )
        assert conn.execute("SELECT imported_at FROM photos").fetchone()[0].endswith("Z")
    command.downgrade(cfg, "0001")
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0] == 1
    command.upgrade(cfg, "head")


def test_extension_defaults(migrated: Callable[[str], Path]) -> None:
    db_file = migrated("head")
    with sqlite3.connect(db_file) as conn:
        conn.execute("INSERT INTO family_members (name) VALUES ('Amma')")
        conn.execute(
            "INSERT INTO reminders (member_id, title, due_at) VALUES (1, 't', '2026-12-10T10:00:00Z')"  # noqa: E501
        )
        conn.execute(
            "INSERT INTO quiz_questions (language, category, question, answer) VALUES ('en','gk','q','a')"  # noqa: E501
        )
        conn.execute("INSERT INTO photos (source, local_path) VALUES ('local', '/x.jpg')")
        assert conn.execute("SELECT aliases FROM family_members").fetchone() == ("[]",)
        assert conn.execute(
            "SELECT pre_alert_minutes, max_repeats, repeat_interval_minutes FROM reminders"
        ).fetchone() == (None, 3, 2)
        assert conn.execute("SELECT source, reviewed FROM quiz_questions").fetchone() == (
            "manual",
            0,
        )
        assert conn.execute("SELECT imported_at FROM photos").fetchone()[0].endswith("Z")


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO reminders (member_id, title, due_at, priority) VALUES (1,'t','d','urgent')",
        "INSERT INTO reminders (member_id, title, due_at, status) VALUES (1,'t','d','paused')",
        "INSERT INTO reminders (member_id, title, due_at, repeat_rule) VALUES (1,'t','d','monthly')",  # noqa: E501
        "INSERT INTO reminders (member_id, title, due_at, max_repeats) VALUES (1,'t','d',11)",
        "INSERT INTO reminders (member_id, title, due_at, pre_alert_minutes) VALUES (1,'t','d',0)",
        "INSERT INTO family_members (name, aliases) VALUES ('x', '{}')",
        "INSERT INTO family_members (name, preferred_language) VALUES ('x', 'fr')",
        "INSERT INTO photos (source, local_path, status) VALUES ('local','/x','weird')",
        "INSERT INTO quiz_questions (language, category, question, answer, source) VALUES ('en','c','q','a','web')",  # noqa: E501
        "INSERT INTO night_settings (photo_brightness) VALUES (1.5)",
    ],
)
def test_enumerations_and_ranges_are_constrained(migrated: Callable[[str], Path], sql: str) -> None:
    db_file = migrated("head")
    with sqlite3.connect(db_file) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("INSERT INTO family_members (name) VALUES ('Amma')")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0] == 0
    assert db_file.exists()


def test_valid_repeat_rules_accepted(migrated: Callable[[str], Path]) -> None:
    with sqlite3.connect(migrated("head")) as conn:
        conn.execute("INSERT INTO family_members (name) VALUES ('Amma')")
        for rule in ("once", "daily", "weekdays", "weekly", "custom:FREQ=WEEKLY;BYDAY=MO,TH"):
            conn.execute(
                "INSERT INTO reminders (member_id, title, due_at, repeat_rule) VALUES (1,'t','d',?)",  # noqa: E501
                (rule,),
            )


def test_night_settings_seeded_by_migration_and_seed_is_idempotent(
    migrated: Callable[[str], Path],
) -> None:
    db_file = migrated("head")
    engine = make_sync_engine(db_file)
    assert seed(engine) == {"night_settings": 0}
    assert seed(engine) == {"night_settings": 0}
    engine.dispose()
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute("SELECT * FROM night_settings").fetchall()
    assert rows == [(1, "22:00", "06:00", 0.2, "amber", 1, 10, 3)]
    assert 0.10 <= rows[0][3] <= 0.25


def test_seed_inserts_only_when_table_is_empty_and_never_updates(
    migrated: Callable[[str], Path],
) -> None:
    db_file = migrated("head")
    with sqlite3.connect(db_file) as conn:
        conn.execute("DELETE FROM night_settings")
    engine = make_sync_engine(db_file)
    assert seed(engine) == {"night_settings": 1}
    with sqlite3.connect(db_file) as conn:
        conn.execute("UPDATE night_settings SET start_time = '21:00'")
    assert seed(engine) == {"night_settings": 0}
    engine.dispose()
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT start_time, COUNT(*) FROM night_settings").fetchone() == (
            "21:00",
            1,
        )


def test_no_drift_between_models_and_migrations(migrated: Callable[[str], Path]) -> None:
    engine = create_engine(f"sqlite:///{migrated('head').as_posix()}")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []


def test_wal_and_full_sync_are_set(migrated: Callable[[str], Path]) -> None:
    engine = make_sync_engine(migrated("head"))
    with engine.connect() as conn:
        raw = conn.connection.cursor()
        assert raw.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert raw.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert raw.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    engine.dispose()


def test_committed_row_survives_sigkill(migrated: Callable[[str], Path], tmp_path: Path) -> None:
    db_file = migrated("head")
    script = (
        "import os, sys\n"
        "from backend.db.engine import make_sync_engine\n"
        "from pathlib import Path\n"
        "from sqlalchemy import text\n"
        "e = make_sync_engine(Path(sys.argv[1]))\n"
        "with e.begin() as c:\n"
        "    c.execute(text(\"INSERT INTO family_members (name) VALUES ('Amma')\"))\n"
        "    c.execute(text(\"INSERT INTO reminders (member_id, title, due_at) VALUES (1,'BP','2026-12-10T10:00:00Z')\"))\n"  # noqa: E501
        "sys.stdout.write('committed\\n'); sys.stdout.flush()\n"
        "os._exit(9)\n"  # no clean shutdown, no checkpoint: the closest portable SIGKILL
    )
    proc = subprocess.run(  # noqa: PLW1510
        [sys.executable, "-c", script, str(db_file)],
        capture_output=True,
        text=True,
        cwd=REPO,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        timeout=120,
    )
    assert "committed" in proc.stdout, proc.stderr
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT title FROM reminders").fetchone() == ("BP",)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_data_dir_and_db_permissions(isolated_env: Path, tmp_path: Path) -> None:
    from backend.db.engine import harden_db_files, secure_data_dir  # noqa: PLC0415

    data = tmp_path / "newdata"
    db_file = secure_data_dir(data)
    engine = make_sync_engine(db_file)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE t (x)")
    harden_db_files(db_file)
    assert (data.stat().st_mode & 0o777) == 0o700
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_file) + suffix)
        if candidate.exists():
            assert (candidate.stat().st_mode & 0o777) == 0o600
    engine.dispose()
