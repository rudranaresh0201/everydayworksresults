# Step B: Task 5 on Windows, unattended. As habit-test, plugged in, after prepare_windows.ps1:
#   powershell -ExecutionPolicy Bypass -File C:\fsb-run\run_windows.ps1            all five apps
#   powershell -ExecutionPolicy Bypass -File C:\fsb-run\run_windows.ps1 -Only sheet
#
# The Windows twin of run_linux.sh. For each app: open it in the brief's state at
# 0,0, 1100x900; move the mouse onto 8 elements fixed below and record each (the
# hit test decides what is recorded); then find them again: same, resize (half
# width), restart, reorder. The mouse is moved, never clicked. Do not touch the
# mouse or keyboard until it prints FINISHED.
# Output: C:\fsb-run\out\ and C:\fsb-run\B-win-results.zip
param([string]$Kit = "C:\fsb-run", [string]$Label = "B-win", [string]$Only = "")
$ErrorActionPreference = "Continue"
$Py = Join-Path $Kit "python\python.exe"
$Fsb = Join-Path $Kit "fsb.py"
$Dumper = Join-Path $Kit "dumper.exe"
$Fx = Join-Path $Kit "fixtures"
$Out = Join-Path $Kit "out"
$Work = Join-Path $env:USERPROFILE "fsb-work"
$Soffice = "C:\Program Files\LibreOffice\program\soffice.exe"
$Console = Join-Path $Out "$Label-console.txt"
$env:FSB_DUMPER = $Dumper

