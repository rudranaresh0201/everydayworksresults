# Findings — clicking-without-the-mouse, Linux round

**Who:** Rudra (run unattended, 2026-11-02 and 2026-11-03)
**Code:** private scratch repo `rudranaresh0201/everydayworksresults`, commit `<fill in>`, folder `clicking-without-the-mouse/linux/code/` (access on request). Script names below are inside that folder.
**Status:** findings written. Linux only, on private displays. The Windows round is `findings-windows.md`. macOS is not measured.

**What this round is.** The brief's four tests, in every situation that a private display can produce, on two Linux surfaces:

- **X11:** `Xvfb` with Openbox, the surface the spec runs Linux routines on (`replay-engine.md` line 2930).
- **Wayland stand-in:** a private, headless GNOME Shell 50 with its own D-Bus session, standing in for the user's own GNOME desktop. Its real lock screen (`org.gnome.ScreenSaver.Lock`) and display power-off (`PowerSaveMode` = 3) were used for (e) and (f).

**What it is not.** No real login session was used. The user's own desktop was never touched. So **the lock and display-off results are from a stand-in shell, not from a locked login session on real hardware.** That test is still open (see "What was not tested"). All data for this round is in `data/linux/`, and paths starting `data/` below mean that folder. Spec line numbers are from main at `5c09008`.

---

## Machines

| Label | OS and exact version | Session type | CPU | RAM | Notes |
|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-38 | X11: Xvfb 1920×1080 + Openbox, private D-Bus and AT-SPI bus | Intel Core Ultra 5 125H | 6.8 GB | The laptop of A-win. On battery (42%) at the start, charging from about 23:15 |
| A-lx-shell | same | Wayland: headless GNOME Shell 50.1, virtual monitor 1280×800, private D-Bus | same | same | Run with `--unsafe-mode` so the driver can read window state through `Eval` |

**App versions:** GNOME Calculator 50.0, GNOME Text Editor 50.1 (GTK 4.22.4), GNOME Settings 50, Chrome 156.0.8078.47, VS Code 1.143.1. All apps ran on private profiles and a private `HOME`. Details in `data/machine.txt`.

**The program.** `cwm_tool.py`, Python calling AT-SPI through `gi.repository.Atspi`, the same D-Bus interfaces a Rust client would use. `press` uses `Action.DoAction` (`click` or `press`), `setvalue` uses `EditableText.SetTextContents`, `toggle` uses the switch's `toggle` action. Each call ran in a fresh process. Window state, front window and pointer were read from outside the app: `xprop` and `xdotool` on X11, Shell `Eval` on Wayland.

---

## Short answer

**On Linux, the press itself is sturdy.** Calculator and Text Editor worked in front, behind, minimised and on another desktop, on both surfaces, and on the stand-in's lock screen and with its display off. The pointer never moved in 476 trials, and no action brought a window forward or changed the user's desktop (F1, F2). On Windows, by contrast, Calculator and Settings went empty when minimised, on another desktop or locked.

**But "success" means less than on Windows.** Three ways a call returned success and nothing happened, at least not then:

1. **GTK buttons act about 252 ms after the call,** and a second press inside that time is dropped while still returning true. 100 fast presses gave 1 digit (F3).
2. **The Settings switch reports success when its window is hidden, and changes only when the window is next shown,** minutes or hours later. On Wayland this includes a window that is just covered (F4).
3. **Chrome's disabled button returns true and does nothing** (F6).

**Setting text does not work in Chrome or VS Code through AT-SPI.** Their text fields have no `EditableText` interface, so the direct value write the spec lists for Linux cannot be made there (F5).

**Spec point 4, screen lock:** on the stand-in shell, locking and turning the display off changed nothing: all four tests worked, 10 of 10 each, including after 5 minutes locked (F8). That agrees with the spec, but it is not the measurement on a real locked session the brief asks for.

---

## The brief's questions

The brief's matrix. Each cell is 10 trials unless marked, and every trial was checked from outside the call: the display text, the file on disk, the setting's value in `gsettings`, the page's own state. A row counted only when the window state was confirmed first.

