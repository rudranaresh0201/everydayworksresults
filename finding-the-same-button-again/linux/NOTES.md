# finding-the-same-button-again — working notes

Branch `exp/finding-the-same-button-again` (local only, never pushed). Reuses the dumper from `exp/accessibility-tree-first-look`.

## Task 1 (2026-10-24, A-lw: GNOME Wayland, own account, gnome-text-editor with the 3 fixture lines; looking aid `task1_strategies.py`, not counted data)

The window has 85 nodes. There is no Save button while the file is saved, so these elements were used instead:

| Element | automation_id | role_name | role_position (centre, window-relative) | anchor_relative | fingerprint |
|---|---|---|---|---|---|
| `button` "New Tab" | `new_button` ✓ | ✓ | (99, 17) ✓ | frame "editor-lines.txt (…) - Text Editor" ✓ | `button|New Tab|new_button` ✓ |
| `button` "Open" | `open_menu_button` ✓ | ✓ | (37, 17) ✓ | frame title ✓ | ✓ |
| `toggle button` "Open" (child of the one above, **same bounds**) | none | ✓ | (37, 17) ✓ | button "Open" ✓ | `…@button|Open|open_menu_button/0` ✓ |
| `toggle button` "Document Properties" | `properties_button` ✓ | ✓ | ✓ | frame title ✓ | ✓ |
| `button` "Main Menu" | `primary_menu` ✓ | ✓ | ✓ | frame title ✓ | ✓ |
| `button` "Close" (window) | none | ✓ | (670, 17) ✓ | frame title ✓ | positional: `…|header_bar/0/0/2/0/2/2` ✓ |

✓ = matches exactly one node in the same snapshot. Every element passes the two-strategy rule here.

What was checked, and what happened:

| Check | Result |
|---|---|
| **Restart** (quit and reopen the same file) | Every strategy and every fingerprint identical; all 85 automation ids identical. That includes generated-looking ids like `___object_25___`, which are stable across a restart of the same version. |
| **Handles** | The New Tab object path was the same when read twice a second apart (`/org/gnome/TextEditor/a11y/1264195a_…`). It changed after the restart (`f36ed96d_…`). So the handle is stable within one run of the app, but not across runs. The spec says handles change "every time the tree is queried". |
| **Different document** | Opening `other.txt` (the editor restored the old file too, so 2 tabs): `anchor_relative` went **missing** for New Tab, Open and Close, because their anchor is the window, whose name is the file path. The fingerprint still found all four. |
| **Ids are not unique** | One snapshot has two `panel` nodes with id `box` (the one fingerprint duplicate). With 2 tabs open there are two `button` "Close Tab" with id `close_btn`, so `automation_id` would be **ambiguous**. |
| **Hit-test trap** | The deepest node under the mouse on "Open" is the toggle button, which has no id. The id sits on its parent, which has the same bounds. |

For the recorder, three things follow:
- **Anchors:** when the nearest named ancestor is the window, its name holds a variable title. Record it, and also try the next named ancestor; report both.
- **Hit test:** for nested same-bounds nodes, record both the deepest node and the nearest ancestor with an id.
- **Linux needs X11:** to read the mouse and window position (Wayland gives neither; GTK4 gives no screen coordinates) and to resize windows with `xdotool`.

## Tasks 2–3: recorder and finder (2026-10-24)

- `dumper/`: a copy of accessibility-tree-first-look's dumper (commit e1d22f6). The only change is a per-node `handle`: on Linux the AT-SPI bus name + object path, on Windows the RuntimeId (Windows port). It is the reader; nothing is timed in this experiment.
- `grounding.py`: every definition is in its docstring, fixed before any data is taken. It holds the hit test (deepest non-structural node, walking up to an actionable ancestor), the 4 strategies plus one variant (`anchor_skip_window`), the recording rule, the truth key, the verdicts and the spec's fingerprint rule. It is one file for both OSes.
- `screen.py`: the mouse position and the window's screen origin (X11: xdotool + xprop `_GTK_FRAME_EXTENTS`). The origin rule is decided from the sizes, and it stops if they don't line up. Under XWayland (GNOME, own account) it refused, because the X window was 1500×1140 for a 700×520 accessible window. Real X11 has to be checked by the CHECK step.
- `fsb.py`: `probe`, `record`, `find`, `place`, `resize`. `--at X,Y` is for testing only (window coordinates, no mouse).
- Wayland test with `--at` on gnome-text-editor: same → all found; restart → all found, and **all 5 handles changed**. The hit on "Open" lands on the toggle button with no id; `id_on_same_box_ancestor` records `open_menu_button`.
- Sitting: `stage_linux.sh` (own account) → Ctrl+Alt+F3 as habit-test → `startx /var/tmp/fsb-run/x11-session.sh`. Each app goes at 0,0, 1100×900, with the xterm to its right. The order is CHECK (once per toolkit), 8 hovers, then same → resize (half width) → restart → reorder: calc advanced mode; editor a different document; files a new item at the top; settings not sensible; sheet a new empty spreadsheet.
