"""UI Automation from one of three contexts (see whdlib.run_tool). One JSON line per result.

  uia_tool dump     --hwnd H [--n 11]
  uia_tool setvalue --hwnd H --types Document,Edit --text T [--name-has X]
  uia_tool has      --hwnd H --text T            is T in any Name, Value or TextPattern text?
  uia_tool press    --hwnd H --name N [--types MenuItem,Button]
  uia_tool value    --hwnd H --types Edit        length only: never prints text

Privacy: prints counts, control types and the names of targets it was told to look for.
It never prints other names or values.

The worker thread attaches (--attach) before COM starts on it, because COM's single-thread
apartment makes a hidden window, and SetThreadDesktop refuses a thread that owns a window.
This runs COM in the multithreaded apartment, which makes none.
"""
import ctypes
import ctypes.wintypes as W
import json
import sys
import threading
import time

sys.coinit_flags = 0  # COINIT_MULTITHREADED, before comtypes is imported
import comtypes  # noqa: E402
import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.OpenDesktopW.restype = W.HANDLE
user32.OpenDesktopW.argtypes = [W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD]
user32.SetThreadDesktop.argtypes = [W.HANDLE]
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

TYPES = {"Button": 50000, "Edit": 50004, "MenuItem": 50011, "Document": 50030, "Text": 50020, "ComboBox": 50003,
         "TabItem": 50019, "ListItem": 50007, "Custom": 50025, "Pane": 50033, "Menu": 50009, "Table": 50036, "DataGrid": 50028,
         "List": 50008, "Tree": 50023, "SplitButton": 50031, "AppBar": 50040}
NODE_CAP, CHILD_CAP, TIME_CAP = 20000, 300, 40.0


