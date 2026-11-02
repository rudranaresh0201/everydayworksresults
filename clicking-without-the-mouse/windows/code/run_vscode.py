"""Electron silent no-ops: press real buttons in a scratch VS Code profile, in front and behind, and see whether the tree changes.

Uses the private copy from the hidden-desktop round and a throwaway profile. The tabs in VS Code's activity bar have no Invoke, so they are selected instead.
"""
import json
import os
import subprocess
import time

import run_cwm as R

CHILD = r'''
import hashlib, json, sys, time
sys.coinit_flags = 0
import ctypes, comtypes, comtypes.client
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U
comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
ua = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
ua.AutoSetFocus = False
h = int(sys.argv[1])
SKIP = ("close", "maximize", "minimize", "restore", "account", "manage", "sign", "log in", "login", "copilot", "chat", "clone", "remote", "github", "install", "publish", "open", "new ", "extension", "update", "feedback")

def root(): return ua.ElementFromHandle(h)

def sig():
    a = root().FindAll(U.TreeScope_Descendants, ua.CreateTrueCondition())
    parts = []
    for i in range(a.Length):
        e = a.GetElement(i)
        try:
            parts.append(str(e.CurrentControlType) + "|" + (e.CurrentName or "") + "|" + str(e.CurrentIsOffscreen))
        except comtypes.COMError:
            pass
    return a.Length, hashlib.sha1("\n".join(parts).encode("utf8", "replace")).hexdigest()[:12]

out = []
buttons = root().FindAll(U.TreeScope_Descendants, ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50000))
names = []
for i in range(buttons.Length):
    try:
        names.append(buttons.GetElement(i).CurrentName or "")
    except comtypes.COMError:
        pass
names = [n for n in dict.fromkeys(names) if n and not any(s in n.lower() for s in SKIP)][:12]
for n in names:
    c = ua.CreateAndCondition(ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50000), ua.CreatePropertyCondition(U.UIA_NamePropertyId, n))
    el = root().FindFirst(U.TreeScope_Descendants, c)
    if not el:
        out.append(dict(kind="button", name=n, ok=False, stage="gone")); continue
    p = el.GetCurrentPattern(U.UIA_InvokePatternId)
    if not p:
        out.append(dict(kind="button", name=n, ok=False, stage="no Invoke")); continue
    before = sig()
    try:
        p.QueryInterface(U.IUIAutomationInvokePattern).Invoke()
        ok = True; hr = None
    except comtypes.COMError as x:
        ok = False; hr = hex(x.hresult & 0xFFFFFFFF)
    time.sleep(1.2)
    after = sig()
    out.append(dict(kind="button", name=n, ok=ok, hr=hr, nodes=[before[0], after[0]], changed=before != after))
for n in ("Search (Ctrl+Shift+F)", "Explorer (Ctrl+Shift+E)"):
    c = ua.CreateAndCondition(ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50019), ua.CreatePropertyCondition(U.UIA_NamePropertyId, n))
    el = root().FindFirst(U.TreeScope_Descendants, c)
    if not el:
        out.append(dict(kind="tab", name=n, ok=False, stage="gone")); continue
    pats = {k: bool(el.GetCurrentPattern(v)) for k, v in (("Invoke", U.UIA_InvokePatternId), ("SelectionItem", U.UIA_SelectionItemPatternId), ("Toggle", U.UIA_TogglePatternId), ("ExpandCollapse", U.UIA_ExpandCollapsePatternId), ("LegacyIAccessible", U.UIA_LegacyIAccessiblePatternId))}
    before = sig()
    try:
        if pats["SelectionItem"]:
            el.GetCurrentPattern(U.UIA_SelectionItemPatternId).QueryInterface(U.IUIAutomationSelectionItemPattern).Select(); via = "SelectionItem"
        else:
            el.GetCurrentPattern(U.UIA_LegacyIAccessiblePatternId).QueryInterface(U.IUIAutomationLegacyIAccessiblePattern).DoDefaultAction(); via = "LegacyIAccessible"
        ok = True; hr = None
    except comtypes.COMError as x:
        ok = False; hr = hex(x.hresult & 0xFFFFFFFF); via = None
    time.sleep(1.5)
    after = sig()
    out.append(dict(kind="tab", name=n, patterns=pats, via=via, ok=ok, hr=hr, nodes=[before[0], after[0]], changed=before != after))
print(json.dumps(out))
'''

code = os.path.join(R.HERE, "..", "whd", "vscode-copy", "Code.exe")
R.prepare()
path = os.path.join(R.ROOT, "vs_child.py")
with open(path, "w") as f:
    f.write(CHILD)
for situation in ("front", "behind"):
    prof = os.path.join(R.ROOT, f"code-profile-{situation}")
    p = subprocess.Popen([code, f"--user-data-dir={prof}", f"--extensions-dir={prof}-ext", "--force-renderer-accessibility", "--disable-gpu", "--new-window", "--skip-welcome", "--skip-release-notes", "--disable-workspace-trust"], creationflags=R.NO_WIN)
    h = R.wait_window(lambda h: R.klass(h) == "Chrome_WidgetWin_1" and "Visual Studio Code" in R.title(h) and prof.lower() in " ".join(R._cmd(R.pid_of(h))).lower(), 40)
    cover = None
    try:
        if not h:
            R.jl("vscode.jsonl", dict(situation=situation, window=False))
            print(situation, "no window", flush=True)
            continue
        time.sleep(8)
        if situation == "behind":
            cover = R.Cover()
            R.force_fg(h)
            R.force_fg(cover.h)
        else:
            R.force_fg(h)
        time.sleep(1)
        ptr = R.pointer()
        fg = R.u.GetForegroundWindow()
        r = subprocess.run([R.PY, path, str(int(h))], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=120, creationflags=R.NO_WIN)
        rows = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else []
        R.jl("vscode.jsonl", dict(situation=situation, window=True, rows=rows, stderr=r.stderr[-200:], pointer_moved=ptr != R.pointer(), foreground_changed=fg != R.u.GetForegroundWindow()))
        print(situation, "pointer moved", ptr != R.pointer(), "foreground changed", fg != R.u.GetForegroundWindow(), r.stderr[-150:], flush=True)
        for x in rows:
            print("  ", x.get("kind"), (x.get("name") or "")[:40].ljust(40), "ok", x.get("ok"), x.get("stage") or x.get("hr") or "", "nodes", x.get("nodes"), "changed", x.get("changed"), x.get("via") or "", flush=True)
    finally:
        if cover:
            cover.close()
        for q in R.psutil.process_iter(["name", "cmdline"]):
            try:
                if (q.info["name"] or "").lower() == "code.exe" and any("cwm-test" in a for a in (q.info["cmdline"] or [])):
                    q.kill()
            except R.psutil.Error:
                pass
        time.sleep(1)
