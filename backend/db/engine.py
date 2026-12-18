"""SQLite engines (ADR-003): WAL, synchronous=FULL, foreign_keys=ON, owner-only permissions."""

from __future__ import annotations

import contextlib
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from backend.config.settings import database_path


def _on_connect(dbapi_connection: sqlite3.Connection, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=FULL")  # a committed row survives SIGKILL and power loss
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def secure_data_dir(data_dir: Path) -> Path:
    """Create the data dir (0700) and an empty DB file (0600) if missing (SEC-23)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        with contextlib.suppress(OSError):
            data_dir.chmod(0o700)
    db_file = database_path(data_dir)
    if not db_file.exists():
        fd = os.open(db_file, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
    return db_file


def harden_db_files(db_file: Path) -> None:
    """chmod the DB, WAL and SHM files to 0600 (POSIX only; the WAL appears lazily)."""
    if os.name == "nt":  # POSIX permission bits only
        return
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_file) + suffix)
        if candidate.exists():
            with contextlib.suppress(OSError):
                candidate.chmod(0o600)


def make_sync_engine(db_file: Path) -> Engine:
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    event.listen(engine, "connect", _on_connect)
    return engine


def make_async_engine(db_file: Path) -> AsyncEngine:
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    event.listen(engine.sync_engine, "connect", _on_connect)
    return engine
