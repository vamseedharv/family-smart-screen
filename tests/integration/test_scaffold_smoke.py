"""Scaffold smoke: the frozen contract is valid OpenAPI 3.1.

Owner: qa-engineer after the scaffold.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from openapi_spec_validator import validate

pytestmark = [pytest.mark.integration, pytest.mark.offline]

CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "architecture" / "api" / "openapi.yaml"


def test_contract_is_valid_openapi_31() -> None:
    spec = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert str(spec["openapi"]).startswith("3.1")
    validate(spec)
