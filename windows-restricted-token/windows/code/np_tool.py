"""Drive one Notepad window through UI Automation, never the keyboard. One JSON line per command.

  np_tool has  --hwnd H --text T     is T in the document?
  np_tool save --hwnd H --text T     put T in the document, then File > Save
Prints only what it was told to look for, plus control counts.
"""
import ctypes
import json
import sys
import time

sys.coinit_flags = 0
import comtypes  # noqa: E402
import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


def arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d


hwnd = int(arg("--hwnd"))
u32 = ctypes.WinDLL("user32", use_last_error=True)
u32.FindWindowExW.restype = ctypes.c_void_p
u32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
u32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
u32.SendMessageTimeoutW.restype = ctypes.c_size_t
u32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t]
classic = u32.FindWindowExW(hwnd, None, "Edit", None)
if classic:
    # the old Win32 Notepad: a plain edit control and a menu command, no keyboard needed
    res = ctypes.c_size_t()
    if sys.argv[1] == "has":
        buf = ctypes.create_unicode_buffer(4096)
        u32.SendMessageTimeoutW(classic, 0x0D, 4096, ctypes.cast(buf, ctypes.c_wchar_p), 2, 5000, ctypes.byref(res))
        print(json.dumps(dict(cmd="has", ok=arg("--text") in buf.value, via="win32")))
    else:
        u32.SendMessageTimeoutW(classic, 0x0C, 0, arg("--text"), 2, 5000, ctypes.byref(res))
        ok = bool(u32.PostMessageW(hwnd, 0x111, 3, 0))  # WM_COMMAND, File > Save
        print(json.dumps(dict(cmd="save", ok=ok, via="win32")))
    sys.exit()
comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
ua = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
ua.AutoSetFocus = False
root = None
for _try in range(10):
    try:
        root = ua.ElementFromHandle(hwnd)
        break
    except comtypes.COMError:
        time.sleep(0.5)
if root is None:
    print(json.dumps(dict(cmd=sys.argv[1], ok=False, why="UIA could not attach")))
    sys.exit()
T = U.TreeScope_Descendants


def find(ctype, name=None, scope=root):
    c = ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, ctype)
    if name:
        c = ua.CreateAndCondition(c, ua.CreatePropertyCondition(U.UIA_NamePropertyId, name))
    return scope.FindFirst(T, c)


def doc():
    for ct in (U.UIA_DocumentControlTypeId, U.UIA_EditControlTypeId):
        e = find(ct)
        if e:
            return e
    return None


def pattern(e, pid, iface):
    p = e.GetCurrentPattern(pid)
    return p.QueryInterface(iface) if p else None


def text_of(e):
    tp = pattern(e, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
    if tp:
        return tp.DocumentRange.GetText(-1)
    vp = pattern(e, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    return vp.CurrentValue if vp else ""


cmd = sys.argv[1]
d = doc()
if not d:
    print(json.dumps(dict(cmd=cmd, ok=False, why="no document control")))
    sys.exit()
if cmd == "has":
    print(json.dumps(dict(cmd=cmd, ok=arg("--text") in text_of(d))))
elif cmd == "save":
    vp = pattern(d, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    if not vp:
        print(json.dumps(dict(cmd=cmd, ok=False, why="no value pattern")))
        sys.exit()
    vp.SetValue(arg("--text"))
    time.sleep(0.3)
    menu = find(U.UIA_MenuItemControlTypeId, "File")
    if not menu:
        print(json.dumps(dict(cmd=cmd, ok=False, why="no File menu")))
        sys.exit()
    ec = pattern(menu, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    if ec:
        ec.Expand()
    else:
        pattern(menu, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
    item = None
    for _ in range(30):
        time.sleep(0.1)
        item = find(U.UIA_MenuItemControlTypeId, "Save")
        if item:
            break
    if not item:
        print(json.dumps(dict(cmd=cmd, ok=False, why="no Save item")))
        sys.exit()
    pattern(item, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
    print(json.dumps(dict(cmd=cmd, ok=True)))
