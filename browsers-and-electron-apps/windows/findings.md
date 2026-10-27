# Findings — browsers-and-electron-apps (Windows)

**Who:** Rudra (run unattended by Claude Code, 2026-10-27)
**Code:** `code/` here.
- **Runner:** `run_windows.py` (`cold`, `switch`, `persist`); `listener_recheck.py` (the listener rows again).
- **Readers** (`readers.py`): the dumper, `msaa_probe.py`, `netuia_probe.ps1`.
- **Other scripts:** `detail.py` (tasks 5–6), `wake_probe.py` (the Chrome anomaly), `analyze.py` (tables).
- **The dumper** is `../../how-the-screen-changes-after-a-click/windows/code/dumper` (the accessibility-tree-first-look dumper plus `events`), sha256 prefix `d8a084f17424244c`.

**Status:** Windows written. The Linux findings are in `../linux/findings.md`; macOS is not measured.

---

## Machine

| Label | OS and exact version | CPU | RAM | Screen | Notes |
|---|---|---|---|---|---|
| A-win | Windows 11 25H2, build 26200.9711 | Intel Core Ultra 5 125H, 18 threads | 8 GB | 1920×1080, 150% | Plugged in, Balanced. Chrome 156.0.8078.47, Edge 156.0.4314.42, VS Code 1.143.1. **Main account**, not `habit-test` (unattended: switching accounts needs a person). Defender and Quick Heal active. |

**What "cold" means here.** Every row starts the app with a new, empty profile: `--user-data-dir` (and `--extensions-dir` for VS Code).
- That is a separate browser process tree, never touched by any accessibility client, with no extensions.
- The user's own Chrome and VS Code kept running in their own profiles.
- The system screen-reader flag (`SPI_GETSCREENREADER`) was off at the start of every row.
- Window 1100×900 at 0,0.

---

## Short answer

- **Windows is the opposite of Linux. Asking wakes Chromium up, without any special switch.**
  - On a cold start, the first UIA read never has the web content: Chrome 36 nodes, Edge 50, VS Code 14 (only the frame).
  - **The next read, 0.5–1 s later, does**: the Submit button or VS Code's Explorer is there.
  - 10/10 for Edge and 10/10 for VS Code when reading every 500 ms. Chrome: 3/10 in that series, 10/10 in a repeat series, see F6.
  - Both the COM UIA reader (the dumper) and .NET's managed UIA reader wake it.
  - **MSAA reads alone never wake it** (0 of 3 apps in 30 s). Once it is on, MSAA sees the content too.
- **Two ways make the content present on the very first read:**
  - `--force-renderer-accessibility`;
  - a UIA client with desktop-wide event handlers registered before the app starts, which is how a screen reader such as Narrator listens.
  - Setting the system screen-reader flag does not; it behaves like plain reads.
- **Once on, it stays on**: present at once after 5, 30, 60 and 120 s with no client reading.
- **A web button looks like a native one, and better than on Linux.**
  - Role Button, name "Submit", Invoke pattern, and pressing it through UIA works.
  - **The HTML `id` is the UIA AutomationId** (`submit`, `fake`, `amount`, `save-btn`), and the CSS class is the ClassName.
  - The div button is indistinguishable from a real one: Button, Invoke, AutomationId `fake`.
