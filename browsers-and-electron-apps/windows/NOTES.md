# browsers-and-electron-apps — Windows working notes

Windows run 2026-10-27, unattended, on the user's main account (not `habit-test`: switching accounts needs a person at the keyboard). Plugged in.

## Setup

- **"Cold" on Windows = a new, empty profile per row.** Chrome and Edge get a new `--user-data-dir`, VS Code a new `--user-data-dir` and `--extensions-dir`.
  - A new user-data-dir is a separate browser process tree, so the user's own Chrome and VS Code (open in their own profiles) were never touched.
  - No extensions, no password manager, no earlier accessibility client in that process.
  - The system screen-reader flag (`SPI_GETSCREENREADER`) was checked to be off before every row. Every row that set it turned it off again afterwards.
- **Apps:** Chrome 156.0.8078.47, Edge 156.0.4314.42, VS Code 1.143.1 (user install). No `--no-sandbox` is needed on Windows.
- **Readers**, a fresh process for every read (`code/readers.py`):
  - `dumper`: the accessibility-tree-first-look dumper (COM `IUIAutomation`, control view, one property per call).
  - `msaa`: `code/msaa_probe.py`, oleacc `AccessibleObjectFromWindow(OBJID_CLIENT)` + `AccessibleChildren`. This is the IAccessible route that NVDA and older screen readers use.
  - `netuia`: `code/netuia_probe.ps1`, .NET `System.Windows.Automation`, the managed UIA client older inspectors such as UISpy are built on. Accessibility Insights is not installed.
- **Switch-on methods tried on Windows:**
  - nothing;
  - no reads until 30 s;
  - the system screen-reader flag (`SPI_SETSCREENREADER`, what Narrator and NVDA set), before launch or 1 s after;
  - a UIA client with desktop-wide event handlers registered before launch (`dumper events`, the way Narrator listens);
  - `--force-renderer-accessibility`;
  - repeated reads every 500 ms (the brief's Windows method).
- **Window:** 1100×900 at 0,0. The click "in the page" goes to (600, 700) inside the window, an empty part of the form page.

## Not tested

- **Firefox:** not installed on this machine. Installing it was not done in this unattended session.
- **Slack, Discord, Teams:** Slack and Discord are not installed. The new Teams (WebView2) is installed and signed in to the user's account; it was not opened, for privacy.
- **Safari / macOS:** no Mac.
