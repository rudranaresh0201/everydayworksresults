# Findings — how-the-screen-changes-after-a-click

**Who:** Rudra
**Code:** branch `exp/how-the-screen-changes-after-a-click` (never merged; kept locally).
- **The tools:** the accessibility-tree-first-look dumper with three added modes (`code/dumper/src/observe.rs`):
  - `events`: the AT-SPI event logger.
  - `poll`: ground truth. It walks the whole app every 50 ms and records the spec fingerprints.
  - `diffbench`: the spec's hash-join diff, timed.
- **Clock:** every timestamp is CLOCK_MONOTONIC. The driver records the action time on the same clock (`time.monotonic`), so the click, the events and the snapshots share one time line.
- **Runner:** `code/run_linux.py`. Tables: `code/analyze.py`, whose docstring fixes every definition (before snapshot, real settle time, the spec rule, verdicts).
- **Measured binary:** `dumper` sha256 prefix `226701b3856e924c`.

**Status:** Linux written. Windows and macOS not measured yet.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-38 | X11: private `Xvfb` 1920×1080 + Openbox, no compositor | Intel Core Ultra 5 125H, 18 threads | 6,928 MB usable (8 GB) | 1920×1080, 100% | Plugged in, balanced. GTK 4.22.4, at-spi2-core 2.60.4, gnome-text-editor 50.1, gnome-calculator 50.0, nautilus 50.2.2, gnome-control-center 50.3. Animations on. Nothing else running during the action runs. |
| win, mac | — | — | — | — | — | not measured yet |

The private display had its own D-Bus session and AT-SPI bus, and the accessibility setting was on. Each window was 1100×800 at the top-left corner. Input went through XTEST (`xdotool`), so the apps received real key presses and clicks.

---

## Short answer

- **All four GNOME apps send change events, and they send them fast.** The first event arrived 8–95 ms after the action (median per action).
  - **The spec's Linux list is incomplete.** It names `object:state-changed` and `object:children-changed`. But 4 of 5 calculator presses sent **only** `object:text-changed:insert`.
- **The spec's rule never sees an event.** The apps finish sending before the 300 ms baseline ends, so the 300–500 ms window is silent.
  - All **35 of 35** actions therefore went to the polling fallback.
  - The rule's snapshot came at 420–690 ms. For quick actions (press 7: settled at 120 ms) that wastes 300–500 ms per step.
