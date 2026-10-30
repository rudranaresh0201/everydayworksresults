# Findings — windows-hidden-desktop, Linux round

**Who:** Rudra
**Code:** branch `exp/windows-hidden-desktop`, local only: `<fill in after committing>`
**Status:** findings written

**What this round is, and what it is not.** This is the first findings file for this experiment. The brief covers Windows only, and this round was run on Linux, so **it answers none of the brief's questions on Windows, and none of spec points 1–6 in the brief, which are all about the Windows second desktop.** It asks the same six questions of the surface the spec uses on Linux instead, `Xvfb`, as `replay-engine.md`, "Isolated virtual display/desktop (fallback)", pairs the two. CreateDesktop, SendInput, PostMessage and Windows Graphics Capture were not run. A later round on Windows does that, in its own file.

It overlaps with the separate brief `linux-virtual-display`. It does not complete that one: no X11 login session was used, and the virtual-screen size test was not run.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-38-generic | Host logged in on Wayland (GNOME 50). Tests ran on private Xvfb displays and never used the host session | Intel Core Ultra 5 125H | 6.8 GB | Xvfb 1920×1080×24, 96 dpi, scale 1× (1280×800 for the startup timing) | Plugged in, balanced power profile, from the first measured stage to the last |

**App versions:** gnome-text-editor 50.1 (GTK 4.22.4), gnome-calculator 50.0, Nautilus 50.2.2, LibreOffice 26.8.1.1, Chrome 156.0.8078.47 (`--no-sandbox`, no root available), VS Code 1.143.1, XTerm 407, Openbox 3.6.1, xdotool 3.20160805.1. Details are in `data/machine.txt`.

**The stand-in for "the user's desktop".** Leak tests try to open windows on a person's desktop, so the real one was not used. A second, real GNOME Shell 50.1 ran headless (`--headless --wayland --virtual-monitor 1280x800`) with its own D-Bus, HOME and runtime folder. Its window list (`org.gnome.Shell.Introspect.GetWindows`) was the leak detector. **Nothing here was seen by a human eye, and nothing was tested on a real logged-in desktop.**

---

## Short answer

Yes, `Xvfb` does what the spec needs it to do on Linux, and the spec's clipboard and input-isolation claims hold. Every app launched, was readable, could be driven and could be photographed there. But five things in the spec need correcting or adding:

1. **The environment table does not protect Chrome or VS Code on a Wayland session.** `XDG_SESSION_TYPE` is not in the table, so these apps still choose Wayland. Depending on the runtime folder, they either open on the user's desktop or fail to start.
2. **Composite redirection only works if it is held open.** Switched on at the moment of capture, a fully covered LibreOffice window returned the neighbour's pixels with no error, and covered Chrome and VS Code returned a flat blank frame. Held open from before the cover, all three were correct, and Chrome kept drawing.
3. **A run can still reach the user's running copy of an app,** through the session bus or through a shared profile folder. The app opens on the user's desktop, and the launcher exits 0.
4. **`SetTextContents` does not exist on Chrome and VS Code text fields** through AT-SPI.
5. **Without a window manager, typed keys do not always go nowhere.** GTK 4 apps received them 10 of 10 times.

The contrast with Windows that the brief cares about is still untested. On Linux, the clipboard is not shared and fake input goes through the display's own server, so neither carries the Windows risks. That says nothing about how Windows behaves.

---

## The brief's questions

| Question | On Windows | Linux counterpart, this round |
|---|---|---|
| Q1 Which apps launch there? | **Not answered** | All 7 tried (F1, F3, F4, F5) |
| Q2 Can accessibility read and press? | **Not answered** | Yes, with limits (F6, F7, F8, F9) |
| Q3 Can it be photographed? | **Not answered** | Yes, if redirection is held open (F10, F11) |
| Q4 Does fake input reach it? | **Not answered** | XTest always; XSendEvent depends on the app (F12, F13, F14) |
| Q5 Is the clipboard shared? | **Not answered** | Not shared (F15) |
| Q6 Does anything leak? | **Not answered** | Yes, unless the environment and bus are built carefully (F3, F4, F5, F16) |

The brief's seven apps mapped to: gnome-text-editor (Notepad), gnome-calculator (Calculator), LibreOffice Calc, Chrome, VS Code, Nautilus (File Explorer), and xterm in place of Paint. No comparable paint program was installed. xterm is useful because it has no accessibility tree at all, which is the case the fallback surface exists for.

