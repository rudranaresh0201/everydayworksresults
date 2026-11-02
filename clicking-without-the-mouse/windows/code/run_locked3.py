"""Separates two causes of the web failure in the second lock, where the apps opened after the display had already gone off.

Part 1, no lock: display off first, then open Chrome and act. Does opening with the display off cause it?
Part 2, third lock: display on, open everything, lock, wait for display off, then act. Do the lock and display off cause it?
"""
import ctypes
import threading
import time

import run_cwm as R
import run_locked2 as L2
import run_treeprobe_child as tree

OUT = "locked3.jsonl"
SEEN = L2.SEEN


def part1():
    off, took, low = R.wait_display_off(300)
    R.jl(OUT, dict(event="part1 display off", off=off, after_s=took, routes=L2.routes()))
    print("part1 display off", off, flush=True)
    if not off:
        return
    time.sleep(5)
    t = R.Web()
    try:
        h = t.open()
        r0 = L2.routes()
        time.sleep(3)
        seen = tree.count(t, *SEEN["web-set"])
        calls = t.act(False)
        time.sleep(0.5)
        v = t.verify()
        R.jl(OUT, dict(event="part1 cell", test="web-set", opened_with_display=r0["display"], locked=r0["wts_flags"] == 0, seen=seen, calls=calls, verify=v, display_after=R.WATCH.state))
        print("part1 web opened with display", r0["display"], "locked", r0["wts_flags"] == 0, "seen", seen, "worked", v["worked"], flush=True)
    finally:
        t.close()


def part2():
    R.display_on()
    time.sleep(3)
    opened = {}
    for T in R.TARGETS:
        R.display_on()
        t = T()
        t.open()
        opened[t.name] = t
    try:
        R.display_on()
        time.sleep(1)
        before = L2.routes()
        R.jl(OUT, dict(event="part2 opened", routes=before))
        print("part2 opened with display", before["display"], flush=True)
        for name, t in opened.items():
            seen = tree.count(t, *SEEN[name])
            R.jl(OUT, dict(event="tree", phase="display on, before lock", test=name, seen=seen))
            print("before lock", name, seen, flush=True)
        ctypes.windll.user32.LockWorkStation()
        R.jl(OUT, dict(event="lock asked"))
        off, took, low = R.wait_display_off(300)
        R.jl(OUT, dict(event="part2 display off", off=off, after_s=took, routes=L2.routes()))
        print("part2 display off", off, "after", took, flush=True)
        if not off:
            return
        time.sleep(10)
        for name, t in opened.items():
            seen = tree.count(t, *SEEN[name])
            R.jl(OUT, dict(event="tree", phase="locked, display off", test=name, display=R.WATCH.state, locked=L2.wts_flags() == 0, seen=seen))
            print("locked and off", name, seen, flush=True)
        for name, t in opened.items():
            for rep in range(2):
                r0 = L2.routes()
                calls = t.act(False)
                time.sleep(0.5)
                v = t.verify()
                r1 = L2.routes()
                R.jl(OUT, dict(event="cell", test=name, rep=rep, locked_before=r0["wts_flags"] == 0, locked_after=r1["wts_flags"] == 0, display_before=r0["display"], display_after=r1["display"], calls=calls, verify=v))
                print("cell", name, "rep", rep, "worked", v["worked"], "locked", r0["wts_flags"] == 0, "display", r0["display"], "->", r1["display"], [c.get("ok") if c.get("ok") else c.get("stage") for c in calls], flush=True)
    finally:
        R.set_display_timeout(0)
        for t in opened.values():
            try:
                t.close()
            except Exception as e:  # noqa: BLE001
                R.jl(OUT, dict(event="close failed", test=t.name, error=repr(e)[:200]))


def main():
    R.prepare()
    R.notepad_aside()
    R.WATCH = R.Watch()
    t0 = time.time()
    print("waiting for an idle machine", flush=True)
    while R.idle_s() < 150:
        if time.time() - t0 > 3000:
            R.jl(OUT, dict(event="not run, machine in use"))
            print("machine in use, not locking", flush=True)
            return
        time.sleep(2)
    R.set_display_timeout(1)
    try:
        threading.Thread(target=L2.beat, daemon=True).start()
        part1()
        part2()
    finally:
        R.set_display_timeout(0)
        R.notepad_restore()
        R.Web().kill()
    print("finished, waiting for the password", flush=True)
    while L2.wts_flags() == 0:
        time.sleep(1)
    time.sleep(5)
    t = R.Settings()
    t.open()
    before = t.state()
    after = R.restore_checkbox(t)
    R.jl("after_unlock.jsonl", dict(lock=3, checkbox_before=before, checkbox_after=after, original=R.Settings.original))
    print("after unlock checkbox", before, "->", after, flush=True)
    t.close()


main()
print("done", flush=True)
