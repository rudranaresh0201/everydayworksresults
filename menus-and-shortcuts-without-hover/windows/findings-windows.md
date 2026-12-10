# Findings — menus-and-shortcuts-without-hover, Windows round

**Who:** Rudra, run by Claude Code (2026-12-10)
**Code:** `code/` here (the kit from `windows-kit/` with the changes in `NOTES.md`).
**Status:** findings written, Windows only. **VS Code was not tested** (F6). macOS and Linux are not in this folder; the Linux round is in `../linux/`.

**What this round is.** The brief's Tasks 1 to 5 through UI Automation only (`comtypes`, the same COM interfaces a Rust client would call): `ExpandCollapse.Expand`, `Invoke`, `SelectionItem.Select`, `SetFocus`, `IUIAutomationElement3.ShowContextMenu`, and the `AcceleratorKey`, `AccessKey` and legacy `KeyboardShortcut` properties. The brief asks for Rust; Python was used, as in `clicking-without-the-mouse`. `AutoSetFocus` is off. Every trial read the pointer with `GetCursorPos` before and after and checked the result from outside the call (a window appearing, the page's own text, the setting's value, a rename box). 10 trials per target after one warm-up that is not counted.

**What it is not.** The main account, with the person's own VS Code, Chrome and Edge open; not a `habit-test` account. No second language. No keyboard-layout variants.

---

## Machine

| Label | OS and exact version | CPU | RAM | Notes |
|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9974 | Intel Core Ultra 5 125H | 7.5 GB | 1920×1080 at 150 %. Notepad 11.2609.11.0 (WinUI), LibreOffice 26.8.1.1, Chrome 157.0.8103.79, Settings (WinUI), Explorer (Windows 11 context menu). Python 3.11.9. |

---

## Short answer

**Menu-bar menus, dropdowns and the two context menus that exist work through UI Automation with no pointer movement.** File → Save as in Notepad and Format → Cells in LibreOffice Calc: 10 of 10 each. Explorer's right-click → Rename: 10 of 10 through `ShowContextMenu`. A Chrome link's context menu → "Open link in new tab": 10 of 10. A Settings dropdown (Taskbar alignment): 10 of 10, put back every time. A web `<select>`: 10 of 10. **The pointer did not move in any of the 80 trials** (F1).

**The items are not in the tree until the menu is open.** For every menu-bar menu and context menu, the item to choose was absent before opening (Q2). Only the Settings dropdown's options were present beforehand, and offscreen (F2).

**The spec's hover replacement works for one kind of hover menu and fails for two.** A link that the page keeps in the page but off screen is in the tree and can be invoked. A CSS menu that is `display:none` until hover, and links that a script adds on hover, are not in the tree at all (F5).

**LibreOffice is the exception:** its sheet has no cells in the tree, `ShowContextMenu` on the sheet returned success but no context menu appeared, and none of its 225 menu items reports a shortcut (F3, F6).

**Windows Notepad reports shortcuts as `Ctrl+Shift+S` text, and a matcher gets 10 of 10.** LibreOffice 0 of 10 (F7).

**Return and Tab:** the default button is identifiable and pressable (a "Confirm Save As" prompt follows); `SetFocus` moves to the next field (F8).

