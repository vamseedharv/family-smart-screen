# Starts the Team Monitor dashboard for this project and opens it in your browser.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File .claude\monitor\start-monitor.ps1
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Host "Node.js is required: https://nodejs.org" -ForegroundColor Yellow; exit 1 }
$port = if ($env:MONITOR_PORT) { $env:MONITOR_PORT } else { 4317 }
Start-Process "http://localhost:$port"
node (Join-Path $PSScriptRoot 'server.js') $root
