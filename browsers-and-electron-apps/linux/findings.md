# Findings — browsers-and-electron-apps

**Who:** Rudra
**Code:** branch `exp/browsers-and-electron-apps` (never merged; kept locally).
- **Readers:**
  - `code/dumper/`: the accessibility-tree-first-look dumper, unchanged.
  - `code/probe.py`: pyatspi, the library the Accerciser inspector is built on.
  - `code/spa_probe.py`.
- **Runner:** `code/run_linux.py` (cold, cold-extra, switch, detail). Tables: `code/analyze.py`. Private display: `code/xs`.
- **Measured binary:** `dumper` sha256 prefix `7d93da8feeb09536`.

**Status:** Linux written. Windows and macOS not measured yet.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-38 | X11: a private `Xvfb` 1920×1080 + Openbox; **a fresh one for every row** | Intel Core Ultra 5 125H, 18 threads | 6,928 MB usable (8 GB) | 1920×1080, 100% | Plugged in, balanced. at-spi2-core 2.60.4, GTK 4.22.4, pyatspi 2.58.1. Chrome 156.0.8078.47, VS Code 1.143.1. |
| win, mac | — | — | — | — | — | not measured yet |

**What "cold" means here.** Every row of the cold table starts a new Xvfb display with a new D-Bus session. That gives a new AT-SPI bus and registry, a new HOME and a new browser profile, with no extensions. Nothing had ever asked the app anything before the first read.

**Two deviations, both forced by having no root:**
- Chrome (unpacked from Google's `.deb`) and VS Code (Microsoft's tarball) run with `--no-sandbox`.
- Chrome also runs with `--test-type`, which hides the "unsupported flag" bar.

---

## Short answer

- **Spec points 1–3 do not hold on Linux.** On a cold start, Chrome and VS Code expose **only their window**: 1 node, no toolbar, no web content, no Submit button.
  - That stays so after 30 s, after a click, and with any of **10** switch-on methods. Among them: the GNOME accessibility setting, `ScreenReaderEnabled`, `ACCESSIBILITY_ENABLED=1`, and an Orca-like event listener before or after launch.
- **Exactly one method works: starting the app with `--force-renderer-accessibility`.**
  - **Chrome:** the Submit button is there on the very first read, 10 of 10 (239 nodes).
  - **VS Code:** 17 nodes at first, and its Explorer button after 1.22 s (median; 1.12–1.49 s, n=10).
  - No visible change (pixel-identical screenshots) and no measurable memory cost.
- **In a fresh session, the locked keyring breaks both apps,** and the spec's own run display is a fresh session.
  - Chrome's network loads hang ("Loading…" forever).
  - VS Code drops off the AT-SPI bus a few seconds after starting.
  - `--password-store=basic` fixes both.
- **Once the content is on, a web button looks like a native one** (role `button`, name, a press action that works). So does a `<div role=button>`.
  - The HTML `id` is there only as an attribute (`id:submit`), not as the automation id.
- **Most of the spec's "what the OS tree misses" list is not missing in Chrome.** That includes the full URL, ARIA description/required/invalid/has-popup/expandable, Shadow DOM (open and closed) and single-page-app route changes. A real page is big, though: Wikipedia's article is 4,518 nodes and **2.3 s** per full walk.
- **Not tested:** Firefox (the snap could not reach a private display; a tarball download was not allowed in this session) and Discord/Slack/Teams.

---

## Findings

### F1 — Cold, the web content is never there, whatever we wait for or switch on · **Contradicts** (spec points 1, 2, 3)

- **The spec says:**
  - `teaching-pipeline.md`, "Browser recording": "Chrome, Edge, and Firefox all expose their web page content as an accessibility tree to the operating system … No special browser integration required."
  - And: "Chromium/Electron apps bridge their DOM accessibility tree … a well-built Electron app is groundable and actionable same as a native one."
