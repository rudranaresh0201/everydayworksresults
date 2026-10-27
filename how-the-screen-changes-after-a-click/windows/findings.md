# Findings — how-the-screen-changes-after-a-click (Windows)

**Who:** Rudra (run unattended by Claude Code, 2026-10-27)
**Code:** `code/` here.
- **The dumper** (`code/dumper/`): the accessibility-tree-first-look dumper plus three Windows modes in `src/observe_win.rs` and `src/diffcore.rs`:
  - `events`: the UIA event logger.
  - `poll`: ground truth. The whole app every 50 ms, with one cache request per window.
  - `diffbench`: the spec's hash-join diff, the same code as Linux.
  - Also `gridprobe` and `--grid-limit`, used by the PR 4 follow-up.
- **Measured binary:** sha256 prefix in `data/machine-A-win.txt`.
- **Clock:** QueryPerformanceCounter ms on both sides (the dumper, and Python's `perf_counter` in the driver).
- **Runner:** `code/run_windows.py`. **Tables:** `code/analyze.py`: Linux's, unchanged except for Windows paths, so every definition (before snapshot, real settle, the spec rule, verdicts) is identical.

**Status:** Windows written. Linux: `../linux/findings.md`. macOS not measured.

---

## Machine

| Label | OS and exact version | CPU | RAM | Screen | Notes |
|---|---|---|---|---|---|
| A-win | Windows 11 25H2, build 26200.9711 | Intel Core Ultra 5 125H, 18 threads | 8 GB | 1920×1080, 150% | Plugged in, Balanced. Notepad (Win11), Calculator, File Explorer, Settings. Windows at 0,0, 1100×800. Input by `SendInput` (real clicks and keys). **Main account**: the File Explorer, Settings and Notepad data are hashed (`NOTES.md`). |

---

## Short answer

- **Every app sends UIA events, fast.** The first event arrives 6–30 ms after the action (median per action).
  - The spec's Windows list (property-changed and structure-changed) is right but incomplete. The calculator's display changes arrive as **`property-changed:name` + a `notification` event**, and menus send `menu-opened` and focus events.
- **For quick actions the spec's rule never hears an event.** Typing, pressing 7, opening a menu and Tab all finish sending before 300 ms.
  - So the rule falls back to polling (20 of 20).
  - It snapshots at 390–620 ms while the real settle was 80–135 ms: **wasteful** (typing 5/5, menu 5/5, press 7 3/5).
- **For slow actions the events work as the spec intends.**
  - Save As dialog: events up to ~1.0 s; the rule fires at 1.17 s; ok 4/5, early 1/5.
  - Opening a 30-item folder: the rule fires at 1.02 s, real settle 0.53 s; wasteful.
- **The rule is too early for timed reactions,** the same as Linux.
  - **Tooltip:** Notepad shows it ~820–930 ms after the pointer stops; the rule snapshots at ~400 ms, **early 5/5**.
  - **Tab in Settings:** the focus moves at once, but a description pops up ~740–900 ms later; **early 5/5**.
- **The churn line of 12 does not separate small from big on Windows.**
  - A WinUI tooltip changes **25** nodes (the spec expects 1–3).
  - The first typed letter changes **40**: the window title gains a `*`, and every fingerprint below it changes.
  - Otherwise: small actions 2–10 nodes, big ones 51–129.
- **No ambient churn:** 0 changed nodes in 30 s for all four apps. But **events still trickle** (1–22 in 30 s), mostly from senders that no longer exist, which a recorder cannot attribute.
- **The diff is fast** (1.5 ms for 2,423 nodes, 16 ms for 15,023). With cache requests, the 50 ms polling is reachable for small apps (walks of 37–55 ms), not for File Explorer (73 ms) or the Save As dialog (138 ms).

---

## Findings

### F1 — Which events arrive · **Contradicts** (spec point 2: the Windows subscription list is incomplete)

- **The spec says:** `replay-engine.md`, "After-snapshot timing": on Windows, `AddPropertyChangedEventHandler` and `AddStructureChangedEventHandler`.
- **What we saw** (events from the app's process after the action, 5 reps each; handlers on the desktop root, subtree):

  | Action | Events per rep (median) | Kinds (top) |
  |---|---|---|
  | type one letter (Notepad) | 5 | `property-changed:name`, `text-changed`, `text-selection-changed`, `property-changed:value`, `structure-changed` |
  | press 7 (Calculator) | 11 | `property-changed:name` (the display "Display is 7"), `structure-changed`, `property-changed:is-offscreen`, **`invoked`, `notification`**, focus |
  | open the File menu (Notepad) | 49 | `structure-changed:child-added` (212 in 5 reps), focus 20, **`menu-opened`** 5, `invoked` 5 |
  | Save As (Notepad, Ctrl+Shift+S) | 376 | bounding-rectangle 510, `structure-changed` 750+, `window-closed` 157, `property-changed:name` 154, expand-collapse 103 |
  | open a 30-item folder (File Explorer) | 226 | `structure-changed:child-added` 408, `property-changed:name` 211, bounding-rectangle 125, `layout-invalidated` 105 |
  | hover until tooltip (Notepad "Add New Tab") | 8 | `structure-changed:child-added`, **`tooltip-opened`**, `property-changed:name` |
  | Tab (Settings) | 11 | `structure-changed`, is-offscreen, focus, `tooltip-opened/closed` |

- **What should change in the spec:** on Windows, also subscribe to automation events (`MenuOpened`, `ToolTipOpened`, `Invoke_Invoked`, `Window_WindowOpened`, text-changed), the focus-changed handler and `Notification`. With only the two the spec names, a menu shows up as structure changes alone.
  - Also: **register before the action.** The rule's "subscribe at 300 ms" misses everything that quick actions send (F2).

### F2 — The 300 ms baseline swallows quick actions' events; the rule falls back to polling · **Contradicts** (spec points 1–3)

- **What we measured** (ms after the action; real settle = end of the walk of the last snapshot that differed; Linux's definitions):

  | Action | n | First event | Last event (median) | Real settle: median (max) | Spec rule fires (median) | How | Verdict |
  |---|---|---|---|---|---|---|---|
  | type one letter | 5 | 8 | 12 | 85 (93) | 436 | polling ×5 | wasteful ×5 |
  | press 7 | 5 | 14 | 23 | 124 (3,385) | 439 | polling ×5 | wasteful ×3, ok ×1, early ×1 |
  | open menu | 5 | 18 | 73 | 135 (177) | 433 | polling ×5 | wasteful ×5 |
  | Tab (Settings) | 5 | 6 | 704 | 742 (907) | 425 | polling ×5 | **early ×5** |
  | hover → tooltip | 5 | 820 | 843 | 872 (928) | 398 | polling ×4, events ×1 | **early ×5** |
  | open a 30-item folder | 5 | 30 | 869 | 528 (629) | 1,019 | **events ×5** | wasteful ×5 |
  | Save As dialog | 5 | 24 | 1,032 | 1,182 (1,307) | 1,167 | **events ×5** | ok ×4, early ×1 |

  - The spec's stages are about right: a first reaction within 6–30 ms, settled within 85 ms–1.3 s.
  - **Quick actions:** every event comes before 300 ms, so nothing arrives in 300–500 ms and the fallback runs: 2–4 extra walks, 300–350 ms lost per step. The same as Linux.
  - **Slow actions** (dialog, folder): the events keep coming past 300 ms and the timer works as designed. That is the case the rule was built for, and it does not exist on Linux's GTK4 apps.
  - **Press 7, rep 0:** the calculator changed again at 3.4 s (the history list updated after the first calculation); the rule snapshotted at 433 ms.
- **What should change in the spec:** as on Linux, subscribe before the action, start the quiet timer at the action (or the first event), and keep 300 ms only as a minimum. On this data that gives max(300, last event + 150): ~300 ms for the quick actions, and the same as now for the dialog.

### F3 — Reactions on the app's own timer come after the rule · **Spec silent**

- **Tooltip:** Notepad's tooltip appears **820–930 ms** after the pointer stops; Linux's GTK4 tooltip appeared at ~600 ms. The rule fired at ~400 ms, 5/5 early. Its `tooltip-opened` event comes at the very moment, but after the rule has already snapshotted.
- **Settings, Tab:** the focus moves at once (event at 6 ms), but a description appears ~0.7–0.9 s later. The rule is early 5/5.
- **What should change in the spec:** as on Linux: hover is the case where the user waits on purpose. The recorder needs to wait for `ToolTipOpened` (Windows) or about 1 s, not 300 + 150 ms.

### F4 — The churn line of 12 does not separate small from big on Windows · **Contradicts** (spec point 6)

- **What we measured** (diff of before vs final, 5 reps each; added + removed + changed; bounds not counted):

  | Action | Churn: median (range) | Bounds-only (not counted) |
  |---|---|---|
  | press 7 | 4 (2–6) | 2 |
  | type one letter | 5 (5–**40**) | 0 |
  | Tab (Settings) | 10 (2–10) | 0 |
  | **hover → tooltip** | **25** (25–25) | 3 |
  | open menu | 51 (50–51) | 3 |
  | open a 30-item folder | 107 (107–107) | 5 |
  | Save As dialog | 129 (129–129) | 5 |

  - **The tooltip is 25, not 1–3.** The WinUI tooltip popup adds 14 nodes, removes 9 and changes 2 in Notepad's window. With the line at 12 it counts as a "real" change.
  - **The first letter typed into a saved document is 40.** The title becomes `*notes.txt - Notepad`. The spec's fingerprint for a node without an automation id includes its parent's fingerprint (`role|name|@parent_fp/index`), so every id-less node under the window gets a new fingerprint: 19 "added" and 20 "removed" that are the same nodes.
  - The later letters change 5.
- **What should change in the spec:**
  - The line cannot be one number for both OSes. On Windows, tooltips (25) overlap with nothing but sit far above "1–3".
  - A line between 25 and 51 (say 40) separates this corpus, except for the title-change case.
  - **Fix the fingerprint cascade:** do not chain fingerprints through a window whose name is a document title, or match by structural position when only an ancestor's name changed. Otherwise a title change looks like a whole new window.

### F5 — No ambient churn, but events trickle · **Number** (spec point 7)

- **What we measured:** each app left alone for 30 s, read every 500 ms (61 snapshots), with the event logger on.

  | App | Snapshots that differed | Events in 30 s | Kinds |
  |---|---|---|---|
  | Calculator | 0 | 8 | `window-closed` 4, `child-removed` 4 |
  | Notepad | 0 | 8 | `window-closed` 4, `child-removed` 4 |
  | File Explorer | 0 | 1 | focus 1 |
  | Settings | 0 | 22 | `window-closed` 11, `child-removed` 11 |

  - The tree never changed.
  - The events are mostly from **senders already gone** (UIA cannot tell which process a closed window or a removed child belonged to; the logger records them as pid 0). A recorder that keeps them resets its 150 ms quiet timer for nothing. One that drops them may miss a real dialog closing.
- **What should change in the spec:** nothing for the tree. The quiet timer should only count events it can attribute to the target window.

### F6 — The diff is cheap; with cache requests, polling nearly reaches 50 ms · **Confirms** (spec points 4 and 5)

| Snapshot | Nodes | Diff median | p10–p90 |
|---|---|---|---|
| Calculator | 77 | 0.025 ms | 0.024–0.029 |
| Chrome, 400-row table | 2,423 | **1.5 ms** | 1.4–1.9 |
| Chrome, 2,500-row table | 15,023 | 16 ms | 13.7–21.5 |

- **One poll** (a whole app, one cache request per top-level window) took 37–55 ms for Notepad, Calculator and Settings, 73 ms for File Explorer and 138 ms with the Save As dialog open. So "every 50 ms" (spec point 3) holds for small apps on Windows and not for Explorer or dialogs. Linux, without batching, was 54–155 ms.
- **Bounds:** 0–5 nodes per action changed only in bounds, so excluding bounds loses almost nothing.
- **What should change in the spec:** nothing for the diff. For the fallback, use back-to-back walks with cache requests.

---

## Numbers

| What | Machine | n | Median | Min | Max | Unit |
|---|---|---|---|---|---|---|
| First event after the action, type one letter | A-win | 5 | 8 | — | — | ms |
| Real settle, type one letter | A-win | 5 | 85 | — | 93 | ms |
| Real settle, open menu | A-win | 5 | 135 | — | 177 | ms |
| Real settle, Save As | A-win | 5 | 1,182 | — | 1,307 | ms |
| Tooltip appears after hover | A-win | 5 | 872 | 864 | 928 | ms |
| Spec-rule snapshot moment (medians of the 7 actions) | A-win | 35 | 436 | 398 | 1,167 | ms |
| Diff, 2,423 nodes | A-win | 100 | 1.54 | 1.41 | 4.54 | ms |
| Diff, 15,023 nodes | A-win | 100 | 16.1 | 12.1 | 31.6 | ms |
| One cached walk of the app (46–188 nodes) | A-win | per action | 37–138 | | | ms |

Full tables: `data/analysis.md`. Raw files: `data/reps/<action>-<rep>/` (`events.jsonl`, `poll.jsonl.gz`, `meta.json`) and `data/ambient/`.

---

## Things that did not work

- **The event logger crashed with heap corruption (0xC0000374), and the first two runs lost events.**
  - The `windows` crate (0.62) hands the property-changed handler UIA's VARIANT by value and frees it on return; UIA then frees it again. After a few string-valued property events the process died, and every event of that repetition was lost (events are printed at exit).
  - In the first run this looked like "no events" for the menu, dialog, folder, tooltip and Tab actions (14 of 35 repetitions).
  - Fixed in `observe_win.rs` (the handler blanks the copy before returning; a comment explains why), and verified: 3/3 clean exits with ~100 events where it had crashed 3/3.
  - **All 35 repetitions and the ambient runs were redone with the fixed logger.** Only the redone data is here.
- **The logger also moved to one subscription per action.** It now runs across all 5 repetitions, started 3 s before the first, and its events are split by repetition time. This matches how a recorder would subscribe.
- **The tooltip action failed once when it ran right after the Save As repetitions** (no tooltip in 5 reps). It was redone on its own; the 5 reps here all show the tooltip.
- The browsers experiment's "UIA listener before launch" rows used the crashing logger; they were redone with the fixed one (see that experiment's notes).

---

## Surprises and open questions

- File Explorer and the Save As dialog keep sending events for ~1 s after their tree has settled (layout, bounds). The event rule waits for them; ground truth says the change was over at ~0.5 s for the folder.
- Win11 Notepad's tooltip takes ~870 ms; GTK4's took ~600 ms. Any fixed wait will be wrong for some app.
- Chrome and VS Code after a click were not measured here (the brief's set is native apps).

---

## How to re-run this

```
cd code/dumper && cargo build --release          (MSVC toolchain)
cd .. && python -I run_windows.py OUT\A-win all      (7 actions × 5, ambient, diffbench; uses the screen ~20 min)
python -I run_windows.py OUT\A-win actions hover-tooltip     (one action again)
python -I redact.py SALTFILE OUT\A-win\reps OUT\A-win\ambient   (before sharing: hashes names)
python -I -X utf8 analyze.py OUT\A-win > analysis.md
```
