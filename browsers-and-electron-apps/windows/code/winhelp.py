"""Windows helpers shared by the drivers: windows, input, clock. ctypes only.

Physical pixels everywhere (per-monitor DPI aware), the same units the dumper
and the capture tool use. mono_ms() is time.perf_counter() in ms, which on
Windows is QueryPerformanceCounter: the dumper's and capture tool's clock.
"""
import ctypes
import ctypes.wintypes as W
import os
import subprocess
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2


def mono_ms():
    return time.perf_counter() * 1000.0


# ---------------------------------------------------------------- windows
EnumWindowsProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user32.GetWindowTextLengthW.argtypes = [W.HWND]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.IsIconic.argtypes = [W.HWND]
user32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetForegroundWindow.restype = W.HWND


def title(h):
    n = user32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(h, b, n + 1)
    return b.value


def klass(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, b, 256)
    return b.value


def pid_of(h):
    p = W.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def windows(visible=True):
    out = []

    def cb(h, _):
        if not visible or user32.IsWindowVisible(h):
            out.append(h)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def find(title_has=None, pid=None, klass_is=None, visible=True):
    for h in windows(visible):
        t = title(h)
        if not t and klass_is is None:
            continue
        if title_has is not None and title_has not in t:
            continue
        if pid is not None and pid_of(h) not in (pid if isinstance(pid, (list, tuple, set)) else [pid]):
            continue
        if klass_is is not None and klass(h) != klass_is:
            continue
        return h
    return None


def wait_window(timeout=30.0, **kw):
    end = time.time() + timeout
    while time.time() < end:
        h = find(**kw)
        if h:
            return h
        time.sleep(0.1)
    return None


def rect(h):
    r = W.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def place(h, x, y, w, hgt):
    user32.ShowWindow(h, 9)  # SW_RESTORE
    user32.SetWindowPos(h, 0, x, y, w, hgt, 0x0004 | 0x0010)  # NOZORDER | NOACTIVATE


def minimize(h):
    user32.ShowWindow(h, 6)  # SW_MINIMIZE


def restore(h):
    user32.ShowWindow(h, 9)


def maximize(h):
    user32.ShowWindow(h, 3)


def close(h):
    user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE


def foreground(h):
    """SetForegroundWindow is refused to background processes unless the last
    input event came from them. Unlock with an F24 tap (no app uses F24; an Alt
    tap, the usual trick, puts Win32 apps with a menu bar into menu mode)."""
    for _ in range(5):
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)
        key(0x87, up=False)
        key(0x87, up=True)
        user32.SetForegroundWindow(h)
        time.sleep(0.15)
        if user32.GetForegroundWindow() == h:
            return True
    return user32.GetForegroundWindow() == h


# ---------------------------------------------------------------- input
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


user32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    return user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def key(vk, up=False, scan=0, unicode=False):
    ki = KEYBDINPUT(vk, scan, (0x0002 if up else 0) | (0x0004 if unicode else 0), 0, 0)
    i = INPUT(1)
    i.u.ki = ki
    return _send(i)


def press(vk, mods=()):
    for m in mods:
        key(m)
    key(vk)
    key(vk, up=True)
    for m in reversed(mods):
        key(m, up=True)


def type_text(s):
    for ch in s:
        key(0, scan=ord(ch), unicode=True)
        key(0, scan=ord(ch), unicode=True, up=True)


VK = dict(TAB=0x09, ENTER=0x0D, SHIFT=0x10, CTRL=0x11, ALT=0x12, ESC=0x1B, LWIN=0x5B, F4=0x73, D=0x44, S=0x53, W=0x57,
          LEFT=0x25, RIGHT=0x27, OEM_PLUS=0xBB, OEM_MINUS=0xBD, HOME=0x24, END=0x23)

SM_CXSCREEN, SM_CYSCREEN = 0, 1


def screen_size():
    return user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)


def mouse_move(x, y):
    sw, sh = screen_size()
    mi = MOUSEINPUT(int(x * 65535 / (sw - 1)), int(y * 65535 / (sh - 1)), 0, 0x8000 | 0x0001, 0, 0)  # ABSOLUTE|MOVE
    i = INPUT(0)
    i.u.mi = mi
    return _send(i)


def click(x=None, y=None, double=False):
    if x is not None:
        mouse_move(x, y)
        time.sleep(0.03)
    n = 2 if double else 1
    for _ in range(n):
        d, u = INPUT(0), INPUT(0)
        d.u.mi = MOUSEINPUT(0, 0, 0, 0x0002, 0, 0)
        u.u.mi = MOUSEINPUT(0, 0, 0, 0x0004, 0, 0)
        _send(d, u)


def cursor():
    p = W.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


# ---------------------------------------------------------------- processes
def proc_pids(image):
    """PIDs of running processes with this image name (tasklist, no psutil)."""
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    pids = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def kill_pid(pid):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)


def on_ac():
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                    ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", W.DWORD), ("BatteryFullLifeTime", W.DWORD)]
    s = SPS()
    kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return s.ACLineStatus == 1
