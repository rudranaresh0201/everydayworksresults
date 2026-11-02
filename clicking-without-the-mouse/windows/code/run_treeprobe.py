"""Is 'cannot find the button' a limit of my finder, or is the tree really empty?

For Calculator, Settings, Notepad and the web form, in front, minimised and on another desktop:
counts elements through several routes, retrying for 15 s, then tries to act through whatever route finds the target.
"""
import json
import os
import subprocess
import sys
import time

import run_cwm as R

CHILD = r'''
import json, sys, time
sys.coinit_flags = 0
import ctypes, comtypes, comtypes.client
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U
comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
ua = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
ua.AutoSetFocus = False
hwnds = [int(x) for x in sys.argv[1].split(",")]
pid = int(sys.argv[2]); role = int(sys.argv[3]); name = sys.argv[4]
want = ua.CreateAndCondition(ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, role), ua.CreatePropertyCondition(U.UIA_NamePropertyId, name)) if name else ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, role)
out = {"handles": {}}
for h in hwnds:
    try:
        e = ua.ElementFromHandle(h)
        all_ = e.FindAll(U.TreeScope_Descendants, ua.CreateTrueCondition())
        raw = 0
        w = ua.RawViewWalker
        st = [e]
        while st and raw < 5000:
            x = st.pop(); raw += 1
            c = w.GetFirstChildElement(x)
            while c:
                st.append(c); c = w.GetNextSiblingElement(c)
        hit = e.FindFirst(U.TreeScope_Descendants, want)
        out["handles"][str(h)] = {"descendants": all_.Length, "raw_walk": raw, "target": bool(hit)}
    except Exception as x:
        out["handles"][str(h)] = {"err": repr(x)[:100]}
root = ua.GetRootElement()
pc = ua.CreatePropertyCondition(U.UIA_ProcessIdPropertyId, pid)
tops = root.FindAll(U.TreeScope_Children, pc)
out["desktop_root_children_of_pid"] = tops.Length
t0 = time.perf_counter()
hit = root.FindFirst(U.TreeScope_Descendants, ua.CreateAndCondition(pc, want))
out["desktop_root_search_target"] = bool(hit)
out["desktop_root_search_ms"] = round((time.perf_counter() - t0) * 1000)
print(json.dumps(out))
'''

CASES = [(R.Calc, "CalculatorApp.exe", 50000, "Seven"), (R.Settings, "SystemSettings.exe", 50002, R.Settings.box), (R.Editor, "Notepad.exe", 50030, ""), (R.Web, "chrome.exe", 50004, "Amount")]


def pids_of(t, image):
    if image == "chrome.exe":
        return [R.pid_of(t.h)]
    return [p.pid for p in R.psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == image.lower()]


def probe(t, image, role, name, wait_total=15):
    path = os.path.join(R.ROOT, "tp_child.py")
    with open(path, "w") as f:
        f.write(CHILD)
    pids = pids_of(t, image)
    hs = [t.h] + [h for h in R.windows() if R.pid_of(h) in pids and R.klass(h) == "Windows.UI.Core.CoreWindow" and h != t.h]
    results = []
    end = time.time() + wait_total
    while True:
        r = subprocess.run([R.PY, path, ",".join(str(int(x)) for x in hs), str(pids[0] if pids else 0), str(role), name], capture_output=True, text=True, timeout=60, creationflags=R.NO_WIN)
        try:
            res = json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            res = dict(err=r.stderr[-200:])
        results.append(res)
        found = res.get("desktop_root_search_target") or any(v.get("target") for v in res.get("handles", {}).values())
        if found or time.time() > end:
            return res, found, len(results)
        time.sleep(3)


def main():
    R.prepare()
    R.notepad_aside()
    vd = None
    try:
        for situation in ("front", "minimised", "desktop"):
            if situation == "desktop":
                vd = R.VD()
            for T, image, role, name in CASES:
                t = T()
                anchor = None
                try:
                    if situation == "desktop":
                        anchor = R.Cover()
                        R.force_fg(anchor.h)
                        R.vd_new()
                    h = t.open()
                    if situation == "front":
                        R.force_fg(h)
                    elif situation == "minimised":
                        R.force_fg(h)
                        R.u.ShowWindow(h, 6)
                    else:
                        R.vd_left()
                    time.sleep(1)
                    res, found, tries = probe(t, image, role, name)
                    rec = R.jl("treeprobe.jsonl", dict(test=t.name, situation=situation, cloaked_or_min=dict(iconic=bool(R.u.IsIconic(h)), on_current=vd.on_current(h) if vd else None), result=res, target_found=found, tries=tries))
                    print(t.name.ljust(11), situation.ljust(10), "found", found, "tries", tries, json.dumps(res)[:230], flush=True)
                    if situation == "desktop":
                        R.vd_right()
                finally:
                    t.close()
                    if anchor:
                        if situation == "desktop":
                            R.vd_close()
                        anchor.close()
    finally:
        R.notepad_restore()
        R.Web().kill()


main()
