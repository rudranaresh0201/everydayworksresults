#!/usr/bin/python3
"""The X11 CLIPBOARD selection of the display in $DISPLAY.
  clip.py get            who owns it (window, its _NET_WM_PID), and its text
  clip.py set TEXT SECS  own it and serve it for SECS seconds
"""
import json, os, sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import X, display, Xatom
from Xlib.protocol import event
d = display.Display(); root = d.screen().root
CLIP, UTF8, TARGETS = d.intern_atom("CLIPBOARD"), d.intern_atom("UTF8_STRING"), d.intern_atom("TARGETS")
if sys.argv[1] == "get":
    o = d.get_selection_owner(CLIP); pid = 0; title = None; r = {"owner": 0 if o == 0 or o.id == 0 else o.id}
    if r["owner"]:
        # The spec's attributed read: _NET_WM_PID of the selection owner. The owner may be a helper window, so also try its leader/parents.
        p = o.get_full_property(d.intern_atom("_NET_WM_PID"), Xatom.CARDINAL); pid = p.value[0] if p else 0
        w = d.screen().root.create_window(0, 0, 1, 1, 0, X.CopyFromParent, event_mask=X.PropertyChangeMask)
        prop = d.intern_atom("HABIT_CLIP"); w.convert_selection(CLIP, UTF8, prop, X.CurrentTime); d.flush()
        t = time.monotonic(); text = None
        while time.monotonic() - t < 3:
            if d.pending_events():
                e = d.next_event()
                if e.type == X.SelectionNotify:
                    if e.property != 0:
                        v = w.get_full_property(prop, X.AnyPropertyType); text = v.value.decode("utf8", "replace") if v else None
                    break
            else: time.sleep(0.01)
        r.update(owner_pid=pid, text=text)
    else: r.update(owner_pid=0, text=None)
    print(json.dumps(r))
else:
    text, secs = sys.argv[2], float(sys.argv[3]); w = root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
    w.set_selection_owner(CLIP, X.CurrentTime); d.flush(); print("owned", flush=True); end = time.monotonic() + secs
    while time.monotonic() < end:
        if d.pending_events():
            e = d.next_event()
            if e.type == X.SelectionRequest:
                prop = e.property or e.target
                if e.target == TARGETS: e.requestor.change_property(prop, Xatom.ATOM, 32, [UTF8, TARGETS])
                else: e.requestor.change_property(prop, e.target, 8, text.encode())
                e.requestor.send_event(event.SelectionNotify(time=e.time, requestor=e.requestor, selection=e.selection, target=e.target, property=prop))
                d.flush()
            elif e.type == X.SelectionClear: break
        else: time.sleep(0.005)
