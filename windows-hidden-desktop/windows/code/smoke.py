"""First look at the crucial question: can a window on the hidden desktop be photographed?
Own test windows only (no apps, nothing of the user's)."""
import json
import os
import subprocess
import sys
import time

from whdlib import *

OUT = os.path.join(HERE, "out", "smoke")
os.makedirs(OUT, exist_ok=True)
snapshot_protected()
d = create_desktop()
print("input desktop:", input_desktop_name())
tw = {}
for mode in ("gdi", "flip"):
    s = spawn_on(desk_path(), subprocess.list2cmdline([TESTWIN, "--mode", mode, "--title", f"WHD-{mode}", "--log", os.path.join(OUT, f"{mode}.jsonl")]))
    tw[mode] = s
time.sleep(2)
wins = {title(h): h for h in desk_windows(d)}
print("on hidden:", {k: (v, klass(v)) for k, v in wins.items()})
for mode in ("gdi", "flip"):
    h = wins.get(f"WHD-{mode}")
    if not h:
        print("no window", mode)
        continue
    for ctx in ("default", "thread", "proc"):
        print(mode, ctx, "info", run_tool(ctx, [HDCAP, "info", "--hwnd", str(h)]))
        for m in ("wgc",):
            f = os.path.join(OUT, f"{mode}-{ctx}-{m}.png")
            r = run_tool(ctx, [HDCAP, "shot", "--hwnd", str(h), "--method", m, "--out", f, "--timeout-ms", "8000"])
            rec = r[-1] if r else {}
            extra = {}
            if os.path.exists(f) and rec.get("ok"):
                extra = degenerate_test(f)
                extra["mag"] = colour_share(f, MAGENTA)
                extra["grn"] = colour_share(f, GREEN)
            print(mode, ctx, m, {k: rec.get(k) for k in ("ok", "ms", "w", "h", "err", "notes")}, extra)
kill_new([s.pid for s in tw.values()])
time.sleep(0.5)
for mode in ("gdi", "flip"):
    print(mode, "log tail:", open(os.path.join(OUT, f"{mode}.jsonl")).read()[-300:])
user32.CloseDesktop(d)