**X11 (A-lx-xvfb):**

| Situation | calc-press | editor-set | checkbox | web-set |
|---|---|---|---|---|
| (a) front | worked 10/10 | worked 10/10 | worked 10/10 | text: no interface, 0/10. Submit worked 10/10 |
| (b) behind | worked 10/10 | worked 10/10 | worked 10/10 | same |
| (c) minimised | worked 10/10 | worked 10/10 | **deferred** 10/10 | same |
| (c) minimised 60 s | worked 2/2 | worked 2/2 | deferred 2/2 | same |
| (d) other desktop | worked 10/10 | worked 10/10 | **deferred** 10/10 | same |
| (e), (f) | not possible on Xvfb: it has no lock screen and no display to turn off | | | |

**Wayland stand-in (A-lx-shell):**

| Situation | calc-press | editor-set | checkbox | web-set |
|---|---|---|---|---|
| (a) front | worked 10/10 | worked 10/10 | worked 10/10 | text: no interface, 0/10. Submit worked 10/10 |
| (b) behind | worked 10/10 | worked 10/10 | **deferred** 10/10 | same |
| (c) minimised | worked 10/10 | worked 10/10, but the menu restores the window (F9) | **deferred** 10/10 | same |
| (c) minimised 60 s | worked 2/2 | worked 2/2, window restored (F9) | deferred 2/2 | same |
| (d) other desktop | worked 10/10 | worked 10/10 | **deferred** 10/10 | same |
| (e) locked, 30 s | worked 10/10 | worked 10/10 | worked 10/10 | same |
| (e) locked, 5 min | worked 2/2 | worked 2/2 | worked 2/2 | same |
| (f) display off, not locked | worked 10/10 | worked 10/10 | worked 10/10 | same |
| (e+f) locked and display off | worked 10/10 | worked 10/10 | worked 10/10 | same |
| (e+f) apps opened while locked and off | worked 3/3 | worked 3/3 | **deferred** 3/3 | same |

"Deferred" means the call returned true, the setting did not change, and it changed when the window was next shown (F4).

| Question | Answer | Where |
|---|---|---|
| Q1 Front, behind, minimised, other desktop? | Calculator and the editor: yes everywhere. The Settings switch: only where its window is shown (F4). Chrome: buttons yes, text no | F2, F4, F5 |
| Q2 Locked? Display asleep? | On the stand-in shell, yes for all four tests. Not measured on a real locked session | F8 |
| Q3 Pointer, front app, focus? | The pointer never moved. No window came forward or changed desktop. Inside the app, keyboard focus moved to the pressed element (Chrome's Submit, the editor's menu button) | F1 |
| Q4 Does success mean it happened? | Not always. Fast repeats are dropped (F3), the switch waits for its window (F4), Chrome's disabled button returns true (F6) | F3, F4, F6 |
| Q5 Does setting a value register? | Text Editor: yes, saved to disk. Chrome: the value cannot be set at all through AT-SPI | F5 |

### What the spec predicts, per situation (Task 1)

| Situation | Spec prediction | Measured on Linux |
|---|---|---|
| (a) front | works | works |
| (b) behind | works, no focus change | works, no window focus change. Switch deferred on Wayland |
| (c) minimised | works | works, except the switch (deferred) |
| (d) other desktop | works | works, except the switch (deferred) |
| (e) locked | Xvfb is separate from the user's session, so locking has no bearing (line 2930) | works on the stand-in's lock screen. Real session not measured |
| (f) display asleep | works without touching display sleep (line 2932) | works on the stand-in with `PowerSaveMode` 3. Real hardware not measured |

---

## Findings

### F1 — Confirms: no pointer, window or desktop side effects

**The spec says:** S1 "works on background and occluded windows. Never touches the real cursor, keyboard, or focus" (`replay-engine.md`, surface table, line 1765).

**What we measured:** before and after each of 476 trials (168 on X11, 308 on the stand-in), the pointer position, the front window, whether the target rose above a covering window, its minimised state, its desktop and the user's current desktop.

