# Findings — finding-the-same-button-again

**Who:** Rudra
**Code:** branch `exp/finding-the-same-button-again` (never merged; kept locally). The reader is the dumper from accessibility-tree-first-look plus a per-node `handle` (`code/dumper/`). The strategies, hit test and verdicts are in `code/grounding.py`, and every definition is in its docstring, fixed before the runs. The recorder and finder are `code/fsb.py`, the Linux sitting `code/run_linux.sh`, the tables `code/analyze.py`.
**Status:** in progress. Linux is measured. Windows has not been run yet; macOS is not measured.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| B-lx-x11 | Ubuntu 26.04.1 LTS, kernel 7.0.0-38 | X11: Openbox on Xorg via `startx` | Intel Core Ultra 5 125H, 18 threads | 6,928 MB usable (8 GB) | 1920×1080, 100% | Plugged in, balanced profile. GTK 4.22.4, at-spi2-core 2.60.4, LibreOffice 26.8.1.1. Run as `habit-test`. |
| A-lw | Ubuntu 26.04.1, GNOME Wayland | Wayland | same laptop | | | Task 1 only: own account, gnome-text-editor, by hand |
| A-win | — | — | same laptop | | | not run yet |
| mac | — | — | — | — | — | not measured |

Every window was placed at 0,0 and sized 1100×900, so positions are comparable across situations.

---

## Short answer

- **No strategy found a wrong element except `role_position`.** Across 5 apps × 8 elements × 4 situations, the automation id, role + name and anchor strategies never matched a different element. Each either found the right one or found nothing. **`role_position` picked the wrong element 9 times**, every time in a window that had been resized or whose content had changed. For example, after calc switched to advanced mode, "7" became "sinh".
- **Restart is harmless.** Every recorded strategy found its element after quitting and reopening, and every automation id came back identical, including generated-looking ones like `___object_4___`.
- **Handles are not "changed every query".** The same element read twice a second apart had an **equal** handle in 37 of 37 cases. After a restart it was different in 35 of 35.
- **Automation ids are often missing and sometimes shared.** Of the 40 recorded elements, 18 had an id and 4 of those 18 shared it with other nodes (`label_widget` ×8 in Files, `close_btn` ×4 in the editor). Only 2% of LibreOffice's clickable nodes have an id.
- **The two-strategy rule held for 34 of 40 elements.** The 6 failures:
  - LibreOffice's File and Format menus: the tree has a hidden duplicate of each.
  - LibreOffice's Name Box.
  - LibreOffice's Save, which the hit test recorded as the Name Box (see F7).
  - The editor's Close Tab button: three tabs, three identical buttons.
  - Files' View Options: two nested nodes share the name.
- **Anchoring to the window breaks when the document changes.** For 15 of 40 elements, the nearest named ancestor is the window, whose name holds the file name. Opening another document made `anchor_relative` miss 7 of 25.

---

## Findings

### F1 — `role_position` is the only strategy that finds the wrong element · **Contradicts**

- **The spec says:** the replay ladder is automation_id → role + name → role + position → OCR → vision (`replay-engine.md`, "Grounding strategy ladder"), with role + position "positional, fragile to layout changes". Its failure is assumed to be detectable: "if it fails, move immediately to the next".
- **What we measured or saw:** These are the strategies kept at recording, all 5 apps. Full table in `data/analysis.md`.

  | Strategy | same | resize | restart | reorder |
  |---|---|---|---|---|
  | automation_id | 14/14 found | 14/14 | 14/14 | 13/14 (1 unverified) |
  | role_name | 30/30 | 26/30, 4 missing | 30/30 | 23/23 |
  | role_position | 35/40 (5 unverified) | **7/40, 3 wrong, 26 missing** | 35/40 | **20/32, 6 wrong** |
  | anchor_relative | 33/33 | 27/33, 6 missing | 33/33 | 18/25, 7 missing |

  **Every one of the 9 "wrong" outcomes is `role_position`.** Each time, the stored point now landed on another element of the same role:
  - **calc:** "7" → "9" (resize); "7" → "sinh", "+" → "3", "C" → "x²" (advanced mode)
  - **files:** "Back" → "Documents" (resize); "report-03.txt" → "report-02.txt" (resize and reorder); "report-10.txt" → "report-09.txt"; "Projects" → "Photos" (a new file at the top)

  A wrong match is a single, unique match, so the ladder cannot tell it from success. If `role_position` is reached, the product clicks the wrong button with confidence.
