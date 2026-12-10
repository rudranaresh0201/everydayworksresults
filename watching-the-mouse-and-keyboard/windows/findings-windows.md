# Findings — watching-the-mouse-and-keyboard, Windows round

**Who:** Rudra, run by Claude Code with the person present for the hand tests (2026-12-10)
**Code:** `code/` here (built from `windows-kit/` of this repo, with the changes listed in `NOTES.md`).
**Status:** findings written, Windows only. macOS (Q5) and Linux are not part of this folder; the Linux round is in `../linux/`.

**What this round is.** The brief's Windows parts: a low-level hook logger (Task 2), the callback-delay sweep (Task 3, Q1, Q2), a watchdog (Task 4, Q3), the elevated-Notepad case (Task 5.1, Q4) and the callback's own duration (Q7). The logger is Rust (`WH_MOUSE_LL` and `WH_KEYBOARD_LL` on one thread with a `GetMessage` loop). The drivers are Python. Keys are logged by category only. Most input was injected with `SendInput` into a grey test window and tagged in `dwExtraInfo`, so every event sent could be matched with every event the hook saw. Two tests used the real mouse and keyboard (elevated, `hand`).

**What it is not.** Not on a `habit-test` account: the main account, with the person's own VS Code, Chrome and Edge open. No reboot cold start, no second machine, and Task 6 is Linux only.

---

## Machine

| Label | OS and exact version | CPU | RAM | Screen | Notes |
|---|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9974 | Intel Core Ultra 5 125H (HP Laptop 14-gr1xxx) | 7.5 GB | 1920×1080 at 150 % | On battery (status "discharging"). `LowLevelHooksTimeout` is **not present** in `HKCU\Control Panel\Desktop`, so Windows' built-in value applies. Python 3.11.9, rustc 1.99.1 (MSVC toolchain). Defender and Quick Heal installed; neither quarantined `hook.exe`. |

---

## Short answer

**The ~300 ms limit in the spec is not what Windows 11 does.** A stalled hook callback makes the system wait about **615 ms** and then carries on (F2). The hook is **not removed**: after 15 slow callbacks of 0.4, 1 and 2 s in a row it still worked, and every later click arrived (F1).

**What is lost is events that arrive during a long stall, and nothing says so.** Stalls up to 1,000 ms lost nothing. From 1,250 ms, the first click sent during the stall was never seen by the hook in 12 of 12 trials. At 5 s, 12 of 15 clicks sent during the stall were lost. The program being clicked still got every click (F3). A real mouse behaved the same (F4).

**The whole input stream freezes while the callback is stuck**, for everybody, up to about 0.6 to 0.9 s per event (F5).

**A watchdog that sends its own test event notices a stall, but only if the test event is a 1-pixel move.** A zero-length move produces no hook event at all. Polling `GetCursorPos` against the hook never fired, because the pointer freezes too (F6).

**Elevated windows are invisible to a normal-level hook, as the spec says,** and polling the pointer position does detect it: in the hand test it flagged 24 of 25 checks, 0.36 s after the hook's last event (F7).

**The callback is quick:** median 4.8 µs, p99 23 µs, maximum 271 µs over 2,901 callbacks (F8).

| # | Finding | Spec |
|---|---|---|
| F1 | Hook never removed: 15 slow callbacks of 0.4, 1 and 2 s in a row, every later click seen; `UnhookWindowsHookEx` succeeds afterwards | Contradicts point 1 |
| F2 | The stall ends for the system after about 615 ms (607 to 637 ms in every trial from D = 750 ms to 5 s) | Contradicts "~300 ms"; Number |
| F3 | Stalls ≤ 1,000 ms lose nothing; from 1,250 ms the first click during the stall is lost; 5 s loses 12 of 15. No signal | Spec silent (what the removal really is) |
| F4 | Same with a real mouse: a click 317 ms into a 2 s stall reached the program, not the hook | Confirms F3 on real input |
| F5 | `SendInput` waits while a hook is stuck, 120 ms for a 100 ms stall up to 615 ms and, for the next events, 0.9 s | Spec silent |
| F6 | A probe watchdog notices at its first tick (1.29 s after the slow click, 3 of 3); a zero move is never delivered; a pointer-poll watchdog fires 0 times in 3 | Contradicts the polling idea for stalls; Number |
| F7 | Elevated Notepad: the hook sees 0 of 10 real letters and no clicks after the first focusing click; polling sees the pointer over the window | Confirms points 2 and the polling idea |
| F8 | Callback 4.8 µs median, 23.2 µs p99, 271 µs max (2,901 callbacks) | Confirms the median; max is 27× "<0.01 ms" |
| F9 | The hook sees injected input and flags it (`LLMHF_INJECTED`); 5/5 clicks and 5/5 keys in the smoke test | Spec silent |
| F10 | F9, the brief's arm key, is a media key on this laptop and never reaches the hook | Brief silent |
| F11 | 2,000 moves + 50 clicks during a 250 ms stall: all received; during a 2 s stall 1,996 moves and 50 clicks | Number |

