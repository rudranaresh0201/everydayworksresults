"""Where is a control on screen?  where.py APP NAME [ROLE]

Prints "x y" (screen pixels, the control's centre) for the first node of APP
named NAME, or "NAME. something" as Nautilus names items (and with role ROLE, if given). GTK4 answers 0,0 for screen
coordinates, so the position is window-relative extents + the window's
origin from xdotool.

GTK4 here reports window-relative extents shifted by about (-17, -16): the
editor's frame says it starts at (-5, -5), and its "Main Menu" button is drawn
17 px right and 16 px lower than its extents say (checked on screenshots,
2026-10-27). Big targets (calculator keys, folder icons) were hit anyway; the
34-px header buttons were missed. OFFSET corrects that and is applied to every
lookup from the second click run on (open-menu, hover-tooltip).
"""
import os
import subprocess
import sys

import pyatspi


def first(acc, name, role):
    try:
        if (acc.name == name or acc.name.startswith(name + ". ")) and (role is None or acc.getRoleName() == role):
            return acc
        for i in range(acc.childCount):
            r = first(acc.getChildAtIndex(i), name, role)
            if r is not None:
                return r
    except Exception:
        pass
    return None


app_name, name = sys.argv[1], sys.argv[2]
role = sys.argv[3] if len(sys.argv) > 3 else None
app = next(a for a in pyatspi.Registry.getDesktop(0) if a is not None and app_name.lower() in (a.name or "").lower())
for win in app:
    if win is None or not win.getState().contains(pyatspi.STATE_ACTIVE):
        continue
    node = first(win, name, role)
    if node is None:
        continue
    x, y, w, h = node.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
    wid = subprocess.run(["xdotool", "getactivewindow"], capture_output=True, text=True).stdout.strip()
    geo = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid], capture_output=True, text=True).stdout
    g = dict(l.split("=") for l in geo.split())
    dx, dy = (int(v) for v in os.environ.get("WHERE_OFFSET", "0,0").split(","))
    print(int(g["X"]) + x + w // 2 + dx, int(g["Y"]) + y + h // 2 + dy)
    sys.exit(0)
sys.exit(f"{name} not found in the active window of {app_name}")
