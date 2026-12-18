"""Tests for the ops scripts, unit files and firewall rules (devops-engineer, US-007/US-008).

Everything here runs on a dev PC or CI without root and without a Pi:
- static checks over systemd/, scripts/, .github/ (repo-lint rules, THREAT-MODEL SEC-26, SEC-33);
- scripts/install.sh in --dry-run and --destdir (stage) modes: no users, apt, systemctl or nft;
- scripts/kiosk.sh with stub `curl` and `chromium-browser` programs;
- scripts/dev/*.sh helpers.

On-device checks (ss -tlnp, systemd-analyze security, kiosk escape test, ...) are NOT here; see
docs/release/RUNBOOK.md "On-device acceptance checks".

Run:  bash scripts/ci/run-pinned.sh scripts/ci/requirements/pytest.txt python -m pytest \
-c scripts/tests/pytest.ini scripts/tests -q
"""

from __future__ import annotations

# ruff: noqa: S104, S108
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IS_WINDOWS = sys.platform == "win32"
SERVICE_USERS = {"fc", "fc-voice", "fc-kiosk", "fc-decode", "ollama"}


def _find_bash() -> str:
    override = os.environ.get("FC_TEST_BASH")
    if override:
        return override
    if IS_WINDOWS:  # avoid C:\Windows\System32\bash.exe (WSL launcher)
        for cand in (
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files\Git\usr\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ):
            if Path(cand).exists():
                return cand
    found = shutil.which("bash")
    if not found:
        pytest.skip("bash not found")
    return found


BASH = _find_bash()


def posix(p: Path | str) -> str:
    """Path as bash understands it (C:\\x -> /c/x on Git Bash)."""
    s = str(p).replace("\\", "/")
    if IS_WINDOWS and re.match(r"^[A-Za-z]:/", s):
        s = "/" + s[0].lower() + s[2:]
    return s


