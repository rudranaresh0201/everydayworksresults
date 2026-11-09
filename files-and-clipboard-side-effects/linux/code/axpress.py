#!/usr/bin/python3
"""Press elements by accessible name in one app, in order, waiting for each to appear (AT-SPI DoAction).
Runs inside the private display. Prints JSON: for each name, t_press = time.monotonic() just before
the DoAction call (CLOCK_MONOTONIC, the watcher's clock), or found=false.
  axpress.py APPNAME NAME [NAME ...]      a NAME ending in '*' matches by prefix
  axpress.py --wait APPNAME NAME          only wait (10 s) for NAME to exist; no press"""
import gi, json, sys, time
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

def safe(f, d=None):
    try: return f()
    except Exception: return d
def apps(name):
    d = Atspi.get_desktop(0); d.clear_cache()
    for i in range(d.get_child_count()):
        a = safe(lambda: d.get_child_at_index(i))
        if a and safe(a.get_name) == name: a.clear_cache(); yield a
def walk(n, depth=0):
    if n is None or depth > 40: return
    yield n
    k = safe(n.get_child_count, 0) or 0
    if k > 500: return
    for i in range(k):
        c = safe(lambda: n.get_child_at_index(i))
        if c is not None: yield from walk(c, depth + 1)
def showing(n):
    s = safe(n.get_state_set); return bool(s and s.contains(Atspi.StateType.SHOWING))
def find(appname, name):
    pre = name.endswith("*"); key = name.rstrip("*")
    for a in apps(appname):
        for n in walk(a):
            nm = safe(n.get_name, "") or ""
            if (nm.startswith(key) if pre else nm == key) and safe(n.get_action_iface) and showing(n): return n
def main():
    Atspi.init()
    if sys.argv[1] == "--wait":
        t = time.monotonic()
        while time.monotonic() - t < 10:
            if find(sys.argv[2], sys.argv[3]): print(json.dumps({"found": True})); return
            time.sleep(0.1)
        print(json.dumps({"found": False})); return
    app, out = sys.argv[1], []
    for name in sys.argv[2:]:
        n, t0 = None, time.monotonic()
        while time.monotonic() - t0 < 8 and not n:
            n = find(app, name)
            if not n: time.sleep(0.1)
        if not n: out.append({"name": name, "found": False}); break
        a = n.get_action_iface()
        t = time.monotonic()                                  # CLOCK: the press
        r = safe(lambda: Atspi.Action.do_action(a, 0), "exception")
        out.append({"name": name, "found": True, "t_press": t, "ret": str(r)})
        time.sleep(0.6)
    print(json.dumps(out))
if __name__ == "__main__": main()
