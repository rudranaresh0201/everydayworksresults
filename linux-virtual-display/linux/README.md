# Linux results — linux-virtual-display
Run on private stand-ins (headless GNOME Shell, and Xvfb + Openbox), not on real X11 or Wayland logins.

- findings.md   findings F1–F12, the leak table, file dialogs, overlap, screen sizes
- NOTES.md      setup, clocks, privacy note, order of work
- data/         machine.txt, raw/ (one JSON line per trial), pictures/. Settings' pictures and tree dumps were deleted: they show real Wi-Fi names
- code/         run_lvd.py, ax.py, lib.py, xs, ushell, keeper.py, qtapp.py, capture source (no built binary)
