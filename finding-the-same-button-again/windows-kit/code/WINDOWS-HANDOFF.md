# Windows sitting — finding-the-same-button-again

Everything is unattended after step 3. The Linux results are in `../../linux/` for comparison.

1. **Main account**, in this repo folder: `git pull`, then
   `cd finding-the-same-button-again\windows-kit\code` and
   `powershell -ExecutionPolicy Bypass -File prepare_windows.ps1`.
   It needs LibreOffice 26.8.1, Rust with the MSVC target (Visual Studio Build Tools, as last time), Python, and the habit-test account. It builds `dumper.exe`, copies Python into `C:\fsb-run\python` (habit-test cannot run a Python installed under your profile), checks the fixtures, and fills `C:\fsb-run`.
2. Sign out, sign in as **habit-test**, and plug in the charger.
3. Run `powershell -ExecutionPolicy Bypass -File C:\fsb-run\run_windows.ps1`. **Don't touch the mouse or keyboard** until it prints FINISHED (about 15 minutes). The mouse moves by itself and never clicks. It also presses Alt+1 / Alt+2 in Calculator to switch between Standard and Scientific mode.
4. Sign back in to the main account. Copy `C:\fsb-run\out\` (or `C:\fsb-run\B-win-results.zip`) into `finding-the-same-button-again\windows\` in this repo, then commit and push. **Don't copy `snap\`**: it is large. Keep `rec\`, `results.jsonl`, `analysis.md`, `B-win-machine.txt` and `B-win-console.txt`.

What must match Linux: LibreOffice 26.8.1, the same fixtures (SHA256SUMS), windows at 0,0 sized 1100×900, the same 4 situations, and 8 elements per app fixed in `run_windows.ps1` (Windows equivalents of Linux's).

If an app is skipped, run only that app with `-Only sheet` (or calc, editor, files, settings). Its earlier data is moved to `out\old\`, never deleted.
