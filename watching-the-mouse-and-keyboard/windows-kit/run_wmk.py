"""Driver for watching-the-mouse-and-keyboard on Windows.

  python run_wmk.py machine                 registry LowLevelHooksTimeout, versions          (safe)
  python run_wmk.py smoke                   hook sees 5 injected clicks + 5 keys              (takes the pointer ~5 s)
  python run_wmk.py sweep [reps]            Task 3: D x reps, 5 normal clicks + 5 later clicks
  python run_wmk.py repeat                  how many slow callbacks in a row before Windows removes the hook
  python run_wmk.py flood                   a stall during 2,000 moves + 50 clicks
  python run_wmk.py cbtime                  Q7: callback duration over 1,000 keys + 300 clicks
  python run_wmk.py watchdog [reps]         Task 4: probe and poll watchdogs, time to notice, events lost, revive
  python run_wmk.py elevated                Task 5.1: NEEDS THE PERSON (UAC prompt, then type and click by hand)

Everything except `machine` and `elevated` injects input with SendInput into a grey window this
script opens (target.py). Leave the machine alone while they run: a real click or key in between
is logged too and the stage marks the trial "disturbed" if it sees one (inj = false).

Output: out/<stage>.jsonl (one row per trial) and out/raw/<stage>-<trial>.hook.jsonl. Keys are
categories only. Build the hook first:  cargo build --release --manifest-path hook/Cargo.toml
"""
import json
import os
import platform
import queue
import subprocess
import sys
import threading
import time
import winreg

import winput as wi

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "hook", "target", "release", "hook.exe")
OUT = os.path.join(HERE, "out")
RAW = os.path.join(OUT, "raw")
os.makedirs(RAW, exist_ok=True)
VK_F9 = 0x78
SWEEP_D = [100, 200, 250, 300, 350, 400, 500, 750, 1000, 2000, 5000]


