"""A small always-on-top instruction panel in the top-left corner with a Done button.
  python panel.py DONEFILE "text"
Writes DONEFILE when Done is pressed. Added on Windows (the driver has no console the person can type in)."""
import sys
import tkinter as tk

root = tk.Tk()
root.title("habit test: your turn")
root.geometry("270x260+0+0")
root.attributes("-topmost", True)
tk.Label(root, text=sys.argv[2], wraplength=250, justify="left", font=("Segoe UI", 10)).pack(padx=8, pady=8)


def done():
    open(sys.argv[1], "w").write("done")
    root.destroy()


tk.Button(root, text="Done", width=12, command=done).pack(pady=6)
root.mainloop()
