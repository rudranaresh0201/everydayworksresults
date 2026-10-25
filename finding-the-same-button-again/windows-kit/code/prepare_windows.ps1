# Step A of the Windows sitting, in YOUR OWN (main) account, from this folder:
#   powershell -ExecutionPolicy Bypass -File prepare_windows.ps1
#
# Builds the dumper (MSVC), copies Python where habit-test can run it, checks the
# fixtures against Linux's, and puts the kit in C:\fsb-run.
param([string]$Kit = "C:\fsb-run")
$ErrorActionPreference = "Continue"
$Here = $PSScriptRoot

function Fail($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; exit 1 }
function Ok($msg) { Write-Host "ok: $msg" -ForegroundColor Green }

$Soffice = "C:\Program Files\LibreOffice\program\soffice.exe"
if (-not (Test-Path $Soffice)) { Fail "LibreOffice not installed (need 26.8.1)" }
$loVer = (Get-Item $Soffice).VersionInfo.ProductVersion
if (-not $loVer.StartsWith("26.8.1")) { Fail "LibreOffice is $loVer; need 26.8.1 (same as Linux)" }
Ok "LibreOffice $loVer"
if (-not (Get-LocalUser -Name "habit-test" -ErrorAction SilentlyContinue)) { Fail "no habit-test account" }
Ok "habit-test account exists"

# 1. The dumper, with the MSVC toolchain (the GNU one lacked dlltool last time).
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { Fail "cargo not found" }
Push-Location (Join-Path $Here "dumper")
cargo build --release --target x86_64-pc-windows-msvc
$built = $LASTEXITCODE
Pop-Location
if ($built -ne 0) { Fail "cargo build failed (see above)" }
Ok "dumper built"

# 2. Python for habit-test: a per-user install lives under YOUR profile, which
#    habit-test cannot read, so the whole install folder is copied into the kit.
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { Fail "python not found" }
$pyDir = Split-Path $py.Source
New-Item -ItemType Directory -Force $Kit | Out-Null
if (-not (Test-Path "$Kit\python\python.exe")) { Copy-Item $pyDir "$Kit\python" -Recurse -Force }
& "$Kit\python\python.exe" -I -c "import ctypes, json; print('python', __import__('sys').version.split()[0])"
if ($LASTEXITCODE -ne 0) { Fail "the copied Python does not start" }
Ok "Python copied to $Kit\python"

# 3. Fixtures, the same bytes as Linux (the .ods is copied, not rebuilt: zlib differs).
$fx = Join-Path $Here "..\fixtures"
if (-not (Test-Path "$fx\SHA256SUMS")) { Fail "fixtures folder missing next to code\ (it comes with the kit)" }
foreach ($line in Get-Content "$fx\SHA256SUMS") {
    $h, $p = $line -split "  ", 2
    if ((Get-FileHash (Join-Path $fx $p) -Algorithm SHA256).Hash.ToLower() -ne $h) { Fail "fixture $p does not match SHA256SUMS" }
}
Ok "fixtures match Linux's SHA-256"

# 4. The kit.
Copy-Item (Join-Path $Here "dumper\target\x86_64-pc-windows-msvc\release\dumper.exe") $Kit -Force
foreach ($f in "fsb.py", "grounding.py", "screen.py", "analyze.py", "run_windows.ps1") { Copy-Item (Join-Path $Here $f) $Kit -Force }
Remove-Item "$Kit\fixtures" -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item $fx "$Kit\fixtures" -Recurse
New-Item -ItemType Directory -Force "$Kit\out" | Out-Null
icacls "$Kit\out" /grant "Users:(OI)(CI)M" | Out-Null
icacls $Kit /grant "Users:(OI)(CI)RX" | Out-Null
Ok "kit ready in $Kit"
Write-Host ""
Write-Host "Next: sign out, sign in as habit-test, plug in the charger, and run:" -ForegroundColor Cyan
Write-Host "  powershell -ExecutionPolicy Bypass -File $Kit\run_windows.ps1" -ForegroundColor Cyan