| # | Finding | Spec |
|---|---|---|
| F1 | Open + choose through UIA, 0 pointer moves in 80 trials, for 6 of the 8 targets run | Confirms point 5 |
| F2 | Menu items absent until opened; dropdown options present offscreen | Spec silent (point 5's "menus that only exist while open" is real) |
| F3 | LibreOffice: no cells in the tree; `ShowContextMenu` on the sheet is a silent no-op | Contradicts point 5 for this toolkit |
| F4 | Context menus: `ShowContextMenu` works on Explorer and Chrome; Explorer names hide the extension | Confirms point 5 for these |
| F5 | Hover menus: offscreen links yes; CSS-hidden and script-added links no | Confirms the brief's "hover menu will probably fail" for 2 of 3 |
| F6 | VS Code not tested: a second copy cannot start while an update is pending | Gap |
| F7 | Shortcuts: Notepad 23 of 39 items report `AcceleratorKey`, matcher 10/10; LibreOffice 0 of 225, matcher 0/10 | Confirms point 3 for Notepad; Contradicts for LibreOffice |
| F8 | Default button found through the legacy state flag; `SetFocus` moves focus | Confirms point 4 (with a caveat) |
| F9 | Pace: menu items appear in 14 to 65 ms; Explorer's context menu takes 0.7 s | Number |

---

## The target table

10 trials per target after one warm-up. "Present before" means the item to choose was already in the tree before anything was opened. "Appears" is from the call that opened the menu to the item being found; "effect" is from choosing the item to the effect being seen from outside the call. Medians with p10 to p90. Data: `data/table.jsonl`.

| Target | Kind | Opened | Chosen, effect seen | Pointer moved | Present before | Appears, ms | Effect, ms | What worked |
|---|---|---|---|---|---|---|---|---|
| Notepad File → Save as | menu bar (WinUI) | 10/10 | 10/10 | 0 | no | 14 (12 to 18) | 0.7 (0.4 to 0.8) | `ExpandCollapse.Expand`, then `Invoke` |
| Calc Format → Cells… | menu bar (LibreOffice) | 10/10 | 10/10 | 0 | no | 39 (29 to 41) | 0.5 (0.4 to 0.7) | `ExpandCollapse.Expand`, then `Invoke` |
| Explorer: right-click Rename | context menu | 10/10 | 10/10 | 0 | no | 707 (513 to 757) | 237 (200 to 258) | `ShowContextMenu`, then `Invoke` on the MenuItem |
| Calc cell → Insert… | context menu (LibreOffice) | **0/10** | 0/10 | 0 | n/a | n/a | n/a | `ShowContextMenu` returned success, no menu appeared (F3) |
| Settings: Taskbar alignment | WinUI combo box | 10/10 | 10/10 | 0 | options offscreen | 7 (6 to 8) | 0.8 (0.4 to 2.1) | `ExpandCollapse.Expand`, then `SelectionItem.Select`; restored 10/10 |
| `form.html` Category `<select>` | web dropdown | 10/10 | 10/10 | 0 | no | 65 (54 to 71) | 4.9 (2.1 to 6.3) | `ExpandCollapse.Expand`, then `SelectionItem.Select` |
| Hover page, 3 menus | hover menu | n/a | 1 of 3 links | 0 | see F5 | n/a | n/a | `Invoke` on the offscreen link only |
| Chrome link → Open in new tab | web context menu | 10/10 | 10/10 | 0 | no | 59 (51 to 64) | 40 (34 to 43) | `ShowContextMenu`, then `Invoke` |
| VS Code File → Open Recent → More | Electron submenu | **not tested** | | | | | | F6 |

---

## Findings

### F1 — Menus, dropdowns and context menus can be driven without the pointer · **Confirms** (spec point 5)

- **The claim:** "the same menu is directly addressable: `ExpandCollapse` and `Invoke` on Windows UIA."
- **Measured:** the table. For the 6 targets that worked, 60 of 60 trials opened, chose and showed the effect, and `GetCursorPos` was identical before and after in all 80 kept trials (including the 20 trials that did not work).
- **What it means:** a "hover, then click an item" step can be replaced by "open this menu, choose this item" for native menus, WinUI menus, LibreOffice's menu bar, Explorer's context menu and Chrome's web context menu.
- **Not tried:** a menu with a keyboard-only open path; menus inside a secondary monitor; a locked screen.
- **Data:** `data/table.jsonl`.

### F2 — Menu items exist in the tree only while the menu is open · **Spec silent**

- **Measured:** before opening, `File`, `Edit`, `View` and `System` are in the Notepad tree (4 items) and not the 30 items under them; LibreOffice shows 13 top items closed and 39 once File was open (`data/inspect.jsonl`). In the table, the item to choose was absent before opening for every menu-bar and context-menu target (`present_before` false in all 50 trials of 5 targets: Notepad, Calc menu bar, Explorer, Chrome dropdown, Chrome context menu). Settings is the exception: the dropdown's options were in the tree while closed, marked offscreen (10 of 10).
- **What it means:** a replay must open each level first and wait for the next to appear: 14 to 65 ms for menu bars and dropdowns, about 0.7 s for Explorer's context menu. A plan that looks up the final item by name before opening would fail.
- **The File menu's patterns:** `Invoke`, `ExpandCollapse` and `LegacyIAccessible` in Notepad; only `ExpandCollapse` and `LegacyIAccessible` in LibreOffice.
- **Data:** `data/inspect.jsonl`, `data/table.jsonl`.

### F3 — LibreOffice's sheet has no cells in the tree, and the context-menu call does nothing · **Contradicts** (spec point 5, for this toolkit)

- **Measured:** the sheet is a `Table` named "Sheet msh" with 0 descendants; no element is named `B2` or `A1` except the Name Box. `ShowContextMenu` on the Table returned success in 10 of 10 trials, but the only "Insert" the script then found was the menu bar's own Insert menu (the list of menu items seen right after the call was the menu bar: System, File, Edit, View, Insert, Format, …, with no context-menu items). The script's `chosen: false` is right. Its `opened: true` is wrong, because the kit cannot tell a context-menu item from a menu-bar item of the same name; the true value is false (see `NOTES.md`).
- **What it means:** "right-click a cell in Calc and choose Insert" cannot be expressed through UIA on this LibreOffice. The cell cannot even be addressed. This is the "drawn by the application itself" case the brief warns about.
- **Data:** `data/table.jsonl` (target `calc-cell-insert`), `data/invalid-rows/` for the first tries.

### F4 — `ShowContextMenu` works on Explorer and Chrome; names depend on a user setting · **Confirms** (spec point 5)

- **Measured:** `IUIAutomationElement3.ShowContextMenu` on the file's list item opened Explorer's Windows 11 menu in 10 of 10 trials, and "Rename" was a `MenuItem` that `Invoke` pressed; a rename box then appeared (checked from outside). On a link in Chrome, the same call opened its web context menu 10 of 10 and "Open link in new tab" opened a tab. No pointer movement.
- **Gotcha:** Explorer names list items without the extension while "Hide extensions" is on: the item is `rename-me`, not `rename-me.txt` (the first try with the full name found nothing, `data/invalid-rows/`). A routine that finds a file by name must tolerate both.
- **What it means (Q3):** a context menu can be opened without a right-click for these two apps. It could not for LibreOffice (F3).
- **Data:** `data/table.jsonl`.

### F5 — Hover menus: only the links that are in the page but offscreen can be used · **Confirms** (the brief's "will probably fail")

- **Measured (`hover.html`, three hover menus, 10 trials):** the offscreen-link menu ("Lab") was in the tree (marked offscreen) and `Invoke` on it moved the page to `#lab`, checked from the page's own text, 10 of 10. The CSS menu ("History", `display:none` until hover) and the script-added menu ("Apply now", added by a hover handler) were **absent from the tree in all 10 trials**.
- **What it means:** for a "hidden control layer" the answer is split. A menu that only moves its links off screen is open to UIA at all times. One that removes or never creates its links until hover is not, and there is no UIA action that could make it appear. 1 of 3.
- **Data:** `data/table.jsonl` (target `chrome-hover`).

### F6 — VS Code could not be tested: a second copy cannot start during a pending update · **Gap**

- **Measured:** the test starts VS Code with a private profile. Launched by hand it waited 30 s and then exited with "Code is currently being updated. Please wait for the update to complete before launching." (the `vscode-updating` mutex was held by the person's own VS Code, which was waiting for a restart to finish an update). Tried twice, about half an hour apart.
- **What it means:** "File → Open Recent" in an Electron app is untested here. Chrome (also Chromium) menus worked through the same patterns (F1, F4), which is weak evidence only.
- **Data:** none; `NOTES.md`.

### F7 — Shortcuts: Notepad reports them as text and a matcher works; LibreOffice reports none · **Confirms** (Notepad) · **Contradicts** (LibreOffice)

- **Measured (`shortcuts`, every item of every top menu, open one at a time):**
  - *Notepad (WinUI):* 39 items (File, Edit, View and the System menu). 23 report `AcceleratorKey` as text in one format, `Ctrl+N`, `Ctrl+Shift+N`, `Ctrl+Alt+S`; the 16 that do not are items with no shortcut in the menu (New Markdown tab, Recent, Page setup, Exit, Clear formatting, Font, Zoom, Status bar, Word wrap, Markdown, and the six System items); that they have none on screen was not checked by eye. All 39 report `AccessKey` as `Alt, F` style text. The matcher (parse the text into modifiers and a key, then compare with the chord) found the right item for **10 of 10** chords (Ctrl+N, Ctrl+Shift+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S, Ctrl+P, Ctrl+Z, Ctrl+X, Ctrl+F, Ctrl+H), each with exactly one hit.
  - *LibreOffice Calc:* 225 items; **0** report `AcceleratorKey`; one item has a shortcut-looking text after a tab in its name. `AccessKey` is the underlined letter with a stray newline in front (`\nF`). The matcher found nothing: **0 of 10**.
  - The percentage of shown shortcuts that are reported could not be measured from the tree (the kit looks for shortcut text on screen through UIA, and there was none in either app); for Notepad it is at least 23 of 23 of those that exist.
- **What it means:** on Windows the shortcut is free text and has to be parsed (spec point 3), and it works for WinUI. For LibreOffice's own-drawn menus it is missing from UIA entirely, so a replay would have to fall back to pressing the keys.
- **Data:** `data/shortcuts.jsonl` (full listing and matcher rows).

### F8 — Return → default button works; a second prompt follows. Tab → focus works · **Confirms** (spec point 4) with a caveat

- **Measured:** in Notepad's Save as dialog the legacy-accessibility state flag `STATE_SYSTEM_DEFAULT` marked exactly one button, "Save". `Invoke` on it pressed it. A "Confirm Save As" prompt then opened and no file was written within 5 s (the file did not exist beforehand, and the reason for the prompt is not known). In `form.html`, `SetFocus` on the Amount field then on the Category combo moved focus (read back as "Category"), 1 of 1.
- **What it means:** the default button can be found and pressed through UIA. "Return = press the default button" is not always one step; here it was two. `SetFocus` stands in for Tab.
- **Not tried:** Tab order through several fields; Return in other dialogs.
- **Data:** `data/returntab.jsonl`.

### F9 — Time cost · **Number**

- **Measured:** the "appears" and "effect" columns above. Menu-bar menus and dropdowns: items found 7 to 65 ms after the call; effect within 1 to 5 ms. Explorer's context menu: 0.7 s to appear, then 0.24 s to the rename box. Chrome's web context menu: 59 ms and 40 ms.
- **What it means:** none of these needs a long wait except Explorer's context menu.

---

## Numbers

| What | Setting | n | Median (p10 to p90) |
|---|---|---|---|
| Menu item appears | Notepad File → Save as | 10 | 14 ms (12 to 18) |
| Menu item appears | Calc Format → Cells | 10 | 39 ms (29 to 41) |
| Context menu item appears | Explorer Rename | 10 | 707 ms (513 to 757) |
| Dropdown option appears | Settings | 10 | 7 ms (6 to 8) |
| Shortcut text reported | Notepad | 39 items | 23 report |
| Shortcut text reported | LibreOffice Calc | 225 items | 0 report |

## Things that did not work

- The `Insert` context-menu target in Calc (F3).
- VS Code (F6).
- The first full run of the table was spoiled for three targets by test windows left open by the first pass (the safety guard took them for the person's own Chrome and refused to type into them) and by the person looking at their screen. Those rows are in `data/invalid-rows/` and are not used.

## Surprises and open questions

- Does `ShowContextMenu` work on a LibreOffice cell if the cell is selected first by the keyboard? The cell cannot be addressed, but the sheet could be given focus and a selection made with keys.
- The "Confirm Save As" prompt (F8): why does it appear for a new file name?
- VS Code, once its update has finished.

## How to re-run this

```
cd code
pip install psutil comtypes
python run_msh.py machine
python run_msh.py inspect notepad      # then calc, vscode
python run_msh.py table 1              # one trial per target, to fix names
python run_msh.py table 10 notepad-saveas calc-format-cells explorer-rename calc-cell-insert settings-dropdown chrome-select chrome-hover chrome-context
python run_msh.py shortcuts
python run_msh.py returntab
```
