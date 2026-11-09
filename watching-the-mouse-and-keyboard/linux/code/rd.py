#!/usr/bin/python3
"""Input for the PRIVATE headless GNOME Shell (wshell) through Mutter's RemoteDesktop D-Bus API: this is how
the stand-in gets keys and clicks with nobody at a keyboard. Run with `wshell run`, so it can only reach the
stand-in's own session bus. One session is held for the life of the process.
Commands on stdin, one per line:  key KEYSYM_HEX | click BUTTON | move DX DY | eval JS
Each prints one JSON line with t = time.monotonic() before the call."""
import json, sys, time
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
def call(path, iface, method, args=None, dest="org.gnome.Mutter.RemoteDesktop"):
    return bus.call_sync(dest, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 5000, None)
sess = call("/org/gnome/Mutter/RemoteDesktop", "org.gnome.Mutter.RemoteDesktop", "CreateSession").unpack()[0]
S = "org.gnome.Mutter.RemoteDesktop.Session"
call(sess, S, "Start")
print(json.dumps({"ready": True, "session": sess}), flush=True)
for line in sys.stdin:
    p = line.split(maxsplit=1)
    if not p: continue
    t = time.monotonic(); r = None
    try:
        if p[0] == "key":
            ks = int(p[1], 16)
            call(sess, S, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (ks, True)))
            call(sess, S, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (ks, False)))
        elif p[0] == "click":
            b = {1: 0x110, 2: 0x112, 3: 0x111}[int(p[1])]      # evdev BTN_LEFT / BTN_MIDDLE / BTN_RIGHT
            call(sess, S, "NotifyPointerButton", GLib.Variant("(ib)", (b, True)))
            call(sess, S, "NotifyPointerButton", GLib.Variant("(ib)", (b, False)))
        elif p[0] == "move":
            dx, dy = map(float, p[1].split())
            call(sess, S, "NotifyPointerMotionRelative", GLib.Variant("(dd)", (dx, dy)))
        elif p[0] == "eval":
            r = bus.call_sync("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell", "Eval", GLib.Variant("(s)", (p[1].strip(),)),
                              None, Gio.DBusCallFlags.NONE, 5000, None).unpack()
        print(json.dumps({"ok": True, "cmd": p[0], "t": t, "r": r}), flush=True)
    except Exception as e:
        print(json.dumps({"ok": False, "cmd": p[0], "t": t, "err": str(e)[:200]}), flush=True)
