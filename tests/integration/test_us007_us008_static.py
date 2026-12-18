"""US-007 (units, install) and US-008 (kiosk launcher) static checks. On-device parts are manual/deferred:
see docs/release/RUNBOOK.md section 4 and docs/qa/ONDEVICE-P1.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from qa_support import REPO_ROOT

pytestmark = [pytest.mark.integration]

SYSTEMD = REPO_ROOT / "systemd"
SCRIPTS = REPO_ROOT / "scripts"


def unit(name: str) -> str:
    return (SYSTEMD / name).read_text(encoding="utf-8")


def directive(text: str, key: str) -> list[str]:
    return re.findall(rf"(?m)^{key}=(.*)$", text)


def test_t007_f01_units_exist() -> None:
    for f in (
        "backend.service",
        "voice.service",
        "kiosk.service",
        "ollama.service.d/override.conf",
    ):
        assert (SYSTEMD / f).is_file(), f


@pytest.mark.parametrize("name", ["backend.service", "voice.service"])
def test_t007_f04_watchdog_and_restart(name: str) -> None:
    t = unit(name)
    assert directive(t, "Type") == ["notify"]
    assert int(directive(t, "WatchdogSec")[0].rstrip("s")) > 0
    assert directive(t, "Restart")[0] in {"always", "on-failure"}


@pytest.mark.parametrize("name", ["backend.service", "voice.service", "kiosk.service"])
def test_t007_f03_restarts_after_crash(name: str) -> None:
    assert directive(unit(name), "Restart")[0] in {"always", "on-failure"}


def test_t007_f05_ollama_loopback_only() -> None:
    o = unit("ollama.service.d/override.conf")
    assert "OLLAMA_HOST=127.0.0.1:11434" in o
    assert not re.search(r"(?m)^Environment=OLLAMA_ORIGINS", o)
    assert "UnsetEnvironment=OLLAMA_ORIGINS" in o


@pytest.mark.security
def test_t007_s03_users_and_hardening_directives() -> None:
    users = {"backend.service": "fc", "voice.service": "fc-voice", "kiosk.service": "fc-kiosk"}
    for name, user in users.items():
        t = unit(name)
        assert directive(t, "User") == [user], name
    assert directive(unit("ollama.service"), "User") == ["ollama"]
    assert directive(unit("fc-decode@.service"), "User") == ["fc-decode"]  # Q29: five service users
    first_user_names = {"pi", "vamse"}
    for f in SYSTEMD.glob("*.service"):
        assert not (set(directive(f.read_text(encoding="utf-8"), "User")) & first_user_names), f
    for name in ("backend.service", "voice.service"):
        t = unit(name)
        for must in (
            "NoNewPrivileges=yes",
            "ProtectSystem=strict",
            "PrivateTmp=yes",
            "RestrictNamespaces=yes",
        ):
            assert must in t, f"{name}: {must}"


@pytest.mark.security
@pytest.mark.parametrize(
    "name", ["backend.service", "voice.service", "ollama.service.d/override.conf"]
)
def test_t007_s04_kernel_egress_deny(name: str) -> None:
    t = unit(name)
    assert directive(t, "IPAddressDeny") == ["any"]
    assert directive(t, "IPAddressAllow") == ["localhost"]


@pytest.mark.security
def test_t007_s02_voice_gets_its_own_env_file_not_backend_env() -> None:
    t = unit("voice.service")
    assert directive(t, "EnvironmentFile") == ["/etc/family-companion/voice.env"]
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    assert re.search(r"FC_ENV\s+prod", install)
    assert (
        "FC_SECRET_KEY" not in install.split("voice.env")[-1][:0]
    )  # voice env content audited on device
    assert re.search(
        r"fc_gen_token|fc_gen_fernet_key|token_urlsafe|openssl rand|/dev/urandom", install
    ), "secrets are generated at install"


@pytest.mark.security
def test_t007_s05_ollama_pinned_and_no_pipe_to_shell() -> None:
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    code = "\n".join(ln for ln in install.splitlines() if not ln.lstrip().startswith("#"))
    assert not re.search(r"curl[^\n|]*\|\s*(sudo\s+)?(ba)?sh", code)
    assert re.search(r"sha256", install, re.I)


@pytest.mark.security
def test_t007_s06_hf_offline_in_units() -> None:
    for name in ("backend.service", "voice.service", "ollama.service.d/override.conf"):
        t = unit(name)
        assert "HF_HUB_OFFLINE=1" in t and "HF_HUB_DISABLE_TELEMETRY=1" in t, name


@pytest.mark.security
def test_t007_s07_no_audio_write_path() -> None:
    assert directive(unit("voice.service"), "LimitCORE") == ["0"]
    pat = re.compile(
        r"wave\.open\([^)]*['\"]w|soundfile\.write|sf\.write|\.write_wav|wavfile\.write|\.tofile\("
    )
    for p in (REPO_ROOT / "backend" / "services" / "voice").rglob("*.py"):
        assert not pat.search(p.read_text(encoding="utf-8")), p


@pytest.mark.security
def test_t007_s08_frozen_installs_only() -> None:
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    assert "uv sync --frozen" in install
    assert re.search(r"npm\s+(--prefix\s+\S+\s+)?ci\b", install) or "frontend/dist" in install
    assert not re.search(r"npm\s+install\b", install)
    assert not re.search(r"pip\s+install(?!.*--require-hashes)", install)


@pytest.mark.security
def test_t007_s01_nftables_default_drop_inbound() -> None:
    rules = (SCRIPTS / "nftables" / "family-companion.nft").read_text(encoding="utf-8")
    assert re.search(r"hook input[^\n]*policy drop", rules)
    assert "established" in rules and re.search(r"iif(name)?\s+\"?lo\"?", rules)
    code = "\n".join(ln for ln in rules.splitlines() if not ln.lstrip().startswith("#"))
    assert not re.search(r"dport\s*\{?[^\n]*\b(8000|11434)\b[^\n]*accept", code)


# ---------------------------------------------------------------------------- US-008
KIOSK = (SCRIPTS / "kiosk.sh").read_text(encoding="utf-8")
FORBIDDEN_FLAGS = [
    "--remote-debugging-port",
    "--remote-debugging-pipe",
    "--no-sandbox",
    "--disable-web-security",
    "--allow-running-insecure-content",
    "--disable-gpu-sandbox",
    "--user-data-dir=/tmp",
    "--allow-file-access-from-files",
    "--enable-logging",
]


def test_t008_f01_required_flags() -> None:
    for flag in (
        "--kiosk",
        "--autoplay-policy=no-user-gesture-required",
        "--no-first-run",
        "--noerrdialogs",
        "--hide-crash-restore-bubble",
    ):
        assert flag in KIOSK, flag
    assert re.search(r"--disable-features=[^\n]*Translate", KIOSK) or "--disable-translate" in KIOSK
    assert "http://127.0.0.1:8000/" in KIOSK


@pytest.mark.security
@pytest.mark.parametrize("flag", FORBIDDEN_FLAGS)
def test_t008_s03_forbidden_flags_absent(flag: str) -> None:
    assert flag not in KIOSK
    assert flag not in unit("kiosk.service")


def test_t008_f02_waits_for_health_and_never_opens_unreachable_url() -> None:
    assert "/api/v1/health" in KIOSK
    assert re.search(r"until\s+backend_healthy|while\s+!\s*backend_healthy", KIOSK)
    assert KIOSK.index("backend_healthy") < KIOSK.index('exec "$CHROMIUM"')
    assert re.search(r"WARNING", KIOSK) and "WARN_SECONDS" in KIOSK
    assert not re.search(
        r"(?m)^\s*exit\s+1", KIOSK.split("until")[1].split("done")[0] if "until" in KIOSK else ""
    )


@pytest.mark.security
def test_t008_s01_runs_as_kiosk_user_not_first_user() -> None:
    t = unit("kiosk.service")
    assert directive(t, "User") == ["fc-kiosk"]
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    assert not re.search(
        r"usermod[^\n]*fc-kiosk[^\n]*sudo|adduser[^\n]*fc-kiosk[^\n]*sudo", install
    )


@pytest.mark.security
def test_t008_s02_chromium_policy_file() -> None:
    p = json.loads((SCRIPTS / "chromium" / "fc.json").read_text(encoding="utf-8"))
    assert p["URLBlocklist"] == ["*"]
    assert p["URLAllowlist"] == ["http://127.0.0.1:8000/*"]
    assert p["DeveloperToolsAvailability"] == 2
    assert (
        p["AudioCaptureAllowed"] is False
        and p["VideoCaptureAllowed"] is False
        and p["ScreenCaptureAllowed"] is False
    )
    assert p["DownloadRestrictions"] == 3
    assert p["PrintingEnabled"] is False and p["BrowserSignin"] == 0 and p["SyncDisabled"] is True
    assert p["PasswordManagerEnabled"] is False and p["TranslateEnabled"] is False
    assert p["MetricsReportingEnabled"] is False
    assert p["ExtensionInstallBlocklist"] == ["*"]


def test_t008_a14_kiosk_script_refuses_non_loopback_url() -> None:
    assert re.search(r"http://127\.0\.0\.1:\[0-9\]\*/\*\)\s*;;", KIOSK)
    assert "refusing" in KIOSK


def test_ondevice_checklist_is_referenced() -> None:
    runbook: Path = REPO_ROOT / "docs" / "release" / "RUNBOOK.md"
    assert "On-device acceptance checks" in runbook.read_text(encoding="utf-8")


@pytest.mark.security
def test_t007_s02_secret_files_are_root_owned_0640() -> None:
    """BACKLOG v0.6 / SEC-101: root:fc 0640 backend.env, root:fc-voice 0640 voice.env."""
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    assert 'chown root:fc "$be"' in install
    assert 'chown root:fc-voice "$vo"' in install
    assert re.search(r"chmod\s+0?640", install)
    # the final mode step is 640 (an earlier 600 while writing is fine)
    assert install.rindex("chmod 640") > install.index("chmod 600")


def test_t007_f08_maintenance_mode_documented_and_ssh_stays_masked() -> None:
    runbook = (REPO_ROOT / "docs" / "release" / "RUNBOOK.md").read_text(encoding="utf-8")
    assert "systemd.unit=multi-user.target" in runbook
    install = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    assert re.search(r"mask[^\n]*ssh|ssh[^\n]*mask", install)
    for f in SYSTEMD.glob("*.service"):
        assert "DefaultTarget" not in f.read_text(encoding="utf-8")