---

## The timeout table

Each trial: start the logger with `--delay-ms D`, press F9 (injected), click once (the slow click), then click 5 more times 100 ms apart ("sent during the stall", although `SendInput` itself waits, see F5), wait for the stall to end, click 5 more times ("later"). 3 repetitions per D. Data: `data/sweep.jsonl`, `data/raw/sweep-*`.

| D (ms) | Slow click seen | Sent during stall, seen by the hook | Later clicks seen | `SendInput` wait on the slow click, ms (median) |
|---|---|---|---|---|
| 100 | 3/3 | 15/15 | 15/15 | 119 |
| 200 | 3/3 | 15/15 | 15/15 | 217 |
| 250 | 3/3 | 15/15 | 15/15 | 254 |
| 300 | 3/3 | 15/15 | 15/15 | 303 |
| 350 | 3/3 | 15/15 | 15/15 | 352 |
| 400 | 3/3 | 15/15 | 15/15 | 402 |
| 500 | 3/3 | 15/15 | 15/15 | 502 |
| 750 | 3/3 | 15/15 | 15/15 | 615 |
| 1,000 | 3/3 | 15/15 | 15/15 | 615 |
| 1,250 | 3/3 | **12/15** | 15/15 | 630 |
| 1,500 | 3/3 | **12/15** | 15/15 | 623 |
| 1,750 | 3/3 | **12/15** | 15/15 | 610 |
| 2,000 | 3/3 | **12/15** | 15/15 | 616 |
| 5,000 | 3/3 | **3/15** | 15/15 | 619 |

The missing clicks were always the first one (1,250 to 2,000 ms) or the first four (5 s) of the five. No trial saw a special event, an error or a closed hook (`other_lines` empty in all 42). "Disturbed" (a real click or key during the trial) was 0 in all 42.

**Threshold:** there is no sharp "removal" threshold. Delivery to the hook starts failing between 1,000 and 1,250 ms of stall, and the system's own wait ends at about 615 ms.

---

## Findings

### F1 — The hook is never removed, even after repeated timeouts · **Contradicts** (spec point 1)

- **The claim:** if the callback takes longer than about 300 ms, Windows silently removes the hook; events just stop arriving.
- **Measured:** `repeat`: 15 slow clicks in a row with the callback stalled for 400 ms, 1,000 ms and 2,000 ms (2 repetitions each), spaced so each stall finished before the next click. All 15 clicks were seen in all 6 runs; the hook ran 18 to 20 slow callbacks. After the 5 s sweep trials, the 5 later clicks arrived in 15 of 15 trials. `UnhookWindowsHookEx` returned success for both hooks at the end of every trial (`unhook.mouse_ok` and `key_ok` true).
- **What it means:** on this build the "removed hook" in the spec's watchdog design does not happen. What happens is F3: some events skip the hook during a long stall. The watchdog's reinstall step had nothing to revive (F6).
- **Not tried:** a callback that never returns; a hook installed by a program with no message loop; other Windows builds. Windows 10 and older Windows 11 builds may differ.
- **Data:** `data/repeat.jsonl`, `data/sweep.jsonl`.

### F2 — The system waits about 615 ms for a stuck hook · **Contradicts** the "~300 ms" figure · **Number**

- **Measured:** the time the `SendInput` call that produced the slow click stayed blocked. For D up to 500 ms it equals D (119 ms for 100, 502 ms for 500). From D = 750 ms to 5 s it is 607 to 637 ms in every one of 21 trials, independent of D.
- **What it means:** 615 ms is the point at which Windows gives up waiting for the callback. It is about twice the spec's figure and the registry value `LowLevelHooksTimeout` was not even present. Callbacks of 300 to 500 ms had no effect at all.
- **Data:** `data/sweep.jsonl` (`sendinput_blocked_ms[0]`).

### F3 — Long stalls lose events for the hook only, and nothing says so · **Spec silent**

- **Measured:** the table above. The mechanism is visible in `data/raw/sweep-D5000-r0.hook.jsonl`: the first click during the stall waited 619 ms; each of the next four clicks waited 910 to 922 ms in `SendInput` and was then never delivered to the hook; the fifth, sent as the stall ended, reached the hook 303 ms later. The test window received all 11 clicks of every trial (`app_received_downs` 11), so the programs got everything; only the hook missed it.
- **What it means:** this is the silent hole the spec worries about, but it is not "the hook is removed": the hook comes back by itself when the callback returns. For a recorder that is a gap in the recording of up to the length of the stall, with no event, error or return value to notice it by (Q2: no signal of any kind).
- **Data:** `data/sweep.jsonl`, `data/raw/sweep-*.hook.jsonl`.

