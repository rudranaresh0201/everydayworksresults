# Findings — photographing-one-window (Windows)

**Who:** Rudra (run unattended by Claude Code, 2026-10-27)
**Code:** `code/` here.
- **Capture tool:** `code/capture/` (Rust, `windows` 0.62), sha256 prefix `264ec1a910a34849`. Four methods side by side:
  - `wgc`: the spec's way. Windows.Graphics.Capture: `IGraphicsCaptureItemInterop::CreateForWindow`, a frame pool and a session, first frame to a CPU texture.
  - `screen`: `BitBlt` from the screen over the window's rectangle. The Windows twin of Linux's plain `XGetImage`.
  - `printfull`: `PrintWindow(PW_RENDERFULLCONTENT)`.
  - `print`: `PrintWindow(0)`.
- **Runner:** `code/run_windows.py`; it only arranges windows. **Tables:** `code/analyze.py`, with the σ and dHash definitions identical to Linux's.

**Status:** Windows written. Linux: `../linux/findings.md`. macOS not measured.

---

## Machine

| Label | OS and exact version | CPU | RAM | Screen | Notes |
|---|---|---|---|---|---|
| A-win | Windows 11 25H2, build 26200.9711 | Intel Core Ultra 5 125H, 18 threads | 8 GB | 1920×1080, 150% (physical pixels throughout) | Plugged in, Balanced. Notepad (Win11), Chrome 156 and VS Code 1.143.1 with fresh profiles, Calculator. **Main account**: only windows the runner started were photographed, and every kept picture was looked at (`NOTES.md`). No 4K screen. |

---

## Short answer

- **Covered windows: WGC is right, a screen copy is silently wrong** (as on Linux, as the spec says).
  - Half-covered and fully covered Notepad: WGC 10/10 correct.
  - The screen copy "succeeds" 10/10 and returns the cover: the red window, or Chrome's bar chart.
- **A window on another virtual desktop is captured correctly by WGC** (10/10). Linux could not capture it at all (`BadMatch`).
- **A minimised window gives WGC no frame at all**: 10/10 one-shot captures timed out at 2,000 ms. The spec says nothing about Windows here.
- **`PrintWindow(0)` is black** for Notepad, Chrome and VS Code (spec point 7 confirmed, and wider: Notepad too).
  - **`PrintWindow(PW_RENDERFULLCONTENT)` was correct for all three**, even covered or on another desktop.
- **"Unchanged" is not the truth for a hidden Chromium window.**
  - A running stopwatch delivered **no new frame for 25 s on another desktop**, for 28.5 s fully covered, and for the whole time minimised.
  - WGC's "nothing changed" was wrong about the page each time: Chromium stops painting when it is hidden. Visible, it gave a new frame on every tick, 60/60.
- **WGC one-shot capture is slow: 50–83 ms**, not 5–20 ms.
  - A new session per shot waits for the next DWM frame.
  - Inside a running stream, reading a delivered frame takes 3.4 ms.
- **The yellow border is on the screen and not in the picture** (spec point 8 confirmed): 8,834 yellow pixels on screen, 0 in any captured frame.
- **The blank-frame test behaves differently on Windows, because WGC pictures include the window frame.**
  - A blank white page scores σ 10.5 and a blank black page σ 45: both "pass".
  - Without the title bar, the dark page with one dim line is σ 0.45 ("degenerate"), the same false fail as on Linux.
- **dHash "< 4 bits = duplicate" calls real changes duplicates** (as on Linux): typing one letter, 10/10 at 100% zoom and 8/10 at 500%; the running stopwatch, 58/59.

---

## Prediction vs reality (tasks 1 and 3)

| Situation | Spec predicts (Windows) | WGC measured | Screen copy (the forbidden way) | `PrintWindow(PW_RENDERFULLCONTENT)` | Linux (Composite) |
|---|---|---|---|---|---|
| (a) visible | captured | 10/10 correct, 63–65 ms | 10/10 correct | 10/10 correct | 10/10 correct |
| (b) half-covered | captured (DWM keeps the surface) | **10/10 correct** | 10/10 "ok", **0/10 correct**: half red | 10/10 correct | 10/10 correct |
| (c) fully covered | captured | **10/10 correct** | 0/10 correct: Chrome's bar chart | 10/10 correct | 10/10 correct |
| (d) minimised | **silent** | **0/10: no frame within 2,000 ms** | a 223×32 strip (the minimised caption) | a 237×39 strip | 0/10 (`BadMatch`) |
| (e) another virtual desktop | **silent** | **10/10 correct** (window cloaked by DWM) | 0/10 correct: the other desktop's pixels | 10/10 correct | 0/10 (`BadMatch`) |
| after restoring | — | 3/3 correct | 3/3 correct | 3/3 correct | 3/3 correct |