| | X11 | Wayland stand-in |
|---|---|---|
| Pointer moved | 0 of 168 | 0 of 308 |
| Front window changed | 0 | 0 |
| Target rose above the cover | 0 | 0 |
| User's desktop changed | 0 | 0 |
| Target un-minimised | 0 | 2, both by the editor's menu, which then stayed restored (F9) |

Inside the app, the element with keyboard focus did change: to Submit after pressing it in Chrome, and to the menu button after saving through the editor's menu. This is the app's own focus, not which window is in front.

The pointer check on the stand-in is against a position the driver set at start (640, 400), because a headless shell starts with it at 0, 0.

**How:** `run_cwm.py x11|wayland matrix ...`, `data/raw/*-matrix.jsonl`, `data/analysis.md`, "Side effects".

**What should change:** nothing for Linux. Unlike Windows, AT-SPI has no client setting that brings the window forward.

### F2 — Confirms, for these apps: actions work on windows that are not visible

**The spec says:** an accessibility action "works whether or not the target window is even visible or in focus" (`replay-engine.md` line 1362).

**What we measured:** Calculator's `7` and the editor's text set worked 10/10 behind a full-screen window, minimised, after 60 s minimised (2/2), and on another desktop, on both surfaces. The tree size did not change when hidden: Calculator 105–109 nodes, the editor 84–87, Settings 177–179, Chrome 244, in every situation. Nothing went empty, unlike Calculator and Settings on Windows.

**How:** `run_cwm.py ... matrix`, `data/raw/*-matrix.jsonl`, field `tree_nodes`.

**What should change:** nothing, for GTK 4 and Chrome on Linux. F4 is the exception for one widget.

### F3 — Spec silent: a GTK button acts 252 ms after the call, and drops presses inside that time while returning true

**The brief asks:** time 100 presses, front and behind; and find calls that report success and do nothing.

**What we measured:** 100 back-to-back `DoAction` calls on Calculator's `7` return true in about 0.1–0.2 ms each (median 0.145 ms on X11, 0.125 ms on Wayland), and **1 digit appears**, in each of 3 runs per row, front and behind, on both surfaces. So the brief's speed test cannot be read as "time per press".

The gap between presses decides it. 30 presses per gap, 1.5 s wait, then the display read:

| Gap between calls | 0 ms | 20 | 50 | 100 | 150 | 200 | 240 | 260 | 300 | 500 |
|---|---|---|---|---|---|---|---|---|---|---|
| Digits that appeared, X11 front and behind | 1 | 3 | 6 | 10 | 15 | 15 | 15 | 30 | 30 | 30 |
| Digits that appeared, Wayland front and behind | 1 | 3 | 6 | 10 | 15 | 15 | 15 | 30 | 30 | 30 |

All 600 calls returned true. A single press, timed from the call to the display changing, 20 times per row:

| Surface | Situation | Call, median ms | Shown, median ms (range) |
|---|---|---|---|
| X11 | front | 0.21 | 252.6 (251.9–253.1) |
| X11 | behind | 0.22 | 252.5 (250.6–253.1) |
| Wayland | front | 0.33–0.75 | 254.6 (251.3–256.2) |
| Wayland | behind | | 252.2 (251.2–257.5) |

The counts fit one rule exactly: a press is accepted only if the last accepted one is at least about 250 ms old, and its effect appears at the end of those 250 ms. The rule fits GTK's own button activation delay, which we did not read in GTK's source, so this is the measured behaviour, not a traced cause.

**How:** `run_cwm.py ... speed`, `run_followup.py x11|wayland spacing`, `data/raw/*-speed.jsonl`, `*-followup.jsonl`.

**What should change:** the spec's timing note says a click's app processing takes "0-50ms" (`replay-engine.md` line 1012). For GTK buttons through AT-SPI, nothing is visible for 250 ms. A routine that presses the same button several times in a row (a quantity, a calculator) has to space presses by at least 260 ms or check each one. A true return from `DoAction` says only that the request was delivered.

### F4 — Spec silent: the Settings switch reports success while hidden, and changes only when its window is shown again

