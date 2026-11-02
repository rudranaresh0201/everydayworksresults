"""Watch what Notepad does under a recipe for 25 s: which binary, which windows, exit code. Exploration only."""
import glob
import os
import sys
import time

import psutil

from wrtlib import *

STORE = glob.glob(r"C:\Program Files\WindowsApps\Microsoft.WindowsNotepad_*_x64__8wekyb3d8bbwe\Notepad\Notepad.exe")
print("store exe found:", bool(STORE))
PROGS = {"stub": r"C:\Windows\System32\notepad.exe"}
if STORE:
    PROGS["store"] = STORE[0]
snapshot_protected()
notepad_aside()
try:
    for rc in sys.argv[1:]:
        for name, exe in PROGS.items():
            p, path = start(rc, [exe, DOCS + r"\doc.txt"], warm=False, extra=["--wait", "22000", "--close-after", "500"])
            t0, seen = time.time(), []
            while time.time() - t0 < 24:
                pids = new_procs(["Notepad.exe"])
                w = windows_of(pids)
                state = (tuple(sorted(os.path.basename(psutil.Process(x).exe()) if psutil.pid_exists(x) else "?" for x in pids)) if False else len(pids), tuple(sorted(c for _, _, c in w)))
                if not seen or seen[-1][1] != state:
                    seen.append((round(time.time() - t0, 1), state))
                time.sleep(0.25)
            try:
                p.wait(10)
            except Exception:
                p.kill()
            res = parse(path)
            o = [r for r in res if r.get("launch") in ("waited", "error")]
            print(rc, name, "timeline (s, (processes, window classes)):", seen, [(r.get("exited"), r.get("exit_code"), r.get("step"), r.get("err")) for r in o], flush=True)
            os.remove(path)
            kill_new_images(["Notepad.exe"])
            time.sleep(0.7)
finally:
    notepad_restore()
