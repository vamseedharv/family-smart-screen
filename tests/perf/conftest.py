"""Perf smoke fixtures: reuse the QA integration fixtures (owner: qa-engineer). Run: pytest tests/perf -m perf."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))

from qa_fixtures import (  # noqa: F401
    canary,
    contract,
    dev_backend,
    fresh_backend,
    ollama_stopped,
    prod_backend,
    remote_client,
    reset_dev,
    session_workdir,
)
