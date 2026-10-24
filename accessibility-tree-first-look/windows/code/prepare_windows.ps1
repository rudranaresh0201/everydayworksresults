# Step A of the Windows sitting, in YOUR OWN (main) account, from this folder:
#   powershell -ExecutionPolicy Bypass -File prepare_windows.ps1
#
# Builds the dumper, makes the fixture files and checks they are byte-identical
# to Linux's (data\fixtures-SHA256SUMS), checks LibreOffice and the habit-test
# account, and puts everything habit-test needs in C:\ax-run.
param([string]$Kit = "C:\ax-run")
$ErrorActionPreference = "Continue"
$Here = $PSScriptRoot

function Fail($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; exit 1 }
function Ok($msg) { Write-Host "ok: $msg" -ForegroundColor Green }

# 1. LibreOffice: the same version as Linux, or the comparison is not fair.
$Soffice = "C:\Program Files\LibreOffice\program\soffice.exe"
if (-not (Test-Path $Soffice)) { Fail "LibreOffice not installed. Install 26.8.1 (x86-64 MSI) from libreoffice.org." }
$loVer = (Get-Item $Soffice).VersionInfo.ProductVersion
if (-not $loVer.StartsWith("26.8.1")) { Fail "LibreOffice is $loVer; install exactly 26.8.1 (same as Linux)." }
Ok "LibreOffice $loVer"

# 2. The habit-test account (only its trees go into data\).
if (-not (Get-LocalUser -Name "habit-test" -ErrorAction SilentlyContinue)) {
    Fail "no habit-test account. In an ADMIN PowerShell run:  net user habit-test * /add   (it asks for a password)"
}
Ok "habit-test account exists"

# 3. Build the dumper (release).
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { Fail "cargo not found: install Rust (rustup) in this account first." }
Push-Location (Join-Path $Here "dumper")
cargo build --release
$built = $LASTEXITCODE
Pop-Location
if ($built -ne 0) { Fail "cargo build failed (see above)" }
Ok "dumper built"

# 4. Fixtures, byte-identical to Linux.
New-Item -ItemType Directory -Force $Kit | Out-Null
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue) }
if (-not $py) { Fail "python not found" }
& $py.Source (Join-Path $Here "make_fixtures.py") (Join-Path $Kit "fixtures")
$mine = Get-Content (Join-Path $Kit "fixtures\SHA256SUMS")
$linux = Get-Content (Join-Path $Here "..\data\fixtures-SHA256SUMS")
if (Compare-Object $mine $linux) { Fail "fixtures differ from Linux's (compare $Kit\fixtures\SHA256SUMS with data\fixtures-SHA256SUMS)" }
Ok "fixtures identical to Linux (SHA-256)"

# 5. The kit: dumper, runner, and an output folder habit-test can write to.
Copy-Item (Join-Path $Here "dumper\target\release\dumper.exe") $Kit -Force
Copy-Item (Join-Path $Here "run_windows.ps1") $Kit -Force
New-Item -ItemType Directory -Force (Join-Path $Kit "out") | Out-Null
icacls (Join-Path $Kit "out") /grant "Users:(OI)(CI)M" | Out-Null
icacls $Kit /grant "Users:(OI)(CI)RX" | Out-Null
Ok "kit ready in $Kit"

Write-Host ""
Write-Host "Next: sign out, sign in as habit-test, plug in the charger, and run:" -ForegroundColor Cyan
Write-Host "  powershell -ExecutionPolicy Bypass -File $Kit\run_windows.ps1" -ForegroundColor Cyan
