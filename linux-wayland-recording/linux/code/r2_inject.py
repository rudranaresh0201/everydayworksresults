#!/usr/bin/python3
"""Tier check with driver input: a tagged editor has focus; 20 letters, 2 chords, pointer moves and clicks are sent while r2.py listens."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl, apps
from wl import Atspi
Atspi.init(); wl.cleanup(); time.sleep(.5); OUT = sys.argv[1]; d = wl.Driver(); d.press("super", "pgdn"); time.sleep(1)     # empty workspace: nothing of the person's can receive these keys
p = subprocess.Popen(apps.cmd("editor"), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); time.sleep(3)
def ours():
    for x in wl.apps():
        if wl.tagged(x.get_process_id()):
            for i in range(x.get_child_count()):
                if x.get_child_at_index(i).get_state_set().contains(Atspi.StateType.ACTIVE): return True
    return False
if not ours(): d.press("super", "pgup"); time.sleep(1); wl.cleanup(); d.stop(); raise SystemExit("ABORT: test editor is not active, no keys sent")
d.press("super", "up"); time.sleep(1.5)
r = subprocess.Popen([sys.executable, "r2.py", OUT, "16"]); time.sleep(2.5); m = open(OUT + ".marks", "w")
m.write(f"keys {time.monotonic()}\n"); d.click(400, 300); time.sleep(.5); d.type("abcdefghijklmnopqrst", gap=.06); d.press("ctrl", "a"); d.press("shift", "left")
m.write(f"mouse {time.monotonic()}\n")
for i in range(20): d.move(300 + i * 20, 300 + i * 5); time.sleep(.04)
d.click(500, 400); d.click(500, 400, wl.BTN_RIGHT); time.sleep(.5); d.press("esc"); m.write(f"end {time.monotonic()}\n"); m.close()
r.wait(); wl.cleanup(); time.sleep(.5); d.press("super", "pgup"); time.sleep(1); d.stop()