def sh(
    args: list[str], *, env: dict[str, str] | None = None, cwd: Path = ROOT, timeout: float = 900
) -> subprocess.CompletedProcess[str]:
    full_env = {**os.environ, **(env or {})}
    return subprocess.run(
        [BASH, *args],
        cwd=cwd,
        env=full_env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        encoding="utf-8",
        errors="replace",
    )


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def strip_comments(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def unit_values(rel: str, key: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(rf"^{key}=(.*)$", read(rel), re.M)]


# --------------------------------------------------------------------------------------------
# Static repo-lint rules
# --------------------------------------------------------------------------------------------
def _ops_text_files() -> list[Path]:
    files: list[Path] = []
    for base in ("scripts", "systemd", ".github"):
        for p in (ROOT / base).rglob("*"):
            if p.is_file() and p.suffix in {
                ".sh",
                ".ps1",
                ".service",
                ".socket",
                ".conf",
                ".yml",
                ".yaml",
            }:
                if "tests" in p.parts and p.parent.name == "tests":
                    continue  # this file describes the patterns
                files.append(p)
    return files


PIPED_INSTALLER = [
    re.compile(r"(curl|wget)\b[^\n]*\|\s*(sudo\s+)?(ba|z|da)?sh\b"),
    re.compile(r"(sh|bash)\s+<\(\s*(curl|wget)"),
    re.compile(r"(sh|bash)\s+-c\s+[\"']?\$\(\s*(curl|wget)"),
    re.compile(
        r"\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n]*\|\s*(iex|Invoke-Expression)", re.I
    ),
]


@pytest.mark.parametrize("path", _ops_text_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_piped_remote_installer(path: Path) -> None:
    """SEC-33 / ADR-025: never pipe a remote script into a shell."""
    text = strip_comments(path.read_text(encoding="utf-8"))
    for rx in PIPED_INSTALLER:
        assert not rx.search(text), f"{path}: matches {rx.pattern}"


FORBIDDEN_CHROMIUM = [
    "--remote-debugging-port",
    "--no-sandbox",
    "--disable-web-security",
    "--allow-running-insecure-content",
]
REQUIRED_CHROMIUM = [
    "--kiosk",
    "--noerrdialogs",
    "--disable-pinch",
    "--overscroll-history-navigation=0",
    "--autoplay-policy=no-user-gesture-required",
]


def test_kiosk_flags() -> None:
    """SEC-26 / US-008: required flags present, forbidden flags absent (comments included)."""
    for rel in ("scripts/kiosk.sh", "systemd/kiosk.service"):
        text = read(rel)
        for flag in FORBIDDEN_CHROMIUM:
            assert flag not in text, f"{rel} contains forbidden flag {flag}"
    kiosk = read("scripts/kiosk.sh")
    for flag in REQUIRED_CHROMIUM:
        assert flag in kiosk, f"kiosk.sh lacks {flag}"
    # Private profile under the kiosk user's home, never a shared directory.
    assert re.search(r"--user-data-dir=\"\$PROFILE_DIR\"", kiosk)
    assert not re.search(r"--user-data-dir=/(tmp|var/tmp|dev/shm)", kiosk)


UNITS = {
    "systemd/backend.service": "fc",
    "systemd/voice.service": "fc-voice",
    "systemd/kiosk.service": "fc-kiosk",
    "systemd/fc-decode@.service": "fc-decode",
}


@pytest.mark.parametrize(("rel", "user"), UNITS.items())
def test_unit_user_and_baseline_hardening(rel: str, user: str) -> None:
    """US-007: one dedicated user per unit, never root or the Pi OS first user; baseline sandbox."""
    assert unit_values(rel, "User") == [user]
    assert unit_values(rel, "NoNewPrivileges") == ["yes"]
    assert unit_values(rel, "ProtectSystem") == ["strict"]
    assert unit_values(rel, "PrivateTmp") == ["yes"]
    assert unit_values(rel, "CapabilityBoundingSet") == [""]
    assert unit_values(rel, "UMask") == ["0077"]


def test_ollama_dropin_hardening_and_loopback() -> None:
    rel = "systemd/ollama.service.d/override.conf"
    text = read(rel)
    assert unit_values(rel, "NoNewPrivileges") == ["yes"]
    assert unit_values(rel, "ProtectSystem") == ["strict"]
    assert unit_values(rel, "PrivateTmp") == ["yes"]
    assert unit_values(rel, "CapabilityBoundingSet") == [""]
    assert unit_values(rel, "UMask") == ["0077"]
    assert "Environment=OLLAMA_HOST=127.0.0.1:11434" in text  # SEC-30
    assert "UnsetEnvironment=OLLAMA_ORIGINS" in text
    assert not re.search(r"^Environment=.*OLLAMA_ORIGINS", text, re.M)
    assert "0.0.0.0" not in text
    assert unit_values(rel, "IPAddressDeny") == ["any"]
    assert unit_values(rel, "IPAddressAllow") == ["localhost"]
    assert unit_values("systemd/ollama.service", "User") == ["ollama"]


def test_all_service_users_are_exactly_the_approved_five() -> None:
    found: set[str] = set()
    for p in (ROOT / "systemd").rglob("*"):
        if p.is_file():
            found.update(re.findall(r"^User=(\S+)$", p.read_text(encoding="utf-8"), re.M))
    assert found == SERVICE_USERS


def test_backend_unit() -> None:
    rel = "systemd/backend.service"
    assert unit_values(rel, "Type") == ["notify"]
    assert unit_values(rel, "WatchdogSec")
    assert unit_values(rel, "Restart") == ["always"]
    (exec_start,) = unit_values(rel, "ExecStart")
    assert "--host 127.0.0.1" in exec_start
    assert "--workers 1" in exec_start
    # uvicorn defaults (16 MiB WS frames, unlimited concurrency) are capped at the unit level.
    assert "--ws-max-size 65536" in exec_start
    assert "--limit-concurrency 64" in exec_start
    assert "--timeout-keep-alive 5" in exec_start
    assert "0.0.0.0" not in exec_start
    assert unit_values(rel, "EnvironmentFile") == ["/etc/family-companion/backend.env"]
    assert unit_values(rel, "IPAddressDeny") == ["any"]  # SEC-25 until an integration is approved
    assert unit_values(rel, "IPAddressAllow") == ["localhost"]
    assert "Environment=HF_HUB_OFFLINE=1" in read(rel)  # SEC-31
    assert "Environment=HF_HUB_DISABLE_TELEMETRY=1" in read(rel)
    assert unit_values(rel, "ReadWritePaths") == ["/var/lib/family-companion"]


def test_voice_unit_is_isolated() -> None:
    rel = "systemd/voice.service"
    text = read(rel)
    assert unit_values(rel, "EnvironmentFile") == ["/etc/family-companion/voice.env"]
    assert "backend.env" not in unit_values(rel, "EnvironmentFile")[0]
    assert not unit_values(rel, "ReadWritePaths")  # SEC-35a: no writable path at all
    assert unit_values(rel, "LimitCORE") == ["0"]
    assert unit_values(rel, "IPAddressDeny") == ["any"]
    assert unit_values(rel, "IPAddressAllow") == ["localhost"]
    inaccessible = " ".join(unit_values(rel, "InaccessiblePaths"))
    assert "/var/lib/family-companion" in inaccessible
    assert "backend.env" in inaccessible
    assert "HF_HUB_OFFLINE=1" in text
    # SEC-107: tmp dirs and shared memory are read-only (no audio can touch disk).
    assert unit_values(rel, "PrivateTmp") == ["yes"]
    assert unit_values(rel, "ReadOnlyPaths") == ["/tmp /var/tmp /dev/shm"]
    assert "SupplementaryGroups" not in text  # `audio` comes from install.sh group membership only
    assert "FC_SECRET_KEY" not in strip_comments(text)


def test_decode_units() -> None:
    sock = "systemd/fc-decode.socket"
    assert unit_values(sock, "ListenStream") == ["/run/family-companion/decode.sock"]
    assert unit_values(sock, "SocketMode") == ["0660"]
    assert unit_values(sock, "SocketUser") == ["fc"]
    assert unit_values(sock, "Accept") == ["yes"]
    svc = "systemd/fc-decode@.service"
    assert unit_values(svc, "PrivateNetwork") == ["yes"]
    assert unit_values(svc, "RuntimeMaxSec") == ["30"]
    assert unit_values(svc, "MemoryMax") == ["768M"]
    assert not unit_values(svc, "ReadWritePaths")
    assert unit_values(svc, "IPAddressDeny") == ["any"]
    ina = " ".join(unit_values(svc, "InaccessiblePaths"))
    assert "/var/lib/family-companion" in ina
    assert "/etc/family-companion" in ina
    assert not unit_values(svc, "EnvironmentFile")


def test_kiosk_unit() -> None:
    rel = "systemd/kiosk.service"
    (exec_start,) = unit_values(rel, "ExecStart")
    assert exec_start.startswith("/usr/bin/labwc ")
    assert "-C /etc/family-companion-kiosk/labwc" in exec_start
    assert exec_start.endswith("/opt/family-companion/app/scripts/kiosk.sh")
    assert unit_values(rel, "Restart") == ["always"]
    assert unit_values(rel, "IPAddressDeny") == ["any"]
    assert not unit_values(rel, "EnvironmentFile")  # the kiosk never sees secrets
    assert "/etc/family-companion" in " ".join(unit_values(rel, "InaccessiblePaths"))


def test_labwc_config_has_no_keybinds() -> None:
    """ADR-019: all labwc keybinds removed, no root menu."""
    xml = re.sub(r"<!--.*?-->", "", read("scripts/labwc/rc.xml"), flags=re.S)
    assert "<default" not in xml
    assert "<keybind" not in xml
    assert "<mousebind" not in xml
    assert "<menu" not in re.sub(
        r"<!--.*?-->", "", read("scripts/labwc/menu.xml"), flags=re.S
    ).replace("openbox_menu", "")


def test_chromium_policy() -> None:
    """US-008 managed policy content (SEC-26)."""
    pol = json.loads(read("scripts/chromium/fc.json"))
    assert pol["URLBlocklist"] == ["*"]
    assert pol["URLAllowlist"] == ["http://127.0.0.1:8000/*"]
    assert pol["DeveloperToolsAvailability"] == 2
    assert pol["AudioCaptureAllowed"] is False
    assert pol["VideoCaptureAllowed"] is False
    assert pol["DownloadRestrictions"] == 3
    assert pol["PrintingEnabled"] is False
    assert pol["BrowserSignin"] == 0
    assert pol["SyncDisabled"] is True
    assert pol["PasswordManagerEnabled"] is False
    assert pol["TranslateEnabled"] is False
    assert pol["MetricsReportingEnabled"] is False
    assert pol["ExtensionInstallBlocklist"] == ["*"]
    assert pol["AllowFileSelectionDialogs"] is False
    assert pol["SafeBrowsingProtectionLevel"] == 0
    assert pol["IncognitoModeAvailability"] == 1


def test_nftables_ruleset() -> None:
    """SEC-05: default-drop inbound for IPv4 and IPv6, nothing opened in P1."""
    text = strip_comments(read("scripts/nftables/family-companion.nft"))
    assert "table inet fc_filter" in text  # `inet` covers IPv4 and IPv6
    assert re.search(r"hook input priority filter; policy drop;", text)
    assert re.search(r"hook forward priority filter; policy drop;", text)
    assert "ct state established,related accept" in text
    assert 'iifname "lo" accept' in text
    # The only rules that mention our ports must drop them (P1: nothing is open from the LAN).
    for line in text.splitlines():
        if re.search(r"\b(8000|11434|22)\b", line):
            assert "drop" in line, line
    assert "dport 22" not in text  # SSH is disabled (Q24)


def test_models_lock_format() -> None:
    entries = [
        ln
        for ln in read("scripts/models.lock").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    assert entries
    for ln in entries:
        parts = ln.split("|")
        assert len(parts) == 4, ln
        _, _ver, url, sha = parts
        if sha != "PENDING":
            assert re.fullmatch(r"[0-9a-f]{64}", sha), "sha256 must be 64 hex chars"
            assert url.startswith("https://")


def test_uv_requirements_are_hash_pinned() -> None:
    text = strip_comments(read("scripts/requirements-uv.txt"))
    assert re.search(r"^uv==\d+\.\d+\.\d+ \\", text, re.M)
    assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", text)) >= 3


def test_install_script_security_properties() -> None:
    text = strip_comments(read("scripts/install.sh"))
    assert not re.search(r"systemctl\s+(enable|unmask)\b[^\n]*\bssh", text)  # never enables SSH
    assert "systemctl mask ssh.service ssh.socket" in text
    assert 'uv" sync --frozen' in text
    assert "--require-hashes" in text
    assert "npm ci" not in text  # no Node on the device
    assert "npm install" not in text
    assert "FC_ENV prod" in text
    assert "0.0.0.0" not in text


def test_dev_launchers_match_prod_uvicorn_flags() -> None:
    """SEC-110, review N-6: dev uses the same proxy-header and limit flags as prod."""
    for rel in ("scripts/dev/run.sh", "scripts/dev/run.ps1"):
        text = read(rel)
        assert "--no-proxy-headers" in text
        assert re.search(r"--ws-max-size['\", ]+65536", text)
        assert re.search(r"--limit-concurrency['\", ]+64", text)
        assert re.search(r"--timeout-keep-alive['\", ]+5", text)


def test_ci_runs_offline_and_security_suites_and_py311_on_arm() -> None:
    """Review N-3 and N-4."""
    wf = read(".github/workflows/ci.yml")
    assert "-m offline" in wf
    assert "-m security" in wf
    arm = wf[wf.index("gates-aarch64:") : wf.index("e2e-smoke:")]
    assert 'UV_PYTHON: "3.11"' in arm


def test_ci_tools_are_hash_pinned() -> None:
    """SEC-113: no unpinned uvx / `uv run --with` in CI; every tool comes from a hashed file."""
    wf = strip_comments(read(".github/workflows/ci.yml"))
    assert "uvx" not in wf
    assert "--with pytest" not in wf
    for name in ("pytest", "semgrep", "pip-audit", "openapi-spec-validator"):
        text = read(f"scripts/ci/requirements/{name}.txt")
        assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", text)) >= 1
        assert f"requirements/{name}.txt" in wf


def test_runbook_maintenance_rules() -> None:
    """Security review section 5: no unmask, no init=/bin/sh, no rescue.target in the docs."""
    rb = read("docs/release/RUNBOOK.md")
    assert "systemd.unit=multi-user.target" in rb
    for banned in ("init=/bin/sh", "rescue.target", "systemctl unmask", "enable --now ssh"):
        assert banned not in rb
    for check in ("/proc/cmdline", "kiosk.service", "masked", "policy drop"):
        assert check in rb


def test_workflow_is_least_privilege_and_pinned() -> None:
    wf = read(".github/workflows/ci.yml")
    assert re.search(r"^permissions:\n\s+contents: read", wf, re.M)
    for line in wf.splitlines():
        m = re.match(r"\s*- uses: (\S+)", line) or re.match(r"\s+uses: (\S+)", line)
        if m:
            assert re.search(r"@[0-9a-f]{40}$", m.group(1)), (
                f"action not pinned to a SHA: {m.group(1)}"
            )
    assert "persist-credentials: false" in wf
    assert "scripts/ci/run-gates.sh" in wf
    for tool in (
        "gitleaks",
        "semgrep",
        "pip-audit",
        "npm",
        "shellcheck",
        "systemd-analyze",
        "openapi-spec-validator",
    ):
        assert tool in wf, f"CI lacks {tool}"
    assert "pull_request_target" not in wf


# --------------------------------------------------------------------------------------------
# install.sh: refuses to run as non-root; dry-run; stage mode
# --------------------------------------------------------------------------------------------
def test_install_requires_root() -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("running as root")
    r = sh(["scripts/install.sh"])
    assert r.returncode != 0
    assert "must run as root" in r.stderr


def test_install_help() -> None:
    r = sh(["scripts/install.sh", "--help"])
    assert r.returncode == 0
    assert "--destdir" in r.stdout


def test_install_dry_run_plan() -> None:
    r = sh(["scripts/install.sh", "--dry-run"])
    assert r.returncode == 0, r.stderr
    out = r.stderr + r.stdout
    users = set(re.findall(r"would ensure system user (\S+)", out))
    assert users == SERVICE_USERS  # exactly the five approved users, no others
    assert "systemctl mask ssh.service ssh.socket" in out
    assert "systemctl disable --now ssh.service ssh.socket" in out
    assert "nft -f /etc/family-companion/nftables.nft" in out
    assert "enable --now backend.service" in out
    assert "root:fc 0640" in out
    assert "0600" not in out
    assert "enable kiosk.service" in out
    assert "fc-decode.socket installed but not enabled" in out
    assert not re.search(r"add fc-kiosk to group input", out)  # SEC-108
    assert "add fc-kiosk to group video" in out
    assert "sysctl.d/90-family-companion.conf" in out  # SEC-111
    assert "serial-getty@ttyAMA10" in out
    assert "autologin" in out
    assert not re.search(r"usermod[^\n]*\bsudo\b", out)  # nothing adds anyone to sudo
    assert "frozen" in out.lower() or "--frozen" in out


@pytest.fixture(scope="module")
def staged(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    """Two stage-mode installs into the same DESTDIR (first run, then re-run)."""
    base = tmp_path_factory.mktemp("stage")
    dest = base / "root"
    dist = base / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    # Pre-existing state the installer must repair (maintenance-boot conditions, SEC-111).
    (dest / "etc/systemd/system/getty@tty1.service.d").mkdir(parents=True)
    (dest / "etc/systemd/system/getty@tty1.service.d/autologin.conf").write_text(
        "[Service]\nExecStart=-/sbin/agetty --autologin pi --noclear %I $TERM\n", encoding="utf-8"
    )
    (dest / "etc/sudoers.d").mkdir(parents=True)
    (dest / "etc/sudoers.d/010_pi-nopasswd").write_text(
        "pi ALL=(ALL) NOPASSWD: ALL\n", encoding="utf-8"
    )
    (dest / "boot/firmware").mkdir(parents=True)
    (dest / "boot/firmware/cmdline.txt").write_text(
        "console=serial0,115200 console=tty1 root=PARTUUID=x rootwait quiet\n", encoding="utf-8"
    )
    args = [
        "scripts/install.sh",
        "--destdir",
        posix(dest),
        "--frontend-dist",
        posix(dist),
        "--skip-ollama",
    ]
    first = sh(args)
    be = dest / "etc/family-companion/backend.env"
    snapshot = be.read_bytes() if be.exists() else b""
    voice_snapshot = (dest / "etc/family-companion/voice.env").read_bytes() if be.exists() else b""
    second = sh(args)
    return {
        "dest": dest,
        "dist": dist,
        "args": args,
        "first": first,
        "second": second,
        "backend_env_1": snapshot,
        "voice_env_1": voice_snapshot,
    }


def _env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        k, _, v = ln.partition("=")
        out[k] = v
    return out


@pytest.mark.slow
def test_stage_install_succeeds(staged: dict[str, object]) -> None:
    for key in ("first", "second"):
        r = staged[key]
        assert isinstance(r, subprocess.CompletedProcess)
        assert r.returncode == 0, r.stderr[-2000:]


@pytest.mark.slow
def test_stage_secrets_and_env_files(staged: dict[str, object]) -> None:
    dest = staged["dest"]
    assert isinstance(dest, Path)
    be = _env(dest / "etc/family-companion/backend.env")
    vo = _env(dest / "etc/family-companion/voice.env")
    assert be["FC_ENV"] == "prod"
    assert be["FC_BIND_HOST"] == "127.0.0.1"
    assert be["FC_DATA_DIR"] == "/var/lib/family-companion"
    assert be["FC_CONFIG_DIR"] == "/opt/family-companion/app/config"
    assert be["FC_HARDWARE__PROFILE"] == "pi"
    # Fernet key: 44 url-safe base64 chars = 32 bytes.
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}=", be["FC_SECRET_KEY"])
    assert len(base64.urlsafe_b64decode(be["FC_SECRET_KEY"])) == 32
    # Internal token: >= 256 bits.
    assert re.fullmatch(r"[A-Za-z0-9_-]+", be["FC_INTERNAL_TOKEN"])
    assert len(be["FC_INTERNAL_TOKEN"]) * 6 >= 256
    # voice.env: ONLY the token, equal to the backend's. Never the Fernet key.
    assert vo == {"FC_INTERNAL_TOKEN": be["FC_INTERNAL_TOKEN"]}
    assert be["FC_SECRET_KEY"] != be["FC_INTERNAL_TOKEN"]
    # Secrets are never printed by the installer.
    for key in ("first", "second"):
        r = staged[key]
        assert isinstance(r, subprocess.CompletedProcess)
        for secret in (be["FC_SECRET_KEY"], be["FC_INTERNAL_TOKEN"]):
            assert secret not in r.stdout
            assert secret not in r.stderr


@pytest.mark.slow
@pytest.mark.skipif(IS_WINDOWS, reason="NTFS has no POSIX modes; checked in CI on Linux")
def test_stage_file_modes(staged: dict[str, object]) -> None:
    dest = staged["dest"]
    assert isinstance(dest, Path)
    # SEC-101: root-owned, group-readable by the service only (the owner is root on a real install).
    assert (dest / "etc/family-companion/backend.env").stat().st_mode & 0o777 == 0o640
    assert (dest / "etc/family-companion/voice.env").stat().st_mode & 0o777 == 0o640
    assert (dest / "var/lib/family-companion").stat().st_mode & 0o777 == 0o700
    for rel in ("etc/chromium/policies/managed/fc.json", "etc/systemd/system/backend.service"):
        assert (dest / rel).stat().st_mode & 0o777 == 0o644


@pytest.mark.slow
def test_stage_is_idempotent(staged: dict[str, object]) -> None:
    dest = staged["dest"]
    assert isinstance(dest, Path)
    assert (dest / "etc/family-companion/backend.env").read_bytes() == staged["backend_env_1"]
    assert (dest / "etc/family-companion/voice.env").read_bytes() == staged["voice_env_1"]
    for line in ("FC_ENV=", "FC_BIND_HOST=", "FC_SECRET_KEY=", "FC_INTERNAL_TOKEN="):
        text = (dest / "etc/family-companion/backend.env").read_text(encoding="utf-8")
        assert len(re.findall(rf"^{line}", text, re.M)) == 1, f"duplicated {line}"


@pytest.mark.slow
def test_stage_installs_expected_files(staged: dict[str, object]) -> None:
    dest = staged["dest"]
    assert isinstance(dest, Path)
    for rel in (
        "etc/systemd/system/backend.service",
        "etc/systemd/system/voice.service",
        "etc/systemd/system/kiosk.service",
        "etc/systemd/system/fc-decode.socket",
        "etc/systemd/system/fc-decode@.service",
        "etc/systemd/system/ollama.service.d/override.conf",
        "etc/tmpfiles.d/family-companion.conf",
        "etc/systemd/logind.conf.d/family-companion.conf",
        "etc/chromium/policies/managed/fc.json",
        "etc/family-companion-kiosk/labwc/rc.xml",
        "etc/family-companion/nftables.nft",
        "opt/family-companion/app/scripts/kiosk.sh",
        "opt/family-companion/app/frontend/dist/index.html",
        "opt/family-companion/app/pyproject.toml",
    ):
        assert (dest / rel).is_file(), rel
    # Tests and dev-only files are not deployed to the device.
    assert not (dest / "opt/family-companion/app/scripts/tests").exists()
    assert not (dest / "opt/family-companion/app/backend/tests").exists()
    assert not list((dest / "opt/family-companion/app").rglob(".env*"))


@pytest.mark.slow
def test_stage_closes_local_login_paths(staged: dict[str, object]) -> None:
    dest = staged["dest"]
    assert isinstance(dest, Path)
    assert not (dest / "etc/systemd/system/getty@tty1.service.d/autologin.conf").exists()
    assert not (dest / "etc/sudoers.d/010_pi-nopasswd").exists()
    cmdline = (dest / "boot/firmware/cmdline.txt").read_text(encoding="utf-8")
    assert "serial0" not in cmdline
    assert "console=tty1" in cmdline
    assert (dest / "boot/firmware/cmdline.txt.fc-backup").is_file()
    assert "kernel.sysrq = 0" in (dest / "etc/sysctl.d/90-family-companion.conf").read_text(
        encoding="utf-8"
    )


@pytest.mark.slow
def test_stage_repairs_tampered_env(staged: dict[str, object]) -> None:
    """A re-run restores FC_ENV/bind, replaces placeholder secrets, and keeps good ones."""
    dest = staged["dest"]
    args = staged["args"]
    assert isinstance(dest, Path)
    assert isinstance(args, list)
    be_path = dest / "etc/family-companion/backend.env"
    before = _env(be_path)
    text = be_path.read_text(encoding="utf-8")
    text = text.replace("FC_ENV=prod", "FC_ENV=dev").replace(
        "FC_BIND_HOST=127.0.0.1", "FC_BIND_HOST=0.0.0.0"
    )
    text = text.replace("FC_PORT=8000", "FC_PORT=9000")
    text = re.sub(r"^FC_INTERNAL_TOKEN=.*$", "FC_INTERNAL_TOKEN=CHANGE_ME", text, flags=re.M)
    be_path.write_text(text, encoding="utf-8")
    r = sh(args)
    assert r.returncode == 0, r.stderr[-1500:]
    after = _env(be_path)
    assert after["FC_ENV"] == "prod"
    assert after["FC_BIND_HOST"] == "127.0.0.1"
    assert after["FC_PORT"] == "8000"  # review N-2: unit and kiosk.sh are fixed at 8000
    assert after["FC_SECRET_KEY"] == before["FC_SECRET_KEY"]  # never rotated
    assert after["FC_INTERNAL_TOKEN"] not in {"CHANGE_ME", before["FC_INTERNAL_TOKEN"]}
    assert _env(dest / "etc/family-companion/voice.env") == {
        "FC_INTERNAL_TOKEN": after["FC_INTERNAL_TOKEN"]
    }


def test_install_fails_without_frontend(tmp_path: Path) -> None:
    src_dist = ROOT / "frontend" / "dist"
    if src_dist.exists():
        pytest.skip("frontend/dist exists locally")
    r = sh(["scripts/install.sh", "--destdir", posix(tmp_path / "root"), "--skip-ollama"])
    assert r.returncode != 0
    assert "no built frontend" in r.stderr


def test_install_rejects_frontend_tarball_hash_mismatch(tmp_path: Path) -> None:
    tarball = tmp_path / "dist.tgz"
    tarball.write_bytes(b"not really a tarball")
    r = sh(
        [
            "scripts/install.sh",
            "--destdir",
            posix(tmp_path / "root"),
            "--frontend-dist",
            posix(tarball),
            "--frontend-sha256",
            "0" * 64,
            "--skip-ollama",
        ]
    )
    assert r.returncode != 0
    assert "SHA-256 mismatch" in r.stderr


def test_install_require_ollama_fails_while_unpinned() -> None:
    lock = read("scripts/models.lock")
    if not re.search(r"^ollama\|PENDING", lock, re.M):
        pytest.skip("Ollama is pinned")
    r = sh(["scripts/install.sh", "--dry-run", "--require-ollama"])
    assert r.returncode != 0
    assert "no verified Ollama pin" in r.stderr


# --------------------------------------------------------------------------------------------
# kiosk.sh with stub curl / chromium
# --------------------------------------------------------------------------------------------
@pytest.fixture
def stubs(tmp_path: Path) -> dict[str, Path]:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "events.log"
    state = tmp_path / "curl_calls"
    plan = tmp_path / "curl_plan"  # one HTTP code per line; the last one repeats
    (bindir / "curl").write_text(
        "#!/usr/bin/env bash\n"
        f"n=$(cat '{posix(state)}' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '{posix(state)}'\n"
        f"code=$(sed -n \"${{n}}p\" '{posix(plan)}')\n"
        f"[ -n \"$code\" ] || code=$(tail -n 1 '{posix(plan)}')\n"
        f"echo \"curl $code\" >> '{posix(log)}'\n"
        "printf '%s' \"$code\"\n",
        encoding="utf-8",
        newline="\n",
    )
    (bindir / "chromium-browser").write_text(
        f"#!/usr/bin/env bash\necho \"chromium $*\" >> '{posix(log)}'\n",
        encoding="utf-8",
        newline="\n",
    )
    for p in bindir.iterdir():
        p.chmod(0o755)
    return {"bin": bindir, "log": log, "plan": plan}


# PATH is prefixed inside bash (POSIX form), so the stub curl/chromium win on Windows too.
KIOSK_CMD = [
    "-c",
    'PATH="$FC_STUB_BIN:$PATH"; export PATH; exec bash scripts/kiosk.sh',
]


def kiosk_env(stubs: dict[str, Path], tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "FC_STUB_BIN": posix(stubs["bin"]),
        "HOME": posix(tmp_path / "home"),
        "FC_KIOSK_POLL_SECONDS": "0.2",
        **extra,
    }


def test_kiosk_waits_for_health_then_launches(stubs: dict[str, Path], tmp_path: Path) -> None:
    stubs["plan"].write_text("000\n503\n000\n200\n", encoding="utf-8")
    r = sh(KIOSK_CMD, env=kiosk_env(stubs, tmp_path), timeout=600)
    assert r.returncode == 0, r.stderr
    events = stubs["log"].read_text(encoding="utf-8").splitlines()
    assert events[:4] == ["curl 000", "curl 503", "curl 000", "curl 200"]
    chromium = [e for e in events if e.startswith("chromium")]
    assert len(chromium) == 1
    assert events.index(chromium[0]) > events.index("curl 200")  # launched only after the 200
    args = chromium[0]
    for flag in REQUIRED_CHROMIUM:
        assert flag in args
    for flag in FORBIDDEN_CHROMIUM:
        assert flag not in args
    assert args.endswith("http://127.0.0.1:8000/")
    assert f"--user-data-dir={posix(tmp_path / 'home')}/chromium-profile" in args


def test_kiosk_never_opens_unreachable_url_and_warns_periodically(
    stubs: dict[str, Path], tmp_path: Path
) -> None:
    stubs["plan"].write_text("000\n", encoding="utf-8")  # never healthy
    env = kiosk_env(stubs, tmp_path, FC_KIOSK_WARN_SECONDS="2", FC_KIOSK_POLL_SECONDS="0.5")
    errfile = tmp_path / "kiosk.stderr"
    with errfile.open("wb") as err:  # a file, not a pipe: orphaned children cannot block us
        proc = subprocess.Popen(
            [BASH, *KIOSK_CMD],
            cwd=ROOT,
            env={**os.environ, **env},
            stdout=subprocess.DEVNULL,
            stderr=err,
        )
        time.sleep(14)
        still_running = proc.poll() is None  # it must keep waiting, not exit
        proc.kill()
        proc.wait(timeout=30)
    stderr = errfile.read_text(encoding="utf-8", errors="replace")
    assert still_running, f"kiosk.sh exited instead of waiting: {stderr}"
    events = stubs["log"].read_text(encoding="utf-8").splitlines()
    assert not [e for e in events if e.startswith("chromium")]
    warnings = [ln for ln in stderr.splitlines() if "WARNING" in ln]
    assert len(warnings) >= 1, stderr
    # One line per warning interval, never a flood: at most one per ~2 s over 14 s.
    assert len(warnings) <= 8


@pytest.mark.parametrize(
    "bad",
    [
        "http://evil.test:8000/",
        "http://localhost:8000/",
        "https://127.0.0.1:8000/",
        "file:///etc/passwd",
    ],
)
def test_kiosk_refuses_non_loopback_url(stubs: dict[str, Path], tmp_path: Path, bad: str) -> None:
    stubs["plan"].write_text("200\n", encoding="utf-8")
    r = sh(KIOSK_CMD, env=kiosk_env(stubs, tmp_path, FC_KIOSK_URL=bad), timeout=60)
    assert r.returncode != 0
    assert "refusing" in r.stderr
    assert not stubs["log"].exists() or "chromium" not in stubs["log"].read_text(encoding="utf-8")


def test_kiosk_refuses_shared_profile_dir(stubs: dict[str, Path], tmp_path: Path) -> None:
    stubs["plan"].write_text("200\n", encoding="utf-8")
    r = sh(
        KIOSK_CMD,
        env=kiosk_env(stubs, tmp_path, FC_KIOSK_PROFILE_DIR="/tmp/shared-profile"),
        timeout=60,
    )
    assert r.returncode != 0
    assert "refusing" in r.stderr


# --------------------------------------------------------------------------------------------
# helpers: common.sh, with-tools.sh, run-gates.sh, backup stub
# --------------------------------------------------------------------------------------------
def test_common_secret_generators_and_placeholders() -> None:
    code = (
        ". scripts/lib/common.sh; "
        'k=$(fc_gen_fernet_key); t=$(fc_gen_token); echo "$k"; echo "$t"; '
        'for v in "" "CHANGE_ME" "CHANGE_ME_generate_a_random_value" "changeme" "<generate>" '
        '"replace_me" "abc123real" "xTODOx_exampleXXXXreplace-me_placeholder0123456="; do '
        '  if fc_is_placeholder "$v"; then echo "P:$v"; else echo "OK:$v"; fi; done'
    )
    r = sh(["-c", code])
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    key, token, rest = lines[0], lines[1], lines[2:]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}=", key)
    assert len(base64.urlsafe_b64decode(key)) == 32
    assert len(token) >= 64
    assert re.fullmatch(r"[A-Za-z0-9_-]+", token)
    # SEC-109: exact placeholder forms only; a real key containing "todo" or "example" is kept.
    assert rest == [
        "P:",
        "P:CHANGE_ME",
        "P:CHANGE_ME_generate_a_random_value",
        "P:changeme",
        "P:<generate>",
        "OK:replace_me",
        "OK:abc123real",
        "OK:xTODOx_exampleXXXXreplace-me_placeholder0123456=",
    ]


def test_env_set_keeps_order_and_replaces_in_place(tmp_path: Path) -> None:
    f = tmp_path / "x.env"
    f.write_text("# c\nA=1\nB=2\nA=3\nC=4\n", encoding="utf-8")
    r = sh(
        [
            "-c",
            f". scripts/lib/common.sh; fc_env_set '{posix(f)}' A new; fc_env_set '{posix(f)}' D 5",
        ]
    )
    assert r.returncode == 0, r.stderr
    assert f.read_text(encoding="utf-8") == "# c\nA=new\nB=2\nC=4\nD=5\n"


def test_with_tools_runs_command_and_requires_args() -> None:
    r = sh(["scripts/dev/with-tools.sh", "echo", "hello"])
    assert r.returncode == 0
    assert r.stdout.strip() == "hello"
    r2 = sh(["scripts/dev/with-tools.sh"])
    assert r2.returncode == 2


def test_with_tools_is_sourceable_under_strict_mode() -> None:
    r = sh(["-c", "set -euo pipefail; . scripts/dev/with-tools.sh; echo alive"])
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "alive"


def test_run_gates_fail_fast_and_empty_list(tmp_path: Path) -> None:
    ok = tmp_path / "ok.txt"
    ok.write_text("# comment\n\n  echo one  \necho two\n", encoding="utf-8")
    r = sh(["scripts/ci/run-gates.sh", posix(ok)])
    assert r.returncode == 0
    assert "all 2 gates passed" in r.stdout

    bad = tmp_path / "bad.txt"
    bad.write_text("echo first\nexit 7\necho never\n", encoding="utf-8")
    r = sh(["scripts/ci/run-gates.sh", posix(bad)])
    assert r.returncode == 1
    assert "never" not in r.stdout.replace("echo never", "")
    assert "GATE FAILED: exit 7" in r.stderr

    empty = tmp_path / "empty.txt"
    empty.write_text("# nothing\n", encoding="utf-8")
    assert sh(["scripts/ci/run-gates.sh", posix(empty)]).returncode == 3


def test_backup_stub_does_nothing() -> None:
    r = sh(["scripts/backup.sh"])
    assert r.returncode == 64
    assert "stub" in r.stderr


def test_bash_syntax_of_all_shell_scripts() -> None:
    for p in sorted((ROOT / "scripts").rglob("*.sh")):
        r = sh(["-n", posix(p.relative_to(ROOT))])
        assert r.returncode == 0, f"{p}: {r.stderr}"


def test_shellcheck_if_available() -> None:
    if not shutil.which("shellcheck"):
        pytest.skip("shellcheck not installed (CI runs it)")
    files = [posix(p.relative_to(ROOT)) for p in sorted((ROOT / "scripts").rglob("*.sh"))]
    r = subprocess.run(
        ["shellcheck", "-x", "--severity=style", *files],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout


# --------------------------------------------------------------------------------------------
# dev setup with stub uv/node (no network, no installs)
# --------------------------------------------------------------------------------------------
@pytest.fixture
def fake_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "scripts" / "lib", repo / "scripts" / "lib")
    shutil.copytree(ROOT / "scripts" / "dev", repo / "scripts" / "dev")
    (repo / ".env.example").write_text(
        "# example\nFC_ENV=dev\nFC_SECRET_KEY=CHANGE_ME\nFC_INTERNAL_TOKEN=\nFC_PORT=8000\n",
        encoding="utf-8",
        newline="\n",
    )
    return repo


def make_tool_stubs(tmp_path: Path) -> Path:
    b = tmp_path / "toolbin"
    b.mkdir()
    (b / "uv").write_text(
        "#!/usr/bin/env bash\n"
        'case "$1 $2" in\n'
        '  "--version "*) echo "uv 0.0-stub";;\n'
        '  "python find") echo /stub/python;;\n'
        "esac\n"
        'echo "uv $*" >> "${FC_STUB_LOG:-/dev/null}"\n',
        encoding="utf-8",
        newline="\n",
    )
    (b / "node").write_text("#!/usr/bin/env bash\necho v24.0.0\n", encoding="utf-8", newline="\n")
    (b / "npm").write_text(
        '#!/usr/bin/env bash\necho "npm $*" >> "${FC_STUB_LOG:-/dev/null}"\n',
        encoding="utf-8",
        newline="\n",
    )
    for p in b.iterdir():
        p.chmod(0o755)
    return b


def test_dev_setup_generates_env_and_is_idempotent(fake_repo: Path, tmp_path: Path) -> None:
    bindir = make_tool_stubs(tmp_path)
    log = tmp_path / "stub.log"
    env = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "FC_STUB_LOG": posix(log)}
    script = posix(fake_repo / "scripts/dev/setup.sh")
    r = sh([script], env=env, cwd=fake_repo, timeout=120)
    assert r.returncode == 0, r.stderr
    dotenv = _env(fake_repo / ".env")
    assert dotenv["FC_ENV"] == "dev"
    assert dotenv["FC_BIND_HOST"] == "127.0.0.1"
    assert dotenv["FC_HARDWARE__PROFILE"] == "mock"
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}=", dotenv["FC_SECRET_KEY"])  # placeholder replaced
    assert len(dotenv["FC_INTERNAL_TOKEN"]) >= 43  # empty value replaced
    assert "CHANGE_ME" not in (fake_repo / ".env").read_text(encoding="utf-8")
    assert dotenv["FC_PORT"] == "8000"
    # Generated secrets never appear in the script output.
    assert dotenv["FC_SECRET_KEY"] not in r.stdout + r.stderr
    first = (fake_repo / ".env").read_bytes()
    r2 = sh([script], env=env, cwd=fake_repo, timeout=120)
    assert r2.returncode == 0, r2.stderr
    assert (fake_repo / ".env").read_bytes() == first  # secrets kept on re-run
    if not IS_WINDOWS:
        assert (fake_repo / ".env").stat().st_mode & 0o777 == 0o600