### F4 — A real mouse loses clicks the same way · **Confirms** F3 on real input

- **Measured (`hand`, D = 2,000 ms, armed with the letter Z because of F10):** the person pressed Z, clicked once (the slow click, callback 2,000.4 ms), then clicked quickly. The test window received 21 clicks and the hook 21, but they do not pair up one to one: the 317 ms click (inside the stall) has no hook event, and a click at 10,790 ms, 8.8 s after the stall ended, has none either (not explained). One more window click at 9,581 ms pairs with a hook click 301 ms earlier, so it is a timing offset, not a loss. The hook's last click (17,636 ms) is the press on the panel's Done button, outside the window.
- **What it means:** the loss is not an artefact of injected input. One person, one run.
- **Data:** `data/hand.jsonl`, `data/raw/hand.hook.jsonl`, `data/raw/hand.target.jsonl`.

### F5 — While the hook is stuck, input to the whole system waits · **Spec silent**

- **Measured:** `SendInput` blocked for the full stall up to 615 ms (F2), and for the following events about 0.9 s each (910 to 922 ms at 5 s). The person did not report anything about the pointer in the hand test; this is from the injected input only.
- **What it means:** a slow callback does not only cost the recording. Every program's input is held up, so a slow recorder makes the whole machine feel frozen, which is the very reason Windows has a limit. This also means the sweep cannot send clicks during a stall faster than the system lets it: the "sent during the stall" clicks are released one at a time.
- **Data:** `data/sweep.jsonl` (`sendinput_blocked_ms`).

### F6 — Watchdog: only a probe event notices; the polling idea fails for stalls · **Number** · **Contradicts** the polling idea (for stalls)

- **Measured (`watchdog`, D = 3,000 ms, tick 2 s, 3 repetitions per mode):**
  - *Probe:* every tick the watchdog injects a tagged event and waits 500 ms for it to arrive. It noticed the stall at the first tick, **1,294 to 1,296 ms after the slow click** (3 of 3). 1 of about 86 clicks sent was lost per run. When the stall ended the revive step unhooked and re-hooked on the hook thread (`reinstalled`), and the next probes were seen. During the stall the probe also fires "lost" because the hook thread is asleep, so it cannot tell a stall from a removal.
  - *Poll* (compare `GetCursorPos` movement with hook events): fired **0 times** in 48 ticks. The pointer does not move during a stall either (F5), so there is nothing to compare.
  - *First probe design failed:* a zero-length move (`dx = dy = 0`) is never delivered to the hook, so the watchdog saw "lost" at every tick and reinstalled the hook 8 times in 20 s while the hook was fine. A 1-pixel move and back worked. That run is kept in `data/invalid-rows/zero-move-probe/`.
- **What it means:** the spec's 2 s watchdog does work as a stall detector if it injects a visible event, and the cost is a 1-pixel pointer jitter every 2 s. It cannot separate "stalled" from "removed", and on this build there is no removal to revive (F1).
- **Data:** `data/watchdog.jsonl`, `data/raw/watchdog-*.hook.jsonl`.

### F7 — Elevated windows are invisible to a normal-level hook, and polling the pointer sees the gap · **Confirms** (point 2)

