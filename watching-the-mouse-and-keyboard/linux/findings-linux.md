# Findings — watching-the-mouse-and-keyboard, Linux round

**Who:** Rudra (run unattended, 2026-11-09)
**Code:** private scratch repo `rudranaresh0201/everydayworksresults` (access on request), commit `8000547`, folder `watching-the-mouse-and-keyboard/linux/code/`. Script names below are in that folder.
**Status:** findings written. Linux only. Windows and macOS are not measured.

**What this round is.** The brief's Linux parts: a raw XRecord logger (Task 2), the callback-delay sweep (Task 3), what a stalled logger loses (Task 3, with a flood), the callback's own duration (Q7), a keyboard grab of the kind X11 password prompts take (the nearest Linux relative of macOS secure input), and the Wayland trap (Task 6, Q6).

**Where it ran.** The X11 parts ran on a **private `Xvfb` display** with Openbox (`code/xs`), with input injected by `xdotool` (XTest) into that display only. XRecord records XTest input exactly as it records real input. The Wayland trap ran on a **private headless GNOME Shell** (`code/wshell`) standing in for a Wayland session, with its own XWayland, and input sent through Mutter's RemoteDesktop interface (`code/rd.py`). The user's own session was never touched.

**What it is not.** No real X11 login and no real Wayland login: the trap was reproduced on a stand-in, not by typing in the user's session. Windows (Q1–Q4) and macOS (Q5) are not measured. Keys are logged by category only (letter, digit, …); nothing typed is kept.

All data is in `data/`. The machine's hostname and home path are replaced in the data.

---

## Machine

| Label | OS and exact version | Session | CPU | RAM | Notes |
|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-42 | Xvfb (xserver 21.1.22) + Openbox 3.6.1, private display | Intel Core Ultra 5 125H | 6.8 GB | RECORD extension 1.13 |
| A-lw-standin | the same machine | private headless GNOME Shell 50 with XWayland 24.1.10 | — | — | input through Mutter RemoteDesktop |

**The logger** (`xrec`, Rust, x11rb 0.14) is the spec's design: one X connection creates the recording context, a second runs `XRecordEnableContext` on its own thread, and a watchdog thread prints every 2 s how long it has been since the last reply. `--delay-ms D` makes the callback sleep for D ms on the first click after an F9 press, which is how a slow callback is simulated. Details in `data/machine.txt`.

---

## Short answer

**XRecord on X11 has no time limit.** With the callback stalled for 100 ms up to **120 s**, every event arrived, 5 of 5 in all 39 trials. They arrived late, by as long as the stall, and in order. Nothing closed, and no error or special event was sent (F1).

**A stall loses nothing even under load.** During a 60 s stall, 20,000 pointer moves and 200 clicks were injected. All 20,200 arrived once the callback returned (F2).

**The callback is fast: median 8.5 µs, maximum 48 µs**, over 2,600 callbacks. The spec's "<0.01 ms" holds for the median, not the maximum (F3).

**A keyboard grab hides nothing from XRecord.** With a window holding the keyboard grab, as X11 password prompts do, XRecord still saw all 20 key presses (F4).

**The Wayland trap is real.** On the Wayland stand-in, XRecord started without error (RECORD 1.13). It saw 10 of 10 key presses and 5 of 5 clicks in xterm (XWayland), and **0 of 10 and 0 of 5** in GNOME Text Editor (native Wayland), while Text Editor itself received all 10 keys. Same in 3 of 3 rounds (F5).

| # | Finding | Spec |
|---|---|---|
| F1 | No callback deadline: 100 ms–120 s stalls, 39/39 trials, every event delivered late, nothing lost, no signal | Confirms ("the X server never disconnects a slow recording client, it queues for it") |
| F2 | 60 s stall during 20,000 moves + 200 clicks: all received | Confirms |
| F3 | Callback 8.49 µs median, 48.22 µs maximum (2,600 callbacks) | Number; "<0.01 ms" holds for the median only |
| F4 | A keyboard grab does not hide keys from XRecord (20/20) | Spec silent |
| F5 | Wayland stand-in: XRecord starts, sees XWayland input only; native Wayland input 0/30 | Confirms spec point 6 |

---

## The timeout table

Each trial: start the logger with `--delay-ms D`, press F9, click once (the slow click), then click 5 more times 100 ms apart. 3 repetitions per D. "Delay" is when each of the 5 normal clicks reached the logger, after it was sent. Data: `data/sweep.jsonl`.

| D (ms) | Received | Connection closed | Special event | Delay of the 5 normal clicks, ms (rep 0) |
|---|---|---|---|---|
| 100 | 15/15 | no | none | 18, 17, 17, 18, 17 |
| 200 | 15/15 | no | none | 17, 17, 18, 17, 18 |
| 250 | 15/15 | no | none | 49, 18, 20, 19, 17 |
| 300 | 15/15 | no | none | 99, 18, 17, 19, 17 |
| 350 | 15/15 | no | none | 149, 18, 19, 21, 21 |
| 400 | 15/15 | no | none | 199, 20, 18, 18, 18 |
| 500 | 15/15 | no | none | 299, 79, 17, 19, 17 |
| 750 | 15/15 | no | none | 549, 329, 109, 18, 19 |
| 1,000 | 15/15 | no | none | 799, 579, 363, 144, 17 |
| 2,000 | 15/15 | no | none | 1,799, 1,580, 1,361, 1,146, 926 |
| 5,000 | 15/15 | no | none | 4,799, 4,580, 4,362, 4,144, 3,922 |
| 30,000 | 15/15 | no | none | 29,799 … 28,920 |
| 120,000 | 15/15 | no | none | 119,799 … 118,917 |