def test_dev_setup_installs_only_from_lockfiles(fake_repo: Path, tmp_path: Path) -> None:
    bindir = make_tool_stubs(tmp_path)
    log = tmp_path / "stub.log"
    (fake_repo / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    (fake_repo / "frontend").mkdir()
    (fake_repo / "frontend/package-lock.json").write_text("{}", encoding="utf-8")
    env = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "FC_STUB_LOG": posix(log)}
    r = sh([posix(fake_repo / "scripts/dev/setup.sh")], env=env, cwd=fake_repo, timeout=120)
    assert r.returncode == 0, r.stderr
    calls = log.read_text(encoding="utf-8")
    assert "uv sync --frozen" in calls
    assert "npm --prefix frontend ci" in calls
    assert "npm install" not in calls


def test_dev_run_refuses_lan_bind(fake_repo: Path, tmp_path: Path) -> None:
    bindir = make_tool_stubs(tmp_path)
    (fake_repo / ".env").write_text("FC_BIND_HOST=0.0.0.0\n", encoding="utf-8", newline="\n")
    env = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"}
    r = sh(
        [posix(fake_repo / "scripts/dev/run.sh"), "--backend-only"],
        env=env,
        cwd=fake_repo,
        timeout=60,
    )
    assert r.returncode != 0
    assert "127.0.0.1" in r.stderr


@pytest.mark.skipif(not IS_WINDOWS, reason="uat.ps1 is the Windows UAT launcher")
def test_uat_prune_removes_stale_pids_and_keeps_data(tmp_path: Path) -> None:
    """A pids.json whose processes are gone (reboot) is dropped; the UAT data is untouched."""
    dev = tmp_path / "scripts" / "dev"
    dev.mkdir(parents=True)
    for name in ("uat.ps1", "_tools.ps1"):
        shutil.copy(ROOT / "scripts" / "dev" / name, dev / name)
    state = tmp_path / ".uat-data"
    (state / "data").mkdir(parents=True)
    (state / "data" / "family.db").write_text("keep me", encoding="utf-8")
    (state / "pids.json").write_text(
        '{"backend": 999991, "frontend": 999992, "backendPort": 8000,'
        ' "started": "2026-12-13T16:13:20.7185693+05:30"}',
        encoding="ascii",
    )
    r = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(dev / "uat.ps1"),
            "prune",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "stale" in r.stdout
    assert not (state / "pids.json").exists()
    assert (state / "data" / "family.db").read_text(encoding="utf-8") == "keep me"
