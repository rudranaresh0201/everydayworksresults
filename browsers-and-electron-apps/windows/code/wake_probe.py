"""Why did 7 of 10 Chrome cold starts in `switch` never wake under repeated reads?

    python -I wake_probe.py OUT [chrome:10,edge:5]

Per fresh start (new profile, no flag), a new dumper process reads every 500 ms:
  0-10 s   reads only
  10-20 s  + a UIA client with desktop-wide event handlers (dumper events), if not yet awake
  20-25 s  + a click in the page, if still not awake
Records the time and the stage at which the marker (Submit) first appeared.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import winhelp as wh  # noqa: E402
from readers import DUMPER, dumper_read  # noqa: E402
from run_windows import SUBJECTS, TMP, kill_profile, launch  # noqa: E402

out = sys.argv[1]
plan = [(p.split(":")[0], int(p.split(":")[1])) for p in (sys.argv[2] if len(sys.argv) > 2 else "chrome:10,edge:5").split(",")]
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "wake.jsonl"), "a", encoding="utf-8") as log:
    for subject, reps in plan:
        _, app, title, marker = SUBJECTS[subject]
        for rep in range(reps):
            p, prof, h, t0, _ = launch(subject, [])
            listener, stage, found, reads = None, "reads", None, []
            while h and time.monotonic() - t0 < 25:
                t = time.monotonic() - t0
                if t >= 10 and listener is None:
                    listener = subprocess.Popen([DUMPER, "events", "--secs", "30"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    stage = "reads + listener"
                if t >= 20 and stage != "reads + listener + click":
                    x, y, _, _ = wh.rect(h)
                    wh.foreground(h)
                    wh.click(x + 600, y + 700)
                    stage = "reads + listener + click"
                r = dumper_read(title, app, "wake", os.path.join(TMP, "reads"), marker)
                reads.append((round(t, 2), r.get("nodes"), r.get("marker_found")))
                if r.get("marker_found"):
                    found = round(t, 2)
                    break
                time.sleep(max(0.0, 0.5 - (time.monotonic() - t0 - t)))
            rec = {"subject": subject, "rep": rep, "found_at_s": found, "stage": stage if found is not None else "never", "reads": reads}
            log.write(json.dumps(rec) + "\n")
            log.flush()
            print(f"{subject} rep {rep}: found at {found} s, stage {rec['stage']}", flush=True)
            if listener:
                listener.kill()
            kill_profile(prof)
            time.sleep(2)
print("FINISHED wake", flush=True)
