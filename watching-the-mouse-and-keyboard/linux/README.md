# watching-the-mouse-and-keyboard — system-wide input hooks and how they fail

**Platforms:** macOS · Windows · Linux (X11 session, plus one test on Wayland)
**Language:** Rust
**Time:** about 2½ days in total (task times below)
**Kind:** Core
**Do this first:** nothing required. Read the safety section of `GETTING-STARTED.md` first; this experiment builds a keylogger.

---

## In one paragraph

While someone teaches the product a task, it needs to know every click and keystroke they make, in every application. Each operating system offers a way to watch all input system-wide: a **hook** on Windows, an **event tap** on macOS, **XRecord** on Linux X11. The spec's big worry is that these mechanisms **fail silently**. If your code is a little slow, the OS quietly disconnects it and you never find out, so the recording looks fine but is missing half the actions. The spec describes these failure modes and how it will detect them. You will build a hook on each OS, then deliberately trigger every failure mode, measure exactly when it happens, and check whether the spec's detection works.

---

## Background: what you need to know first

### What a hook is

A **hook** is a callback (see `GETTING-STARTED.md`) that the operating system calls for every input event anywhere on the system, before or as the event is delivered to the application it was meant for. Your function receives details like "left mouse button pressed at (340, 220)" or "key A pressed, Shift held."

### Why hooks have time limits

On Windows and macOS, input events wait while your hook runs. If your hook took a whole second, every click on the computer would be delayed by a second, and the machine would feel frozen. So the OS gives hooks a time limit. A hook that is too slow is **disconnected**, and the important part is that **nothing tells you.** Events just stop arriving. The spec's answer is a callback that does almost nothing (copy the event, hand it to another thread, return) plus a **watchdog**: a timer that checks every 2 seconds whether the hook is still alive.

### Message loops and run loops

On Windows, a hook only fires if the thread that installed it is running a **message loop**: a loop calling `GetMessage` that waits for and dispatches OS messages. On macOS the equivalent is a **run loop** (`CFRunLoop`). If you forget it, your hook is installed but never called. A very common first mistake.

### The APIs

| OS | API | Notes |
|---|---|---|
| Windows | `SetWindowsHookExW(WH_MOUSE_LL, …)` and `(WH_KEYBOARD_LL, …)` | "LL" means low-level, system-wide. The time limit is set by the registry value `HKEY_CURRENT_USER\Control Panel\Desktop\LowLevelHooksTimeout`, if present |
| macOS | `CGEventTapCreate` with `kCGEventTapOptionListenOnly` | Needs the **Input Monitoring** permission. When the OS disables a tap it may call your callback with a special event type, `kCGEventTapDisabledByTimeout` or `kCGEventTapDisabledByUserInput`. Check whether that happens. |
| Linux X11 | XRecord extension, via `x11rb` with the `record` feature | Needs its own separate connection to the X server; `XRecordEnableContext` blocks its thread |

**Start with the `rdev` crate.** It wraps all three mechanisms (it uses exactly these APIs underneath; check its source to confirm) and gets you logging events in an hour. For the failure-mode tasks you may need the raw APIs, so you can see the OS's special signals. That is fine, and a good learning step.

### Two things the OS hides from hooks on purpose

- **Elevated applications on Windows.** A program running as Administrator (Task Manager, Registry Editor, installers) has a higher "integrity level." A normal-level hook cannot see input going to it. This is a security boundary.
- **Secure keyboard entry on macOS.** When a password field has focus, macOS turns on "secure event input," and **no** event tap receives keystrokes, so password-stealing programs cannot read them. Terminal also has a menu option for it: Terminal → Secure Keyboard Entry. Some password managers turn it on and forget to turn it off.

---

## What the spec says

From `teaching-pipeline.md`, sections **"OS input hooks"** (Windows, macOS, Linux X11 and Wayland subsections), **"Threading model,"** and **"Memory and performance during recording"**:

1. **Windows:** "If the callback takes longer than **~300 ms** to return, Windows *silently* removes your hook. No error, no crash — events just stop arriving." Handled by a fast callback "<0.01 ms" plus a watchdog every **2 seconds** that re-installs it.
2. **Windows:** "If the user interacts with an app running as Administrator … the hook won't see those events." Handled by polling the mouse position: "If the position changes but no events arrived, a gentle warning is shown."
3. **macOS:** "If the callback takes longer than **~500 ms**, macOS disables the event tap." The watchdog checks `CGEventTapIsEnabled()` every 2 seconds and re-enables it. "Unlike Windows, macOS keeps the tap object alive."
4. **macOS:** Input Monitoring is "necessary and sufficient"; keyboard and mouse are "gated together, never separately." (This was measured on macOS 26.3.1; re-check on the shared MacBook's version.) The watchdog must call `CGPreflightListenEventAccess()` to tell "disabled for being slow" from "no permission."
5. **macOS:** "`EnableSecureEventInput` — turned on by any password field, native or third-party — stops keyboard events reaching every tap."
6. **Linux:** on a Wayland session, `$DISPLAY` is set, `XRecordQueryVersion` **succeeds**, "while the events that arrive cover only XWayland clients and omit every native Wayland application." (**XWayland** is the compatibility layer that lets old X11 apps run on Wayland.)
7. **Threading:** the hook needs its own thread running a message loop or run loop.

### Why we are not sure all of this is true

The two timeout numbers (~300 ms, ~500 ms) are approximate and unsourced. Whether there is any signal when a hook is removed (point 1 says none) or disabled (point 3 does not mention `kCGEventTapDisabledByTimeout`) changes how the watchdog should be built. Point 2's mouse-polling idea is untested. Point 6 is the trap the whole Linux probe design is built to avoid, and it should be seen happening at least once.

---

## The questions

- **Q1.** On each OS, at what callback delay does the hook stop receiving events? Is it a sharp threshold?
- **Q2.** When it stops, is there **any** signal: a special event, an error, a return value?
- **Q3.** Can the hook be revived (re-installed, re-enabled), and does the spec's 2-second watchdog actually catch it?
- **Q4.** Windows: are events to an elevated app invisible? Does mouse-position polling detect the gap?
- **Q5.** macOS: does secure input block keystrokes from your tap while mouse events continue? Can your program detect that secure input is on?
- **Q6.** Linux: on a Wayland session, does XRecord "work" while only seeing XWayland apps?
- **Q7.** How long does your callback itself take?

---

## Tasks

### Task 1 — Read
Read `teaching-pipeline.md` → "OS input hooks," all subsections. Make a table: failure mode × OS → what the spec says happens, and what it does about it.

### Task 2 — A logger on every OS
Using `rdev` or the raw APIs, write a logger that prints each event's type, position or key **category** (letter, digit, space, modifier, other; **not** the actual key, see the safety note), and a monotonic timestamp. Run it on all three OSes. Confirm clicks and keys from several different applications all arrive.

Measure Q7: wrap your callback body in timing code, keep the timings in memory, and print the median and maximum when you quit.

### Task 3 — Find the time limit
Add an artificial delay to the callback: sleep for D milliseconds, but **only on the first left-click after a key press of F9**, so you can control when it happens. Then for D = 100, 200, 250, 300, 350, 400, 500, 750, 1000, 2000 ms:

1. Start the logger fresh.
2. Press F9, then click once (the slow click).
3. Click 5 more times, normally.
4. Did the 5 normal clicks arrive? Did any special event arrive?

Do 3 repetitions per D value per OS. On Windows, also read the `LowLevelHooksTimeout` registry value, if present, and write it down.

On macOS, use the raw `CGEventTap` API for this task, and check whether your callback is ever called with event type `kCGEventTapDisabledByTimeout`.

### Task 4 — The watchdog
Add the spec's watchdog: a timer every 2 seconds.

- **macOS:** check `CGEventTapIsEnabled()`; if false, check `CGPreflightListenEventAccess()`; if the permission is present, call `CGEventTapEnable(tap, true)`.
- **Windows:** there is no "is my hook installed?" call. Find a way to detect it. One idea from the spec: track when the last event arrived, and compare with mouse movement seen by polling `GetCursorPos`. Another: inject a harmless test event and see if it arrives. Describe what you chose.

Trigger a timeout as in task 3, keep using the computer normally, and measure: how long until the watchdog notices? How many events were lost in between?

### Task 5 — Things the OS hides
1. **Windows, elevated apps:** start Notepad "Run as administrator." With your logger running normally (not elevated), type and click in it. Do the events arrive? Now poll `GetCursorPos` every 200 ms alongside the hook. When the mouse moves over the elevated window, does polling see movement while the hook sees nothing? Is that a usable detector?
2. **macOS, secure input:** with your logger running, turn on Terminal → Secure Keyboard Entry, then type in **another** app, such as TextEdit. Do keystrokes arrive? Do mouse clicks? Then turn it off. Next, open a web page with a password field (a login page, using a made-up account; **do not type a real password**), click into the password field, and type. Same questions. Can your program detect secure input? Look up `IsSecureEventInputEnabled()`.
3. **macOS, permission removed while running:** start the logger, then switch Input Monitoring off for it in System Settings. What happens? Does your watchdog notice and tell the two cases apart?

### Task 6 — The Wayland trap
Log into the **Wayland** session. Run your XRecord-based logger. Does it start without error? Then type and click in:

- a native Wayland app, such as gnome-text-editor;
- an app running under XWayland. Some Electron apps, and apps started with `GDK_BACKEND=x11`, run under XWayland; `xlsclients` lists X11 clients.

Which events arrive? This is the trap from spec point 6; record exactly what you see.

---

## What to record

In `findings.md`:

- **The timeout table:** OS × delay D → events kept / lost, special signal seen. State the threshold you found per OS.
- **The watchdog result:** time to detect and events lost, per OS, and how you detected hook loss on Windows.
- **The hidden-input results:** elevated apps (Windows), secure input and permission removal (macOS), the Wayland trap (Linux).
- **Callback duration:** median and maximum.
- Labelled findings on spec points 1–7.

## When you are done

- [ ] Logger runs on all three OSes.
- [ ] Timeout threshold measured, 3 repetitions per value per OS.
- [ ] Watchdog built and timed.
- [ ] All hidden-input cases tried.
- [ ] Raw logs deleted; only timings and categories kept.

## Traps and tips

- **Never log real key identities into files you keep.** Log categories. If you need real keys for debugging, print them to the terminal only.
- **Windows Defender** may quarantine your program. See `GETTING-STARTED.md`.
- **If your Windows hook never fires,** you forgot the message loop. **If your macOS tap never fires,** check the run loop and then the Input Monitoring permission, in that order. Remember the Terminal trap.
- **On macOS, after granting Input Monitoring,** you usually have to restart the program for the grant to take effect.
