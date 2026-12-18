#!/usr/bin/env bash
# Family Companion installer for Raspberry Pi OS Bookworm 64-bit (US-007, ADR-018, ADR-025).
#
#   sudo bash scripts/install.sh [options]        # run at the device, from a checkout of the repo
#
# Options
#   --frontend-dist PATH    built frontend (directory, or .tar.gz with --frontend-sha256). Default: frontend/dist
#   --frontend-sha256 HEX   SHA-256 of the tarball given to --frontend-dist
#   --extras "pi"           uv extras to install (default: pi). Later phases add voice tts vision
#   --hardware-profile P    written to backend.env as FC_HARDWARE__PROFILE (default: pi)
#   --require-ollama        fail if Ollama cannot be installed (default: warn and continue)
#   --skip-ollama           do not install Ollama
#   --enable-decode         enable fc-decode.socket (from P2, when the worker exists)
#   --skip-apt --skip-python --skip-migrate   skip those steps (re-runs, debugging)
#   --dry-run               print what would happen; change nothing
#   --destdir DIR           STAGE mode (tests/CI): write files under DIR, skip every system action
#                           (users, apt, systemctl, nft, ssh, uv, ollama download, chown)
#
# Idempotent: safe to re-run. Secrets are generated once and kept; SSH is (re-)disabled on every run;
# nothing is ever piped from the network into a shell. Needs the network only for apt, PyPI
# (hash-pinned, frozen) and the pinned Ollama release.
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/common.sh
. "$SCRIPT_DIR/lib/common.sh"
export FC_LOG_TAG=install.sh
SRC="$(cd "$SCRIPT_DIR/.." && pwd)"

# ---- layout (fixed: the unit files hard-code these paths) ----------------------------------
OPT=/opt/family-companion
APP="$OPT/app"
VENV="$OPT/venv"
TOOLS="$OPT/tools"
MODELS="$OPT/models"
ETC=/etc/family-companion
ETC_KIOSK=/etc/family-companion-kiosk
DATA=/var/lib/family-companion
KIOSK_HOME=/var/lib/fc-kiosk
OLLAMA_HOME=/var/lib/ollama
SERVICE_USERS="fc fc-voice fc-kiosk fc-decode ollama"
NOLOGIN=/usr/sbin/nologin

# ---- options -------------------------------------------------------------------------------
MODE=real # real | stage | dry
DESTDIR=""
FRONTEND_DIST=""
FRONTEND_SHA=""
EXTRAS="pi"
HW_PROFILE="pi"
OLLAMA_MODE=auto # auto | require | skip
ENABLE_DECODE=0
SKIP_APT=0
SKIP_PYTHON=0
SKIP_MIGRATE=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --frontend-dist) FRONTEND_DIST="${2:?}"; shift 2 ;;
    --frontend-sha256) FRONTEND_SHA="${2:?}"; shift 2 ;;
    --extras) EXTRAS="${2-}"; shift 2 ;;
    --hardware-profile) HW_PROFILE="${2:?}"; shift 2 ;;
    --require-ollama) OLLAMA_MODE=require; shift ;;
    --skip-ollama) OLLAMA_MODE=skip; shift ;;
    --enable-decode) ENABLE_DECODE=1; shift ;;
    --skip-apt) SKIP_APT=1; shift ;;
    --skip-python) SKIP_PYTHON=1; shift ;;
    --skip-migrate) SKIP_MIGRATE=1; shift ;;
    --dry-run) MODE=dry; shift ;;
    --destdir) DESTDIR="${2:?}"; DESTDIR="${DESTDIR%/}"; [ "$MODE" = dry ] || MODE=stage; shift 2 ;;
    -h | --help) sed -n '2,24p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) fc_die "unknown option: $1 (see --help)" ;;
  esac
done
case "$HW_PROFILE" in pi | mock) ;; *) fc_die "--hardware-profile must be pi or mock" ;; esac

# ---- primitives ----------------------------------------------------------------------------
# Run a system-changing command (real mode) or just report it.
sys() {
  if [ "$MODE" = real ]; then
    fc_info "+ $*"
    "$@"
  else
    fc_info "[$MODE] would run: $*"
  fi
}
# Same, but tolerate failure (units that may not exist).
sys_try() {
  if [ "$MODE" = real ]; then
    fc_info "+ $* (failure tolerated)"
    "$@" || fc_warn "ignored failure: $*"
  else
    fc_info "[$MODE] would run: $*"
  fi
}
step() { fc_info "== $*"; }

