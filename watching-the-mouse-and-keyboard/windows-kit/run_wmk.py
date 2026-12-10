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
SWEEP_D = [int(x) for x in os.environ["SWEEP_D"].split(",")] if os.environ.get("SWEEP_D") else [100, 200, 250, 300, 350, 400, 500, 750, 1000, 2000, 5000]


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
                self.pid = r[0]["pid"]
                self.hwnd = r[0]["hwnd"]
                self.focus()
                return
        raise SystemExit("target window did not start")

    def focus(self):
        """Keys go to the foreground window, so make sure it is the grey window before any key is sent.
        If it was minimised or covered (the person looked at their screen), restore and raise it WITHOUT
        clicking, and wait while something else of theirs is in front. Never clicks a protected window.
        (Added on Windows, see NOTES.md.)"""
        import ctypes
        u = wi.u32
        u.IsIconic.argtypes = [ctypes.c_void_p]
        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        end = time.time() + 120
        logged = 0
        while time.time() < end:
            if wi.foreground_pid() == self.pid:
                return
            if u.IsIconic(self.hwnd):
                u.ShowWindow(self.hwnd, 9)  # SW_RESTORE
            u.SetWindowPos(self.hwnd, -1, 200, 200, 500, 400, 0x40)  # topmost again, shown
            wi.key(0xE8)  # an unassigned key: lets SetForegroundWindow through, does nothing
            u.SetForegroundWindow(self.hwnd)
            time.sleep(0.4)
            if wi.foreground_pid() == self.pid:
                self.cx, self.cy = 450, 400
                return
            if logged < 3:
                logged += 1
                b = ctypes.create_unicode_buffer(80)
                u.GetClassNameW(u.GetForegroundWindow(), b, 80)
                write("focus-log", {"waiting_for_target": True, "foreground_class": b.value, "foreground_pid": wi.foreground_pid(),
                                    "target_minimised": bool(u.IsIconic(self.hwnd))})
            time.sleep(1)
        raise SystemExit("target window could not be brought to the front in 120 s; stopping before any key is sent")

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
        t.focus()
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
    t.focus()
    f9 = wi.key(VK_F9, tag=1000)
    wi.sleep_ms(200)
    t.focus()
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
    t.focus()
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
            t.focus()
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
            t.focus()
            wi.key(VK_F9, tag=1000)
            wi.sleep_ms(200)
            t.focus()
            wi.click(t.cx, t.cy, tag=2000)
            q0 = wi.qpc()
            for i in range(2000):
                wi.move_rel(1 if i % 2 == 0 else -1, 0, tag=10000 + i)
                if i % 40 == 39:
                    t.focus()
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
    t.focus()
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
            t.focus()
            wi.key(VK_F9, tag=1000)
            wi.sleep_ms(200)
            q_slow = wi.click(t.cx, t.cy, tag=2000)["q_send"]
            sent = []
            end = time.time() + 20
            i = 0
            while time.time() < end:
                if i % 4 == 0:
                    t.focus()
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


