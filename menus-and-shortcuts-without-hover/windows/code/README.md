# menus-and-shortcuts-without-hover — Windows kit

The Windows round of the brief: Tasks 1–5 and Q1–Q5, through UI Automation only. The Linux round (AT-SPI) is in `../linux/` (F1–F10).

**Status: not yet run on Windows.** Written on Linux on 2026-11-21 and passes `py_compile`. It reuses the UIA calls from `clicking-without-the-mouse/windows/code/cwm_tool.py`, which did run on this laptop. Element names and roles are guesses for Win11 Notepad (WinUI), LibreOffice, Explorer's new context menu, VS Code and Settings. Start with `inspect`, which shows the real names, and fix the targets from what it prints. Write each fix in `NOTES.md`.

## What is here

| File | What |
|---|---|
| `uia.py` | `ExpandCollapse.Expand`, `Invoke`, `SelectionItem.Select`, `SetFocus`, `IUIAutomationElement3.ShowContextMenu` (UIA's only right-click equivalent), and the `AcceleratorKey`, `AccessKey` and legacy `KeyboardShortcut` and `State` fields. `AutoSetFocus` is off, after clicking-without-the-mouse |
| `run_msh.py` | `inspect`, `table`, `shortcuts`, `returntab` |
| `pages/` | `form.html` (Category select) and `hover.html` (CSS, off-screen and JS hover menus), the same as on Linux |
| `wapps.py`, `winput.py` | windows, known folders, the pointer read |

## Run

```powershell
pip install psutil comtypes
python run_msh.py machine
python run_msh.py inspect notepad      # then calc, vscode: Task 1, items closed vs open
python run_msh.py table 1              # one trial per target, to fix names first
python run_msh.py table                # 10 + 1 warm-up per target, ~10 min, leave the machine alone
python run_msh.py shortcuts            # Task 4 for Notepad and Calc, ~3 min
python run_msh.py returntab            # Task 5
```

| Target | Kind | Effect checked from outside |
|---|---|---|
| `notepad-saveas` | menu bar | a Save as window appears |
| `calc-format-cells` | menu bar, LibreOffice | Format Cells dialog |
| `explorer-rename` | context menu via `ShowContextMenu` | rename edit box appears (then Escape) |
| `calc-cell-insert` | context menu, LibreOffice | Insert Cells dialog |
| `vscode-recent` | Electron submenu | the recent quick pick lists `recent.txt` |
| `settings-dropdown` | WinUI combo box | Taskbar alignment value changes; **put back after every trial** |
| `chrome-select` | web `<select>` | the combo's value |
| `chrome-hover` | hover menus | the page's own "at: #…" text |
| `chrome-context` | web context menu | a new tab |

The pointer is read before and after every trial (`pointer_moved`). A few cleanup steps press Escape, and those are counted as setup, not as the measured action.

## Bringing results back

Copy `out/` to `../windows/data/`. The `shortcuts` listing has only menu item names. Write `../windows/findings-windows.md` like the Linux one: the target table, shortcut coverage and matcher score, Return and Tab, and findings on spec points 1–5.