# put SRC DEST MODE [OWNER:GROUP]  - install a file (creates parent dirs; one process spawn)
put() {
  local src="$1" dest="$2" mode="$3" owner="${4-}"
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would install $src -> $dest ($mode ${owner:-})"
    return 0
  fi
  install -D -m "$mode" "$src" "$DESTDIR$dest"
  if [ "$MODE" = real ] && [ -n "$owner" ]; then chown "$owner" "$dest"; fi
}
# mkd PATH MODE [OWNER:GROUP]  - ensure a directory with mode/owner
mkd() {
  local path="$1" mode="$2" owner="${3-}"
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would create dir $path ($mode ${owner:-})"
    return 0
  fi
  if [ "$MODE" = real ] && [ -n "$owner" ]; then
    install -d -m "$mode" -o "${owner%%:*}" -g "${owner##*:}" "$path"
  else
    mkdir -p "$DESTDIR$path"
    chmod "$mode" "$DESTDIR$path" 2>/dev/null || true # NTFS (Git Bash test runs) cannot always do this
  fi
}

# ---- preflight -----------------------------------------------------------------------------
preflight() {
  step "preflight (mode: $MODE)"
  [ -f "$SRC/systemd/backend.service" ] || fc_die "run this from a full checkout (systemd/ not found next to scripts/)"
  if [ "$MODE" = real ]; then
    [ "$(id -u)" -eq 0 ] || fc_die "must run as root: sudo bash scripts/install.sh"
    # shellcheck disable=SC1091
    . /etc/os-release
    local arch
    arch="$(dpkg --print-architecture 2>/dev/null || uname -m)"
    if [ "${VERSION_CODENAME:-}" != bookworm ] || { [ "$arch" != arm64 ] && [ "$arch" != aarch64 ]; }; then
      if [ "${FC_INSTALL_SKIP_OS_CHECK:-0}" = 1 ]; then
        fc_warn "unsupported OS (${PRETTY_NAME:-?}, $arch); continuing because FC_INSTALL_SKIP_OS_CHECK=1"
      else
        fc_die "supported target: Raspberry Pi OS Bookworm 64-bit (found ${PRETTY_NAME:-unknown}, $arch). Set FC_INSTALL_SKIP_OS_CHECK=1 to override at your own risk."
      fi
    fi
    command -v systemctl >/dev/null || fc_die "systemd required"
    # This installer removes the first user's passwordless sudo; refuse to lock the owner out.
    local first
    first="$(getent passwd 1000 | cut -d: -f1 || true)"
    if [ -n "$first" ] && [ "$(passwd -S "$first" 2>/dev/null | awk '{print $2}')" != P ]; then
      fc_die "user '$first' has no usable password. Set a strong one first ('passwd'), keep it offline, then re-run."
    fi
  fi
}

# ---- 1. packages (signed apt repos only) ---------------------------------------------------
install_packages() {
  [ "$SKIP_APT" -eq 0 ] || { fc_info "skipping apt (--skip-apt)"; return 0; }
  step "apt packages"
  local chromium=chromium-browser
  if [ "$MODE" = real ] && ! apt-cache show chromium-browser >/dev/null 2>&1; then chromium=chromium; fi
  sys env DEBIAN_FRONTEND=noninteractive apt-get update
  sys env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl nftables python3 python3-venv labwc "$chromium" zstd
}

