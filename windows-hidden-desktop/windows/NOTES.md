# windows-hidden-desktop, Windows round — working notes

Run 2026-10-30, unattended, on the user's main account: switching to `habit-test` needs a person. On battery throughout. Work directory: `C:\Users\Rudra\exp-win\whd`.

## Protecting the user's session

- **Their apps are never killed.** `whdlib.PROTECTED` is every process alive when a stage starts, and `kill_new` refuses them. Explorer's process was the same at the end.
- **Fresh profiles** under `profiles/`, for Chrome, VS Code and LibreOffice.
- **Notepad's session:** `LocalState\TabState` and `WindowState` are renamed aside for a stage, so Notepad starts empty and cannot restore or write over the user's tabs, then renamed back. The hashes of those files were compared after the run: identical.
- **Clipboard:** saved in memory, restored, never logged. Test tokens carry the formats that keep them out of Win+V history and cloud sync.
- **Keystrokes:** letters only, never Enter. `SendInput` runs only after a 20 s idle wait, with our catcher window verified as foreground before each send and the input desktop verified as `Default`. A real key press stops the stage. It saw 0.
- **Logs:** the watcher records process image, window class and rectangle, never a title. The hook counts real keys and never records them. UIA tools print counts and control types.
- **Pictures:** only of windows we started. Desktop Duplication's result is never saved, and `deskdc` from the user's desktop is deleted. The Explorer picture has its navigation pane blacked out, since it lists the user's folders. Every picture here was looked at.

## What the user will have seen

Calculator opening and closing about 25 times (launch, probe, capture, routes, leak check), and a few small windows of ours (Chrome, test windows, Notepad with `note.txt`, the catcher). All were closed.

## Tools, and where each clock is

- `hdcap/`: the `photographing-one-window` capture tool plus `--attach`, `--timeout-ms` (default 8,000), and the methods `windc`, `clientdc`, `deskdc`, `wmprint`, and commands `dxgidup`, `dwmthumb`, `info`. Clock: "start capture" to "pixels in memory", PNG saving excluded. `notes` records each WGC stage reached.
- `testwin/`: a window with known colours, a moving bar, and a log of every message it receives with live key state. `--mode flip` draws through a flip-model swap chain and logs `Present` results.
- `whdlib.run_tool`: runs a tool from a context. **`default`** a process on the user's desktop, not attached. **`thread`** a process on the user's desktop with a new thread attached, the spec's way. **`proc`** a process started on the hidden desktop with `lpDesktop`.
- `uia_tool.py`: UIA, clocks around the pattern call and whole-tree walk. It attaches before COM starts.
- `input_tool.py`, `catcher.py`, `leakwatch.py`, `cdp.py` (standard-library CDP client).
- `run_windows.py`: one function per stage, one JSON line per trial. Launch clock: `CreateProcessW` to the window being listed, polled every 20 ms.

## Order things were added, and why

1. `smoke.py`: own test windows only. WGC refused, `printfull` real. Stage notes were added to find out why.
2. `launch`, `capture`, then `chrome`. VS Code failed everywhere: `dbg_code.py` found the pending update (F16), and `vscode-copy/` replaced it.
3. `probe`, `uia`, `uiactl`, `post`, `clip`, `winsta`, `audio`, `handoff`, `sendinput`.
4. `followup`, because of what those showed: `more_chrome`, `key_variants`, `lo_paint`, `press_time`, `calc_routes`. Also `leakcheck`, for per-launch evidence, `autofocus` once 2 s turned up everywhere, and `winsta2.py`, since the first `winsta` looked from outside.
5. `vscode_timeline.py`: the first dark picture had been overwritten by a later stage, and the claim needed real evidence.

## Superseded, not used in findings

- `winsta.jsonl`: `capture` and `app` rows. See `winsta2.jsonl`.
- `post.jsonl`: LibreOffice `match` rows: the read-back cannot see the text (F10). "KEYDOWN+CHAR+KEYUP" rows are explained by `key-variants.jsonl`.
- `uia.jsonl`: `explorer-separate` press ("Home" does not exist). See `press-time.jsonl`.
- `autofocus.jsonl`: Chrome press rows after the first, since the button renames itself.
- In `capture.jsonl` the printed `verdict` is of the first picture of each three.

## Not done

See "What was not tested" in the findings. Locked screen first.