---

## Findings

### F1 — Every app runs on Xvfb, and the display starts in tens of milliseconds · **Confirms**

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": "Nothing about starting one depends on what the user is logged into." and "Startup costs tens of milliseconds".
- **What we measured or saw:**
  - `Xvfb -displayfd` delivered its display number in a median of **36 ms** (n=20, range 33–40).
  - All 7 apps opened a window and produced a real picture in 10 of 10 warm launches. Timings are in "Numbers".
  - The host stayed logged in on Wayland throughout.
- **How:** clock from spawn to the number on the pipe, first run discarded. `run_linux.py xvfb` and `probe`. Machine A-lx-xvfb.
- **What should change in the spec, if anything:** nothing.

### F2 — With Composite switched off, Xvfb still starts · **Contradicts**

- **The spec says:** `replay-engine.md`, "Linux — the `Xvfb` display, with Composite redirection": "If the Composite extension is unavailable, `Xvfb` fails to start and the run fails in pre-flight."
- **What we measured or saw:**
  - `Xvfb -extension Composite` started normally in 5 of 5 tries (median 37 ms) and reported the extension absent.
  - The failure came only at the first capture: `UnsupportedExtension`.
  - Not tested: a build of Xvfb with no Composite support at all, given `+extension COMPOSITE`.
- **How:** started with the flag, asked the server whether it has the extension, ran the capture tool. `run_linux.py xvfb`.
- **What should change in the spec, if anything:** have pre-flight ask the server whether the extension is present, instead of relying on Xvfb to fail.

### F3 — The environment table does not protect Chrome or VS Code on a Wayland session · **Contradicts**

- **The spec says:** `replay-engine.md`, "The `Xvfb` display", the table of variables, including `ELECTRON_OZONE_PLATFORM_HINT` = `x11` for "Electron applications". `XDG_SESSION_TYPE` is not in it.
- **What we measured or saw:** Chrome and VS Code choose Wayland when `XDG_SESSION_TYPE=wayland`, even with `WAYLAND_DISPLAY` removed, and `ELECTRON_OZONE_PLATFORM_HINT=x11` did not stop VS Code. What happens next depends on whether they can find the compositor's socket. 3 trials per cell, stand-in socket named `wayland-0`.

  | App | C: the table, real runtime folder | S: the table, runtime folder without the socket | T: C + `XDG_SESSION_TYPE=x11` | R: S + `XDG_SESSION_TYPE=x11` |
  |---|---|---|---|---|
  | Chrome | **Opens on the user's desktop, 3/3** | **Fails to start, exit 1, 3/3** | On Xvfb, 3/3 | On Xvfb, 3/3 |
  | VS Code | **Opens on the user's desktop, 3/3** | **Fails to start, exit −5, 3/3** | On Xvfb, 3/3 | On Xvfb, 3/3 |
  | Editor, Calculator, LibreOffice, Nautilus | On Xvfb, 3/3 | On Xvfb, 3/3 | On Xvfb, 3/3 | On Xvfb, 3/3 |

  Chrome's log: `Failed to connect to Wayland display: No such file or directory`, then `The platform failed to initialize. Exiting.`

  Column S is the closest to the spec's final design, which binds only two sockets into the runtime folder. Under it, these two apps would fail at launch on every Wayland machine.
- **How:** `run_linux.py leak2` with the stand-in. Column S imitated the spec's `tmpfs` by pointing `XDG_RUNTIME_DIR` at an empty folder, without `bubblewrap`.
- **What should change in the spec, if anything:** add `XDG_SESSION_TYPE` = `x11` to the table. Passing `--ozone-platform=x11` to these apps may also work; that was not tested.

### F4 — Removing `WAYLAND_DISPLAY` is not what stops a leak · **Contradicts**, and otherwise **Confirms**

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": a modern app launched from a Wayland session with only the display variable set "will ignore that setting, connect to the user's real compositor, and open its window in the middle of their desktop". The table says removing `WAYLAND_DISPLAY` "Prevents a GTK/Qt app from ignoring `DISPLAY`".
- **What we measured or saw:**
  - With only `DISPLAY` set (way A), **all 6 toolkit apps opened on the stand-in desktop**, 3/3 each. xterm, which only speaks X11, stayed on Xvfb. This confirms the spec's warning.
  - With `WAYLAND_DISPLAY` also removed (way B) and the socket at its usual name `wayland-0`, **all 6 still leaked**, 3/3 each. Wayland programs try that name by default when the variable is missing.
  - In GTK apps the protection comes from `GDK_BACKEND=x11`. With it, they stayed on Xvfb.
  - The first pass had named the stand-in's socket `u-wl` and hid this: editor, Calculator and LibreOffice did not leak under way B there.
  - Qt was not tested: no Qt app was installed.