# ---- 2. service users (exactly five; Q29, ADR-018) -----------------------------------------
ensure_user() { # ensure_user NAME HOME
  local name="$1" home="$2"
  if [ "$MODE" != real ]; then
    fc_info "[$MODE] would ensure system user $name (home $home, shell $NOLOGIN, no password)"
    return 0
  fi
  if id -u "$name" >/dev/null 2>&1; then
    fc_info "user $name exists"
    usermod --shell "$NOLOGIN" "$name"
  else
    sys useradd --system --user-group --home-dir "$home" --no-create-home --shell "$NOLOGIN" "$name"
  fi
}
add_groups() { # add_groups USER g1 g2 ... (only groups that exist on this OS)
  local user="$1" g
  shift
  for g in "$@"; do
    if [ "$MODE" != real ]; then
      fc_info "[$MODE] would add $user to group $g if it exists"
    elif getent group "$g" >/dev/null; then
      sys usermod -aG "$g" "$user"
    else
      fc_warn "group $g does not exist here; $user not added"
    fi
  done
}
create_users() {
  step "service users"
  ensure_user fc "$DATA"
  ensure_user fc-voice /nonexistent
  ensure_user fc-kiosk "$KIOSK_HOME"
  ensure_user fc-decode /nonexistent
  ensure_user ollama "$OLLAMA_HOME"
  add_groups fc gpio audio video i2c
  add_groups fc-voice audio
  add_groups fc-kiosk video render # no `input`: logind ACLs give the kiosk seat its devices (SEC-108)
  # fc-decode and ollama: no supplementary groups, by design.
}
verify_users() {
  [ "$MODE" = real ] || return 0
  local u g
  for u in $SERVICE_USERS; do
    for g in $(id -nG "$u"); do
      case "$g" in sudo | adm | root | wheel) fc_die "service user $u is in privileged group $g" ;; esac
    done
    [ "$(getent passwd "$u" | cut -d: -f7)" = "$NOLOGIN" ] || fc_die "service user $u has a login shell"
    [ "$(id -u "$u")" -lt 1000 ] || fc_die "service user $u is not a system user"
  done
}

# ---- 3. directories ------------------------------------------------------------------------
create_dirs() {
  step "directories"
  mkd "$OPT" 0755 root:root
  mkd "$MODELS" 0755 root:root
  mkd "$ETC" 0755 root:root
  mkd "$ETC_KIOSK" 0755 root:root
  mkd "$DATA" 0700 fc:fc
  mkd "$KIOSK_HOME" 0700 fc-kiosk:fc-kiosk
  mkd "$OLLAMA_HOME" 0700 ollama:ollama
}

# ---- 4. application tree -------------------------------------------------------------------
deploy_app() {
  step "application files -> $APP"
  local items="" i
  for i in backend config scripts systemd pyproject.toml uv.lock .python-version; do
    [ -e "$SRC/$i" ] && items="$items $i"
  done
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would copy:$items and frontend/dist into $APP"
    return 0
  fi
  [ -e "$SRC/pyproject.toml" ] && [ -e "$SRC/uv.lock" ] || fc_warn "pyproject.toml/uv.lock missing in the checkout (scaffold not complete?)"

  local app="$DESTDIR$APP" same=0
  [ "$SRC" -ef "$app" ] && same=1
  if [ "$same" -eq 0 ]; then
    mkdir -p "$app"
    # shellcheck disable=SC2086
    (cd "$app" && rm -rf $items)
    # shellcheck disable=SC2086  # $items is a word list of fixed names
    (cd "$SRC" && tar -cf - --exclude='__pycache__' --exclude='*.pyc' --exclude='backend/tests' \
      --exclude='scripts/tests' --exclude='.pytest_cache' $items) | tar -C "$app" -xf - --no-same-owner
  fi

  # Frontend: a prebuilt bundle only; no Node/npm on the device (ADR-016 decision, see README).
  local dist_src=""
  if [ -n "$FRONTEND_DIST" ]; then
    if [ -d "$FRONTEND_DIST" ]; then
      dist_src="$FRONTEND_DIST"
    elif [ -f "$FRONTEND_DIST" ]; then
      [ -n "$FRONTEND_SHA" ] || fc_die "--frontend-dist <tarball> requires --frontend-sha256 (SHA-256 from the release notes)"
      local got
      got="$(sha256sum "$FRONTEND_DIST" | cut -d' ' -f1)"
      [ "$got" = "$FRONTEND_SHA" ] || fc_die "frontend tarball SHA-256 mismatch (expected $FRONTEND_SHA, got $got)"
      dist_src="$(mktemp -d)"
      tar -xf "$FRONTEND_DIST" -C "$dist_src" --no-same-owner
      [ -f "$dist_src/index.html" ] || { [ -d "$dist_src/dist" ] && dist_src="$dist_src/dist"; }
    else
      fc_die "--frontend-dist '$FRONTEND_DIST' not found"
    fi
  elif [ -d "$SRC/frontend/dist" ]; then
    dist_src="$SRC/frontend/dist"
  fi
  [ -n "$dist_src" ] && [ -f "$dist_src/index.html" ] ||
    fc_die "no built frontend. Build it on your PC (npm --prefix frontend ci && npm --prefix frontend run build) and pass --frontend-dist <dir> or place it at frontend/dist."
  if ! [ "$dist_src" -ef "$app/frontend/dist" ]; then
    rm -rf "$app/frontend/dist"
    mkdir -p "$app/frontend/dist"
    cp -R "$dist_src"/. "$app/frontend/dist/"
  fi

  if [ "$MODE" = real ]; then
    chown -R root:root "$APP"
    chmod -R go-w,a+rX "$APP"
    chmod 0755 "$APP/scripts/kiosk.sh" "$APP/scripts/install.sh" 2>/dev/null || true
  fi
}

