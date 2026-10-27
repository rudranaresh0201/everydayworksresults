# photographing-one-window — working notes

Branch `exp/photographing-one-window` (local only, never pushed). Linux run 2026-10-27, unattended.

## Where things ran

- Everything ran on private Xvfb displays started by `./xs` (`xs start N`, `xs run N cmd`, `xs kill N pattern`, `xs stop N`).
  - Each display has its own D-Bus session (so its own AT-SPI bus), its own HOME (`/var/tmp/xs-N/home`) and its own XDG_RUNTIME_DIR.
  - The user's own desktop and apps are never touched. `xs kill` and `xs stop` only kill processes whose HOME is that display's.
- Raw runs live in `/var/tmp/pow-run/out/`, and are kept: `A-lx-xvfb` (tasks 3–5 + the first task 6), `A-lx-xvfb-4k`, `A-lx-xvfb-corpus2` (task 6 again), `A-lx-xvfb-pages3` (the Chrome page captures again).
- Apps: Chrome 156 unpacked from Google's `.deb` and VS Code 1.143.1 from Microsoft's tarball, both in `/var/tmp/xp-apps/`. No root was available, so Chrome runs with `--no-sandbox` (+ `--test-type` to hide the infobar).

## Three faults in the first task-6 run (all fixed, all in findings "Things that did not work")

1. **The infobar was inside the picture.** Without `--test-type`, Chrome draws a yellow "--no-sandbox" infobar inside the window, so the blank page was not blank.
2. **The typed letters never arrived.** `xdotool type --window` uses XSendEvent, which GTK4 and Electron drop. Before and after were identical.
3. **A stale strip after resizing.** `xdotool windowsize` after the page had loaded left a strip that was not repainted yet.

## The held-pixmap test (F3), as run

```
./xs start 24
./xs run 24 bash -c '
CH=/var/tmp/xp-apps/chrome/opt/google/chrome/chrome
$CH --no-sandbox --user-data-dir=$HOME/p --no-first-run --app=file://$PWD/pages/stopwatch.html &
sleep 5; W=$(xdotool search --onlyvisible --name Stopwatch | tail -1); xdotool windowsize $W 700 300
for r in 0 1 2; do
  xdotool windowactivate $W; sleep 1.5
  capture/target/release/capture hold --win $W --secs 4 --out D/held-$r.png > D/held-$r.jsonl & hp=$!
  sleep 1.5; capture/target/release/capture shot --win $W --out D/before-min-$r.png >> D/held-$r.jsonl
  xdotool windowminimize $W; wait $hp; sleep 1
done'
```

(A first version used a bare `wait`, which also waited for the backgrounded Chrome and hung. Use `wait $hp`.)

## Timing hygiene

- Tasks 3–5 and the 4K row ran with nothing else running in the background (plugged in, balanced).
- The task-6 reruns ran at the same time as the browsers experiment. They contain no timings.
