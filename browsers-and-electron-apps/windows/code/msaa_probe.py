"""MSAA reader: python -I msaa_probe.py HWND MARKER  -> one JSON line.

AccessibleObjectFromWindow(hwnd, OBJID_CLIENT) and AccessibleChildren, the
IAccessible route (what NVDA and older screen readers use for Chromium).
Counts every object (simple child ids too), looks for a name starting with MARKER.
"""
import ctypes
import json
import sys
import time

import comtypes
import comtypes.client
from comtypes.automation import VARIANT, VT_DISPATCH, VT_I4

comtypes.client.GetModule("oleacc.dll")
from comtypes.gen.Accessibility import IAccessible  # noqa: E402

oleacc = ctypes.oledll.oleacc
OBJID_CLIENT = -4
MAX_NODES = 20000


def main():
    hwnd, marker = int(sys.argv[1]), sys.argv[2]
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    t = time.perf_counter()
    root = ctypes.POINTER(IAccessible)()
    try:
        oleacc.AccessibleObjectFromWindow(hwnd, ctypes.c_long(OBJID_CLIENT).value & 0xFFFFFFFF, ctypes.byref(IAccessible._iid_), ctypes.byref(root))
    except OSError as e:
        print(json.dumps({"reader": "msaa", "ok": False, "why": str(e)}))
        return
    count, found, errors, doc_desc = 0, False, 0, 0
    roles, biggest = {}, (0, 0, "")  # (accChildCount, role, name) of the node reporting most children
    stack = [(root, 0, False)]
    while stack and count < MAX_NODES:
        acc, cid, in_doc = stack.pop()
        count += 1
        if in_doc:
            doc_desc += 1
        try:
            name = acc.accName(cid) or ""
            role = acc.accRole(cid)
        except Exception:
            errors += 1
            continue
        roles[role] = roles.get(role, 0) + 1 if isinstance(role, int) else roles.get(role, 0)
        if name.startswith(marker):
            found = True
        is_doc = role == 15  # ROLE_SYSTEM_DOCUMENT
        if cid != 0:
            continue
        try:
            n = acc.accChildCount
        except Exception:
            errors += 1
            continue
        if n > biggest[0]:
            biggest = (n, role, name[:60])
        if n <= 0:
            continue
        n = min(n, MAX_NODES)
        arr = (VARIANT * n)()
        got = ctypes.c_long()
        try:
            oleacc.AccessibleChildren(acc, 0, n, arr, ctypes.byref(got))
        except OSError:
            errors += 1
            continue
        for i in range(got.value):
            v = arr[i]
            if v.vt == VT_DISPATCH and v.value is not None:
                try:
                    stack.append((v.value.QueryInterface(IAccessible), 0, in_doc or is_doc))
                except Exception:
                    errors += 1
            elif v.vt == VT_I4:
                stack.append((acc, v.value, in_doc or is_doc))
    print(json.dumps({"reader": "msaa", "ok": True, "nodes": count, "walk_ms": round((time.perf_counter() - t) * 1000, 1),
                      "web_doc_descendants": doc_desc, "marker_found": found, "errors": errors,
                      "most_children": biggest, "roles": {str(k): v for k, v in sorted(roles.items(), key=lambda x: -x[1])[:12]}}))


if __name__ == "__main__":
    main()