- **What we measured:** nodes in the window's tree. ✓ = the marker (Submit / Explorer) is present. One fresh display per row.

  | App | Method | 0 s | 1 s | 5 s | 30 s | after a click |
  |---|---|---|---|---|---|---|
  | Chrome | nothing (Ubuntu default: setting off) | 1 | 1 | 1 | 1 | 1 |
  | Chrome | GNOME `toolkit-accessibility` on | 1 | 1 | 1 | 1 | 1 |
  | Chrome | no reads at all until 30 s | — | — | — | 1 | 1 |
  | Chrome | `org.a11y.Status.ScreenReaderEnabled` = true (before launch, or 1 s after) | 1 | 1 | 1 | 1 | 1 |
  | Chrome | env `ACCESSIBILITY_ENABLED=1` | 1 | 1 | 1 | 1 | 1 |
  | Chrome | an event listener registered like Orca's (before or 1 s after launch; also with the setting on) | 1 | 1 | 1 | 1 | 1 |
  | **Chrome** | **`--force-renderer-accessibility`** | **239 ✓** | 239 ✓ | 239 ✓ | 239 ✓ | 239 ✓ |
  | VS Code | each of the same 9 methods | 1 | 1 | 1 | 1 | 1 |
  | **VS Code** | **`--force-renderer-accessibility`** | 17 | 18 | **385 ✓** | 385 ✓ | 385 ✓ |

  - The pyatspi reader (the inspector's library) saw the same: 4 nodes for Chrome and 2 for VS Code. It counts from the application node, so +1 or +3 compared with the dumper.
  - The one node is the `frame` with the right title ("Habit test form - Google Chrome") and **zero children**. Not even the browser's own toolbar is exposed.
  - Both apps *are* registered on the AT-SPI bus. They just expose nothing below the window.
  - The "inspector vs our program" question from task 3 does not arise: nothing woke the content up.
- **How:** A-lx-xvfb, `run_linux.py cold` and `cold-extra`. Each row is one cold start. Table: `data/linux/analysis.md`.
- **What should change in the spec:**
  - On Linux, "no special browser integration" is wrong. The product has to start Chromium-based browsers and Electron apps with `--force-renderer-accessibility`, or find another switch we did not find.
  - Without it, a recording in Chrome or VS Code sees one window with nothing inside.
  - The spec should also say what happens for a browser the user had already started without the flag: today, nothing would be seen.

### F2 — With the flag, content is there immediately (Chrome) or after about 1.2 s (VS Code) · **Number** (task 4)

- **What we measured:** fresh starts with the flag, reading every 250 ms (a new dumper process each time) from the moment the window was mapped.

  | App | n | Marker found after: median | p10 | p90 | min–max | Nodes on the first read |
  |---|---|---|---|---|---|---|
  | Chrome (form.html) | 10 | **0.00 s** (first read) | 0.00 | 0.00 | 0.00–0.00 | 239 |
  | VS Code | 10 | **1.22 s** | 1.13 | 1.43 | 1.12–1.49 | 17 (the window frame only) |

- **What should change in the spec:** the spec already expects a lazy bridge ("a Chromium accessibility bridge that populates its bridge lazily"). Electron's startup adds about 1.2 s of nothing-but-the-frame. A recorder attached at app launch would see the first 1–1.5 s of VS Code as empty.

### F3 — Side effects of the flag: none visible, none in memory · **Number** (Q4)

- **Visible:** the window screenshot of Chrome on form.html is pixel-identical with and without the flag (945×1060, 0 differing pixels). No focus outlines or other change were seen.
- **Memory** (resident memory of all the app's processes):
  - form.html: 371–373 MB without and 372–373 MB with (2 starts each).
  - Wikipedia "Accessibility": 376 MB without and 398 MB with, the latter after 11 full walks.
- **Does it stay on after the recorder quits?** With a launch flag the answer is trivially yes: it lasts for the browser's lifetime. None of the run-time methods switched it on at all.
- **What should change in the spec:** the cost of the flag is nothing measurable here. The real cost is that the product must control how the browser is launched.

### F4 — A locked keyring in a fresh session hangs Chrome's page loads and drops VS Code off the bus · **Spec silent**

- **What we saw:** each private display is a fresh login with a locked gnome-keyring, which is also the situation of the spec's own Linux run display (`Xvfb`).
  - **Chrome:** `https://en.wikipedia.org/...` stays at "Loading…" forever. Chrome waits for the keyring before its network service runs. `curl` from the same machine gets HTTP 200.
    - Screenshot: `data/linux/screenshots/chrome-keyring-locked-wikipedia-loading.png`.
    - Local `file://` pages still load, so the cold table is not affected. A check with the keyring skipped and no flag still gave 1 node.
  - **VS Code:** it asks the Secret Service at start. `gcr-prompter` (the unlock prompt) appears on the AT-SPI bus.
    - For a few seconds every call to the registry times out.
    - Then VS Code is **gone from the registry**, although the same process still owns its visible window.
    - This happened in all 14 rows, with the flag too (`data/linux/cold-with-keyring-prompt.jsonl`).
    - `editor.accessibilitySupport: "on"` and `--gtk-version=3` did not help.
  - **`--password-store=basic` fixes both.**
- **What should change in the spec:** the Linux run display (and any fresh session) needs a keyring policy: unlocked, or apps started with a non-keyring password store. Otherwise a browser routine hangs on its first page, and an Electron app becomes invisible to the tree.

### F5 — A web button looks like a native button; the HTML id is only an attribute · **Confirms**, with one difference (Q3)

- **What we measured** (Chrome with the flag; pyatspi):

  | Element | role | name | accessible_id | actions | id visible as |
  |---|---|---|---|---|---|
  | `<button id=submit>Submit` | button | "Submit" | (empty) | press, showContextMenu | attribute `id:submit` (+ `tag:button`) |
  | `<div role=button id=fake>` | button | "Fake button made from a div" | (empty) | doDefault, showContextMenu | attribute `id:fake` (+ `tag:div`, `xml-roles:button`) |
  | `<input id=amount>` | entry | "Amount" (from its label) | (empty) | activate | `id:amount`, `html-input-name:amount` |
  | native GTK4 calculator "=" | button | "=" | `calc_result_button` | click | — |
  | VS Code "Explorer" | page tab | "Explorer (Ctrl+Shift+E)" | (empty) | click, showContextMenu | `tag:li`, `xml-roles:tab` |

  - **Pressing through AT-SPI** (`DoAction(0)`): both Submit and the div button fired their click handlers. The page set its title to "Pressed: Submit" and "Pressed: Fake".
- **What should change in the spec:** for Chromium, the automation-id strategy needs to read the `id` *attribute*: `accessible_id` is empty for web content. The div button is indistinguishable from a real one except by `tag:div`.

### F6 — Most of "what the OS tree misses" is present in Chrome · **Contradicts** (spec point 5)

- **The spec says:** "What the OS tree misses in a browser: exact CSS selectors, the full URL, some ARIA attributes, Shadow DOM content, single-page-app route changes."
- **What we measured** (`pages/aria.html`, and github.com/rust-lang/rust):

  | Spec says missing | What Chrome exposed |
  |---|---|
  | full URL | **present**: the document's `URI` attribute is the full URL. The address bar entry is also in the tree (without the scheme). |
  | ARIA attributes | **present**: `aria-describedby` becomes description "Saves the draft" + a `described by` relation; `aria-haspopup` an attribute + `has popup` state; `aria-expanded` an `expandable` state; `aria-required` / `aria-invalid` the states `required`, `invalid entry`. `aria-controls` was not seen. |
  | Shadow DOM | **present**: buttons inside an *open* and a *closed* shadow root are both in the tree. |
  | SPA route change | **visible**: pressing the `library` link (action `jump`) navigated without a reload. The window title, the document name, the document URI (`…/tree/main/library`), the address bar and the headings all changed. |
  | CSS selectors | **partly**: `class:btn primary` and `id:save-btn` are attributes; a `data-testid` attribute was not. |

- **What should change in the spec:** shorten the list to what is really missing for Chrome on Linux: CSS selectors and `data-*` attributes (and `aria-controls`). Firefox not tested.

### F7 — A real page is big, and walking it costs seconds · **Number** (task 6)

- **What we measured** (Chrome with the flag, the English Wikipedia article "Accessibility"): **4,518 nodes**, depth 22.
  - One full walk took 2,284 ms median (2,145–2,475 ms, n=10 after one warm-up).
  - JSON: 1.49 MB, 118 KB gzipped (8%).
  - GitHub's repository page: 1,084 nodes.
- **What should change in the spec:**
  - `replay-engine.md` puts "a complex web page" at 10,000–20,000 nodes, within a "10-200ms budget per snapshot".
  - At about 0.5 ms per node through AT-SPI (one property per call, as the dumper reads), a 4.5 k-node page is about 10× over that budget, and a 10 k-node page would take about 5 s.
  - The budget needs a per-platform number, or a cheaper read for web content.

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Chrome, nodes on any dumper read without the flag (11 rows, every read) | A-lx-xvfb | 49 | 1 | — | — | 1 | 1 | nodes |
| VS Code, nodes on any dumper read without the flag (11 rows, every read) | A-lx-xvfb | 49 | 1 | — | — | 1 | 1 | nodes |
| Chrome + flag, time to Submit after window map | A-lx-xvfb | 10 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | s |
| VS Code + flag, time to Explorer after window map | A-lx-xvfb | 10 | 1.22 | 1.13 | 1.43 | 1.12 | 1.49 | s |
| Wikipedia "Accessibility", nodes | A-lx-xvfb | 11 | 4,518 | — | — | — | — | nodes |
| Wikipedia "Accessibility", full walk | A-lx-xvfb | 10 | 2,284 | — | — | 2,145 | 2,475 | ms |
| Chrome memory, form.html, no flag / flag | A-lx-xvfb | 2 / 2 | 372 / 372.5 | — | — | 371 | 373 | MB |

---

## Things that did not work

- **Firefox.**
  - The Ubuntu snap refuses to start outside a snap cgroup.
  - Inside `systemd-run --user --scope --unit=snap.firefox.firefox-…` it starts, but cannot open the private X display (snap confinement).
  - Mozilla's tarball could not be downloaded in this session (blocked by the session's permission check). **Firefox is untested**, and it matters, because it uses a different engine (Gecko).
- **Discord.** The Linux download is an updater stub that fetches and runs the real app. Running it was blocked the same way. Slack and Teams are not installed. **VS Code is the only Electron app tested.**
- **The Accerciser GUI** was not used: the run is unattended. Its library (pyatspi) was the "inspector" reader.
- **The first detail run** pressed GitHub's table *cell* "library, (Directory)" (action `clickAncestor`) instead of the link, and nothing navigated. `spa_probe.py` presses the link (`jump`).

---

## Surprises and open questions

- Chrome without the flag is on the bus with a correctly titled window and nothing else. So a recorder *could* tell "this is Chrome, flag missing" (toolkit name `Chromium`, 0 children) and tell the user.
- Every method a screen reader uses to announce itself failed to wake Chrome 156 and VS Code 1.143 here. Does Orca itself wake them on a real GNOME session? Not tested: Orca would also speak.
- Firefox is the most important open row.

---

## How to re-run this

```
cd code
(cd dumper && cargo build --release)
# Chrome .deb unpacked to /var/tmp/xp-apps/chrome, VS Code tarball to /var/tmp/xp-apps/code
python3 -I run_linux.py cold /var/tmp/bea-run/out chrome,vscode
python3 -I run_linux.py cold-extra /var/tmp/bea-run/out chrome,vscode
python3 -I run_linux.py switch /var/tmp/bea-run/out '[["chrome","a11y-off-flag",10],["vscode","a11y-off-flag",10]]'
python3 -I run_linux.py detail /var/tmp/bea-run/out
./xs start 35 a11y-on   # then Chrome with the flag on github.com/rust-lang/rust, and: ./xs run 35 python3 -I spa_probe.py
python3 -I analyze.py /var/tmp/bea-run/out > analysis.md
```
