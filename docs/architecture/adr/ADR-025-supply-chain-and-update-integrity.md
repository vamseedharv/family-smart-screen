# ADR-025: Supply chain: locked dependencies, dependency and secret scanning, pinned models, signed updates
Date: 2026-12-10 · Status: Proposed (pending Gate 1; OS auto-updates pending human decision H-SEC-7) · Deciders: solution-architect, security-reviewer, devops-engineer
Threat model: DF-14, AC-19, §5.11 · Controls: SEC-32 (P1-B), SEC-33 (Gate-P11; install.sh no-`curl | bash` rule in P1), SEC-31 (model pinning, with ADR-018), SEC-40 (CI scans)

## Context
`update.sh <tag>` checked out an unsigned git tag, so a compromised GitHub account or a moved tag would ship code that runs as `fc` and restarts services as root. The Ollama installer is commonly run as `curl | sh`. Model files were downloaded unverified. Python and npm dependencies are locked (ADR-016) but not audited.

## Options considered
1. **Trust GitHub tags and lockfiles.** No protection against a compromised account or a moved tag.
2. **Signed tags (`git verify-tag`) or a signed release manifest (minisign/cosign) checked against a key pinned on the device; hashed lockfiles; CI audits; pinned model digests.**

## Decision
Option 2.

**Dependencies (SEC-32, P1-B)**
- Lockfiles with hashes: `uv.lock` and `frontend/package-lock.json` (and `tests/e2e/package-lock.json`). Installs use `uv sync --frozen` and `npm ci` only.
- CI (devops) runs `pip-audit` (against the exported locked requirements) and `npm audit --omit=dev --audit-level=high`, failing on High or above; Dependabot or Renovate is enabled.
- The forbidden-dependency check stays in the backend suite (no `yt-dlp`, no cloud SDKs before approval).

**Models and binaries (SEC-31, SEC-30, with ADR-018)**
- A `models.lock` manifest (name, version/tag, URL, SHA-256) is read by `install.sh`; a mismatch aborts install.
- Ollama comes from a pinned release with SHA-256 verification. `install.sh` and `update.sh` never run `curl | sh` or `curl | bash` (**P1-B rule**, checked in CI by grepping `scripts/`).

**Updates (SEC-33, Gate-P11)**
- `update.sh` installs only a **signed** tag (`git verify-tag` against a maintainer key pinned in `/etc/family-companion/release-keys/`) or a release artefact whose SHA-256 matches a signed manifest (minisign or cosign). Unsigned or mismatched → abort before touching the install.
- Files are updated as `fc`; root is used only for `systemctl restart` of the four units through one narrow sudoers rule.
- Backup before, health check after, automatic rollback on failure (US-090).
- Never unattended: a human runs it.

**OS updates — pending human decision H-SEC-7.** Recommended: `unattended-upgrades` for Debian and Raspberry Pi security updates, including Chromium, never restarting services within 15 minutes of a reminder (ADR-018, PRD v0.4 assumption). Alternative kept viable: manual updates with an admin notice.

**Proposed CI scans (devops-engineer owns `.github/`; proposals only)**
| Scan | Tool | Fails on |
|---|---|---|
| Secrets | `gitleaks detect` (full history on PRs, `--redact`) | any finding not in `.gitleaks.toml` allow-list |
| SAST | `semgrep` with `p/python`, `p/fastapi`, `p/typescript`, `p/react`, `p/secrets` | ERROR severity |
| Python deps | `pip-audit` | High+ |
| npm deps | `npm audit --omit=dev --audit-level=high` (frontend and e2e) | High+ |
| Forbidden deps | backend test (lockfile check) | `yt-dlp`, cloud SDKs before approval |
| Kiosk flags | grep `scripts/kiosk.sh`, `systemd/kiosk.service` (ADR-019) | any forbidden flag |
| Installer | grep `scripts/*.sh` for `curl ... \| (sh\|bash)` | any match |
| Unit files | `systemd-analyze verify systemd/*.service` | errors |

## Consequences
- A compromised GitHub account alone cannot push code to devices; the signing key is also needed. The maintainer must keep that key offline and rotate it through a documented procedure.
- Releases need a signing step (devops, `/release`).
- Audit noise from transitive advisories is handled with a reviewed, dated ignore list.

## Verification
CI scans green; `update.sh` with an unsigned tag aborts (Gate-P11 test); `install.sh` aborts on a model hash mismatch.
