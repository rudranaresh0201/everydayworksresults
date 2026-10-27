"""A solid-colour window used to cover the target: python -I cover.py COLOR X Y W H TITLE
(physical pixels; stays until killed)."""
import ctypes
import sys
import tkinter as tk

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
color, x, y, w, h, title = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
root = tk.Tk()
root.title(title)
root.configure(bg=color)
root.geometry(f"{w}x{h}+{x}+{y}")
root.mainloop()
