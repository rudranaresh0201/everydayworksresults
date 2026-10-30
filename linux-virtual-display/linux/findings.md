# Findings — linux-virtual-display

**Who:** Rudra
**Code:** private scratch repo `rudranaresh0201/everydayworksresults`, folder `linux-virtual-display/linux/code/` (access on request). Container cross-check: commit `da2a43a`, folder `linux-virtual-display/container-partial/code/`.
**Status:** findings written

**What this round covers.** All seven tasks, on one Linux machine, with two limits that matter when reading it:

1. **No real login session of either type was used.** The brief asks for a real X11 login and a real Wayland login, with windows watched on the real screen. Ubuntu 26.04 here offers no GNOME on Xorg, and switching sessions needs someone at the keyboard. Private stand-ins took their place (see "Machines"). Results for the real desktops are still to be measured.
2. **`clicking-without-the-mouse` has not been done.** The brief asks for it first. The accessibility calls here were written for this round.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-lw-standin | Ubuntu 26.04.1 LTS, kernel 7.0.0-38-generic | Stand-in for Wayland: GNOME Shell 50.1 running headless, with its own D-Bus, HOME and runtime folder, socket named `wayland-0` | Intel Core Ultra 5 125H | 6.8 GB | Stand-in 1280×800. Xvfb 1920×1080×24, 96 dpi, scale 1×, unless a row says otherwise | Plugged in, balanced power profile |
| B-container | Ubuntu 26.04 userland in Docker Desktop, WSL2 kernel 6.18 under Windows. Cross-check only | Stand-ins: Weston 14 headless, and a second Xvfb + Openbox | Same laptop | 3.6 GB | Xvfb | **Partial run, stopped early.** See "Cross-check" |
| A-lx-standin | Same machine | Stand-in for X11: Xvfb + Openbox with its own D-Bus, HOME and runtime folder | Same | Same | Stand-in 1280×800. Xvfb as above | Plugged in, balanced power profile |

**How a "leak" was detected:** on the Wayland stand-in, by asking GNOME Shell for its window list (`Introspect.GetWindows`); on the X11 one, from the window manager's client list. Nobody watched a screen. No sound was tested.

**App versions:** gnome-calculator and gnome-text-editor (both GTK 4, 50.x), gnome-control-center 50.3, LibreOffice 26.8.1.1, Chrome 156.0.8078.47 (`--no-sandbox`, `--force-renderer-accessibility`), VS Code 1.143.1, Openbox 3.6.1, xdotool 3.20160805.1. **The Qt app is a small test window we wrote** with PySide6 6.12 from PyPI, since no Qt desktop app was installed. Details are in `data/machine.txt`.

---

## Short answer

Xvfb works as the spec intends. Every app that could start ran on it, was readable and pressable through AT-SPI, took XTest input, and could be photographed. Starting the display takes 36 ms. The spec's 1024×768 floor is reasonable. The spec needs correcting in these places:

- **File dialogs escape to the user's desktop.** With the spec's own proxy policy, Save dialogs from the text editor, Chrome and VS Code opened on the user's desktop, 9 of 9. Without the portal grant they opened on Xvfb, 9 of 9, and nothing hung.
- **The environment table is incomplete on Wayland.** Without `XDG_SESSION_TYPE=x11`, Chrome and VS Code open on the user's desktop. Removing `WAYLAND_DISPLAY` alone stops none of the 6 apps from leaking.
- **Plain `XGetImage` on a covered window returns black, not the neighbour's pixels.** It is still silently wrong. The neighbour's pixels come from reading the root window, or from Composite redirection switched on only for the moment of capture.
- **Without a window manager, keystrokes still arrived,** 10 of 10 in Calculator. The spec's other claims about it hold: maximise and fullscreen did nothing, and a dialog can end up behind its parent.

---

## Findings

### F1 — Xvfb starts fast, whatever the user is logged into · **Confirms** (spec points 1, 3)

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": "Nothing about starting one depends on what the user is logged into." and "Startup costs tens of milliseconds".
- **What we measured or saw:**
  - `-displayfd` delivered the display number in a median of **36 ms** (n=20, p10 34, p90 42, range 33–45).
  - The Composite extension was present. The root window was black (first 100,000 pixels checked). No window manager was present until Openbox was started.
  - All 6 apps reached Xvfb from both stand-ins, using the right environment (F2).