"Correct" = mean grey difference below 8/255 against the visible WGC picture, after aligning PrintWindow's 7 px resize border (definition in `analyze.py`); every saved picture was also looked at. Pictures: `data/situations/`.

---

## Findings

### F1 — Covered: WGC correct, the screen copy silently wrong · **Confirms** (spec point 7)

- **What we measured:** Notepad with `BANANA 42` at 500%, 886×593 px.
  - Half-covered by a red window, and fully covered by a maximised Chrome showing the bar chart.
  - WGC returned Notepad's own pixels 10/10 in both cases (mean grey difference 1.9).
  - The screen copy returned the cover 10/10, with no error (difference 81 and 47).
  - The same for Chrome and VS Code fully covered: WGC 3/3 correct.
- **What should change in the spec:** nothing.

### F2 — Minimised: WGC delivers no frame at all · **Spec silent** (Windows)

- **The spec says:** for Windows, nothing about minimised windows (only macOS: "A minimised window has no surface").
- **What we measured:** `CreateForWindow` and `StartCapture` succeed, but **no frame arrives**: 10/10 timeouts at the 2,000 ms `CAPTURE_ONESHOT_TIMEOUT_MS`.
  - A running stream simply stops delivering frames while the window is minimised (F5).
  - `PrintWindow` and the screen copy return a strip the size of the minimised caption (237×39, 223×32), not the window.
- **What should change in the spec:**
  - Say that a minimised window on Windows yields **no frame**. A one-shot capture costs the full 2 s timeout to find that out.
  - Check `IsIconic` first and return `unavailable`, or restore the window first, as the spec already does on macOS.

### F3 — Another virtual desktop: WGC captures the window correctly · **Spec silent**, and better than Linux

- **What we measured:** Win+Ctrl+D (a new desktop, switched to), then Notepad captured from the other desktop.
  - DWM reported it cloaked (`DWMWA_CLOAKED` = 2).
  - WGC 10/10 correct. `PrintWindow(PW_RENDERFULLCONTENT)` 10/10 correct. The screen copy 0/10 (it shows the empty new desktop).
  - But F5: a window on another desktop that *changes* may not deliver new frames.
- **What should change in the spec:** say that on Windows an off-desktop window can be captured with WGC, but its frames can be stale (F5).

### F4 — `PrintWindow(0)` is black for Chromium, Electron and Notepad; the full-content flag fixes all three · **Confirms**, with a twist (spec point 7, Q5)

| Window | `PrintWindow(0)` | `PrintWindow(PW_RENDERFULLCONTENT)` |
|---|---|---|
| Notepad (Win11, WinUI) | **black** (grey difference 62.5) | correct (2.0–4.7) |
| Chrome 156 | **black** (249) | correct (1.3–1.5) |
| VS Code 1.143.1 | **black** (33) | correct (1.7–2.3) |

- The spec forbids `PrintWindow` because it "gives black frames for Chromium, Electron and many modern apps". That is right for flag 0, and even Notepad is black.
- With `PW_RENDERFULLCONTENT` it was correct here for all three, covered and on another desktop, and faster than WGC one-shots (11–22 ms; F6).
- **What should change in the spec:** say which flag the rule is about. `PW_RENDERFULLCONTENT` is a possible fallback for minimised-adjacent cases, but it was not tested on GPU-heavy apps or protected content.

### F5 — "No new frame" is not "nothing changed" for a hidden Chromium window · **Contradicts** (spec point 8, Q4)

- **The spec says:** on Windows, "no new frame within the interval means unchanged".
- **What we measured:** sustained capture at 2 frames/s for 30 s; F = a new frame since the last tick, · = none ("unchanged").

  | Stream | New frames | "Unchanged" ticks | Is the content really changing? |
  |---|---|---|---|
  | untouched Notepad | 10/60 (the caret blinks for the first ~4 s, then stops) | 50 | no: **correct** |
  | stopwatch, visible | **60/60** | 0 | yes: correct |
  | stopwatch, fully covered | 2/60 (only before the cover) | **58** | **yes: wrong** |
  | stopwatch, on another desktop (switched at ~3 s, back at 30 s) | 14/64 (before and after) | **50** | **yes: wrong** |
  | stopwatch, minimised at 2 s, restored at 26 s | 13/60 (before and after) | **47** | yes: wrong |

  Frame by frame (other desktop): `F F F F F F` then 50 × `·` while away, then `F F F F F F F F` after coming back.

  - Chromium stops painting a window it considers occluded, cloaked or minimised. DWM then has nothing new, and WGC sends nothing.
  - The pixels really did not change. The page did: the stopwatch ran on.
  - This is exactly the case the spec worries about ("falsely report unchanged for a window … that is changing").
