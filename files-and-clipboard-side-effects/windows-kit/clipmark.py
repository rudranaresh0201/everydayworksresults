"""Q6: put test text on the clipboard, with or without the spec's history markers.

  python clipmark.py plain|marked

Marked = the text plus three registered formats, as replay-engine.md "The clipboard" says:
ExcludeClipboardContentFromMonitorProcessing (any data), CanIncludeInClipboardHistory = DWORD 0,
CanUploadToCloudClipboard = DWORD 0. The text is a random test token, never anything of yours.
"""
import ctypes
import ctypes.wintypes as W
import secrets
import sys
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GlobalAlloc.restype = W.HGLOBAL
k32.GlobalAlloc.argtypes = [W.UINT, ctypes.c_size_t]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalLock.argtypes = [W.HGLOBAL]
k32.GlobalUnlock.argtypes = [W.HGLOBAL]
u32.SetClipboardData.argtypes = [W.UINT, W.HANDLE]
u32.SetClipboardData.restype = W.HANDLE
u32.RegisterClipboardFormatW.argtypes = [W.LPCWSTR]
u32.OpenClipboard.argtypes = [W.HWND]
CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x2


def _global(data: bytes):
    h = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    p = k32.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    k32.GlobalUnlock(h)
    return h


def put(marked: bool) -> str:
    tok = f"fcs-{'marked' if marked else 'plain'}-{secrets.token_hex(4)}"
    for _ in range(50):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        raise OSError("clipboard busy")
    try:
        u32.EmptyClipboard()
        u32.SetClipboardData(CF_UNICODETEXT, _global((tok + "\0").encode("utf-16-le")))
        if marked:
            zero = (0).to_bytes(4, "little")
            for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                f = u32.RegisterClipboardFormatW(name)
                u32.SetClipboardData(f, _global(zero))
    finally:
        u32.CloseClipboard()
    return tok


if __name__ == "__main__":
    print(put(sys.argv[1:2] == ["marked"]))