- **How:** B-lx-x11. 40 elements were recorded by moving the mouse onto each with xdotool (F7). Each recorded strategy was then tried on its own in four situations:
  - **same:** immediately, nothing changed
  - **resize:** the window narrowed to 550 px
  - **restart:** the app quit and reopened
  - **reorder:** calc switched to advanced mode; the editor opened a different document; Files got a new item at the top of the list; LibreOffice opened a new empty spreadsheet; not sensible for Settings
- **What should change in the spec, if anything:** `role_position` should not be able to carry a step by itself. A positional match should at least be checked against something else the recording holds, such as the name.

### F2 — Restart changes nothing the strategies use · **Confirms**

- **The spec says:** automation ids "are developer-assigned and stable across app versions" (`replay-engine.md`, "Node fingerprint").
- **What we measured or saw:** After quitting and reopening, every kept strategy except unverifiable positions found its element: 14/14 ids, 30/30 role + name, 33/33 anchors. The set of automation ids in every window was identical after restart. The one exception was Files, which gained 3 new ids and lost none. GTK4's generated-looking ids (`___object_4___`, `___object_16___`) were also identical, but this run only tested a restart of the same version.
- **How:** "restart" situation, B-lx-x11.
- **What should change in the spec, if anything:** Nothing for restarts. An app update is still untested.

### F3 — Handles are stable while the app runs and change on restart · **Contradicts**

- **The spec says:** OS element handles "are transient — they change every time the tree is queried" (`replay-engine.md`, "Node fingerprint").
- **What we measured or saw:** The same element read twice, one second apart, had an equal AT-SPI handle (bus name + object path) in **37 of 37** cases. After a restart it was different in **35 of 35**. Example: New Tab was `:1.42/org/gnome/TextEditor/a11y/4d4e6152_…` on both reads, and a different path after a restart.
- **How:** In each recording the window was read twice; the handle of the same element was compared between the reads, and with the handle found after restart.
- **What should change in the spec, if anything:** On Linux, handles could be reused within one run of an app, for example between a "before" and an "after" snapshot. They cannot be kept across runs. Windows not yet measured.

### F4 — Automation ids are missing on most elements and not always unique · **Contradicts**

- **The spec says:** automation_id is "fastest, most reliable" and the strongest identity (`replay-engine.md`, "Grounding strategy ladder", "Node fingerprint").
- **What we measured or saw:**

  | App | Recorded elements with an id | Clickable nodes in the window with an id |
  |---|---|---|
  | calc | 7 of 8 | 27 of 34 (79%) |
  | editor | 4 of 8 | 7 of 12 (58%) |
  | files | 4 of 8 | 4 of 13 (31%) |
  | settings | 1 of 8 | 2 of 8 (25%) |
  | sheet (LibreOffice) | 2 of 8 | 12 of 623 (2%) |

  Of the 18 recorded elements that had an id, **4 shared it**:
  - `label_widget` on all 8 Files sidebar labels
  - `close_btn` on every editor tab's close button
  - `title` on 3 Settings row titles

  Taking an id as "the element" without checking that it is unique would pick one of these at random.
- **How:** Counted on the recordings and on the `same` snapshot of each app ("clickable" = the press-like actions or field roles in `grounding.py`).
- **What should change in the spec, if anything:** Treat automation_id like the other strategies: keep it only when it is unique, as the synthesis rule already says. Don't describe it as an identity by itself.

### F5 — The two-strategy rule passes 34 of 40, and fails on duplicated controls · **Number**

