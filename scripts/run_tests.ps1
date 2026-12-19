# Run DealPilot's automated tests.
# Run:  .\scripts\run_tests.ps1
# Optional: -E2E  also runs the browser test (needs both servers running on a fresh database,
#                 plus:  backend\.venv\Scripts\python -m pip install playwright
#                        backend\.venv\Scripts\python -m playwright install chromium)
# Exit code 0 = everything passed.

param([switch]$E2E)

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

if (-not (Test-Path -LiteralPath $VenvPy)) { Fail "backend\.venv not found." "Run setup_windows.ps1 first." }
$npm = Get-Npm
if (-not $npm) { Fail "npm was not found." "Install Node.js 22 LTS, then run setup_windows.ps1." }

$results = [ordered]@{}

Write-Step "Backend tests (pytest)"
Push-Location -LiteralPath $Backend
try { & $VenvPy -m pytest -q; $results["Backend tests"] = ($LASTEXITCODE -eq 0) } finally { Pop-Location }

Write-Step "Frontend unit tests (vitest)"
Push-Location -LiteralPath $Frontend
try {
    & $npm test; $results["Frontend tests"] = ($LASTEXITCODE -eq 0)
    Write-Step "Frontend production build"
    & $npm run build; $results["Frontend build"] = ($LASTEXITCODE -eq 0)
} finally { Pop-Location }

if ($E2E) {
    Write-Step "Browser end-to-end test"
    & $VenvPy -c "import playwright" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Warn2 "Playwright is not installed in backend\.venv; skipping (see the instructions at the top of this script)."
        $results["Browser E2E"] = $null
    } else {
        Push-Location -LiteralPath $Root
        try { & $VenvPy -m pytest e2e -q; $results["Browser E2E"] = ($LASTEXITCODE -eq 0) } finally { Pop-Location }
    }
}

Write-Host ""
Write-Host "Summary" -ForegroundColor White
$failed = 0
foreach ($k in $results.Keys) {
    $v = $results[$k]
    if ($v -eq $true)      { Write-Host ("  PASS     " + $k) -ForegroundColor Green }
    elseif ($v -eq $false) { Write-Host ("  FAIL     " + $k) -ForegroundColor Red; $failed++ }
    else                   { Write-Host ("  SKIPPED  " + $k) -ForegroundColor Yellow }
}
if ($failed -gt 0) { exit 1 }
exit 0
