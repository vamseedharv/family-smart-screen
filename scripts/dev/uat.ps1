<#
UAT environment on a Windows dev PC: isolated data dir, backend (dev profile, mock hardware,
127.0.0.1:8000) and Vite (localhost:5173), both started DETACHED so they outlive the shell.

  powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 start [-BackendPort 8000]
  powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 status
  powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 stop
  powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 prune     # drop a stale pids.json (start does this itself)
  powershell -ExecutionPolicy Bypass -File scripts\dev\uat.ps1 reset     # stop, wipe .uat-data\data, start

State lives in .uat-data\ (gitignored): data\ (SQLite), pids.json, backend.log, frontend.log.
Only processes recorded in pids.json are ever stopped.
#>
param(
    [Parameter(Position = 0)][ValidateSet('start', 'stop', 'status', 'reset', 'prune')][string]$Action = 'status',
    [int]$BackendPort = 8000
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_tools.ps1')
Add-ToolsToPath
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $Root
$Uat = Join-Path $Root '.uat-data'
$Data = Join-Path $Uat 'data'
$PidFile = Join-Path $Uat 'pids.json'
$Py = Join-Path $Root '.venv\Scripts\python.exe'

function Info([string]$m) { Write-Host "[INFO] $m" }
function Fail([string]$m) { Write-Host "[ERROR] $m" -ForegroundColor Red; exit 1 }
function Test-Url([string]$u) { try { (Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 5).StatusCode } catch { 0 } }
# A recorded PID is "ours" only if the process exists, is python/node, and started within a minute
# of the recorded start time. A PID recycled by Windows after a reboot fails this test, so we never
# kill (or trust) an unrelated process.
function Test-Ours($id, [string]$started) {
    if (-not $id) { return $false }
    $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
    if (-not $proc -or $proc.ProcessName -notmatch '^(python|node)') { return $false }
    try { $delta = [math]::Abs(($proc.StartTime - [datetime]::Parse($started)).TotalSeconds) } catch { return $false }
    return ($delta -le 120)
}

# Remove pids.json when none of its processes is ours any more. Returns $true if the file is gone.
function Clear-StalePids {
    $p = Get-Pids
    if (-not $p) { return $true }
    if ((Test-Ours $p.backend $p.started) -or (Test-Ours $p.frontend $p.started)) { return $false }
    Remove-Item $PidFile -Force
    Info 'removed stale pids.json (recorded processes are gone)'
    return $true
}

function Get-Pids { if (Test-Path $PidFile) { Get-Content $PidFile -Raw | ConvertFrom-Json } else { $null } }

function Stop-Uat {
    $p = Get-Pids
    if (-not $p) { Info 'no pids.json: nothing recorded to stop'; return }
    foreach ($id in @($p.backend, $p.frontend)) {
        if (Test-Ours $id $p.started) {
            & taskkill.exe /F /T /PID $id | Out-Null
            Info "stopped pid $id"
        }
    }
    Remove-Item $PidFile -Force
}

function Start-Uat {
    if (-not (Clear-StalePids)) { Fail 'UAT processes from pids.json are still running: run "uat.ps1 stop" first' }
    foreach ($port in @($BackendPort, 5173)) {
        if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
            Fail "port $port is already in use by a process this script did not start; free it or use -BackendPort"
        }
    }
    if (-not (Test-Path (Join-Path $Root '.env'))) { Fail '.env missing: run scripts\dev\setup.ps1' }
    New-Item -ItemType Directory -Force -Path $Data | Out-Null

    # Environment inherited by both children. .env (secrets) is read by the backend itself.
    $env:FC_ENV = 'dev'
    $env:FC_BIND_HOST = '127.0.0.1'
    $env:FC_PORT = "$BackendPort"
    $env:FC_DATA_DIR = $Data
    $env:FC_CONFIG_DIR = (Join-Path $Root 'config')
    $env:FC_HARDWARE__PROFILE = 'mock'
    $env:FC_TIMEZONE = 'Asia/Kolkata'
    $env:FC_BACKEND_PORT = "$BackendPort"
    $env:PYTHONDONTWRITEBYTECODE = '1'

    Info 'migrate + seed (UAT data dir)'
    & $Py -m alembic -c backend/db/alembic.ini upgrade head
    if ($LASTEXITCODE -ne 0) { Fail 'migration failed' }
    & $Py -m backend.db.seed
    if ($LASTEXITCODE -ne 0) { Fail 'seed failed' }

    $be = Start-Process -FilePath $Py -WindowStyle Hidden -PassThru `
        -ArgumentList @('-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', "$BackendPort", '--no-proxy-headers') `
        -RedirectStandardOutput (Join-Path $Uat 'backend.log') -RedirectStandardError (Join-Path $Uat 'backend.err.log')
    $node = (Get-Command node).Source
    $fe = Start-Process -FilePath $node -WindowStyle Hidden -PassThru -WorkingDirectory (Join-Path $Root 'frontend') `
        -ArgumentList @('node_modules/vite/bin/vite.js', '--host', 'localhost') `
        -RedirectStandardOutput (Join-Path $Uat 'frontend.log') -RedirectStandardError (Join-Path $Uat 'frontend.err.log')
    @{ backend = $be.Id; frontend = $fe.Id; backendPort = $BackendPort; started = (Get-Date).ToString('o') } |
        ConvertTo-Json | Set-Content $PidFile -Encoding ASCII
    Info "backend pid $($be.Id), frontend pid $($fe.Id)"
    for ($i = 0; $i -lt 60; $i++) {
        if ((Test-Url "http://127.0.0.1:$BackendPort/api/v1/health") -eq 200 -and (Test-Url 'http://localhost:5173/') -eq 200) { Info 'up'; return }
        Start-Sleep -Seconds 2
    }
    Fail 'servers did not come up in 120 s: see .uat-data\*.log'
}

switch ($Action) {
    'start' { Start-Uat }
    'stop' { Stop-Uat }
    'prune' { if (Clear-StalePids) { Info 'no live UAT processes recorded' } else { Info 'live UAT processes recorded; pids.json kept' } }
    'reset' {
        Stop-Uat
        if (Test-Path $Data) { Remove-Item $Data -Recurse -Force; Info 'wiped .uat-data\data' }
        Start-Uat
    }
    'status' {
        $p = Get-Pids
        if ($p) { Info ("pids: backend {0} (ours: {3}) frontend {1} (ours: {4}) (port {2})" -f $p.backend, $p.frontend, $p.backendPort, (Test-Ours $p.backend $p.started), (Test-Ours $p.frontend $p.started)) } else { Info 'not started' }
        $port = if ($p) { $p.backendPort } else { $BackendPort }
        Info ("health: " + (Test-Url "http://127.0.0.1:$port/api/v1/health") + "   kiosk: " + (Test-Url 'http://localhost:5173/'))
    }
}
