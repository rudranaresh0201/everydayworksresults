# Notes — menus-and-shortcuts-without-hover, Windows

Finished 2026-12-10. Read `findings-windows.md` first. `code/` is the kit from `../windows-kit/` plus the changes below.

## Changes made to the kit

- `winput.py` — safety guard (shared with the other three kits): no key is sent while one of the person's own VS Code, terminal, Chrome or Edge windows (processes that existed when the run started) is in front, and no click lands on one. Raises `Guarded`. The Claude terminal runs inside the person's own VS Code.
- `wapps.py` — `key_to(h, vk)` sends a key only if `h`'s process owns the foreground; the foreground workaround uses an unassigned key instead of Alt.
- `run_msh.py` —
  - all Escape/Ctrl+Tab/Ctrl+W cleanup keys go through `key_to`;
  - searches are restricted to the test instance's pid for VS Code and Chrome, never the person's windows; VS Code is found by its test file `recent.txt`, never by "Visual Studio Code";
  - Notepad's saved tabs are moved aside for the run and put back after;
  - `close_test_chrome()` closes the private-profile Chrome windows at the end;
  - Explorer target is `rename-me` (extension hidden); LibreOffice window wait 120 s; `calc-cell-insert` falls back to the sheet `Table` and records `menu_items` and `item_patterns`.

## Known flaw in the data

- `calc-cell-insert` rows say `opened: true, menu_seen: true`. They are wrong: the "Insert" found was the menu bar's, and `menu_items` in the same rows shows only menu bar names (System, File, Edit, …). Nothing opened. The findings state this. The kit should require the item to be inside a popup window, not the main window.

## What went wrong on the way (`data/invalid-rows/`; none used)

- First pass with one trial per target: Explorer and Calc names wrong (`first-pass-names/`).
- The table's Chrome and Calc rows were spoiled by (1) the person using the screen and (2) a test Chrome left open by the first pass, which the next run's guard treated as the person's own Chrome. Fixed by closing it and adding `close_test_chrome()`. Reruns are in `data/table.jsonl`.
- `shortcuts` and `returntab` did not start in the chained run because a test LibreOffice was still open; they were run on their own afterwards.

## Not done

- **VS Code File → Open Recent**: the person's VS Code was waiting to finish an update, which blocks a second copy (F6). Rerun `python run_msh.py inspect vscode` and `table 10 vscode-recent` after the update.
- LibreOffice context menu on a selected cell by keyboard.
- No other language, no keyboard layout variants, no secondary monitor.
- The experiment's status row and the brief in the team repo were not edited. To make the PR, branch from main, copy `findings-windows.md` into `experiments/menus-and-shortcuts-without-hover/`, merge with the Linux round first.
