# Linux results — windows-hidden-desktop
The brief is Windows only. This round asks its six questions of Xvfb, so it answers nothing on Windows.

- findings-linux.md   Linux findings F1–F16 (Xvfb launch, leaks, accessibility, capture, input, clipboard)
- NOTES.md            setup, tools, where each clock is, which results later stages replaced
- data/               machine.txt, raw/ (one JSON line per trial, per stage), pictures/ (covered windows)
- code/               runner, AT-SPI helper, xs (private Xvfb), ushell (stand-in desktop), keeper.py, rawkey.py, keyflag.py, capture source (no built binary)

Windows results go in `windows-hidden-desktop/windows/`. No Windows kit is written yet.
