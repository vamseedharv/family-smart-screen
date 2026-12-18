<#
One-command local dev setup for Windows (PowerShell 5.1+ or 7). Linux/macOS/Git Bash twin: setup.sh.

  powershell -ExecutionPolicy Bypass -File scripts\dev\setup.ps1 [-SkipPython] [-SkipFrontend]

Checks Python >= 3.11, uv and Node >= 20, installs locked dependencies (uv sync --frozen, npm ci)
and creates a gitignored .env from .env.example with generated dev secrets. Never downloads models.
#>
param([switch]$SkipPython, [switch]$SkipFrontend)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_tools.ps1')
Add-ToolsToPath
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $Root

function Info([string]$m) { Write-Host "[INFO] $m" }
function Warn([string]$m) { Write-Host "[WARNING] $m" -ForegroundColor Yellow }
function Fail([string]$m) { Write-Host "[ERROR] $m" -ForegroundColor Red; exit 1 }
function Run([scriptblock]$b) { & $b; if ($LASTEXITCODE -ne 0) { Fail "command failed (exit $LASTEXITCODE): $b" } }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Fail 'uv not found. Install: winget install astral-sh.uv   then re-run.'
}
Info ("uv: " + (& uv --version))

$env:UV_PYTHON_DOWNLOADS = 'never'
$py = & uv python find '>=3.11' 2>$null
if ($LASTEXITCODE -ne 0 -or -not $py) {
    Fail "Python >= 3.11 not found. Install: winget install Python.Python.3.13  (or 'uv python install 3.12')."
}
Remove-Item Env:UV_PYTHON_DOWNLOADS
Info "python: $py"

if (-not $SkipFrontend) {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        Fail 'Node.js not found. Install: winget install OpenJS.NodeJS.LTS   then re-run.'
    }
    $v = (& node --version).TrimStart('v')
    if ([int]($v.Split('.')[0]) -lt 20) { Fail "Node >= 20 required, found v$v." }
    Info "node: v$v"
}

# .env with generated secrets
if (-not (Test-Path .env)) {
    if (Test-Path .env.example) { Copy-Item .env.example .env; Info 'created .env from .env.example' }
    else { New-Item .env -ItemType File | Out-Null; Warn '.env.example not found yet; created a minimal .env' }
}
if (Test-Placeholder (Get-EnvValue .env FC_SECRET_KEY)) { Set-EnvValue .env FC_SECRET_KEY (New-FernetKey); Info 'generated FC_SECRET_KEY' }
if (Test-Placeholder (Get-EnvValue .env FC_INTERNAL_TOKEN)) { Set-EnvValue .env FC_INTERNAL_TOKEN (New-InternalToken); Info 'generated FC_INTERNAL_TOKEN' }
if (-not (Get-EnvValue .env FC_ENV)) { Set-EnvValue .env FC_ENV 'dev' }
if (-not (Get-EnvValue .env FC_BIND_HOST)) { Set-EnvValue .env FC_BIND_HOST '127.0.0.1' }
if (-not (Get-EnvValue .env FC_HARDWARE__PROFILE)) { Set-EnvValue .env FC_HARDWARE__PROFILE 'mock' }
Protect-EnvFile .env

if (-not $SkipPython) {
    if (Test-Path pyproject.toml) { Info 'uv sync --frozen'; Run { uv sync --frozen } }
    else { Warn 'pyproject.toml not present yet (scaffold pending); skipping uv sync' }
}
if (-not $SkipFrontend) {
    if (Test-Path frontend\package-lock.json) { Info 'npm ci (frontend)'; Run { npm --prefix frontend ci } }
    else { Warn 'frontend\package-lock.json not present yet (scaffold pending); skipping npm ci' }
}
Info 'setup complete. Next: powershell -File scripts\dev\run.ps1'
