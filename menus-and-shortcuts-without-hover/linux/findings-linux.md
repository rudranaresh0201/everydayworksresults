# Findings — menus-and-shortcuts-without-hover, Linux round

**Who:** Rudra (run unattended, 2026-11-09)
**Code:** private scratch repo `rudranaresh0201/everydayworksresults` (access on request), commit `3cde078`, folder `menus-and-shortcuts-without-hover/linux/code/`. Script names below are in that folder.
**Status:** findings written. Linux (X11 on a private display) only. Windows and macOS are not measured.

**What this round is.** Every target in the brief that exists on Linux, plus two small test windows (one GTK 3, one Qt 6) that have a classic menu bar, because GNOME's own apps no longer have one. Each app ran **alone on its own private `Xvfb` display** with Openbox, its own D-Bus session and AT-SPI bus, and its own `HOME` (`code/xs`). The user's desktop was never touched.

**What it is not.** No real login session, no Wayland. Firefox was not tested: it is a snap here and cannot reach a private display. Spec line numbers are from main at `5c09008`. All data is in `data/`.

---

## Machines

| Label | OS and exact version | Session type | CPU | RAM | Notes |
|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-42 | X11: Xvfb 1920×1080 at 96 dpi + Openbox 3.6.1, private D-Bus and AT-SPI bus | Intel Core Ultra 5 125H | 6.8 GB | On battery, balanced profile. The results are mostly yes/no; the few times given are for orientation |

**Versions:** libatspi 2.60.4, GTK 3.24.52, GTK 4.22.4, Qt 6.12.0 (PySide6), GNOME Text Editor 50.1, Files (Nautilus) 50.2.2, GNOME Settings 50.3, LibreOffice 26.8.1.1, Chrome 156.0.8078.47, VS Code 1.143.1. Details in `data/machine.txt`.

**The program.** Python calling AT-SPI through `gi.repository.Atspi` (libatspi), the same D-Bus interfaces a Rust client would use: `Action.DoAction`, `Selection.SelectChild`, `Component.GrabFocus`, `Action.GetKeyBinding`. The brief asks for Rust. Python was used because the earlier rounds built their AT-SPI tools in it and the calls are identical. `msh.py` is the brief's `menu`/`context` program, `trials.py` runs one trial of one target, `run_msh.py` runs all of them, and `shortcuts.py` is Task 4.

**How each trial was checked.** Always from outside the call:
- the test windows' own log of what they did;
- a file renamed on disk (Files);
- a new tab (Chrome);
- the page's own text (Chrome);
- `gsettings` (Settings);
- a dialog appearing in the tree.

The pointer was read with `xdotool getmouselocation` before and after every trial. 10 trials per target after one warm-up trial that is not counted.

---

## Short answer

**Menu-bar menus work through AT-SPI on Linux, without the pointer.** File → Save As…, a submenu (Open Recent) and LibreOffice's Format → Cells… all worked 10 of 10 in GTK 3, Qt, LibreOffice and VS Code. The pointer never moved in any of the 280 trials (F1).

**Walking the path by name breaks on GTK 4.** GNOME Text Editor's menu and Files' right-click menu have items with **empty names**, so `menu_select`'s "walk `path` one accessible name at a time" finds nothing. The Text Editor items do report their shortcut, and choosing Save As by its shortcut worked 10/10 (F2).

**Right-click menus are hit and miss.** Files and Chrome can open theirs through an action, 10/10. VS Code's editor accepts the action and shows nothing. A GTK 3 label, a Qt label and a LibreOffice cell offer no action at all (F4).

**Dropdowns: the spec's first choice for Linux never worked.** `Selection.SelectChild` changed nothing in all four dropdowns tried, sometimes while returning true. Opening the dropdown and pressing the option worked for GTK 3 and Chrome. It did not work for Qt or for GNOME Settings' libadwaita dropdown (F5, F6).

**Shortcuts are in the tree, in four different text formats.** Some are wrong or ambiguous: Qt mixes underlined letters into the same field, LibreOffice exposes two copies of its menu bar and one copy reports wrong shortcuts, and VS Code reports none in the key-binding field (F8).