- **How:** `capture stream`, one session per stream, the newest frame kept at each 500 ms tick. Log: `data/stream/*.jsonl`. A first run of three of these streams was spoiled by our own tool and redone ("Things that did not work").
- **What should change in the spec:** on Windows, "no new frame" is only trustworthy for a **visible** window. For a covered, cloaked or minimised window, mark the frame `degraded` (stale).
  - Check `DWMWA_CLOAKED`, `IsIconic` and occlusion before trusting "unchanged".
  - Not tested: a native (non-Chromium) app that keeps painting while hidden.

### F6 — Capture speed: one-shot WGC is 50–83 ms; a stream frame costs 3–4 ms · **Contradicts** (spec point 1)

| Window | Method | Size | Cold median (n=10) | Warm median (n=50) | Warm p10–p90 |
|---|---|---|---|---|---|
| Notepad | **WGC one-shot** | 886×593 | 78.3 | **83.4** | 81.9–99.0 |
| Notepad | screen copy | 886×593 | 22.2 | 16.6 | 16.0–17.4 |
| Notepad | PrintWindow full | 900×600 | 10.7 | 16.6 | 15.8–17.6 |
| Chrome maximised | **WGC one-shot** | 1920×1008 | 64.1 | **50.1** | 49.1–66.1 |
| Chrome maximised | screen copy | 1920×1008 | 26.7 | 33.1 | 31.5–34.8 |
| Chrome maximised | PrintWindow full | 1942×1030 | 28.1 | 33.0 | 31.3–35.1 |
| Stopwatch (stream) | WGC, frame already delivered | 1182×591 | — | **3.4** (n=60) | max 5.0 |

- Creating the D3D11 device is extra, once per process: 35–70 ms. It is reported separately, as Linux reported the X connection.
- A one-shot WGC capture is dominated by **waiting for DWM's next frame for that window**. That is why it is not faster warm and not faster for a smaller window.
- Inside a running session, a delivered frame costs 3.4 ms to copy out.
- The 2,000 ms timeout was approached only by minimised windows (F2).
- **What should change in the spec:** "5–20 ms" holds for reading a frame from a running WGC session, not for a one-shot. Budget ~50–100 ms for a one-shot, or keep a session open per watched window.

### F7 — The blank-frame test: the window frame makes blank pages "pass" · **Contradicts** (spec point 10)

- **What we measured:** 81 pictures. The full sorted list, with σ on the whole picture and without the title bar, is in `data/analysis.md`.

  | Image | σ, whole picture (spec verdict) | σ without the title bar (verdict) | Linux σ |
  |---|---|---|---|
  | synthetic black / white / #1e1e1e | 0.00 (degenerate ✓) | 0.00 (degenerate ✓) | 0.00 |
  | **blank white page** (Chrome app window) | **10.48 (pass ✗)** | 2.77 (pass ✗) | 0.00 |
  | **blank black page** | **45.38 (pass ✗)** | 0.61 (suspicious) | 0.00 |
  | **dark page, one dim line of text** | 39.06 (pass) | **0.45 (degenerate ✗)** | 0.31 |
  | white page, one thin grey line | 10.38 (pass) | 2.78 (pass) | 0.33 |
  | sparse line chart | 15.72 | 11.96 | 0.93 |
  | Notepad, empty document | 16.12 | 9.57 | 6.68 (editor) |
  | VS Code dark, nothing open | 15.67 | 16.11 | 108 |
  | Calculator | 21.40 | 20.52 | — |

  - WGC pictures include the title bar and the 1 px border. On a blank page, that frame alone lifts σ far above 2.0.
  - So no real blank window can fail the test on Windows. Only a synthetic or fully undrawn picture can.
  - Measured on the content only, Windows shows Linux's problem: a real dark, sparse page is "degenerate".
- **Launch ladders** (every 50 ms from the moment the window exists, 5 launches each of Calculator, Notepad and Chrome): **no black or empty first frame on Windows.**
  - The first frame already had σ 23 (Calculator), 15–17 (Notepad) and 6 (Chrome, white page plus frame).
  - DWM does not show a window before its first paint. Linux's GTK4 apps were black for 1–2 frames.
