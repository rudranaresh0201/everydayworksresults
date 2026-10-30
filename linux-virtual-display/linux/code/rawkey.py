#!/usr/bin/python3
"""Send keys to the display in $DISPLAY through one named API, with nothing in between.
  rawkey.py xtest TEXT        XTEST FakeInput (the server treats it as a real key)
  rawkey.py send WIN TEXT     core SendEvent to window WIN (the event carries the "sent" flag)
Letters and digits only, plus \n for Return."""
import sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import X, XK, display
from Xlib.ext import xtest
from Xlib.protocol import event
d = display.Display(); root = d.screen().root
mode = sys.argv[1]
win = d.create_resource_object("window", int(sys.argv[2])) if mode == "send" else None
text = sys.argv[3] if mode == "send" else sys.argv[2]
def code(ch): return d.keysym_to_keycode(XK.string_to_keysym("Return" if ch == "\n" else ch))
for ch in text:
    c = code(ch)
    if mode == "xtest":
        xtest.fake_input(d, X.KeyPress, c); xtest.fake_input(d, X.KeyRelease, c)
    else:
        for E in (event.KeyPress, event.KeyRelease):
            win.send_event(E(time=X.CurrentTime, root=root, window=win, same_screen=1, child=0, root_x=0, root_y=0, event_x=0, event_y=0, state=0, detail=c), propagate=True)
    d.sync(); time.sleep(0.012)
