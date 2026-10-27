# photographing-one-window — Windows working notes

Windows run 2026-10-27, unattended, on the user's main account (switching to `habit-test` needs a person). Plugged in.

## Privacy

- Only windows the runner started itself were photographed:
  - Notepad with `BANANA 42` (a temp file);
  - Chrome and VS Code with new, empty profiles;
  - Calculator;
  - a red Tk window used as the cover.
- The `screen` method copies whatever is on screen in the target's rectangle. In the covered situations that is our own red window or Chrome's bar chart.
- Every picture kept in `data/` was looked at before it was committed.

## The capture tool (`code/capture/`, Rust, `windows` 0.62)

- **Methods:**
  - `wgc`: Windows.Graphics.Capture, the spec's way. `IGraphicsCaptureItemInterop::CreateForWindow`, then a free-threaded frame pool and a session, and the first frame is copied into a CPU texture. One session per shot.
  - `print`: `PrintWindow(hwnd, 0)`.
  - `printfull`: `PrintWindow(hwnd, PW_RENDERFULLCONTENT)`.
  - `screen`: `BitBlt` from the screen over the window's visible rectangle (`DWMWA_EXTENDED_FRAME_BOUNDS`). This is the Windows twin of Linux's plain `XGetImage`.
- **Timing:** "start capture" to "pixels in memory", PNG saving not counted.
  - The D3D11 device is created once per process, before the clock, and reported separately (`device_ms`).
  - Shot 0 of a process is "cold", the rest are "warm".
  - One-shot timeout: 2,000 ms (`CAPTURE_ONESHOT_TIMEOUT_MS`).
- **Sustained capture (`stream`):** one session for 30 s. Every 500 ms, all frames that arrived are drained and the newest is kept.
  - "fresh" = at least one new frame since the last tick.
  - "unchanged" = no new frame. Windows Graphics Capture's way of saying nothing changed.
- **Yellow border:** the default (`IsBorderRequired` not touched). A whole-screen `BitBlt` taken while a stream ran shows whether the border is on screen. The captured frames show whether it is in the picture.
- **Virtual desktop:** Win+Ctrl+D (a new desktop, switched to) puts the target on "another desktop". Win+Ctrl+F4 closes it again. DWM reports the target as cloaked while it is away.
- **The cover for (b):** a red Tk window over the right half of Notepad. For (c), a maximised Chrome app window showing the bar chart, the same as Linux.
- **Screen:** 1920×1080 at 150%. No 4K screen is attached, so the 4K row from Linux has no Windows twin.
- **Pictures in `data/` are redacted:**
  - Notepad's first tab (the user's own restored tab, title and icon) is blacked out in every Notepad picture.
  - The screen copy of situation (e) is not committed, because it shows the user's real desktop.
  - The whole-screen border picture is committed only as a crop of the Notepad window.
  - σ and dHash in `analysis.md` were computed on the original pictures, before redaction.
