# DealPilot one-time setup for Windows 11.
# Run in PowerShell from the project folder, after:  Set-ExecutionPolicy -Scope Process Bypass
#   .\scripts\setup_windows.ps1
# Installs dependencies into backend\.venv and frontend\node_modules only (nothing global).
# Never overwrites .env and never touches the database.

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

Write-Host "DealPilot setup" -ForegroundColor White
Write-Host "Project folder: $Root"

# 1-2. Python
Write-Step "Checking Python"
$py = Find-Python
if (-not $py) {
    Fail "Python 3 was not found." "Install Python 3.13 from python.org (tick 'Add python.exe to PATH'), then open a new terminal."
}
if ($py.version -lt [version]"3.10.0") {
    Fail "Python $($py.version) is too old (3.10 or newer required; 3.13 is the tested version)." "Install Python 3.13 from python.org."
}
Write-Ok "Python $($py.version) ($($py.exe))"
if (-not (($py.version.Minor -eq 10) -or ($py.version.Minor -eq 13))) {
    Write-Warn2 "Tests were run on Python 3.10 and 3.13. $($py.version) should work but is not verified."
}

# 3-4. Node.js + npm
Write-Step "Checking Node.js and npm"
if (-not (Get-Command "node" -ErrorAction SilentlyContinue)) {
    Fail "Node.js was not found." "Install Node.js 22 LTS from nodejs.org, then open a new terminal."
}
$nodeRaw = (& node --version).Trim().TrimStart("v")
$node = [version]$nodeRaw
$nodeOk = ($node.Major -gt 22) -or ($node.Major -eq 22 -and $node.Minor -ge 12) -or ($node.Major -eq 20 -and $node.Minor -ge 19)
if (-not $nodeOk) {
    Fail "Node.js $nodeRaw is not supported by Vite 8 (needs 20.19+ or 22.12+)." "Install Node.js 22 LTS from nodejs.org."
}
Write-Ok "Node.js $nodeRaw"
$npm = Get-Npm
if (-not $npm) { Fail "npm was not found." "Reinstall Node.js 22 LTS (npm is included)." }
Write-Ok "npm $((& $npm --version).Trim())"

# 8. Required files
Write-Step "Checking project files"
$required = @(
    "backend\main.py", "backend\requirements.txt", "backend\core.py", "backend\db.py",
    "frontend\package.json", "frontend\package-lock.json", "frontend\vite.config.ts", "frontend\src\App.tsx"
)
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $Root $_)) })
if ($missing.Count -gt 0) { Fail "Missing project files: $($missing -join ', ')" "Unzip the full project again." }
Write-Ok "All required files present"

# 5. Virtual environment
Write-Step "Python virtual environment (backend\.venv)"
if (Test-Path -LiteralPath $VenvPy) {
    Write-Ok "Already exists, reusing it"
} else {
    & $py.exe @($py.args + @("-m", "venv", (Join-Path $Backend ".venv")))
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $VenvPy)) { Fail "Could not create the virtual environment." }
    Write-Ok "Created"
}

# 6. Python requirements
Write-Step "Installing Python packages (this can take a minute)"
& $VenvPy -m pip install --disable-pip-version-check -q --upgrade pip
& $VenvPy -m pip install --disable-pip-version-check -q -r (Join-Path $Backend "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "pip install failed (see the messages above)." "Check your internet connection and try again." }
Write-Ok "Python packages installed"

# 7. Frontend dependencies
Write-Step "Installing frontend packages (npm ci)"
Push-Location -LiteralPath $Frontend
try {
    & $npm ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { Fail "npm ci failed (see the messages above)." "Close any running 'npm run dev' window and try again." }
} finally { Pop-Location }
Write-Ok "Frontend packages installed"

# 9. Local configuration (never overwrite)
Write-Step "Local configuration"
$envFile = Join-Path $Root ".env"
$envExample = Join-Path $Root ".env.example"
if (Test-Path -LiteralPath $envFile) {
    Write-Ok ".env already exists: left unchanged"
} elseif (Test-Path -LiteralPath $envExample) {
    Copy-Item -LiteralPath $envExample -Destination $envFile
    Write-Ok "Created .env from .env.example (placeholders only; runs offline with DEALPILOT_LLM_PROVIDER=none)"
} else {
    Write-Warn2 ".env.example not found; skipping (the app runs without it)"
}
$db = Join-Path $Backend "dealpilot.db"
if (Test-Path -LiteralPath $db) { Write-Ok "Existing database kept: backend\dealpilot.db" } else { Write-Ok "No database yet (created on first start)" }

# 10. Done
Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Next, in two terminals:"
Write-Host "  .\scripts\start_backend.ps1"
Write-Host "  .\scripts\start_frontend.ps1"
exit 0
