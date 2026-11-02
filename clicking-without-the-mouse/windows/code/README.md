# Code — clicking-without-the-mouse, Windows

Python 3.11 with `comtypes`, `psutil` and `pywin32`. The brief asks for Rust; this calls the same UI Automation COM interfaces from Python.

Run these on a machine you can leave alone. They take over the screen, switch virtual desktops and lock the screen. Test files go in `C:\cwm-test`. They refuse to start if Calculator or Notepad is already open, because they close Calculator and move Notepad's session folders aside and back.

`run_cwm.py` and `run_vscode.py` expect `cdp.py` in `..\whd\`, and `run_vscode.py` expects a private VS Code copy in `..\whd\vscode-copy\`. Here `cdp.py` sits beside the scripts, so change the `sys.path` line in `run_cwm.py` or copy it there.

| Script | What it does |
|---|---|
| `cwm_tool.py` | The brief's program: `press`, `setvalue`, `toggle`, `read`, `save`, `menu`, `speed`, `dump` on any app's windows. `--no-autofocus` turns off `AutoSetFocus`. Records pointer, foreground and focus before and after |
| `run_cwm.py` | The stages: `smoke`, `matrix [situations]`, `speed`, `tricky`, `asleep`, `locked` |
| `run_treeprobe.py`, `run_treeprobe_child.py` | Counts the tree through several routes, retrying for 15 s |
| `run_desktop_tree.py` | Samples the tree on another virtual desktop, guarded so a sample counts only if the window is away |
| `run_asleep_tree.py` | Tree counts with the display on, off, and on again |
| `display_probe.py`, `display_probe2.py` | Does the display go off, with no app and with each app alone? |
| `run_vscode.py` | Presses real buttons in a scratch VS Code profile and compares the tree |
| `run_locked2.py` | Which lock checks see the lock; acts while locked with the display off; starts apps while locked. Waits for an idle machine |
| `run_locked3.py` | Opens all apps with the display on, locks, and acts with the display off. It first tries Chrome with the display off, a row that typing spoiled here |
| `run_chrome_off.py` | Opens Chrome with the display off and no lock, acts, then wakes the display and counts again |
| `after_unlock.py` | Puts the Settings checkbox back after the password is entered |
| `make_data.py` | Builds `data/` from `out/`, with redaction and a leak scan |

## Which command gives which finding

| Finding | Command | Data |
|---|---|---|
| F1 | `python run_cwm.py locked` | `locked.jsonl`, `heartbeat.jsonl`, `winlogon-events.txt` |
| F2 | `python run_locked2.py` | `lock_routes.jsonl`, `heartbeat.jsonl` |
| F3 | `python run_cwm.py matrix minimised minimised-long`, `python run_treeprobe.py` | `matrix.jsonl`, `treeprobe.jsonl` |
| F4 | `python run_cwm.py matrix desktop`, `python run_desktop_tree.py` | `matrix.jsonl`, `desktop_tree.jsonl` |
| F5 | `python run_cwm.py matrix minimised` | `matrix.jsonl` |
| F6 | `python run_cwm.py asleep`, `python run_asleep_tree.py`, `python display_probe2.py` | `asleep.jsonl`, `asleep_tree.jsonl`, `display_probe.jsonl` |
| F7 | `python run_cwm.py matrix behind` | `matrix.jsonl` |
| F8 | `python run_cwm.py matrix desktop` | `matrix.jsonl` |
| F9 | `python run_cwm.py asleep`, `python run_locked2.py` | `asleep.jsonl`, `locked2.jsonl`, `power-events.txt` |
| F10 | Not re-run, on purpose: it stopped the machine | `power-events.txt` |
| F11 | `python run_locked3.py`, `python run_chrome_off.py`, `python run_locked2.py` | `locked3.jsonl`, `chrome_off.jsonl`, `locked2.jsonl` |
| F12 | Every stage above | `analysis.md` |
| F13 | `python run_cwm.py tricky`, `python run_vscode.py` | `tricky.jsonl`, `vscode.jsonl` |
| F14 | `python run_cwm.py speed` | `speed.jsonl` |
| F15 | `python run_locked2.py` | `locked2.jsonl`, `after_unlock.jsonl` |
| F16 | `python run_cwm.py matrix`, `python run_cwm.py tricky` | `matrix.jsonl`, `tricky.jsonl` |
| F17 | `python run_vscode.py` | `vscode.jsonl` |

Data files are under `data/raw/`. Lock and unlock times come from the Winlogon operational log, and power events from Kernel-Power 506 and 507 in the System log.

These scripts change one real setting for a moment: the Settings checkbox "Show recently added apps", which they read and put back. Change `Settings.box` if you would rather use another harmless one. `original` is hard-coded to on, the state on the test machine. Check yours first.
