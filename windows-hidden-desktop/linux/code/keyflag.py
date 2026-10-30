#!/usr/bin/python3
"""A test window on the private display. For each key that reaches it, prints only the X event's
send_event flag: true = delivered by XSendEvent, false = came through the server (XTEST).
The key itself is not recorded. Usage: keyflag.py SECS"""
import json, sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import X, display
d = display.Display(); s = d.screen()
w = s.root.create_window(50, 50, 300, 200, 0, s.root_depth, X.InputOutput, X.CopyFromParent, event_mask=X.KeyPressMask | X.StructureNotifyMask)
w.set_wm_name("keyflag"); w.map(); d.flush(); print(w.id, flush=True)
end = time.monotonic() + float(sys.argv[1]); seen = {"xtest": 0, "sendevent": 0}
while time.monotonic() < end:
    if d.pending_events():
        e = d.next_event()
        if e.type == X.KeyPress: seen["sendevent" if e.send_event else "xtest"] += 1
    else: time.sleep(0.005)
print(json.dumps(seen), flush=True)
