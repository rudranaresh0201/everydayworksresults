# windows-restricted-token — handoff (2026-11-02, stopped mid-run)

Brief: `C:\Users\Rudra\everday-habit\experiments\windows-restricted-token\README.md` (team repo, main @ 5c09008).
Branch already created from main: `findings/windows-restricted-token` (nothing committed yet).

## Rules the user gave
- Branch from main, PR shaped like the recent merged ones (#11–#13): `experiments/<name>/findings-windows.md` + `data/windows/...` (raw jsonl, analysis.md, machine.txt).
- Do **not** edit the experiment status row in `experiments/README.md`, do not edit the brief, do not run findings-intake.
- Run unattended ("without my intervention"), on the main account. Commit/push only when the user asks.
- Also mirror results to the personal repo `C:\Users\Rudra\everydayworksresults\windows-restricted-token\windows\` when done.

## Where things are
- Code: `C:\Users\Rudra\exp-win\wrt\kit` (Rust, `windows-sys` 0.59). Build:
  `$env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'; cargo build --release` then copy `target\release\*.exe` to `C:\wrt-kit\`.
  - `C:\wrt-kit` is used because it is readable via `Authenticated Users` (C:\ root ACL), which stays enabled in every recipe.
- `launch.exe [--disable A,B] [--restrict A,B] [--low] [--dacl-fix] [--no-job] [--warmup plain|rsa] [--wait MS] [--close-after MS] [--cwd DIR] -- cmd...`
  - SID names: Users, Everyone, INTERACTIVE, AuthUsers, USER, LOGON, RESTRICTED, ALLGROUPS, or S-1-...
  - `--warmup`: Chromium-style. The first thread impersonates a full token (`rsa` = restricted-same-access) while DLLs load. The child must call probe `revert`.
  - Prints JSON lines. The job is kill-on-close; launcher exit kills the tree.
- `probe.exe` checks (one JSON line each): token, thread, revert, objdir:\KnownDlls, read:, write:, create:, list:, proc:PID, reg:HKLM\.., regwrite:, certstore:ROOT, https:host, pipe:name, dll:path, sample:listfile, inspect:PID, spawn:, spawnbreak:, chain:N:MS, sleep:.
  - **Not built yet:** probe.rs has new checks hread:/hwrite: (inherited handle = broker test), dpapi, credcount. Build before use.

## Findings so far (machine: HP 14, Core Ultra 5 125H, 8 GB, Windows 11 Home 10.0.26200; user is a filtered admin)
1. **The spec's recipe does not let any program start.** R1–R4 (and "all groups + user" Low) kill every process during loading, in ~10 ms, exit 0xC0000022 (STATUS_ACCESS_DENIED). That covers probe.exe, cmd.exe, whoami.exe and PING.EXE. `--dacl-fix` (default DACL = logon SID + SYSTEM + user) does not help.
2. **The cause is disabling `Everyone`.** Disabling one group at a time (`cmd /c exit 3`, both Medium and Low): only `Everyone` gives 0xC0000022; USER, INTERACTIVE, AuthUsers or Users alone start fine.
   - With Everyone deny-only, `NtOpenDirectoryObject(\KnownDlls)`, `NtOpenSection(\KnownDlls\kernel32.dll / user32.dll)` and `\BaseNamedObjects` all return 0xC0000022.
   - `\Sessions\1\BaseNamedObjects` still opens.
3. **Disabling `Users` breaks DLL loading.** System32 files (winhttp.dll, bcryptprimitives.dll, dbghelp.dll, and the System32 folder itself) grant read only to TrustedInstaller, SYSTEM, Administrators, Users and the two ALL APPLICATION PACKAGES SIDs.
   - With Users disabled: probe.exe exits 0xC0000135 (DLL not found), `read:C:\Windows\win.ini` gives 5, `dll:dbghelp.dll` gives 5.
   - cmd.exe survives because it imports only KnownDLLs.
4. **`Authenticated Users` (S-1-5-11) stays enabled** under the spec's recipe; the spec never names it. Other groups also stay enabled: LOCAL, CONSOLE LOGON, This Organization, Local account, NTLM, the logon SID, and the machine "None" group (-513) plus docker-users (-1003).
   - The C:\ root grants Authenticated Users Modify, so a confined process can create folders in C:\.
5. **Low integrity alone** (no SIDs disabled): cmd, whoami and probe start and read win.ini. Aside: PING at Low prints "General failure".
6. **X2 = Chromium-style restricting SIDs** (`--restrict Users,Everyone,LOGON,RESTRICTED --low`, nothing deny-only) starts programs without help.
   - Works: cmd, reading win.ini, loading dbghelp.dll.
   - Denied (5): a user file under Desktop\habit, and creating a file in %USERPROFILE%\AppData\LocalLow (user-SID-only ACL, so the restricting check fails).
   - This is the candidate working recipe.
7. **X1** (disable Everyone, INTERACTIVE, AuthUsers, USER; keep Users; Low) still fails with 0xC0000022, because of Everyone.
8. **Warm-up works.** Under R1 and R4 with `--warmup rsa` or `plain`, `thread` shows level Impersonation. After `revert`, win.ini gives 5 and dbghelp gives 5. So the brief's file/process/registry checks CAN be measured for R1–R4 this way. Anything the program loads later (e.g. schannel for HTTPS) will still fail.
9. Store Notepad 11.2607.14.0 is installed; `C:\Windows\System32\notepad.exe` is the 360 KB stub. LibreOffice is at `C:\Program Files\LibreOffice`. Neither was running at the start.

## Next steps
1. Build probe. Write `run_matrix.py` (reuse helpers from `C:\Users\Rudra\exp-win\whd\whdlib.py`: PROTECTED snapshot, kill_new, wait_idle, and notepad_aside/restore from run_windows.py, which renames Notepad's TabState/WindowState aside).
2. **Targets:**
   - `Documents\wrt-test\doc.txt`
   - `C:\Users\Public\wrt-test\public.txt`
   - `C:\wrt-test\locked\` (icacls /inheritance:r, user SID only)
   - a normal Notepad PID and a "daemon stand-in" (probe sleep, unconfined)
   - registry keys: HKLM / HKLM Policies / HKCU `SystemCertificates`, HKLM `EnterpriseCertificates`
   - certstore ROOT/CA/MY, https www.microsoft.com
   - %TEMP%, LocalLow, %APPDATA% and %LOCALAPPDATA% create
   - regwrite HKCU\Software\wrt-test and HKCU\Software\AppData\LowRegistry\wrt-test
   - a named pipe with default DACL
   - inherited-handle read/write, dpapi, credcount
   - a profile sample (counts per top folder only, never names)
3. **Recipes:**
   - The brief's R0–R4: record the startup result without warm-up, then the full checks with `--warmup rsa` + `revert`.
   - Extras: L (Low only), X2, and X3 (disable INTERACTIVE, AuthUsers, USER; keep Everyone and Users; Low).
4. **Apps:** Notepad and LibreOffice under each recipe.
   - Record: does it start, which process/token hosts the window (`inspect`), is it in the job.
   - Check whether the Store Notepad stub hands off to a process outside the job.
   - Open/save: LibreOffice via `soffice --headless --convert-to` with a test profile in %APPDATA%\wrt-test; Notepad via UIA (`whd\uia_tool.py`).
5. **Task 5:** 100k-file tree under C:\wrt-test\tree; time `icacls /grant *SID:(OI)(CI)R` and `/remove` (3 repetitions). Count the files in the real %LOCALAPPDATA% and %APPDATA% (read-only) and extrapolate.
6. **Task 6:** `probe chain:2:60000` + spawn notepad under the job, `--close-after`, check what survives; also spawnbreak (expect 5).
7. Q (spec point 3, bullet 3): a Low helper opening a Medium confined app (OpenProcess + UIPI).
8. **Write-up:** findings-windows.md (FINDINGS-TEMPLATE shape, labels Confirms/Contradicts/Spec silent/Number) + data/windows/. Clean up C:\wrt-test, C:\wrt-kit, HKCU\Software\wrt-test, LocalLow test files.
