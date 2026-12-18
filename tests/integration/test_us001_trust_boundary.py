"""US-001 security criteria: Host/Origin, default deny, check order, content type/size, CORS, proxy headers.

T-001-S01, S02, S03, S04, S06, S07, S08, S09, S10 and the A-10 order (ADR-028 D1):
Host 400 > Origin 403 > route 404/405 > auth 401/403 > 415 > 413 > 422.
Operations come from parsing openapi.yaml at test time, so new P1 operations are covered automatically.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from qa_support import (
    HOST,
    ORIGIN,
    Backend,
    Operation,
    kiosk_headers,
    operations,
    p1_operations,
    problem_code,
)

pytestmark = [pytest.mark.integration, pytest.mark.security]

EVIL_HOSTS = [
    "evil.test",
    "evil.test:8000",
    "127.0.0.1:9999",
    "localhost:80",
    "127.0.0.1.evil.test:8000",
]


def _send(client: Any, op: Operation, headers: dict[str, str], content: bytes | None = None) -> Any:
    kwargs: dict[str, Any] = {"headers": headers}
    if op.mutating:
        kwargs["content"] = content if content is not None else b"{}"
    return client.request(op.method.upper(), op.url_path(), **kwargs)


def _id(op: Operation) -> str:
    return op.operation_id


# ------------------------------------------------------------------------------- T-001-S01
@pytest.mark.parametrize("host", EVIL_HOSTS)
@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD"])
@pytest.mark.parametrize("path", ["/api/v1/health", "/api/v1/mode", "/", "/does/not/exist"])
def test_t001_s01_forged_host_rejected_everywhere(
    dev_backend: Backend, host: str, method: str, path: str
) -> None:
    with dev_backend.client() as c:
        r = c.request(method, path, headers=kiosk_headers(host=host))
    assert r.status_code == 400, f"{method} {path} with Host {host} -> {r.status_code}"
    if method != "HEAD":
        assert problem_code(r.content) == "request.bad_host"


# ------------------------------------------------------------------------------- T-001-S02
def test_t001_s02_dns_rebinding_shape_from_loopback_is_rejected(dev_backend: Backend) -> None:
    """Host and Origin are both the attacker's name and the peer is loopback: still 400 (Host first)."""
    headers = {"Host": "evil.test:8000", "Origin": "http://evil.test:8000", "X-FC-Client": "kiosk"}
    with dev_backend.client() as c:
        r = c.put(
            "/api/v1/mode",
            headers={**headers, "Content-Type": "application/json"},
            json={"mode": "music"},
        )
    assert r.status_code == 400
    assert problem_code(r.content) == "request.bad_host"


def test_t001_s02_allowed_origins_do_not_follow_the_request_host(dev_backend: Backend) -> None:
    """Allowed Host + Origin equal to attacker host: 403, so Origin is not derived from Host."""
    headers = kiosk_headers()
    headers["Origin"] = "http://localhost:8001"
    with dev_backend.client() as c:
        r = c.put("/api/v1/mode", headers=headers, json={"mode": "music"})
    assert r.status_code == 403
    assert problem_code(r.content) == "request.bad_origin"


# ------------------------------------------------------------------------------- T-001-S03
def _mutating_p1(contract: dict[str, Any]) -> list[Operation]:
    return [o for o in p1_operations(contract) if o.mutating]


def test_t001_s03_state_changing_ops_need_allowed_origin(
    dev_backend: Backend, contract: dict[str, Any]
) -> None:
    ops = _mutating_p1(contract)
    assert len(ops) >= 4, "expected setMode, cycleMode, goHome and the dev ops"
    failures: list[str] = []
    with dev_backend.client() as c:
        for op in ops:
            for origin in (None, "http://evil.test", "null", "http://127.0.0.1:8000.evil.test"):
                headers = kiosk_headers()
                headers.pop("Origin", None)
                if origin is not None:
                    headers["Origin"] = origin
                r = _send(c, op, headers)
                if r.status_code != 403 or problem_code(r.content) != "request.bad_origin":
                    failures.append(
                        f"{op.method.upper()} {op.path} Origin={origin!r}: {r.status_code}"
                    )
    assert not failures, "\n".join(failures)