- **The rule is too early for slow reactions.**
  - **Tooltip:** it appears at ~600 ms (GTK's hover delay), and the rule fired at ~420 ms, 5 of 5 times.
  - **Editor:** typing one letter makes it autosave 3–4 s later (a progress bar appears and disappears). The rule cannot know about that.
- **12 is a good churn line on this corpus.**
  - Small actions changed 1–3 nodes: type, press 7, Tab, tooltip.
  - Big ones changed 68–152: menu 68, folder 69, Save As 152.
  - Nothing fell between 3 and 68.
- **No ambient churn.** All four apps, left alone for 30 s, did not change a single node and sent 0 events.
- **The diff is fast:** 1.6 ms for 3,784 nodes and 21.5 ms for 22,684. Taking the snapshots is the slow part: 50 ms polling was never reached (each walk took 54–155 ms).

---

## Findings

### F1 — Which events arrive · **Contradicts** (spec point 2, the Linux subscription list)

- **The spec says:** `replay-engine.md`, "After-snapshot timing": "Linux: AT-SPI object:state-changed / object:children-changed".
- **What we saw** (events from the app after the action, all 5 repetitions):

  | Action | Events per rep (median) | Kinds |
  |---|---|---|
  | type one letter (editor) | 5 | `children-changed:add/remove`, `bounds-changed`, `text-changed:insert` |
  | press 7 (calculator) | 1 | **`text-changed:insert` only, in 4 of 5**; once also `children-changed:add` + `state-changed:sensitive` |
  | open the main menu (editor) | 90 | `children-changed:add` 269, `state-changed:focused/active/defunct/pressed`, `bounds-changed` |
  | Save As dialog (editor) | 18 | `bounds-changed`, `children-changed:add`, `state-changed:focused/active/showing/visible`, `window:deactivate` |
  | open a 30-item folder (files) | 114 | `children-changed:add/remove`, `bounds-changed`, `state-changed:defunct/selected`, `property-change:accessible-name` |
  | hover until tooltip (editor) | 3 | `children-changed:add`, `bounds-changed` |
  | Tab (settings) | 7 | `state-changed:selected/focused`, `selection-changed` |

- **How:** A-lx-xvfb. `dumper events` registers `object:`, `window:`, `focus:` and `document:` with the registry, then keeps only the events sent by the app under test.
- **What should change in the spec:** subscribe to all `object:` events on Linux, at least `text-changed`, `property-change` and `selection-changed` as well. A value change in a text field (the calculator display) is otherwise invisible to the quiet timer.

### F2 — The 300 ms baseline swallows every event, so the rule always falls back to polling · **Contradicts** (spec points 1–3)

- **The spec says:**
  - "a click triggers app processing (0-50ms), DOM updates (50-200ms), animations (200-500ms) …"
  - Then: wait 300 ms, subscribe, run a 150 ms timer.
  - "if no AX events fire within 200ms … fall back to snapshot polling."
- **What we measured** (ms after the action; real settle = end of the walk of the last snapshot that differed):

  | Action | n | First event | Last event (median) | Real settle: median (max) | Spec rule fires (median) | How | Verdict |
  |---|---|---|---|---|---|---|---|
  | press 7 | 5 | 11 | 11 | 120 (159) | 480 | polling ×5 | wasteful ×5 |
  | Tab (settings) | 5 | 9 | 10 | 225 (249) | 687 | polling ×5 | wasteful ×5 |
  | open menu | 5 | 8 | 510 | 205 (451) | 508 | polling ×5 | wasteful ×4, ok ×1 |
  | Save As dialog | 5 | 59 | 202 | 354 (565) | 668 | polling ×5 | wasteful ×5 |
  | open folder | 5 | 95 | 118 | 368 (426) | 595 | polling ×5 | wasteful ×5 |
  | hover → tooltip | 5 | 9 | 519 | 616 (642) | 424 | polling ×5 | **early ×5** |
  | type one letter | 5 | 8 | 4,174 | 4,252 (4,611) | 456 | polling ×5 | ok ×4, early ×1 (see F3) |

  - "Wasteful" = the rule fired more than 200 ms after the real settle.
  - "Early" = the snapshot it would have taken differs from the settled one.
- **What this means:**
  - The spec's stages are about right: first reaction within 8–95 ms, settled within 120–450 ms.
  - But almost every event comes **before** 300 ms. Starting the subscription at 300 ms means it hears nothing in the next 200 ms, and the fallback runs every time.
  - The fallback compares fingerprint sets "every 50 ms". The walks themselves took 54–155 ms, so the comparisons happen every 54–155 ms (F6). That costs 2–4 walks per step.
- **How:** A-lx-xvfb, 7 actions × 5 reps; the rule is computed from the event log (`analyze.py`, `spec_rule`).
- **What should change in the spec:**
  - Subscribe **before** the action, as the event logger here did. Start the 150 ms quiet timer at the first event or at the action, and keep 300 ms only as a minimum.
  - On this data that would snapshot at about max(300, last event + 150) ms: 300–360 ms for 5 of the 7 actions.

### F3 — Reactions that come later than the rule can wait for · **Spec silent**

- **Tooltip.** GTK4 shows a tooltip about 500 ms after the pointer stops (3 nodes added at 590–640 ms). The rule's snapshot at ~420 ms is before it, 5 of 5.
  - Its events arrive at 9 ms (a bounds change) and then at ~519 ms. The second burst falls after the rule has already snapshotted.
- **Autosave.** In gnome-text-editor, typing one letter is in the tree within 77–88 ms.
  - About 3.0 s later a `progress bar` node appears, and it disappears at about 4.0 s: the editor saving its draft.
  - The rule's snapshot at ~450 ms correctly has the letter and not the progress bar. Read literally, "the last change" of this action is at 4.3 s.
- **What should change in the spec:**
  - Say whether reactions the app starts on its own timer belong to the action. Examples: a hover delay, an autosave, a "saved" badge.
  - Hover is the case where the user waits on purpose. A recorder that snapshots at ~450 ms after a hover misses the tooltip it was waiting for.

### F4 — The churn line of 12 separates small from big here · **Confirms** (spec point 6, with a measured corpus)

- **The spec says:** `teaching-pipeline.md`, "The blind-spot probe": "a tooltip, a focus ring or a hover highlight moves one to three nodes, while a dialog opening or a list re-rendering moves dozens … a reasoned default and has not yet been measured."
- **What we measured** (diff of before vs final, 5 reps each; added + removed + changed):

  | Action | Churn (median, range) | Of which bounds-only (not counted) |
  |---|---|---|
  | press 7 | 1 (1–3) | 0 |
  | type one letter | 2 (1–2) | 0 |
  | Tab | 2 (2–2) | 0 |
  | hover → tooltip | 3 (3–3) | 0 |
  | open menu | **68** (68–68) | 1 |
  | open a 30-item folder | **69** (67–69) | 3 |
  | Save As dialog | **152** (152–152) | 0 |

  Nothing lands between 3 and 68, so the spec's "one to three" vs "dozens" is exactly what we saw.
- **What should change in the spec:** keep 12; anything from 4 to about 60 separates this corpus. Note the corpus: 4 GNOME apps, 7 actions, 35 samples.

### F5 — No ambient churn in idle GNOME apps · **Number** (spec point 7)

- **What we measured:** editor, calculator, files and settings were each left untouched for 30 s, read every 500 ms (61 snapshots each) with the event logger running. **0 snapshots differed and 0 events arrived**, in all four. The editor's blinking cursor sends nothing.
- **What should change in the spec:** nothing. Note that ordinary desktop apps did not trickle events, so the worry "the 150 ms timer never expires" did not happen here. Web pages with clocks or tickers are untested on Linux.

### F6 — The diff is cheap; the snapshot is what costs · **Confirms** (spec points 4 and 5)

- **The spec says:** "~1-3ms for a 2,000-node window"; bounds are not compared.
- **What we measured:** the Rust implementation of the spec's hash join, 100 runs after a warm-up.

  | Snapshot | Nodes | Median | p10–p90 |
  |---|---|---|---|
  | calculator | 107 | 0.04 ms | 0.035–0.049 |
  | Chrome, 400-row table | 3,784 | 1.6 ms | 1.60–1.81 |
  | Chrome, 2,500-row table | 22,684 | 21.5 ms | 20.7–22.5 |

  - By contrast, one walk of the app tree took 54–155 ms (median per action) for 87–237 nodes.
  - So "compare every 50 ms" (spec point 3) cannot run at 50 ms on Linux: it runs every 54–155 ms.
  - **Bounds:** only 0–3 nodes per action changed in bounds alone, so leaving bounds out of the diff loses almost nothing on this corpus.
- **What should change in the spec:** nothing for the diff. The fallback's "every 50 ms" should become "back to back", or use the measured walk time.

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| First event after the action, press 7 | A-lx-xvfb | 5 | 11 | — | — | 9 | 12 | ms |
| Real settle, press 7 | A-lx-xvfb | 5 | 120 | — | — | — | 159 | ms |
| Real settle, Save As | A-lx-xvfb | 5 | 354 | — | — | — | 565 | ms |
| Real settle, open folder | A-lx-xvfb | 5 | 368 | — | — | — | 426 | ms |
| Tooltip appears after hover | A-lx-xvfb | 5 | 616 | — | — | 592 | 642 | ms |
| Spec-rule snapshot moment (medians of the 7 actions) | A-lx-xvfb | 35 | 508 | — | — | 424 | 687 | ms |
| Diff, 3,784 nodes | A-lx-xvfb | 100 | 1.62 | 1.60 | 1.78 | 1.60 | 1.99 | ms |
| Diff, 22,684 nodes | A-lx-xvfb | 100 | 21.7 | 21.1 | 22.3 | 20.8 | 24.8 | ms |
| Walk of the app tree (87–237 nodes) | A-lx-xvfb | per action | 54–155 | | | | | ms |

Full tables: `data/linux/analysis.md`. Raw files: `data/linux/reps/<action>-<rep>/` holds `events.jsonl`, `poll.jsonl.gz` and `meta.json` (the action time).

---

## Things that did not work

- **The menu and the tooltip were missed in the first run.** `where.py` turns a control's window-relative AT-SPI extents into a screen point. GTK4 here reports extents shifted by about (−17, −16) px (the window itself claims to start at (−5, −5)).
  - The large calculator keys and folder icons were hit anyway. The 34-px header buttons were missed: 0 events, 0 changes, and the screenshot showed no menu.
  - Those 10 reps were set aside (`superseded/` in the raw run) and redone with the offset added. Screenshots confirmed the menu and the tooltip.
  - The same GTK4 coordinate trouble showed up in finding-the-same-button-again.
- **F10 does not open gnome-text-editor's main menu,** so the menu is opened with a click.
- **Save As uses an in-process dialog:** the editor was started with `GDK_DEBUG=no-portals`. With the portal (the GNOME default), the dialog belongs to `xdg-desktop-portal-gtk`, a different application. A recorder watching only the editor would see just a `window:deactivate`.

---

## Surprises and open questions

- Event timestamps for one action arrive in bursts with the same millisecond (press 7: three events at 11 ms). GTK seems to flush them together after a frame.
- Opening the menu sends 90 events for 68 changed nodes. Opening a folder sends 114, including 73 `defunct`: the old items being destroyed.
- What does Chrome or VS Code (with the flag; see browsers-and-electron-apps) send after a click? Not measured here.

---

## How to re-run this

```
cd code
(cd dumper && cargo build --release)
python3 -I run_linux.py /var/tmp/hsc-run/out A-lx-xvfb all          # 7 actions x 5 + ambient (its own Xvfb :41)
python3 -I run_linux.py /var/tmp/hsc-run/out A-lx-xvfb rerun        # open-menu + hover with the GTK4 offset
python3 -I run_linux.py /var/tmp/hsc-run/out A-lx-xvfb diffbench
python3 -I analyze.py /var/tmp/hsc-run/out/A-lx-xvfb > analysis.md
```
