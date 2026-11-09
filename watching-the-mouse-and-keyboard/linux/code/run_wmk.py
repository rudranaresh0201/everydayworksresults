#!/usr/bin/python3
"""Linux X11 round of watching-the-mouse-and-keyboard, unattended, on a private Xvfb display (code/xs).
Input is injected with xdotool (XTest) INTO THE PRIVATE DISPLAY ONLY; XRecord records it like real input.
Nothing typed is kept: the logger writes key categories only.

  run_wmk.py sweep      Task 3: D = 100..2000 ms (+5 s, 30 s, 120 s), 3 repetitions: F9, slow click, 5 clicks
  run_wmk.py flood      the slow callback held 60 s while 20,000 pointer moves + 200 clicks are injected
  run_wmk.py cbtime     Q7: 1,000 key presses and 300 clicks, callback timing from the logger
  run_wmk.py grab       a window holding a keyboard grab (what X11 password prompts do): does XRecord still see keys?
Output: /var/tmp/wmk-run/out/<part>.jsonl"""
import json, os, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
XS = f"{HERE}/xs"; OUT = "/var/tmp/wmk-run/out"; XREC = "/var/tmp/wmk-target/release/xrec"; DISP = 72

def xs(*a, **k): return subprocess.run([XS, *map(str, a)], capture_output=True, text=True, **k)
def xdo(*a):
    t = time.monotonic(); subprocess.run([XS, "run", str(DISP), "xdotool", *map(str, a)], capture_output=True); return t

