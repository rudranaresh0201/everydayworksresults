# Windows results — windows-restricted-token (IN PROGRESS)
Partial round, 2026-11-02, Windows 11 Home 10.0.26200. Stopped partway through; the brief's matrix, the apps, the timing test and the job test are not done yet.

**Main result so far: the spec's recipe stops every program from starting.** It disables `Users`, `Everyone` and `INTERACTIVE` (R1–R4). Under it, every process dies while loading with 0xC0000022, including `cmd.exe`.
- Disabling `Everyone` blocks `\KnownDlls`.
- Disabling `Users` blocks the System32 DLLs (0xC0000135).
- Chromium-style restricting SIDs (Users, Everyone, logon SID, RESTRICTED; Low integrity) let programs start while hiding the user's own files.

What's here:
- `NOTES.md`: the findings so far (1–9) and the remaining steps, written as a handoff.
- `code/`: `launch.exe` (restricted token + Low + kill-on-close job, optional Chromium-style warm-up) and `probe.exe` (access checks, one JSON line each). No built binaries.
  - The last probe additions (hread/hwrite, dpapi, credcount) have not been compiled yet.