# ---- 5. Python environment (frozen, hash-checked) ------------------------------------------
build_python_env() {
  [ "$SKIP_PYTHON" -eq 0 ] || { fc_info "skipping python env (--skip-python)"; return 0; }
  step "python environment (uv sync --frozen)"
  if [ "$MODE" != real ]; then
    fc_info "[$MODE] would: python3 -m venv $TOOLS; pip install --require-hashes -r scripts/requirements-uv.txt; uv sync --frozen --no-dev $(for e in $EXTRAS; do printf -- '--extra %s ' "$e"; done) into $VENV; compileall"
    return 0
  fi
  [ -f "$APP/pyproject.toml" ] && [ -f "$APP/uv.lock" ] || fc_die "pyproject.toml and uv.lock are required (frozen installs only, SEC-32)"
  [ -x "$TOOLS/bin/pip" ] || python3 -m venv "$TOOLS"
  "$TOOLS/bin/pip" install --quiet --disable-pip-version-check --require-hashes --no-deps -r "$APP/scripts/requirements-uv.txt"
  local args=() e
  for e in $EXTRAS; do args+=(--extra "$e"); done
  (
    cd "$APP"
    UV_PROJECT_ENVIRONMENT="$VENV" UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never \
      UV_CACHE_DIR=/var/cache/family-companion-uv "$TOOLS/bin/uv" sync --frozen --no-dev "${args[@]}"
  )
  "$VENV/bin/python" -m compileall -q "$APP/backend" || true
  chmod -R go-w,a+rX "$VENV" "$TOOLS"
}

# ---- 6. env files and secrets (SEC-06, SEC-23) ---------------------------------------------
write_env_files() {
  step "secrets and env files (values are never printed)"
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would create/refresh $ETC/backend.env (root:fc 0640) and $ETC/voice.env (root:fc-voice 0640); secrets generated once"
    return 0
  fi
  local be="$DESTDIR$ETC/backend.env" vo="$DESTDIR$ETC/voice.env"
  mkdir -p "$DESTDIR$ETC"
  (
    umask 077
    [ -f "$be" ] || : >"$be"
    chmod 600 "$be"
    # Fixed by the installer on every run (SEC-04, US-007): production, loopback bind.
    fc_env_set "$be" FC_ENV prod
    fc_env_set "$be" FC_BIND_HOST 127.0.0.1
    # Defaults, only when absent (FC_PORT is forced above).
    # Fixed: the unit's ExecStart and kiosk.sh both use 8000 (another value would break every request).
    fc_env_set "$be" FC_PORT 8000
    fc_env_read "$be" FC_DATA_DIR; [ -n "$FC_VAL" ] || fc_env_set "$be" FC_DATA_DIR "$DATA"
    fc_env_read "$be" FC_OLLAMA_URL; [ -n "$FC_VAL" ] || fc_env_set "$be" FC_OLLAMA_URL http://127.0.0.1:11434
    fc_env_read "$be" FC_CONFIG_DIR; [ -n "$FC_VAL" ] || fc_env_set "$be" FC_CONFIG_DIR "$APP/config"
    fc_env_read "$be" FC_LOG_LEVEL; [ -n "$FC_VAL" ] || fc_env_set "$be" FC_LOG_LEVEL INFO
    fc_env_read "$be" FC_HARDWARE__PROFILE; [ -n "$FC_VAL" ] || fc_env_set "$be" FC_HARDWARE__PROFILE "$HW_PROFILE"
    # Secrets: generated once, never rotated by a re-run (rotation would orphan encrypted data).
    fc_env_read "$be" FC_SECRET_KEY
    if fc_is_placeholder "$FC_VAL"; then
      fc_env_set "$be" FC_SECRET_KEY "$(fc_gen_fernet_key)"
      fc_info "generated FC_SECRET_KEY"
    fi
    fc_env_read "$be" FC_INTERNAL_TOKEN
    if fc_is_placeholder "$FC_VAL" || [ "${#FC_VAL}" -lt 43 ]; then
      fc_env_set "$be" FC_INTERNAL_TOKEN "$(fc_gen_token)"
      fc_info "generated FC_INTERNAL_TOKEN"
      fc_env_read "$be" FC_INTERNAL_TOKEN
    fi
    # voice.env: ONLY the internal token (never FC_SECRET_KEY), always synced from backend.env.
    printf 'FC_INTERNAL_TOKEN=%s\n' "$FC_VAL" >"$vo.new"
    chmod 600 "$vo.new"
    mv -f "$vo.new" "$vo"
  )
  # SEC-101: root owns the files, the service only reads them (group, mode 0640). A compromised
  # service therefore cannot rewrite its own configuration. systemd reads EnvironmentFile as root.
  chmod 640 "$be" "$vo" 2>/dev/null || true
  if [ "$MODE" = real ]; then
    chown root:fc "$be"
    chown root:fc-voice "$vo"
  fi
}

