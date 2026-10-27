# Findings — photographing-one-window

**Who:** Rudra
**Code:** branch `exp/photographing-one-window` (never merged; kept locally).
- **Capture tool:** `code/capture/` (Rust, `x11rb` 0.14 with the `composite` feature, nothing else). Two methods side by side:
  - `composite`, the spec's way: `CompositeRedirectWindow` on the top-level, `CompositeNameWindowPixmap`, then `GetImage` on that pixmap.
  - `screen`, the forbidden way: `GetImage` on the root window over the window's rectangle.
- **Runner:** `code/run_linux.py`. It arranges windows with `xdotool` and never times anything itself.
- **Tables:** `code/analyze.py`. The σ and dHash definitions are in its docstring.
- **Private display:** `code/xs`.
- **Measured binary:** `capture` sha256 prefix `1417d08cf86eb0d0`.

**Status:** Linux written. Windows and macOS not measured yet.

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-38 | X11: a private `Xvfb :N -screen 0 1920x1080x24 -dpi 96 +extension Composite` with Openbox 3.6.1, no compositing manager | Intel Core Ultra 5 125H, 18 threads | 6,928 MB usable (8 GB) | 1920×1080, 96 dpi, 100% | Plugged in, balanced. Xvfb 21.1.22, GTK 4.22.4, gnome-text-editor 50.1, Chrome 156.0.8078.47. |
| A-lx-xvfb-4k | same | same, but 3840×2160 | same | same | 3840×2160 | Only for the big-window speed row. |
| win, mac | — | — | — | — | — | not measured yet |

**Why Xvfb and not the desktop.** This is the display the spec itself uses for Linux runs (`replay-engine.md`, "Linux — the `Xvfb` display, with Composite redirection"). It also let the whole run go unattended without touching the desktop in use.
- The private display had its own D-Bus session, HOME and browser profiles.
- The machine's own session is GNOME on Wayland, where none of these X11 calls can read other apps' windows (brief, "Traps and tips").

---

## Short answer

- **The spec's Linux claims hold exactly.**
  - With Composite, a half-covered or fully covered window is captured correctly, 10 of 10 each.
  - Plain `XGetImage` on the screen returns the covering window's pixels: a red xterm, or Chrome's page. It reports no error and "succeeds" 10 of 10.
- **Minimised and other-desktop windows cannot be captured on Linux, and the spec does not say so.**
  - `CompositeNameWindowPixmap` fails with `BadMatch` (10 of 10 each).
  - Plain `XGetImage` silently returns black.
  - A pixmap named *before* the window was hidden still reads back without error, but frozen at the moment of hiding (stopwatch test, 3 of 3).
- **Capture is fast.** Warm median: 1.6 ms for a 900×600 window and 8.0 ms for a maximised 1920×1080 window. At 3840×2160 it is 40 ms, above the spec's "5–20 ms".
- **The blank-frame test fails real content.** A white page with one thin grey line (σ 0.33) and a dark page with one dim line of text (σ 0.31) are judged **degenerate**, the one verdict that fails outright. A sparse line chart is only "suspicious" (σ 0.93).
  - Every truly blank image had exactly 0 pixels off its main colour at full resolution.
  - The sparsest real one had 648.
- **dHash "< 4 bits = duplicate" calls real changes duplicates.**
  - Typing one letter in an 11-pt document: distance 0–2, so 10 of 10 pairs would be flagged as "the same picture".
  - A running stopwatch 0.5 s apart: 58 of 59 pairs under 4.
- **Freshly opened GTK4 windows are pure black for their first frame or two** (σ 0). The degenerate test does catch that correctly.

---

## Findings

### F1 — Covered windows: Composite is right, plain XGetImage is silently wrong · **Confirms**

- **The spec says:** `replay-engine.md`, "Linux — the `Xvfb` display, with Composite redirection":
  - "`XGetImage` against an obscured window returns whatever is physically in front of it — the neighbouring window's pixels — silently, with no error."
  - "Redirection gives each top-level window its own off-screen pixmap, so its contents are complete whether or not anything overlaps it."
