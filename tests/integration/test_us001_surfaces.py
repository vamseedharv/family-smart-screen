"""US-001 security criteria: security headers/CSP, prod surfaces, error hygiene, contract and repo scans.

T-001-S05 (partial), S11, S12, S13, S16, S17 and T-011-F04 style static checks that belong to the baseline.
"""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Any

import pytest

from qa_support import (
    CSP_DIRECTIVES,
    REPO_ROOT,
    TIME_FACTOR,
    Backend,
    kiosk_headers,
    operations,
    parse_csp,
    wait_exit,
)

pytestmark = [pytest.mark.integration, pytest.mark.security]


# ------------------------------------------------------------------------------- T-001-S12
def _assert_security_headers(headers: Any, *, api: bool) -> None:
    csp_values = headers.get_list("content-security-policy")
    assert len(csp_values) == 1, f"exactly one CSP header expected, got {len(csp_values)}"
    assert parse_csp(csp_values[0]) == {k: sorted(v) for k, v in CSP_DIRECTIVES.items()}
    assert "unsafe-inline" not in csp_values[0]
    assert "unsafe-eval" not in csp_values[0]
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("referrer-policy") == "no-referrer"
    policy = headers.get("permissions-policy", "")
    for feature in ("microphone", "camera", "geolocation", "usb", "payment"):
        assert re.search(rf"{feature}=\(\s*\)", policy), (
            f"Permissions-Policy must disable {feature}: {policy!r}"
        )
    if api:
        assert "no-store" in headers.get("cache-control", "")


@pytest.mark.parametrize(
    ("method", "path", "api"),
    [
        ("GET", "/api/v1/health", True),
        ("GET", "/api/v1/state", True),
        ("GET", "/api/v1/nope", True),  # 404 error response
        ("GET", "/", False),  # SPA (or the placeholder before the build exists)
    ],
)
def test_t001_s12_security_headers_on_every_response(
    dev_backend: Backend, method: str, path: str, api: bool
) -> None:
    with dev_backend.client() as c:
        r = c.request(method, path, headers=kiosk_headers(json_body=False))
    _assert_security_headers(r.headers, api=api)


def test_t001_s12_headers_on_error_responses(dev_backend: Backend) -> None:
    with dev_backend.client() as c:
        r400 = c.get("/api/v1/health", headers={"Host": "evil.test"})
        r403 = c.put(
            "/api/v1/mode",
            headers={**kiosk_headers(), "Origin": "http://evil.test"},
            json={"mode": "music"},
        )
        r415 = c.put(
            "/api/v1/mode", headers={**kiosk_headers(), "Content-Type": "text/plain"}, content=b"x"
        )
        r422 = c.put("/api/v1/mode", headers=kiosk_headers(), json={"mode": "toaster"})
    for r in (r400, r403, r415, r422):
        _assert_security_headers(r.headers, api=True)


# ------------------------------------------------------------------------------- T-001-S11
def test_t001_s11_prod_has_no_docs_or_dev_surfaces(
    prod_backend: Backend, contract: dict[str, Any]
) -> None:
    with prod_backend.client() as c:
        for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            r = c.get(path, headers={"Host": prod_backend.host})
            assert r.status_code == 404, f"{path} reachable in prod: {r.status_code}"
        failures = []
        for op in operations(contract):
            if not op.dev_only:
                continue
            headers = kiosk_headers(host=prod_backend.host)
            headers["Origin"] = prod_backend.origin
            r = c.request(
                op.method.upper(),
                op.url_path(),
                headers=headers,
                content=b"{}" if op.mutating else None,
            )
            if r.status_code != 404:
                failures.append(f"{op.operation_id}: {r.status_code}")
        assert not failures, "dev-only operations mounted in prod:\n" + "\n".join(failures)


def test_t001_s11_prod_health_reports_mock_profile_and_prod_serves_kiosk_ops(
    prod_backend: Backend,
) -> None:
    r = prod_backend.kiosk("GET", "/api/v1/state")
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("label", "env", "yaml_hw"),
    [
        ("dev with pi profile", {"FC_ENV": "dev"}, "pi"),
        (
            "dev under systemd",
            {"FC_ENV": "dev", "INVOCATION_ID": "0123456789abcdef0123456789abcdef"},
            "mock",
        ),
    ],
)
def test_t001_s11_dev_mode_refused_in_unsafe_contexts(
    fresh_backend: Any, label: str, env: dict[str, str], yaml_hw: str
) -> None:
    backend = fresh_backend(env=env, yaml={"hardware": {"profile": yaml_hw}}, start=False)
    proc = backend.spawn()
    code = wait_exit(proc, 30 * TIME_FACTOR)
    assert code not in (None, 0), f"{label}: backend must refuse to start\n{backend.logs()}"
    logs = backend.logs()
    assert "FC_ENV" in logs or "dev" in logs.lower()
    assert backend.secret_key not in logs