# ---- 7. configuration files: units, policy, labwc, firewall, logind ------------------------
install_configs() {
  step "systemd units, Chromium policy, labwc config, firewall ruleset"
  local f
  for f in backend.service voice.service kiosk.service fc-decode.socket fc-decode@.service; do
    put "$SRC/systemd/$f" "/etc/systemd/system/$f" 0644
  done
  put "$SRC/systemd/ollama.service.d/override.conf" /etc/systemd/system/ollama.service.d/override.conf 0644
  put "$SRC/systemd/tmpfiles.d/family-companion.conf" /etc/tmpfiles.d/family-companion.conf 0644

  # Chromium managed policy (ADR-019): root-owned, 0644. Both paths: Pi OS ships either name.
  put "$SRC/scripts/chromium/fc.json" /etc/chromium/policies/managed/fc.json 0644 root:root
  put "$SRC/scripts/chromium/fc.json" /etc/chromium-browser/policies/managed/fc.json 0644 root:root

  put "$SRC/scripts/labwc/rc.xml" "$ETC_KIOSK/labwc/rc.xml" 0644 root:root
  put "$SRC/scripts/labwc/menu.xml" "$ETC_KIOSK/labwc/menu.xml" 0644 root:root

  put "$SRC/scripts/nftables/family-companion.nft" "$ETC/nftables.nft" 0644 root:root

  # No auto-spawned gettys on other VTs, so Ctrl+Alt+Fn never lands on a login prompt (ADR-019).
  put "$SRC/systemd/logind.conf.d/family-companion.conf" /etc/systemd/logind.conf.d/family-companion.conf 0644
}

# ---- 8. Ollama from a pinned release (no curl | sh) ----------------------------------------
install_ollama() {
  [ "$OLLAMA_MODE" != skip ] || { fc_info "skipping Ollama (--skip-ollama)"; return 0; }
  step "ollama (pinned release, SHA-256 verified)"
  local line ver url sha
  line="$(grep -E '^ollama\|' "$SRC/scripts/models.lock" | tail -n 1 || true)"
  IFS='|' read -r _ ver url sha <<<"$line"
  if ! printf '%s' "${sha:-}" | grep -qE '^[0-9a-f]{64}$' || [ "${url:-}" = PENDING ]; then
    if [ "$OLLAMA_MODE" = require ]; then fc_die "scripts/models.lock has no verified Ollama pin and --require-ollama was given"; fi
    fc_warn "Ollama is not pinned in scripts/models.lock; skipping. The backend runs without it; the LLM path returns the local fallback message."
    return 0
  fi
  case "$url" in https://*) ;; *) fc_die "models.lock URL must be https" ;; esac
  if [ "$MODE" != real ]; then
    fc_info "[$MODE] would download $url, verify sha256 $sha, extract to $OPT/ollama/$ver, link /usr/local/bin/ollama, install ollama.service"
    put "$SRC/systemd/ollama.service" /etc/systemd/system/ollama.service 0644
    return 0
  fi
  local target="$OPT/ollama/$ver"
  if [ ! -x "$target/bin/ollama" ]; then
    local tmp
    tmp="$(mktemp -d)"
    curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 -o "$tmp/pkg" "$url"
    echo "$sha  $tmp/pkg" | sha256sum -c - >/dev/null || fc_die "Ollama SHA-256 mismatch: refusing to install"
    mkdir -p "$target"
    tar -xaf "$tmp/pkg" -C "$target" --no-same-owner
    rm -rf "$tmp"
  fi
  [ -x "$target/bin/ollama" ] || fc_die "unexpected Ollama archive layout (no bin/ollama in $target)"
  ln -sfn "$target/bin/ollama" /usr/local/bin/ollama
  put "$SRC/systemd/ollama.service" /etc/systemd/system/ollama.service 0644
  OLLAMA_INSTALLED=1
}
OLLAMA_INSTALLED=0

