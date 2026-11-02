"""Hidden desktop: can a confined program start on it, and can it reach the user's desktop from there?

Created with direct API calls. The driver checks the desktop is alive before and after every launch, so a
start failure cannot be blamed on a desktop that had already gone.
"""
import ctypes
import ctypes.wintypes as W
import json
import os

from wrtlib import *
import run_apps as A

u = ctypes.WinDLL("user32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
u.CreateDesktopW.restype = W.HANDLE
u.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPVOID, W.DWORD, W.DWORD, W.LPVOID]
u.CloseDesktop.argtypes = [W.HANDLE]
u.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD)]
adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [W.LPCWSTR, W.DWORD, ctypes.POINTER(W.LPVOID), W.LPVOID]


class SA(ctypes.Structure):
    _fields_ = [("nLength", W.DWORD), ("lpSecurityDescriptor", W.LPVOID), ("bInheritHandle", W.BOOL)]


GRANT = ["S-1-5-32-545", "S-1-1-0", "S-1-5-12", A_SID]


def sddl(grants, low):
    s = ""
    if grants:
        s += "D:" + "".join(f"(A;;GA;;;{x})" for x in [A.me_sid(), "S-1-5-18"] + GRANT)
    if low:
        s += "S:(ML;;NW;;;LW)"
    return s


def create(name, grants, low):
    sa = None
    text = sddl(grants, low)
    if text:
        psd = W.LPVOID()
        if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, ctypes.byref(psd), None):
            raise OSError(ctypes.get_last_error(), "sddl " + text)
        sa = SA(ctypes.sizeof(SA), psd, False)
    h = u.CreateDesktopW(name, None, None, 0, 0x000F01FF, ctypes.byref(sa) if sa else None)
    if not h:
        raise OSError(ctypes.get_last_error(), "CreateDesktopW")
    return h


def alive(h, name):
    b = ctypes.create_unicode_buffer(200)
    n = W.DWORD()
    return bool(u.GetUserObjectInformationW(h, 2, b, ctypes.sizeof(b), ctypes.byref(n))) and b.value == name


def main():
    snapshot_protected()
    out = os.path.join(OUT, "desktop.jsonl")
    i = 0
    for rc in ("R0", "L", "X2", "X2M", "X4D", "X4DM", "XA", "XAL"):
        for grants, low in ((False, False), (True, False), (False, True), (True, True)):
            i += 1
            name = f"wrt-hidden-{os.getpid()}-{i}"
            h = create(name, grants, low)
            checks = [PROBE, "enumwin", "screen", "opendesk:Default", f"opendesk:{name}"]
            codes, rows, live = [], [], []
            for rep in range(3):
                before = alive(h, name)
                res = run(rc, checks, extra=["--desktop", "WinSta0\\" + name], timeout=20)
                after = alive(h, name)
                live.append(before and after)
                rows = [{"check": c.get("check"), "target": "own" if name in (c.get("arg") or "") else c.get("arg"), "ok": c.get("ok"), "err": c.get("err"), "visible": c.get("visible")} for c in checks_only(res)]
                codes.append(outcome(res).get("exit_code"))
                jl(out, dict(recipe=rc, desktop_grants=grants, desktop_low_label=low, rep=rep, desktop_alive=before and after, outcome=outcome(res), rows=rows))
            u.CloseDesktop(h)
            print(rc.ljust(5), "grants" if grants else "plain ", "low-label" if low else "unlabeled", "alive", all(live), "codes", sorted(set(codes)), [(c["check"], c["target"], "ok" if c["ok"] else c["err"], c["visible"]) for c in rows], flush=True)


main()
