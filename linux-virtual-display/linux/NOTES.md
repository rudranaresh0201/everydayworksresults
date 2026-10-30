# linux-virtual-display — working notes

Branch `exp/linux-virtual-display` (local only, never pushed). Run 2026-10-30, unattended, plugged in.

## Where things ran

- Run's display: a bare Xvfb + Openbox (`start_bare` in `lib.py`), with no session of its own.
- Wayland stand-in: `ushell` with `USHELL_WL=wayland-0`. X11 stand-in: `xs start 80`.
- Raw runs: `/var/tmp/lvd-run/out/`. The real desktop was never touched.
- `cleanup.sh` stops everything. Do not clean up with `pkill -f 'Xvfb :81'` in a shell whose own command line contains that text: it kills the shell.

## Clocks

- `display`: spawn to the number on the `-displayfd` pipe.
- `times`: spawn to the window in `_NET_CLIENT_LIST`.
- `ax.py dump`: whole-tree read.
- `dialogs2`: the shortcut to a dialog in either window list.

## Privacy

Settings on Xvfb shows the machine's real Wi-Fi networks. Its pictures and tree dumps were deleted. `geometry-summary.jsonl` holds counts only for Settings. If you re-run `geometry`, check before committing anything.

## Order of work

1. `run_all.sh`.
2. `dialogs`: the first dialog test had an empty shortcut, and Qt's tree differed between stand-ins.
3. `dialogs2`: the spec's exact proxy policy, with and without the portal.

## Not done

Real login sessions, a real Qt app, Firefox, `bubblewrap`, a Wayland-only app.
