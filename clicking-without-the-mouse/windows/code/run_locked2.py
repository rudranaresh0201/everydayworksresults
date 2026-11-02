"""Second lock. Measures which lock checks see the lock, then acts with the screen locked AND the display off, and starts apps while locked.

A row counts as locked only if WTS reported the session locked at that moment. Waits for an idle machine before locking.
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import threading
import time

import run_cwm as R
import run_treeprobe_child as tree

OUT = "locked2.jsonl"
SEEN = {"calc-press": ("CalculatorApp.exe", 50000, "Seven"), "editor-set": ("Notepad.exe", 50030, ""), "checkbox": ("SystemSettings.exe", 50002, R.Settings.box), "web-set": ("chrome.exe", 50004, "Amount")}


def wts_flags():
    """WTSSessionInfoEx SessionFlags: 0 locked, 1 unlocked, -1 unknown."""
    w = ctypes.WinDLL("wtsapi32")
    p = ctypes.c_void_p()
    n = W.DWORD()
    if not w.WTSQuerySessionInformationW(None, W.DWORD(0xFFFFFFFF), 25, ctypes.byref(p), ctypes.byref(n)):
        return None
    flags = ctypes.cast(p.value + 16, ctypes.POINTER(ctypes.c_long)).contents.value
    w.WTSFreeMemory(p)
    return flags


def input_desktop():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.OpenInputDesktop.restype = ctypes.c_void_p
    h = u.OpenInputDesktop(0, False, 0x0100)
    if not h:
        return dict(opened=False, err=ctypes.get_last_error(), name=None)
    buf = ctypes.create_unicode_buffer(64)
    n = W.DWORD()
    u.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD)]
    u.CloseDesktop.argtypes = [ctypes.c_void_p]
    u.GetUserObjectInformationW(h, 2, buf, 128, ctypes.byref(n))
    u.CloseDesktop(h)
    return dict(opened=True, err=0, name=buf.value)


def fg_image():
    """Named only for the lock screen's own programs. Anything else stays 'other'."""
    h = R.u.GetForegroundWindow()
    if not h:
        return None
    try:
        name = R.psutil.Process(R.pid_of(h)).name()
    except R.psutil.Error:
        return "unknown"
    return name if name.lower() in ("lockapp.exe", "logonui.exe") else "other"


def routes():
    return dict(wts_flags=wts_flags(), input_desktop=input_desktop(), fg=fg_image(), display=R.WATCH.state, idle=R.idle_s())


def beat():
    while True:
        R.jl("lock_routes.jsonl", routes())
        time.sleep(5)


def cell(name, t, af, rep, kind):
    r0 = routes()
    calls = t.act(af)
    time.sleep(0.5)
    v = t.verify()
    time.sleep(1)
    r1 = routes()
    R.jl(OUT, dict(event="cell", kind=kind, test=name, autofocus=af, rep=rep, locked_before=r0["wts_flags"] == 0, locked_after=r1["wts_flags"] == 0, display_before=r0["display"], display_after=r1["display"], idle_before=r0["idle"], idle_after=r1["idle"], calls=calls, verify=v))
    print(kind, name, "af", int(af), "rep", rep, "worked", v["worked"], "locked", r0["wts_flags"] == 0, r1["wts_flags"] == 0, "display", r0["display"], "->", r1["display"], [c.get("ok") if c.get("ok") else c.get("stage") for c in calls], flush=True)


def main():
    R.prepare()
    R.notepad_aside()
    R.WATCH = R.Watch()
    print("routes now", routes(), flush=True)
    t0 = time.time()
    while R.idle_s() < 150:
        if time.time() - t0 > 1500:
            print("machine never idle, not locking", flush=True)
            R.jl(OUT, dict(event="not run, machine in use"))
            return
        time.sleep(2)
    opened = {}
    R.set_display_timeout(1)
    try:
        for T in R.TARGETS:
            t = T()
            t.open()
            opened[t.name] = t
        threading.Thread(target=beat, daemon=True).start()
        time.sleep(2)
        ctypes.windll.user32.LockWorkStation()
        R.jl(OUT, dict(event="lock asked"))
        time.sleep(15)
        print("after lock", routes(), flush=True)
        off, took, low = R.wait_display_off(300)
        R.jl(OUT, dict(event="display off", off=off, after_s=took, lowest_idle=low, routes=routes()))
        print("display off", off, "after", took, flush=True)
        if not off:
            return
        time.sleep(10)
        for name, t in opened.items():
            seen = tree.count(t, *SEEN[name])
            R.jl(OUT, dict(event="tree", test=name, display=R.WATCH.state, locked=wts_flags() == 0, seen=seen))
            print(name, "tree", seen, flush=True)
        for name, t in opened.items():
            for rep in range(2):
                cell(name, t, False, rep, "open before lock")
        for name, t in opened.items():
            R.wait_display_off(120)
            time.sleep(2)
            cell(name, t, True, 0, "open before lock")
        for T in R.TARGETS:
            name = T.name
            opened[name].close()
            del opened[name]
            R.wait_display_off(120)
            t = T()
            t0 = time.time()
            try:
                h = t.open()
                appeared = round(time.time() - t0, 1) if h else None
                r0 = routes()
                seen = tree.count(t, *SEEN[name]) if h else None
                calls = t.act(False) if h else []
                time.sleep(0.5)
                v = t.verify() if h else None
                R.jl(OUT, dict(event="started while locked", test=name, window_after_s=appeared, routes=r0, seen=seen, calls=calls, verify=v, locked_after=wts_flags() == 0))
                print("started", name, "window", appeared, "locked", r0["wts_flags"] == 0, "display", r0["display"], "seen", seen, "worked", (v or {}).get("worked"), flush=True)
            except Exception as e:  # noqa: BLE001  a failure here is a result
                R.jl(OUT, dict(event="started while locked", test=name, error=repr(e)[:300]))
                print("started", name, "error", repr(e)[:200], flush=True)
            finally:
                t.close()
        R.jl(OUT, dict(event="end", routes=routes()))
    finally:
        R.set_display_timeout(0)
        for t in opened.values():
            try:
                t.close()
            except Exception as e:  # noqa: BLE001
                R.jl(OUT, dict(event="close failed", test=t.name, error=repr(e)[:200]))
        R.notepad_restore()
        R.Web().kill()
    print("finished, waiting for the password", flush=True)
    while wts_flags() == 0:
        R.jl("lock_routes.jsonl", routes())
        time.sleep(1)
    R.jl("lock_routes.jsonl", dict(routes(), note="first sample after unlock"))
    time.sleep(5)
    t = R.Settings()
    t.open()
    before = t.state()
    after = R.restore_checkbox(t)
    R.jl("after_unlock.jsonl", dict(lock=2, checkbox_before=before, checkbox_after=after, original=R.Settings.original))
    print("after unlock checkbox", before, "->", after, "original", R.Settings.original, flush=True)
    t.close()


if __name__ == "__main__":
    main()
    print("done", flush=True)
