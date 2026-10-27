"""Why did Notepad's File menu, Save As dialog and tooltip give our logger no events?

    python -I event_probe.py OUT

One logger with NO process filter (every sender on the desktop), started 3 s
before the first action. Notepad (notes.txt) at 0,0; then: File menu (click),
Esc; Save As (Ctrl+Shift+S), Esc; hover "Add New Tab". For each action: the
events in the 3 s after it, counted per sending process and kind (names are
not printed: other processes may be the user's).
"""
import collections
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import winhelp as wh  # noqa: E402
from run_windows import DUMPER, Logger, fixtures, locate, start, stop  # noqa: E402


def pname(pid):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return out.split(",")[0].strip('"') if out.startswith('"') else ("(gone)" if pid else "(sender gone)")


out = sys.argv[1]
os.makedirs(out, exist_ok=True)
fixtures()
a = start("editor")
everyone = type("A", (), {"scope": lambda self: []})()  # no --pid: every process
log = Logger(everyone, secs=30)
time.sleep(3)
marks = []
x, y = locate(a, "File", "MenuItem")
wh.foreground(a.h)
marks.append(("open File menu (click)", wh.mono_ms())); wh.click(x, y); time.sleep(3)
wh.press(wh.VK["ESC"]); time.sleep(1.5); wh.foreground(a.h)
marks.append(("Save As (Ctrl+Shift+S)", wh.mono_ms())); wh.press(wh.VK["S"], (wh.VK["CTRL"], wh.VK["SHIFT"])); time.sleep(3)
wh.press(wh.VK["ESC"]); time.sleep(1.5); wh.foreground(a.h)
hx, hy = locate(a, "Add New Tab", "Button")
wh.mouse_move(hx, hy + 200); time.sleep(1)
marks.append(("hover Add New Tab", wh.mono_ms())); wh.mouse_move(hx, hy); time.sleep(3)
wh.mouse_move(550, 600)
lines = [json.loads(l) for l in log.finish()]
stop(a)
names = {}
res = {"notepad_pid": a.pids, "actions": []}
for label, t in marks:
    evs = [e for e in lines if t <= e.get("mono_ms", 0) <= t + 3000]
    by = collections.Counter()
    for e in evs:
        p = e["pid"]
        names.setdefault(p, pname(p))
        by[(names[p], e["event"])] += 1
    res["actions"].append({"action": label, "events": len(evs), "by_process_and_kind": {f"{k[0]} | {k[1]}": n for k, n in by.most_common(15)}})
with open(os.path.join(out, "event_probe.json"), "w") as f:
    json.dump(res, f, indent=1)
print(json.dumps(res, indent=1))