# ---- 9. database migration (as fc, with its own env) ---------------------------------------
migrate_db() {
  [ "$SKIP_MIGRATE" -eq 0 ] || { fc_info "skipping migration (--skip-migrate)"; return 0; }
  step "database migration"
  if [ "$MODE" != real ]; then
    fc_info "[$MODE] would run as fc: python -m alembic -c backend/db/alembic.ini upgrade head"
    return 0
  fi
  [ -f "$APP/backend/db/alembic.ini" ] || fc_die "backend/db/alembic.ini missing (scaffold incomplete); use --skip-migrate to bypass"
  runuser -u fc -- bash -c "set -a; . '$ETC/backend.env'; set +a; cd '$APP' && PYTHONDONTWRITEBYTECODE=1 exec '$VENV/bin/python' -m alembic -c backend/db/alembic.ini upgrade head"
}

# ---- 10. hardening of the host: SSH off, firewall on, no desktop session, no mDNS ----------
harden_host() {
  step "host hardening (SSH disabled, nftables default-drop, no desktop login, no mDNS)"
  # SSH: disabled and MASKED so a later `systemctl enable ssh` or a boot-partition `ssh` flag file cannot
  # turn it on by accident (Q24).
  sys_try systemctl disable --now ssh.service ssh.socket
  sys_try systemctl mask ssh.service ssh.socket
  if [ "$MODE" = real ]; then
    rm -f /boot/firmware/ssh /boot/firmware/ssh.txt /boot/ssh /boot/ssh.txt
  else
    fc_info "[$MODE] would remove the /boot/firmware/ssh enable-flag files"
  fi

  # Firewall: validate, include from /etc/nftables.conf (once), enable at boot, load now.
  if [ "$MODE" = real ]; then
    nft -c -f "$ETC/nftables.nft"
    touch /etc/nftables.conf
    grep -qF "include \"$ETC/nftables.nft\"" /etc/nftables.conf ||
      printf '\ninclude "%s/nftables.nft"\n' "$ETC" >>/etc/nftables.conf
  else
    fc_info "[$MODE] would validate with nft -c and add the include line to /etc/nftables.conf once"
  fi
  sys systemctl enable nftables.service
  sys nft -f "$ETC/nftables.nft"

  # No desktop session as the Pi OS first user; no mDNS advertisement in P1 (SEC-05).
  # `disable` without --now: do not kill the session this installer may be running in.
  sys_try systemctl disable lightdm.service
  sys_try systemctl disable --now avahi-daemon.service avahi-daemon.socket
  sys_try systemctl set-default graphical.target

  close_local_login_paths
}

