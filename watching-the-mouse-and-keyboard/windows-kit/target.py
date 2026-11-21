"""A plain grey window to aim injected clicks and keys at, so they land on nothing that matters.

  python target.py OUT.jsonl [x y w h]

Logs what the window itself received (button presses, key categories) with the QPC clock, so the
delay to the application can be told apart from the delay to the hook. The first line gives the
window's handle and screen rectangle.
"""
import json
import sys
import tkinter as tk

import winput

out = open(sys.argv[1], "a", buffering=1)
x, y, w, h = (int(v) for v in (sys.argv[2:6] if len(sys.argv) >= 6 else (100, 100, 500, 400)))
root = tk.Tk()
root.title("wmk-target")
root.geometry(f"{w}x{h}+{x}+{y}")
root.attributes("-topmost", True)
root.configure(bg="#888")


def log(**kw):
    kw["q"] = winput.qpc()
    out.write(json.dumps(kw) + "\n")


def cat(e):
    k = e.keysym
    if len(k) == 1 and k.isalpha():
        return "letter"
    if len(k) == 1 and k.isdigit():
        return "digit"
    return "other"


root.bind("<ButtonPress>", lambda e: log(ev="app_down", button=e.num))
root.bind("<KeyPress>", lambda e: log(ev="app_key", cat=cat(e)))


def ready():
    root.update_idletasks()
    hwnd = int(root.wm_frame(), 16)
    log(ev="target_ready", hwnd=hwnd, rect=winput.rect(hwnd), pid=__import__("os").getpid())
    root.focus_force()


root.after(300, ready)
root.mainloop()