**Two things the spec does not mention:**
- A process that opens a modal dialog through AT-SPI can be locked out of reading the app (GTK 3) or blocked inside its call (Qt) until the dialog closes (F7).
- Qt and Chrome leave the menu or dropdown open on screen after an item is chosen (F6).

Return → default button and Tab → focus both work through AT-SPI (F9). Web hover menus can be used only when their links are already in the page (F10).

---

## The brief's target table

10 trials per row (warm-up not counted). "Present before" means the item to be chosen was already in the tree before anything was opened. Times are medians with p10–p90 in brackets: "appears" is from the call that opened the level above to the item being found; "effect" is from choosing the item to the effect being seen from outside. Full table: `data/target-table.md`.

| Target | Kind | Opened | Chosen, effect seen | Pointer moved | Present before | Appears, ms | Effect, ms | What worked |
|---|---|---|---|---|---|---|---|---|
| GTK 3 test: File → Save As… | menu bar, native | 10/10 | 10/10 | 0/10 | yes | 12 (10–21) | 374 (340–381) | `DoAction("click")` on each level |
| GTK 3 test: File → Open Recent → a.txt | submenu | 10/10 | 10/10 | 0/10 | yes | 10 (9–16) | 50 (50–51) | same |
| Qt test: File → Save As… | menu bar, Qt | 10/10 | 10/10 | 0/10 | yes | 12 (8–21) | 168 (152–190) | `DoAction("Show Menu")`, then `"Press"`. The press returns only when the dialog closes (F7) |
| Qt test: File → Open Recent → a.txt | submenu | 10/10 | 10/10, **menu left open 10/10** | 0/10 | yes | 11 (7–15) | 0 (0–0) | same; F6 |
| LibreOffice Calc: Format → Cells… | menu bar, own toolkit | 10/10 | 10/10 | 0/10 | yes | 117 (104–129) | 1612 (1555–1655) | `DoAction("click")` |
| LibreOffice Calc: Sheet → Insert Cells… | menu bar, own toolkit | 10/10 | 10/10 | 0/10 | yes | 162 (148–176) | 631 (557–668) | same |
| GNOME Text Editor: main menu → Save As… | GTK 4 popover, nameless items | 10/10 | 10/10 | 0/10 | **no** | 404 (350–465) | 57 (53–70) | `DoAction` on "Main Menu", then the item **whose key binding is Shift+Control+S** (F2) |
| VS Code: File → Open Recent → ~/other.txt | Electron, submenu | 10/10 | 10/10 | 0/10 | **no** | 36 (31–44) | — | `DoAction("select")` on each level; names carry the shortcut ("Save Ctrl+S"), matched by prefix |
| Files: right-click a file → Rename | context menu, GTK 4 | 10/10 | 10/10 (file renamed on disk) | 0/10 | no | 264 (246–316) | 251 (251–301) | select the file with `Selection.SelectChild`, the window's action `view.popup-menu`, then the 7th of 10 nameless items |
| Files: the same, without the menu | — | — | 10/10 | 0/10 | — | — | 251 (251–256) | the window's own action `view.rename`, after selecting the file |
| Chrome page: right-click a link → Open link in new tab | context menu, browser | 10/10 | 10/10 (new tab) | 0/10 | no | 284 (267–305) | 131 (127–162) | `DoAction("showContextMenu")` on the link, then `"select"` on the item |
| VS Code editor: right-click → Copy | context menu, Electron | **0/10** | 0/10 | 0/10 | no | — | — | `showContextMenu` returns true; no menu appears, in the tree or on screen |
| GTK 3 test: right-click a label | context menu | **0/10** | — | 0/10 | no | — | — | the label has no actions |
| Qt test: right-click a label | context menu | **0/10** | — | 0/10 | no | — | — | the label's only action is "Set Focus" |
| LibreOffice Calc: right-click a cell → Insert… | context menu, own toolkit | **0/10** | — | 0/10 | no | — | — | the cell has no actions. The same command is reachable from the menu bar (Sheet → Insert Cells…, above) |
| GTK 3 test: combo Travel → Meals | dropdown | — | 10/10 | 0/10 | yes | 24 (18–28) | 51 (50–51) | `Selection.SelectChild` returned true and changed nothing (0/10); `DoAction("press")` on the combo, then `"click"` on the item worked |
| Qt test: combo Travel → Meals | dropdown | — | **0/10** | 0/10 | yes | 38 (17–49) | — | nothing worked (F5) |
| Chrome form: Category `<select>` | web dropdown | — | 10/10, **popup left open 10/10** | 0/10 | yes | 69 (60–85) | 66 (62–75) | `Selection` returned false (0/10); `DoAction("open")`, then `"select"` on the option |
| GNOME Settings: Power → Power Button Behavior | libadwaita dropdown | — | **0/10** | 0/10 | no | — | — | no actions and no `Selection` interface (F5) |
| Chrome page: hover menu (3 kinds) | hover menu | — | 10/10 for links already in the page; 0 for the others | 0/10 | see F10 | — | 86 (72–211) | `DoAction("jump")` on the off-screen link, with the menu never opened |