- **How:** clock from spawn to the number on the pipe, first run discarded. `run_lvd.py display`.
- **What should change in the spec, if anything:** nothing.

### F2 — The launch and leak table: the environment table is incomplete · **Confirms** spec point 5, and **Contradicts** the table's detail

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": a modern app launched from a Wayland session with the display variable set "will ignore that setting, connect to the user's real compositor, and open its window in the middle of their desktop". The table says removing `WAYLAND_DISPLAY` "Prevents a GTK/Qt app from ignoring `DISPLAY`", and gives `ELECTRON_OZONE_PLATFORM_HINT` = `x11` for Electron.
- **What we measured or saw:** 3 trials per cell.

  | App | Wayland stand-in: A (only `DISPLAY`) | B (`WAYLAND_DISPLAY` removed) | C (the spec's table) | C + `XDG_SESSION_TYPE=x11` | X11 stand-in: A, B, C |
  |---|---|---|---|---|---|
  | gnome-calculator | **Leaked** | **Leaked** | Xvfb | Xvfb | Xvfb |
  | gnome-text-editor | **Leaked** | **Leaked** | Xvfb | Xvfb | Xvfb |
  | LibreOffice Calc | **Leaked** | **Leaked** | Xvfb | Xvfb | Xvfb |
  | Qt test window | **Leaked** | **Leaked** | Xvfb | Xvfb | Xvfb |
  | Chrome | **Leaked** | **Leaked** | **Leaked** | Xvfb | Xvfb |
  | VS Code | **Leaked** | **Leaked** | **Leaked** | Xvfb | Xvfb |
  | Firefox (snap) | Would not start | Would not start | Would not start | Would not start | Would not start |

  - Way B leaks because Wayland programs try the name `wayland-0` when the variable is missing. On this stand-in that socket is present, as it is on a normal desktop.
  - Chrome and VS Code read `XDG_SESSION_TYPE=wayland` and choose Wayland by themselves. The Electron hint did not stop VS Code.
  - On the X11 stand-in nothing leaked, in any way.
- **How:** `run_lvd.py leak`. Way A inherits the stand-in's whole environment and sets `DISPLAY`.
- **What should change in the spec, if anything:** add `XDG_SESSION_TYPE` = `x11` to the table, and correct the reason given for removing `WAYLAND_DISPLAY`.

### F3 — File dialogs open on the user's desktop through the portal grant · **Contradicts**

- **The spec says:** `replay-engine.md`, "The Linux D-Bus re-grant", policy `--talk=org.freedesktop.portal.Desktop`: "an application that cannot post a notification or open a modern GTK/Qt file dialog blocks in a way that looks like a hang."
- **What we measured or saw:** the app ran on Xvfb on the user's bus, and a Save dialog was opened with its shortcut. 3 trials per cell.

  | App | User's bus directly (both stand-ins) | The spec's proxy policy (Wayland stand-in) | The same policy without the portal grant |
  |---|---|---|---|
  | gnome-text-editor | **On the user's desktop** | **On the user's desktop** | On Xvfb |
  | Chrome | **On the user's desktop** | **On the user's desktop** | On Xvfb |
  | VS Code | **On the user's desktop** | **On the user's desktop** | On Xvfb |
  | LibreOffice Calc | On Xvfb | not tested | not tested |

  - **So under the spec's policy, a routine's Save dialog would appear in the middle of the person's desktop,** and an unattended run would be waiting on a window nothing on its own display can see.
  - **Nothing hung without the grant.** The dialog appeared on Xvfb in about 130–250 ms and the app's tree stayed readable. This holds for these three apps, outside any sandbox. A packaged app that can only use the portal was not tested.
- **How:** `run_lvd.py dialogs` and `dialogs2`. `xdg-dbus-proxy` was used without `bubblewrap`. The dialogs were found by comparing window lists before and after.
- **What should change in the spec, if anything:** reconsider the portal grant in the application profile. Its stated reason did not reproduce here, and its effect is the leak this surface exists to prevent.

### F4 — Accessibility works on Xvfb, with or without a window manager · **Confirms**

- **The spec says:** `replay-engine.md`, "Execution surfaces" lists AT-SPI under S1. The brief flags as crucial whether a tree on Xvfb is reachable at all.
- **What we measured or saw:** each app on Xvfb, read from the stand-in's normal session bus. Read times are medians of 10, first discarded.

  | App | Nodes | Read, ms (Wayland / X11 stand-in) | Read without Openbox, ms | Press, with and without Openbox |
  |---|---|---|---|---|
  | Calculator | 107 | 30 / 40 | 35 / 40 | 7+3= gave 10: 10/10 in every case |
  | Text editor | 85 | 30 / 28 | 29 / 30 | Main Menu: picture changed 10/10 in every case |
  | LibreOffice Calc | 2,020 | 334 / 381 | 374 / 351 | File: picture changed, 1 press per case |
  | Chrome | 244–281 | 39 / 39 | 40 / 38 | New Tab: picture changed 10/10 in every case |
  | VS Code | 242–351 | 51 / 54 | 35 / 44 | File: picture changed, 1 press per case |
  | Qt test window | See F5 | 5 | 5 | X11 stand-in: 10/10. Wayland stand-in: not possible (F5) |

  - **Accerciser** on the same bus, on a second Xvfb so it could be photographed, listed the Xvfb app: `data/pictures/accerciser-sees-app-on-xvfb.png`.
  - **Openbox made no difference to reading or pressing.**
  - VS Code's lower count is not about Openbox. Its first launch with a fresh profile has an extra side panel (351 nodes), and later launches have 242–243.
- **How:** `run_lvd.py ax`. The run's display had no session of its own, because `AT_SPI_BUS` on a display takes apps away from the expected bus (see "Things that did not work").
- **What should change in the spec, if anything:** nothing.

### F5 — The Qt test window's tree depends on `XDG_CURRENT_DESKTOP` · **Spec silent**

- **The spec says:** nothing about this variable. It is not in the environment table.
- **What we measured or saw:** on the Wayland stand-in, whose environment has `XDG_CURRENT_DESKTOP=GNOME`, the tree had **1 node**, 3 of 3, and buttons could not be pressed. With the variable empty it had **5 nodes**, 3 of 3. `QT_ACCESSIBILITY=1` and `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` did not fix it. The X11 stand-in has no such variable, and gave 5 nodes, except for two reads of 0 at the first launch of a stage.
- **How:** `run_lvd.py dialogs2`. **This is one small PySide6 window, not a real Qt application,** and we did not find out why.
- **What should change in the spec, if anything:** repeat with a real Qt app before changing anything.

### F6 — XTest reached the app without a window manager · **Contradicts** (spec point 4)

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": "With no window manager **no window ever receives input focus**, so every synthetic keystroke on the isolated surface goes nowhere."
- **What we measured or saw:** typing `12+3=` with the pointer off the window gave **15, 10 of 10 with Openbox and 10 of 10 without it.** Calculator is the one app the brief names here, and a GTK 4 app. `xdotool windowactivate` and `getactivewindow` do need a window manager: without one, the latter failed with `Your windowmanager claims not to support _NET_ACTIVE_WINDOW`.
- **How:** `run_lvd.py input`. App restarted between conditions. The answer was read back through AT-SPI.
- **What should change in the spec, if anything:** soften the sentence. The argument for a window manager stands on F7.

### F7 — Without a window manager, maximise and dialog stacking really are lost · **Confirms** (spec point 4)

- **The spec says:** same section: "Maximise and fullscreen requests are ignored … Modal dialogs do not stack above their parents."
- **What we measured or saw:**

  | Request | With Openbox | Without |
  |---|---|---|
  | Maximise, editor | 700×520 → 1920×1080 | Stays 700×520 |
  | Maximise, Chrome | 945×1060 → 1920×1080 | Stays 1919×1079 |
  | Maximise, LibreOffice | Already 1920×1059, stays | Stays 1805×980 |
  | Fullscreen, all three | 1920×1080 | Unchanged |
  | LibreOffice Save dialog, when opened | Above its parent, 5/5 | Above its parent, 5/5 |
  | The same, after raising the parent | Still above, 5/5 | **Behind its parent, 5/5,** and invisible |

  A newly opened dialog is on top either way. The problem appears only when the parent is later raised: `data/pictures/dialog-no-wm-hidden-after-parent-raised.png`.
- **How:** `run_lvd.py wm` and `dialogs`. Maximise was sent as `_NET_WM_STATE`. The "took effect" counter in `wm.jsonl` is unreliable for windows that start near full size, so use the before and after sizes.
- **What should change in the spec, if anything:** nothing, other than F6.

### F8 — Reading a half-covered window: black, or the neighbour, depending on the call · **Contradicts** in detail (spec point 6)

- **The spec says:** `replay-engine.md`, "Linux — the `Xvfb` display, with Composite redirection": "`XGetImage` against an obscured window returns whatever is physically in front of it — the neighbouring window's pixels — silently, with no error."
- **What we measured or saw:** a pure red xterm covering the right part of the window. All reads reported success, except where noted. 3 repeats per cell. Percentages are pixels matching the same window before it was covered.

  | Setup, and how the window was read | Text editor (GTK 4) | LibreOffice Calc | Chrome |
  |---|---|---|---|
  | Composite on, nothing redirected. **`XGetImage` on the window** (what `xwd` does) | 100%, correct | 79%, **covered part black** | 47%, **covered part black** |
  | Same. `XGetImage` on the **root**, window's rectangle | 50%, **neighbour's red** | 79%, **neighbour's red** | 47%, **neighbour's red** |
  | Same. Composite pixmap, redirected only during the capture | 100%, correct | 79%, **neighbour's red** | 49%, flat frame, no red |
  | **Composite on, redirect held from startup.** Composite pixmap | **100%** | **99.97%** | **93%**, visually correct (unfocused styling) |
  | Same. `XGetImage` on the window | 100% | 99.97% | 93% |
  | Composite extension off. `XGetImage` on the window | 50%, **covered part black** | 79%, **covered part black** | 47%, **covered part black** |
  | Same. `XGetImage` on the root | 50%, **neighbour's red** | 79%, **neighbour's red** | 47%, **neighbour's red** |
  | Same. Composite pixmap | Fails: `UnsupportedExtension` | Fails | Fails |

  - The danger the spec describes is real, but the mechanism differs: a read **of the window** gives black, and a read **of the screen** gives the neighbour. See `data/pictures/overlap-libreoffice-*.png`.
  - **Redirection must be held.** Only the two "held" rows are right for all three apps. The spec shows the calls but not how long they last. If redirection belongs to a connection that closes after each capture, it is lost.
  - GTK 4's window was right in every case with Composite on, and we did not find out why.
  - The brief's two text-editor windows were replaced by a pure red cover, so stray pixels could be counted exactly. `BANANA` was typed in the lower window for the editor and LibreOffice.
- **How:** `plain_image` in `run_lvd.py` makes the same call as `xwd`, which is not installed. `code/bin/capture` for the root and Composite reads. `keeper.py` holds the redirection. `run_lvd.py overlap`.
- **What should change in the spec, if anything:** correct the description, and state that one long-lived connection holds the redirection for the whole run, from before anything can cover the window.

### F9 — With Composite off, Xvfb still starts · **Contradicts**

- **The spec says:** same section: "If the Composite extension is unavailable, `Xvfb` fails to start and the run fails in pre-flight."
- **What we measured or saw:** `Xvfb -extension Composite` started and ran all the apps, 9 of 9 launches in the overlap test. Only the capture failed. Not tested: an Xvfb build with no Composite support at all.
- **How:** `run_lvd.py overlap`.
- **What should change in the spec, if anything:** pre-flight should ask the server whether the extension is present.

### F10 — How small is too small: no cliff, and 1024×768 is a sensible floor · **Number** (spec point 2)

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": `XVFB_MIN_GEOMETRY` is 1024×768, because "ordinary business application layouts break below it". `constants.md` lists it as a judgement.
- **What we measured or saw:** maximised, 3 launches per cell, counts from the last.

  | App | Measure | 1920×1080 | 1280×800 | 1024×768 | 800×600 |
  |---|---|---|---|---|---|
  | LibreOffice Calc | Tree nodes | 2,020 | 2,020 | 2,020 | 2,020 |
  | | Named controls showing | 89 | 82 | 68 | **56** |
  | Settings | Tree nodes | 245 | 247 | 312 | 321 |
  | | Named controls showing | 32 | 32 | 32 | 32 |
  | | Showing but past the screen's edge | 5 | 9 | 6 | **20** |
  | VS Code | Named controls showing | 52 | 52 | 50 | **46** |
  | | Top menus lost | none | none | Go, Run | **File, Edit, Selection, View, Go, Run** |
  | Chrome | Named controls showing | 21 | 21 | 21 | 21 |

  - **Layout changes gradually, and starts well above the floor.** LibreOffice's toolbars lose 7 controls at 1280×800 and 21 at 1024×768. They move behind a `»` overflow button.
  - **Node count cannot detect this.** LibreOffice's tree stays at exactly 2,020 at every size, while the visible controls fall by a third. A check must use the showing state. Settings goes the other way: its count rises as its layout changes.
  - **Recommendation: keep 1024×768.** Nothing was unusable there. At 800×600, VS Code's whole menu bar collapses into one button, and Settings has about three times as many elements past the edge.
  - **The floor does not protect a routine taught on a wider screen.** That comes from starting Xvfb at the taught size, which the spec already requires. A routine taught at 1920×1080 and replayed at 1024×768 would lose 21 LibreOffice controls from view.
  - Only these four apps were tested. VS Code and Chrome were added to the brief's two.
- **How:** `run_lvd.py geometry`. `data/raw/geometry-summary.jsonl`, pictures `libreoffice-*.png` and `vscode-800x600.png`. A control counts if it is named, of a control role, and marked showing.
- **What should change in the spec, if anything:** keep the value, and record this as its measured basis.

### F11 — An app whose X11 side cannot load fails at launch · **Confirms** (spec point 7)

- **The spec says:** `replay-engine.md`, "The Linux D-Bus re-grant": "An application with no X11 backend at all cannot run on this surface. It surfaces as the launch failing under the allocated display".
- **What we measured or saw:** before its libraries were added, the Qt test window with `QT_QPA_PLATFORM=xcb` aborted at once (exit −6), 3 of 3 on both stand-ins: `From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin.` This stock Ubuntu install lacks seven libraries it needs. **Under way A or B on the Wayland stand-in, the same app started happily on the user's desktop.** So a Qt app can run for a person and still fail at launch for a run. A truly Wayland-only app was not tested.
- **How:** first `leak` test of Qt, before unpacking the libraries privately. Not in the final raw data; the log line is quoted here.
- **What should change in the spec, if anything:** nothing, beyond knowing that a person's working app does not prove it can run here.

### F12 — Time until each app's window appears · **Number**

- **The spec says:** nothing specific.
- **What we measured or saw:** see "Numbers". Medians run from 100 ms to 354 ms once warm, with little difference between the stand-ins. The first launch was up to about 620 ms.
- **How:** clock from spawn until the window is in Openbox's client list. 11 launches, first discarded. `run_lvd.py times`.
- **What should change in the spec, if anything:** nothing.

---

## Numbers

Raw data is in `data/raw/` as one JSON line per trial.

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Xvfb, spawn to display number | A-lw-standin | 20 | 36 | 34 | 42 | 33 | 45 | ms |
| Window appears: Calculator | A-lw-standin | 10 | 214 | 196 | 215 | 194 | 216 | ms |
| Window appears: Calculator | A-lx-standin | 10 | 216 | 196 | 220 | 194 | 222 | ms |
| Window appears: text editor | A-lw-standin | 10 | 213 | 196 | 220 | 196 | 220 | ms |
| Window appears: text editor | A-lx-standin | 10 | 209 | 195 | 222 | 195 | 241 | ms |
| Window appears: LibreOffice Calc | A-lw-standin | 10 | 334 | 323 | 341 | 317 | 380 | ms |
| Window appears: LibreOffice Calc | A-lx-standin | 10 | 328 | 321 | 361 | 312 | 362 | ms |
| Window appears: Chrome | A-lw-standin | 10 | 245 | 227 | 249 | 224 | 252 | ms |
| Window appears: Chrome | A-lx-standin | 10 | 178 | 175 | 198 | 172 | 198 | ms |
| Window appears: VS Code | A-lw-standin | 10 | 349 | 344 | 361 | 344 | 367 | ms |
| Window appears: VS Code | A-lx-standin | 10 | 354 | 348 | 378 | 343 | 379 | ms |
| Window appears: Qt test window | A-lw-standin | 10 | 147 | 130 | 152 | 129 | 156 | ms |
| Window appears: Qt test window | A-lx-standin | 10 | 100 | 97 | 104 | 97 | 107 | ms |

Way used: the spec's table, plus `XDG_SESSION_TYPE=x11` on the Wayland stand-in, because Chrome and VS Code leak without it (F2). A window appearing does not mean the app is ready: pressing and typing here waited several seconds first.

---

## Cross-check: a partial run in a container

This run on machine B-container was stopped part-way, as soon as the Ubuntu results existed. It covers the launch table, Xvfb's start and part of the accessibility stage, with different app versions (LibreOffice 26.2.6.3, Chrome 156.0.8078.79, Firefox 159.0). Its leak test is weaker: Weston has no window list, so a leak means the app still had a client connected to the compositor's socket 2.5 s after launch. Data is in `data/container-partial/`.

- **It agrees with F2.** Calculator, the text editor and LibreOffice leak under ways A and B and not C. Chrome and VS Code leak under C, and not with `XDG_SESSION_TYPE=x11`. Nothing leaks on the X11 stand-in.
- **It adds Firefox, which could not run on A-lx.** Firefox 159 leaked under way A, 3 of 3, and reached Xvfb under ways B and C and with `XDG_SESSION_TYPE=x11`, 3 of 3 each, and under all ways on the X11 stand-in. Firefox's window took about 1.6–2.5 s. This was not a snap.
- **It does not settle Qt.** kcalc reached Xvfb in every way, but its log shows Qt trying Wayland and failing with `No shell integration named "xdg-shell" found`. That image was installed without recommended packages, so it fell back to X11. Our Qt window leaked under A and B on GNOME Shell.
- **It agrees with F9:** with `-extension Composite` Xvfb started, 5 of 5. Xvfb's start was a median of 40.5 ms (n=20, 31.7–131.9).
- **Accessibility agrees with F4,** in the 7 trials that ran: Calculator 107 nodes, the text editor 86, LibreOffice 1,959, all in the registry, with presses working.
- **It did not run:** accessibility without Openbox, input, pixels, screen sizes.

---

## Things that did not work

- **Firefox could not be tested on A-lx** (see "Cross-check" for a different install). The snap exited 1 under every stand-in and way, one try each, with `… is not a snap cgroup for tag …` in its log. A direct Firefox download was refused by a permission check in an earlier experiment, and was not retried.
- **Not installed, no root:** `xwd`, `import`, `convert`, `xdpyinfo`, `vlc`, `kcalc`. Python equivalents and the small Qt window replaced them. Qt's seven missing libraries were unpacked into a private folder, without changing the system.
- **The text editor's Save As shortcut does nothing on an empty document.** The first dialog test therefore looked as if no dialog had opened. Fixed by typing first and using `ctrl+s`.
- **An `AT_SPI_BUS` property on the run's display** takes ATK apps away from the session bus. A display with its own session publishes it. The run's display therefore has no session of its own.
- **`xdotool type --window` is XTest on a focused window,** not XSendEvent, in this version. Not used here.
- **Our first overlap design was wrong:** redirection was on during the "no Composite" read, which made it look perfect.

---

## Surprises and open questions

- **A Settings window on Xvfb showed this machine's real Wi-Fi networks.** A private session bus does not cut an app off from system services. For that reason the Settings pictures and tree dumps were deleted and only counts are kept. Is that access acceptable for a run's app? We did not test what else is reachable.
- Why is GTK 4's window right under overlap with no redirection? Not chased.
- Does the portal behave the same inside the real `bubblewrap` sandbox? `xdg-dbus-proxy` here ran without one.
- Everything here still needs checking on a real logged-in desktop, on both session types. Firefox still needs a run on a real install.

---

## How to re-run this

Needs: `xvfb`, `openbox`, `xdotool`, `xdg-dbus-proxy`, GNOME Shell, `accerciser`, the apps above (Chrome and VS Code unpacked in `/var/tmp/xp-apps`), `python-xlib` and `pillow` in `/var/tmp/whd-pylib`, `PySide6-Essentials` in `/var/tmp/lvd-qt`, Qt's libraries unpacked in `/var/tmp/lvd-libs`, and `code/bin/capture` built from `code/capture`. Plug the laptop in. Nothing touches the real desktop, but **Settings on Xvfb shows real system data, so check pictures before committing them.**

```bash
cd code
./run_all.sh /var/tmp/lvd-run/out        # display leak times ax input wm overlap geometry
export USHELL_WL=wayland-0 LVD_LIBS=/var/tmp/lvd-libs/root/usr/lib/x86_64-linux-gnu
python3 run_lvd.py /var/tmp/lvd-run/out dialogs
python3 run_lvd.py /var/tmp/lvd-run/out dialogs2
./cleanup.sh
```

A stage can be limited to some apps with a third argument, for example `python3 run_lvd.py OUT leak chrome,qt`.
