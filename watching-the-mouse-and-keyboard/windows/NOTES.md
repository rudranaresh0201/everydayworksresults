# Notes — watching-the-mouse-and-keyboard, Windows

Finished 2026-12-10. Read `findings-windows.md` first. Code in `code/` is the kit from `../windows-kit/` plus the changes below.

## Changes made to the kit (all in `code/`)

- `winput.py` — **safety guard.** No key is sent while a process that existed at start and is one of VS Code, a terminal, Chrome or Edge owns the foreground window, and no click lands on one of their windows. The Claude terminal runs inside the person's own VS Code. Raises `Guarded`. The Alt key in the foreground workaround became an unassigned key (0xE8).
- `run_wmk.py` — `Target.focus()` before every injected key and click: restores the grey window if it was minimised and raises it **without clicking**, and waits up to 120 s while something else is in front. Added the `elevated` stage rewrite (automatic half, hand half, one UAC prompt through `elev_helper.py`), a `hand` stage (real mouse), `SWEEP_D=…` to sweep other delays, a 30 s window start.
- `hook/src/main.rs` — watchdog probe is a 1-pixel move and back (a zero move is never delivered, F6); `--arm-vk` to arm on another key (F10).
- `panel.py`, `elev_helper.py` — new: a small always-on-top instruction panel with a Done button, and the elevated helper.

## What went wrong on the way (the rows are in `data/invalid-rows/`, none are used)

- **Run 1.** The guard stopped the sweep after 4 of 33 trials and the repeat stage after 11 of 12 rows: the grey window had been minimised and the person's VS Code was in front. Cause: the person looked at their screen during the run. The flood rows from that run show 2 and 63 "disturbed" real clicks for the same reason.
- **Run 3.** Same cause, this time with a log: `foreground_class` Chrome/Electron, grey window at (-32000, -32000), meaning minimised. Fixed by restoring without clicking.
- **Zero-move probe.** Reinstalled the hook 8 times in 20 s while it was healthy (F6).
- **F9 not seen** in the first hand test (F10).
- Orphan `target.py` windows and `hook.exe` loggers were left behind by runs that died; they were found and stopped. Worth checking `tasklist` after any aborted run.
- The first elevated run died after its normal half (cause not found; the output was lost through a pipe). The normal half was kept as `elevated-normal-half.jsonl`; the admin half was rerun alone.

## Not done

- No `habit-test` account: main account.
- The hook was only run as a normal user, never elevated; no UAC secure-desktop prompt.
- No reboot cold start, no Windows plugged in (all on battery), no other Windows build.
- The experiment's status row and the brief in the team repo were not edited. Nothing is committed to the team repo. To make the PR, branch from main, copy `findings-windows.md` into `experiments/watching-the-mouse-and-keyboard/`, and merge it with the Linux round first.