# Physical-access hardening (SEC-111, maintenance-boot conditions of the security review).
close_local_login_paths() {
  # Magic SysRq off: a USB keyboard must not be able to reboot or remount the device.
  put "$SRC/systemd/sysctl.d/90-family-companion.conf" /etc/sysctl.d/90-family-companion.conf 0644
  sys_try sysctl -w kernel.sysrq=0

  # No serial console login, no console= on the serial port (backup kept once).
  sys_try systemctl mask serial-getty@ttyS0.service serial-getty@ttyAMA0.service serial-getty@ttyAMA10.service
  local cmdline="$DESTDIR/boot/firmware/cmdline.txt"
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would remove console=serial0/ttyAMA*/ttyS* from /boot/firmware/cmdline.txt (backup kept)"
  elif [ -f "$cmdline" ]; then
    [ -f "$cmdline.fc-backup" ] || cp "$cmdline" "$cmdline.fc-backup"
    sed -i -E 's/[[:space:]]*console=(serial0|ttyAMA[0-9]*|ttyS[0-9]*)(,[0-9a-z]+)?//g' "$cmdline"
  fi

  # tty1 must never auto-login (maintenance boot would otherwise hand out a shell without a password).
  if [ "$MODE" = dry ]; then
    fc_info "[dry] would remove tty1 autologin drop-ins and links, and passwordless sudo files /etc/sudoers.d/010_*-nopasswd"
    return 0
  fi
  local f
  for f in "$DESTDIR"/etc/systemd/system/getty@tty1.service.d/*.conf; do
    if [ -f "$f" ] && grep -qi autologin "$f"; then
      rm -f "$f"
      fc_info "removed tty1 autologin drop-in $f"
    fi
  done
  rm -f "$DESTDIR"/etc/systemd/system/autologin@.service "$DESTDIR"/etc/systemd/system/getty.target.wants/autologin@*
  # The Pi OS first user's passwordless sudo: sudo must ask for the (offline) password.
  for f in "$DESTDIR"/etc/sudoers.d/010_*-nopasswd; do
    if [ -f "$f" ]; then
      rm -f "$f"
      fc_info "removed passwordless sudo file $f"
    fi
  done
}

# ---- 11. enable services -------------------------------------------------------------------
enable_services() {
  step "services"
  sys systemctl daemon-reload
  sys_try systemd-tmpfiles --create /etc/tmpfiles.d/family-companion.conf
  [ "$OLLAMA_INSTALLED" -eq 0 ] || sys systemctl enable --now ollama.service
  sys systemctl enable --now backend.service
  sys systemctl enable --now voice.service
  # A re-run after an upgrade must pick up new code and unit changes.
  sys systemctl try-restart backend.service voice.service
  # The kiosk takes over tty1: enabled for the next boot, not started inside this session.
  sys systemctl enable kiosk.service
  if [ "$ENABLE_DECODE" -eq 1 ]; then sys systemctl enable --now fc-decode.socket; else fc_info "fc-decode.socket installed but not enabled (P2; use --enable-decode)"; fi
}

# ---- 12. post-install verification ---------------------------------------------------------
verify_install() {
  step "verification"
  if [ "$MODE" != real ]; then
    fc_info "[$MODE] skipping on-device verification"
    return 0
  fi
  verify_users
  if grep -rqi autologin /etc/systemd/system/getty@tty1.service.d/ 2>/dev/null; then fc_die "tty1 autologin is still configured"; fi
  if compgen -G "/etc/sudoers.d/010_*-nopasswd" >/dev/null; then fc_die "passwordless sudo file still present"; fi
  [ "$(cat /proc/sys/kernel/sysrq 2>/dev/null || echo 0)" = 0 ] || fc_die "kernel.sysrq is not 0"
  if grep -qE 'console=(serial0|ttyAMA|ttyS)' /boot/firmware/cmdline.txt 2>/dev/null; then fc_die "serial console still on the kernel command line"; fi
  if grep -q 'systemd.unit=' /proc/cmdline 2>/dev/null; then
    fc_warn "WARNING: systemd.unit= is on the kernel command line: the device is in MAINTENANCE boot (no kiosk, tty1 login). Remove it from cmdline.txt and reboot when done."
  fi
  if command -v ss >/dev/null 2>&1; then
    if ss -tlnH 2>/dev/null | awk '{print $4}' | grep -qE '(^|:)22$'; then fc_die "something listens on port 22 (SSH must stay disabled)"; fi
  fi
  nft list table inet fc_filter | grep -q 'policy drop' || fc_die "nftables default-drop table not loaded"
  local i
  for i in $(seq 1 30); do
    if curl -fsS -o /dev/null --max-time 2 http://127.0.0.1:8000/api/v1/health; then
      fc_info "backend health: 200"
      break
    fi
    [ "$i" -lt 30 ] || fc_warn "backend did not answer health within 30 s: check 'journalctl -u backend.service -n 50'"
    sleep 1
  done
  fc_info "listening sockets (expect 8000 and 11434 on 127.0.0.1 only):"
  ss -tlnp 2>/dev/null | sed -n '1,20p' >&2 || true
}

main() {
  preflight
  install_packages
  create_users
  create_dirs
  deploy_app
  build_python_env
  write_env_files
  install_configs
  install_ollama
  migrate_db
  harden_host
  enable_services
  verify_install
  step "done. Reboot to start the kiosk on tty1:  sudo reboot"
}
main