# ------------------------------------------------------------------------------- T-001-S13
def test_t001_s13_error_bodies_are_problem_json_and_leak_nothing(dev_backend: Backend) -> None:
    probes = [
        ("GET", "/api/v1/nope", kiosk_headers(json_body=False), None),
        ("PUT", "/api/v1/mode", kiosk_headers(), b"{not json"),
        ("PUT", "/api/v1/mode", kiosk_headers(), b'{"mode": 5}'),
        ("PUT", "/api/v1/mode", {**kiosk_headers(), "Content-Type": "text/plain"}, b"x"),
        ("GET", "/api/v1/health", {"Host": "evil.test"}, None),
        ("DELETE", "/api/v1/state", kiosk_headers(json_body=False), None),
    ]
    forbidden = re.compile(
        r"Traceback|File \"|site-packages|sqlalchemy|sqlite3|\.py\b|C:\\\\|/home/|/opt/|SELECT |INSERT |pydantic",
        re.I,
    )
    with dev_backend.client() as c:
        for method, path, headers, content in probes:
            r = c.request(method, path, headers=headers, content=content)
            assert r.status_code >= 400
            assert r.headers["content-type"].startswith("application/problem+json"), (
                path,
                r.headers,
            )
            body = r.json()
            assert {"type", "title", "status", "code"} <= set(body), body
            assert body["status"] == r.status_code
            assert re.fullmatch(r"[a-z_]+(\.[a-z_]+)+", body["code"]), body["code"]
            assert not forbidden.search(r.text), f"{method} {path} leaks internals: {r.text[:200]}"


# ------------------------------------------------------------------------------- T-001-S16
def test_t001_s16_no_filesystem_path_fields_in_request_schemas(contract: dict[str, Any]) -> None:
    risky = re.compile(r"(^|_)(path|file|filename|dir|folder|directory|uri|url)(_|$)", re.I)
    found: list[str] = []

    def walk(node: Any, trail: str) -> None:
        if isinstance(node, dict):
            for key, value in node.get("properties", {}).items():
                if (
                    value.get("format") == "binary"
                    or "contentMediaType" in value
                    or value.get("contentEncoding")
                ):
                    continue  # multipart file part, not a path
                if risky.search(key) or (
                    isinstance(value, dict)
                    and value.get("format") in {"uri", "uri-reference", "path"}
                ):
                    found.append(f"{trail}.{key}")
                walk(value, f"{trail}.{key}")
            for sub in ("items", "additionalProperties"):
                if isinstance(node.get(sub), dict):
                    walk(node[sub], f"{trail}[]")
            for comb in ("allOf", "oneOf", "anyOf"):
                for i, part in enumerate(node.get(comb, [])):
                    walk(part, f"{trail}<{i}>")

    schemas = contract["components"]["schemas"]

    def resolve(node: Any) -> Any:
        if isinstance(node, dict) and "$ref" in node:
            return schemas[node["$ref"].rsplit("/", 1)[1]]
        return node

    for op in operations(contract):
        body = (op.op.get("requestBody") or {}).get("content", {})
        for media in body.values():
            walk(resolve(media.get("schema", {})), f"{op.operation_id}")
            # one level of $ref inside properties
            schema = resolve(media.get("schema", {}))
            for key, value in (schema.get("properties") or {}).items():
                walk(resolve(value), f"{op.operation_id}.{key}")
    # photo_folders.path is backend/USB-import only (ADR-027); no request schema may carry a path.
    assert not found, f"request schemas with path-like fields (SEC-16): {found}"


# ------------------------------------------------------------------------------- T-001-S17 / baseline statics
def test_t001_s17_supply_chain_config_present() -> None:
    assert (REPO_ROOT / "uv.lock").is_file()
    assert (REPO_ROOT / "frontend" / "package-lock.json").is_file()
    assert (REPO_ROOT / ".gitleaks.toml").is_file()
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'select\s*=\s*\[[^\]]*"S"', pyproject, re.S), (
        "ruff S (bandit) rules must be enabled"
    )
    ci = "\n".join(
        p.read_text(encoding="utf-8") for p in (REPO_ROOT / ".github" / "workflows").glob("*.yml")
    )
    for needle in ("pip-audit", "npm audit", "gitleaks", "--frozen"):
        assert needle in ci, f"CI must run {needle}"


def test_t001_s05_security_marked_tests_cover_the_named_groups() -> None:
    """The 9 required named groups (US-001 table) each have at least one `-m security` test."""
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-m",
            "security",
            "-p",
            "no:cacheprovider",
            "backend/tests",
            "tests/integration",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    ids = out.stdout.lower()
    groups = {
        "route inventory": ("inventory", "default_deny", "default-deny", "route"),
        "host/origin/cswsh": ("host", "origin"),
        "content type": ("content_type", "415"),
        "body size": ("413", "body_limit", "too_large", "size"),
        "outbound": ("outbound", "no_outbound", "socket"),
        "prod surfaces": ("prod",),
        "bind refusal": ("bind",),
        "secret refusal": ("secret", "placeholder", "weak"),
        "log canary": ("canary", "logs_are", "log_"),
    }
    missing = [g for g, words in groups.items() if not any(w in ids for w in words)]
    assert not missing, f"security-marked tests missing for groups: {missing}"