- **How:** `run_linux.py leak` (ways A–D, socket `u-wl`) and `leak2` (socket `wayland-0`).
- **What should change in the spec, if anything:** correct the table's reason for that row. Removing the variable alone is not sufficient while the runtime folder still holds the socket.

### F5 — A run can reach the user's running copy of an app, and it looks like success · **Spec silent** in part, **Contradicts** in part

- **The spec says:** `replay-engine.md`, "The Linux D-Bus re-grant": "`--own` of the application's own well-known bus name matters for a sharper reason: a single-instance application that cannot claim its name on the bus exits immediately, handing its launch arguments to a copy of itself running *outside* the sandbox".
- **What we measured or saw:** a copy was already open on the stand-in desktop, then the app was launched for the run. 3 trials per cell.

  | App | User's bus and HOME | Private bus and HOME | Private bus, user's HOME | The spec's proxy with `--own` |
  |---|---|---|---|---|
  | Text editor | **Handed off** (exit 0) | On Xvfb | On Xvfb | **Handed off** (exit 0) |
  | Calculator | On Xvfb | On Xvfb | On Xvfb | On Xvfb |
  | Nautilus | **Handed off** (new window on the user's desktop) | On Xvfb | On Xvfb | not tested |
  | LibreOffice | **Handed off** (new window on the user's desktop) | On Xvfb | **Handed off** | not tested |
  | Chrome | **Handed off** (exit 0) | On Xvfb | **Handed off** | **Handed off** (exit 0; no `--own` given, same HOME) |
  | VS Code | Failed to start (F3), so not a hand-off | On Xvfb | On Xvfb | not tested |

  "Handed off" means nothing appeared on Xvfb and the launcher exited 0. For the editor and Chrome the window count did not change either, so the only sign on the user's side is inside an existing window. We did not look inside.

  Two consequences:
  - **`--own` does not prevent this when the user's copy is running.** The name is already held by that copy, so the app hands off through the proxy.
  - **A private bus does not protect LibreOffice or Chrome,** which hand off through their profile folder. The spec binds a profile's grants back into `HOME`, so the same could happen there, though that exact setup was not tested.
- **How:** `run_linux.py handoff` and `proxy`. `xdg-dbus-proxy` ran without `bubblewrap`. The proxy's Chrome row ran on the first-pass stand-in.
- **What should change in the spec, if anything:** say what a run does when the app is already running on the user's desktop, and treat "launcher exited 0 and no window appeared on this display" as a failed launch rather than a success.

### F6 — Accessibility reads and actions work on Xvfb, on either bus · **Confirms**

- **The spec says:** `replay-engine.md`, "Execution surfaces" lists AT-SPI under S1, and Linux replay reads and acts through it.
- **What we measured or saw:**

  | App | Nodes | Read, median ms (private bus) | Read through the user's bus, median ms | Set text | Press |
  |---|---|---|---|---|---|
  | Text editor | 85 | 24 | 31 | 10/10 | Main Menu opened |
  | Calculator | 107 | 33 | 35 | 10/10 | 7+3= gave 10, 10/10 |
  | LibreOffice Calc | 2,020 | 346 | 346 | 10/10 | File menu opened (seen in a picture) |
  | Chrome | 244 | 36 | 38 | see F7 | New Tab, tree changed 10/10 |
  | VS Code | 351 | 41 | 54 | see F7 | File menu, tree changed 10/10 |
  | Nautilus | 158 | 50 | 48 | no text field | Main Menu opened |
  | xterm | 0 | — | — | — | No accessibility tree. Only fake input can drive it |

  - **Isolation:** apps on a private bus were invisible from the user's bus, in all 7 cases.
  - **The spec's filtered path works:** through `xdg-dbus-proxy --filter --talk=org.a11y.Bus …`, the editor (85 nodes), Calculator (107) and Chrome (278–280) were readable from the user's bus, 3/3 each.
  - One calculator press took more than 0.2 s to show its answer, so a read straight after an action can be stale. Our first check got this wrong.
- **How:** whole-tree read 11 times, first discarded, on the monotonic clock. Tree walk skips tables claiming over 1,000 children (LibreOffice's sheet). `run_linux.py ax`, `ax2`, `final`, `proxy`. Chrome and VS Code ran with `--force-renderer-accessibility`, so **these Chrome rows are not the spec's automation browser**, which uses CDP.
- **What should change in the spec, if anything:** nothing.

### F7 — Chrome and VS Code text fields have no `EditableText` interface · **Contradicts**

- **The spec says:** `replay-engine.md`, "The clipboard", direct value write on Linux: "S1 AT-SPI2 `EditableText.SetTextContents`".
- **What we measured or saw:** the fields are marked editable, but `SetTextContents` cannot be called on them, 0 of 10 for each. The interfaces offered:
  - Chrome's "Amount" field: Accessible, Action, Collection, Component, Document, Hyperlink, Text.
  - VS Code's `note.txt` editor: the same plus Hypertext.

  Typing through XTest reached both, 10 of 10.
- **How:** listed each element's interfaces, tried the call 10 times. `run_linux.py ax2`. Chrome 156 and VS Code 1.143.1.
- **What should change in the spec, if anything:** for Chromium and Electron apps on Linux, this ladder step does not exist. A browser has CDP; an Electron app falls to the next rung, synthetic typing.

### F8 — Two copies of an app share one registry, with the same name · **Spec silent**

- **The spec says:** nothing we could find on telling apart a run's copy of an app from the user's copy when both are in the one accessibility registry, which is what the proxy design produces.
- **What we measured or saw:**
  - One Chrome on the stand-in desktop and one on Xvfb: the user's registry listed **two "Google Chrome" entries**, with different process ids.
  - Likewise two "gnome-calculator" entries.
  - An automation that picks an app by name could press a button in the user's copy. The process id was the only thing we used to tell them apart: the Xvfb window's `_NET_WM_PID` matched one entry.
- **How:** `run_linux.py final` and `proxy`.
- **What should change in the spec, if anything:** say that a reader on the user's bus selects applications by the process ids of its own run, never by name.

### F9 — A process on the display can pull apps onto a different accessibility bus · **Spec silent**

- **The spec says:** `replay-engine.md`, "The `Xvfb` display", gives `DBUS_SESSION_BUS_ADDRESS` as the route to the accessibility bus.
- **What we measured or saw:**
  - With a private session on the same display, the display's root window carried `AT_SPI_BUS` once an app had started accessibility.
  - Chrome, VS Code and LibreOffice launched there with the *user's* bus address read **0 nodes** from the user's bus.
  - The same three on a display with no session of their own read 244, 351 and 2,020 nodes.
  - GTK 4 apps (editor, Calculator, Nautilus) were not affected.
  - We inferred from this that those three take the address from the display's property ahead of the bus address. We did not read the library code.
- **How:** `run_linux.py ax`, `ax2`, `final`; `xprop -root AT_SPI_BUS`.
- **What should change in the spec, if anything:** note that the run's display must not carry an `AT_SPI_BUS` from any other session.

### F10 — Composite redirection must be held open across captures · **Spec silent**, and **Confirms** the danger the spec names

- **The spec says:** `replay-engine.md`, "Linux — the `Xvfb` display, with Composite redirection": "Redirection gives each top-level window its own off-screen pixmap, so its contents are complete whether or not anything overlaps it." It shows the three calls together, and says nothing about how long the redirection must last.
- **What we measured or saw:** the window was fully covered by an xterm. Redirection belongs to the X connection that asked for it, so a capture tool that connects, captures and exits has it on only for that moment. 3 repeats per cell, 11 frames each, one second apart.

  | App | Redirect only during each capture | Redirect held from startup | Redirect held from when the window appeared |
  |---|---|---|---|
  | LibreOffice Calc | **Wrong, no error:** 76% of pixels match, the rest are the xterm's | Correct: 100% match | Correct: 100% match |
  | Chrome (running stopwatch) | **Flat blank frame,** σ 0, 1 distinct frame of 11 | Correct, stopwatch running: **11 distinct of 11** | Correct, 11 distinct of 11 |
  | VS Code | **Flat blank frame,** σ 0 | Correct (94% match; its title bar is dimmed when unfocused) | Correct (94% match) |
  | Text editor, Calculator | Correct: 99.98% or more | Correct | Correct |

  - The LibreOffice case is exactly the silent failure the spec warns about, with Composite on. See `data/pictures/libreoffice-covered-redirect-per-capture.png`.
  - The flat frame was caught by the blank test, which reads it as `degraded`. The neighbour's pixels passed it (σ 4.4).
  - Covered windows also recovered within 26–83 ms once the cover was removed, so a per-capture tool is right most of the time and wrong only under overlap.
  - **Half-covered Chrome is wrong too, and harder to catch.** Without holding, the covered part of the picture is flat grey and the rest is real, so it passes the blank test (σ about 20), and frames keep changing (6–7 distinct of 11) because the uncovered part is still drawing. This came from one picture we looked at, plus those numbers from 6 repeats. The half-covered case was not repeated with redirection held.
  - The pictures also show Chrome's "Restore pages?" bubble, because we killed Chrome between trials. It has no bearing on these results.
  - Chrome's `--disable-features=CalculateNativeWinOcclusion` and `--disable-backgrounding-occluded-windows` made no difference to the per-capture result, in any combination tried. Switching `--app` and `--force-renderer-accessibility` made none either.
  - **Why the earlier `photographing-one-window` result differs:** its fully-covered test used the GTK editor, which is correct either way, and its stopwatch test used one long-lived connection. Its results stand.
  - We did not establish why the three apps behave differently without holding.
- **How:** `keeper.py` holds the redirection on its own connection; `capture shot` reads with a new connection. `run_linux.py verify`, `final`, `redirect`.
- **What should change in the spec, if anything:** state that a long-lived connection redirects each window (or the root's subwindows) before anything can cover it, and keeps it for the whole run.

### F11 — Nothing on Xvfb stopped drawing for lack of a viewer · **Confirms** for Linux

- **The spec says:** `replay-engine.md`, "Where the pixel plane exists": "Linux, `Xvfb` with Composite redirection | Available". The Windows argument for no pixels (composition, and Chromium's throttling) does not apply here, but we report it because the brief asks.
- **What we measured or saw:**
  - A Chrome stopwatch on a display nobody can see gave **11 distinct frames of 11**, one second apart. With redirection held, the same held while fully covered.
  - The spec's probe, applied on Linux, never came near its bound. The slowest first usable frame in any warm launch was **968 ms**, against the Windows bound of 8,000 ms. Table in "Numbers".
  - The first frame that passes is not always the real content. All 10 of VS Code's first passing frames were `suspicious` (σ 0.81, a near-empty dark window).
- **How:** `run_linux.py extras`, `probe`, `redirect`.
- **What should change in the spec, if anything:** nothing for Linux. **Nothing here is evidence about the Windows desktop.**

### F12 — XTest reached every app, and did not touch the other desktop · **Confirms**

- **The spec says:** `replay-engine.md`, "The clipboard": on Linux, synthetic typing is "S2 XTest". "Isolated virtual display/desktop (fallback)": the app's display is "entirely separate from the user's own screen."
- **What we measured or saw:**
  - Raw XTest typing arrived **10 of 10 in all 7 apps.**
  - `ctrl+a`, `BackSpace` chords arrived 10 of 10 in the editor, LibreOffice, Chrome and VS Code. Clicking Calculator's 7 arrived 10 of 10.
  - A canary document open on the stand-in desktop read `CANARY` before and after the whole input stage.
  - XTest follows the focus: with another window focused, the target received 0 of 10, as expected.
- **How:** unique random tokens, read back through AT-SPI (xterm through its output file). The receiving test window checked the event's own "sent" flag: raw XTest arrived unflagged, 10/10. `run_linux.py input`, `final`, `verify`.
- **What should change in the spec, if anything:** nothing.

### F13 — XSendEvent, the nearest thing to a posted message, is unreliable · **Spec silent**

- **The spec says:** Linux uses XTest. It does not discuss XSendEvent. We tested it as the counterpart of the Windows `PostMessage` question in the brief, because it is the only Linux API addressed to one window.
- **What we measured or saw:** raw core `SendEvent`, the event flagged as sent 10/10 by the test window. n=10 per cell.

  | App | Target has focus | Another window has focus |
  |---|---|---|
  | LibreOffice Calc | **10/10** | **10/10** |
  | Chrome | 10/10 | 0/10 |
  | VS Code | 10/10 | 0/10 |
  | Text editor, Calculator, Nautilus | 0/10 | 0/10 |
  | xterm | 0/10 (its manual says it discards these by default) | 0/10 |

- **How:** `rawkey.py send`. `run_linux.py final`.
- **What should change in the spec, if anything:** nothing needed, since XTest works on a display the run owns. It does mean no Linux result here supports Windows' posted-message mechanism.

### F14 — Without a window manager, keystrokes do not always go nowhere · **Contradicts**

- **The spec says:** `replay-engine.md`, "The `Xvfb` display": "With no window manager **no window ever receives input focus**, so every synthetic keystroke on the isolated surface goes nowhere."
- **What we measured or saw:** XTest typing with Openbox killed. n=10 per cell.

  | App | Pointer off the window | Pointer on the window | `XSetInputFocus`, pointer off |
  |---|---|---|---|
  | Text editor | **10/10** | 10/10 | 10/10 |
  | Calculator | **10/10** | 10/10 | 10/10 |
  | Chrome | 0/10 | 10/10 | 10/10 |
  | xterm | 0/10 | 10/10 | 10/10 |

  - Chrome's two working columns include a click on the field. Its first column has no click, so its 0/10 may mean only that no field had focus.
  - The other reasons the spec gives for a window manager (maximise, dialog stacking, window actions) were not tested. Openbox may well still be the right choice.
- **How:** `run_linux.py nowm`.
- **What should change in the spec, if anything:** soften "no window ever receives input focus". Input can arrive without a window manager, but where it goes is not dependable, which is still a reason to run one.

### F15 — The clipboard is not shared, but its owner cannot always be identified · **Confirms**, and **Contradicts** one detail

- **The spec says:** `replay-engine.md`, "The clipboard": "an `Xvfb` display is its own X server and its selections are its own, so the person's clipboard is never touched." And the attributed read: "`_NET_WM_PID` of the X11 selection owner".
- **What we measured or saw:**
  - **No crossing in either direction,** n=10 each: stand-in → Xvfb 0/10, Xvfb → stand-in 0/10, one Xvfb → another Xvfb 0/10. Controls within one session worked 10/10.
  - Copying and pasting on Xvfb through XTest worked in the editor, Chrome and VS Code, 5/5 each. Copy worked in LibreOffice, 5/5. None reached the stand-in's clipboard.
  - **Attribution:** the owner's `_NET_WM_PID` matched the app in the editor and LibreOffice, 5/5. In **Chrome and VS Code the owner window has no `_NET_WM_PID`**, 0/5.
  - After the app exits, the selection is gone, for all apps tested. Nothing on the display keeps it.
  - xterm's copy was not exercised: our key press did not select anything.
- **How:** `clip.py` on X, GNOME Shell's clipboard on the stand-in. `run_linux.py clip`.
- **What should change in the spec, if anything:** the attributed read needs another way to recognise a Chromium or Electron owner on X11.

### F16 — Notifications and sound leave the display unless the bus and runtime folder are built for it · **Spec silent** on notifications, **Confirms** on sound

- **The spec says:** `replay-engine.md`, "The Linux D-Bus re-grant", grants `--talk=org.freedesktop.Notifications` because an app that cannot post one "blocks in a way that looks like a hang". The runtime folder has "exactly two sockets bound in".
- **What we measured or saw:**
  - **Notifications:** on the user's bus, `notify-send` returned an id 3/3. On a private bus it failed 3/3. **Through the spec's proxy, a direct `Notify` call returned an id,** so a run's app can post to the user's notification area, by design.
  - `notify-send` itself failed through the proxy (`Could not connect: Permission denied`), while `gdbus` through the same proxy worked. We did not chase why.
  - **Sound:** listeners placed where the audio server's sockets live were reached by a Chrome playing a tone, 3/3, with the normal runtime folder. With a runtime folder without those sockets, 0/3. No audio was played, and no real audio server was involved.
- **How:** `run_linux.py verify`, `final`, `redirect`. The first pass's sound row for way C was void, because Chrome had not started (F3).
- **What should change in the spec, if anything:** decide whether a run's notifications should reach the user's screen, and say so.

---

## Numbers

Raw data is in `data/raw/` as one JSON line per trial.

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Xvfb, spawn to display number (`-displayfd`) | A-lx-xvfb | 20 | 36 | 34 | 39 | 33 | 40 | ms |
| Window appears: text editor | A-lx-xvfb | 10 | 212 | 200 | 218 | 189 | 218 | ms |
| Window appears: Calculator | A-lx-xvfb | 10 | 198 | 194 | 217 | 193 | 224 | ms |
| Window appears: LibreOffice Calc | A-lx-xvfb | 10 | 340 | 330 | 345 | 324 | 369 | ms |
| Window appears: Chrome | A-lx-xvfb | 10 | 188 | 178 | 200 | 174 | 200 | ms |
| Window appears: VS Code | A-lx-xvfb | 10 | 343 | 323 | 351 | 323 | 371 | ms |
| Window appears: Nautilus | A-lx-xvfb | 10 | 221 | 215 | 225 | 215 | 226 | ms |
| Window appears: xterm | A-lx-xvfb | 10 | 56 | 53 | 57 | 51 | 57 | ms |
| First frame not blank: text editor | A-lx-xvfb | 10 | 270 | 262 | 289 | 253 | 297 | ms |
| First frame not blank: Calculator | A-lx-xvfb | 10 | 278 | 268 | 297 | 266 | 300 | ms |
| First frame not blank: LibreOffice Calc | A-lx-xvfb | 10 | 502 | 465 | 526 | 458 | 968 | ms |
| First frame not blank: Chrome | A-lx-xvfb | 10 | 370 | 360 | 381 | 338 | 384 | ms |
| First frame not blank: VS Code | A-lx-xvfb | 10 | 483 | 466 | 518 | 465 | 529 | ms |
| First frame not blank: Nautilus | A-lx-xvfb | 10 | 285 | 280 | 296 | 271 | 311 | ms |
| First frame not blank: xterm | A-lx-xvfb | 10 | 75 | 72 | 78 | 72 | 81 | ms |

The "first frame" clock starts at spawn and includes launching the capture tool for each attempt. First launches were discarded; the coldest was the text editor's first frame at 1,300 ms. Accessibility read times are in F6.

---

## Things that did not work

- **Firefox could not be tested.** The snap exited 1 with `… is not a snap cgroup for tag snap.firefox.firefox` when started under the private session. Only one attempt, from this terminal.
- **`xdotool type --window` is not always XSendEvent.** With the target focused, the receiving window saw XTest events (10/10 unflagged); unfocused, sent events (10/10 flagged). Version 3.20160805.1. The first input stage's "sendevent" column is therefore mixed and is not used in any finding above. F13 uses a raw sender, and F12's chords and typing use `xdotool` without `--window`. Calculator's click through `xdotool click --window` was 0/10, and its mechanism was not separately checked.
- **A reader that counted the wrong app.** Our first reader fell back to every app on the bus when a process id had no entry, and reported GNOME Shell's 1,614 nodes as xterm's. Fixed before any measured run.
- **The first stand-in hid leaks,** through its unusual socket name (F4).
- **A capture tool that exits between captures gave wrong results** (F10). This cost a wrong first conclusion that covered Chromium windows go blank.
- **Our Chrome `Submit` press proved nothing:** the test page's button has no effect. `New Tab` replaced it.

---

## Surprises and open questions

- Why does Nautilus leak under way B with the socket named `u-wl`, when the editor does not? Not chased. With the socket named `wayland-0`, all of them leak, so it does not change F4.
- Does the proxy behave the same inside the real `bubblewrap` sandbox? All proxy and runtime-folder tests here were without it.
- Does any of this change on a real logged-in desktop or a real X11 session? Neither was tested.
- Windows may well differ on all of this, and only a Windows round can say.

---

## How to re-run this

Needs: `xvfb`, `openbox`, `xdotool`, `xdg-dbus-proxy`, GNOME Shell, the apps above (Chrome and VS Code unpacked in `/var/tmp/xp-apps`), `python-xlib` and `pillow` in `/var/tmp/whd-pylib`, and `code/bin/capture` built from `code/capture`. Plug the laptop in. Nothing touches the real desktop.

```bash
cd code
./run_all.sh /var/tmp/whd-run/out        # xvfb probe leak handoff ax proxy input nowm clip extras
./run_followup.sh /var/tmp/whd-run/out   # leak2 ax2 verify, stand-in socket named wayland-0
export USHELL_WL=wayland-0
python3 run_linux.py /var/tmp/whd-run/out final
python3 run_linux.py /var/tmp/whd-run/out redirect
```

Each stage can be limited to some apps with a third argument, for example `python3 run_linux.py OUT input chrome,xterm`.