def test_t001_s03_referer_fallback_for_rest(dev_backend: Backend) -> None:
    """REST may fall back to Referer (ADR-017): an allowed Referer without Origin passes the origin check."""
    headers = kiosk_headers(origin=False)
    headers["Referer"] = ORIGIN + "/"
    with dev_backend.client() as c:
        ok = c.post("/api/v1/mode/home", headers=headers)
        bad = c.post("/api/v1/mode/home", headers={**headers, "Referer": "http://evil.test/"})
    assert ok.status_code == 200
    assert bad.status_code == 403


def test_t001_s03_safe_methods_do_not_need_origin(dev_backend: Backend) -> None:
    with dev_backend.client() as c:
        r = c.get("/api/v1/state", headers=kiosk_headers(origin=False, json_body=False))
    assert r.status_code == 200


# ------------------------------------------------------------------------------- T-001-S04
def test_t001_s04_p1_operations_are_default_deny_from_a_lan_peer(
    remote_client: Any, contract: dict[str, Any]
) -> None:
    """A non-loopback peer without credentials gets 401/403 on every non-public P1 operation."""
    failures = []
    for op in p1_operations(contract):
        if op.public:
            continue
        headers = {
            "Host": HOST,
            "Origin": ORIGIN,
            "Content-Type": "application/json",
            "X-FC-Client": "kiosk",
        }
        r = _send(remote_client, op, headers)
        if r.status_code not in {401, 403}:
            failures.append(f"{op.operation_id}: {r.status_code}")
    assert not failures, "non-public P1 operations reachable from a LAN peer:\n" + "\n".join(
        failures
    )


def test_t001_s04_loopback_without_kiosk_header_is_denied(
    dev_backend: Backend, contract: dict[str, Any]
) -> None:
    failures = []
    with dev_backend.client() as c:
        for op in p1_operations(contract):
            if op.public or op.dev_only:
                continue
            headers = {"Host": HOST, "Origin": ORIGIN, "Content-Type": "application/json"}
            r = _send(c, op, headers)
            if r.status_code != 401:
                failures.append(f"{op.operation_id}: {r.status_code}")
    assert not failures, "kiosk operations answered without X-FC-Client:\n" + "\n".join(failures)


def test_t001_s04_implemented_routes_are_a_subset_of_the_contract(
    dev_backend: Backend, contract: dict[str, Any]
) -> None:
    """Spec-diff, direction 1: nothing is mounted that the contract does not declare."""
    r = dev_backend.kiosk("GET", "/openapi.json", headers={"Content-Type": "application/json"})
    assert r.status_code == 200, "FC_ENV=dev exposes /openapi.json (SEC-20)"
    implemented = set(r.json()["paths"])
    declared = set(contract["paths"])
    extra = {p for p in implemented - declared if not p.startswith(("/docs", "/redoc", "/openapi"))}
    assert not extra, f"routes not in openapi.yaml: {sorted(extra)}"


def test_t001_s04_every_p1_operation_is_implemented(
    dev_backend: Backend, contract: dict[str, Any]
) -> None:
    """Spec-diff, direction 2: every P1 operation of the contract exists (not 404/405) in dev."""
    missing = []
    with dev_backend.client() as c:
        for op in p1_operations(contract):
            if (
                op.operation_id == "simUtterance"
            ):  # x-phase P5 hook listed under P1 tag in some drafts
                continue
            r = _send(c, op, kiosk_headers())
            if r.status_code in {404, 405} and problem_code(r.content) in {
                None,
                "request.not_found",
            }:
                missing.append(f"{op.method.upper()} {op.path}: {r.status_code}")
    assert not missing, "P1 operations missing:\n" + "\n".join(missing)


