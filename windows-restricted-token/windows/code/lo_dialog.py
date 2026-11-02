"""Read any LibreOffice window on screen now: title, class, static text. Closes nothing."""
import ctypes
import ctypes.wintypes as W

import psutil

u = ctypes.WinDLL("user32")
P = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.EnumWindows.argtypes = [P, W.LPARAM]
u.EnumChildWindows.argtypes = [W.HWND, P, W.LPARAM]
u.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u.IsWindowVisible.argtypes = [W.HWND]
u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]


def text(h):
    b = ctypes.create_unicode_buffer(600)
    u.GetWindowTextW(h, b, 600)
    return b.value


def cls(h):
    b = ctypes.create_unicode_buffer(100)
    u.GetClassNameW(h, b, 100)
    return b.value


pids = {p.pid: p.info["name"] for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in ("soffice.bin", "soffice.exe", "senddoc.exe", "werfault.exe")}
print("processes:", sorted(set(pids.values())), len(pids))


def cb(h, _):
    d = W.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(d))
    if d.value in pids and u.IsWindowVisible(h):
        print(pids[d.value], d.value, cls(h), repr(text(h)))
        kids = []

        def kc(k, _):
            t = text(k)
            if t:
                kids.append((cls(k), t))
            return True

        u.EnumChildWindows(h, P(kc), 0)
        print("   children:", kids)
    return True


u.EnumWindows(P(cb), 0)
