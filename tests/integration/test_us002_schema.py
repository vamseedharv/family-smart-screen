"""US-002: SQLite schema, migrations, seed, durability, PIN-key reservation (T-002-F01..F06, S01..S03).

Expected schema is transcribed independently from family_companion_requirements.md section 6 plus
exactly the approved extensions X3, X5, X6, X8, X9 (ADR-027, human decision Q4 2026-12-10).
Declined X1, X2, X4, X7, X10, X11, X12 must NOT exist.
"""

from __future__ import annotations

import itertools
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from qa_support import REPO_ROOT, Backend, free_port, ws_connect

pytestmark = [pytest.mark.integration, pytest.mark.offline]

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
EXTENSION_COLUMNS = {
    "family_members": {"aliases"},  # X3
    "reminders": {"pre_alert_minutes", "max_repeats", "repeat_interval_minutes"},  # X5
    "photos": {"imported_at"},  # X8
    "quiz_questions": {"source", "reviewed"},  # X9
}
PHOTO_FOLDERS_COLUMNS = {"id", "path", "category", "weight", "active"}  # X6
ALLOWED_TABLES = set(REQ6) | {"photo_folders", "alembic_version"}
DECLINED_NAME_HINTS = (
    "quiz_difficulty",
    "anniversary",
    "music_pref",
    "birthday_song",
    "festival",
    "reminder_history",
    "reminder_events",
    "created_at",
    "updated_at",
    "deleted_at",
)