def write(stage, row):
    row["stage"] = stage
    row["when"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(OUT, f"{stage}.jsonl"), "a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row)[:300])


class Hook:
    """hook.exe as a child; its lines are collected with the time they reached us."""

    def __init__(self, name, *args):
        self.name = name
        self.lines = []
        self.q = queue.Queue()
        self.p = subprocess.Popen([HOOK, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()
        self.ready = self.wait_for("ready", 5)
        if not self.ready or not self.ready.get("mouse_hook"):
            raise SystemExit(f"hook did not start: {self.ready}")

    def _read(self):
        for line in self.p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            d["q_read"] = wi.qpc()
            self.lines.append(d)
            self.q.put(d)

    def wait_for(self, ev, timeout):
        end = time.time() + timeout
        for d in list(self.lines):
            if d.get("ev") == ev:
                return d
        while time.time() < end:
            try:
                d = self.q.get(timeout=0.05)
            except queue.Empty:
                continue
            if d.get("ev") == ev:
                return d
        return None

    def stop(self):
        try:
            self.p.stdin.write("q\n")
            self.p.stdin.flush()
        except OSError:
            pass
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
        time.sleep(0.2)
        with open(os.path.join(RAW, f"{self.name}.hook.jsonl"), "w") as f:
            for d in self.lines:
                f.write(json.dumps(d) + "\n")
        return self

    def ev(self, *kinds):
        return [d for d in self.lines if d.get("ev") in kinds]

    def tagged(self, kind, lo, hi):
        """events of this kind whose dwExtraInfo tag is in [lo, hi)"""
        return {d["extra"]: d for d in self.lines if d.get("ev") == kind and lo <= d.get("extra", 0) < hi}

    def disturbed(self):
        return sum(1 for d in self.lines if d.get("inj") is False and d.get("ev") in ("ldown", "rdown", "kdown"))


class Target:
    def __init__(self, name):
        self.path = os.path.join(RAW, f"{name}.target.jsonl")
        if os.path.exists(self.path):
            os.remove(self.path)
        self.p = subprocess.Popen([sys.executable, os.path.join(HERE, "target.py"), self.path, "200", "200", "500", "400"])
        for _ in range(100):
            time.sleep(0.1)
            r = self.read()
            if r and r[0].get("ev") == "target_ready":
                l, t, rr, b = r[0]["rect"]
                self.cx, self.cy = (l + rr) // 2, (t + b) // 2
                return
        raise SystemExit("target window did not start")

    def read(self):
        try:
            with open(self.path) as f:
                return [json.loads(x) for x in f if x.strip()]
        except OSError:
            return []

    def downs_after(self, q):
        return [d for d in self.read() if d.get("ev") == "app_down" and d["q"] >= q]

    def close(self):
        self.p.terminate()


def lltimeout():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as k:
            v, t = winreg.QueryValueEx(k, "LowLevelHooksTimeout")
            return {"present": True, "value": v, "type": t}
    except FileNotFoundError:
        return {"present": False}


def machine():
    ver = subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            disp = winreg.QueryValueEx(k, "DisplayVersion")[0]
            build = winreg.QueryValueEx(k, "CurrentBuild")[0]
            ubr = winreg.QueryValueEx(k, "UBR")[0]
    except OSError:
        disp = build = ubr = None
    rustc = subprocess.run(["rustc", "--version"], capture_output=True, text=True).stdout.strip()
    write("machine", {"ver": ver, "display_version": disp, "build": f"{build}.{ubr}", "cpu": platform.processor(),
                      "LowLevelHooksTimeout": lltimeout(), "python": sys.version.split()[0], "rustc": rustc, "qpf": wi.QPF})


def clicks(t, tag0, n, gap_ms):
    sent = []
    for i in range(n):
        r = wi.click(t.cx, t.cy, tag=tag0 + i)
        r["tag"] = tag0 + i
        sent.append(r)
        wi.sleep_ms(gap_ms)
    return sent


def one_trial(stage, D, rep, t, slow_count=1):
    name = f"{stage}-D{D}-r{rep}"
    h = Hook(name, "--delay-ms", str(D), "--slow-count", str(slow_count), "--no-moves")
    wi.move_to(t.cx, t.cy)
    wi.sleep_ms(300)
    f9 = wi.key(VK_F9, tag=1000)
    wi.sleep_ms(200)
    slow = wi.click(t.cx, t.cy, tag=2000)
    normal = clicks(t, 3001, 5, 100)
    wi.sleep_ms(max(D, 1000) + 1500)
    later = clicks(t, 4001, 5, 100)
    wi.sleep_ms(800)
    h.stop()
    got_n = h.tagged("ldown", 3001, 3006)
    got_l = h.tagged("ldown", 4001, 4006)
    delays = [round(wi.ms_between(s["q_send"], got_n[s["tag"]]["q"]), 1) if s["tag"] in got_n else None for s in normal]
    app = t.downs_after(slow["q_send"])
    unhook = (h.ev("unhook") or [{}])[0]
    row = {"D_ms": D, "rep": rep, "slow_seen": 2000 in h.tagged("ldown", 2000, 2001), "slow_begin": bool(h.ev("slow_begin")),
           "slow_end": bool(h.ev("slow_end")), "normal_received": len(got_n), "later_received": len(got_l),
           "normal_delay_ms": delays,
           "sendinput_blocked_ms": [round(wi.ms_between(s["q_send"], s["q_returned"]), 1) for s in [slow] + normal],
           "app_received_downs": len(app), "unhook": unhook, "other_lines": sorted({d.get("ev") for d in h.lines} - {"ldown", "lup", "kdown", "kup", "move", "ready", "slow_begin", "slow_end", "unhook", "cbstats"}),
           "disturbed": h.disturbed(), "f9_sent": f9["accepted"]}
    write(stage, row)
    return row


def smoke():
    t = Target("smoke")
    h = Hook("smoke", "--no-moves")
    wi.move_to(t.cx, t.cy)
    wi.sleep_ms(300)
    clicks(t, 1, 5, 150)
    for i in range(5):
        wi.key(ord("A"), tag=100 + i)
        wi.sleep_ms(100)
    wi.sleep_ms(500)
    h.stop()
    t.close()
    write("smoke", {"clicks_seen": len(h.tagged("ldown", 1, 6)), "keys_seen": len(h.tagged("kdown", 100, 105)),
                    "key_cats": sorted({d.get("cat") for d in h.ev("kdown")}), "injected_flag": sorted({d.get("inj") for d in h.ev("ldown")}),
                    "unhook": (h.ev("unhook") or [{}])[0], "cbstats": (h.ev("cbstats") or [{}])[0]})


def sweep(reps=3):
    t = Target("sweep")
    for D in SWEEP_D:
        for r in range(reps):
            one_trial("sweep", D, r, t)
            time.sleep(1)
    t.close()


def repeat():
    """Windows docs say a hook that times out is passed over and, on Windows 7+, removed. Is it
    removed on the first timeout, or after several? Each left click after F9 is slow (D ms)."""
    t = Target("repeat")
    for D in (400, 1000, 2000):
        for rep in range(2):
            name = f"repeat-D{D}-r{rep}"
            h = Hook(name, "--delay-ms", str(D), "--slow-count", "20", "--no-moves")
            wi.move_to(t.cx, t.cy)
            wi.sleep_ms(300)
            wi.key(VK_F9, tag=1000)
            wi.sleep_ms(200)
            sent = clicks(t, 5001, 15, D + 400)
            wi.sleep_ms(1500)
            later = clicks(t, 6001, 5, 100)
            wi.sleep_ms(800)
            h.stop()
            got = h.tagged("ldown", 5001, 5016)
            write("repeat", {"D_ms": D, "rep": rep, "slow_clicks_sent": len(sent), "seen_tags": sorted(t_ - 5000 for t_ in got),
                             "slow_callbacks_run": len(h.ev("slow_begin")), "later_received": len(h.tagged("ldown", 6001, 6006)),
                             "unhook": (h.ev("unhook") or [{}])[0], "disturbed": h.disturbed()})
    t.close()


def flood():
    t = Target("flood")
    for D in (250, 2000):
        for rep in range(2):
            name = f"flood-D{D}-r{rep}"
            h = Hook(name, "--delay-ms", str(D))
            wi.move_to(t.cx, t.cy)
            wi.sleep_ms(300)
            wi.key(VK_F9, tag=1000)
            wi.sleep_ms(200)
            wi.click(t.cx, t.cy, tag=2000)
            q0 = wi.qpc()
            for i in range(2000):
                wi.move_rel(1 if i % 2 == 0 else -1, 0, tag=10000 + i)
                if i % 40 == 39:
                    wi.click(t.cx, t.cy, tag=20000 + i // 40)
            q1 = wi.qpc()
            wi.sleep_ms(D + 3000)
            h.stop()
            write("flood", {"D_ms": D, "rep": rep, "inject_ms": round(wi.ms_between(q0, q1), 1),
                            "moves_received": len(h.tagged("move", 10000, 12000)), "moves_sent": 2000,
                            "clicks_received": len(h.tagged("ldown", 20000, 20050)), "clicks_sent": 50,
                            "unhook": (h.ev("unhook") or [{}])[0], "disturbed": h.disturbed()})
    t.close()


def cbtime():
    t = Target("cbtime")
    h = Hook("cbtime", "--no-moves")
    wi.move_to(t.cx, t.cy)
    wi.sleep_ms(300)
    for i in range(1000):
        wi.key(ord("A") + i % 26, tag=30000 + i)
        if i % 50 == 49:
            wi.sleep_ms(20)
    clicks(t, 40000, 300, 30)
    wi.sleep_ms(1000)
    h.stop()
    write("cbtime", {"keys_seen": len(h.tagged("kdown", 30000, 31000)), "clicks_seen": len(h.tagged("ldown", 40000, 40300)),
                     "cbstats": (h.ev("cbstats") or [{}])[0], "build": "release", "disturbed": h.disturbed(),
                     "note": "duration = callback entry to after the channel hand-off, QPC ticks; moves from the clicks' absolute moves are included"})


def watchdog(reps=3, D=None):
    """Make Windows drop the hook, then keep 'using the computer' (a tagged click every 200 ms and
    pointer moves every 50 ms) for 20 s. D defaults to 3 s; set it from the sweep's threshold."""
    D = D or 3000
    t = Target("watchdog")
    for mode in ("probe", "poll"):
        for rep in range(reps):
            name = f"watchdog-{mode}-r{rep}"
            h = Hook(name, "--delay-ms", str(D), "--watchdog", mode, "--watchdog-ms", "2000", "--revive")
            wi.move_to(t.cx, t.cy)
            wi.sleep_ms(500)
            wi.key(VK_F9, tag=1000)
            wi.sleep_ms(200)
            q_slow = wi.click(t.cx, t.cy, tag=2000)["q_send"]
            sent = []
            end = time.time() + 20
            i = 0
            while time.time() < end:
                if i % 4 == 0:
                    r = wi.click(t.cx + (i % 20), t.cy, tag=50000 + i)
                    r["tag"] = 50000 + i
                    sent.append(r)
                else:
                    wi.move_rel(3 if (i // 4) % 2 == 0 else -3, 0, tag=0)
                i += 1
                wi.sleep_ms(50)
            wi.sleep_ms(1000)
            h.stop()
            got = h.tagged("ldown", 50000, 50000 + i)
            lost_tags = [s["tag"] for s in sent if s["tag"] not in got]
            wd = h.ev("watchdog")
            first_lost = next((d for d in wd if d.get("lost")), None)
            rein = h.ev("reinstalled")
            last_before_gap = max((got[s]["q"] for s in got if lost_tags and s < lost_tags[0]), default=None)
            write("watchdog", {"mode": mode, "rep": rep, "D_ms": D, "clicks_sent": len(sent), "clicks_lost": len(lost_tags),
                               "first_lost_tag": lost_tags[0] - 50000 if lost_tags else None,
                               "noticed_ms_after_slow_click": round(wi.ms_between(q_slow, first_lost["q"]), 1) if first_lost else None,
                               "noticed_ms_after_last_event": round(wi.ms_between(last_before_gap, first_lost["q"]), 1) if first_lost and last_before_gap else None,
                               "reinstalls": len(rein), "reinstall_rows": rein[:3], "watchdog_rows": len(wd),
                               "watchdog_lost_rows": sum(1 for d in wd if d.get("lost")),
                               "disturbed": h.disturbed()})
    t.close()


def elevated():
    """Task 5.1. The person approves a UAC prompt, then types and clicks in two Notepads by hand."""
    import ctypes
    print("\nThis part needs you. It opens Notepad twice: once normally, once as administrator (a UAC prompt).")
    print("Do not type anything private: only the letters asked for. The logger keeps key CATEGORIES only.\n")
    for kind in ("normal", "admin"):
        before = set(_notepad_windows())
        if kind == "normal":
            subprocess.Popen(["notepad.exe"])
        else:
            print("Approve the UAC prompt (Yes).")
            ctypes.windll.shell32.ShellExecuteW(None, "runas", "notepad.exe", None, None, 1)
        hwnd = None
        for _ in range(300):
            time.sleep(0.1)
            new = [w for w in _notepad_windows() if w not in before]
            if new:
                hwnd = new[0]
                break
        if not hwnd:
            write("elevated", {"kind": kind, "error": "no new Notepad window"})
            continue
        time.sleep(1.5)
        rc = wi.rect(hwnd)
        pid = ctypes.c_ulong()
        wi.u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = Hook(f"elevated-{kind}", "--poll-ms", "200")
        q0 = wi.qpc()
        input(f"\n[{kind}] Click inside the new Notepad, type the 10 letters  qwertyuiop , click 5 times inside it,\n"
              "then move the pointer around over it for about 5 seconds. Do not move the window.\n"
              "Then click this terminal and press Enter. ")
        q1 = wi.qpc()
        h.stop()
        inside = lambda d: rc[0] <= d.get("x", -1) < rc[2] and rc[1] <= d.get("y", -1) < rc[3]
        win = [d for d in h.lines if q0 <= d.get("q", 0) <= q1]
        polls_in = [d for d in win if d.get("ev") == "poll" and d.get("pid") == pid.value]
        moves_in = [d for d in win if d.get("ev") == "move" and inside(d)]
        downs_in = [d for d in win if d.get("ev") == "ldown" and inside(d)]
        letters = [d for d in win if d.get("ev") == "kdown" and d.get("cat") == "letter"]
        write("elevated", {"kind": kind, "notepad_pid": pid.value, "rect": rc, "seconds": round(wi.ms_between(q0, q1) / 1000, 1),
                           "hook_moves_over_notepad": len(moves_in), "hook_clicks_over_notepad": len(downs_in),
                           "hook_letter_keys": len(letters), "poll_changes_over_notepad": len(polls_in),
                           "poll_detector_fires": len(polls_in) > 0 and len(moves_in) == 0})
        print("Close that Notepad without saving (Don't save). ")
        input("Press Enter when it is closed. ")


def _notepad_windows():
    import ctypes
    import ctypes.wintypes as W
    found = []
    ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(h, _):
        b = ctypes.create_unicode_buffer(64)
        wi.u32.GetClassNameW(h, b, 64)
        if b.value == "Notepad" and wi.u32.IsWindowVisible(h):
            found.append(h)
        return True
    wi.u32.EnumWindows(ENUM(cb), 0)
    return found


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    arg = [int(a) for a in sys.argv[2:]]
    {"machine": machine, "smoke": smoke, "sweep": sweep, "repeat": repeat, "flood": flood, "cbtime": cbtime,
     "watchdog": watchdog, "elevated": elevated}[st](*arg)
