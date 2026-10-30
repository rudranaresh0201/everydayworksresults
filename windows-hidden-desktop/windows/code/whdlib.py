"""windows-hidden-desktop: desktops, spawning onto them, windows, safe cleanup, frame tests.

Safety rules this file enforces:
- PROTECTED is every process that existed when the run began. kill_new() refuses them, so
  the user's Chrome, VS Code and Explorer are never touched.
- Our own tools start with CREATE_NO_WINDOW, so no console flashes on the user's screen.
"""
import ctypes
import ctypes.wintypes as W
import hashlib
import json
import msvcrt
import os
import subprocess
import time

import numpy as np
import psutil
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
HDCAP = os.path.join(HERE, "hdcap", "target", "release", "hdcap.exe")
TESTWIN = os.path.join(HERE, "testwin", "target", "release", "testwin.exe")
HIDDEN = "HabitHidden"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

user32.CreateDesktopW.restype = W.HANDLE
user32.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPVOID, W.DWORD, W.DWORD, W.LPVOID]
user32.OpenDesktopW.restype = W.HANDLE
user32.OpenDesktopW.argtypes = [W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD]
user32.CloseDesktop.argtypes = [W.HANDLE]
user32.SetThreadDesktop.argtypes = [W.HANDLE]
user32.GetThreadDesktop.restype = W.HANDLE
user32.GetThreadDesktop.argtypes = [W.DWORD]
user32.OpenInputDesktop.restype = W.HANDLE
user32.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
user32.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD)]
EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user32.EnumDesktopWindows.argtypes = [W.HANDLE, EnumProc, W.LPARAM]
user32.EnumChildWindows.argtypes = [W.HWND, EnumProc, W.LPARAM]
user32.GetWindowTextLengthW.argtypes = [W.HWND]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.IsWindow.argtypes = [W.HWND]
user32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
user32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.GetWindow.argtypes = [W.HWND, W.UINT]
user32.GetWindow.restype = W.HWND
user32.GetForegroundWindow.restype = W.HWND
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_size_t


class SI(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD), ("lpReserved2", W.LPVOID),
                ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class PI(ctypes.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


kernel32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, W.LPVOID, W.LPVOID, W.BOOL, W.DWORD, W.LPVOID, W.LPCWSTR, ctypes.POINTER(SI), ctypes.POINTER(PI)]
kernel32.CloseHandle.argtypes = [W.HANDLE]
kernel32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
kernel32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
kernel32.TerminateProcess.argtypes = [W.HANDLE, W.UINT]

CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
GENERIC_ALL = 0x10000000
PROTECTED = set()


def snapshot_protected():
    PROTECTED.update(psutil.pids())


def mono_ms():
    return time.perf_counter() * 1000.0


def clean_env():
    """No VS Code or Electron hints inherited from wherever the runner was started."""
    env = {k: v for k, v in os.environ.items() if not (k.upper().startswith("VSCODE_") or k.upper().startswith("ELECTRON_"))}
    return env


def env_block(env):
    s = "".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda kv: kv[0].upper())) + "\0"
    return ctypes.create_unicode_buffer(s, len(s))


class Spawned:
    def __init__(self, pid, handle, error=0):
        self.pid, self.handle, self.error = pid, handle, error

    def exit_code(self):
        if not self.handle:
            return None
        c = W.DWORD()
        kernel32.GetExitCodeProcess(self.handle, ctypes.byref(c))
        return None if c.value == 259 else c.value

    def wait(self, ms):
        if self.handle:
            kernel32.WaitForSingleObject(self.handle, int(ms))
        return self.exit_code()


def spawn_on(desktop, cmdline, stdout_path=None, env=None, cwd=None, no_window=True):
    """CreateProcessW with STARTUPINFO.lpDesktop. desktop like 'WinSta0\\HabitHidden', or None."""
    si = SI()
    si.cb = ctypes.sizeof(SI)
    if desktop:
        si.lpDesktop = desktop
    f = None
    if stdout_path:
        f = open(stdout_path, "ab")
        h = msvcrt.get_osfhandle(f.fileno())
        os.set_handle_inheritable(h, True)
        si.dwFlags |= 0x100  # STARTF_USESTDHANDLES
        si.hStdOutput = h
        si.hStdError = h
    pi = PI()
    block = env_block(env if env is not None else clean_env())
    flags = CREATE_UNICODE_ENVIRONMENT | (CREATE_NO_WINDOW if no_window else 0)
    ok = kernel32.CreateProcessW(None, ctypes.create_unicode_buffer(cmdline), None, None, bool(f), flags, block, cwd, ctypes.byref(si), ctypes.byref(pi))
    err = ctypes.get_last_error()
    if f:
        f.close()
    if not ok:
        return Spawned(0, None, err)
    kernel32.CloseHandle(pi.hThread)
    return Spawned(pi.dwProcessId, pi.hProcess)


def create_desktop(name=HIDDEN):
    h = user32.CreateDesktopW(name, None, None, 0, GENERIC_ALL, None)
    if not h:
        raise OSError(ctypes.get_last_error(), f"CreateDesktopW({name})")
    return h


def desk_path(name=HIDDEN):
    return f"WinSta0\\{name}"


def open_default():
    return user32.OpenDesktopW("Default", 0, False, GENERIC_ALL)


def object_name(h):
    buf = ctypes.create_unicode_buffer(128)
    need = W.DWORD()
    user32.GetUserObjectInformationW(h, 2, buf, 256, ctypes.byref(need))
    return buf.value


def input_desktop_name():
    """None when it cannot be opened (a secure desktop has input: locked, UAC)."""
    h = user32.OpenInputDesktop(0, False, 0x0001)
    if not h:
        return None
    try:
        return object_name(h)
    finally:
        user32.CloseDesktop(h)


