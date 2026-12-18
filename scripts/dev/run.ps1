<#
Run the whole stack locally on Windows: backend (mock hardware, 127.0.0.1:8000) and the Vite dev
server (localhost:5173). Ctrl+C stops both. Linux/macOS/Git Bash twin: run.sh.

  powershell -ExecutionPolicy Bypass -File scripts\dev\run.ps1 [-BackendOnly] [-FrontendOnly] [-NoMigrate] [-NoReload]
#>
param([switch]$BackendOnly, [switch]$FrontendOnly, [switch]$NoMigrate, [switch]$NoReload)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_tools.ps1')
Add-ToolsToPath
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $Root

function Info([string]$m) { Write-Host "[INFO] $m" }
function Fail([string]$m) { Write-Host "[ERROR] $m" -ForegroundColor Red; exit 1 }

if (-not (Test-Path .env)) { Fail '.env missing. Run: powershell -File scripts\dev\setup.ps1' }
# Load .env into this process only (values are secrets; nothing is printed).
foreach ($l in Get-Content .env) {
    if ($l -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { Set-Item -Path ("Env:" + $Matches[1]) -Value $Matches[2] }
}
if (-not $env:FC_ENV) { $env:FC_ENV = 'dev' }
if (-not $env:FC_HARDWARE__PROFILE) { $env:FC_HARDWARE__PROFILE = 'mock' }
if (-not $env:FC_BIND_HOST) { $env:FC_BIND_HOST = '127.0.0.1' }
if (-not $env:FC_PORT) { $env:FC_PORT = '8000' }
if ($env:FC_BIND_HOST -ne '127.0.0.1') { Fail "FC_BIND_HOST must be 127.0.0.1 in dev (got '$($env:FC_BIND_HOST)')." }

$procs = @()
try {
    if (-not $FrontendOnly) {
        if (-not $NoMigrate -and (Test-Path backend\db\alembic.ini)) {
            Info 'alembic upgrade head'
            & uv run --frozen alembic -c backend/db/alembic.ini upgrade head
            if ($LASTEXITCODE -ne 0) { Fail 'migration failed' }
            if ((Test-Path backend\db\seed.py) -or (Test-Path backend\db\seed\__init__.py)) {
                Info 'dev seed'
                & uv run --frozen python -m backend.db.seed
                if ($LASTEXITCODE -ne 0) { Fail 'seed failed' }
            }
        }
        Info "backend: http://127.0.0.1:$($env:FC_PORT)  (FC_ENV=$($env:FC_ENV), hardware=$($env:FC_HARDWARE__PROFILE))"
        $args1 = @('run', '--frozen', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', $env:FC_PORT, '--no-proxy-headers',
            '--ws-max-size', '65536', '--limit-concurrency', '64', '--timeout-keep-alive', '5')
        if (-not $NoReload) { $args1 += '--reload' }
        $procs += Start-Process -FilePath (Get-Command uv).Source -ArgumentList $args1 -NoNewWindow -PassThru
    }
    if (-not $BackendOnly) {
        Info 'frontend: http://localhost:5173'
        $npm = (Get-Command npm.cmd).Source
        $procs += Start-Process -FilePath $npm -ArgumentList @('--prefix', 'frontend', 'run', 'dev', '--', '--host', 'localhost') -NoNewWindow -PassThru
    }
    while ($true) {
        Start-Sleep -Seconds 1
        foreach ($p in $procs) { if ($p.HasExited) { Info 'a process exited; stopping the rest'; return } }
    }
}
finally {
    foreach ($p in $procs) {
        if ($p -and -not $p.HasExited) { & taskkill.exe /F /T /PID $p.Id | Out-Null }
    }
}
