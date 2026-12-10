# Notes — files-and-clipboard-side-effects, Windows

Finished 2026-12-10. Read `findings-windows.md` first. `code/` is the kit from `../windows-kit/` plus the changes below.

## Changes made to the kit (all in `code/`)

- `winput.py`, `wapps.py` — safety guard shared with the other three kits: no key is sent while the person's own VS Code, terminal, Chrome or Edge window (processes that existed when the run started) is in front, and no click lands on one. Raises `Guarded`.
- `run_fcs.py` —
  - `front(h)` waits (up to 2 min) for the test window to be in front instead of sending keys elsewhere;
  - Notepad's saved tabs are moved aside for the Notepad and print stages and put back after (`NotepadAside`, which also puts back an aborted run's parked state);
  - test browsers (private profiles in this folder) left running by an earlier run are stopped before the run starts, and the test window is closed after;
  - LibreOffice: Export as PDF is found directly under File (26.8 has no "Export As" submenu); the "Non-standard file format" box is found as a new soffice window (empty title) and answered with Tab, Tab, Enter; timing starts at that Enter when it appears;
  - Chrome and Edge copy: focus is put on the page through UI Automation instead of F6 twice (F6 ended on a different element each repetition: Chrome copied nothing in 6 of 11);
  - print: the dialog is found as an `ApplicationFrameWindow` titled "… - Print" (Windows 11), and the Save dialog may belong to `explorer.exe`;
  - screenshot: the full-screen grey window is brought to the front before Win+Shift+S.

## What went wrong on the way (`data/invalid-rows/`; none used)

- **Stages started from a background shell did nothing in the browsers** (the run in a `( … &)` chain: 0 file events, 0 clipboard changes in all 11 repetitions of Chrome and Edge); the same stage started directly worked. Cause not found. All final data come from stages run in the foreground, except `machine`, `idle` and `terminal` (no input) and the first LibreOffice run.
- Leftover private-profile browsers counted as the person's own for the guard (see above).
- The person used the screen during some runs; the guard stopped them and the rows were set aside (`browser-second-disturbed`, `first-chain-bad`).
- LibreOffice `lo-second-nosave` and `lo-third-nosave`: no `.xlsx` was saved because the "Non-standard file format" box was never answered; the rows show a name probe only.
- Print `print-first-bad`: 11 refused repetitions (dialog not found); screenshot `screenshot-first-bad`: stopped by the guard.

## Not done

- **Win+V by eye** (F9): clipboard history was turned on by the person; the check through the API was done; the person did not report the eye check. The history still holds the test texts and screenshots; the person can clear it.
- Firefox, macOS.
- A second idle run, an idle run with real programs open.
- The experiment's status row and the brief in the team repo were not edited. To make the PR, branch from main, copy `findings-windows.md` into `experiments/files-and-clipboard-side-effects/`, merge with the Linux round first.

## Left on the machine

Test files in `Documents\fcs-test`; the screenshots the screenshot stage made were deleted by the stage; downloaded `report*.pdf` files in Downloads were created by the browser stages.
