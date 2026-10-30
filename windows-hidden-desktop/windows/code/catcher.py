"""A small window on the user's desktop that catches stray keystrokes, plus a low-level
keyboard hook that says whether an injected key entered the session at all.

Privacy: a real key press is counted and never recorded. If one arrives, the field is
cleared and the count goes up, and the runner stops sending.

  catcher.py OUTFILE     writes one JSON line per injected key, and state on change
"""
import ctypes
import ctypes.wintypes as W
import json
import sys
import tkinter as tk

OUT = sys.argv[1]
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, W.WPARAM, W.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, W.HINSTANCE, W.DWORD]
user32.SetWindowsHookExW.restype = W.HHOOK
user32.CallNextHookEx.argtypes = [W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t


class KB(ctypes.Structure):
    _fields_ = [("vk", W.DWORD), ("scan", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", ctypes.c_size_t)]


state = {"injected": 0, "real": 0, "chars": []}
root = tk.Tk()
root.title("WHD-CATCHER")
root.geometry("420x80+40+40")
var = tk.StringVar()
ent = tk.Entry(root, textvariable=var, font=("Consolas", 14))
ent.pack(fill="x", padx=8, pady=8)


def dump(**kw):
    with open(OUT, "a", encoding="utf8") as f:
        f.write(json.dumps(kw) + "\n")


@HOOK
def hook(code, wp, lp):
    if code == 0 and wp in (0x100, 0x104):  # key down
        k = ctypes.cast(lp, ctypes.POINTER(KB)).contents
        if k.flags & 0x10:  # LLKHF_INJECTED
            state["injected"] += 1
            state["chars"].append(chr(k.scan) if k.vk == 0xE7 and 32 <= k.scan < 127 else "")
            dump(event="injected", vk=k.vk, scan=k.scan, total=state["injected"])
        else:
            state["real"] += 1
            dump(event="real", total=state["real"])
            root.after(0, lambda: var.set(""))
    return user32.CallNextHookEx(None, code, wp, lp)


h = user32.SetWindowsHookExW(13, hook, None, 0)


def report():
    with open(OUT + ".field", "w", encoding="utf8") as f:
        f.write(var.get())
    ent.focus_force()
    root.after(100, report)


dump(event="ready", hook=bool(h))
root.after(100, report)
root.mainloop()
