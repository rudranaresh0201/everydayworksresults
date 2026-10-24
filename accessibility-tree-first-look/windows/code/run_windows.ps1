# Step B of the Windows sitting: Task 4 (sizes and speed) + Task 5 (batching).
#   powershell -ExecutionPolicy Bypass -File C:\ax-run\run_windows.ps1
#
# Run as habit-test, plugged in, after prepare_windows.ps1. The Windows twin of
# run_linux.sh: each app of the standard set is opened in the brief's state,
# read 1 warm-up + 10 times per configuration, then closed:
#   A-win-<app>            plain: one property per call, control view (Task 3/4, Q2/Q3)
#   A-win-cache-<app>      one cache request per node (Task 5)
#   A-win-cachetree-<app>  one cache request for the whole tree (Task 5; not the sheet)
#   A-win-raw-<app>        raw view, 1 warm-up + 1, for its size only
# Output: C:\ax-run\out\ and the zip C:\ax-run\A-win-results.zip
param([string]$Kit = "C:\ax-run", [string]$Label = "A-win")
$ErrorActionPreference = "Continue"
$Dumper = Join-Path $Kit "dumper.exe"
$Fx = Join-Path $Kit "fixtures"
$Out = Join-Path $Kit "out"
$Work = Join-Path $env:USERPROFILE "ax-work"
$Soffice = "C:\Program Files\LibreOffice\program\soffice.exe"
$Console = Join-Path $Out "$Label-console.txt"
$Snapshots = 11   # snapshot 0 is the warm-up

