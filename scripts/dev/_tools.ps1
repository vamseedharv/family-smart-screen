# Dot-sourced helper: put uv and Node.js on PATH when installed but not on PATH (winget + fnm).
# Overrides: $env:FC_UV_DIR, $env:FC_NODE_DIR.

function Test-Exe([string]$Dir, [string]$Name) {
    if (-not $Dir) { return $false }
    foreach ($ext in '.exe', '.cmd', '') {
        if (Test-Path -LiteralPath (Join-Path $Dir ($Name + $ext)) -PathType Leaf) { return $true }
    }
    return $false
}

function Add-ToolsToPath {
    $add = @()
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        $cands = @($env:FC_UV_DIR, (Join-Path $HOME '.local\bin'), (Join-Path $HOME '.cargo\bin'),
            (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'))
        $pk = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
        if (Test-Path $pk) {
            $cands += (Get-ChildItem $pk -Directory -Filter 'astral-sh.uv_*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
        }
        foreach ($d in $cands) { if (Test-Exe $d 'uv') { $add += $d; break } }
    }
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        $cands = @($env:FC_NODE_DIR, 'C:\Program Files\nodejs')
        $fnm = Join-Path $env:APPDATA 'fnm\node-versions'
        if (Test-Path $fnm) {
            $cands += (Get-ChildItem $fnm -Directory -ErrorAction SilentlyContinue |
                Sort-Object { try { [version]($_.Name -replace '^v', '') } catch { [version]'0.0' } } -Descending |
                ForEach-Object { Join-Path $_.FullName 'installation' })
        }
        foreach ($d in $cands) { if (Test-Exe $d 'node') { $add += $d; break } }
    }
    if ($add.Count -gt 0) { $env:PATH = (($add -join ';') + ';' + $env:PATH) }
    # Microsoft Store Python is a packaged app with a redirected %LOCALAPPDATA%; uv's interpreter probe
    # then fails ("No module named 'python'") when its cache is under AppData. Keep the cache elsewhere.
    if (-not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = Join-Path $HOME '.cache\uv' }
}

function New-RandomB64([int]$Bytes) {
    $b = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($b)
    $rng.Dispose()
    return [Convert]::ToBase64String($b)
}
function New-FernetKey { return (New-RandomB64 32).Replace('+', '-').Replace('/', '_') }
function New-InternalToken { return (New-RandomB64 48).Replace('+', '-').Replace('/', '_').TrimEnd('=') }

function Test-Placeholder([string]$v) {
    if ([string]::IsNullOrWhiteSpace($v)) { return $true }
    return ($v -match '(?i)(change.?me|replace|placeholder|example|your[-_]|todo|xxxx)') -or $v.StartsWith('<')
}

function Get-EnvValue([string]$Path, [string]$Key) {
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    $m = Select-String -LiteralPath $Path -Pattern ('^' + [regex]::Escape($Key) + '=(.*)$') | Select-Object -Last 1
    if ($m) { return $m.Matches[0].Groups[1].Value }
    return ''
}

function Set-EnvValue([string]$Path, [string]$Key, [string]$Value) {
    $lines = @()
    if (Test-Path -LiteralPath $Path) { $lines = @(Get-Content -LiteralPath $Path) }
    $found = $false
    $out = foreach ($l in $lines) {
        if ($l -like ($Key + '=*')) { if (-not $found) { $Key + '=' + $Value; $found = $true } }
        else { $l }
    }
    if (-not $found) { $out = @($out) + ($Key + '=' + $Value) }
    # UTF-8 without BOM, LF endings (python-dotenv and bash both read this).
    [System.IO.File]::WriteAllText((Resolve-Path -LiteralPath $Path).Path, ((@($out) -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))
}

function Protect-EnvFile([string]$Path) {
    # Restrict the file to the current user (the NTFS equivalent of chmod 600).
    $full = (Resolve-Path -LiteralPath $Path).Path
    & icacls.exe $full /inheritance:r /grant:r ("{0}:(R,W)" -f $env:USERNAME) | Out-Null
}