- **What we measured:** the editor shows `BANANA 42` in 72-pt type at 900×600. Correct = the same pixels as the visible capture.

  | Situation | composite | screen (plain `XGetImage`) |
  |---|---|---|
  | (a) visible | 10/10 correct | 10/10 correct |
  | (b) half-covered by a red xterm | **10/10 correct** | 10/10 "succeeded", **0/10 correct**: the right part is red |
  | (c) fully covered by a maximised Chrome | **10/10 correct** | 10/10 "succeeded", **0/10 correct**: the picture is Chrome's bar chart |

  Pictures: `data/linux/situations/`.
- **How:** A-lx-xvfb, `run_linux.py` task 3. 10 captures per cell, each a fresh process.
- **What should change in the spec:** nothing.

### F2 — Minimised and other-desktop windows cannot be captured, and nothing in the spec says so · **Spec silent**

- **The spec says:** `replay-engine.md`, "Linux — the `Xvfb` display…" covers overlap only. The macOS subsection says "A minimised window has no surface … cannot be captured" and un-minimises first. Linux has no such sentence.
- **What we measured:**
  - **(d) minimised (Openbox iconify) and (e) moved to Openbox desktop 2:** `CompositeNameWindowPixmap` fails with `BadMatch` (X error 8) on 10 of 10 captures each.
    - Openbox unmaps a window in both cases, and an unmapped window has no pixmap.
    - Through a 30-s stream (2 frames/s) of a stopwatch on another desktop, all 60 frames were `BadMatch`. Nothing is captured until the window comes back.
  - **Plain `XGetImage` "succeeds" in both cases** and returns black: the bare root window behind where the editor was.
  - **After restoring,** Composite works again at once (3/3).
- **How:** A-lx-xvfb, task 3 and task 5 (`xdotool windowminimize`, `xdotool set_desktop_for_window W 1`).
- **What should change in the spec:**
  - Say that on Linux a minimised or other-desktop window has no pixmap, and that the capture service must map or un-minimise it first, as on macOS.
  - Or say that it returns `unavailable`, and which of the two.
  - On a run's own `Xvfb` display the engine controls this. A user's real X11 desktop would need the same rule.

### F3 — A pixmap kept from an earlier capture returns a stale picture without error · **Spec silent**

- **The spec says:** "X11 has no idle notion — a read always produces current pixels — so Linux frames are `fresh` or `degraded`, never `unchanged`."
- **What we measured:** that holds only if a new pixmap is named for every capture.
  - The test: name the pixmap while the window is visible, minimise the window 1.5 s later, then read the *held* pixmap 2.5 s after that.
  - `GetImage` on the held pixmap succeeds (3.6 ms, no error). It returns the window as it was at the moment it was hidden.
  - With a running stopwatch (3 runs), the held picture shows 7.57 / 14.08 / 20.60 s. The capture taken just before minimising shows 7.57 / 14.07 / 20.58 s.
  - It never moves on, although 2.5 s passed. The tool would have labelled this frame `fresh`.
- **How:** `capture hold`; pictures in `data/linux/held-stopwatch/` (left = just before minimising, right = held pixmap read later).
- **What should change in the spec:** state that the capture service names a new pixmap per capture (`CompositeNameWindowPixmap` each time) and never caches one across captures. Otherwise "a read always produces current pixels" is false.

### F4 — Capture speed: well under 20 ms up to 1080p, about 40 ms at 4K · **Number** (spec point 1, partly **Contradicts**)

