# everydayworksresults
Results of the everyday-habit experiments, one folder per experiment (Windows and Linux sides kept apart until merged).

- `accessibility-tree-first-look/windows/` — Windows (UIA) side: findings, analysis, raw data, code used.
- `accessibility-tree-first-look/linux/` — Linux (AT-SPI, X11) side: notes, raw data, analysis.
- `accessibility-tree-first-look/pr4-followup/` — the PR 4 review: a 15,043-node window and a 100,000 × 52 xlsx read through UIA and AT-SPI (Windows and Linux done).
- `finding-the-same-button-again/linux/` — Linux side: findings F1–F9, notes, recordings, analysis.
- `browsers-and-electron-apps/linux/` — Linux side: findings F1–F7 (Chrome, VS Code; Firefox untested), notes, cold-start table, code.
- `photographing-one-window/linux/` — Linux side (X11 Composite on Xvfb): findings F1–F8, notes, pictures, σ corpus, code.
- `how-the-screen-changes-after-a-click/linux/` — Linux side: findings F1–F6, notes, event logs + 50 ms polls per action, code.
- `browsers-and-electron-apps/windows/` — Windows side: findings F1–F8 (Chrome, Edge, VS Code; Firefox not installed), notes, cold/switch/persist data, code.
- `photographing-one-window/windows/` — Windows side (Windows.Graphics.Capture vs PrintWindow vs screen copy): findings F1–F9, notes, pictures (redacted), σ corpus, streams, code.
- `how-the-screen-changes-after-a-click/windows/` — Windows side (UIA events + 50 ms cached polls): findings, notes, per-action logs (Explorer/Settings/Notepad names hashed), code incl. the Windows dumper.
- `windows-hidden-desktop/linux/` — Linux side (the brief's questions asked of Xvfb, nothing on Windows): findings F1–F16, notes, raw data, pictures, code.
- `windows-hidden-desktop/windows/` — Windows side, the brief itself: findings F1–F16. **A hidden-desktop window can be photographed** with `PrintWindow(PW_RENDERFULLCONTENT)`; Windows Graphics Capture refuses. Locked screen not tested.
- `linux-virtual-display/container-partial/` — a partial Docker run, stopped early, cross-check only. **Not the real Linux round,** which belongs in `linux-virtual-display/linux/`.
- `linux-virtual-display/linux/` — the Linux round on private stand-ins: findings F1–F12, notes, raw data, pictures, code.
- `windows-restricted-token/windows/` — findings, data and code. The spec's token recipe (Users, Everyone, INTERACTIVE disabled) stops every program from starting. A restricting-SID recipe confines files and runs Python and TLS, but Notepad, LibreOffice and Chrome did not run under it. Findings F1–F18.
- `clicking-without-the-mouse/windows/` — findings F1–F17, data and code. Screen lock is not a non-issue on Windows: Calculator and Settings cannot be driven while locked, minimised, on another desktop or with the display off. The spec's `OpenInputDesktop` check does not see a lock. `AutoSetFocus` off removes the side effects. Linux and macOS not measured.
- `watching-the-mouse-and-keyboard/windows/` — Windows side, findings F1–F11, data and code. **Windows does not remove a slow hook** (no ~300 ms rule): the system waits ~615 ms, then events that arrive during stalls over ~1.0–1.25 s skip the hook with no signal. Probe watchdog works (1-pixel move), pointer-poll watchdog does not. Elevated windows are invisible to a normal hook; polling the pointer flags it in 0.4 s.
- `menus-and-shortcuts-without-hover/windows/` — Windows side, findings F1–F9. Menus, dropdowns and the Explorer and Chrome context menus can be opened and chosen through UI Automation with no pointer movement (0 of 80 trials). LibreOffice's sheet has no cells in the tree and its context menu cannot be opened; CSS and script-added hover menus are not in the tree. Notepad shortcuts parse 10/10, LibreOffice reports none. VS Code not tested (update pending).
- `files-and-clipboard-side-effects/windows/` — Windows side, findings F1–F9. Files land 4–280 ms after the key (print to PDF 1.1 s); clipboard changes 3–13 ms. A Save As makes a create-and-delete probe of the final name ~15 ms after Enter, before the real file. Downloads and screenshots reduce to one clean change; LibreOffice's `.~lock.*#` slips through. Clipboard owner is right for programs, not for the screenshot tool or `clip.exe`.
- `WINDOWS-TONIGHT.md`: the order and setup for the four Windows kits below.
- `watching-the-mouse-and-keyboard/windows-kit/`, `files-other-programs-hold/windows-kit/`, `files-and-clipboard-side-effects/windows-kit/`, `menus-and-shortcuts-without-hover/windows-kit/`: Windows kits (Rust probes + Python drivers), written on Linux on 2026-11-21 and not yet run on Windows. Linux rounds are in each `linux/` folder.
