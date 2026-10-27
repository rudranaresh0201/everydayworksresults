# how-the-screen-changes-after-a-click — Windows working notes

Windows run 2026-10-27, unattended, on the user's main account. Plugged in. Nothing else ran during the action runs.

- **The dumper** is the accessibility-tree-first-look one plus `src/observe_win.rs` and `src/diffcore.rs`:
  - `events`: UIA handlers registered on the desktop root with subtree scope, the way a screen reader listens:
    - `AddAutomationEventHandler` for 20 event kinds (menus, tooltips, windows, invoke, text, selection, layout, live region…);
    - `AddPropertyChangedEventHandlerNativeArray` for 16 properties;
    - `AddStructureChangedEventHandler`, `AddFocusChangedEventHandler` and `AddNotificationEventHandler`.
    - Each handler gets a cache request for ProcessId, ControlType and Name, so reading the sender costs no extra cross-process call.
    - Events are kept when the sender belongs to the app's processes. pid 0 means the sender was already gone (a removed child, a closed window); those are kept and marked.
    - The events are printed only when the run ends, so writing never delays a handler.
  - `poll`: every top-level UIA element of the app's processes, plus, for UWP apps, the ApplicationFrameHost frame whose title matches. Each window is read with **one cache request** (the batched read the spec prescribes for Windows).
    - Snapshots are kept in memory and written as gz JSON lines at the end. The node format is the same as on Linux: `[fingerprint, name, value, states, actions, bounds, role, handle]`.
  - `--hwnd H` instead of `--pid`: File Explorer windows share `explorer.exe` with the taskbar, so they are observed by window.
  - `diffbench`: the spec's hash-join diff. Same code as Linux (`diffcore.rs` is observe.rs's platform-free half).
- **Clock:** QueryPerformanceCounter in ms, on both sides: the dumper's `mono_ms`, and Python's `time.perf_counter()` in the driver.
  - Checked: the logger's ready time and Python's clock read 0.2 ms apart.
- **Input:** `SendInput` (real input, physical pixels, DPI-aware). The foreground lock is lifted with an F24 tap.
  - An Alt tap, the usual trick, puts Win32 apps with a menu bar (LibreOffice, Notepad) into menu mode. It spoiled a first sheet probe; see the PR 4 notes.
- **Apps:** Notepad (editor), Calculator (calc), File Explorer (files: a test folder with Big (30 files), Archive, Notes and Reports), and Settings on the Display page.
  - Settings is a single-instance app. The user's own Settings window was reused and moved to 0,0.
- **Logger history:** the first two runs lost events.
  - The property-changed handler double-freed UIA's VARIANT (a `windows` 0.62 shim takes it by value and drops it), which ends in heap corruption (0xC0000374) and a dead logger.
  - Fixed in `observe_win.rs`; every repetition was redone. The logger now runs once per action, across all 5 repetitions, and its events are split by time (`Logger` in `run_windows.py`).
- **Privacy:** File Explorer's tree contains the user's pinned and recent folder names, Settings' tree the account name and e-mail, and Notepad's tab strip the user's own restored tab.
  - In `data/`, every name, value and fingerprint of the files, settings **and editor** runs is a salted hash (`code/redact.py`); the calculator runs are kept readable. The salt stays on the machine.
  - Equal strings hash equal, so `analyze.py` gives the same numbers on the redacted files. `data/analysis.md` was generated from the redacted files, so its example columns show hashes for those apps.