- **Almost nothing on the spec's "what the OS tree misses" list is missing in Chrome on Windows.**
  - Present: the full URL (the Document's Value), ARIA (described-by text, haspopup, required/invalid), the CSS class, Shadow DOM (open and closed), and single-page-app navigation.
  - Missing: CSS selectors as such, `data-*` attributes, and `aria-controls` (ControllerFor was empty).
- **The real-page cost is lower than on Linux, but still above the spec's budget.**
  - Wikipedia "Accessibility" has **1,990** UIA nodes. It takes 2.4 s per unbatched walk and **148 ms** with one cache request.
- **Side effect:** VS Code started with `--force-renderer-accessibility` switches itself into **"Screen Reader Optimized"** mode: a status-bar badge and a changed title bar. Woken by reads, it does not.

---

## Findings

### F1 — Cold, the content is missing on the first read and present on the second · **Contradicts** (spec points 1–3, as written), and differs from Linux

- **The spec says:** browsers "expose their web page content as an accessibility tree to the operating system … No special browser integration required"; "a well-built Electron app is groundable and actionable same as a native one."
- **What we measured:** nodes per read; ✓ = Submit (browsers) or the Explorer tab (VS Code) is present. One fresh profile per row.

  | App | Method | Reader | 0 s | 1 s | 5 s | 30 s | after a click |
  |---|---|---|---|---|---|---|---|
  | Chrome | nothing | dumper (COM UIA) | 36 | **48 ✓** | 48 ✓ | 48 ✓ | 48 ✓ |
  | Chrome | no reads until 30 s | dumper | — | — | — | **40** | 48 ✓ |
  | Chrome | nothing | MSAA | 233 | 234 | 234 | 234 | 234 (**never**) |
  | Chrome | nothing | .NET UIA | 37 | 45 ✓ | 48 ✓ | 48 ✓ | 48 ✓ |
  | Chrome | screen-reader flag before launch | dumper | 37 | 45 ✓ | 48 ✓ | 48 ✓ | 48 ✓ |
  | Chrome | screen-reader flag at 1 s | dumper | 37 | 45 ✓ | 48 ✓ | 48 ✓ | 48 ✓ |
  | Chrome | **UIA event listener before launch** | dumper | **45 ✓** | 45 ✓ | 48 ✓ | 48 ✓ | 48 ✓ |
  | Chrome | **`--force-renderer-accessibility`** | dumper | **45 ✓** | 48 ✓ | 48 ✓ | 48 ✓ | 48 ✓ |
  | Edge | nothing | dumper | 50 | 58 ✓ | 61 ✓ | 61 ✓ | 61 ✓ |
  | Edge | no reads until 30 s | dumper | — | — | — | 53 | 61 ✓ |
  | Edge | nothing | MSAA | 281 | 281 | 282 | 282 | 282 (never) |
  | Edge | UIA event listener before launch | dumper | 58 ✓ | 58 ✓ | 61 ✓ | 61 ✓ | 61 ✓ |
  | Edge | `--force-renderer-accessibility` | dumper | 58 ✓ | 58 ✓ | 61 ✓ | 61 ✓ | 61 ✓ |
  | VS Code | nothing | dumper | 14 | 147 ✓ | 147 ✓ | 154 ✓ | 154 ✓ |
  | VS Code | no reads until 30 s | dumper | — | — | — | 14 | 154 ✓ |
  | VS Code | nothing | MSAA | 16 | 16 | 16 | 16 | 16 (never) |
  | VS Code | UIA event listener before launch | dumper | 146 ✓ | 147 ✓ | 152 ✓ | 154 ✓ | 154 ✓ |
  | VS Code | `--force-renderer-accessibility` | dumper | 149 ✓ | 150 ✓ | 157 ✓ | 157 ✓ | 157 ✓ |

  The rows for .NET UIA and the screen-reader flag for Edge and VS Code match Chrome's; they are all in `data/analysis.md`.
  - **"No reads until 30 s"** shows that it is the asking that wakes it, not time. At 30 s, the first read still had no content; the next one did.
  - **MSAA reads never wake it.** The 233–282 MSAA objects are the browser's own frame, toolbar and menus.
  - **After the content was on, MSAA saw it** (F3): Submit found, 10 objects inside the document.
  - **The "UIA event listener before launch" rows were checked again.** The first run's listener was the event logger before its heap-corruption fix (how-the-screen-changes `NOTES.md`), so it could have died early.
    - With the fixed logger, alive at every read, 3 starts per app: the content was there on the **first** read in 8 of 9 (Edge 3/3, VS Code 3/3, Chrome 2/3; the third Chrome start had it at 1 s).
    - `data/cold-listener-recheck.jsonl`.
- **How:** A-win, `run_windows.py cold`. Each row is one cold start, and each read is a fresh reader process.
- **What should change in the spec:**
  - On Windows, "no special integration" holds only for UIA clients, and only after a first, empty read.
  - A recorder should read once (or register its UIA event handlers) as soon as a Chromium or Electron window appears, and read again ≥ 0.5 s later.
  - An MSAA-only reader sees nothing.
  - The spec should also note the platform difference: on Linux nothing short of `--force-renderer-accessibility` worked.

### F2 — Time to content: one more read (0.5 s) without the flag, the first read with it · **Number** (task 4)

- **What we measured:** a new dumper process every 500 ms from the moment the window appeared, 10 cold starts per app and method.

  | App | Method | Found | Median | min–max | Nodes on the first read |
  |---|---|---|---|---|---|
  | Chrome | no flag (reads only) | 3/10 (+10/10 in the repeat series, F6) | 0.50 s | 0.50–0.52 | 36.5 |
  | Chrome | `--force-renderer-accessibility` | 9/10 | 0.00 s | 0.00–2.55 | 45 |
  | Edge | no flag | 10/10 | 0.53 s | 0.50–0.53 | 50 |
  | Edge | flag | 10/10 | 0.00 s | 0.00–0.03 | 58 |
  | VS Code | no flag | 10/10 | 0.50 s | 0.50–0.52 | 14 |
  | VS Code | flag | 10/10 | 0.00 s | 0.00–0.02 | 143 |

  - Without the flag, the content was always there on the **second** read: one read interval after the first, whatever the interval.
  - VS Code does not need Linux's ~1.2 s of Electron start-up once a client has asked.
- **What should change in the spec:** the "lazily populated bridge" (spec point 4) is real on Windows and costs exactly one read. A recorder that snapshots once, at the moment a Chromium window is first focused, gets an empty web area.

### F3 — Once on, it stays on, for any client · **Number** (Q4)

- **What we measured:**
  - Woken by repeated reads.
  - Then **no client read the app** for 0, 5, 30, 60 and 120 s (cumulative).
  - Then one MSAA read and one dumper read.
  - The content was present at once, every time, in all three apps: Chrome 244 MSAA objects ✓ / 48 UIA nodes ✓; Edge 292 / 61; VS Code 293 / 154.
- **What should change in the spec:** nothing. Note that waking is per browser process: every new browser or Electron process needs its own first read.

### F4 — A web button looks like a native button, ids included · **Confirms** (Q3)

| Element | ControlType | Name | AutomationId | ClassName | Patterns | Default action | Pressed through UIA |
|---|---|---|---|---|---|---|---|
| `<button id=submit>Submit` (Chrome) | Button | Submit | **submit** | — | Invoke | Press | ✓ title → "Pressed: Submit" |
| `<div role=button id=fake>` (Chrome) | Button | Fake button made from a div | **fake** | — | Invoke | Press | ✓ title → "Pressed: Fake" |
| `<input id=amount>` (Chrome) | Edit | Amount (from its label) | **amount** | — | Value | — | — |
| Calculator "=" (native, XAML) | Button | Equals | equalButton | Button | Invoke | Press | — |
| VS Code Explorer | TabItem | Explorer (Ctrl+Shift+E) | (empty) | action-item icon checked | ExpandCollapse, SelectionItem | Switch | — |

- **Unlike Linux** (where `accessible_id` was empty and the id was only an attribute), Chrome on Windows puts the HTML `id` straight into the AutomationId. The spec's automation-id strategy works for web content on Windows as it is.
- The div button cannot be told from a real button through UIA. Only the AriaRole and the missing native semantics would show it, and here both say "button".
- **What should change in the spec:** nothing on Windows. Note that the id is present on Windows and absent on Linux.

### F5 — Most of "what the OS tree misses" is present · **Contradicts** (spec point 5)

| Spec says missing | What Chrome exposed through UIA |
|---|---|
| full URL | **present**: the Document element's Value is the full URL (`file:///…/aria.html`, `https://github.com/rust-lang/rust/tree/main/library`). The address bar's Value is there too, without the scheme. |
| ARIA attributes | **present**: `aria-describedby` → FullDescription "Saves the draft"; `aria-haspopup`, `aria-expanded`, `aria-required`, `aria-invalid` → AriaProperties (`haspopup=menu;expanded=false…`), IsRequiredForForm true, IsDataValidForForm false. **Missing:** `aria-controls` (ControllerFor empty) and DescribedBy (empty; the text came through FullDescription). |
| Shadow DOM | **present**: "Shadow button open" and "Shadow button closed" are both in the tree. |
| SPA route change | **visible**: GitHub, logged out. Invoking the link "library, (Directory)" navigated without a reload. The window title ("rust/library at main …"), the document name and the document URL all changed. |
| CSS selectors | **partly**: the class is the ClassName (`btn primary`) and the id is the AutomationId. `data-testid` is not exposed anywhere. |

- **What should change in the spec:** shorten the list for Chrome on Windows to CSS selectors, `data-*` attributes and `aria-controls`. Firefox is not tested.

### F6 — Once, for about 3 minutes, Chrome showed no page content to anyone · **Spec silent** (an anomaly, cause unknown)

- **What we saw:** in the `switch` series (18:00–18:03), 7 consecutive cold Chrome starts without the flag never showed any page content in 60 reads over 30 s. The window had the right title, 36–40 nodes and no Document.
  - The next two starts **with** the flag were also affected: one never got content, one got it after 2.55 s.
  - Then it recovered by itself. The remaining 8 flag starts had content on the first read.
  - A repeat series 40 minutes later (`wake_probe.py`) woke 10/10 at 0.5 s with reads alone.
  - Edge and VS Code were never affected.
- **Not known:** why. It hit the flag too, so it is not the wake-up heuristic. Candidates are Chrome's first-run work in a fresh profile, or the system's antivirus; neither was tested.
- **What should change in the spec:** "the web content is not there yet" must be handled as a normal state, with a retry, not as "this page has no buttons". The recorder can tell it apart: the frame has the page's title but no Document element.

### F7 — A real page: 1,990 nodes, 2.4 s unbatched, 148 ms batched · **Number** (task 6)

- **What we measured** (Chrome with the flag, the English Wikipedia article "Accessibility", n = 10 after one warm-up):

  | Read | Nodes | Median | min–max |
  |---|---|---|---|
  | one property per call | 1,990 (depth 19) | 2,378 ms | 2,235–2,838 |
  | one cache request, whole tree | 1,990 | **148 ms** | 145–150 |

  - JSON 617 KB, gzip 75 KB (12%). GitHub's repository page: 657 nodes.
  - Linux (AT-SPI, no batching) had 4,518 nodes for the same article: AT-SPI exposes more text nodes. That took 2,284 ms.
  - The over-10,000-node page is the PR 4 follow-up: 15,043 nodes, 0.89 s batched (`accessibility-tree-first-look/pr4-followup`).
- **What should change in the spec:** on Windows the batched read of a big real page fits a ~150 ms budget. An unbatched one does not.

### F8 — The flag puts VS Code into "Screen Reader Optimized" mode · **Spec silent** (Q4 side effects)

- **What we saw:** screenshots taken at the end of every row.
  - Chrome and Edge are pixel-identical with and without the flag. One Edge row differs only in the title bar's active/inactive colour.
  - **VS Code with `--force-renderer-accessibility` shows a "Screen Reader Optimized" badge in the status bar and a different title bar**: 9,372 pixels differ.
  - VS Code woken by reads, the screen-reader flag or a UIA listener showed no badge.
  - In that mode VS Code changes behaviour for the user (for example word wrap and suggestions).
- **Memory** (working set of the app's processes at 30 s): Chrome 699–718 MB, Edge 601–628 MB, VS Code 1,560–1,706 MB. The flag rows are inside each app's spread.
- **What should change in the spec:** on Windows the flag is not needed, and for Electron apps it is not harmless. Prefer waking by a UIA read or a UIA event subscription.

---

## Numbers

| What | Machine | n | Median | Min | Max | Unit |
|---|---|---|---|---|---|---|
| Cold first read has the content (no flag, no listener), all apps, all UIA readers | A-win | 15 | 0 of 15 | — | — | rows |
| Edge, no flag: time to Submit, reading every 500 ms | A-win | 10 | 0.53 | 0.50 | 0.53 | s |
| VS Code, no flag: time to Explorer | A-win | 10 | 0.50 | 0.50 | 0.52 | s |
| Chrome, no flag: time to Submit (repeat series) | A-win | 10 | 0.50 | 0.50 | 0.53 | s |
| Any app + flag: time to the marker | A-win | 30 | 0.00 | 0.00 | 2.55 | s |
| Wikipedia, nodes | A-win | 11 | 1,990 | — | — | nodes |
| Wikipedia, unbatched walk | A-win | 10 | 2,378 | 2,235 | 2,838 | ms |
| Wikipedia, whole-tree cache | A-win | 10 | 148 | 145 | 150 | ms |

---

## Things that did not work

- **The first details run read a leftover window.** The form comparison came back empty because an earlier step's Chrome window with the same title was still closing when the next one started. Fixed (wait until no window has that title), rerun.
- **GitHub's link name is "library, (Directory)"**, not "library". The first SPA attempt did not find it; it is now matched by prefix.
- **Firefox:** not installed on this machine, and not installed by this unattended run.
- **Discord, Slack:** not installed. **Teams** (new, WebView2) is installed and signed in to the user's own account; it was not opened, for privacy. **VS Code is the only Electron app tested** on Windows too.
- **Accessibility Insights:** not installed. The "inspector" readers are the .NET UIA client and MSAA.

## Surprises and open questions

- What makes the second UIA read see content, the read itself or the time since the first? "No reads until 30 s" says it is the read. A UIA listener alone (no read) is enough too.
- F6: what blocked Chrome's page content for about 3 minutes?
- Firefox (Gecko) remains the most important untested row, on both OSes.

## How to re-run this

```
cd code
python -I run_windows.py cold    OUT chrome,edge,vscode
python -I run_windows.py switch  OUT chrome,edge,vscode
python -I run_windows.py persist OUT chrome,edge,vscode
python -I detail.py OUT
python -I wake_probe.py OUT chrome:10,edge:5
python -I listener_recheck.py OUT
python -I -X utf8 analyze.py OUT > analysis.md
```
(the dumper from `how-the-screen-changes-after-a-click/windows/code/dumper`, built with `cargo build --release` and the MSVC toolchain)
