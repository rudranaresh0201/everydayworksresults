#!/usr/bin/python3
"""The fair test: in ONE listening window, injected control keys, then the person's real typing, then injected keys again.
Controls are Shift taps, which type nothing, and are never sent while the person is told to type. A notification marks start and stop.
If the controls arrive and the real typing does not, the listener was alive and real keys are not delivered. Categories and times only."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl, apps
from wl import Atspi
Atspi.init(); OUT, SECS = sys.argv[1], float(sys.argv[2]); TMP = OUT + ".proof"; wl.cleanup(); time.sleep(.5); d = wl.Driver(); d.press("super", "pgdn"); time.sleep(1)
p = subprocess.Popen(apps.cmd("editor"), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); time.sleep(3)
def ours():
    for x in wl.apps():
        if wl.tagged(x.get_process_id()):
            for i in range(x.get_child_count()):
                if x.get_child_at_index(i).get_state_set().contains(Atspi.StateType.ACTIVE): return True
    return False
if not ours(): d.press("super", "pgup"); time.sleep(1); wl.cleanup(); d.stop(); raise SystemExit("ABORT: editor not active")
li = subprocess.Popen([sys.executable, "listen.py", TMP], stdout=subprocess.DEVNULL); time.sleep(.5)
r = subprocess.Popen([sys.executable, "r2.py", OUT, str(SECS + 8)]); time.sleep(2)
def control():
    for _ in range(10): d.press("shift", gap=.03); time.sleep(.05)
def note(t, b): subprocess.run(["notify-send", "-a", "Habit test", "-t", "4000", t, b], check=False)
m = {"inj1_start": time.monotonic()}; control(); m["inj1_end"] = time.monotonic()
note("Start typing now", f"Type in the text editor for {int(SECS)} seconds"); time.sleep(SECS)
note("Stop typing now", "Please take your hands off the keyboard"); time.sleep(3); m["inj2_start"] = time.monotonic()
control(); m["inj2_end"] = time.monotonic(); r.wait(); li.terminate(); li.wait(5); wl.cleanup(); time.sleep(.5); d.press("super", "pgup"); time.sleep(1); d.stop()
ins = [json.loads(l)["t"] for l in open(TMP) if '"object:text-changed:insert"' in l]; os.remove(TMP)
keys = [json.loads(l) for l in open(OUT)]; keys = [k for k in keys if k.get("ch") == "keystroke" and k["kind"] == 0]
w = lambda ts, a, b: sum(1 for t in ts if a <= t <= b + .3)
print(json.dumps({"control_before": {"sent": 10, "keys": w([k["t"] for k in keys], m["inj1_start"], m["inj1_end"])}, "person": {"chars_in_editor": w(ins, m["inj1_end"] + .4, m["inj2_start"] - 1), "keys": w([k["t"] for k in keys], m["inj1_end"] + .4, m["inj2_start"] - 1)}, "control_after": {"sent": 10, "keys": w([k["t"] for k in keys], m["inj2_start"], m["inj2_end"])}}))