- **The spec says:** `teaching-pipeline.md`, "Memory and performance during recording": "Window screenshot | 5-20 ms".
- **What we measured** (ms; "start capture" → "pixels in memory"; PNG saving not counted):

  | Window | Method | Cold median (n=10) | Warm median | Warm p10–p90 (n=50) |
  |---|---|---|---|---|
  | editor 900×600 | composite | 4.0 | 1.6 | 1.5–1.8 |
  | Chrome maximised 1920×1080 | composite | 14.9 | 8.0 | 7.6–8.6 |
  | Chrome maximised 3840×2160 | composite | 60.6 | 39.5 | 37.7–87.1 |

  - "Cold" is the first capture of a new process. It includes `CompositeQueryVersion` and `CompositeRedirectWindow`; connecting to X (0.2–0.8 ms) is reported separately.
  - Plain `XGetImage` costs the same: 1.6 / 8.0 ms warm. Composite adds nothing measurable per capture.
  - The cost scales with pixel count: about 4 bytes per pixel copied through the X socket (33 MB for a 4K frame).
- **How:** A-lx-xvfb and A-lx-xvfb-4k, task 4. Plugged in.
- **What should change in the spec:**
  - "5–20 ms" holds up to about 1920×1080 on Linux.
  - A 4K window costs about 40 ms warm and about 60 ms cold. For the 2 Hz observed-run viewport that is fine; give the number per resolution.
  - The 2,000 ms `CAPTURE_ONESHOT_TIMEOUT_MS` was never approached: the largest single capture was 132 ms.

### F5 — Linux never says "unchanged", and every tick is a full read · **Confirms**

