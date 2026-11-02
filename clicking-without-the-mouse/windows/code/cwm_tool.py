"""Press and set through UI Automation, no mouse and no keyboard. One JSON line per command.

  press    <app> <role> <name>           find by role and name in the app's windows, then Invoke
  setvalue <app> <role> <name> <text>    ValuePattern.SetValue. Use name "" for the first of that role
  toggle   <app> <role> <name>           TogglePattern.Toggle
  read     <app> <role> <name>           state and text of one element
  save     <app>                         File > Save through the menu, for Notepad
  speed    <app> <role> <name> <n>       time n presses
  dump     <app>                         roles and names, for exploring test apps only

<app> is an image name such as Notepad.exe, or hwnd:NUMBER.
Options: --no-autofocus sets IUIAutomation2.AutoSetFocus = false, --title-has X limits to windows with X in the title.

Every action also records the pointer, the foreground window and the UIA focus before and after.
Text is reported only for elements it was told to look for.
"""
import ctypes
import ctypes.wintypes as W
import json
import sys
import time

sys.coinit_flags = 0  # multithreaded apartment: this tool owns no window
import comtypes  # noqa: E402
import comtypes.client  # noqa: E402
import psutil  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

u32 = ctypes.WinDLL("user32", use_last_error=True)
u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u32.EnumWindows.argtypes = [ENUM, W.LPARAM]
u32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
u32.GetForegroundWindow.restype = W.HWND
u32.IsWindowVisible.argtypes = [W.HWND]
u32.IsIconic.argtypes = [W.HWND]

ROLES = {"Button": 50000, "Calendar": 50001, "CheckBox": 50002, "ComboBox": 50003, "Edit": 50004, "Hyperlink": 50005, "Image": 50006, "ListItem": 50007, "List": 50008,
         "Menu": 50009, "MenuBar": 50010, "MenuItem": 50011, "ProgressBar": 50012, "RadioButton": 50013, "ScrollBar": 50014, "Slider": 50015, "Spinner": 50016, "StatusBar": 50017,
         "Tab": 50018, "TabItem": 50019, "Text": 50020, "ToolBar": 50021, "ToolTip": 50022, "Tree": 50023, "TreeItem": 50024, "Custom": 50025, "Group": 50026, "Thumb": 50027,
         "DataGrid": 50028, "DataItem": 50029, "Document": 50030, "SplitButton": 50031, "Window": 50032, "Pane": 50033, "Header": 50034, "HeaderItem": 50035, "Table": 50036, "TitleBar": 50037, "Separator": 50038, "SemanticZoom": 50039, "AppBar": 50040}
ROLE_NAME = {v: k for k, v in ROLES.items()}


def opt(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def text_of(h):
    b = ctypes.create_unicode_buffer(300)
    u32.GetWindowTextW(h, b, 300)
    return b.value


def class_of(h):
    b = ctypes.create_unicode_buffer(100)
    u32.GetClassNameW(h, b, 100)
    return b.value


def pid_of(h):
    d = W.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(d))
    return d.value


def image_of(pid):
    try:
        return psutil.Process(pid).name()
    except psutil.Error:
        return None


def top_windows():
    out = []

    def cb(h, _):
        out.append(h)
        return True

    u32.EnumWindows(ENUM(cb), 0)
    return out


def find_windows(app):
    """Every top-level window of the app, not just the frontmost. A packaged app's frame belongs to ApplicationFrameHost and holds its content only while it is not minimised."""
    if app.startswith("hwnd:"):
        return [int(app[5:])]
    title = opt("--title-has")
    pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == app.lower()}
    mine = [h for h in top_windows() if pid_of(h) in pids and class_of(h) not in ("IME", "MSCTFIME UI", "tooltips_class32") and (u32.IsWindowVisible(h) or class_of(h) == "Windows.UI.Core.CoreWindow")]
    frames = [h for h in top_windows() if class_of(h) == "ApplicationFrameWindow" and u32.IsWindowVisible(h)]
    want = {"calculatorapp.exe": "Calculator", "systemsettings.exe": "Settings"}.get(app.lower())
    if want:
        mine = [h for h in frames if want in text_of(h)] + mine
    if title:
        mine = [h for h in mine if title in text_of(h)]
    return mine