def _alembic(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/db/alembic.ini", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


@pytest.fixture(scope="module")
def schema_env(tmp_path_factory: pytest.TempPathFactory) -> tuple[Backend, Path]:
    work = tmp_path_factory.mktemp("schema")
    b = Backend(workdir=work, port=free_port())
    b._prepare_config()
    b.prepare_db()
    dbs = list(b.data_dir.glob("*.db"))
    assert len(dbs) == 1, f"expected exactly one SQLite file in the data dir, found {dbs}"
    return b, dbs[0]


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> dict[str, sqlite3.Row]:
    return {r["name"]: r for r in conn.execute(f'PRAGMA table_info("{table}")')}


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    return {r["name"] for r in rows}


# --------------------------------------------------------------------------- T-002-F01
def test_t002_f01_exact_req6_schema_plus_approved_extensions(
    schema_env: tuple[Backend, Path],
) -> None:
    _, db = schema_env
    with _connect(db) as conn:
        assert _tables(conn) == ALLOWED_TABLES, (
            f"unexpected tables: {_tables(conn) ^ ALLOWED_TABLES}"
        )
        for table, base_cols in REQ6.items():
            expected = base_cols | EXTENSION_COLUMNS.get(table, set())
            assert set(_columns(conn, table)) == expected, (
                f"{table}: columns differ; missing {expected - set(_columns(conn, table))}, "
                f"extra {set(_columns(conn, table)) - expected}"
            )
        assert set(_columns(conn, "photo_folders")) == PHOTO_FOLDERS_COLUMNS


def test_t002_f01_declined_extensions_do_not_exist(schema_env: tuple[Backend, Path]) -> None:
    _, db = schema_env
    with _connect(db) as conn:
        for table in _tables(conn):
            for col in _columns(conn, table):
                assert not any(h in col.lower() for h in DECLINED_NAME_HINTS), (
                    f"declined extension: {table}.{col}"
                )
        assert not any(h in t for t in _tables(conn) for h in DECLINED_NAME_HINTS)
        assert "id" not in _columns(conn, "night_settings"), (
            "X11 declined: night_settings has no id column"
        )


def test_t002_f01_extension_column_types_and_defaults(schema_env: tuple[Backend, Path]) -> None:
    """ADR-027 table: types, NOT NULL and defaults."""
    _, db = schema_env
    with _connect(db) as conn:
        fm = _columns(conn, "family_members")["aliases"]
        assert fm["type"].upper() == "TEXT" and fm["notnull"] == 1 and "[]" in str(fm["dflt_value"])
        rem = _columns(conn, "reminders")
        assert (
            rem["pre_alert_minutes"]["type"].upper() == "INTEGER"
            and rem["pre_alert_minutes"]["notnull"] == 0
        )
        assert rem["pre_alert_minutes"]["dflt_value"] in (None, "NULL")
        assert rem["max_repeats"]["notnull"] == 1 and str(rem["max_repeats"]["dflt_value"]) == "3"
        assert (
            rem["repeat_interval_minutes"]["notnull"] == 1
            and str(rem["repeat_interval_minutes"]["dflt_value"]) == "2"
        )
        q = _columns(conn, "quiz_questions")
        assert "manual" in str(q["source"]["dflt_value"]) and q["source"]["notnull"] == 1
        assert str(q["reviewed"]["dflt_value"]) == "0" and q["reviewed"]["notnull"] == 1
        ph = _columns(conn, "photos")["imported_at"]
        assert ph["notnull"] == 1 and ph["dflt_value"] is not None
        pf = _columns(conn, "photo_folders")
        assert (
            str(pf["weight"]["dflt_value"]).strip("'") in {"1.0", "1"}
            and str(pf["active"]["dflt_value"]).strip("'") == "1"
        )
        uniq = [r for r in conn.execute("PRAGMA index_list('photo_folders')") if r["unique"]]
        assert any(
            [c["name"] for c in conn.execute(f"PRAGMA index_info('{u['name']}')")] == ["path"]
            for u in uniq
        ), "photo_folders.path must be UNIQUE"


# --- row-insert helper that tolerates unknown CHECK vocabularies by trying candidate values ----------
CANDIDATES: dict[str, list[Any]] = {
    "language": ["en", "ta", "te"],
    "preferred_language": ["en", "ta", "te"],
    "difficulty": ["easy", "medium", "hard", 1],
    "created_by": ["admin", "kiosk", "voice", "system", "api"],
    "status": ["scheduled", "ready", "active", "pending"],
    "orientation": ["landscape", "portrait", "square"],
    "type": ["video", "music"],
    "source": ["local", "usb", "folder", "google"],
    "tone": ["warm", "gentle", "neutral", "formal"],
    "options": ['["a","b","c","d"]'],
    "answer": ["a"],
    "categories": ['["general"]'],
    "time": ["09:00"],
    "people": ["[]"],
    "face_focus_json": ["null", "{}"],
}


def _insert(conn: sqlite3.Connection, table: str, **fixed: Any) -> int:
    cols = _columns(conn, table)
    todo = [
        n
        for n, c in cols.items()
        if n not in fixed
        and c["notnull"] == 1
        and c["dflt_value"] is None
        and not (c["pk"] and c["type"].upper() == "INTEGER")
    ]
    pools = []
    for name in todo:
        sql_type = cols[name]["type"].upper()
        fallback: list[Any] = (
            [1] if "INT" in sql_type else [1.0] if "REAL" in sql_type else [f"x-{name}"]
        )
        pools.append(CANDIDATES.get(name, fallback))
    last: Exception | None = None
    for combo in itertools.islice(itertools.product(*pools), 400):
        row = {**fixed, **dict(zip(todo, combo, strict=True))}
        names = ", ".join(f'"{k}"' for k in row)
        marks = ", ".join("?" for _ in row)
        try:
            sql = f'INSERT INTO "{table}" ({names}) VALUES ({marks})'  # noqa: S608
            cur = conn.execute(sql, list(row.values()))
            conn.commit()
            return int(cur.lastrowid or 0)
        except sqlite3.IntegrityError as exc:
            last = exc
            conn.rollback()
    raise AssertionError(f"could not insert a baseline row into {table}: {last}")


def _expect_reject(conn: sqlite3.Connection, table: str, **fixed: Any) -> None:
    with pytest.raises(AssertionError):
        _insert(conn, table, **fixed)


def test_t002_f01_extension_defaults_apply_to_new_rows(schema_env: tuple[Backend, Path]) -> None:
    _, db = schema_env
    with _connect(db) as conn:
        member = _insert(conn, "family_members", name="Amma")
        assert (
            conn.execute("SELECT aliases FROM family_members WHERE id=?", (member,)).fetchone()[0]
            == "[]"
        )
        rem = _insert(
            conn,
            "reminders",
            title="Tablet",
            due_at="2026-12-10T09:00:00Z",
            repeat_rule="once",
            priority="normal",
            status="scheduled",
        )
        row = conn.execute(
            "SELECT pre_alert_minutes, max_repeats, repeat_interval_minutes FROM reminders WHERE id=?",
            (rem,),
        ).fetchone()
        assert tuple(row) == (None, 3, 2)
        qid = _insert(conn, "quiz_questions", question="2+2?")
        row = conn.execute(
            "SELECT source, reviewed FROM quiz_questions WHERE id=?", (qid,)
        ).fetchone()
        assert tuple(row) == ("manual", 0), (
            "fail-safe default: never asked until reviewed = 1 (ADR-027)"
        )
        pid = _insert(conn, "photos", local_path="a.jpg")
        imported = conn.execute("SELECT imported_at FROM photos WHERE id=?", (pid,)).fetchone()[0]
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", imported), imported
        fid = _insert(conn, "photo_folders", path="/photos/family")
        row = conn.execute(
            "SELECT weight, active, category FROM photo_folders WHERE id=?", (fid,)
        ).fetchone()
        assert tuple(row) == (1.0, 1, None)


@pytest.mark.parametrize(
    ("table", "field", "bad"),
    [
        ("reminders", "pre_alert_minutes", 0),
        ("reminders", "pre_alert_minutes", 121),
        ("reminders", "max_repeats", 11),
        ("reminders", "max_repeats", -1),
        ("reminders", "repeat_interval_minutes", 0),
        ("reminders", "repeat_interval_minutes", 31),
        ("quiz_questions", "source", "web"),
        ("quiz_questions", "reviewed", 2),
        ("photo_folders", "weight", 11.0),
        ("photo_folders", "weight", -0.5),
        ("photo_folders", "active", 2),
        ("family_members", "aliases", "not json"),
        ("family_members", "aliases", '{"a":1}'),
    ],
)
def test_t002_f01_extension_check_constraints(
    schema_env: tuple[Backend, Path], table: str, field: str, bad: Any
) -> None:
    _, db = schema_env
    base: dict[str, Any] = {
        "reminders": {
            "title": "t",
            "due_at": "2026-12-10T09:00:00Z",
            "repeat_rule": "once",
            "priority": "normal",
            "status": "scheduled",
        },
        "quiz_questions": {"question": "q"},
        "photo_folders": {"path": f"/p/{field}/{bad}"},
        "family_members": {"name": "n"},
    }[table]
    with _connect(db) as conn:
        _expect_reject(conn, table, **{**base, field: bad})


# --------------------------------------------------------------------------- T-002-F02
def test_t002_f02_migration_is_idempotent_and_reversible(schema_env: tuple[Backend, Path]) -> None:
    backend, db = schema_env
    env = backend.env()
    with _connect(db) as conn:
        before = [
            tuple(r)
            for r in conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")
        ]
    again = _alembic(env, "upgrade", "head")
    assert again.returncode == 0, again.stderr
    seed = subprocess.run(
        [sys.executable, "-m", "backend.db.seed"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert seed.returncode == 0, seed.stderr
    with _connect(db) as conn:
        after = [
            tuple(r)
            for r in conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")
        ]
    assert before == after, "second upgrade changed the schema"
    down = _alembic(env, "downgrade", "base")
    assert down.returncode == 0, down.stderr
    with _connect(db) as conn:
        assert _tables(conn) <= {"alembic_version"}, f"downgrade left tables: {_tables(conn)}"
    up = _alembic(env, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    with _connect(db) as conn:
        assert _tables(conn) == ALLOWED_TABLES
        assert conn.execute("SELECT count(*) FROM night_settings").fetchone()[0] == 1
    # also stepwise: 0001 is REQ section 6 verbatim, head adds the extensions (ADR-027 option 2)
    heads = _alembic(env, "heads")
    assert heads.returncode == 0 and heads.stdout.count("(head)") == 1, "exactly one Alembic head"


def test_t002_f02_orm_has_no_drift_from_migrations(schema_env: tuple[Backend, Path]) -> None:
    backend, _ = schema_env
    out = _alembic(backend.env(), "check")
    assert out.returncode == 0, (
        f"alembic check found model/migration drift:\n{out.stdout}\n{out.stderr}"
    )


# --------------------------------------------------------------------------- T-002-F03
def test_t002_f03_enumerations_are_constrained(schema_env: tuple[Backend, Path]) -> None:
    _, db = schema_env
    good = {
        "title": "t",
        "due_at": "2026-12-10T09:00:00Z",
        "repeat_rule": "daily",
        "priority": "high",
        "status": "snoozed",
    }
    with _connect(db) as conn:
        _insert(conn, "reminders", **good)  # valid values pass at the boundary
        for pri in ("normal", "critical"):
            _insert(conn, "reminders", **{**good, "priority": pri})
        for st in ("scheduled", "active", "done", "missed"):
            _insert(conn, "reminders", **{**good, "status": st})
        for rule in ("once", "weekdays", "weekly", "custom:FREQ=WEEKLY;BYDAY=MO,TH"):
            _insert(conn, "reminders", **{**good, "repeat_rule": rule})
        _expect_reject(conn, "reminders", **{**good, "priority": "urgent"})
        _expect_reject(conn, "reminders", **{**good, "status": "paused"})
        _expect_reject(conn, "reminders", **{**good, "repeat_rule": "monthly"})
        _expect_reject(conn, "reminders", **{**good, "repeat_rule": "Daily"})


# --------------------------------------------------------------------------- T-002-F04
def test_t002_f04_default_night_settings_seeded_once(schema_env: tuple[Backend, Path]) -> None:
    _, db = schema_env
    with _connect(db) as conn:
        rows = conn.execute("SELECT * FROM night_settings").fetchall()
    assert len(rows) == 1
    row = rows[0]
    assert row["start_time"] == "22:00"
    assert row["end_time"] == "06:00"
    assert row["default_snooze_minutes"] == 10
    assert row["max_snooze_count"] == 3
    assert 0.10 <= row["photo_brightness"] <= 0.25, "ADR-028 D6: REAL fraction in the product range"
    assert row["enabled"] == 1 and row["dnd_enabled"] == 1 and row["clock_color"] == "amber"


def test_t002_f04_brightness_check_constraint_is_a_fraction(
    schema_env: tuple[Backend, Path],
) -> None:
    _, db = schema_env
    with _connect(db) as conn:
        for bad in (1.5, -0.1, 20):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute("UPDATE night_settings SET photo_brightness=?", (bad,))
            conn.rollback()


def test_t002_f04_seed_after_migration_in_a_fresh_data_dir_creates_the_row(tmp_path: Path) -> None:
    """Migration alone already inserts the default row (ADR-028 D6); the seed adds nothing and never updates."""
    b = Backend(workdir=tmp_path, port=free_port())
    b._prepare_config()
    up = _alembic(b.env(), "upgrade", "head")
    assert up.returncode == 0, up.stderr
    db = next(b.data_dir.glob("*.db"))
    with _connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM night_settings").fetchone()[0] == 1
        conn.execute("UPDATE night_settings SET start_time='21:30'")
        conn.commit()
    seed = subprocess.run(
        [sys.executable, "-m", "backend.db.seed"],
        cwd=REPO_ROOT,
        env=b.env(),
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert seed.returncode == 0, seed.stderr
    with _connect(db) as conn:
        rows = conn.execute("SELECT start_time FROM night_settings").fetchall()
    assert [r[0] for r in rows] == ["21:30"], "seed must not duplicate or overwrite an existing row"


# --------------------------------------------------------------------------- T-002-F05
WRITER = (
    "import os, sqlite3, sys\n"
    "c = sqlite3.connect(sys.argv[1], timeout=30)\n"
    "c.execute('PRAGMA synchronous=FULL')\n"
    "mode = c.execute('PRAGMA journal_mode').fetchone()[0]\n"
    "cols = sys.argv[2].split(',')\n"
    "vals = sys.argv[3:]\n"
    "base = ['Tablet SIGKILL', '2026-12-10T09:00:00Z', 'once', 'normal', 'scheduled']\n"
    "names = ['title', 'due_at', 'repeat_rule', 'priority', 'status'] + [x for x in cols if x]\n"
    "c.execute('INSERT INTO reminders (' + ','.join(names) + ') VALUES (' + ','.join('?' * len(names)) + ')', base + vals)\n"
    "c.commit()\n"
    "print(mode, flush=True)\n"
    "os._exit(137)\n"  # no cleanup, no atexit: equivalent to SIGKILL / TerminateProcess
)


def test_t002_f05_committed_row_survives_hard_kill(schema_env: tuple[Backend, Path]) -> None:
    """The DB file must be in WAL mode (persistent) and a committed row must survive process death."""
    _, db = schema_env
    with _connect(db) as conn:
        extra_cols = [
            n
            for n, c in _columns(conn, "reminders").items()
            if c["notnull"] == 1
            and c["dflt_value"] is None
            and n not in {"id", "title", "due_at", "repeat_rule", "priority", "status"}
        ]
        probe = _insert(
            conn,
            "reminders",
            title="probe",
            due_at="2026-12-10T09:00:00Z",
            repeat_rule="once",
            priority="normal",
            status="scheduled",
        )
        values = [
            str(conn.execute(f'SELECT "{n}" FROM reminders WHERE id=?', (probe,)).fetchone()[0])  # noqa: S608
            for n in extra_cols
        ]
    argv = [sys.executable, "-c", WRITER, str(db), ",".join(extra_cols), *values]
    out = subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False)
    assert out.returncode != 0, f"the writer must have been killed: {out.stderr}"
    assert out.stdout.strip().lower() == "wal", f"journal_mode must be wal, was {out.stdout!r}"
    with _connect(db) as conn:
        assert (
            conn.execute("SELECT count(*) FROM reminders WHERE title='Tablet SIGKILL'").fetchone()[
                0
            ]
            == 1
        )


# --------------------------------------------------------------------------- T-002-F06
def test_t002_f06_secret_columns_documented_as_ciphertext_only() -> None:
    docs = [
        REPO_ROOT / "docs" / "architecture" / "ARCHITECTURE.md",
        *list((REPO_ROOT / "backend" / "models").glob("*.py")),
        *list((REPO_ROOT / "backend" / "db" / "migrations" / "versions").glob("*.py")),
    ]
    hit = False
    for f in docs:
        text = f.read_text(encoding="utf-8", errors="replace").lower()
        if "token_encrypted" in text and "ciphertext" in text:
            hit = True
    assert hit, "token_encrypted / refresh_token_encrypted must be documented as ciphertext-only"


# --------------------------------------------------------------------------- T-002-S01
def test_t002_s01_reserved_pin_keys_never_leave_the_backend(
    fresh_backend: Any, canary: str
) -> None:
    backend = fresh_backend(start=False)
    backend.workdir.mkdir(parents=True, exist_ok=True)
    backend._prepare_config()
    backend.prepare_db()
    db = next(backend.data_dir.glob("*.db"))
    with _connect(db) as conn:
        for key in ("admin.pin_hash", "admin.pin_salt", "admin.pin_failed_count"):
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, f'"{canary}_{key}"'),
            )
        conn.commit()
    backend.spawn()
    backend.wait_healthy(180)
    seen: list[str] = []
    for path in (
        "/api/v1/health",
        "/api/v1/state",
        "/api/v1/settings",
        "/api/v1/mode",
        "/api/v1/capabilities",
        "/api/v1/integrations",
    ):
        r = backend.kiosk("GET", path)
        seen.append(r.text)
    with ws_connect(backend) as ws:
        for _ in range(3):
            try:
                seen.append(ws.recv(timeout=1))
            except TimeoutError:
                break
    blob = "\n".join(seen)
    assert canary not in blob
    assert "admin.pin" not in blob and "pin_hash" not in blob
    assert canary not in backend.logs()


# --------------------------------------------------------------------------- T-002-S02
def test_t002_s02_no_string_built_sql_in_backend() -> None:
    bad: list[str] = []
    patterns = [
        re.compile(r"""(execute|exec_driver_sql|text)\(\s*f["']""", re.I),
        re.compile(r"""["'](SELECT|INSERT|UPDATE|DELETE)\b[^"']*["']\s*(%|\.format\()""", re.I),
        re.compile(r"""f["'](SELECT|INSERT|UPDATE|DELETE)\b""", re.I),
        re.compile(r"""["'](SELECT|INSERT|UPDATE|DELETE)\b[^"']*["']\s*\+""", re.I),
    ]
    for path in (REPO_ROOT / "backend").rglob("*.py"):
        if "tests" in path.parts:
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(p.search(line) for p in patterns):
                bad.append(f"{path.relative_to(REPO_ROOT)}:{i}: {line.strip()}")
    assert not bad, "string-built SQL:\n" + "\n".join(bad)


# --------------------------------------------------------------------------- T-002-S03
@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes; Pi check is in the on-device list")
def test_t002_s03_data_dir_and_db_permissions(dev_backend: Backend) -> None:
    assert (dev_backend.data_dir.stat().st_mode & 0o777) == 0o700
    time.sleep(0.5)
    for f in dev_backend.data_dir.glob("family_companion.db*"):
        assert (f.stat().st_mode & 0o777) == 0o600, f
