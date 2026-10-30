"""Runs on the user's desktop for the whole test and logs what could be seen there:
every top-level window shown or created, every foreground change.

Privacy: process image, window class and rectangle. Never a window title.

  leakwatch.py OUTFILE
"""
import ctypes
import ctypes.wintypes as W
import json
import sys
import time

import psutil

OUT = sys.argv[1]
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
PROC = ctypes.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)
user32.SetWinEventHook.argtypes = [W.DWORD, W.DWORD, W.HMODULE, PROC, W.DWORD, W.DWORD, W.DWORD]
user32.SetWinEventHook.restype = W.HANDLE
user32.GetAncestor.argtypes = [W.HWND, W.UINT]
user32.GetAncestor.restype = W.HWND
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
NAMES = {0x0003: "foreground", 0x8000: "create", 0x8002: "show"}


def image(pid):
    try:
        return psutil.Process(pid).name()
    except psutil.Error:
        return None


@PROC
def cb(hook, ev, hwnd, obj, child, thread, when):
    if obj != 0 or not hwnd:  # OBJID_WINDOW only
        return
    if user32.GetAncestor(hwnd, 1) != hwnd and ev != 0x0003:  # GA_PARENT: top level only
        desk = user32.GetDesktopWindow()
        if user32.GetAncestor(hwnd, 1) != desk:
            return
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    b = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, b, 128)
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    rec = {"t": round(time.time(), 3), "ev": NAMES.get(ev), "pid": pid.value, "image": image(pid.value), "class": b.value,
           "visible": bool(user32.IsWindowVisible(hwnd)), "rect": [r.left, r.top, r.right, r.bottom]}
    with open(OUT, "a", encoding="utf8") as f:
        f.write(json.dumps(rec) + "\n")


hooks = [user32.SetWinEventHook(0x0003, 0x0003, None, cb, 0, 0, 0x0002),  # skip own process
         user32.SetWinEventHook(0x8000, 0x8000, None, cb, 0, 0, 0x0002),
         user32.SetWinEventHook(0x8002, 0x8002, None, cb, 0, 0, 0x0002)]
with open(OUT, "a", encoding="utf8") as f:
    f.write(json.dumps({"t": round(time.time(), 3), "ev": "ready", "hooks": [bool(h) for h in hooks]}) + "\n")
msg = W.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
    pass
