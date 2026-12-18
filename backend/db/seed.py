"""Idempotent seed: ``python -m backend.db.seed`` (ADR-028 D6).

Run after ``alembic upgrade head``. It inserts the default ``night_settings`` row only if the table
is empty and never updates an existing row, so any number of runs leaves exactly one row.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import Engine, func, insert, select
from sqlalchemy.exc import OperationalError

from backend.config.settings import Settings, database_path
from backend.db.engine import harden_db_files, make_sync_engine, secure_data_dir
from backend.models.tables import night_settings

NIGHT_DEFAULTS = {
    "enabled": 1,
    "start_time": "22:00",
    "end_time": "06:00",
    "photo_brightness": 0.20,  # fraction of full brightness; product range 0.10 to 0.25
    "clock_color": "amber",
    "dnd_enabled": 1,
    "default_snooze_minutes": 10,
    "max_snooze_count": 3,
}


def seed(engine: Engine) -> dict[str, int]:
    """Apply every seed step; returns how many rows each step inserted."""
    inserted = {"night_settings": 0}
    with engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(night_settings)).scalar_one()
        if count == 0:
            conn.execute(insert(night_settings).values(**NIGHT_DEFAULTS))
            inserted["night_settings"] = 1
    return inserted


def main() -> int:
    data_dir = Path(Settings().data_dir)
    db_file = secure_data_dir(data_dir)
    engine = make_sync_engine(db_file)
    try:
        result = seed(engine)
    except OperationalError:
        sys.stderr.write("seed failed: run `alembic upgrade head` first\n")
        return 1
    finally:
        engine.dispose()
        harden_db_files(database_path(data_dir))
    sys.stdout.write(f"seed ok: {result}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