**What we measured:** the switch "Always Show Accessibility Menu" in Settings (a private `HOME`, so a private setting). The call returns true. The setting, read with `gsettings`, does not change while the window is hidden. It changes within 2 s of the window being shown again. 10 trials per cell:

| Window | X11, animations on | X11, animations off | Wayland, animations on | Wayland, animations off |
|---|---|---|---|---|
| in front | at once | | at once | |
| behind a full-screen window | at once | at once | **when shown** | at once |
| minimised | **when shown** | **when shown** | **when shown** | at once |
| other desktop | **when shown** | **when shown** | **when shown** | at once |
| locked or display off (stand-in) | | | at once | |
| opened while locked and display off | | | **when shown** (3/3) | |

Two toggles while minimised, waited 30 s: no change while hidden. When shown, the setting flipped **once** with animations on (both surfaces), and twice, so back where it started, on Wayland with animations off.

The pattern fits the switch completing its change at the end of its sliding animation, which waits for the window to draw, and Wayland not drawing covered windows. That is an inference from these results, not a traced cause. What it means in practice is measured: a hidden switch changes later, and a retry after "no change" leaves it in the wrong state when the window comes back.

**How:** `run_cwm.py ... matrix`, `run_followup.py x11|wayland deferred`, `data/raw/*-followup.jsonl`.

**What should change:** a toggle's postcondition can fail and the change still arrive later. A toggle must not be retried after a failed check, the same conclusion as F15 on Windows. The spec should also say that on Linux a hidden window can hold a change back until it is shown.

### F5 — Contradicts: Chrome and VS Code text fields have no `EditableText`, so their value cannot be set through AT-SPI

**The spec says:** the Linux direct value write is "S1 AT-SPI2 `EditableText.SetTextContents`" (`replay-engine.md` line 2186).

**What we measured:** Chrome's `<input>` (Amount) and VS Code's text field expose `Accessible`, `Action`, `Collection`, `Component`, `Document`, `Hyperlink` and `Text`, but no `EditableText`, on both surfaces, in every trial. The set cannot be made: 0 of 136 web-set trials. The page's `input` event never fired. Pressing Submit through `Action` worked in every trial, and the page saw an empty value. Text Editor's field has `EditableText`, and the text was saved to disk in every trial where Save ran.

**How:** `run_cwm.py ... matrix`, `tricky`, `vscode`, `data/raw/*-matrix.jsonl`, `*-tricky.jsonl`.

**What should change:** for the spec's own browser, CDP's `fill` is the path, so this does not affect it. For Chromium-based apps reached through AT-SPI, which include Electron apps such as VS Code, the Linux column of line 2186 does not work, and a typed fallback (S2) is the only way to enter text. Windows UIA set the same Chrome field 6/6.

### F6 — Spec silent: Chrome's disabled button returns true and does nothing

**The brief asks:** find a call that reports success and does nothing.

**What we measured,** on both surfaces, one trial each:

| Case | Call | What happened |
|---|---|---|
| Chrome, disabled `<button>`, action `doDefault` | **true** | the page counted 0 clicks |
| Chrome, `div` with `role=button` | true | the page counted 1 click |
| Chrome, Submit | true | the page counted 1 submit |
| Calculator, disabled Undo button | false | nothing changed |
| Chrome, read-only field | not offered: no `EDITABLE` state, and no `EditableText` | unchanged |

On Windows the same disabled button returned `0x80040200`.

**How:** `run_cwm.py ... tricky`, `data/raw/*-tricky.jsonl`.

**What should change:** on Linux an error is not the only sign of a failed press. Check `SENSITIVE` (or `ENABLED`) before pressing a web element, and check the postcondition after.

### F7 — Contradicts: GTK 4 popover menu items have no accessible names

**The spec says:** `menu_select` "walks `path` one accessible name at a time" (`replay-engine.md` line 2217).