def uia_client():
    if "--no-autofocus" in sys.argv:
        ua = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
        ua.AutoSetFocus = False
        return ua
    return comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)


def state(ua, target_pids=()):
    """Pointer, foreground and focus. Names of unrelated apps are never recorded, only whether they are the target."""
    p = W.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    fg = u32.GetForegroundWindow()
    s = dict(pointer=[p.x, p.y], fg=int(fg or 0), fg_image=None, fg_is_target=False, focus=None)
    if fg:
        pid = pid_of(fg)
        s["fg_image"] = image_of(pid) if pid in target_pids else "other"
        s["fg_is_target"] = pid in target_pids
    try:
        e = ua.GetFocusedElement()
        pid = e.CurrentProcessId
        s["focus"] = dict(target=pid in target_pids, role=ROLE_NAME.get(e.CurrentControlType, e.CurrentControlType))
    except comtypes.COMError as x:
        s["focus"] = dict(err=hex(x.hresult & 0xFFFFFFFF))
    return s


def pattern(el, pid, iface):
    p = el.GetCurrentPattern(pid)
    return p.QueryInterface(iface) if p else None


def locate(ua, roots, role, name):
    cond = ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, ROLES[role])
    if opt("--id"):
        cond = ua.CreateAndCondition(cond, ua.CreatePropertyCondition(U.UIA_AutomationIdPropertyId, opt("--id")))
    if name:
        cond = ua.CreateAndCondition(cond, ua.CreatePropertyCondition(U.UIA_NamePropertyId, name))
    for h in roots:
        try:
            r = ua.ElementFromHandle(h)
            el = r.FindFirst(U.TreeScope_Descendants, cond)
        except comtypes.COMError:
            continue
        if el:
            return el, h
    return None, None


def locate_id(ua, roots, aid):
    cond = ua.CreatePropertyCondition(U.UIA_AutomationIdPropertyId, aid)
    for h in roots:
        try:
            el = ua.ElementFromHandle(h).FindFirst(U.TreeScope_Descendants, cond)
        except comtypes.COMError:
            continue
        if el:
            return el, h
    return None, None


