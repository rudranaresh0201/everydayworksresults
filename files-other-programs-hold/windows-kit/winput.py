"""Small Windows helpers shared by the drivers: the QPC clock and SendInput.

Every injected event carries a number in dwExtraInfo ("tag"), so the logger's output can be matched
to what was sent one by one. Nothing here reads or types real text.
"""
import ctypes
import ctypes.wintypes as W
import time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2: physical pixels everywhere
except Exception:
    pass

_f = ctypes.c_int64()
k32.QueryPerformanceFrequency(ctypes.byref(_f))
QPF = _f.value


def qpc():
    v = ctypes.c_int64()
    k32.QueryPerformanceCounter(ctypes.byref(v))
    return v.value


def ms_between(q0, q1):
    return (q1 - q0) * 1000.0 / QPF


ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", W.DWORD), ("wParamL", W.WORD), ("wParamH", W.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


u32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
u32.SendInput.restype = W.UINT
u32.GetCursorPos.argtypes = [ctypes.POINTER(W.POINT)]
u32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
u32.GetForegroundWindow.restype = W.HWND
u32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]

MOVE, LDOWN, LUP, RDOWN, RUP, ABSOLUTE, VIRTUALDESK = 0x1, 0x2, 0x4, 0x8, 0x10, 0x8000, 0x4000
KEYUP = 0x2
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


# ---- safety guard (added on Windows, see NOTES.md) ------------------------------------------------
# The Claude terminal runs inside the person's own VS Code, and their own Chrome and Edge are open.
# Every process of these images that exists when this module is first imported is PROTECTED: no key
# is sent while one of them owns the foreground window, and no click lands on one of their windows.
# Test instances started later (private Chrome/VS Code profiles) are new pids and are not protected.
PROTECT_IMAGES = {"code.exe", "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe",
                  "pwsh.exe", "claude.exe", "chrome.exe", "msedge.exe", "bash.exe", "mintty.exe"}


def _snapshot():
    try:
        import psutil
        return {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in PROTECT_IMAGES}
    except Exception:  # noqa: BLE001
        import csv
        import io
        import subprocess
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
        return {int(r[1]) for r in csv.reader(io.StringIO(out)) if len(r) > 1 and r[0].lower() in PROTECT_IMAGES}


PROTECTED = _snapshot()
SAFE_VK = {0xE8}  # unassigned key used only as the foreground-lock workaround


class Guarded(RuntimeError):
    pass


def _pid_at(x, y):
    u32.WindowFromPoint.argtypes = [W.POINT]
    u32.WindowFromPoint.restype = W.HWND
    u32.GetAncestor.argtypes = [W.HWND, W.UINT]
    u32.GetAncestor.restype = W.HWND
    h = u32.GetAncestor(u32.WindowFromPoint(W.POINT(x, y)), 2)  # GA_ROOT
    pid = W.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def _guard(inputs, at=None):
    keys = [i for i in inputs if i.type == 1 and i.u.ki.wVk not in SAFE_VK]
    if keys:
        fg = foreground_pid()
        if fg in PROTECTED:
            raise Guarded(f"refused: {len(keys)} key event(s) while a protected process (pid {fg}) is in front")
    buttons = [i for i in inputs if i.type == 0 and i.u.mi.dwFlags & (LDOWN | LUP | RDOWN | RUP)]
    if buttons:
        x, y = at if at else cursor()
        pid = _pid_at(x, y)
        if pid in PROTECTED:
            raise Guarded(f"refused: click at {x},{y} would land on a protected process (pid {pid})")


def _send(*inputs, at=None):
    _guard(inputs, at)
    arr = (INPUT * len(inputs))(*inputs)
    q0 = qpc()
    n = u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    q1 = qpc()
    return {"q_send": q0, "q_returned": q1, "accepted": n, "err": ctypes.get_last_error() if n != len(inputs) else 0}


def _abs(x, y):
    vx, vy = u32.GetSystemMetrics(SM_XVIRTUALSCREEN), u32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw, vh = u32.GetSystemMetrics(SM_CXVIRTUALSCREEN), u32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return int((x - vx) * 65535 / max(vw - 1, 1)), int((y - vy) * 65535 / max(vh - 1, 1))


def mouse(flags, x=0, y=0, tag=0, data=0):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(x, y, data, flags, 0, tag)
    return i


def move_to(x, y, tag=0):
    ax, ay = _abs(x, y)
    return _send(mouse(MOVE | ABSOLUTE | VIRTUALDESK, ax, ay, tag))


def move_rel(dx, dy, tag=0):
    return _send(mouse(MOVE, dx, dy, tag))


def click(x, y, tag=0, right=False):
    """Move there, press and release. One SendInput call, so nothing can come in between."""
    ax, ay = _abs(x, y)
    d, u = (RDOWN, RUP) if right else (LDOWN, LUP)
    return _send(mouse(MOVE | ABSOLUTE | VIRTUALDESK, ax, ay, tag), mouse(d, tag=tag), mouse(u, tag=tag), at=(x, y))


def key(vk, tag=0, up=True):
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, 0, 0, 0, tag)
    if not up:
        return _send(i)
    j = INPUT(type=1)
    j.u.ki = KEYBDINPUT(vk, 0, KEYUP, 0, tag)
    return _send(i, j)


def chord(vks, tag=0):
    """Press vks in order, release in reverse, e.g. chord([VK_CONTROL, ord('S')])."""
    downs, ups = [], []
    for v in vks:
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(v, 0, 0, 0, tag)
        downs.append(i)
    for v in reversed(vks):
        j = INPUT(type=1)
        j.u.ki = KEYBDINPUT(v, 0, KEYUP, 0, tag)
        ups.append(j)
    return _send(*downs, *ups)


def type_ascii(text, tag=0):
    """Types plain test text with KEYEVENTF_UNICODE. Only for text the script itself chose."""
    out = []
    for ch in text:
        for fl in (0x4, 0x4 | KEYUP):
            i = INPUT(type=1)
            i.u.ki = KEYBDINPUT(0, ord(ch), fl, 0, tag)
            out.append(i)
    return _send(*out)


def cursor():
    p = W.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def rect(hwnd):
    r = W.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def foreground_pid():
    pid = W.DWORD()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


def sleep_ms(ms):
    time.sleep(ms / 1000.0)