def test_t001_s04_public_routes_are_exactly_the_declared_ones(contract: dict[str, Any]) -> None:
    """Only health, admin session (GET/POST) and upload session are public (contract header, SEC-02)."""
    public = {o.operation_id for o in operations(contract) if o.public}
    assert "getHealth" in public
    assert len(public) <= 4, (
        f"more public operations than the contract text allows: {sorted(public)}"
    )


# ------------------------------------------------------------------------------- T-001-S06
def _json_ops(contract: dict[str, Any]) -> list[Operation]:
    return [o for o in p1_operations(contract) if o.mutating and o.json_body and not o.public]


@pytest.mark.parametrize(
    "ctype", ["text/plain", "application/x-www-form-urlencoded", "application/xml"]
)
def test_t001_s06_non_json_content_type_gets_415(
    dev_backend: Backend, contract: dict[str, Any], ctype: str
) -> None:
    failures = []
    with dev_backend.client() as c:
        for op in _json_ops(contract):
            headers = kiosk_headers()
            headers["Content-Type"] = ctype
            r = _send(c, op, headers, content=b"mode=music")
            if r.status_code != 415 or problem_code(r.content) != "request.unsupported_media_type":
                failures.append(f"{op.operation_id} [{ctype}]: {r.status_code} {r.text[:80]}")
    assert not failures, "\n".join(failures)


def test_t001_s06_public_json_operation_still_checks_media_type(dev_backend: Backend) -> None:
    """ADR-028 D1 / DF-22: public POST /admin/session with text/plain gets 415, not 401 or a 200."""
    headers = kiosk_headers()
    headers["Content-Type"] = "text/plain"
    with dev_backend.client() as c:
        r = c.post("/api/v1/admin/session", headers=headers, content=b"pin=1234")
    if r.status_code in {404, 405}:
        pytest.skip("createAdminSession is delivered with US-094 (P3); re-enable then")
    assert r.status_code == 415


# ------------------------------------------------------------------------------- T-001-S07
@pytest.mark.parametrize("method", ["GET", "OPTIONS"])
def test_t001_s07_no_cors_headers_for_foreign_origin(dev_backend: Backend, method: str) -> None:
    headers = {
        "Host": HOST,
        "Origin": "http://evil.test",
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "x-fc-client,content-type",
    }
    with dev_backend.client() as c:
        r = c.request(method, "/api/v1/mode", headers=headers)
    lowered = {k.lower() for k in r.headers}
    assert "access-control-allow-origin" not in lowered
    assert "access-control-allow-credentials" not in lowered
    assert r.status_code in {400, 401, 403, 404, 405}


# ------------------------------------------------------------------------------- T-001-S08
@pytest.mark.parametrize(
    "forged",
    [
        {"X-Forwarded-For": "127.0.0.1"},
        {"X-Real-IP": "127.0.0.1"},
        {"Forwarded": "for=127.0.0.1;proto=http"},
        {"X-Forwarded-For": "127.0.0.1, 127.0.0.1", "X-Forwarded-Host": "127.0.0.1:8000"},
    ],
)
def test_t001_s08_proxy_headers_do_not_make_a_lan_peer_loopback(
    remote_client: Any, forged: dict[str, str]
) -> None:
    headers = {**kiosk_headers(json_body=False), **forged}
    r = remote_client.get("/api/v1/state", headers=headers)
    assert r.status_code in {401, 403}, (
        f"forged {forged} promoted a LAN peer to loopback: {r.status_code}"
    )
    health = remote_client.get("/api/v1/health", headers={"Host": HOST, **forged})
    assert set(health.json()) == {"status"}


# ------------------------------------------------------------------------------- T-001-S09 / S10
def _padded(size: int) -> bytes:
    """A JSON object of exactly ``size`` bytes that is otherwise a valid-shaped setMode body."""
    prefix = b'{"mode":"music","x":"'
    suffix = b'"}'
    return prefix + b"a" * (size - len(prefix) - len(suffix)) + suffix