class Logger:
    def __init__(self, *args):
        self.p = subprocess.Popen([XS, "run", str(DISP), XREC, *args], stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = []; self.ready = threading.Event()
        threading.Thread(target=self.read, daemon=True).start(); self.ready.wait(10)
    def read(self):
        for l in self.p.stdout:
            try: d = json.loads(l)
            except Exception: continue
            if d.get("ready"): self.ready.set()
            self.lines.append(d)
    def stop(self):
        xs("kill", DISP, "xrec"); time.sleep(0.3)
        try: self.p.wait(3)
        except Exception: self.p.kill()
def write(part, d):
    with open(f"{OUT}/{part}.jsonl", "a") as f: f.write(json.dumps(d) + "\n")

def sweep():
    for D in (100, 200, 250, 300, 350, 400, 500, 750, 1000, 2000, 5000, 30000, 120000):
        for rep in range(3):
            lg = Logger("--delay-ms", str(D)); time.sleep(0.5)
            xdo("key", "F9"); t_slow = xdo("click", 1)
            t_norm = []
            for _ in range(5): time.sleep(0.1); t_norm.append(xdo("click", 1))
            time.sleep(D / 1000 + 2.5)               # let the stall end and the queue drain
            ev = lg.lines; lg.stop()
            presses = [e for e in ev if e.get("ev") == "button_press"]
            slow = next((e for e in ev if "slow" in e), None)
            after = presses[1:]                      # every press after the slow one
            lat = [round((e["t"] - tn) * 1000, 1) for e, tn in zip(after, t_norm)]
            d = {"D": D, "rep": rep, "slow_applied": bool(slow), "normal_clicks_sent": 5, "normal_clicks_received": len(after),
                 "lost": 5 - len(after), "closed": [e for e in ev if "closed" in e], "categories": [e["category"] for e in ev if "category" in e],
                 "delivery_delay_ms": lat, "watchdog_lines": len([e for e in ev if e.get("watchdog")])}
            write("sweep", d)
            print(f"  D={D} #{rep}: received {len(after)}/5, closed={d['closed']}, delay ms {lat}", flush=True)

def flood():
    lg = Logger("--delay-ms", "60000", "--motion"); time.sleep(0.5)
    xdo("key", "F9"); t0 = xdo("click", 1)
    sent_moves = 0; sent_clicks = 0
    for batch in range(20):                         # 20 x 1,000 moves, alternating positions so none is a no-op
        args = []
        for i in range(1000): args += ["mousemove", str(100 + (i % 2) * 7 + batch), str(100 + (i % 3))]
        xdo(*args); sent_moves += 1000
        xdo("click", "--repeat", "10", "--delay", "5", 1); sent_clicks += 10
    t_sent = time.monotonic()
    time.sleep(max(0, 60 - (t_sent - t0)) + 20)
    ev = lg.lines; lg.stop()
    moves = len([e for e in ev if e.get("ev") == "motion"]); clicks = len([e for e in ev if e.get("ev") == "button_press"]) - 1
    d = {"stall_s": 60, "moves_sent": sent_moves, "moves_received": moves, "clicks_sent": sent_clicks, "clicks_received": clicks,
         "closed": [e for e in ev if "closed" in e], "inject_s": round(t_sent - t0, 1),
         "last_event_after_stall_s": round(max((e["t"] for e in ev if "ev" in e), default=t0) - t0, 1)}
    write("flood", d); print("  flood", d, flush=True)
    # The same burst with NO stall, as the control: how many moves does XTest+XRecord deliver at all?
    lg = Logger("--motion"); time.sleep(0.5)
    for batch in range(5):
        args = []
        for i in range(1000): args += ["mousemove", str(100 + (i % 2) * 7 + batch), str(100 + (i % 3))]
        xdo(*args)
    time.sleep(3); ev = lg.lines; lg.stop()
    write("flood", {"control_no_stall": True, "moves_sent": 5000, "moves_received": len([e for e in ev if e.get("ev") == "motion"])})
    print("  control: moves received", len([e for e in ev if e.get("ev") == "motion"]), "of 5000", flush=True)

def cbtime():
    lg = Logger(); time.sleep(0.5)
    for _ in range(10): xdo("key", "--delay", "5", *(["a", "1", "space"] * 33 + ["a"]))   # 1,000 presses, categories only
    for _ in range(3): xdo("click", "--repeat", "100", "--delay", "5", 1)
    time.sleep(4.5); ev = lg.lines; lg.stop()
    wd = [e for e in ev if e.get("watchdog")][-1]
    d = {"key_presses_received": len([e for e in ev if e.get("ev") == "key_press"]), "clicks_received": len([e for e in ev if e.get("ev") == "button_press"]),
         "callbacks": wd["cb_n"], "cb_median_us": wd["cb_median_us"], "cb_max_us": wd["cb_max_us"]}
    write("cbtime", d); print("  cbtime", d, flush=True)

def grab():
    """grabber.py takes a GDK keyboard grab (XGrabKeyboard underneath, as password prompts do) and logs the
    keys IT receives as categories. The logger runs alongside. 20 letter presses injected each way."""
    for with_grab in (False, True):
        log = f"{OUT}/grab-app-{int(with_grab)}.log"
        app = subprocess.Popen([XS, "run", str(DISP), "python3", f"{HERE}/grabber.py", log, "grab" if with_grab else "nograb"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3)
        lg = Logger(); time.sleep(0.5)
        xdo("key", "--delay", "20", *(["a"] * 20)); time.sleep(1.5)
        ev = lg.lines; lg.stop(); xs("kill", DISP, "grabber.py"); time.sleep(1)
        app_lines = open(log).read().splitlines() if os.path.exists(log) else []
        d = {"keyboard_grab": with_grab, "grab_status": [l for l in app_lines if l.startswith("grab")],
             "xrecord_key_presses": len([e for e in ev if e.get("ev") == "key_press"]),
             "app_key_presses": len([l for l in app_lines if l.startswith("key")]), "sent": 20}
        write("grab", d); print("  grab", d, flush=True)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    xs("stop", DISP); print(xs("start", DISP, "a11y-off").stdout.strip())
    xs("run", DISP, "xdotool", "mousemove", 960, 540)
    for p in (sys.argv[1:] or ["cbtime", "grab", "sweep", "flood"]):
        print("==", p, flush=True); globals()[p]()
    xs("stop", DISP)
