#!/usr/bin/python3
"""Stop this experiment's runner, listener and apps. Matches exact script arguments, so a shell that merely mentions them is safe."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl
HERE = os.path.dirname(os.path.abspath(__file__)); N = {"sitting_auto.sh", "run.py", "extras.py", "listen.py", "r2.py", "portal.py", "xclipwatch.py"}
me = os.getpid(); hit = []
for p in filter(str.isdigit, os.listdir("/proc")):
    try:
        a = open(f"/proc/{p}/cmdline", "rb").read().decode(errors="replace").split("\0")
        if int(p) != me and len(a) > 1 and any(os.path.basename(x) in N for x in a[:3]) and os.readlink(f"/proc/{p}/cwd") == HERE: os.kill(int(p), 15); hit.append((p, a[0][:20]))
    except OSError: pass
wl.cleanup(); print("stopped", hit)