def in_thread_on(desktop_name, fn):
    """Run fn on a brand-new thread attached to the desktop. The spec's way."""
    import threading
    res = {}

    def body():
        h = user32.OpenDesktopW(desktop_name, 0, False, GENERIC_ALL)
        if not h:
            res["attach_error"] = ctypes.get_last_error()
            return
        if not user32.SetThreadDesktop(h):
            res["attach_error"] = ctypes.get_last_error()
            return
        try:
            res["value"] = fn()
        except Exception as e:  # noqa: BLE001  the error is the finding
            res["error"] = repr(e)

    t = threading.Thread(target=body)
    t.start()
    t.join()
    return res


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


def rect(h):
    r = W.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def desk_windows(hdesk, visible=True):
    out = []

    def cb(h, _):
        if not visible or user32.IsWindowVisible(h):
            out.append(h)
        return True

    user32.EnumDesktopWindows(hdesk, EnumProc(cb), 0)
    return out


def children(h):
    out = []

    def cb(c, _):
        out.append(c)
        return True

    user32.EnumChildWindows(h, EnumProc(cb), 0)
    return out


def image_of(pid):
    try:
        return psutil.Process(pid).name()
    except psutil.Error:
        return None


def kill_new(pids):
    """Terminate these processes and their trees, except anything that predates the run."""
    done = []
    for pid in set(pids):
        if pid in PROTECTED or not pid:
            continue
        try:
            p = psutil.Process(pid)
            for c in p.children(recursive=True):
                if c.pid not in PROTECTED:
                    c.kill()
                    done.append(c.pid)
            p.kill()
            done.append(pid)
        except psutil.Error:
            pass
    return done


def kill_by_cmdline(fragment):
    """Everything new whose command line mentions our profile folder."""
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            if p.pid in PROTECTED:
                continue
            if any(fragment in a for a in (p.info["cmdline"] or [])):
                p.kill()
        except psutil.Error:
            pass


def kill_new_images(names):
    """New processes by image name: packaged apps whose launcher has already exited."""
    low = {n.lower() for n in names}
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if p.pid not in PROTECTED and (p.info["name"] or "").lower() in low:
                p.kill()
        except psutil.Error:
            pass


def jl(path, rec):
    with open(path, "a", encoding="utf8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_tool(desktop_ctx, args, timeout=60, out_tmp=None):
    """Run hdcap or another tool from one of three contexts and return its stdout lines.

    desktop_ctx: 'default' a process on the user's desktop, not attached;
                 'thread'  a process on the user's desktop, worker thread attached (--attach);
                 'proc'    a process started on the hidden desktop.
    args[0] is the exe. The caller puts the tool's own args after it.
    """
    out_tmp = out_tmp or os.path.join(HERE, "out", f"_tool-{os.getpid()}-{time.time_ns()}.txt")
    cmd = list(args)
    if desktop_ctx == "thread":
        cmd += ["--attach", HIDDEN]
    desk = desk_path() if desktop_ctx == "proc" else None
    line = subprocess.list2cmdline(cmd)
    s = spawn_on(desk, line, stdout_path=out_tmp)
    if not s.handle:
        return [{"ok": False, "spawn_error": s.error}]
    code = s.wait(timeout * 1000)
    if code is None:
        kernel32.TerminateProcess(s.handle, 1)
        s.wait(2000)
    kernel32.CloseHandle(s.handle)
    res = []
    try:
        with open(out_tmp, encoding="utf8", errors="replace") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    res.append(json.loads(ln))
                except ValueError:
                    res.append({"raw": ln[:400]})
    except OSError:
        pass
    try:
        os.remove(out_tmp)
    except OSError:
        pass
    if code is None:
        res.append({"ok": False, "timeout_s": timeout})
    return res


# ---------------------------------------------------------------- frame tests
def degenerate_test(path):
    """The spec's test ('Artifact verification'): 64x64 grayscale, sigma, modal share."""
    im = Image.open(path).convert("L").resize((64, 64), Image.BOX)
    a = np.asarray(im, dtype=np.float64)
    sigma = float(a.std())
    vals, counts = np.unique(np.asarray(im), return_counts=True)
    mode = int(vals[counts.argmax()])
    near = float((np.abs(np.asarray(im, dtype=int) - mode) <= 1).mean())
    verdict = "degenerate" if (sigma < 0.5 or near >= 0.999) else ("suspicious" if sigma < 2.0 else "pass")
    return {"sigma": round(sigma, 2), "near_mode": round(near, 4), "verdict": verdict}


def colour_share(path, rgb, tol=12):
    a = np.asarray(Image.open(path).convert("RGB"), dtype=int)
    return round(float((np.abs(a - np.array(rgb)).max(axis=2) <= tol).mean()), 4)


def pixels_hash(path):
    return hashlib.sha256(Image.open(path).convert("RGB").tobytes()).hexdigest()[:16]


MAGENTA, GREEN = (255, 0, 160), (0, 192, 64)


def wait_idle(seconds=20, limit=900):
    """Wait until nobody has touched the machine for this long. False if the limit passed."""
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

    end = time.time() + limit
    while time.time() < end:
        li = LII(ctypes.sizeof(LII), 0)
        user32.GetLastInputInfo(ctypes.byref(li))
        idle = (kernel32.GetTickCount() - li.dwTime) / 1000.0
        if idle >= seconds:
            return True
        time.sleep(min(5, seconds - idle + 0.5))
    return False


def stay_awake(on=True):
    kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 | 0x00000002 if on else 0))
