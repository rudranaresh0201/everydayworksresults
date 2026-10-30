"""Calls SendInput, or the clipboard and atom APIs, from one context (see whdlib.run_tool).

  input_tool keys  --text abc          SendInput KEYEVENTF_UNICODE, one JSON line
  input_tool mouse --dx 1 --dy 0       SendInput relative move, never a click
  input_tool clipset --text T          sets the clipboard, excluded from history and sync
  input_tool clipget                   prints only whether it equals --expect
  input_tool atomadd --text T / atomfind --text T
"""
import ctypes
import ctypes.wintypes as W
import json
import sys
import threading

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.OpenDesktopW.restype = W.HANDLE
user32.OpenDesktopW.argtypes = [W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD]
user32.SetThreadDesktop.argtypes = [W.HANDLE]
user32.GetThreadDesktop.restype = W.HANDLE
user32.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD)]
user32.SetClipboardData.argtypes = [W.UINT, W.HANDLE]
user32.SetClipboardData.restype = W.HANDLE
user32.GetClipboardData.restype = W.HANDLE
user32.GetClipboardData.argtypes = [W.UINT]
user32.OpenClipboard.argtypes = [W.HWND]
user32.RegisterClipboardFormatW.argtypes = [W.LPCWSTR]
kernel32.GlobalAlloc.restype = W.HGLOBAL
kernel32.GlobalAlloc.argtypes = [W.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = W.LPVOID
kernel32.GlobalLock.argtypes = [W.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [W.HGLOBAL]
kernel32.GlobalAddAtomW.argtypes = [W.LPCWSTR]
kernel32.GlobalAddAtomW.restype = W.ATOM
kernel32.GlobalFindAtomW.argtypes = [W.LPCWSTR]
kernel32.GlobalFindAtomW.restype = W.ATOM
kernel32.GlobalDeleteAtom.argtypes = [W.ATOM]


class KI(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MI(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MI), ("ki", KI), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


user32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]


def arg(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def emit(**kw):
    print(json.dumps(kw, ensure_ascii=False), flush=True)


def desk():
    h = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())
    b = ctypes.create_unicode_buffer(128)
    n = W.DWORD()
    user32.GetUserObjectInformationW(h, 2, b, 256, ctypes.byref(n))
    return b.value


def set_text(text):
    data = text.encode("utf-16-le") + b"\0\0"
    g = kernel32.GlobalAlloc(0x2, len(data))
    p = kernel32.GlobalLock(g)
    ctypes.memmove(p, data, len(data))
    kernel32.GlobalUnlock(g)
    user32.SetClipboardData(13, g)


def set_flag(name):
    """Formats that keep a test token out of Win+V history and cloud sync."""
    g = kernel32.GlobalAlloc(0x2, 4)
    p = kernel32.GlobalLock(g)
    ctypes.memmove(p, b"\0\0\0\0", 4)
    kernel32.GlobalUnlock(g)
    user32.SetClipboardData(user32.RegisterClipboardFormatW(name), g)


def work():
    cmd = sys.argv[1]
    if cmd == "keys":
        text = arg("--text")
        arr = (INPUT * (len(text) * 2))()
        for i, ch in enumerate(text):
            for j, up in enumerate((0, 2)):
                it = arr[i * 2 + j]
                it.type = 1
                it.u.ki = KI(0, ord(ch), 0x0004 | up, 0, 0)
        ctypes.set_last_error(0)
        n = user32.SendInput(len(arr), arr, ctypes.sizeof(INPUT))
        emit(ok=True, desk=desk(), sent=n, of=len(arr), err=ctypes.get_last_error())
    elif cmd == "mouse":
        it = INPUT(0)
        it.u.mi = MI(int(arg("--dx", "1")), int(arg("--dy", "0")), 0, 0x0001, 0, 0)
        ctypes.set_last_error(0)
        n = user32.SendInput(1, ctypes.byref(it), ctypes.sizeof(INPUT))
        emit(ok=True, desk=desk(), sent=n, err=ctypes.get_last_error())
    elif cmd == "clipset":
        ctypes.set_last_error(0)
        if not user32.OpenClipboard(None):
            emit(ok=False, desk=desk(), stage="OpenClipboard", err=ctypes.get_last_error())
            return
        user32.EmptyClipboard()
        set_text(arg("--text"))
        set_flag("ExcludeClipboardContentFromMonitorProcessing")
        set_flag("CanIncludeInClipboardHistory")
        set_flag("CanUploadToCloudClipboard")
        user32.CloseClipboard()
        emit(ok=True, desk=desk(), seq=user32.GetClipboardSequenceNumber())
    elif cmd == "clipget":
        ctypes.set_last_error(0)
        if not user32.OpenClipboard(None):
            emit(ok=False, desk=desk(), stage="OpenClipboard", err=ctypes.get_last_error())
            return
        g = user32.GetClipboardData(13)
        val = None
        if g:
            p = kernel32.GlobalLock(g)
            val = ctypes.wstring_at(p)
            kernel32.GlobalUnlock(g)
        user32.CloseClipboard()
        emit(ok=True, desk=desk(), match=(val == arg("--expect")), seq=user32.GetClipboardSequenceNumber())
    elif cmd == "atomadd":
        emit(ok=True, desk=desk(), atom=kernel32.GlobalAddAtomW(arg("--text")))
    elif cmd == "atomfind":
        emit(ok=True, desk=desk(), atom=kernel32.GlobalFindAtomW(arg("--text")))
    elif cmd == "atomdel":
        a = kernel32.GlobalFindAtomW(arg("--text"))
        if a:
            kernel32.GlobalDeleteAtom(a)
        emit(ok=True)


def body():
    try:
        name = arg("--attach")
        if name:
            d = user32.OpenDesktopW(name, 0, False, 0x10000000)
            if not d or not user32.SetThreadDesktop(d):
                emit(ok=False, stage="attach", err=ctypes.get_last_error())
                return
        work()
    except Exception as e:  # noqa: BLE001  the error is the finding
        emit(ok=False, stage="exception", err=repr(e)[:400])


t = threading.Thread(target=body)
t.start()
t.join()
