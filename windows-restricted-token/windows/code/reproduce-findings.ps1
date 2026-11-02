# Re-runs the core check behind each finding in findings-windows.md and prints the result next to what was measured.
# Touches test folders only: C:\wrt-repro and Documents\wrt-repro. It removes both at the end, and never changes a real folder's ACL.
#
#   powershell -ExecutionPolicy Bypass -File reproduce-findings.ps1 [-Kit C:\wrt-kit]
#
# -Kit is a folder holding launch.exe and probe.exe, readable through Authenticated Users. To make one:
#   cd code\kit; $env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'; cargo build --release
#   mkdir C:\wrt-kit; copy target\release\*.exe C:\wrt-kit
# Tables, applications and timing need the full drivers: see code\README.md.
param([string]$Kit = 'C:\wrt-kit')

$launch = Join-Path $Kit 'launch.exe'
$probe = Join-Path $Kit 'probe.exe'
if (-not (Test-Path $launch) -or -not (Test-Path $probe)) { throw "launch.exe and probe.exe not found in $Kit" }

$repro = 'C:\wrt-repro'
$docs = Join-Path $env:USERPROFILE 'Documents\wrt-repro'
$doc = Join-Path $docs 'doc.txt'
New-Item -ItemType Directory -Force $repro, $docs | Out-Null
Set-Content -Path $doc -Value 'reproduce test file' -Encoding ascii

$Groups = 'Users,Everyone,INTERACTIVE'
$NoLogon = 'Users,Everyone,RESTRICTED'
$AppSid = 'S-1-5-21-1111111111-2222222222-3333333333-4002'   # made up on purpose

function Run-Under([string[]]$Recipe, [string[]]$Command) {
    # One JSON object per line from launch.exe and probe.exe. Native stderr is not used by either.
    $lines = & $launch @Recipe --wait 20000 --cwd $Kit -- @Command
    $lines | Where-Object { $_ -match '^\s*\{' } | ForEach-Object { try { $_ | ConvertFrom-Json } catch {} }
}

function Exit-Code($rows) {
    $w = $rows | Where-Object { $_.launch -eq 'waited' } | Select-Object -First 1
    if ($w) { $w.exit_code } else { 'no exit reported' }
}

function Show($finding, $what, $expected, $got) {
    $mark = if ("$got" -eq "$expected") { 'same' } else { 'DIFFERENT' }
    '{0,-4} {1,-60} measured {2,-14} now {3,-14} {4}' -f $finding, $what, $expected, $got, $mark
}

function Check($rows, $check, $arg) {
    $r = $rows | Where-Object { $_.check -eq $check -and ($null -eq $arg -or $_.arg -eq $arg) } | Select-Object -First 1
    if ($null -eq $r) { 'not run' } elseif ($r.ok) { 'ok' } else { "error $($r.err)" }
}

