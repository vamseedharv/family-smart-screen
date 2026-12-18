"""QA cross-process integration tests (owner: qa-engineer).

The pytest-socket loopback-only guard comes from pyproject addopts and applies here too (TEST-PLAN 3.2).
Fixtures live in qa_fixtures.py so tests/perf can share them.
"""

from __future__ import annotations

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
