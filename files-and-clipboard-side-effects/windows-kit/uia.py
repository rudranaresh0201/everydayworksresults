"""UI Automation from Python (comtypes), the calls the spec names for Windows menus:
ExpandCollapse.Expand, Invoke.Invoke, SelectionItem.Select, SetFocus, IUIAutomationElement3.ShowContextMenu,
and the AcceleratorKey / AccessKey properties. Based on clicking-without-the-mouse/windows/code/cwm_tool.py,
which ran on this laptop. Nothing here moves the pointer or types.
"""
import sys
import time

sys.coinit_flags = 0  # multithreaded apartment
import comtypes  # noqa: E402
import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

import wapps as A  # noqa: E402

ROLES = {"Button": 50000, "CheckBox": 50002, "ComboBox": 50003, "Edit": 50004, "Hyperlink": 50005, "ListItem": 50007, "List": 50008,
         "Menu": 50009, "MenuBar": 50010, "MenuItem": 50011, "RadioButton": 50013, "Tab": 50018, "TabItem": 50019, "Text": 50020,
         "ToolBar": 50021, "Tree": 50023, "TreeItem": 50024, "Custom": 50025, "Group": 50026, "DataGrid": 50028, "DataItem": 50029,
         "Document": 50030, "SplitButton": 50031, "Window": 50032, "Pane": 50033, "Table": 50036, "TitleBar": 50037}
ROLE_NAME = {v: k for k, v in ROLES.items()}
STATE_SYSTEM_DEFAULT = 0x100
STATE_SYSTEM_FOCUSED = 0x4

_ua = None


def ua():
    global _ua
    if _ua is None:
        _ua = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
        _ua.AutoSetFocus = False  # clicking-without-the-mouse F-finding: the default moves focus as a side effect
    return _ua


def hr(e):
    return hex(e.hresult & 0xFFFFFFFF) if isinstance(e, comtypes.COMError) else repr(e)[:200]


def from_hwnd(h):
    return ua().ElementFromHandle(h)


def norm(s):
    """Menu names compared without &, trailing dots or the ellipsis character, case-insensitive."""
    return (s or "").replace("&", "").replace("…", "").rstrip(".").strip().lower()


def all_of(root, role=None):
    cond = ua().CreatePropertyCondition(U.UIA_ControlTypePropertyId, ROLES[role]) if role else ua().CreateTrueCondition()
    try:
        arr = root.FindAll(U.TreeScope_Descendants, cond)
    except comtypes.COMError:
        return []
    return [arr.GetElement(i) for i in range(arr.Length)]


def find(root, role, name, exact=False):
    for e in all_of(root, role):
        try:
            n = e.CurrentName
        except comtypes.COMError:
            continue
        if (n == name) if exact else (norm(n) == norm(name)):
            return e
    return None


def find_in_pids(pids, role, name, also_desktop_popups=True):
    """Look in every top-level window of these processes, plus Win32 popup menus (#32768), which are
    separate top-level windows while a menu is open."""
    for h in A.windows():
        if A.pid_of(h) in pids or (also_desktop_popups and A.klass(h) == "#32768"):
            try:
                e = find(from_hwnd(h), role, name)
            except comtypes.COMError:
                e = None
            if e is not None:
                return e, h
    return None, None


def wait_find(pids, role, name, timeout=5.0):
    t = time.perf_counter()
    end = t + timeout
    while time.perf_counter() < end:
        e, h = find_in_pids(pids, role, name)
        if e is not None:
            return e, round((time.perf_counter() - t) * 1000, 1)
        time.sleep(0.05)
    return None, None


def pat(e, pid, iface):
    try:
        p = e.GetCurrentPattern(pid)
    except comtypes.COMError:
        return None
    return p.QueryInterface(iface) if p else None


def patterns(e):
    have = []
    for name, pid in (("Invoke", U.UIA_InvokePatternId), ("ExpandCollapse", U.UIA_ExpandCollapsePatternId), ("SelectionItem", U.UIA_SelectionItemPatternId),
                      ("Selection", U.UIA_SelectionPatternId), ("Toggle", U.UIA_TogglePatternId), ("Value", U.UIA_ValuePatternId),
                      ("LegacyIAccessible", U.UIA_LegacyIAccessiblePatternId)):
        try:
            if e.GetCurrentPattern(pid):
                have.append(name)
        except comtypes.COMError:
            pass
    return have


def info(e):
    d = {}
    for k, f in (("name", lambda: e.CurrentName), ("role", lambda: ROLE_NAME.get(e.CurrentControlType, e.CurrentControlType)),
                 ("accel", lambda: e.CurrentAcceleratorKey), ("access", lambda: e.CurrentAccessKey), ("offscreen", lambda: bool(e.CurrentIsOffscreen)),
                 ("enabled", lambda: bool(e.CurrentIsEnabled)), ("framework", lambda: e.CurrentFrameworkId), ("class", lambda: e.CurrentClassName)):
        try:
            d[k] = f()
        except comtypes.COMError as x:
            d[k] = None
            d.setdefault("errs", []).append(k + ":" + hr(x))
    la = pat(e, U.UIA_LegacyIAccessiblePatternId, U.IUIAutomationLegacyIAccessiblePattern)
    if la:
        try:
            d["legacy_state"] = la.CurrentState
            d["legacy_default_action"] = la.CurrentDefaultAction
            d["legacy_shortcut"] = la.CurrentKeyboardShortcut
        except comtypes.COMError:
            pass
    return d


def expand(e):
    p = pat(e, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    if p:
        p.Expand()
        return "ExpandCollapse.Expand"
    p = pat(e, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
    if p:
        p.Invoke()
        return "Invoke"
    la = pat(e, U.UIA_LegacyIAccessiblePatternId, U.IUIAutomationLegacyIAccessiblePattern)
    if la:
        la.DoDefaultAction()
        return "LegacyIAccessible.DoDefaultAction"
    return None


def collapse(e):
    p = pat(e, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    if p:
        try:
            p.Collapse()
            return True
        except comtypes.COMError:
            return False
    return False


def invoke(e):
    p = pat(e, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
    if p:
        p.Invoke()
        return "Invoke"
    p = pat(e, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
    if p:
        p.Select()
        return "SelectionItem.Select"
    p = pat(e, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    if p:
        p.Toggle()
        return "Toggle"
    la = pat(e, U.UIA_LegacyIAccessiblePatternId, U.IUIAutomationLegacyIAccessiblePattern)
    if la:
        la.DoDefaultAction()
        return "LegacyIAccessible.DoDefaultAction"
    return None


def select(e):
    p = pat(e, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
    if p:
        p.Select()
        return "SelectionItem.Select"
    return None


def show_context_menu(e):
    """IUIAutomationElement3::ShowContextMenu (Windows 8.1+). The nearest thing UIA has to a right-click."""
    try:
        e3 = e.QueryInterface(U.IUIAutomationElement3)
    except (comtypes.COMError, AttributeError) as x:
        return None, "no IUIAutomationElement3: " + hr(x)
    try:
        e3.ShowContextMenu()
        return "ShowContextMenu", None
    except comtypes.COMError as x:
        return None, hr(x)


def set_focus(e):
    e.SetFocus()
    return "SetFocus"


def focused():
    try:
        return info(ua().GetFocusedElement())
    except comtypes.COMError as x:
        return {"err": hr(x)}


def present_before(pids, role, name):
    e, _ = find_in_pids(pids, role, name, also_desktop_popups=False)
    if e is None:
        return False
    try:
        return {"offscreen": bool(e.CurrentIsOffscreen)}
    except comtypes.COMError:
        return True
