"""Runs inside the separate window station: what windows exist there, and can it read them?
  ws_probe.py HDCAP OUT_PREFIX        one JSON line per window"""
import ctypes
import ctypes.wintypes as W
import json
import subprocess
import sys

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
P = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user32.EnumWindows.argtypes = [P, W.LPARAM]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [W.HWND]
out = []


def cb(h, _):
    b = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(h, b, 128)
    t = ctypes.create_unicode_buffer(128)
    user32.GetWindowTextW(h, t, 128)
    out.append((h, b.value, bool(user32.IsWindowVisible(h)), t.value[:40]))
    return True


ok = user32.EnumWindows(P(cb), 0)
print(json.dumps(dict(enum_ok=bool(ok), err=ctypes.get_last_error(), n=len(out), windows=[(c, v, t) for _, c, v, t in out if c not in ("IME", "MSCTFIME UI", "Message")][:30])), flush=True)
hd, pre = sys.argv[1], sys.argv[2]
want = sys.argv[3].split(",") if len(sys.argv) > 3 else []
for h, c, v, t in out:
    if c in want:
        for m in ("printfull", "print", "wgc"):
            f = f"{pre}-{c}-{m}.png"
            r = subprocess.run([hd, "shot", "--hwnd", str(h), "--method", m, "--out", f, "--timeout-ms", "3000"], capture_output=True, text=True, timeout=30)
            print(json.dumps(dict(cls=c, method=m, out=r.stdout.strip()[:300])), flush=True)
        if len(sys.argv) > 4:
            for args in (["dump", "--hwnd", str(h), "--n", "2"], ["setvalue", "--hwnd", str(h), "--types", "Document,Edit", "--text", "whdinside"], ["has", "--hwnd", str(h), "--text", "whdinside"]):
                r = subprocess.run([sys.executable, sys.argv[4], *args], capture_output=True, text=True, timeout=60)
                print(json.dumps(dict(cls=c, uia=args[0], out=r.stdout.strip()[-260:])), flush=True)

