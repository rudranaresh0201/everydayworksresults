# accessibility-tree-first-look: plan and notes

Branch `exp/accessibility-tree-first-look` (never merged), worktree `~/projects/habit/wt-ax`.

## Prior evidence from rudranaresh0201/computer-use (a hypothesis, not data for this experiment)

- `perception/uia.py` walks UIA with pywinauto, one property per call, capped at depth 12 / 400 elements.
- Journal 2026-07-16: at depth cap 6, Paint's (WinUI3) ribbon controls were cut off. They sit at depth 7–8, chrome at 2–4. That suggests the spec's depth-8 cap (point 5) may be tight. Q4 measures it fresh.
- Lessons carried over:
  - focus can be stolen mid-run (36% of one dataset was mislabelled), so every snapshot records which window it walked and the runner refuses on a mismatch;
  - Settings' home page shows the account name and Wi-Fi name, and Notepad restores old tabs, so use the habit-test account, Settings on Display, and Notepad with a fresh tab only;
  - UIA reports controls hidden behind flyouts with valid boxes (matters for the "off-screen" pruning rule: off-screen is not the same as covered);
  - elevated apps cannot be read from an unelevated process (UIPI).

## Plan

Order: Linux X11 (Openbox via startx) → Linux Wayland (if time) → one Windows sitting → findings → PR. macOS: not measured.

| Phase | What | Who | Done when |
|---|---|---|---|
| 0 | Setup: LibreOffice (same version on Linux and Windows, from libreoffice.org), habit-test account, fixture files (1,000×10 .ods, 15 Documents items, 3-line text), machine record | user runs sudo commands, I write fixture scripts | `fixtures/` + checksums exist |
| 1 | Task 1 on Linux: Accerciser, 3 elements × 5 apps, + LibreOffice Calc button / field / label | user inspects, I teach and fill the table | Linux column of the table |
| 2 | Task 2: Rust dumper, Linux (AT-SPI, `atspi` crate), built in steps: root → children → whole tree | I write, user can explain every `CLOCK` line | JSON matches the spec's shape |
| 3 | Task 4 on Linux: runner, 5 apps × (1 warm-up + 10), plugged in | user clicks each app once, script does the rest | `data/A-lx-*.jsonl` |
| 4 | Task 6 analysis script (Python, OS-independent): depth of actionable nodes, spec's 4 pruning rules, JSON / gzip size | I write | runs on Linux data |
| 5 | Windows sitting: Task 1 column (Accessibility Insights), Task 3 port (UIA), Task 4, Task 5 batching (cache request), **using our runner only**, raw output zipped | user runs one script | `data/A-win-*.jsonl` |
| 6 | findings.md (8 spec statements + point-3 verdict), 2–3 dumps in data/, PR draft | I write, user commits | PR opened |

## Rules that make it hold up

- **One harness everywhere.** The Windows numbers must come from this branch's dumper and runner, with raw per-snapshot output. That was the weak point of speech-to-text-speed.
- **Same inputs everywhere.** Same LibreOffice version (**26.8.1**, from libreoffice.org), same fixture files, same app states as the brief's table. No USB stick: on Windows, download LibreOffice 26.8.1 directly, get the code by pulling this branch, and run `python make_fixtures.py <dir>` there. Its `SHA256SUMS` must match Linux's (the script is byte-reproducible).
- **Timing:** monotonic clock (`Instant`), marked `CLOCK`; the walk only, file writing timed separately; 1 warm-up discarded, then 10 snapshots of the same window in one process; median, p10, p90, min, max; the cold first snapshot recorded separately.
- **Machine and state in every record:** OS + version, session type, power (AC/battery + profile), app version, window title + PID.
- **Errors never stop a walk:** count and record failed properties and vanished nodes per snapshot.
- **Window identity checked on every snapshot:** if the title/PID changes between snapshots, stop and say so.
- **Plugged in** for every counted run.
- **Privacy:** dumps that go into data/ come from habit-test only; text values in the editor are the fixed fixture lines.

## Task 1, Linux column (A-lw, Wayland, own account, 2026-10-24; read with `inspect_three.py`, same AT-SPI calls as Accerciser)

Toolkits: GNOME apps GTK 4.22.4; LibreOffice 26.8.1 uses GTK 3.24.52. Node counts here are a first look, not measurements.

| App | Nodes / max depth | Button | Text field | Label |
|---|---|---|---|---|
| calc (gnome-calculator) | 106 / 15 | `button` "Backspace", depth 10, actions [click], id `backspace_button` | `text` "", depth 11, 7 actions (clipboard.copy, text.clear, menu.popup…), id `source_view` | `label` "C", depth 13, 8 clipboard/link actions, no id |
| editor (gnome-text-editor) | 85 / 24 | `button` "Open", depth 16, **no actions**, id `open_menu_button` | `text` "", depth 22, value = the 3 lines, ~15 actions (buffer.delete-line, page.zoom-in…) | `label` "Open", depth 23, id `___object_16___` (auto-generated) |
| files (Nautilus) | 208 / 27 | `button` "Back", depth 22, [click], id `back_button` | none visible in this state | `label` "Home", depth 27 |
| settings (gnome-control-center) | 203 / 27 | `button` "Wi-Fi" (sidebar row), depth 14, **no actions**, no id | none visible | `label` "Wi-Fi", depth 16 |
| sheet (LibreOffice Calc) | 2,037 without cells / 17 | `toggle button` "Bold", depth 6, [press], no id | Name Box: `combo box` "" (id `box`) → `text` "", depth 13, value "A1", [activate] | cell A1: `table cell` "A1", depth 8, value "1824", no actions |

