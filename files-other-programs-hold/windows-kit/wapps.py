"""Windows helpers for driving real applications: find their windows, bring one forward, close it,
find known folders and installed programs. Shared by the Windows kits (same file in each)."""
import ctypes
import ctypes.wintypes as W
import os
import subprocess
import time
import uuid
import winreg

import psutil

import winput as wi

u32 = wi.u32
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u32.EnumWindows.argtypes = [ENUM, W.LPARAM]
u32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.IsWindowVisible.argtypes = [W.HWND]
u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.SetForegroundWindow.argtypes = [W.HWND]
u32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
u32.GetWindow.argtypes = [W.HWND, W.UINT]
u32.GetWindow.restype = W.HWND
u32.GetAncestor.argtypes = [W.HWND, W.UINT]
u32.GetAncestor.restype = W.HWND
u32.IsIconic.argtypes = [W.HWND]
WM_CLOSE = 0x0010


def title(h):
    b = ctypes.create_unicode_buffer(512)
    u32.GetWindowTextW(h, b, 512)
    return b.value


def klass(h):
    b = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(h, b, 256)
    return b.value


def pid_of(h):
    p = W.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def windows(visible=True):
    out = []

    def cb(h, _):
        if not visible or u32.IsWindowVisible(h):
            out.append(h)
        return True
    u32.EnumWindows(ENUM(cb), 0)
    return out


def image(pid):
    try:
        return psutil.Process(pid).name()
    except psutil.Error:
        return "?"


def find_window(title_has, image_in=None, timeout=30.0):
    """First visible top-level window whose title contains title_has (case-insensitive)."""
    end = time.time() + timeout
    while time.time() < end:
        for h in windows():
            if title_has.lower() in title(h).lower():
                if image_in is None or image(pid_of(h)).lower() in [i.lower() for i in image_in]:
                    return h
        time.sleep(0.2)
    return None


def window_gone(h, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if h not in windows():
            return True
        time.sleep(0.2)
    return False


def force_foreground(h):
    """SetForegroundWindow only works for the process that got the last input, so press and release
    Alt first (the usual workaround), then ask. Returns True if h is the foreground window after."""
    if u32.IsIconic(h):
        u32.ShowWindow(h, 9)  # SW_RESTORE
    wi.key(0xE8)  # an unassigned key: counts as input (foreground-lock workaround) and does nothing, unlike Alt
    u32.SetForegroundWindow(h)
    time.sleep(0.4)
    return u32.GetForegroundWindow() == h


class NotInFront(RuntimeError):
    pass


def owner_root(h):
    return u32.GetAncestor(h, 3) if h else h  # GA_ROOTOWNER


def key_to(h, vks, chord=False):
    """Send a key (or chord) only if the foreground window belongs to h's process. Added on Windows:
    the Claude terminal runs inside the person's VS Code, and a stray Escape or Ctrl+W there is harmful.
    Raises NotInFront instead of sending anywhere else."""
    pid = pid_of(h)
    for _ in range(3):
        fg = u32.GetForegroundWindow()
        if fg and pid_of(fg) == pid:
            return wi.chord(vks) if chord else wi.key(vks)
        force_foreground(h)
    raise NotInFront(f"foreground is {image(pid_of(u32.GetForegroundWindow()))}, not {image(pid)}; key not sent")


def close(h):
    u32.PostMessageW(h, WM_CLOSE, 0, 0)


def kill_tree(names):
    """Forced quit: TerminateProcess on every process with one of these image names."""
    killed = []
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in [n.lower() for n in names]:
            try:
                p.kill()
                killed.append(p.pid)
            except psutil.Error:
                pass
    return killed


def running(names):
    return [p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in [n.lower() for n in names]]


# Known folders (Documents may be moved into OneDrive, so never assume %USERPROFILE%\Documents)
class GUID(ctypes.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", ctypes.c_ubyte * 8)]


def _guid(s):
    u = uuid.UUID(s)
    g = GUID()
    g.Data1, g.Data2, g.Data3 = u.fields[0], u.fields[1], u.fields[2]
    for i, b in enumerate(u.bytes[8:]):
        g.Data4[i] = b
    return g


FOLDERS = {"Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7", "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
           "Downloads": "374DE290-123F-4565-9164-39C4925E467B", "Pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
           "Screenshots": "B7BEDE81-DF94-4682-A7D8-57A52620B86F"}


def known_folder(name):
    p = ctypes.c_wchar_p()
    g = _guid(FOLDERS[name])
    r = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p))
    if r != 0:
        return None
    s = p.value
    ctypes.windll.ole32.CoTaskMemFree(p)
    return s


def app_path(exe):
    """Installed program from App Paths, e.g. app_path('excel.exe'). None if not installed."""
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                v = winreg.QueryValueEx(k, "")[0]
                if v and os.path.exists(v.strip('"')):
                    return v.strip('"')
        except OSError:
            pass
    return None


def libreoffice():
    for c in (app_path("soffice.exe"), r"C:\Program Files\LibreOffice\program\soffice.exe"):
        if c and os.path.exists(c):
            return c
    return None


def vscode():
    for c in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"), r"C:\Program Files\Microsoft VS Code\Code.exe"):
        if os.path.exists(c):
            return c
    return None


def tilde(s):
    """Replace the home folder with ~ for anything that gets kept."""
    home = os.path.expanduser("~")
    if not isinstance(s, str):
        return s
    for h in (home.replace("\\", "\\\\"), home, home.replace("\\", "/")):  # JSON-escaped, plain, forward slashes
        s = s.replace(h, "~")
    return s


def version_of(path):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Item '{path}').VersionInfo.ProductVersion"],
                             capture_output=True, text=True, timeout=20).stdout.strip()
        return out
    except Exception:
        return None
