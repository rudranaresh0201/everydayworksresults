#!/usr/bin/python3
"""Does an XWayland client see clipboard ownership change? Polls the CLIPBOARD owner every 50 ms. Logs times and owner ids, never contents."""
import sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import display
d = display.Display(); a = d.intern_atom("CLIPBOARD"); last = None
f = open(sys.argv[1], "a", buffering=1); f.write(f"listening {time.time()}\n")
while True:
    o = d.get_selection_owner(a); o = o.id if hasattr(o, "id") else int(o)
    if o != last: f.write(f"{time.time()} owner {o}\n"); last = o
    time.sleep(0.05)