First observations:
- **GTK4 is deep.** Clickable buttons sit at depth 10–22, and trees reach 24–27 levels in apps with 85–208 nodes. The spec's depth-8 cap only applies past 10,000 nodes, so it would not fire on these, but any GTK4 window that crossed 10,000 would lose every button.
- **"Has an action" is not the same as "clickable".** Some GTK4 buttons expose no action at all (menu button, sidebar row), and every GTK4 label exposes clipboard/link actions. Task 6 needs a defined press-like set (click, press, push, activate, toggle, invoke) plus roles, decided before looking at the data.
- **Automation ids:** GTK4 gives builder ids (`backspace_button`) but also auto ids (`___object_16___`) that will not be stable. LibreOffice gives almost none.
- **LibreOffice's sheet reports 2,147,483,647 children** (`manages descendants`). A naive walker never finishes; cells are reached through the Table interface instead. Of the 2,037 other nodes, about 1,440 are items in closed menus and 292 are separators.
- The toolbar "Bold" (toggle button, depth 6) is a different node from the Format menu's "Bold" (check menu item, depth 7–8). Name alone does not identify it.

## Task 2 status (2026-10-24)

- `dumper/` (Rust, `atspi` 0.30 / zbus 5.19): frontmost window or `--app NAME`; depth-first walk, one property per D-Bus call (zbus property cache OFF, so nothing is served locally); stops at "manages descendants" grids; counts failed calls; JSONL per snapshot + last tree as JSON in the spec's flat shape + `role_norm`.
- Rough first look (Wayland, own account, ON BATTERY, not data): calc 106 nodes / 160–230 ms; editor 109 / 115–225 ms; files 228 / 300 ms; settings 194–197 / 240–265 ms; sheet 2,037–2,045 / 1.9–4.2 s. gzip 5–10% of JSON. Serialisation 0.1–2.5 ms.
- ~~Wayland gives no screen coordinates~~ **Corrected after the first X11 run: it is GTK4, not Wayland.** GTK4 apps answer 0,0 for every element in *screen* coordinates on X11 too, but correct *window-relative* positions; LibreOffice (GTK3) answers both. The dumper now records window-relative bounds on Linux.
- Action names come back localised and capitalised ("Click"); the analysis lower-cases them.
- `run_linux.sh` dry-run passed (all 5 apps start fresh, are read, are closed). Bug found and fixed: `pkill -x` missed apps because Linux cuts process names at 15 characters.
- X11 sitting: TTY login as habit-test, `startx /var/tmp/ax-run/x11-session.sh` (Openbox + an xterm running `go.sh`). Kit staged in /var/tmp/ax-run (cleared on reboot; rebuild from code/ if so).
- Plugged-in dry run (own account, Wayland): calc 98 ms, editor 54, files 148, settings 121, sheet 901 ms: about half the battery times. Power state matters as much as anything measured.

## X11 runs

- **v1 (13:31, superseded, kept in /var/tmp/ax-run/out-v1-superseded):** all 5 apps, plugged in, habit-test, 0 failed calls. Two problems: GTK4 bounds all 0,0 (screen coordinates), and the sheet opened "(read-only)" because habit-test could not write the fixture file. Medians: calc 69 ms / 106 nodes, editor 48 / 85, files 105 / 174, settings 107 / 173, sheet 826 / 1,931 (read-only window).
- **v2:** window-relative bounds, writable copies in ~/ax-work. Pending.
- **v2 (13:5x, the Linux X11 data):** window-relative bounds (106/106 calc), writable copies, 0 failed calls, all windows active, AC. Medians: calc 64.6 ms / 106 nodes, editor 64.1 / 109, files 100.9 / 174, settings 99.2 / 173, sheet 894.5 / 2,025. In data/A-lx-x11-*.

## Task 6 and Windows (2026-10-24)

- `analyze.py` writes `data/analysis.md` (size/speed, Q3, depth + cap, pruning strict/lenient, JSON/gzip, batching). Definitions fixed in its docstring before analysing.
- Linux results: every clickable node in the 4 GNOME apps is deeper than 8 (calc 10–14, files 17–25); sheet 193 of 617. Spec pruning: GNOME 0–31% removed, no clickable lost; sheet 51% (strict) / 89% (lenient), removing 587 clickable items of CLOSED menus (bounds −2^31, 1×1). Wording in findings: they are not clickable until the menu opens; spec silent on whether that counts. gzip 5–11%.
- `dumper/src/windows.rs`: UIA, modes plain / cache (one request per node) / cachetree (one request for the subtree), views control / raw; guards (20k children per node, 200k nodes, 120 s, grids > 10k cells not expanded). Compiles for x86_64-pc-windows-msvc (cargo check); NOT run yet. No mingw here, so the exe is built on Windows.
- `prepare_windows.ps1` (main account) + `run_windows.ps1` (habit-test) + `WINDOWS-HANDOFF.md` (what must match Linux). PowerShell untested (no pwsh on Linux).