---

## Findings

### F1 — Menu-bar menus work through AT-SPI's `Action` interface in GTK 3, Qt, LibreOffice and VS Code, without the pointer · **Confirms**

- **The spec says:** `replay-engine.md`, "Execution surfaces", per-action table (line 1792): `menu_select` with `context: false` is "S1 — AT-SPI2 `Action.doAction`" on Linux. "Choosing from menus and selection lists" (line 2217): the executor "opens the menu, and walks `path` one accessible name at a time, opening each submenu on the way down and invoking the last item."
- **What we measured:** File → Save As… and File → Open Recent → item worked **10/10** in the GTK 3 and Qt test windows. So did LibreOffice's Format → Cells… and Sheet → Insert Cells…, and VS Code's File → Open Recent → item. That is a submenu in three of the four toolkits. Opening a level makes the next level's items findable within 9–44 ms (median), or 104–176 ms in LibreOffice. The pointer did not move in any trial of this round (0 of 280). Each toolkit names the opening action differently: `click` (GTK 3, LibreOffice), `Show Menu` and `Press` (Qt), `select` (VS Code, Chromium). A client has to know that list or try each name in turn.
- **How:** `run_msh.py` targets `gtk3-saveas`, `gtk3-recent`, `qt-saveas`, `qt-recent`, `lo-format-cells`, `lo-insert-cells`, `code-recent`. Each choice was confirmed from outside the tree: the test window's log, the dialog appearing, or the VS Code tab coming back after the trial had closed it.
- **What should change in the spec, if anything:** nothing for these four. The executor needs the list of action names per toolkit, because there is no single "open" action.

### F2 — GTK 4 popover menus have nameless items, so walking the path by name fails; their shortcut is the only thing that tells the items apart · **Contradicts**

- **The spec says:** `replay-engine.md` line 2217: `menu_select` "walks `path` one accessible name at a time". `workflow-model.md`, action reference (line 239): "`path` is the chain of accessible names from the menu root to the item."
- **What we measured:**
  - **GNOME Text Editor:** all 10 items of the main menu have an empty name, and the item labels appear nowhere in the tree. Each item does report its shortcut through `Action.GetKeyBinding`: `N;;Control+N`, `S;;Control+S`, `A;;Shift+Control+S`, and so on, 8 of the 8 shortcuts drawn on screen. Choosing the item whose binding ends `Shift+Control+S` opened the Save dialog **10/10**. A first run chose by position and got the wrong item (Save, not Save As): position is fragile.
  - **Files' right-click menu:** also 10 nameless items. These report no shortcuts in the tree, though the screen shows F2, Ctrl+X and others. The 7th item is Rename only because a picture of the open menu said so.
  - The clicking-without-the-mouse round saw the same in Text Editor (its F7). This round adds that the key bindings survive, and that Files' context menu has the same problem.
