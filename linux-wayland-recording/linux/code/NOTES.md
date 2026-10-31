# linux-wayland-recording: working notes (not in the PR)

Started 2026-10-31. Worktree wt-wlr, branch exp/linux-wayland-recording off main 02cc816, nothing committed.
Do first: `watching-the-mouse-and-keyboard` not done. `accessibility-tree-first-look` done.

Scripts: wl.py driver+tree, listen.py recorder (reads only tagged apps), run.py eight actions, extras.py files/fill/coords/clip,
r2.py keystroke+mouse, getroot.py probe timing, portal.py ScreenCast, sitting_auto.sh hands-off run, ushell stand-in for debugging.
Raw runs: /var/tmp/wlr-run. Stand-in trials s1..s5 are debug only and are not results.

Debug lessons: popups report positions relative to themselves; GTK4 SCREEN extents read 0,0; VS Code relaunches detached and loses env tags;
a headless seat gives no active window until the first key; killing by a path string can kill your own shell, so match exact args.