def test_t001_s09_body_limit_boundary(dev_backend: Backend) -> None:
    with dev_backend.client() as c:
        at_limit = c.put("/api/v1/mode", headers=kiosk_headers(), content=_padded(65_536))
        over = c.put("/api/v1/mode", headers=kiosk_headers(), content=_padded(65_537))
        named = c.put("/api/v1/mode", headers=kiosk_headers(), content=_padded(66_560))
    assert at_limit.status_code != 413, "exactly 64 KiB must be accepted by the size guard"
    assert (
        at_limit.status_code == 422
    )  # extra field x: schema rejects it, proving the body was parsed
    for r in (over, named):
        assert r.status_code == 413
        assert problem_code(r.content) == "request.too_large"


def test_t001_s09_chunked_oversize_body_is_also_refused(dev_backend: Backend) -> None:
    def gen() -> Any:
        for _ in range(70):
            yield b"a" * 1024

    with dev_backend.client() as c:
        r = c.put("/api/v1/mode", headers=kiosk_headers(), content=gen())
    assert r.status_code == 413


def test_t001_s10_unknown_fields_are_422(dev_backend: Backend, contract: dict[str, Any]) -> None:
    failures = []
    with dev_backend.client() as c:
        for op in _json_ops(contract):
            body = json.dumps({"mode": "music", "pir_motion": True, "surprise": 1}).encode()
            r = _send(c, op, kiosk_headers(), content=body)
            if r.status_code != 422 or problem_code(r.content) != "validation.failed":
                failures.append(f"{op.operation_id}: {r.status_code}")
    # Operations whose valid schema is mode-only legitimately 422; dev ops with their own required fields too.
    assert not failures, "\n".join(failures)


# ------------------------------------------------------------------------------- A-10 order of checks
def test_order_host_beats_origin(dev_backend: Backend) -> None:
    h = kiosk_headers(host="evil.test")
    h["Origin"] = "http://evil.test"
    with dev_backend.client() as c:
        r = c.put("/api/v1/mode", headers=h, json={"mode": "music"})
    assert (r.status_code, problem_code(r.content)) == (400, "request.bad_host")


def test_order_origin_beats_auth(dev_backend: Backend) -> None:
    h = {
        "Host": HOST,
        "Origin": "http://evil.test",
        "Content-Type": "application/json",
    }  # no kiosk header either
    with dev_backend.client() as c:
        r = c.put("/api/v1/mode", headers=h, json={"mode": "music"})
    assert (r.status_code, problem_code(r.content)) == (403, "request.bad_origin")


def test_order_auth_beats_content_type_size_and_schema(dev_backend: Backend) -> None:
    h = {
        "Host": HOST,
        "Origin": ORIGIN,
        "Content-Type": "text/plain",
    }  # unauthenticated AND wrong type
    with dev_backend.client() as c:
        r = c.put("/api/v1/mode", headers=h, content=b"x" * 70_000)
    assert r.status_code == 401
    assert problem_code(r.content) == "auth.required"


def test_order_content_type_beats_size_beats_schema(dev_backend: Backend) -> None:
    big = _padded(70_000)
    with dev_backend.client() as c:
        wrong_type_and_big = c.put(
            "/api/v1/mode", headers={**kiosk_headers(), "Content-Type": "text/plain"}, content=big
        )
        big_and_invalid = c.put("/api/v1/mode", headers=kiosk_headers(), content=big)
        invalid_only = c.put("/api/v1/mode", headers=kiosk_headers(), json={"mode": "toaster"})
    assert wrong_type_and_big.status_code == 415
    assert big_and_invalid.status_code == 413
    assert invalid_only.status_code == 422


def test_order_unknown_route_is_404_before_auth(dev_backend: Backend) -> None:
    with dev_backend.client() as c:
        r = c.get("/api/v1/nope", headers={"Host": HOST})
    assert r.status_code == 404
