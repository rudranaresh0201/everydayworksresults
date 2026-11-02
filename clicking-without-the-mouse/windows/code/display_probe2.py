"""Which test app keeps the display on? One app open at a time, 1-minute timeout, nobody touching anything."""
import ctypes, json, time
import run_cwm as R
class L(ctypes.Structure):
    _fields_ = [("s", ctypes.c_uint), ("t", ctypes.c_uint)]
def idle():
    l = L(); l.s = 8; ctypes.windll.user32.GetLastInputInfo(ctypes.byref(l))
    return round((ctypes.windll.kernel32.GetTickCount() - l.t) / 1000)
R.prepare(); R.notepad_aside()
w = R.Watch(); R.WATCH = w
R.set_display_timeout(1)
try:
    for T in R.TARGETS:
        t = T(); t.open()
        R.display_on(); time.sleep(3)
        t0 = time.time(); off = None; mini = 999
        while time.time() - t0 < 100:
            mini = min(mini, idle())
            if w.state == 0:
                off = round(time.time() - t0); break
            time.sleep(2)
        rec = R.jl("display_probe.jsonl", dict(test=t.name, off_after_s=off, display=w.state, idle_at_end=idle(), lowest_idle=mini))
        print(json.dumps(rec), flush=True)
        t.close()
        R.display_on(); time.sleep(3)
finally:
    R.set_display_timeout(0); R.display_on(); R.notepad_restore(); R.Web().kill()
print("done", flush=True)