def describe(el):
    d = dict(name=el.CurrentName, enabled=bool(el.CurrentIsEnabled), offscreen=bool(el.CurrentIsOffscreen))
    v = pattern(el, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    if v:
        d["value"] = v.CurrentValue
    t = pattern(el, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    if t:
        d["toggle"] = int(t.CurrentToggleState)
    return d


def emit(**k):
    print(json.dumps(k, ensure_ascii=False), flush=True)


def dump(ua, roots):
    for h in roots:
        emit(window=class_of(h), title=text_of(h)[:80], iconic=bool(u32.IsIconic(h)), hwnd=int(h))
        r = ua.ElementFromHandle(h)
        all_ = r.FindAll(U.TreeScope_Descendants, ua.CreateTrueCondition())
        for i in range(min(all_.Length, 500)):
            e = all_.GetElement(i)
            try:
                nm, ct, aid = e.CurrentName, e.CurrentControlType, e.CurrentAutomationId
                emit(role=ROLE_NAME.get(ct, ct), name=(nm or "")[:70], id=(aid or "")[:40])
            except comtypes.COMError:
                pass


def main():
    cmd = sys.argv[1]
    app = sys.argv[2]
    ua = uia_client()
    roots = find_windows(app)
    tgt = {pid_of(h) for h in roots}
    if app.startswith("hwnd:") is False:
        tgt |= {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == app.lower()}
    if "--also-pid" in sys.argv:
        tgt.add(int(opt("--also-pid")))
    if cmd == "dump":
        dump(ua, roots)
        return
    if cmd == "save":
        return save(ua, roots, tgt, "Save")
    if cmd == "menu":
        return save(ua, roots, tgt, sys.argv[3])
    role, name = sys.argv[3], sys.argv[4]
    t0 = time.perf_counter()
    el, h = locate(ua, roots, role, name)
    find_ms = (time.perf_counter() - t0) * 1000
    if el is None:
        emit(cmd=cmd, ok=False, stage="find", roots=len(roots), find_ms=round(find_ms, 1), classes=[class_of(x) for x in roots])
        return
    via = class_of(h)
    if cmd == "read":
        emit(cmd=cmd, ok=True, via=via, find_ms=round(find_ms, 1), **describe(el))
        return
    if cmd == "speed":
        ip = pattern(el, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
        clear, _ = locate(ua, roots, "Button", "Clear")
        cp = pattern(clear, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern) if clear else None
        disp, _ = locate_id(ua, roots, "CalculatorResults")
        times, blocks = [], []
        before = state(ua, tgt)
        for i in range(int(sys.argv[5])):
            t = time.perf_counter()
            ip.Invoke()
            times.append(round((time.perf_counter() - t) * 1000, 2))
            if (i + 1) % 15 == 0 and cp:
                # untimed: Calculator stops at 16 digits, so read the block, then clear
                time.sleep(0.25)
                blocks.append(sum(ch == "7" for ch in (disp.CurrentName or "")))
                cp.Invoke()
                time.sleep(0.1)
        time.sleep(0.25)
        blocks.append(sum(ch == "7" for ch in (disp.CurrentName or "")) if disp else None)
        emit(cmd=cmd, ok=True, via=via, times=times, sevens_seen_per_block=blocks, before=before, after=state(ua, tgt))
        return
    before = state(ua, tgt)
    desc_before = describe(el)
    t = time.perf_counter()
    try:
        if cmd == "press":
            ip = pattern(el, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
            if not ip:
                emit(cmd=cmd, ok=False, stage="pattern", err="no Invoke", via=via)
                return
            ip.Invoke()
        elif cmd == "setvalue":
            vp = pattern(el, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
            if not vp:
                emit(cmd=cmd, ok=False, stage="pattern", err="no Value", via=via)
                return
            vp.SetValue(sys.argv[5])
        elif cmd == "toggle":
            tp = pattern(el, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
            if not tp:
                emit(cmd=cmd, ok=False, stage="pattern", err="no Toggle", via=via)
                return
            tp.Toggle()
    except comtypes.COMError as x:
        emit(cmd=cmd, ok=False, stage="call", hr=hex(x.hresult & 0xFFFFFFFF), call_ms=round((time.perf_counter() - t) * 1000, 1), via=via, before=before, after=state(ua, tgt))
        return
    call_ms = (time.perf_counter() - t) * 1000
    time.sleep(float(opt("--settle", "0.5")))
    try:
        d = describe(el)
    except comtypes.COMError:
        d = None
    emit(cmd=cmd, ok=True, via=via, find_ms=round(find_ms, 1), call_ms=round(call_ms, 1), before=before, after=state(ua, tgt), element_before=desc_before, element_after=d)


def save(ua, roots, tgt, item_name):
    """File > item, through the menu. No keyboard."""
    before = state(ua, tgt)
    t = time.perf_counter()
    menu, h = locate(ua, roots, "MenuItem", "File")
    if menu is None:
        emit(cmd="save", ok=False, stage="find File", roots=len(roots))
        return
    try:
        ec = pattern(menu, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
        if ec:
            ec.Expand()
        else:
            pattern(menu, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
        item = None
        for _ in range(40):
            time.sleep(0.1)
            r = ua.ElementFromHandle(h)
            cond = ua.CreateAndCondition(ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, ROLES["MenuItem"]), ua.CreatePropertyCondition(U.UIA_NamePropertyId, item_name))
            item = r.FindFirst(U.TreeScope_Descendants, cond)
            if not item:
                # a menu popup can be its own top-level window
                item, _ = locate(ua, find_windows(sys.argv[2]), "MenuItem", item_name)
            if item:
                break
        if not item:
            emit(cmd="save", ok=False, stage="find " + item_name, before=before, after=state(ua, tgt))
            return
        pattern(item, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
    except comtypes.COMError as x:
        emit(cmd="save", ok=False, stage="call", hr=hex(x.hresult & 0xFFFFFFFF), before=before, after=state(ua, tgt))
        return
    ms = (time.perf_counter() - t) * 1000
    time.sleep(float(opt("--settle", "0.5")))
    emit(cmd="save", ok=True, call_ms=round(ms, 1), before=before, after=state(ua, tgt))


if __name__ == "__main__":
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        main()
    except Exception as e:  # noqa: BLE001  the failure is the result
        emit(ok=False, stage="exception", err=repr(e)[:400])