- **How:** `editor-saveas`, `naut-rename-context`. The pictures were taken on the private display (not kept: the Files one shows the machine's drive names).
- **What should change in the spec, if anything:** a `menu_select` recorded on a GTK 4 menu cannot store a usable `path` of names. The recorder needs another way to identify the item: its key binding where there is one, its position as a last resort, and a note that the name was missing.

### F3 — Whether a menu's items are in the tree before it opens depends on the toolkit · **Spec silent**

- **The spec says:** nothing directly. The recording side relies on a "revealed subtree", the nodes a gesture caused to appear (`teaching-pipeline.md`, "Composition", line 1562).
- **What we measured:**
  - **Present while closed** (not `SHOWING`): GTK 3, Qt and LibreOffice (1,435 menu items in Calc's tree at rest), and the GTK 3 and Qt combo boxes and Chrome's `<select>`.
  - **Absent until opened:** VS Code's menus, GNOME Text Editor's popover, Files' and Chrome's context menus, and GNOME Settings' dropdown, whose options never appeared.
- **How:** `present_before` in every trial (`data/trials.jsonl.gz`).
- **What should change in the spec, if anything:** for GTK 3, Qt and LibreOffice, opening a menu does not add nodes; it only changes `SHOWING`. A "revealed subtree" computed as nodes that appeared would be empty. It has to count nodes that became showing as well.

### F4 — Context menus: an AT-SPI path exists in some apps only, and one app reports success for an action that does nothing · **Confirms** (with one exception)

- **The spec says:** `replay-engine.md` line 1793: `menu_select`, `context: true` on Linux is "S1 where the toolkit exposes the action through AT-SPI2's `Action` interface (at-spi2 2.0); S2 on the run's own `Xvfb` display otherwise".
- **What we measured:**
  - **Files (GTK 4):** the window exposes the app's own commands as AT-SPI actions (about 50 of them, such as `view.popup-menu`, `view.new-folder`, `win.new-tab`). After the file was selected with `Selection.SelectChild`, `view.popup-menu` opened the context menu, 10/10. Better still, a `view.rename` action appeared on the window, and calling it renamed the file with no menu at all, 10/10.
  - **Chrome:** every element has `showContextMenu`. On a link it opened Chrome's own menu, whose items are in the tree with names, 10/10.
  - **VS Code's editor:** also has `showContextMenu`. It returns true 10/10, and no menu appears in the tree or on screen.
  - **GTK 3 label, Qt label, LibreOffice cell:** no action that could open a menu, so the spec's S2 rung is the only way.
- **How:** `naut-rename-context`, `naut-rename-direct`, `chrome-context`, `code-context`, `gtk3-context`, `qt-context`, `lo-cell-context`.
- **What should change in the spec, if anything:** the table row holds. Two additions:
  1. "The toolkit exposes the action" cannot be decided from the action list: VS Code exposes it and it does nothing. The step's postcondition has to catch that.
  2. GTK 4 apps can expose the command behind a context menu item as an action of its own (`view.rename`), which is a sturdier target than the nameless menu (F2).

### F5 — `option_select`: `Selection.SelectChild` changed nothing in every dropdown tried, and two dropdowns have no AT-SPI path at all · **Contradicts**

- **The spec says:** `replay-engine.md`, per-action table (line 1794) and "`option_select`" (line 2223): Linux primary is "AT-SPI2 `Selection.SelectChild`". Line 2230: "Where no selection interface is exposed, the executor falls back to expanding the control and pressing the option … `Action.doAction` on Linux."
- **What we measured**, 10 trials each:

| Dropdown | `Selection.SelectChild` | Fallback: open, then press the option |
|---|---|---|
| GTK 3 combo | on its `menu` child: **returns true, value unchanged**, 0/10 | 10/10 |
| Qt combo | on its `list` child: **returns true, value unchanged**, 0/10 | `Press` opens the list; `Toggle` / `Press` on the option return true, **value unchanged**, 0/10 |
| Chrome `<select>` | on its `menu` child: returns false, 0/10 | 10/10, but the popup stays open (F6) |
| GNOME Settings, Power Button Behavior (libadwaita combo row) | no `Selection` interface | **no actions at all**; the options are not in the tree, so there is nothing to press |

- **How:** `gtk3-combo`, `qt-combo`, `chrome-select`, `settings-dropdown`. Values were read from the test windows' log, Chrome's selected option, and `gsettings` for Settings (a private settings store, so nothing real changed).
- **What should change in the spec, if anything:**
  - A true return from `SelectChild` does not mean the value changed. The postcondition has to read the value back before the fallback is tried.
  - The fallback is the route that actually works where anything does.
  - For Qt combo boxes and libadwaita combo rows, `option_select` has no S1 path on this machine, so the Linux cell should read "S1 where it works, S2 otherwise", as the context-menu row already does.

### F6 — Qt menus and Chrome's dropdown stay open on screen after an item is chosen through AT-SPI · **Spec silent**

- **The spec says:** nothing about the state a menu is left in.
- **What we measured:**
  - **Qt:** after File → Open Recent → item was chosen, the menu and the submenu stayed open 10/10. The choice itself worked, and a picture confirmed both menus on screen. A second `Show Menu` on File closed them. File → Save As… did not leave the menu open (0/10), because the dialog took over.
  - **Qt combo:** the list it opened stayed open 10/10.
  - **Chrome `<select>`:** the popup stayed open after `select` 10/10, and `open` again closed it.
  - **GTK 3 and LibreOffice:** menus closed by themselves.
- **How:** `menu_left_open` and `popup_left_open` in every trial.
- **What should change in the spec, if anything:** on a visible surface this leaves a menu hanging over the user's work. On any surface it can swallow the next step: the first version of this runner failed the next trial because its first action closed the leftover menu instead of opening a new one. The executor should check after `menu_select` and `option_select` that no menu is still showing, and close it the way it was opened.

### F7 — Opening a modal dialog through AT-SPI can lock the calling process out of the app until the dialog closes · **Spec silent**

- **The spec says:** nothing. A `menu_select` that ends in "Save As…" or "Format Cells…" is a common step, and the driver is one long-lived process.
- **What we measured:** the process that pressed the menu item that opens a modal dialog then tried to read the app (its name and child count) every second while the dialog was open. A second, separate process then pressed Cancel.

| App | The press call | Reads by the same process while the dialog is open | Reads by another process | After the dialog closes |
|---|---|---|---|---|
| GTK 3 | returns at once, true | **0 of 30 succeed**: the first takes 15,587 ms (p10–p90 15,580–16,388), later ones about 4,005 ms, all fail | fine | 30/30 succeed at once |
| Qt | **does not return until the dialog closes**: 259 ms (237–293) when the dialog was cancelled promptly; in a hand trial with the dialog left open, it gave up after about 14.6 s with an error | 30/30 succeed, 2 ms | fine | fine |
| LibreOffice | returns at once | 30/30 succeed, 2 ms | fine | fine |

- **How:** `modal-sameconn` (10 trials per app) and `dialog-default`. Because of this, every trial that opened a dialog sent that press from a child process. Without it, the trials could not see the dialog they had opened: the first GTK 3 Save As trials all "failed" this way, while the dialog was in fact open.
- **What should change in the spec, if anything:** the driver should not send an action that may open a modal dialog on the same AT-SPI connection it then uses to watch for the dialog. Alternatives are a separate connection or process for the invoke, or a non-blocking call with a short timeout. The cause was not traced. GTK 3 and Qt fail differently, and LibreOffice not at all.

### F8 — Shortcuts are reported in four formats; one app mixes in its underlined letters, one has a second copy of its menus with wrong shortcuts, one reports none in the shortcut field · **Spec silent** (with numbers)

- **The spec says:** `teaching-pipeline.md`, disambiguation table row 19 (line 1423): a modifier chord that "matches an accelerator found in the app's AX menu tree" becomes a `menu_select`. "The actionability check", `key_press` ladder rung 1 (line 2238), names only macOS's `AXMenuItemCmdChar` and `AXMenuItemCmdModifiers`. The spec does not say how to read the accelerator on Linux.
- **What we measured:** `shortcuts.py` read every menu item's `Action.GetKeyBinding` and visible text, then looked up 13 chords per app whose correct item is known (from the drawn menu or the test window's source). A correct lookup is exactly the right item, and for `Alt+E` (which opens the Edit menu) no item.

| App | Format in `GetKeyBinding` | Shown shortcuts present in the tree | Lookup right |
|---|---|---|---|
| GTK 3 test | `s;<Alt>f:s;<Primary><Shift>s` (mnemonic ; mnemonic path ; accelerator) | 12/12 | **13/13** |
| Qt test | `Ctrl+Shift+S`, but for an item with no shortcut, its underlined letter: Preferences reports `Alt+E`, the same as the Edit menu | 12/12, plus 4 underlined-letter entries in the same field | **12/13**: `Alt+E` matched Edit and Preferences |
| LibreOffice Calc, copy A of the menu bar | as GTK 3: `<Primary>F8` | View menu sample: 5 of 7 shown (Sidebar Ctrl+F5 and Navigator F5 missing) | **10/13** over both copies; the 3 misses are copy B's wrong entries |
| LibreOffice Calc, copy B | `h;<Alt>vh;<Control>H` | View menu sample: 1 of 7 right. F-keys, digits and punctuation are replaced by the item's underlined letter: Value Highlighting Ctrl+F8 → `<Control>H`, Function… Ctrl+F2 → `<Control>F`, Scientific Ctrl+Shift+2 → `<Shift><Control>S`, Show Formulas Ctrl+\` → `<Control>w` | (above) |
| VS Code | empty for every item. The shortcut is only in the item's name ("Save Ctrl+S") and a child text, including two-step chords ("Ctrl+K Ctrl+O") | 61 items carry shortcut text | **13/13** from the visible text |
| GNOME Text Editor (GTK 4) | `A;;Shift+Control+S` | 8/8 shown, while every item's name is empty | not run by the script; all 8 bindings are distinct, and choosing by binding worked 10/10 (F2) |

LibreOffice Calc's tree holds **two menu bars, both `SHOWING`**: one inside a scroll pane and one inside a root pane, 11 menus each. A matcher that reads both sees two answers for some chords: Ctrl+Shift+S gives Save As… and Scientific; Ctrl+F gives Find… and Function…; Ctrl+H gives Find and Replace… and Value Highlighting.

- **How:** `shortcuts.py`, results in `data/shortcuts/`. Ground truth for "shown": the test windows' source; pictures of LibreOffice's View menu and Text Editor's menu.
- **What should change in the spec, if anything:**
  - Row 19 on Linux needs a parser for at least the three `GetKeyBinding` formats, plus a fallback to visible text (VS Code).
  - It also needs two rules: (1) ignore entries that are only an underlined letter (Qt's `Alt+x` for items without a shortcut, which would otherwise turn a menu-opening `Alt+E` into a click on Preferences); (2) when a chord matches more than one item, do not compose it into a `menu_select`.
  - With LibreOffice, the second menu bar has to be detected and ignored. Otherwise a recorded Ctrl+H could replay as Value Highlighting.

### F9 — Return → default button and Tab → focus both work through AT-SPI · **Confirms**

- **The spec says:** `teaching-pipeline.md` line 2240: "A bare `Return` in a form is almost always 'activate the default button' … A bare `Tab` is 'move focus' … a write of `AXFocused`". `replay-engine.md` line 1782: `key_press` on Linux is "S1 (AT-SPI) → S2".
- **What we measured:**
  - **Default button:** the tree marks it with the AT-SPI state `IS_DEFAULT`. That covers the test windows' OK button, the GTK 3 and Qt file dialogs' Save button, and LibreOffice's Format Cells OK. `DoAction` on it closed the dialog 10/10 in each of the GTK 3, Qt and LibreOffice dialogs. The GTK 3 and Qt dialogs reported "accept" in the app's log; LibreOffice's dialog closed.
  - **Tab:** `Component.GrabFocus` moved focus to the named field 20/20 (GTK 3 and Qt), seen both as the `FOCUSED` state and in the app's own focus log. The GTK 3 window took about 2 ms, the Qt window about 54 ms.
- **How:** `returntab`, `dialog-default`.
- **What should change in the spec, if anything:** name the Linux equivalents next to the macOS ones: `STATE_IS_DEFAULT` and `Component.GrabFocus`.

### F10 — Web hover menus can be used only if their links are already in the page; most are not · **Contradicts** (for one kind of web menu)

- **The spec says:** `teaching-pipeline.md` line 1566: the gestures that can reveal include "`hover` (… hover-opening menus in web applications)", which composition turns into a `menu_select`. Line 2231 ("The actionability check" table): `hover` has no accessibility action and "always fails".
- **What we measured:** a test page with the three common kinds of hover menu, in Chrome:
  1. **CSS `display:none` until hover:** the links are **not in the tree** at all.
  2. **JavaScript that adds the links on `mouseenter`:** not in the tree.
  3. **Links moved off-screen until hover:** in the tree, not `SHOWING`, with a `jump` action. Pressing one with `jump`, with the menu never opened, worked 10/10 (86 ms, p10–p90 72–211).

  The menu headings offer only `jump` and `showContextMenu`, so there is no action that opens kinds 1 and 2.
- **How:** `chrome-hover`, `pages/hover.html`, a local page made for this test. Real websites were not visited.
- **What should change in the spec, if anything:** a `menu_select` composed from a web hover menu replays only when the links stay in the page (kind 3). For kinds 1 and 2 the executor has no way to open the menu through accessibility, so it needs the S2 pointer rung or Playwright's `hover`.

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Unit |
|---|---|---|---|---|---|---|
| Item findable after opening its menu, GTK 3 | A-lx-xvfb | 20 | 11 | 9 | 21 | ms |
| same, Qt | A-lx-xvfb | 20 | 11 | 7 | 21 | ms |
| same, LibreOffice Calc | A-lx-xvfb | 20 | 140 | 104 | 176 | ms |
| same, VS Code | A-lx-xvfb | 10 | 36 | 31 | 44 | ms |
| same, GNOME Text Editor popover | A-lx-xvfb | 10 | 404 | 350 | 465 | ms |
| same, Files context menu (`view.popup-menu`) | A-lx-xvfb | 10 | 264 | 246 | 316 | ms |
| same, Chrome context menu (`showContextMenu`) | A-lx-xvfb | 10 | 284 | 267 | 305 | ms |
| Save As… pressed → dialog in the tree, GTK 3 | A-lx-xvfb | 10 | 374 | 340 | 381 | ms |
| same, Qt | A-lx-xvfb | 10 | 168 | 152 | 190 | ms |
| Format → Cells… pressed → dialog, LibreOffice | A-lx-xvfb | 10 | 1612 | 1555 | 1655 | ms |
| Qt `DoAction` on Save As…, call duration (dialog cancelled promptly) | A-lx-xvfb | 10 | 259 | 237 | 293 | ms |
| GTK 3, first read by the caller while its dialog is open (fails) | A-lx-xvfb | 10 | 15587 | 15580 | 16388 | ms |
| GTK 3, later reads by the caller (fail) | A-lx-xvfb | 20 | 4005 | 3205 | 4005 | ms |
| Pointer moved, all trials | A-lx-xvfb | 280 | 0 | | | trials |

The smallest of these measure polling (every 50 ms) more than the app: "50 ms" means "seen on the first poll".

---

## Things that did not work

- **One process doing both the press and the watching.** See F7. All dialog-opening presses moved to a child process.
- **libatspi's cache.** Clearing it on every lookup was added while chasing F7. It did not help there, but it stays, so that every poll reads the live tree.
- **GNOME Settings** refuses to start without `XDG_CURRENT_DESKTOP=GNOME` ("only supported under GNOME and Unity").
- **Firefox** is a snap and cannot reach a private display, so the brief's Firefox rows are not measured.
- **First full run, kept as `data/trials-run1-before-fixes.jsonl.gz`.** Three groups were wrong because of the instrument, not the apps:
  - the editor trial pressed the wrong position;
  - LibreOffice's default-button trial found a dialog left over from the previous test and pressed OK on it;
  - Settings did not start.

  They were re-run after the fixes, and the tables use the re-runs.

## Surprises and open questions

- **Chrome's page went empty in the tree while its window was covered by other windows** on the same private display. The page came back when the window was raised. Seen once while exploring, before each app got its own display. Not measured.
- **Why GTK 3 locks out the caller and Qt blocks inside the call** (F7) was not traced into the toolkits' code.
- **Wayland** was not tested. On a real GNOME Wayland login, menus are drawn by the app as popovers too, and F2 and F6 may look different there.

## How to re-run this

On Ubuntu with Xvfb, Openbox, xdotool, ffmpeg, PyGObject (`gir1.2-atspi-2.0`), GNOME Text Editor, Files, Settings, LibreOffice in `/opt/libreoffice26.8`, Chrome and VS Code unpacked in `/var/tmp/xp-apps`, and PySide6 in `/var/tmp/lvd-qt`:

```
cd experiments/menus-and-shortcuts-without-hover/code
./run_all.sh                 # every group, about 25 minutes; results in /var/tmp/msh-run/out
python3 analyze.py ../data   # target-table.md and summary.json
# Task 4: start the app on a private display (./xs start 44; ./xs run 44 <app>), then
./xs run 44 python3 shortcuts.py gtk3|qt|lo|code <pid> out.json
```
