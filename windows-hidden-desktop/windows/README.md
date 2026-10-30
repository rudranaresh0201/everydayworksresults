# Windows results — windows-hidden-desktop
The brief's questions on a real hidden desktop, Windows 11 25H2. **A hidden-desktop window can be photographed: `PrintWindow` with `PW_RENDERFULLCONTENT` works, and Windows Graphics Capture refuses.** Not tested: a locked screen.

- findings-windows.md   findings F1–F16, the launch and capability tables, spec points 1–6
- NOTES.md              how the user's session was protected, tools, clocks, what later stages replaced
- data/                 machine.txt, analysis.md, raw/ (one JSON line per trial, per stage), pictures/ (looked at; Explorer's pane redacted)
- code/                 runner, UIA and input tools, watchers, CDP client, hdcap (capture), testwin, pages, fixtures (no built binaries)
