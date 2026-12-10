# Notes — files-other-programs-hold, Windows

Finished 2026-12-10. Read `findings-windows.md` first. `code/` is the kit from `../windows-kit/` plus the changes below.

## Changes made to the kit (all in `code/`)

- `winput.py`, `wapps.py` — safety guard shared with the other three kits: no key is sent while the person's own VS Code, terminal, Chrome or Edge window (processes that existed when the run started) is in front, and no click lands on one. Raises `Guarded`.
- `run_fhold.py` —
  - VS Code processes that existed at start are never closed (`kill_app` only closes new ones); the "close VS Code first" guard no longer refuses because of the person's own VS Code, which hosts the Claude terminal;
  - `FHOLD_SKIP=vscode` leaves a program out (used, because a second VS Code cannot start while an update is pending);
  - LibreOffice's "Non-standard file format" box (empty title, no default button) is answered with Tab, Tab, Enter in `do_save`;
  - Notepad's saved tabs are moved aside for the run and put back after (an aborted run's parked state is restored first).

## What went wrong on the way (`data/invalid-rows/`; none used)

- First `saves` run: LibreOffice's 8 saves changed nothing because the "Non-standard file format" box was never answered (`saves-lo-unanswered-box.jsonl`). The Notepad rows from that run are kept; the LibreOffice rows come from the rerun.

## Not done

- **Excel and Word**: not installed.
- **VS Code**: a second copy cannot start while the person's own VS Code is waiting to finish an update. Rerun after the update with `python run_fhold.py apps` and `saves` (without `FHOLD_SKIP`).
- **`online`** (OneDrive placeholder read, Q4): optional; it uploads a 1 MB test file to the person's OneDrive and needs Airplane mode switched by hand. The person chose to skip it. Documents is not inside OneDrive on this machine either.
- SMB share, ReFS, a second LibreOffice program (Writer).
- The experiment's status row and the brief in the team repo were not edited. To make the PR, branch from main, copy `findings-windows.md` into `experiments/files-other-programs-hold/`, merge with the Linux round first.

## Left on the machine

Test files in `Documents\fhold-test`.

## Privacy

The raw probe lines in `data/noise-*.raw.jsonl` were redacted of the home path (`~`) when copied here. The hostname and user name do not appear in the data.