- **The spec says:** emit only strategies that resolve to exactly one node, and reject the step if fewer than two survive (`replay-engine.md`, "Grounding-strategy synthesis and the non-interactive role set").
- **What we measured or saw:** calc 8/8, editor 7/8, files 7/8, settings 8/8, sheet 4/8. Every failure is a control with an identical twin:
  - **LibreOffice:**
    - the File and Format menus exist twice in the tree, once visible and once a hidden duplicate
    - the Name Box text field exists twice
    - "Save" was recorded as the Name Box, because their boxes overlap (F7)
  - **editor:** "Close Tab" appears once per tab, same name and same id.
  - **files:** "View Options" is a `button` with a `toggle button` of the same name inside it.

  In those cases only `role_position` was unique, and that is the strategy F1 found unsafe.
- **How:** The "kept" strategies of each recording (`data/recordings/`).
- **What should change in the spec, if anything:** The rule does what it says, and it rejects exactly the steps that would be ambiguous. But a step that passes on `role_position` plus one other strategy relies on the fragile one. The spec could require at least one non-positional strategy.

### F6 — Anchoring to the window breaks when the document changes · **Contradicts**

- **The spec says:** `anchor_relative` "survives renames of the element itself, because it is anchored to a named container" (`replay-engine.md`, "Grounding-strategy synthesis").
- **What we measured or saw:** For 15 of 40 elements, the nearest named ancestor is the window itself, whose name is the document title (e.g. "editor-lines.txt (~/fsb-work) - Text Editor"). With a different document open, `anchor_relative` went **missing** for 7 of 25: 5 editor buttons, plus LibreOffice's Add and Move To Home. LibreOffice's inner "root pane" is also named after the document. A variant that never anchors to the window (`anchor_skip_window`) has nothing to anchor to for these same elements.
- **How:** "reorder" situation, B-lx-x11.
- **What should change in the spec, if anything:** The anchor should not be the window or any node named after the document. If nothing else is named, the strategy should not be emitted.

### F7 — Pointing at an element does not always record that element · **Spec silent**

- **The spec says:** the hit test takes "the deepest remaining node" under the point, after dropping `NON_INTERACTIVE_ROLES` (`replay-engine.md`, rehearsal hit test).
- **What we measured or saw:** The mouse was moved to the centre of 40 picked elements. The hit test recorded **a different node 12 times**:
  - **A child with the same box but no id (4):** the editor's "Open" and "Main Menu", calc's "Main Menu" and Settings' "Main Menu". Each is a `button` with an id (`open_menu_button`, `primary_menu`, `primary_menu_button`, `___object_4___`) holding a `toggle button` with no id, so the id is lost.
  - **A label inside a row (6):** the Files sidebar rows "Open Personal Folder" and "Open Trash", and the Settings sidebar "Wi-Fi", "Sound" and "Displays", were recorded as their labels. The rows have no press-like action, so there is nothing to walk up to. Settings' "Night Light" row was recorded as its title label.
  - **Overlapping boxes (2, LibreOffice):** at the centre of Save, LibreOffice also reports the Name Box text field (4,68,207×34), a deeper node over the toolbar, so Save was recorded as the Name Box. The Name Box pick itself landed on its inner text field.

  LibreOffice also reports its toolbar buttons 22 px below where they are drawn, the height of the title bar, while its menu bar is reported correctly. That is why pointing by hand at Bold first recorded "Paste". Its buttons also have **empty action names** (`['', '']`).
- **How:** `hit_agrees_with_pick` and `id_on_same_box_ancestor` in `data/recordings/`. The by-hand attempts are in `code/NOTES.md`.
- **What should change in the spec, if anything:** The hit test needs a rule for nested same-box nodes (prefer the ancestor with an id or an action) and for labels inside rows. On LibreOffice, bounds alone cannot locate toolbar buttons.

### F8 — Fingerprints collide in 4 of 5 apps · **Contradicts**

