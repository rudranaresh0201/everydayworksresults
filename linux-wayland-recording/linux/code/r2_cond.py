#!/usr/bin/python3
"""What decides whether the keystroke listener hears anything? One condition per run, on an empty workspace, only into the tagged editor.
Usage: r2_cond.py OUT CONDITION  (click-letters | letters | shift | click-shift)"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl, apps
from wl import Atspi
Atspi.init(); OUT, C = sys.argv[1], sys.argv[2]; wl.cleanup(); time.sleep(.4); d = wl.Driver(); d.press("super", "pgdn"); time.sleep(.8)
p = subprocess.Popen(apps.cmd("editor"), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); time.sleep(2.5)
def ours():
    for x in wl.apps():
        if wl.tagged(x.get_process_id()):
            for i in range(x.get_child_count()):
                if x.get_child_at_index(i).get_state_set().contains(Atspi.StateType.ACTIVE): return True
    return False
ok = ours(); n = 0
if ok and "up+" in C: d.press("super", "up"); time.sleep(1.5)
if ok:
    open(OUT, "w").close(); r = subprocess.Popen([sys.executable, "r2.py", OUT, os.environ.get("WLR_R2_SECS", "6")]); time.sleep(2.5)
    if "click" in C: d.click(500, 400); time.sleep(.4)
    if C.endswith("letters"): d.type("abcdefghij", gap=.06)
    else:
        for _ in range(10): d.press("shift", gap=.03); time.sleep(.05)
    r.wait(); n = sum(1 for l in open(OUT) if '"ch": "keystroke"' in l)
wl.cleanup(); time.sleep(.3); d.press("super", "pgup"); time.sleep(.5); d.stop()
print(json.dumps({"cond": C, "active": ok, "key_events": n}))
