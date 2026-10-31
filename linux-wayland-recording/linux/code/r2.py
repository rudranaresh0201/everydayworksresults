#!/usr/bin/python3
"""Task 4: tier R2. Does a background program get keystrokes or mouse events on this desktop?
Safety: logs key CATEGORY and time only, never which key. Runs for a fixed window. Do not type a password during it.
Usage: r2.py OUT.jsonl SECONDS"""
import json, sys, time, pyatspi
OUT, SECS = sys.argv[1], float(sys.argv[2]); f = open(OUT, "a", buffering=1)
def cat(s):
    return "letter" if len(s) == 1 and s.isalpha() else "digit" if s.isdigit() else "space" if s == "space" else "modifier" if any(m in s for m in ("Control", "Shift", "Alt", "Super", "Meta")) else "other"
def on_key(e):
    f.write(json.dumps({"t": round(time.monotonic(), 4), "ch": "keystroke", "kind": int(e.type), "cat": cat(e.event_string or "")}) + "\n"); return False
def on_mouse(e):
    f.write(json.dumps({"t": round(time.monotonic(), 4), "ch": "mouse", "type": e.type, "x": e.detail1, "y": e.detail2}) + "\n")
R = pyatspi.Registry; res = {}
try: R.registerKeystrokeListener(on_key, mask=pyatspi.allModifiers(), kind=(pyatspi.KEY_PRESSED_EVENT, pyatspi.KEY_RELEASED_EVENT), synchronous=False, preemptive=False, global_=False); res["keystroke_register"] = "ok"
except Exception as x: res["keystroke_register"] = repr(x)[:200]
try: R.registerEventListener(on_mouse, "mouse:abs", "mouse:rel", "mouse:button"); res["mouse_register"] = "ok"
except Exception as x: res["mouse_register"] = repr(x)[:200]
f.write(json.dumps({"start": time.monotonic(), **res}) + "\n")
from gi.repository import GLib
GLib.timeout_add(int(SECS * 1000), lambda: (R.stop(), False)[1])
R.start(asynchronous=False, gil=False); f.write(json.dumps({"end": time.monotonic()}) + "\n")
