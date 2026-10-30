# linux-virtual-display — partial run in a Docker container

**This is not the Linux round of this experiment.** Rudra ran that on real Ubuntu. Its results belong in `linux-virtual-display/linux/` and are not here. This run was stopped part-way on 2026-10-30, as soon as that was known. Use it only as a cross-check.

**Where it ran:** Ubuntu 26.04 userland in Docker Desktop, on the WSL2 kernel 6.18 under Windows, with 3.6 GB of memory. No login session and no real desktop. Versions differ from the real install: LibreOffice 26.2.6.3, Chrome 156.0.8078.79, Firefox 159.0. Details are in `data/machine.txt`.

**The stand-ins are weaker than the earlier round's.**
- **Wayland:** Weston 14 headless, socket `wayland-0`. GNOME Shell would not start without `logind`. Weston has no window list, so **a "leak" here means a client of the app was still connected to the compositor's socket 2.5 s after launch,** not that a window was seen.
- **X11:** a second Xvfb with Openbox.

## What finished

### Launch and leak (brief's task 3), 3 trials per cell

Each cell is: on Xvfb / leaked. C is the spec's table. T is C plus `XDG_SESSION_TYPE=x11`.

| App | Wayland A | Wayland B | Wayland C | Wayland T | X11 A | X11 B | X11 C |
|---|---|---|---|---|---|---|---|
| Calculator | 0 / 3 | 0 / 3 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| Text editor | 0 / 3 | 0 / 3 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| LibreOffice Calc | 0 / 3 | 0 / 3 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| Firefox | 0 / 3 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| Chrome | 0 / 3 | 0 / 3 | **0 / 3** | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| VS Code | 0 / 3 | 0 / 3 | **0 / 3** | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |
| kcalc (Qt) | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 |

- **Chrome and VS Code under the spec's table (C)** agree with `windows-hidden-desktop/linux`, F3. Here the socket was reachable.
- **The kcalc row is not evidence that Qt is safe.** Its log shows Qt trying Wayland and failing: `No shell integration named "xdg-shell" found`. This image was installed without recommended packages, so that plugin looks to be missing, and Qt fell back to X11.

### Xvfb start (task 2), spawn to display number on the `-displayfd` pipe, first run dropped

| Xvfb | n | Median | Min | Max | Composite present |
|---|---|---|---|---|---|
| `+extension COMPOSITE` | 20 | 40.5 ms | 31.7 | 131.9 | yes |
| `-extension Composite` | 5 | 32.7 ms | 30.4 | 49.4 | no, and it still started |

The root window photographed flat in both (σ 0).

### Accessibility with Openbox (task 4), the stage that was running when stopped: 7 trials

| App | Trials | In registry | Nodes | Read ms | Press |
|---|---|---|---|---|---|
| Calculator | 3 | yes | 107 | 104–260 across the two apps | "7" pressed, shows in the picture |
| Text editor | 3 | yes | 86 | | Main Menu opened, 86→149 nodes |
| LibreOffice Calc | 1 | yes | 1,959 | 1,123 | File menu open in the picture |

## What did not run

Accessibility without Openbox, and for the other apps. Input (task 5). Pixels with and without Composite (task 6). **Screen sizes (task 7).** Real X11 and Wayland login sessions.

## Files

- `data/`: `machine.txt`, `raw/` (`ways`, `displayfd`, `a11y`, one JSON line per trial), `pictures/` (3 fresh test windows, looked at).
- `code/`: `run_vd.py` (all stages, including those not run), `provision.sh` (how the image was made, because `docker build` failed here through Docker's proxy), `setup_inside.sh`, `chain.sh`, `Dockerfile` (that failed route, kept for reference). It imports `lib.py`, `xs`, `ax.py`, `keeper.py` and `capture/` from `windows-hidden-desktop/linux/code/`.