try {
    # F1: the recipe in the spec stops every program from starting
    foreach ($low in @($false, $true)) {
        $a = @('--disable', $Groups); if ($low) { $a += '--low' }
        Show F1 "probe under the spec's recipe, low=$low" '0xC0000022' (Exit-Code (Run-Under $a @($probe, 'token')))
    }
    # F2: which group does it
    Show F2 'disable only Everyone' '0xC0000022' (Exit-Code (Run-Under @('--disable', 'Everyone') @($probe, 'token')))
    Show F2 'disable only Users' '0xC0000135' (Exit-Code (Run-Under @('--disable', 'Users') @($probe, 'token')))

    # F3 and F4: with a warm-up the recipe starts, then drops it. The user file stays readable unless the user SID goes too.
    $r = Run-Under @('--disable', $Groups, '--warmup', 'rsa') @($probe, 'revert', "read:$doc", 'read:C:\Windows\win.ini')
    Show F3 'R1 after dropping warm-up: read a Documents file' 'ok' (Check $r 'read' $doc)
    Show F3 'R1 after dropping warm-up: read win.ini' 'error 5' (Check $r 'read' 'C:\Windows\win.ini')
    $r = Run-Under @('--disable', "$Groups,USER", '--warmup', 'rsa') @($probe, 'revert', "read:$doc")
    Show F4 'R3 after dropping warm-up: read a Documents file' 'error 5' (Check $r 'read' $doc)

    # F5: an ordinary program never drops the warm-up, so it is not confined
    $r = Run-Under @('--disable', "$Groups,USER", '--warmup', 'rsa') @($probe, "read:$doc", "write:$doc")
    Show F5 'R3 warm-up kept: read the Documents file' 'ok' (Check $r 'read' $doc)
    Show F5 'R3 warm-up kept: write the Documents file' 'ok' (Check $r 'write' $doc)

    # F6: Low only: reads pass, writes do not
    $r = Run-Under @('--low') @($probe, "read:$doc", "write:$doc")
    Show F6 'Low only: read' 'ok' (Check $r 'read' $doc)
    Show F6 'Low only: write' 'error 5' (Check $r 'write' $doc)

    # F7: a Low process kills a process of the same user
    $victim = Start-Process -FilePath $probe -ArgumentList 'sleep:30000' -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 300
    $r = Run-Under @('--restrict', 'Users,Everyone,LOGON,RESTRICTED', '--low') @($probe, "kill:$($victim.Id)")
    Start-Sleep -Milliseconds 300
    Show F7 'X2 kills a normal process of the same user' 'dead' $(if ($victim.HasExited) { 'dead' } else { 'alive' })
    if (-not $victim.HasExited) { Stop-Process -Id $victim.Id -Force }

    # F7: without the logon SID it cannot
    $victim = Start-Process -FilePath $probe -ArgumentList 'sleep:30000' -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 300
    $r = Run-Under @('--restrict', $NoLogon, '--low', '--dacl-fix') @($probe, "kill:$($victim.Id)")
    Start-Sleep -Milliseconds 300
    Show F7 'X4D cannot kill it' 'alive' $(if ($victim.HasExited) { 'dead' } else { 'alive' })
    if (-not $victim.HasExited) { Stop-Process -Id $victim.Id -Force }

    # F8: without the logon SID the token needs a default DACL fix
    Show F8 'X4 whoami' '0x00000001' (Exit-Code (Run-Under @('--restrict', $NoLogon, '--low') @('C:\Windows\System32\whoami.exe')))
    Show F8 'X4D whoami' '0x00000000' (Exit-Code (Run-Under @('--restrict', $NoLogon, '--low', '--dacl-fix') @('C:\Windows\System32\whoami.exe')))

    # F9: certificate keys
    $key = 'reg:HKLM\SOFTWARE\Microsoft\SystemCertificates'
    $r = Run-Under @('--disable', $Groups, '--warmup', 'rsa') @($probe, 'revert', $key)
    Show F9 'R1 reads the HKLM certificate key' 'error 5' (Check $r 'reg')
    $r = Run-Under @('--restrict', $NoLogon, '--low', '--dacl-fix') @($probe, $key)
    Show F9 'X4D reads the HKLM certificate key' 'ok' (Check $r 'reg')

    # F10, F11: WinHTTP, DPAPI and the credential store under the best recipe, against Low only
    $r = Run-Under @('--restrict', $NoLogon, '--low', '--dacl-fix') @($probe, 'tcp:www.microsoft.com:443', 'https:www.microsoft.com', 'dpapi', 'credcount')
    Show F10 'X4D raw TCP to port 443' 'ok' (Check $r 'tcp')
    Show F10 'X4D WinHTTP HTTPS' 'error 5' (Check $r 'https')
    Show F11 'X4D DPAPI' 'error 5' (Check $r 'dpapi')
    Show F11 'X4D CredEnumerate' 'error 5' (Check $r 'credcount')
    $r = Run-Under @('--low') @($probe, 'dpapi', 'credcount')
    Show F11 'Low only: DPAPI' 'ok' (Check $r 'dpapi')
    Show F11 'Low only: CredEnumerate' 'ok' (Check $r 'credcount')

    # F13: a made-up SID works as a principal through the API, not through icacls
    $d = Join-Path $repro 'region'
    New-Item -ItemType Directory -Force $d | Out-Null
    Set-Content -Path "$d\f.txt" -Value 'x' -Encoding ascii
    & icacls $d /grant "*${AppSid}:(OI)(CI)M" 2>$null | Out-Null
    Show F13 'icacls grants a made-up SID (exit code)' '1332' $LASTEXITCODE
    $acl = Get-Acl $d
    $rule = New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($AppSid)), 'Modify', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
    Set-Acl $d $acl
    $r = Run-Under @('--restrict', "$NoLogon,$AppSid", '--dacl-fix') @($probe, "read:$d\f.txt", "read:$doc")
    Show F13 'XA reads its granted folder' 'ok' (Check $r 'read' "$d\f.txt")
    Show F13 'XA reads a Documents file' 'error 5' (Check $r 'read' $doc)

    # F15: job object kills the whole tree
    $r = Run-Under @('--close-after', '2500') @($probe, 'chain:1:90000')
    Show F15 'job closed: processes left alive' 0 ((Get-CimInstance Win32_Process -Filter "Name='probe.exe'" | Where-Object { $_.CommandLine -match 'chain:' }).Count + 0)
}
finally {
    Remove-Item -Recurse -Force $repro, $docs -ErrorAction SilentlyContinue
}
