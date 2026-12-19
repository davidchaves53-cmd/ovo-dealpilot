# Start the DealPilot dashboard (React + Vite) on http://localhost:5173
# Run:  .\scripts\start_frontend.ps1
# The dashboard calls the API at http://127.0.0.1:8000 (override with $env:DEALPILOT_API_URL).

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

$npm = Get-Npm
if (-not $npm) { Fail "npm was not found." "Install Node.js 22 LTS from nodejs.org, then run setup_windows.ps1." }
if (-not (Test-Path -LiteralPath (Join-Path $Frontend "node_modules"))) {
    Fail "Frontend packages are not installed yet." "Run: .\scripts\setup_windows.ps1"
}
if (-not (Test-PortFree 5173)) {
    Fail "Port 5173 is already in use (is the dashboard already running in another window?)." "Close that window and try again."
}

$api = $env:DEALPILOT_API_URL
if (-not $api) { $api = "http://127.0.0.1:8000" }
try {
    $null = Invoke-WebRequest -Uri "$api/api/health" -UseBasicParsing -TimeoutSec 3
    Write-Host "Backend found at $api" -ForegroundColor Green
} catch {
    Write-Host "Warning: the backend is not answering at $api." -ForegroundColor Yellow
    Write-Host "         Start it first with scripts\start_backend.ps1 (the dashboard will show 'API offline' until then)." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Starting DealPilot dashboard..." -ForegroundColor Cyan
Write-Host "  Dashboard: http://localhost:5173"
Write-Host "Press Ctrl+C to stop."
Write-Host ""

Push-Location -LiteralPath $Frontend
try {
    & $npm run dev
    $code = $LASTEXITCODE
} finally { Pop-Location }

if ($code -ne 0 -and $code -ne $null) { Fail "The dashboard stopped with exit code $code (see the messages above)." }
exit 0
