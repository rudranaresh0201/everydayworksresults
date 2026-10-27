"""Re-run the "UIA listener before launch" rows with the fixed event logger.

    python -I listener_recheck.py OUT

The first cold run used the logger before its heap-corruption fix
(how-the-screen-changes notes): it could die after a few string-valued property
events. Here the listener's liveness is recorded at every read.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from readers import DUMPER, dumper_read, screen_reader_flag  # noqa: E402
from run_windows import SUBJECTS, TMP, kill_profile, launch  # noqa: E402

out = sys.argv[1]
with open(os.path.join(out, "cold-listener-recheck.jsonl"), "a", encoding="utf-8") as log:
    for subject in ["chrome", "edge", "vscode"]:
        for rep in range(3):
            assert not screen_reader_flag()
            _, app, title, marker = SUBJECTS[subject]
            listener = subprocess.Popen([DUMPER, "events", "--secs", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(2)
            p, prof, h, t0, _ = launch(subject, [])
            reads = []
            for at in [0, 1, 5]:
                while time.monotonic() - t0 < at:
                    time.sleep(0.05)
                r = dumper_read(title, app, "lrc", os.path.join(TMP, "reads"), marker)
                reads.append({"at_s": at, "nodes": r.get("nodes"), "marker_found": r.get("marker_found"), "listener_alive": listener.poll() is None})
            rec = {"subject": subject, "rep": rep, "cond": "listener-before (fixed logger)", "reads": reads,
                   "listener_exit": listener.poll()}
            log.write(json.dumps(rec) + "\n")
            log.flush()
            print(subject, rep, [(x["at_s"], x["nodes"], x["marker_found"], x["listener_alive"]) for x in reads], flush=True)
            listener.kill()
            kill_profile(prof)
            time.sleep(2)