- **What should change in the spec:**
  - Compute σ on the **client area** (or the area the capture is about), not the whole window. Otherwise on Windows the degenerate test never fires.
  - The hard-fail line needs the same fix as on Linux: σ = 0 exactly, or a full-resolution "no pixel off the mode" rule. 0.5 fails real dark content.

### F8 — dHash "< 4 bits" calls real changes duplicates · **Contradicts** (spec point 10), same as Linux

| Pair | n | Median | Min–max | Called duplicate (< 4) |
|---|---|---|---|---|
| one letter typed, Notepad 100% zoom | 10 | 0 | 0–2 | **10/10** |
| one letter typed, Notepad 500% zoom | 10 | 1.5 | 0–7 | **8/10** |
| running stopwatch, consecutive frames 0.5 s apart | 59 | 0 | 0–6 | **58/59** |
| untouched Notepad (caret blink) | 9 | 1 | 1–1 | 9/9 ✓ |

- The stopwatch's consecutive frames differed in 3,000–28,000 pixels each (`analysis.md`), yet dHash saw 0–6 bits.
- **What should change in the spec:** as on Linux: a whole-window 64-bit dHash only sees large changes.

### F9 — The yellow border: on screen, never in the picture · **Confirms** (spec point 8)

- **What we measured:** a whole-screen `BitBlt` taken while a WGC session captured Notepad (`IsBorderRequired` left at its default).
  - **8,834** yellow border pixels around Notepad on screen.
  - **0** yellow pixels in any of the stream's frames.
  - The committed picture `data/stream/border-on-screen-crop.png` is cropped to the Notepad window. The rest of the screen was the user's own desktop.
- **What should change in the spec:** nothing. Note that the border is visible to the user for as long as a session is open, so a long-lived session (F6) shows a permanent yellow frame unless the border is turned off (not tested here).

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| WGC one-shot, Notepad 886×593, cold | A-win | 10 | 78.3 | — | — | 73.4 | 108.0 | ms |
| WGC one-shot, Notepad, warm | A-win | 50 | 83.4 | 81.9 | 99.0 | — | 101.0 | ms |
| WGC one-shot, Chrome 1920×1008, cold | A-win | 10 | 64.1 | — | — | 59.7 | 77.9 | ms |
| WGC one-shot, Chrome 1920×1008, warm | A-win | 50 | 50.1 | 49.1 | 66.1 | — | 67.4 | ms |
| WGC stream, read a delivered frame (1182×591) | A-win | 60 | 3.4 | — | 4.2 | — | 5.0 | ms |
| Screen copy, Notepad, warm | A-win | 50 | 16.6 | 16.0 | 17.4 | — | 17.8 | ms |
| PrintWindow full, Notepad, warm | A-win | 50 | 16.6 | 15.8 | 17.6 | — | 19.4 | ms |
| WGC one-shot on a minimised window | A-win | 10 | timeout | — | — | 2,000 | 2,000 | ms |

---

## Things that did not work

- **A first run of three streams (covered, other desktop, minimised) was spoiled by our runner.**
  - While it arranged windows it did not read the capture tool's output pipe.
  - After ~20 lines (~10 s) the 4 KB pipe was full, the tool blocked on writing, and ticks stopped for 15–19 s.
  - Fixed (the output is drained in a thread) and the three streams were redone. Only the redone ones are in `data/`.
- **The first speed table could not compare PrintWindow pictures:** they include the 7 px invisible resize border. The analysis now aligns them.
- **The Chrome target in the situations run was partly off-screen** (a 900×600 DIP window at x=1000 is 1350 px wide at 150%). Its screen-copy rows are not meaningful and are not used; its WGC and PrintWindow rows are.
- **No 4K screen**, so Linux's 4K row has no twin.

## Surprises and open questions

- WGC one-shot latency (50–83 ms) is set by DWM's frame for the window, not by its size. Does a window that is animating come back faster?
- Does a non-Chromium app that keeps painting (a video player, a clock) deliver frames while covered or on another desktop? F5 is about Chromium.
- `IsBorderRequired = false` for an unpackaged app was not tried.

## How to re-run this

```
cd code/capture && cargo build --release          (MSVC toolchain)
cd .. && python -I run_windows.py OUT all          (situations, speed, stream, corpus; ~10 min, uses the screen)
python -I run_windows.py OUT stream 2b,3,4         (one or more streams again)
python -I -X utf8 analyze.py OUT > analysis.md
```