function Fail($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Log($msg) { Write-Host $msg; Add-Content -Path $Console -Value $msg }

# --- 0. preconditions -------------------------------------------------------
if ($env:USERNAME -ne "habit-test") { Fail "run this as habit-test (only its trees go into data\)" }
Add-Type -AssemblyName System.Windows.Forms
if ([System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus -ne "Online") { Fail "on battery: plug in and run again" }
if (-not (Test-Path $Dumper)) { Fail "$Dumper missing: run prepare_windows.ps1 in your main account first" }
$loVer = (Get-Item $Soffice).VersionInfo.ProductVersion
if (-not $loVer.StartsWith("26.8.1")) { Fail "LibreOffice $loVer, need 26.8.1" }
foreach ($line in Get-Content (Join-Path $Fx "SHA256SUMS")) {
    $h, $p = $line -split "  ", 2
    if ((Get-FileHash (Join-Path $Fx $p) -Algorithm SHA256).Hash.ToLower() -ne $h) { Fail "fixture $p changed since prepare" }
}

# Documents: fill it from the fixtures if empty; never touch one with other content.
$Docs = [Environment]::GetFolderPath("MyDocuments")
if (@(Get-ChildItem $Docs).Count -eq 0) { Copy-Item (Join-Path $Fx "Documents\*") $Docs -Recurse }
$n = @(Get-ChildItem $Docs).Count
if ($n -ne 15) { Fail "Documents ($Docs) should hold exactly the 15 fixture items, it has $n" }

# Writable copies: a read-only file opens LibreOffice in read-only mode (a different window).
Remove-Item $Work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Work | Out-Null
Copy-Item (Join-Path $Fx "sheet-1000x10.ods"), (Join-Path $Fx "editor-lines.txt") $Work

# LibreOffice's first-start "Tip of the Day" would otherwise be a second window.
$loProfile = Join-Path $env:APPDATA "LibreOffice\4\user"
$xcu = Join-Path $loProfile "registrymodifications.xcu"
if (-not (Test-Path $xcu)) {
    New-Item -ItemType Directory -Force $loProfile | Out-Null
    $xml = @'
<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Setup/Product"><prop oor:name="ooSetupLastVersion" oor:op="fuse"><value>26.8</value></prop></item>
</oor:items>
'@
    [IO.File]::WriteAllText($xcu, $xml, (New-Object Text.UTF8Encoding $false))
}

# --- 1. the machine -----------------------------------------------------------
$cv = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
$dpi = (Get-ItemProperty "HKCU:\Control Panel\Desktop\WindowMetrics" -Name AppliedDPI -ErrorAction SilentlyContinue).AppliedDPI
$vid = Get-CimInstance Win32_VideoController | Select-Object -First 1
$machine = @(
    "label: $Label", (Get-Date -Format o),
    "windows: $($cv.ProductName) $($cv.DisplayVersion) build $($cv.CurrentBuild).$($cv.UBR)",
    "cpu: $((Get-CimInstance Win32_Processor).Name) ($env:NUMBER_OF_PROCESSORS logical)",
    "ram MB: $([math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1MB))",
    "power: AC; plan: $(powercfg /getactivescheme)",
    "screen: $($vid.CurrentHorizontalResolution)x$($vid.CurrentVerticalResolution), scaling: $(if ($dpi) { [math]::Round($dpi / 96 * 100) } else { 100 })%",
    "antivirus: $((Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue | ForEach-Object displayName) -join ', ')",
    "libreoffice: $loVer",
    "dumper: $((Get-FileHash $Dumper -Algorithm SHA256).Hash.Substring(0, 16).ToLower())"
)
$machine | Set-Content (Join-Path $Out "$Label-machine.txt")
$machine | ForEach-Object { Log $_ }

# --- 2. the standard app set -------------------------------------------------------
function Close-Documents { (New-Object -ComObject Shell.Application).Windows() | Where-Object { $_.LocationName -eq "Documents" } | ForEach-Object { $_.Quit() } }

$Apps = @(
    @{ short = "calc";     title = "Calculator";       app = "";
       start = { Start-Process "calc.exe" };
       close = { Stop-Process -Name CalculatorApp -Force -ErrorAction SilentlyContinue } },
    @{ short = "editor";   title = "editor-lines";     app = "notepad";
       start = { Start-Process "notepad.exe" -ArgumentList "`"$Work\editor-lines.txt`"" };
       close = { Stop-Process -Name Notepad -Force -ErrorAction SilentlyContinue } },
    @{ short = "files";    title = "Documents";        app = "explorer";
       start = { Start-Process "explorer.exe" -ArgumentList "`"$Docs`"" };
       close = { Close-Documents } },
    @{ short = "settings"; title = "Settings";         app = "";
       start = { Start-Process "ms-settings:display" };
       close = { Stop-Process -Name SystemSettings -Force -ErrorAction SilentlyContinue } },
    @{ short = "sheet";    title = "LibreOffice Calc"; app = "soffice";
       start = { Start-Process $Soffice -ArgumentList "--calc", "--norestore", "`"$Work\sheet-1000x10.ods`"" };
       close = { Stop-Process -Name soffice.bin, soffice -Force -ErrorAction SilentlyContinue } }
)

function Dump($a, $mode, $view, $label, $n) {
    $args_ = @("--title", $a.title, "--wait", "0", "--snapshots", "$n", "--label", $label, "--out", $Out, "--mode", $mode, "--view", $view)
    if ($a.app) { $args_ += @("--app", $a.app) }
    & $Dumper @args_ 2>&1 | ForEach-Object { Log "$_" }
}

foreach ($a in $Apps) {
    Log ""; Log "=== $($a.short)"
    & $a.close; Start-Sleep 2
    & $a.start

    # Wait until the window can be found (up to 60 s), then let it settle.
    $find = @("--title", $a.title, "--wait", "0", "--snapshots", "0")
    if ($a.app) { $find += @("--app", $a.app) }
    $found = $false
    for ($i = 0; $i -lt 60; $i++) {
        & $Dumper @find *> $null
        if ($LASTEXITCODE -eq 0) { $found = $true; break }
        Start-Sleep 1
    }
    if (-not $found) { Log "$($a.short): window never appeared; skipped"; & $a.close; continue }
    Start-Sleep 5

    Dump $a "plain" "control" "$Label-$($a.short)" $Snapshots
    Dump $a "cache" "control" "$Label-cache-$($a.short)" $Snapshots
    if ($a.short -ne "sheet") { Dump $a "cachetree" "control" "$Label-cachetree-$($a.short)" $Snapshots }
    Dump $a "plain" "raw" "$Label-raw-$($a.short)" 2

    & $a.close; Start-Sleep 2
}

# Calculator remembers its last mode; the brief wants the basic (Standard) one.
$calcTree = Join-Path $Out "$Label-calc.json"
if ((Test-Path $calcTree) -and -not (Select-String -Path $calcTree -Pattern "Standard" -Quiet)) {
    Log "WARNING: Calculator may not have been in Standard mode (no 'Standard' in its tree)"
}

$zip = Join-Path $Kit "$Label-results.zip"
Compress-Archive -Path (Join-Path $Out "*") -DestinationPath $zip -Force
Log ""; Log "FINISHED. Results: $zip  (send it as a WhatsApp DOCUMENT)"
Read-Host "Press Enter to close"
