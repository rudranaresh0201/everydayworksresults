# browsers-and-electron-apps — working notes

Branch `exp/browsers-and-electron-apps` (local only, never pushed). Linux run 2026-10-27, unattended.

## Setup

- **Every cold row runs on a FRESH private display** (`./xs start 31 a11y-on|a11y-off`): new Xvfb + Openbox, new D-Bus session, so a new AT-SPI bus and registry, new HOME, new browser profile, no extensions. Nothing has asked the app anything before the first read.
- **Chrome 156.0.8078.47:** Google's `.deb`, unpacked with `dpkg-deb -x` (no root).
  - It runs with `--no-sandbox`, because the setuid sandbox needs root and Ubuntu 26.04 restricts unprivileged user namespaces (`apparmor_restrict_unprivileged_userns=1`).
- **VS Code 1.143.1:** Microsoft's tarball. Same `--no-sandbox`.
- **Readers:**
  - `dumper`: the accessibility-tree-first-look dumper, a fresh process per read.
  - `probe.py`: pyatspi, which is what the Accerciser inspector is built on. The Accerciser GUI itself was not used: the run is unattended and nobody looks at a screen.
- **Event listener** for the "like Orca" conditions: the how-the-screen-changes-after-a-click `dumper events` mode with `--app ""`. It registers object:/window:/focus:/document: events with the registry, as Orca does.

## Not tested (blocked here)

- **Firefox.** The Ubuntu snap refuses to start outside a snap cgroup ("is not a snap cgroup"). Inside `systemd-run --user --scope --unit=snap.firefox.firefox-…` it starts, but cannot open the private X display ("cannot open display :31"): snap confinement.
  - Downloading Mozilla's official tarball instead was refused by this session's permission check. Needs the user's OK, or a by-hand run on the real desktop.
- **Discord.** The Linux tarball is only `updater_bootstrap`, which downloads and runs the real app. Running it was refused by the permission check.
- **Slack, Teams:** not installed.

## The VS Code keyring trap

- **Without `--password-store=basic`:** VS Code asks the Secret Service (gnome-keyring) for its password store at start. In a fresh session the keyring is locked, so `gcr-prompter` (the unlock prompt) appears on the bus.
- **What happens:**
  - About 3–8 s after launch, every AT-SPI call to the registry times out (probe, dumper).
  - After that, VS Code (the very same pid, window still open) is **gone from the registry**.
  - All 12 conditions behaved like this, even with `--force-renderer-accessibility`.
- **What did not fix it:** `editor.accessibilitySupport: "on"` in settings.json, and `--gtk-version=3`.
- **What fixed it:** `--password-store=basic`.
- **Data:** the affected rows are in `out/cold-with-keyring-prompt.jsonl`. All VS Code rows in `cold.jsonl` were re-run with `--password-store=basic`.

## Runs

- `python3 -I run_linux.py cold OUT [chrome,vscode]`: 8 rows per app, each with 3 readers for off and on.
- `python3 -I run_linux.py cold-extra OUT [apps]`: 6 more switch-on methods.
- `python3 -I run_linux.py switch OUT '[["chrome","a11y-off-flag",10],["vscode","a11y-off-flag",10]]'`
- `python3 -I run_linux.py detail OUT`. The first attempt failed at the last step (GitHub window title); it now saves after every step.
- `python3 -I analyze.py OUT > analysis.md`
