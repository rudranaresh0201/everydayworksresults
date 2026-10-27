# how-the-screen-changes-after-a-click — working notes

Branch `exp/how-the-screen-changes-after-a-click` (local only, never pushed). Linux run 2026-10-27, unattended.

- **Private display `:41`** (`./xs`): Xvfb + Openbox, own D-Bus and AT-SPI bus, own HOME. Fixtures are created by `run_linux.py`: `~/notes.txt`, and `~/Documents` with the folders Big (30 files), Archive, Notes and Reports.
- **The dumper** is the accessibility-tree-first-look one plus `src/observe.rs`:
  - `events`: registers object:/window:/focus:/document: and prints the target app's events with CLOCK_MONOTONIC ms.
  - `poll`: walks the whole application (all its windows) every N ms. It keeps everything in memory and writes gz JSON lines at the end, so writing never slows polling. Each node is stored as `[fingerprint, name, value, states, actions, bounds, role, handle]`.
  - `diffbench`: the spec's hash-join diff.
- **The fingerprint** is the spec's three-tier rule. The role is our normalised role, or the raw AT-SPI role where the normalised one is "other". Duplicate fingerprints are paired in order of appearance.
- **Raw run:** `/var/tmp/hsc-run/out/A-lx-xvfb/`. `superseded/` holds the 10 open-menu and hover reps from the first run, where the click missed the header button (findings, "Things that did not work").
- **`where.py` offset:** `WHERE_OFFSET=17,16`, used only in the `rerun` mode, checked on screenshots.
- **Timing hygiene:** nothing else ran during `all` and `rerun`. `diffbench` ran on its own after them.
