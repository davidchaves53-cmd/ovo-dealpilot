# Start the DealPilot API (FastAPI + Uvicorn) on http://localhost:8000
# Run:  .\scripts\start_backend.ps1
# Optional: -Reload (auto-restart on code changes; leave off while recording a demo)

param([switch]$Reload, [int]$Port = 8000)

# --- helpers (kept inside each script on purpose: no extra helper files) ---
# Exit codes are checked explicitly; "Continue" avoids Windows PowerShell 5.1 turning
# harmless stderr output from python/npm into a crash.
$ErrorActionPreference = "Continue"

# Project root = parent of this scripts folder (works from any current directory, and with spaces).
$Script:Root     = Split-Path -Parent $PSScriptRoot
$Script:Backend  = Join-Path $Root "backend"
$Script:Frontend = Join-Path $Root "frontend"
$Script:VenvPy   = Join-Path $Backend ".venv\Scripts\python.exe"

function Write-Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    OK  $msg" -ForegroundColor Green }
function Write-Warn2($msg){ Write-Host "    !   $msg" -ForegroundColor Yellow }
function Fail($msg, $hint) {
    Write-Host ""
    Write-Host "ERROR: $msg" -ForegroundColor Red
    if ($hint) { Write-Host "       $hint" -ForegroundColor Yellow }
    exit 1
}

# Find a real Python 3 (skips the Microsoft Store "python.exe" stub that only opens the Store).
function Find-Python {
    $candidates = @(
        @{ exe = "py";      args = @("-3") },
        @{ exe = "python";  args = @() },
        @{ exe = "python3"; args = @() }
    )
    foreach ($c in $candidates) {
        if (-not (Get-Command $c.exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $out = & $c.exe @($c.args + @("-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])")) 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^\d+\.\d+\.\d+$') {
                return @{ exe = $c.exe; args = $c.args; version = [version]$out }
            }
        } catch { }
    }
    return $null
}

# npm.cmd avoids npm.ps1, which Windows' default execution policy can block.
function Get-Npm {
    $cmd = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Test-PortFree([int]$port) {
    $listener = $null
    try {
        $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $port)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) { $listener.Stop() }
    }
}
# --- end helpers ---

if (-not (Test-Path -LiteralPath $VenvPy)) {
    Fail "The Python environment is not set up yet." "Run: .\scripts\setup_windows.ps1"
}
& $VenvPy -c "import fastapi, uvicorn, pydantic" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail "Python packages are missing from backend\.venv." "Run setup_windows.ps1 again."
}
if (-not (Test-PortFree $Port)) {
    Fail "Port $Port is already in use (is the backend already running in another window?)." "Close that window, or start on another port with -Port 8001 (then set DEALPILOT_API_URL=http://127.0.0.1:8001 for the frontend)."
}

$provider = $env:DEALPILOT_LLM_PROVIDER
if (-not $provider) { $provider = "none (or as set in .env)" }

Write-Host "Starting DealPilot API..." -ForegroundColor Cyan
Write-Host "  API:       http://localhost:$Port"
Write-Host "  API docs:  http://localhost:$Port/docs"
Write-Host "  Database:  $(Join-Path $Backend 'dealpilot.db') (kept between runs)"
Write-Host "  LLM:       $provider"
Write-Host "Press Ctrl+C to stop."
Write-Host ""

$uvArgs = @("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "$Port")
if ($Reload) { $uvArgs += "--reload" }

Push-Location -LiteralPath $Backend
try {
    & $VenvPy @uvArgs
    $code = $LASTEXITCODE
} finally { Pop-Location }

if ($code -ne 0 -and $code -ne $null) {
    Fail "The API stopped with exit code $code (see the messages above)." "Common causes: port in use, or a missing package (run setup_windows.ps1)."
}
exit 0
