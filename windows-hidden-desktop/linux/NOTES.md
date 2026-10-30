# windows-hidden-desktop, Linux round — working notes

Branch `exp/windows-hidden-desktop` (local only, never pushed). Run 2026-10-30, unattended, plugged in from the first measured stage.

## Where things ran

- `xs`: private Xvfb + Openbox with its own D-Bus, AT-SPI, HOME and runtime folder, environment built with `env -i`.
- `ushell`: private headless GNOME Shell standing in for the user's desktop. `USHELL_WL=wayland-0` gives its socket the real default name, inside its own runtime folder.
- `start_bare` in `lib.py`: Xvfb + Openbox with no session of its own. Use this to test an app on the user's bus. An `xs` display publishes `AT_SPI_BUS` and pulls ATK apps onto its own bus (F9).
- The real desktop was never touched. Raw runs: `/var/tmp/whd-run/out/`.

## Tools, and where each clock is

- `run_linux.py`: one function per stage, one JSON line per trial.
  - `xvfb`: clock from spawn to the display number on the `-displayfd` pipe.
  - `probe`: clock from spawn to the window in `_NET_CLIENT_LIST`, then to the first frame that is not degenerate. Includes starting the capture tool for each attempt.
- `ax.py`: AT-SPI helper, run on the bus under test. Tree-read clock in its `dump` command.
- `bin/capture`: copied from `photographing-one-window`, source in `capture/`. Connects, redirects, reads, exits, so **its redirection lasts only for that capture**.
- `keeper.py`: holds redirection on its own connection, the way a run's capture service would. This is the difference F10 is about.
- `rawkey.py`: sends through exactly one API. `keyflag.py`: test window that reports each key's "sent" flag, and never the key itself. Use these, not `xdotool --window`, to compare XTest and XSendEvent.
- `clip.py`: reads and owns the X11 CLIPBOARD selection, and reads the owner's `_NET_WM_PID`.

## Order the stages were added, and why

1. `run_all.sh`: the main pass.
2. `run_followup.sh` (`leak2`, `ax2`, `verify`): the first stand-in's socket name hid leaks, Chrome and VS Code had failed under way C so several rows were void, and results looked wrong.
3. `final`: raw senders, because `xdotool --window` turned out to be XTest on a focused window. Also the bare display, which explained the 0-node reads.
4. `redirect`: a picture of "covered" LibreOffice showed the xterm's pixels, which pointed at the capture tool's short-lived redirection.

Results superseded by a later stage, and not used in findings: the "sendevent" column of `input`, sound way C in `extras`, Chrome and VS Code rows on the user's bus in `ax` and `ax2`, the "covered" frames in `extras`, `verify` and `final` as evidence about apps (they are evidence about per-capture redirection).

## Not done

- Windows: the actual brief. No kit written yet.
- Real logged-in desktop, real X11 session, `bubblewrap`, Qt, Firefox, virtual-screen sizes (`linux-virtual-display`).
