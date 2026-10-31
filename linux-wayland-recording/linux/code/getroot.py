#!/usr/bin/python3
"""Spec point 5: time GetAddress on org.a11y.Bus, connecting, then GetRoot, n times, as the probe's step 6 describes. Clock: monotonic around each call."""
import json, statistics as st, sys, time
import gi; from gi.repository import Gio, GLib
N = int(sys.argv[1]) if len(sys.argv) > 1 else 51
s = Gio.bus_get_sync(Gio.BusType.SESSION); total, conn, root = [], [], []
for i in range(N):
    t0 = time.monotonic()
    addr = s.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None, GLib.VariantType("(s)"), 0, 2000, None).unpack()[0]
    t1 = time.monotonic()
    c = Gio.DBusConnection.new_for_address_sync(addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
    t2 = time.monotonic()
    v = c.call_sync("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root", "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", ("org.a11y.atspi.Accessible", "Name")), None, 0, 2000, None)
    # GetRoot itself: the spec's named call, on the same connection
    t3 = time.monotonic()
    try: c.call_sync("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root", "org.a11y.atspi.Accessible", "GetRoot", None, None, 0, 2000, None); ok = True
    except GLib.Error as x: ok = str(x)[:90]
    t4 = time.monotonic(); c.close_sync(None)
    if i: total.append((t4 - t0) * 1000); conn.append((t2 - t1) * 1000); root.append((t4 - t3) * 1000)
def q(v): v = sorted(v); return {"n": len(v), "median": round(st.median(v), 3), "p10": round(v[len(v) // 10], 3), "p90": round(v[len(v) * 9 // 10], 3), "min": round(v[0], 3), "max": round(v[-1], 3)}
print(json.dumps({"getroot_call_result": ok, "all_ms": q(total), "connect_ms": q(conn), "root_call_ms": q(root)}))