def arg(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def emit(**kw):
    print(json.dumps(kw, ensure_ascii=False), flush=True)


def walk(root, walker, visit=None):
    """Depth-first over the raw view. Tables' children are capped (Calc claims a million)."""
    count, types, capped = 0, {}, False
    t_end = time.time() + TIME_CAP
    stack = [root]
    while stack:
        el = stack.pop()
        count += 1
        try:
            ct = el.CurrentControlType
        except comtypes.COMError:
            continue
        types[ct] = types.get(ct, 0) + 1
        if visit and visit(el, ct):
            return count, types, capped, True
        if count >= NODE_CAP or time.time() > t_end:
            capped = True
            break
        n = 0
        try:
            c = walker.GetFirstChildElement(el)
            while c:
                stack.append(c)
                n += 1
                if n >= CHILD_CAP:
                    capped = True
                    break
                c = walker.GetNextSiblingElement(c)
        except comtypes.COMError:
            pass
    return count, types, capped, False


def get_pattern(el, pid, iface):
    try:
        p = el.GetCurrentPattern(pid)
    except comtypes.COMError:
        return None
    if not p:
        return None
    try:
        return p.QueryInterface(iface)
    except comtypes.COMError:
        return None


def texts(el):
    out = []
    try:
        out.append(el.CurrentName or "")
    except comtypes.COMError:
        pass
    v = get_pattern(el, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    if v:
        try:
            out.append(v.CurrentValue or "")
        except comtypes.COMError:
            pass
    t = get_pattern(el, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
    if t:
        try:
            out.append(t.DocumentRange.GetText(100000) or "")
        except comtypes.COMError:
            pass
    return out


def work():
    cmd = sys.argv[1]
    h = int(arg("--hwnd"))
    uia = comtypes.client.CreateObject(U.CUIAutomation8._reg_clsid_ if "--no-autofocus" in sys.argv else U.CUIAutomation._reg_clsid_, interface=U.IUIAutomation)
    if "--no-autofocus" in sys.argv:
        # IUIAutomation2.AutoSetFocus: pattern calls stop trying to focus the target first
        uia = uia.QueryInterface(U.IUIAutomation2)
        uia.AutoSetFocus = False
    walker = uia.RawViewWalker
    t0 = time.perf_counter()
    try:
        root = uia.ElementFromHandle(h)
    except comtypes.COMError as e:
        emit(ok=False, stage="ElementFromHandle", hr=hex(e.hresult & 0xFFFFFFFF), ms=round((time.perf_counter() - t0) * 1000, 1))
        return
    if not root:
        emit(ok=False, stage="ElementFromHandle", err="null")
        return

    if cmd == "dump":
        for i in range(int(arg("--n", "11"))):
            t = time.perf_counter()
            count, types, capped, _ = walk(root, walker)
            ms = (time.perf_counter() - t) * 1000
            emit(ok=True, i=i, nodes=count, ms=round(ms, 1), capped=capped, types={k: v for k, v in sorted(types.items())} if i == 0 else None)
        return

    if cmd == "has":
        token = arg("--text")
        found = {}

        def visit(el, ct):
            for s in texts(el):
                if token in s:
                    found["hit"] = ct
                    return True
            return False

        count, _, capped, hit = walk(root, walker, visit)
        emit(ok=True, found=hit, nodes=count, capped=capped, control_type=found.get("hit"))
        return

    if cmd == "setvalue":
        token = arg("--text")
        want = {TYPES[t] for t in arg("--types", "Document,Edit").split(",")}
        name_has = arg("--name-has")
        target = {}

        def visit(el, ct):
            if ct not in want:
                return False
            if name_has and name_has not in (el.CurrentName or ""):
                return False
            target["el"], target["ct"] = el, ct
            return True

        walk(root, walker, visit)
        el = target.get("el")
        if not el:
            emit(ok=False, stage="find", err="no element of those types")
            return
        v = get_pattern(el, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
        pats = [n for n, p in (("Value", U.UIA_ValuePatternId), ("Text", U.UIA_TextPatternId), ("Invoke", U.UIA_InvokePatternId)) if el.GetCurrentPropertyValue({"Value": U.UIA_IsValuePatternAvailablePropertyId, "Text": U.UIA_IsTextPatternAvailablePropertyId, "Invoke": U.UIA_IsInvokePatternAvailablePropertyId}[n])]
        if not v:
            emit(ok=False, stage="pattern", err="no ValuePattern", control_type=target["ct"], patterns=pats)
            return
        t = time.perf_counter()
        try:
            v.SetValue(token)
        except comtypes.COMError as e:
            emit(ok=False, stage="SetValue", hr=hex(e.hresult & 0xFFFFFFFF), control_type=target["ct"], patterns=pats)
            return
        ms = (time.perf_counter() - t) * 1000
        time.sleep(0.15)
        back = any(token in s for s in texts(el))
        emit(ok=True, set_ms=round(ms, 1), readback=back, control_type=target["ct"], patterns=pats)
        return

    if cmd == "press":
        name = arg("--name")
        want = {TYPES[t] for t in arg("--types", "MenuItem,Button").split(",")}
        target = {}

        def visit(el, ct):
            if ct in want and (el.CurrentName or "") == name:
                target["el"], target["ct"] = el, ct
                return True
            return False

        before, _, _, _ = walk(root, walker, visit)
        el = target.get("el")
        if not el:
            emit(ok=False, stage="find", err=f"no element named {name}")
            return
        used = None
        t_call = time.perf_counter()
        e_ = get_pattern(el, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
        i_ = get_pattern(el, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
        try:
            if e_:
                e_.Expand()
                used = "ExpandCollapse"
            elif i_:
                i_.Invoke()
                used = "Invoke"
            else:
                emit(ok=False, stage="pattern", err="neither pattern", control_type=target["ct"])
                return
        except comtypes.COMError as e:
            emit(ok=False, stage=used or "call", hr=hex(e.hresult & 0xFFFFFFFF))
            return
        call_ms = (time.perf_counter() - t_call) * 1000
        time.sleep(float(arg("--settle", "0.8")))
        after, _, _, _ = walk(root, walker)
        emit(ok=True, pattern=used, control_type=target["ct"], nodes_before=before, nodes_after=after, call_ms=round(call_ms, 1))
        return


def body():
    try:
        name = arg("--attach")
        if name:
            d = user32.OpenDesktopW(name, 0, False, 0x10000000)
            if not d or not user32.SetThreadDesktop(d):
                emit(ok=False, stage="attach", err=ctypes.get_last_error())
                return
        ctypes.oledll.ole32.CoInitializeEx(None, 0)
        work()
    except Exception as e:  # noqa: BLE001  the error is the finding
        emit(ok=False, stage="exception", err=repr(e)[:400])


t = threading.Thread(target=body)
t.start()
t.join()
