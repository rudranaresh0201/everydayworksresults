"""Does a 1-minute timeout turn the display off here, and what holds it on? Logs display state, idle time and the system execution state."""
import ctypes, json, sys, time
import run_cwm as R
class L(ctypes.Structure):
    _fields_ = [("s", ctypes.c_uint), ("t", ctypes.c_uint)]
def idle():
    l = L(); l.s = 8; ctypes.windll.user32.GetLastInputInfo(ctypes.byref(l))
    return round((ctypes.windll.kernel32.GetTickCount() - l.t) / 1000)
def es():
    v = ctypes.c_ulong(0)
    ctypes.windll.powrprof.CallNtPowerInformation(16, None, 0, ctypes.byref(v), 4)
    return hex(v.value)
w = R.Watch()
R.set_display_timeout(1)
t0 = time.time(); rows = []
try:
    while time.time() - t0 < int(sys.argv[1]):
        r = dict(s=round(time.time() - t0), display=w.state, idle=idle(), es=es())
        rows.append(r); print(json.dumps(r), flush=True)
        if w.state == 0:
            time.sleep(5); print("off, then", json.dumps(dict(display=w.state, idle=idle())), flush=True); break
        time.sleep(10)
finally:
    R.set_display_timeout(0)
    R.display_on()
