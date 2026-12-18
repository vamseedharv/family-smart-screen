"""Alembic environment (ADR-003): SQLite, batch mode for ALTERs, URL from FC_DATA_DIR.

Migrations are run explicitly (install.sh / update.sh / ExecStartPre), never by the app at startup.
"""

from __future__ import annotations

from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

import backend.models  # noqa: F401  (registers ORM tables on Base.metadata)
from backend.config.settings import Settings, database_path
from backend.db.base import Base
from backend.db.engine import harden_db_files, secure_data_dir

config = context.config
target_metadata = Base.metadata


def _database_url() -> str:
    # Programmatic callers (tests) set config.attributes["db_url"]; CLI callers use -x db_url=...
    override = config.attributes.get("db_url") or context.get_x_argument(as_dictionary=True).get(
        "db_url"
    )
    if override:
        return str(override)
    # Settings only: migrations must not need the app's secrets.
    data_dir = Path(Settings().data_dir)
    secure_data_dir(data_dir)  # data dir 0700, DB file 0600 (SEC-23)
    return f"sqlite:///{database_path(data_dir).as_posix()}"


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
    if not config.attributes.get("db_url"):
        harden_db_files(database_path(Path(Settings().data_dir)))


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
