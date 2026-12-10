"""Runs ELEVATED (started by run_wmk.py elevated through one UAC prompt). Added on Windows, see NOTES.md.

  python elev_helper.py COMMDIR

Starts Notepad as its own (elevated) child, then waits for commands in COMMDIR/cmd-<n>.json and
answers in COMMDIR/resp-<n>.json:
  inject   tagged pointer moves, 5 clicks and 10 letter keys aimed at a rectangle, sent by THIS
           elevated process (does a normal-level hook see input that an elevated program injects?)
  textlen  characters in a Notepad's text box (same integrity level, so the message is allowed)
  elev     whether the process owning a window is elevated
  close    WM_CLOSE to a window;  quit  stop
Only the fixed test letters are ever typed.
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import winput as wi  # noqa: E402

COMM = sys.argv[1]
os.makedirs(COMM, exist_ok=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = W.HANDLE


def textlen(hwnd):
    found = []
    ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(c, _):
        b = ctypes.create_unicode_buffer(64)
        wi.u32.GetClassNameW(c, b, 64)
        if b.value.startswith("RichEdit"):
            found.append(c)
        return True
    wi.u32.EnumChildWindows(W.HWND(hwnd), ENUM(cb), 0)
    if not found:
        return None
    return wi.u32.SendMessageW(found[0], 0x000E, 0, 0)  # WM_GETTEXTLENGTH


def elevated_pid(pid):
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return {"error": ctypes.get_last_error()}
    tok = W.HANDLE()
    if not adv.OpenProcessToken(h, 0x0008, ctypes.byref(tok)):
        return {"error": ctypes.get_last_error()}
    v, n = W.DWORD(), W.DWORD()
    adv.GetTokenInformation(tok, 20, ctypes.byref(v), 4, ctypes.byref(n))  # TokenElevation
    return {"elevated": bool(v.value)}


def inject(rect, tag0):
    l, t, r_, b = rect
    cx, cy = (l + r_) // 2, (t + b) // 2
    sent = {"moves": [], "clicks": [], "keys": []}
    for i in range(20):  # moves across the text area
        res = wi.move_to(l + 40 + i * (r_ - l - 80) // 20, cy + 40, tag=tag0 + i)
        sent["moves"].append(res["accepted"])
        wi.sleep_ms(30)
    for i in range(5):
        res = wi.click(cx + i * 10, cy + 60, tag=tag0 + 100 + i)
        sent["clicks"].append(res["accepted"])
        wi.sleep_ms(150)
    for i, ch in enumerate("QWERTYUIOP"):
        res = wi.key(ord(ch), tag=tag0 + 200 + i)
        sent["keys"].append(res["accepted"])
        wi.sleep_ms(60)
    return sent


me = elevated_pid(os.getpid())
np_ = subprocess.Popen(["notepad.exe"])
seq = 0
with open(os.path.join(COMM, "helper-ready.json"), "w") as f:
    json.dump({"helper_pid": os.getpid(), "helper": me, "is_admin": bool(ctypes.windll.shell32.IsUserAnAdmin()), "notepad_popen_pid": np_.pid}, f)
end = time.time() + 1800
while time.time() < end:
    p = os.path.join(COMM, f"cmd-{seq}.json")
    if not os.path.exists(p):
        time.sleep(0.05)
        continue
    time.sleep(0.05)
    c = json.load(open(p))
    op = c["op"]
    if op == "inject":
        out = inject(c["rect"], c["tag0"])
    elif op == "textlen":
        out = {"len": textlen(c["hwnd"])}
    elif op == "elev":
        pid = W.DWORD()
        wi.u32.GetWindowThreadProcessId(W.HWND(c["hwnd"]), ctypes.byref(pid))
        out = {"pid": pid.value, **elevated_pid(pid.value)}
    elif op == "close":
        out = {"posted": bool(wi.u32.PostMessageW(W.HWND(c["hwnd"]), 0x10, 0, 0))}
    else:
        out = {"bye": True}
    with open(os.path.join(COMM, f"resp-{seq}.json"), "w") as f:
        json.dump(out, f)
    seq += 1
    if op == "quit":
        break
