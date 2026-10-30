"""VS Code from spawn to fully drawn, one printfull every 500 ms, 3 fresh launches, pictures kept
for the first launch. When does the blank test first pass, and is that picture real yet?"""
import json
import os
import shutil
import sys
import time

from run_windows import *

out = sys.argv[1]
path = os.path.join(out, "vscode-timeline.jsonl")
pics = os.path.join(out, "pictures", "vscode-timeline")
os.makedirs(pics, exist_ok=True)
snapshot_protected()
d = create_desktop()
for rep in range(3):
    if rep == 0:
        shutil.rmtree(prof("vstl"), ignore_errors=True)
        shutil.rmtree(prof("vstl-ext"), ignore_errors=True)
    APPS["vstl"] = dict(cmd=lambda p, x=(): code_cmd("vstl", p, x), classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("vstl"), title="Visual Studio Code")
    r = Run("vstl", d, timeout=30)
    if r.where != "hidden":
        jl(path, dict(rep=rep, where=r.where))
        r.close()
        continue
    jl(path, dict(rep=rep, kind="window", ms=round(r.ms)))
    for i in range(24):
        f = os.path.join(pics, f"r{rep}-{i:02d}.png")
        s = shot("thread", r.hwnd, "printfull", f)
        rec = dict(rep=rep, i=i, since_spawn=round(mono_ms() - r.t0), sigma=s.get("sigma"), verdict=s.get("verdict"), hash=s.get("hash"))
        jl(path, rec)
        print(rec, flush=True)
        time.sleep(0.45)
    r.close()
    time.sleep(1)
user32.CloseDesktop(d)
