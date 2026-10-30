"""The separate window station, seen from inside: own test window and two real apps."""
import json
import os
import subprocess
import sys
import time

from run_windows import *

out = sys.argv[1]
path = os.path.join(out, "winsta2.jsonl")
snapshot_protected()
user32.CreateWindowStationW.restype = W.HANDLE
user32.CreateWindowStationW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID]
user32.SetProcessWindowStation.argtypes = [W.HANDLE]
user32.GetProcessWindowStation.restype = W.HANDLE
ws = user32.CreateWindowStationW(None, 0, 0x37F, None)
name = object_name(ws)
old = user32.GetProcessWindowStation()
user32.SetProcessWindowStation(ws)
dk = user32.CreateDesktopW("HabitDesk", None, None, 0, GENERIC_ALL, None)
err = ctypes.get_last_error()
user32.SetProcessWindowStation(old)
print("station made:", bool(ws), "desktop:", bool(dk), err)
dp = name + "\\HabitDesk"
pics = os.path.join(out, "pictures")
tmp = os.path.join(out, "_ws.txt")


def inside(want, tag):
    if os.path.exists(tmp):
        os.remove(tmp)
    s = spawn_on(dp, subprocess.list2cmdline([PY, os.path.join(HERE, "ws_probe.py"), HDCAP, os.path.join(pics, f"winsta-{tag}"), want, UIA]), stdout_path=tmp)
    s.wait(60000)
    rows = open(tmp, encoding="utf8", errors="replace").read().strip().splitlines() if os.path.exists(tmp) else []
    for x in rows:
        jl(path, dict(tag=tag, raw=x[:600]))
        print(tag, x[:400], flush=True)


logf = os.path.join(out, "testwin-winsta.jsonl")
tw = spawn_on(dp, subprocess.list2cmdline([TESTWIN, "--mode", "gdi", "--title", "WHD-gdi", "--log", logf]))
time.sleep(2)
print("testwin log:", open(logf).read()[-200:], "exit", tw.exit_code())
inside("WhdTestWin", "testwin")
print("paints:", open(logf).read()[-80:])
kill_new([tw.pid])
for app, cls in (("notepad", "Notepad"), ("chrome", "Chrome_WidgetWin_1"), ("libreoffice", "SALFRAME")):
    a = APPS[app]
    t0 = mono_ms()
    b = spawn_on(dp, subprocess.list2cmdline(a["cmd"](None, ())), no_window=False)
    time.sleep(9)
    jl(path, dict(tag=app, spawn_err=b.error, exit=b.exit_code()))
    print(app, "spawn_err", b.error, "exit", b.exit_code(), flush=True)
    inside(cls, app)
    kill_new([b.pid])
    if a.get("fragment"):
        kill_by_cmdline(a["fragment"])
    if a["images"]:
        kill_new_images(a["images"])
    time.sleep(1)
user32.CloseDesktop(dk)