function Fail($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Log($msg) { Write-Host $msg; Add-Content -Path $Console -Value $msg }

# --- 0. preconditions -------------------------------------------------------
if ($env:USERNAME -ne "habit-test") { Fail "run this as habit-test" }
Add-Type -AssemblyName System.Windows.Forms
if ([System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus -ne "Online") { Fail "on battery: plug in and run again" }
foreach ($f in $Py, $Fsb, $Dumper) { if (-not (Test-Path $f)) { Fail "$f missing: run prepare_windows.ps1 in your main account first" } }
$loVer = (Get-Item $Soffice).VersionInfo.ProductVersion
if (-not $loVer.StartsWith("26.8.1")) { Fail "LibreOffice $loVer, need 26.8.1" }
foreach ($line in Get-Content (Join-Path $Fx "SHA256SUMS")) {
    $h, $p = $line -split "  ", 2
    if ((Get-FileHash (Join-Path $Fx $p) -Algorithm SHA256).Hash.ToLower() -ne $h) { Fail "fixture $p changed" }
}
$Docs = [Environment]::GetFolderPath("MyDocuments")
if (@(Get-ChildItem $Docs).Count -eq 0) { Copy-Item (Join-Path $Fx "Documents\*") $Docs -Recurse }
if (@(Get-ChildItem $Docs).Count -ne 15) { Fail "Documents ($Docs) should hold exactly the 15 fixture items" }
New-Item -ItemType Directory -Force $Out | Out-Null
foreach ($o in ($Only -split " " | Where-Object { $_ })) {
    if ("calc editor files settings sheet" -notmatch "\b$o\b") { Fail "-Only: '$o' is not an app (calc editor files settings sheet)" }
}

$cv = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
Add-Type -AssemblyName System.Windows.Forms
$scr = [System.Windows.Forms.Screen]::PrimaryScreen
@(
    "label: $Label", (Get-Date -Format o),
    "windows: $($cv.ProductName) $($cv.DisplayVersion) build $($cv.CurrentBuild).$($cv.UBR)",
    "cpu: $((Get-CimInstance Win32_Processor).Name) ($env:NUMBER_OF_PROCESSORS logical)",
    "ram MB: $([math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1MB))",
    "power: AC; plan: $(powercfg /getactivescheme)",
    "screen (logical): $($scr.Bounds.Width)x$($scr.Bounds.Height); scaling: $([math]::Round((Get-ItemProperty 'HKCU:\Control Panel\Desktop\WindowMetrics' -ErrorAction SilentlyContinue).AppliedDPI / 96 * 100))%",
    "libreoffice: $loVer",
    "python: $(& $Py -I -c 'import sys; print(sys.version.split()[0])')",
    "dumper: $((Get-FileHash $Dumper -Algorithm SHA256).Hash.Substring(0, 16).ToLower())"
) | Tee-Object -FilePath (Join-Path $Out "$Label-machine.txt") | ForEach-Object { Log $_ }

Remove-Item $Work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Work | Out-Null
Copy-Item (Join-Path $Fx "sheet-1000x10.ods"), (Join-Path $Fx "editor-lines.txt") $Work
Set-Content (Join-Path $Work "other.txt") "A different document`r`nfor the reorder situation"

# --- 1. the apps ------------------------------------------------------------
# app = process name for the dumper's --app ("" = find by title: UWP apps live in ApplicationFrameHost).
# The 8 picks per app are fixed before any run, the Windows twins of Linux's.
$Apps = @(
    @{ short = "calc"; title = "Calculator"; app = ""; kill = "CalculatorApp";
       start = { Start-Process "calc.exe" };
       reorder = { Keys "Calculator" "%2" };   # Alt+2: Scientific mode
       picks = "name:Seven|name:Plus|name:Equals|name:Backspace|name:Clear|name:Percent|id:CalculatorResults|name:Open Navigation" },
    @{ short = "editor"; title = "Notepad"; app = "notepad"; kill = "Notepad";
       start = { Start-Process "notepad.exe" -ArgumentList "`"$Work\editor-lines.txt`"" };
       reorder = { Close-App $a; Start-Process "notepad.exe" -ArgumentList "`"$Work\other.txt`""; Wait-Window $a };
       picks = "name:File|name:Add New Tab|name:Bold (Ctrl+B)|name:Settings|role:Document|name:Close Tab|name:Minimize|name:Close" },
    @{ short = "files"; title = "Documents"; app = "explorer"; kill = "";
       start = { Start-Process "explorer.exe" -ArgumentList "`"$Docs`"" };
       reorder = { New-Item -ItemType File (Join-Path $Docs "aaa-added-first.txt") -Force | Out-Null; Start-Sleep 3 };
       picks = "name:Details|name:Name|name:Filter dropdown|name:report-03|name:report-10|name:Projects|name:Home|name:This PC" },
    @{ short = "settings"; title = "Settings"; app = ""; kill = "SystemSettings";
       start = { Start-Process "ms-settings:display" };
       reorder = $null;
       picks = "name:System|name:Bluetooth & devices|name:Network & internet|name:Brightness|name:Night light|name:Scale|name:Back|name:Close Settings" },
    @{ short = "sheet"; title = "LibreOffice Calc"; app = "soffice"; kill = "soffice.bin,soffice";
       start = { Start-Process $Soffice -ArgumentList "--calc", "--norestore", "`"$Work\sheet-1000x10.ods`"" };
       reorder = { Close-App $a; Start-Process $Soffice -ArgumentList "--calc", "--norestore"; Wait-Window $a };
       picks = "name:File|name:Format|name:Bold|name:Save|role:ComboBox|name:Function Wizard|name:Add|name:Sheet1" }
)

function FsbArgs($a) { $r = @("--title", $a.title, "--short", $a.short, "--out", $Out); if ($a.app) { $r += @("--app", $a.app) }; $r }
function Fsb($cmd, $a, $extra) { & $Py -I $Fsb $cmd @(FsbArgs $a) @extra 2>&1 | ForEach-Object { Log "$_" } }
function Keys($title, $keys) { $sh = New-Object -ComObject WScript.Shell; [void]$sh.AppActivate($title); Start-Sleep 1; $sh.SendKeys($keys); Start-Sleep 2 }
function Close-App($a) {
    & $Py -I $Fsb close @(FsbArgs $a) 2>$null      # WM_CLOSE, like its close button
    Start-Sleep 3
    if ($a.kill) { Stop-Process -Name ($a.kill -split ",") -Force -ErrorAction SilentlyContinue; Start-Sleep 1 }
}
function Wait-Window($a) {
    $find = @("--title", $a.title, "--wait", "0", "--snapshots", "0"); if ($a.app) { $find += @("--app", $a.app) }
    for ($i = 0; $i -lt 90; $i++) {
        & $Dumper @find *> $null
        if ($LASTEXITCODE -eq 0) { Start-Sleep 5; Fsb "place" $a @(); Start-Sleep 2; return $true }
        Start-Sleep 1
    }
    Log "window titled '$($a.title)' never appeared after 90 s"; return $false
}
function Find-Now($a, $sit) { Fsb "find" $a @("--situation", $sit) }

foreach ($a in $Apps) {
    if ($Only -and (" $Only " -notmatch " $($a.short) ")) { continue }
    Log ""; Log "================ $($a.short) ================"
    # Re-running an app moves its earlier data to out\old\<time>-<app>\ (never deleted).
    $old = Join-Path $Out ("old\" + (Get-Date -Format HHmmss) + "-" + $a.short)
    New-Item -ItemType Directory -Force "$old\rec", "$old\snap" | Out-Null
    Get-ChildItem "$Out\rec\$($a.short)-*.json" -ErrorAction SilentlyContinue | Move-Item -Destination "$old\rec"
    Get-ChildItem "$Out\snap\*$($a.short)-*" -ErrorAction SilentlyContinue | Move-Item -Destination "$old\snap"
    if (Test-Path "$Out\results.jsonl") {
        Copy-Item "$Out\results.jsonl" "$old\results.jsonl"
        & $Py -I -c "import json,sys; p=sys.argv[1]; L=[l for l in open(p, encoding='utf-8') if json.loads(l)['app']!=sys.argv[2]]; open(p,'w',encoding='utf-8').writelines(L)" "$Out\results.jsonl" $a.short
    }

    Close-App $a
    & $a.start
    if (-not (Wait-Window $a)) { Log "$($a.short): skipped"; continue }
    if ($a.short -eq "calc") { Keys "Calculator" "%1"; Fsb "place" $a @() }   # Alt+1: Standard (Calculator remembers its last mode)

    $picks = $a.picks -split "\|"
    for ($k = 1; $k -le 8; $k++) {
        Fsb "auto" $a @("--k", "$k", "--pick", $picks[$k - 1], "--hint", $picks[$k - 1])
    }

    Log "--- same";    Find-Now $a "same"
    Log "--- resize";  Fsb "resize" $a @(); Start-Sleep 2; Find-Now $a "resize"; Fsb "place" $a @(); Start-Sleep 2
    Log "--- restart"; Close-App $a; & $a.start; if (Wait-Window $a) { Find-Now $a "restart" }
    Log "--- reorder"
    if ($a.reorder) {
        & $a.reorder; Find-Now $a "reorder"
        if ($a.short -eq "files") { Remove-Item (Join-Path $Docs "aaa-added-first.txt") -Force }
        if ($a.short -eq "calc") { Keys "Calculator" "%1" }
    } else { Log "$($a.short): reorder not sensible (brief: 'where it makes sense')" }
    Close-App $a
}

& $Py -I (Join-Path $Kit "analyze.py") $Out (Join-Path $Out "analysis.md") 2>&1 | ForEach-Object { Log "$_" }
$zip = Join-Path $Kit "$Label-results.zip"
Compress-Archive -Path (Join-Path $Out "*") -DestinationPath $zip -Force
Log ""; Log "FINISHED. Results: $zip"
Read-Host "Press Enter to close"
