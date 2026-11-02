"""Shared counter for the tree checks: runs a small UIA child and returns what it sees through the handles and the desktop root."""
import json
import os
import subprocess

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
out = {}
for h in hwnds:
    try:
        e = ua.ElementFromHandle(h)
        out[str(h)] = dict(descendants=e.FindAll(U.TreeScope_Descendants, ua.CreateTrueCondition()).Length, target=bool(e.FindFirst(U.TreeScope_Descendants, want)))
    except Exception as x:
        out[str(h)] = dict(err=repr(x)[:80])
print(json.dumps(out))
'''


def count(t, image, role, name):
    path = os.path.join(R.ROOT, "tp2_child.py")
    with open(path, "w") as f:
        f.write(CHILD)
    pids = [R.pid_of(t.h)] if image == "chrome.exe" else [p.pid for p in R.psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == image.lower()]
    hs = [t.h] + [h for h in R.windows() if R.pid_of(h) in pids and R.klass(h) == "Windows.UI.Core.CoreWindow" and h != t.h]
    r = subprocess.run([R.PY, path, ",".join(str(int(x)) for x in hs), str(pids[0] if pids else 0), str(role), name], capture_output=True, text=True, timeout=60, creationflags=R.NO_WIN)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return dict(err=r.stderr[-200:])
    return {R.klass(int(k)): v for k, v in out.items()}
