# watching-the-mouse-and-keyboard — Windows kit

The Windows round of the brief: Tasks 2–5 and Q1–Q4, Q7. The Linux round is in `../linux/` (findings F1–F5). Use it as the model for the Windows findings file.

**Status: not yet run on Windows.** Written on Linux on 2026-11-21. `hook` passes `cargo check --target x86_64-pc-windows-msvc` and the Python passes `py_compile`. Nothing has run on Windows yet. Run `smoke` first and fix whatever breaks. Write each fix in `NOTES.md`.

## What is here

| File | What |
|---|---|
| `hook/` | Rust logger: `WH_MOUSE_LL` and `WH_KEYBOARD_LL` on one thread with a `GetMessage` loop. It logs key categories only. `--delay-ms D` makes the first left click after F9 slow. It has an optional watchdog (`probe` injects a tagged zero move; `poll` compares `GetCursorPos` with the events) and `--revive`. On exit it prints the `UnhookWindowsHookEx` result, which is a possible removal signal, and the callback timings |
| `run_wmk.py` | The stages, below |
| `target.py` | A grey window that receives the injected clicks and keys, and logs what *it* got |
| `winput.py` | QPC clock and `SendInput`. Every injected event carries a tag in `dwExtraInfo`, so sent and received events match one by one |

## Build

```powershell
cd hook
$env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'
cargo build --release
cd ..
pip install psutil   # only for the other kits; this one needs only the standard library
```
Windows Defender or Quick Heal may quarantine `hook.exe`, since it is a keylogger by design. If that happens, allow it for this folder only and write that down.

## Run, in this order (about 15 minutes)

| Stage | Needs you? | Time | What it answers |
|---|---|---|---|
| `python run_wmk.py machine` | no | 5 s | `LowLevelHooksTimeout` registry value, versions |
| `python run_wmk.py smoke` | leave the machine alone | 10 s | the hook sees 5/5 clicks and 5/5 keys, with the injected flag |
| `python run_wmk.py sweep` | leave alone | ~5 min | Q1, Q2: D = 100 ms to 5 s, 3 repetitions. "normal" = the 5 clicks during the stall; "later" = 5 clicks after it. **Later = 0 means Windows removed the hook** |
| `python run_wmk.py repeat` | leave alone | ~3 min | Is the hook removed on the first timeout or after several? |
| `python run_wmk.py flood` | leave alone | 1 min | 2,000 moves + 50 clicks during a stall below and above the limit |
| `python run_wmk.py cbtime` | leave alone | 1 min | Q7: callback median, p99, max (Rust release build, comparable with Linux F3) |
| `python run_wmk.py watchdog` | leave alone | 3 min | Q3, Task 4: time until each watchdog notices, events lost, whether re-installing brings the hook back |
| `python run_wmk.py elevated` | **yes, about 3 min** | | Q4, Task 5.1: you approve a UAC prompt, then type `qwertyuiop` and click 5 times in a normal Notepad and an admin Notepad. It shows whether `GetCursorPos` polling sees the pointer over the admin window while the hook sees nothing |

Results go to `out/<stage>.jsonl`, with raw hook output in `out/raw/`. Raw output has key categories only.

## Things to check while running

- **Does injected input count?** LL hooks see `SendInput` events with `LLMHF_INJECTED` set, and the timeout applies to them too. Still, confirm one sweep value by hand: run `hook.exe --delay-ms 2000`, press F9, click, click 5 more times, then click again 5 s later.
- `sendinput_blocked_ms` in the sweep shows whether `SendInput` itself waits while the hook is stalled.
- If `watchdog` mode `probe` never sees its own zero move, change `send_probe` to a 1-pixel move and back.
- Before `sweep`, read `LowLevelHooksTimeout`. If it is missing, Windows uses its built-in default. Name the measured threshold as the finding, not the registry value.

## Bringing results back

Copy `out/` to `../windows/data/`. Check it for the hostname and user name; there should be none, since only categories, coordinates and pids are logged. Write `../windows/findings-windows.md` like the Linux one: the timeout table, watchdog result, elevated result and callback duration, with labelled findings on spec points 1, 2 and 7.