def _inject(rect, tag0):
    """The same tagged input elev_helper.py sends, from this (normal-level) process."""
    l, t, r_, b = rect
    cx, cy = (l + r_) // 2, (t + b) // 2
    sent = {"moves": [], "clicks": [], "keys": []}
    for i in range(20):
        sent["moves"].append(wi.move_to(l + 40 + i * (r_ - l - 80) // 20, cy + 40, tag=tag0 + i)["accepted"])
        wi.sleep_ms(30)
    for i in range(5):
        sent["clicks"].append(wi.click(cx + i * 10, cy + 60, tag=tag0 + 100 + i)["accepted"])
        wi.sleep_ms(150)
    for i, ch in enumerate("QWERTYUIOP"):
        sent["keys"].append(wi.key(ord(ch), tag=tag0 + 200 + i)["accepted"])
        wi.sleep_ms(60)
    return sent


def _seen(h, tag0, q0, q1):
    win = [d for d in h.lines if q0 <= d.get("q", 0) <= q1]
    tagged = lambda kind, lo, hi: len({d["extra"] for d in win if d.get("ev") == kind and lo <= d.get("extra", 0) < hi})
    return {"moves": tagged("move", tag0, tag0 + 20), "clicks": tagged("ldown", tag0 + 100, tag0 + 105),
            "keys": tagged("kdown", tag0 + 200, tag0 + 210)}


def _textlen_local(hwnd):
    import ctypes
    import ctypes.wintypes as W
    found = []
    ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(c, _):
        b = ctypes.create_unicode_buffer(64)
        wi.u32.GetClassNameW(c, b, 64)
        if b.value.startswith("RichEdit"):
            found.append(c)
        return True
    wi.u32.EnumChildWindows(W.HWND(hwnd), ENUM(cb), 0)
    return wi.u32.SendMessageW(found[0], 0x000E, 0, 0) if found else None


class Helper:
    """elev_helper.py, started through one UAC prompt; talks through files."""

    def __init__(self):
        import ctypes
        self.dir = os.path.join(OUT, "elev-comm")
        if os.path.isdir(self.dir):
            for f in os.listdir(self.dir):
                os.remove(os.path.join(self.dir, f))
        os.makedirs(self.dir, exist_ok=True)
        self.seq = 0
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable,
                                                 f'"{os.path.join(HERE, "elev_helper.py")}" "{self.dir}"', HERE, 0)
        self.ready = None
        for _ in range(1200):  # up to 2 min for the person to approve
            p = os.path.join(self.dir, "helper-ready.json")
            if os.path.exists(p):
                time.sleep(0.2)
                self.ready = json.load(open(p))
                break
            time.sleep(0.1)
        self.shellexecute_rc = rc

    def call(self, **cmd):
        with open(os.path.join(self.dir, f"cmd-{self.seq}.json"), "w") as f:
            json.dump(cmd, f)
        p = os.path.join(self.dir, f"resp-{self.seq}.json")
        for _ in range(600):
            if os.path.exists(p):
                time.sleep(0.05)
                self.seq += 1
                return json.load(open(p))
            time.sleep(0.05)
        self.seq += 1
        return {"timeout": True}


def _manual(kind, h, rc, np_pid):
    """The brief's hand test: the person types and clicks; the panel's Done button ends it."""
    done = os.path.join(OUT, f"elev-done-{kind}")
    if os.path.exists(done):
        os.remove(done)
    text = (f"[{kind} Notepad]  1. Click inside the Notepad text area.  2. Type  qwertyuiop .  "
            "3. Click 5 times inside it.  4. Move the pointer around over it for ~5 s.  5. Press Done here.  "
            "Type nothing else.")
    pan = subprocess.Popen([sys.executable, os.path.join(HERE, "panel.py"), done, text])
    q0 = wi.qpc()
    while not os.path.exists(done) and pan.poll() is None:
        time.sleep(0.1)
    q1 = wi.qpc()
    inside = lambda d: rc[0] <= d.get("x", -1) < rc[2] and rc[1] <= d.get("y", -1) < rc[3]
    win = [d for d in h.lines if q0 <= d.get("q", 0) <= q1]
    polls_in = [d for d in win if d.get("ev") == "poll" and d.get("pid") == np_pid]
    real = lambda d: d.get("inj") is False
    moves_in = [d for d in win if d.get("ev") == "move" and inside(d) and real(d)]
    downs_in = [d for d in win if d.get("ev") == "ldown" and inside(d) and real(d)]
    letters = [d for d in win if d.get("ev") == "kdown" and d.get("cat") == "letter" and real(d)]
    return {"seconds": round(wi.ms_between(q0, q1) / 1000, 1), "done_pressed": os.path.exists(done),
            "hook_real_moves_over_notepad": len(moves_in), "hook_real_clicks_over_notepad": len(downs_in),
            "hook_real_letter_keys": len(letters), "poll_changes_over_notepad": len(polls_in),
            "poll_detector_fires": len(polls_in) > 0 and len(moves_in) == 0}


def elevated(manual=1, only_admin=0):
    """Task 5.1, in two halves per Notepad (normal, then admin):
    auto   - tagged moves, 5 clicks, 10 letters injected by this normal-level process (and, for the
             admin Notepad, the same from the elevated helper); does the hook see them, does Notepad get them?
    manual - the brief's hand test, with the GetCursorPos poller; ended by the panel's Done button.
    One UAC prompt (the helper, which starts the admin Notepad). Notepad's saved tabs must be moved aside first."""
    import ctypes
    for kind in (("admin",) if only_admin else ("normal", "admin")):
        for _ in range(120):  # wait until the person has closed any leftover Notepad
            if not _notepad_windows():
                break
            time.sleep(0.5)
        before = set(_notepad_windows())
        helper = None
        if kind == "normal":
            subprocess.Popen(["notepad.exe"])
        else:
            helper = Helper()
            if not helper.ready:
                write("elevated", {"kind": kind, "error": "helper did not start (UAC declined or timed out)", "rc": helper.shellexecute_rc})
                return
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
        elev = helper.call(op="elev", hwnd=hwnd) if helper else {"elevated": False, "pid": pid.value}
        tl = (lambda: helper.call(op="textlen", hwnd=hwnd).get("len")) if helper else (lambda: _textlen_local(hwnd))
        h = Hook(f"elevated-{kind}", "--poll-ms", "200")
        row = {"kind": kind, "notepad_pid": pid.value, "notepad_elevation": elev, "rect": rc,
               "helper": helper.ready if helper else None}
        # auto, from this normal-level process
        row["textlen_start"] = tl()
        row["fg_is_notepad_before_auto"] = wi.foreground_pid() == pid.value
        q0 = wi.qpc()
        sent = _inject(rc, 60000)
        wi.sleep_ms(800)
        row["auto_normal_level"] = {"sendinput_accepted": {k: sum(v) for k, v in sent.items()},
                                    "hook_saw": _seen(h, 60000, q0, wi.qpc()), "notepad_text_grew_by": (tl() or 0) - (row["textlen_start"] or 0)}
        if helper:
            n0 = tl()
            q0 = wi.qpc()
            sent = helper.call(op="inject", rect=rc, tag0=70000)
            wi.sleep_ms(800)
            row["auto_elevated_injector"] = {"sendinput_accepted": {k: sum(v) for k, v in sent.items()},
                                             "hook_saw": _seen(h, 70000, q0, wi.qpc()), "notepad_text_grew_by": (tl() or 0) - (n0 or 0)}
        if manual:
            n0 = tl()
            row["manual"] = _manual(kind, h, rc, pid.value)
            row["manual"]["notepad_text_grew_by"] = (tl() or 0) - (n0 or 0)
        h.stop()
        if helper:
            row["close"] = helper.call(op="close", hwnd=hwnd)
            time.sleep(2)
            helper.call(op="quit")
        else:
            wi.u32.PostMessageW(hwnd, 0x10, 0, 0)
            time.sleep(2)
        row["notepad_still_open"] = hwnd in _notepad_windows()
        write("elevated", row)


def hand(D=2000):
    """Added on Windows (the README's 'confirm one sweep value by hand'): REAL mouse and keyboard, no SendInput.
    The panel tells the person what to press. The grey window counts the clicks it received; the hook counts its own."""
    t = Target("hand")
    h = Hook("hand", "--delay-ms", str(D), "--no-moves", "--arm-vk", "0x5A")
    done = os.path.join(OUT, "hand-done")
    if os.path.exists(done):
        os.remove(done)
    text = (f"Hand test, real mouse. In the GREY window: 1. press the letter Z once (F9 is a media key on this laptop).  2. click once (this click is slow, about {D // 1000} s).  "
            "3. at once click 8 more times, about 3 clicks per second, until the pointer stops freezing.  "
            "4. wait 5 seconds, then click 3 more times.  5. press Done here.")
    pan = subprocess.Popen([sys.executable, os.path.join(HERE, "panel.py"), done, text])
    q0 = wi.qpc()
    while not os.path.exists(done) and pan.poll() is None:
        time.sleep(0.1)
    q1 = wi.qpc()
    h.stop()
    app = [d for d in t.read() if d.get("ev") == "app_down" and q0 <= d["q"] <= q1]
    hk = [d for d in h.lines if d.get("ev") == "ldown" and d.get("inj") is False]
    sb = (h.ev("slow_begin") or [{}])[0].get("q")
    se = (h.ev("slow_end") or [{}])[0].get("q")
    during = [d for d in app if sb and se and sb <= d["q"] <= se]
    lost = [d for d in app if not any(abs(x["q"] - d["q"]) < 0.3 * wi.QPF for x in hk)]
    write("hand", {"D_ms": D, "app_received_clicks": len(app), "hook_real_clicks": len(hk), "slow_callback_ms": round(wi.ms_between(sb, se), 1) if sb and se else None,
                   "app_clicks_during_stall": len(during), "app_clicks_hook_never_saw": len(lost),
                   "arm_key_seen": any(d.get("ev") == "kdown" and d.get("cat") == "letter" for d in h.lines)})
    t.close()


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
     "watchdog": watchdog, "elevated": elevated, "hand": hand}[st](*arg)
