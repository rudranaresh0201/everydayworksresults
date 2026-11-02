"""No lock. Opens Chrome with the display already off, and acts. A row counts only if the display stayed off through opening. The first try in run_locked3.py was spoiled by typing at the machine."""
import time

import run_cwm as R
import run_locked2 as L2
import run_treeprobe_child as tree

OUT = "chrome_off.jsonl"


def main():
    R.prepare()
    R.WATCH = R.Watch()
    t0 = time.time()
    while L2.wts_flags() == 0:
        if time.time() - t0 > 3000:
            print("still locked, not run", flush=True)
            return
        time.sleep(2)
    R.set_display_timeout(1)
    try:
        for rep in range(3):
            off, took, low = R.wait_display_off(1200)
            print("rep", rep, "display off", off, "after", took, flush=True)
            if not off:
                R.jl(OUT, dict(event="not run, machine in use", rep=rep))
                return
            time.sleep(5)
            t = R.Web()
            try:
                t.open()
                time.sleep(3)
                r0 = L2.routes()
                seen = tree.count(t, *L2.SEEN["web-set"])
                calls = t.act(False)
                time.sleep(0.5)
                v = t.verify()
                r1 = L2.routes()
                R.jl(OUT, dict(event="cell", rep=rep, display_when_acting=r0["display"], display_after=r1["display"], idle=r0["idle"], locked=r0["wts_flags"] == 0, seen=seen, calls=calls, verify=v))
                print("rep", rep, "display", r0["display"], "->", r1["display"], "idle", r0["idle"], "locked", r0["wts_flags"] == 0, "seen", seen, "worked", v["worked"], flush=True)
                # Does showing the display again bring the page back?
                if r0["display"] == 0:
                    R.display_on()
                    time.sleep(5)
                    seen2 = tree.count(t, *L2.SEEN["web-set"])
                    R.jl(OUT, dict(event="after wake", rep=rep, display=R.WATCH.state, seen=seen2))
                    print("rep", rep, "after wake", seen2, flush=True)
            finally:
                t.close()
    finally:
        R.set_display_timeout(0)
        R.Web().kill()


main()
print("done", flush=True)