- **Measured:** a normal Notepad and an administrator Notepad (one UAC prompt), each with the hook running as a normal user and a 200 ms `GetCursorPos`/`WindowFromPoint` poller.
  - *Normal Notepad, real input:* the hook saw 12 clicks and 55 letter keys; Notepad's text grew by 52 characters.
  - *Admin Notepad, real input:* the hook saw the one click that focused the window (and moves before it) and then **nothing**: 0 letters (the person typed about 55 characters; Notepad's text grew by 55), no clicks, no moves, for the 23 seconds the pointer was over the window, until the person clicked the panel's Done button outside it.
  - *Injected, normal-level process into admin Notepad:* 20 moves, 15 button events and 20 key events were accepted by `SendInput`; the hook saw none of them and Notepad's text did not change (blocked by Windows).
  - *Injected, elevated process into admin Notepad:* accepted; the text grew by 10 letters; the normal-level hook saw 0 of the 20 moves, 5 clicks and 10 keys.
  - *Detector:* over the 23 s silent stretch the poller logged 25 position changes, 24 of them over the Notepad's process. In 24 of 25 the position had changed while the hook had been quiet for 400 ms. The first such check came 0.36 s after the hook's last event. (The kit's own "poll detector fires" flag was false in the hand test because it also required zero hook moves in the whole stage, and the hook saw moves before the window took focus. The check above was done afterwards on the raw log.)
- **What it means:** the hook goes blind as soon as an elevated window is in front, for real and for injected input alike. A "hook quiet while the pointer moves over a window that belongs to another process" rule would have flagged it within half a second.
- **Not tried:** a UAC secure-desktop prompt; the hook running elevated; other elevated programs.
- **Odd:** the administrator Notepad's text length read 70 before anything was typed into it (a fresh normal Notepad read 0). The cause is not known; differences were used.
- **Data:** `data/elevated.jsonl`, `data/elevated-normal-half.jsonl`, `data/raw/elevated-*.hook.jsonl`.

### F8 — The callback takes 4.8 µs at the median, 271 µs at most · **Confirms** (median) · **Number**

- **Measured:** 1,000 injected key presses and 300 clicks, 2,901 callbacks (down and up). Time from entering the callback to after the hand-off to the writer thread, in QPC ticks (10 MHz): median 4.8 µs, p99 23.2 µs, max 271.3 µs. Release build.
- **What it means:** the median and p99 are far below 0.01 ms. The maximum is 27 times that, and still 2,000 times below the 615 ms limit. Linux F3 measured 8.5 µs median.
- **Data:** `data/cbtime.jsonl`.

### F9 — The hook sees injected input and flags it · **Spec silent**

- **Measured (`smoke`):** 5 of 5 tagged clicks and 5 of 5 tagged letter keys arrived, all with the injected flag set (`LLMHF_INJECTED`, `LLKHF_INJECTED`). The key category came out as "letter" for the injected keys.
- **What it means:** a recorder can tell the person's real input from another program's. The 15-minute timing runs relied on this to count only real events as "disturbed".
- **Data:** `data/smoke.jsonl`.

### F10 — F9 never reaches the hook on this laptop · **Spec silent**

- **Measured:** in the first hand test the person pressed F9 repeatedly and the hook logged no function key. The arm key was changed to Z (`--arm-vk 0x5A`) and the test then worked. HP laptops often make the top row media keys unless Fn is held.
- **What it means:** the brief's "press F9" trigger is not usable on every keyboard; the injected F9 in the sweeps was seen.
- **Data:** `data/invalid-rows/hand-f9-not-seen.jsonl`.

### F11 — A stall during a flood of moves · **Number**

- **Measured (`flood`):** 2,000 relative moves and 50 clicks injected during a stall. 250 ms stall: 2,000 of 2,000 moves and 50 of 50 clicks seen (2 repetitions). 2,000 ms stall: 1,996 of 2,000 moves and 50 of 50 clicks seen (2 repetitions, the same count both times).
- **What it means:** a stall at the 2 s mark costs a few moves but not the clicks in this flood. Which 4 moves went was not looked at.
- **Data:** `data/flood.jsonl`.

---

## Numbers

| What | Setting | n | Value |
|---|---|---|---|
| System wait for a stuck hook | `SendInput` blocked, D = 750 ms to 5 s | 21 | 607 to 637 ms |
| Loss starts | stall length | 42 trials | between 1,000 and 1,250 ms |
| Callback duration | key presses and clicks | 2,901 | median 4.8 µs, p99 23.2 µs, max 271.3 µs |
| Probe watchdog, time to notice | D = 3 s, tick 2 s | 3 | 1,294, 1,296, 1,296 ms after the slow click |
| Poll detector over an elevated window | 200 ms polls | 25 | 24 flagged, first 0.36 s after the hook's last event |

## Things that did not work

- The brief's F9 trigger (F10).
- A zero-length probe move (F6).
- Several runs were stopped by my own safety guard (a click or key that would have landed on the person's VS Code was refused), or by leftover test windows; they are in `data/invalid-rows/` and described in `NOTES.md`. None of their rows are used above.

## Surprises and open questions

- Windows does not remove the hook, yet the brief and the spec are written around removal. Is that also true on Windows 10 and on older Windows 11 builds?
- What does the 910 to 922 ms per-event wait during a stall come from? A second timeout, or the first wait repeated?
- Which 4 of 2,000 moves are lost in the 2 s flood?
- The admin Notepad starting with 70 characters of text.

## How to re-run this

```
cd code
set RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
cargo build --release --manifest-path hook\Cargo.toml
python run_wmk.py machine
python run_wmk.py smoke
python run_wmk.py sweep        # SWEEP_D=1250,1500,1750 python run_wmk.py sweep  for single values
python run_wmk.py repeat
python run_wmk.py flood
python run_wmk.py cbtime
python run_wmk.py watchdog
python run_wmk.py elevated     # needs the person: one UAC prompt, typing and clicking
python run_wmk.py hand         # needs the person: real mouse
```