**What we measured:** Text Editor's main menu is a GTK 4 popover. Its 10 `menu item` elements have an empty name, an empty description, and a child `panel` with no name. No label named "Save" appears anywhere in the tree while the menu is open. Pressing the items in order on a test file showed that item 1 is Save and item 2 is Save As. Every editor trial in this round saved through item 1, by position.

**How:** `run_cwm.py`, `cwm_tool.py menu-index`, on both surfaces.

**What should change:** walking by name cannot find any item in this menu. The spec needs a fallback for nameless menu items (a recorded position, the keyboard shortcut, or the app's own action), and a recording would have to note that the name was missing.

### F8 — Confirms, on the stand-in only: lock and display-off do not stop the actions

**The spec says:** screen lock "is close to a non-issue on all three platforms" (brief, point 4). Linux runs on `Xvfb`, "so interactive-session locking has no bearing on it" (`replay-engine.md` line 2930).

**What we measured:** on the stand-in GNOME Shell, with its own lock screen active (Shell in `unlock-dialog` mode, `GetActive` true in every row) and with `PowerSaveMode` 3 in every display-off row:

| Situation | Worked |
|---|---|
| locked 30 s | 40/40 |
| locked 5 min | 8/8 |
| display off, not locked | 40/40 |
| locked and display off | 40/40 |
| apps opened while locked and off | 9/12: Settings switch deferred (F4) |

(Chrome's text set is excluded from these counts, because it cannot be done in any situation, F5. Submit worked in all of them.)

**How:** `run_cwm.py wayland matrix locked long-locked display-off locked+off`, `CWM_OPEN_OFF=1 ... opened-locked+off`, `data/raw/wayland-matrix.jsonl`, field `state`.

**What this does not show:** the stand-in has no real login session, no logind lock, no GPU and a virtual monitor. On real hardware the display turning off may stop windows drawing, which F4 suggests would matter. **A locked, real GNOME session is not measured.** The script for it exists (`run_real_session.py`, about 6 minutes, needs someone to press Super+L) and was not run in this round.

**What should change:** nothing yet. Keep point 4 open for Linux until a real session is measured.

### F9 — Spec silent: on Wayland, opening an app's menu un-minimises its window

**What we measured:** the editor minimised, re-minimised before every trial, 10 trials per row. State read after the text set and again after the menu Save:

| Surface | Situation | Text set | Saved to disk | Minimised after set | Minimised after menu | Front window after menu |
|---|---|---|---|---|---|---|
| X11 | minimised | 10/10 | 10/10 | 10/10 | 10/10 | unchanged |
| Wayland stand-in | minimised | 10/10 | 10/10 | 10/10 | **0/10** | unchanged |
| Wayland stand-in | other desktop | 10/10 | 10/10 | | not minimised; stayed on desktop 1, user stayed on desktop 0 | unchanged |

Setting the text leaves the window alone. Opening the GTK 4 popover menu restores the minimised window on Wayland, without bringing it to the front. In the main matrix this happened on the first trial of each minimised editor cell, so trials 2 to 10 there ran with the window restored. The table above replaces those cells.

**How:** `run_followup.py x11|wayland editor-min`, `data/raw/*-followup.jsonl`.

**What should change:** "works whether or not the target window is visible" holds for the action, but a menu step can make the window visible. On Wayland a menu step on a minimised window is a visible side effect the user will see.

### F10 — Spec silent: a system dialog is a different program

**What we measured:** on X11, the editor's Save As opens a file chooser hosted by `xdg-desktop-portal-gtk`, not by the editor. Its Cancel button was found in that program's tree and pressed, and the dialog closed (1 trial). On the Wayland stand-in the dialog did not appear in any tree we searched (1 trial).

**How:** `run_cwm.py ... tricky`, `data/raw/*-tricky.jsonl`.

**What should change:** a routine step that acts in a file dialog has to look in the portal's tree, not the app's.

### F11 — Spec silent: VS Code buttons answer through three different action names

**What we measured:** in VS Code on X11, 11 of 12 named buttons accepted a press: 4 with `press`, 2 with `open`, 3 with `click`, and the tree changed for 8 of them. Three presses ("LF", "Ln 1, Col 1", an inline-suggestions status item) left the node count unchanged, which we did not check further, so they are not called no-ops here. One name had disappeared because an earlier press changed the layout. On the first try, the button named `Close` closed VS Code: a reminder that a name alone can match the window's own button.

**How:** `run_cwm.py x11 vscode`, `data/raw/x11-vscode.jsonl`. The first try is kept in `data/raw/first-try/`.

**What should change:** pick the action by name from the element's own list, as the Windows round found for patterns (Windows F17).

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| `DoAction` call returns | A-lx-xvfb, front | 300 | 0.145 | 0.098 | 0.233 | | 1.9 | ms |
| `DoAction` call returns | A-lx-shell, front | 300 | 0.125 | 0.097 | 0.298 | | 1.2 | ms |
| Press to display change | A-lx-xvfb, front | 20 | 252.6 | | | 251.9 | 253.1 | ms |
| Press to display change | A-lx-shell, behind | 20 | 252.2 | | | 251.2 | 257.5 | ms |
| Fast presses that landed | both, front and behind | 100 × 3 per row | 1 | | | 1 | 1 | per 100 |
| Fresh `cwm_tool.py` process, find and press | A-lx-xvfb | 168 | 491 | | | | | ms |
| Fresh `cwm_tool.py` process, find and press | A-lx-shell | 308 | 459 | | | | | ms |
| Pointer moved | both | 476 | 0 | | | | | trials |

---

## Things that did not work the first time

- **My first speed test** read "1 of 100 landed" as a test fault. It was the result (F3).
- **The "did nothing" switch** looked like a fault in my test, because it worked when locked but failed when only covered. The follow-up found the change was deferred, not lost (F4).
- **The first Calculator "front" cell on Wayland** was skipped: right after Chrome opened, the Shell refused the first window activation. One retry fixed it, and the cell was rerun 10/10. The failed setup row is in `data/raw/first-try/`.
- **The first VS Code test** pressed `Close` and ended (F11). Window buttons are now left out.
- **The first two Save As tests** did not look in the portal's tree, or did not press once found.
- **The editor on Wayland, minimised:** the menu restored the window on the first trial, so the matrix cell ran mostly unminimised. Rerun with the window re-minimised before each trial (F9).
- **Openbox marks a window on another desktop as `Iconic`,** the same `WM_STATE` as a minimised one. The X11 other-desktop rows were checked with `_NET_WM_STATE`, which has no `HIDDEN` there: those windows were on desktop 1 and not minimised.
- **`gnome-control-center` refuses to start** without `XDG_CURRENT_DESKTOP=GNOME`.
- **Settings on these displays shows the machine's real Wi-Fi names.** No Settings tree dump is kept, only node counts.

## Surprises

- On Linux the danger is not the window jumping forward, as on Windows. It is a call that says yes and acts later, or not at all.
- A covered window on Wayland holds back a switch change that X11 makes at once.
- The press's real effect is 250 ms after a call that takes 0.2 ms.

---

## How to re-run

```bash
# Ubuntu 26.04, GNOME 50. Needs Xvfb, openbox, xdotool, xprop, gnome-calculator, gnome-text-editor,
# gnome-control-center, zenity, and Chrome and VS Code unpacked under /var/tmp/xp-apps.
cd code
./run_all.sh            # about 70 minutes, private displays only
./run_more.sh           # the follow-ups: spacing, deferred toggles, reruns
python3 run_followup.py x11 editor-min; python3 run_followup.py wayland editor-min
python3 make_data.py    # writes ../data/linux
# The real-session lock test, with someone at the machine (about 6 minutes):
python3 run_real_session.py
```

---

## What was not tested

- **A real, locked GNOME session, and the display really turning off.** The most important open item for spec point 4 on Linux.
- A real X11 login session. Xvfb has no lock and no display to turn off, so (e) and (f) have no X11 rows.
- Firefox (a snap, which cannot reach a private display), a React form, Qt and LibreOffice.
- A second machine. Everything is one laptop.
- macOS, which this brief also needs.
- The cause of F3 and F4 in GTK's source.