- **The spec says:** "Fingerprint collisions (rare) are resolved at diff time by positional matching" (`replay-engine.md`, "Node fingerprint").
- **What we measured or saw:**

  | App | Nodes | Nodes sharing a fingerprint | Examples |
  |---|---|---|---|
  | calc | 109 | 0 | |
  | editor | 125 | 22 (18%) | `button\|Close Tab\|close_btn` ×4, `panel\|\|title` ×4 |
  | files | 172 | 20 (12%) | `panel\|\|___object_1___` ×10 |
  | settings | 173 | 21 (12%) | `panel\|\|box` ×4 |
  | sheet | 2,029 | 15 (1%) | `tool bar\|\|button` ×5 |

  The rule puts the automation id before the parent position, so every node that shares an id gets the same fingerprint, wherever it sits.
- **How:** The spec's rule (`grounding.fingerprints`) on the `same` snapshot of each app.
- **What should change in the spec, if anything:** The id branch should still include the parent fingerprint, or ids should be checked for uniqueness first.

### F9 — Resizing hides elements entirely · **Spec silent**

- **The spec says:** nothing about a window's layout changing with its size.
- **What we measured or saw:** At 550 px wide, Settings collapses its sidebar and Files moves its Back button to the bottom. "Wi-Fi", "Sound", "Displays", "Main Menu" and the Files "Trash" row are **not in the tree at all**, so every strategy is "missing" for them. Of the 40 positions, 26 found nothing and 3 found a wrong element.
- **How:** "resize" situation (the window narrowed to half width with xdotool).
- **What should change in the spec, if anything:** "Missing" after a resize can mean "not shown at this size", not "gone". Replay could restore the recorded window size before grounding, or record it.

---

## Things that did not work

- **Hovering by hand failed on LibreOffice's toolbar** (F7: the 22 px offset and overlapping boxes). All recordings were then made by moving the mouse with xdotool to the centre of a named element from a list fixed before the run (`PICKS` in `run_linux.sh`). The hit test still decided what was recorded. The by-hand recordings of editor, files and settings are kept in the run's `old/` folder.
- **The accessibility bus died between X sessions.** The registry (`at-spi2-registryd`) exited with the first X server, while the bus launcher stayed, so every later session got `NoReply`. The runner now restarts the bus and checks it answers.
- **`startx` on display `:0` collided with XWayland,** which was woken by testing on the GNOME desktop. Display `:5` was used instead.
- **LibreOffice reopens maximized,** ignoring move and resize. The runner un-maximizes it through EWMH, because xdotool 3.2016 has no `windowstate`.
- **The pre-fixed truth key (v1) left 13 verdicts unchecked** on LibreOffice "reorder", because the root pane is named after the document. A second key (v2, which also drops ancestors named like the window title) was added after seeing this. Both are reported in `data/analysis.md`.

## Not measured

- **Windows and macOS.**
- **OCR text:** the brief says to skip it.
- **An app update,** as opposed to a restart of the same version.
- **"Reorder" for Settings:** not sensible.
- **LibreOffice cells:** they are not in the tree as children (accessibility-tree-first-look).

---

## Surprises and open questions

- **`role_position` was unique for all 40 elements at recording time,** so the rule never rejects it. That is exactly what makes it dangerous.
- **"Unverified" positions (5 per situation)** come from elements with an identical twin. The truth key itself cannot tell twins apart; there was no "wrong" outcome to compare.
- **On LibreOffice "reorder" (a new empty spreadsheet), the toolbars didn't move,** so its positions survived. A sheet with a different toolbar layout would behave like calc's advanced mode.

---

## How to re-run this

1. Use the `habit-test` account, LibreOffice 26.8.1, the fixtures from accessibility-tree-first-look, and Xorg + Openbox + xdotool.
2. `code/stage_linux.sh` in your own account builds the dumper and puts the kit in `/var/tmp/fsb-run`.
3. Log in as `habit-test` on a text console, plugged in, and run `startx /var/tmp/fsb-run/x11-session.sh -- :5`. It is unattended, about 15 minutes for 5 apps. Don't touch the mouse.
4. `python3 code/analyze.py /var/tmp/fsb-run/out data/analysis.md` produces every table.
