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


def _send(*inputs):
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
    return _send(mouse(MOVE | ABSOLUTE | VIRTUALDESK, ax, ay, tag), mouse(d, tag=tag), mouse(u, tag=tag))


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