The other two repetitions are within 3 ms of these. The delays fall by about 220 ms per click, which is the time between clicks: every click waited until the stall ended, then all were delivered at once. About 17 ms is the floor, mostly `xdotool` starting up.

**Threshold:** none found on X11, up to 120 s.

---

## Findings

### F1 — XRecord on X11 has no callback deadline; a stall delays events and loses none · **Confirms**

- **The claim (current spec, `teaching-pipeline.md`, "Linux (X11): XRecord"):** XRecord has no callback deadline; the X server never disconnects a slow recording client, it queues for it.
- **Measured:** 13 delays from 100 ms to 120 s, 3 repetitions each. Every trial received 5 of 5 later clicks. No trial saw the data connection close, an error, or any reply other than ordinary events. The watchdog thread kept printing every 2 s throughout; "seconds since the last reply" simply grew during the stall.
- **What it means:** on X11 a slow callback costs latency, not events. The 2 s watchdog has nothing to revive on X11; it can only report a stall.
- **Data:** `data/sweep.jsonl`, `data/run.log`.

### F2 — Under load, a 60 s stall still loses nothing · **Confirms**

- **Measured:** callback stalled 60 s; meanwhile 20,000 pointer moves and 200 clicks were injected in 3.1 s. All 20,000 moves and 200 clicks were received; the last arrived 60.1 s after the stall began. A control run without a stall received 5,000 of 5,000 moves.
- **What it means:** the X server buffered at least 20,200 events (about 650 KB) for a client that did not read for a minute, without dropping or disconnecting. A larger backlog was not tried.
- **Data:** `data/flood.jsonl`.

### F3 — The callback takes 8.5 µs at the median, 48 µs at most · **Number**

- **The claim (brief, spec point 1's design):** a fast callback, "<0.01 ms".
- **Measured:** 1,000 key presses and 300 clicks → 2,600 callbacks (press and release). The time to handle one reply, measured with `Instant` around the callback body: median 8.49 µs, maximum 48.22 µs.
- **What it means:** the median is under 10 µs, but the slowest callbacks are about 5× that. On X11 this has no consequence (F1); on Windows and macOS it is far below their limits.
- **Data:** `data/cbtime.jsonl`.

### F4 — A keyboard grab does not hide keys from XRecord · **Spec silent**

- **Measured:** a small window (`code/grabber.py`) took an X keyboard grab (`XGrabKeyboard` returned success), as X11 password prompts and screen lockers do. 20 letter keys were sent: XRecord saw 20, and the grabbing window received 20. Without the grab: 20 and 20.
- **What it means:** on X11 there is no equivalent of macOS's secure input. A recorder sees keystrokes typed into a password prompt that uses a grab. The spec's keystroke safety therefore cannot rely on the OS hiding them on X11. Only categories were logged here.
- **Data:** `data/grab.jsonl`, `data/grab-app-0.log`, `data/grab-app-1.log`.

### F5 — On a Wayland session, XRecord starts and sees only XWayland apps · **Confirms** (spec point 6)

- **The claim:** on a Wayland session, `$DISPLAY` is set, `XRecordQueryVersion` succeeds, and the events that arrive cover only XWayland clients.
- **Measured (3 rounds, private GNOME Shell stand-in):** the logger connected to the stand-in's XWayland and reported RECORD 1.13. In each round, 10 letter keys and 5 left clicks were sent to each app through Mutter RemoteDesktop:

  | Target | Keys seen by XRecord | Clicks seen by XRecord | Keys the app received |
  |---|---|---|---|
  | xterm (XWayland) | 10 letters (+1 other key) | 5/5 | 10/10 |
  | GNOME Text Editor (native Wayland) | 0 | 0 | 10/10 |

  The same in all 3 rounds. `xlsclients` listed only `ibus-x11`, `mutter-x11-frames` and xterm. The one extra key XRecord saw in xterm rounds was a non-letter key; it was not identified.
- **What it means:** the trap is exactly as the spec describes: nothing fails, and native Wayland input is simply missing. This was a stand-in, not a real Wayland login; the earlier `linux-wayland-recording` round covers what a recorder can see there instead.
- **Data:** `data/trap.jsonl`.

---

## Numbers

| What | Setting | n | Median | Max |
|---|---|---|---|---|
| Callback duration | key presses and clicks | 2,600 | 8.49 µs | 48.22 µs |
| Click delivery, no stall | D = 100 ms, normal clicks | 15 | 17.4 ms | 18.3 ms |

## Things that did not work

- The brief's real X11 login (Ctrl+Alt+F3 → `startx`) was not used; the private display stands in for it.
- The real Wayland login was not used; typing in it would need someone at the keyboard.

## Surprises and open questions

- The extra non-letter key in the xterm rounds of F5.
- How large a backlog the X server keeps for a stalled recording client before something gives (F2 stopped at about 650 KB).

## How to re-run this

```
cd watching-the-mouse-and-keyboard/linux/code
cargo build --release --manifest-path xrec/Cargo.toml --target-dir /var/tmp/wmk-target
python3 run_wmk.py sweep flood cbtime grab      # private display :72
./wshell start && python3 trap.py               # private headless GNOME Shell
```
