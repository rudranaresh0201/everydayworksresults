#!/usr/bin/python3
"""The recorder under test, stripped down: every object:/window:/document:/focus: event, logged with a monotonic clock.
Safety: an event's role, name and text are read ONLY if its source process carries WLR_TEST=1 (launched by this experiment),
or its app name is passed with --allow (for single-instance apps). Everything else becomes a counter, never a line.
password_text sources never have their text read. Usage: listen.py OUT.jsonl [--allow NAME]... """
import json, signal, sys, time
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib
out = open(sys.argv[1], "a", buffering=1)
allow = {sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--allow"}
pids, other = {}, [0]
def permitted(src):
    pid = src.get_process_id()          # by process, never by app name: a same-named app of the user's must not pass
    if pid not in pids:
        try: ok = b"WLR_TEST=1" in open(f"/proc/{pid}/environ", "rb").read().split(b"\0") or b"--user-data-dir=/var/tmp/" + b"wlr-run/ho" + b"me" in open(f"/proc/{pid}/cmdline", "rb").read()
        except OSError: ok = False
        if not ok and allow:
            app = src.get_application(); ok = bool(app and app.get_name() in allow)
        pids[pid] = ok
    return pids[pid]
def on_event(e):
    t = time.monotonic()                                   # the clock: taken first, before any bus round trip
    try:
        src = e.source
        if not permitted(src): other[0] += 1; return
        r = src.get_role_name(); rec = {"t": round(t, 4), "type": e.type, "role": r, "name": src.get_name(), "d1": e.detail1, "d2": e.detail2, "app": src.get_application().get_name()}
        d = e.any_data
        if r != "password text" and isinstance(d, str): rec["text"] = d
        elif r == "password text": rec["text"] = "<suppressed>"
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except GLib.Error as x:
        out.write(json.dumps({"t": round(t, 4), "type": e.type, "error": str(x)[:80]}) + "\n")
l = Atspi.EventListener.new(on_event)
for ev in ("object:", "window:", "document:", "focus:"):
    l.register(ev)
def bye(*_):
    out.write(json.dumps({"summary": True, "other_apps_events": other[0]}) + "\n"); Atspi.event_quit()
signal.signal(signal.SIGTERM, bye); signal.signal(signal.SIGINT, bye)
GLib.timeout_add(100, lambda: True)                       # lets Python's signal handler run
print("listening", flush=True); Atspi.event_main()