- **The spec says:** "Linux frames are `fresh` or `degraded`, never `unchanged`."
- **What we measured:** sustained capture at 2 frames/s for 30 s (60 frames). Every frame is a full `GetImage`; X11 offers no "nothing changed" signal.

  | Stream | Frames OK | dHash distance to previous frame (median; min–max) | Distance 0 |
  |---|---|---|---|
  | untouched editor | 60/60 | 0; 0–0 | 59/59 |
  | running stopwatch, visible | 60/60 | 0; 0–7 | 41/59 |
  | the same stopwatch, fully covered by Chrome | 60/60 (still the stopwatch's own pixels) | 2; 2–20 | 0/59 |
  | the same stopwatch, on another desktop | **0/60, `BadMatch`** | — | — |

- **How:** A-lx-xvfb, task 5 (`capture stream`). The frame-by-frame log is in `data/linux/analysis.md` and `data/linux/stream/`.
- **What should change in the spec:** nothing for the claim itself. The other-desktop case is F2.

### F6 — The degenerate test fails real but sparse content · **Contradicts** (spec point 10)

- **The spec says:** `replay-engine.md`, "Artifact verification":
  - "σ < 0.5, or ≥ 99.9% of pixels within ±1 of the modal luminance → degenerate … This is the only condition that fails outright."
  - "a sparse-but-real frame might be a quiet chart, a mostly-empty document, or a dark-themed widget, and discarding it would destroy the only copy."
- **What we measured:** 85 real captures plus 3 synthetic PNGs; the full sorted list is in `data/linux/analysis.md`.

  | Image | σ | Within ±1 of mode | Spec verdict | Full-res pixels off the mode |
  |---|---|---|---|---|
  | blank white page (Chrome app window) | 0.00 | 100 % | degenerate ✓ | 0 |
  | blank black page | 0.00 | 100 % | degenerate ✓ | 0 |
  | freshly opened GTK4 window (calculator, files, editor) | 0.00 | 100 % | degenerate ✓ (it really is blank: all black) | 0 |
  | synthetic black / white / #1e1e1e PNG | 0.00 | 100 % | degenerate ✓ | 0 |
  | **dark page, one dim line of text** | **0.31** | 99.8 % | **degenerate ✗** | 648 |
  | **white page, one 1-px light-grey line** | **0.33** | 98.7 % | **degenerate ✗** | 800 |
  | sparse line chart (thin blue polyline) | 0.93 | 95.4 % | suspicious | 3,520 |
  | empty document in the editor | 6.68 | 80.2 % | pass | 96,793 |
  | VS Code dark theme, everything closed | 108.3 | 33.3 % | pass | — |

  - A thin line almost disappears when 900×600 pixels are averaged down to 64×64.
  - Every expected-blank image had σ exactly 0.00. The lowest real image had 0.31.
  - At full resolution the split is clean: every blank image has **0** pixels more than ±1 away from the most common value; the sparsest real image has **648**.
- **How:** A-lx-xvfb, task 6 (second run, three fixes; see "Things that did not work"). σ is exactly as the spec defines it: PIL "L" grey, box filter to 64×64, population σ.
- **What should change in the spec:**
  - Lower the hard-fail line to σ = 0 exactly, or add "and the full-resolution image has no pixel more than ±1 from the mode".
  - Keep 0.5 ≤ σ < 2.0 as "suspicious". It is where the sparse chart landed, which is the right place.
  - Real windows with a toolbar sit at σ ≥ 6.

### F7 — dHash "fewer than 4 bits is a duplicate" flags real small changes · **Contradicts** (spec point 10)

- **The spec says:** `replay-engine.md`, "Artifact verification": "A Hamming distance below 4 is a violation."
- **What we measured:**

  | Pair | n | Median | Min–max | Called "duplicate" (< 4) |
  |---|---|---|---|---|
  | same unchanged editor, captured again | 59 | 0 | 0–0 | 59/59 ✓ |
  | one letter typed, 11-pt paragraph | 10 | 1 | 0–2 | **10/10** ✗ |
  | one letter typed, 72-pt text | 10 | 3 | 0–8 | **7/10** ✗ |
  | running stopwatch, 0.5 s apart | 59 | 0 | 0–7 | **58/59** ✗ |

  - A 9×8 hash cannot see a change that occupies a few hundred of 540,000 pixels.
- **How:** A-lx-xvfb, task 6 (typing through XTEST into the active window) and task 5 streams.
- **What should change in the spec:**
  - For "is this the same picture", a whole-window 64-bit dHash only detects large changes.
  - Either say so: duplicates are "nothing large changed", which suits its use for a chart that did not move.
  - Or compare a finer hash. The spec's own 8×8 tile grid (Tier 3, "Tier 3's stability map") would see the letter.

### F8 — A freshly opened GTK4 window is black for its first frame or two · **Number**

- **What we measured:** we captured every 50 ms for 2 s, starting from the moment `xdotool` first saw the window as viewable (5 launches each).
  - **gnome-calculator and gnome-text-editor:** the first 1–2 frames (0–50 ms) are pure black (σ 0).
    - Once, the calculator stayed black for 550 ms (12 frames).
    - The window then appears fully drawn.
  - **Chrome:** drawn from the first frame in 4 of 5 launches.
  - **xterm:** drawn at once.
- **How:** A-lx-xvfb, task 6 launch ladders (`data/linux/ladders/`).
- **What should change in the spec:** nothing. This is exactly the case the degenerate test and its one re-capture after 1000 ms exist for, and both work here.

### F9 — The yellow border, PrintWindow, ScreenCaptureKit · not measured on Linux

Spec points 3–8 are macOS and Windows behaviour. They wait for those machines.

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Composite capture, editor 900×600, cold | A-lx-xvfb | 10 | 4.00 | 2.50 | 4.82 | 2.25 | 5.18 | ms |
| Composite capture, editor 900×600, warm | A-lx-xvfb | 50 | 1.59 | 1.54 | 1.78 | 1.52 | 3.29 | ms |
| Plain XGetImage, editor 900×600, warm | A-lx-xvfb | 50 | 1.58 | 1.54 | 1.75 | 1.52 | 2.07 | ms |
| Composite capture, Chrome 1920×1080, cold | A-lx-xvfb | 10 | 14.94 | 12.90 | 17.80 | 12.27 | 20.10 | ms |
| Composite capture, Chrome 1920×1080, warm | A-lx-xvfb | 50 | 7.95 | 7.62 | 8.58 | 6.66 | 20.25 | ms |
| Plain XGetImage, Chrome 1920×1080, warm | A-lx-xvfb | 50 | 7.99 | 7.71 | 8.47 | 6.31 | 9.80 | ms |
| Composite capture, Chrome 3840×2160, cold | A-lx-xvfb-4k | 10 | 60.55 | 56.18 | 108.85 | 52.57 | 119.92 | ms |
| Composite capture, Chrome 3840×2160, warm | A-lx-xvfb-4k | 50 | 39.52 | 37.72 | 87.05 | 34.55 | 132.54 | ms |
| Plain XGetImage, Chrome 3840×2160, warm | A-lx-xvfb-4k | 50 | 55.93 | 37.59 | 104.58 | 28.98 | 129.13 | ms |
| Stream capture, stopwatch 700×300 at 2 fps | A-lx-xvfb | 60 | 2.42 | — | — | — | — | ms |
| σ, blank images (incl. fresh GTK4 windows) | A-lx-xvfb | 9 + 4 | 0.00 | — | — | 0.00 | 0.00 | σ |
| σ, real images | A-lx-xvfb | 76 | — | — | — | 0.31 | 108.33 | σ |

---

## Things that did not work

- **First task-6 run, discarded and redone.** Its three faults are recorded here.
  1. **The yellow bar was inside the picture.** Chrome had to run with `--no-sandbox`: it is unpacked from the `.deb` without root, so its setuid sandbox cannot be installed.
     - Chrome then draws a yellow "unsupported command-line flag" bar inside every window.
     - The bar alone lifted a blank white page to σ 5.66.
     - Fixed with `--test-type`, which hides the bar.
  2. **The typed letters never arrived.** `xdotool type --window W` sends synthetic X events, which GTK4 and Electron ignore. "Before" and "after" were the same pixels.
     - Fixed by typing through XTEST into the activated window.
  3. **A stale strip after resizing.** The Chrome app windows were resized after loading, and a strip on the right was not yet repainted when captured. That lifted the blank black page to σ 51.7.
     - Fixed by opening the window at its final size (`--window-size`, no resize).
- **The `-version` line in the machine file is empty:** `Xvfb -version` is not a valid option. The Xvfb version above comes from `dpkg`.

---

## Surprises and open questions

- `XGetImage` on the root is not faster than reading a Composite pixmap: same 1.6 / 8.0 ms. Redirection is free here, but this is Xvfb, with no GPU and no compositor.
- On the real X11 session (Openbox on Xorg via `startx`, used for finding-the-same-button-again), would minimised windows behave the same? Openbox unmaps them there too, so we expect so. Not measured.
- At 4K both methods are noisy (warm p90 87–105 ms), probably because each frame is a 33 MB copy.

---

## How to re-run this

```
cd code
(cd capture && cargo build --release)
# needs: Xvfb, openbox, xdotool, gnome-text-editor, xterm, python3-pil, python3-numpy,
#        Chrome (unpacked .deb in /var/tmp/xp-apps/chrome) and VS Code (tarball in /var/tmp/xp-apps/code)
./xs start 22 && ./xs run 22 python3 -I run_linux.py /var/tmp/pow-run/out A-lx-xvfb          # tasks 3-5 (+ first task 6, superseded)
XS_SIZE=3840x2160 ./xs start 23 && ./xs run 23 python3 -I run_linux.py /var/tmp/pow-run/out A-lx-xvfb-4k big
./xs start 25 && ./xs run 25 python3 -I run_linux.py /var/tmp/pow-run/out A-lx-xvfb-corpus2 corpus
./xs start 26 && ./xs run 26 python3 -I run_linux.py /var/tmp/pow-run/out A-lx-xvfb-pages3 pages
O=/var/tmp/pow-run/out; python3 -I analyze.py $O/A-lx-xvfb $O/A-lx-xvfb-4k $O/A-lx-xvfb-corpus2,$O/A-lx-xvfb-pages3 > analysis.md
```

The stale-pixmap test (F3) is the short shell loop in `code/NOTES.md`.
