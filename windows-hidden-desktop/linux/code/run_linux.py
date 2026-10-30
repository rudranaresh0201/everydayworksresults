#!/usr/bin/env python3
"""Linux round of windows-hidden-desktop: the brief's six questions, asked of Xvfb.
Usage: run_linux.py OUTDIR STAGE [APPS]   Stages: xvfb probe leak handoff ax proxy input nowm clip extras
Each stage appends one JSON line per trial to OUTDIR/<stage>.jsonl. Display numbers 61-69 are ours."""
import random, re, select, socket, string, threading
from lib import *
OUT, STAGE = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
PICK = sys.argv[3].split(",") if len(sys.argv) > 3 else None
def rec(**k):
    with open(f"{OUT}/{STAGE}.jsonl", "a") as f: f.write(json.dumps(k) + "\n")
    print(json.dumps(k)[:260], flush=True)
def apps(default): return [a for a in default if not PICK or a in PICK]
def token(n=8, digits=False):
    return "".join(random.choices(string.digits if digits else string.ascii_lowercase, k=n))
BIN = {"editor": "gnome-text-editor", "calculator": "gnome-calculator", "lo-calc": "soffice", "chrome": "chrome", "vscode": "code", "nautilus": "nautilus", "xterm": "xterm", "firefox": "firefox"}
def fixture(home):
    open(f"{home}/note.txt", "w").write("") if os.path.isdir(home) else None
def launch(app, env, name, url=None):
    fixture(env["HOME"]); log = open(f"{OUT}/{name}.log", "a")
    cmd = app_cmd(app, env["HOME"], url)
    return spawn(cmd, env, log)
def stop_app(n, app, pop):
    kill_x(n, BIN[app], "-KILL"); kill_tree(pop); time.sleep(0.5)
def u_kill(pat):
    h = f"HOME={env_u()['HOME']}".encode()
    for p in subprocess.run(["pgrep", "-u", os.environ["USER"], "-f", pat], capture_output=True, text=True).stdout.split():
        try:
            if h in open(f"/proc/{p}/environ", "rb").read().split(b"\0"): os.kill(int(p), 9)
        except Exception: pass
    time.sleep(0.5)
def wait_window(n, secs=20, stable=None):
    t = time.perf_counter()
    while time.perf_counter() - t < secs:
        w = main_window(n)
        if w: return w, (time.perf_counter() - t) * 1000
        time.sleep(0.02)
    return None, None

# ---------- Q3/Q5 side: how long does the display itself take? -------------------------
def xvfb():
    for extra, label, n in ((["+extension", "COMPOSITE"], "composite-on", 21), (["-extension", "Composite"], "composite-off", 5)):
        for i in range(n):
            r, w = os.pipe(); os.set_inheritable(w, True)
            # CLOCK START: spawn. CLOCK STOP: the display number arrives on the -displayfd pipe.
            t = time.perf_counter()
            p = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x800x24", "-dpi", "96", "-nolisten", "tcp", *extra], pass_fds=(w,), stderr=subprocess.DEVNULL)
            os.close(w); num = b""; ready, _, _ = select.select([r], [], [], 5)
            if ready: num = os.read(r, 16)
            ms = (time.perf_counter() - t) * 1000; os.close(r)
            has = None
            if num:
                d = xdisplay.Display(":" + num.decode().strip()); has = d.has_extension("Composite"); d.close()
            rec(label=label, i=i, cold=i == 0, ms=round(ms, 2), started=bool(num), display=num.decode().strip(), composite_present=has)
            p.terminate(); p.wait()
    # With Composite off: what does the capture tool do?
    d = "68"; p = subprocess.Popen(["Xvfb", f":{d}", "-screen", "0", "1280x800x24", "-extension", "Composite", "-nolisten", "tcp"], stderr=subprocess.DEVNULL); time.sleep(1)
    env = {"DISPLAY": f":{d}", "PATH": os.environ["PATH"], "HOME": "/var/tmp/whd-run/h68"}; os.makedirs(env["HOME"], exist_ok=True)
    xt = spawn(["xterm"], env, subprocess.DEVNULL); time.sleep(1.5)
    w = [c.id for c in xdisplay.Display(f":{d}").screen().root.query_tree().children][:1]
    r = subprocess.run([CAP, "shot", "--win", str(w[0]), "--method", "composite", "--out", "/dev/null"], env=env, capture_output=True, text=True, timeout=10) if w else None
    rec(label="capture-without-composite", rc=r.returncode if r else None, out=(r.stdout + r.stderr)[-300:] if r else "no window")
    kill_tree(xt); p.terminate(); p.wait()

# ---------- Q1 + Q3: the spec's capture probe, on Xvfb ---------------------------------
def probe():
    n = 61; start_x(n); env = way_env("D", n)
    for app in apps(APPS_ALL):
        for i in range(11):
            # CLOCK START: spawn. STOP 1: window is in the WM's client list. STOP 2: first frame passing the degenerate test.
            t = time.perf_counter(); p = launch(app, env, "probe")
            w, tw = wait_window(n, 8); frames = 0; res = None; tf = None; ms = []
            while w and time.perf_counter() - t < 8:          # CAPTURE_PROBE_TIMEOUT_MS
                f = f"{OUT}/probe-{app}.png"; c = capture(n, main_window(n)["id"], f) if main_window(n) else {"ok": False}; frames += 1
                if c.get("ok"):
                    ms.append(c["ms"]); res = sigma_test(f)
                    if res["verdict"] != "degenerate":
                        tf = (time.perf_counter() - t) * 1000; break
                else: time.sleep(0.02)
            rec(app=app, i=i, cold=i == 0, window_ms=tw and round(tw, 1), first_good_frame_ms=tf and round(tf, 1), frames_tried=frames, capture_ms=ms[-1] if ms else None, last=res, title=w and w["title"][:40])
            stop_app(n, app, p); time.sleep(0.5)
    stop_x(n)

# ---------- Q1 + Q6: launch ways and leaks ---------------------------------------------
def leak():
    n = 62; subprocess.run([USHELL, "start"], check=True); start_x(n); base = u_names()
    for app in apps(APPS_ALL):
        for way in "ABCD":
            for i in range(3):
                env = way_env(way, n); before = u_windows(); t = time.perf_counter(); p = launch(app, env, f"leak-{way}")
                w = None; leaked = []
                while time.perf_counter() - t < 15:
                    w = main_window(n); leaked = [x for x in u_windows() if x not in before]
                    if w or leaked: break
                    time.sleep(0.2)
                ms = (time.perf_counter() - t) * 1000; time.sleep(1.5); leaked = [x for x in u_windows() if x not in before]; w = main_window(n)
                new = sorted(u_names() - base)
                rec(app=app, way=way, i=i, on_xvfb=bool(w), leaked_windows=leaked, first_seen_ms=round(ms), new_bus_names=new, launcher_alive=p.poll() is None, exit=p.poll())
                stop_app(n, app, p); u_kill(BIN[app]); time.sleep(0.5)
    # Firefox: snap form, private session only (way D), one trial, 25 s
    if not PICK or "firefox" in PICK:
        env = way_env("D", n); os.makedirs(env["HOME"] + "/ff", exist_ok=True); p = launch("firefox", env, "leak-firefox"); w, ms = wait_window(n, 25)
        rec(app="firefox", way="D", i=0, on_xvfb=bool(w), first_seen_ms=ms, launcher_alive=p.poll() is None, exit=p.poll(), note="snap")
        stop_app(n, "firefox", p)
    stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Q1 + Q6 follow-up: the stand-in's socket has the real default name, wayland-0 --------
def leak2():
    """Run with USHELL_WL=wayland-0. Ways, all from the stand-in desktop's environment:
    B  WAYLAND_DISPLAY removed            C  B + the spec's table
    S  C + a runtime dir without the compositor socket (what the spec's tmpfs does; env only, no bwrap)
    T  C + XDG_SESSION_TYPE=x11           R  S + XDG_SESSION_TYPE=x11"""
    n = 62; subprocess.run([USHELL, "start"], check=True); start_x(n)
    empty = "/var/tmp/whd-ushell/run-empty"; os.makedirs(empty, mode=0o700, exist_ok=True)
    for app in apps(["editor", "calculator", "lo-calc", "chrome", "vscode", "nautilus"]):
        for way in "BCSTR":
            for i in range(3):
                env = way_env("C" if way != "B" else "B", n)
                if way in "SR": env["XDG_RUNTIME_DIR"] = empty
                if way in "TR": env["XDG_SESSION_TYPE"] = "x11"
                before = u_windows(); t = time.perf_counter(); p = launch(app, env, f"leak2-{way}"); w = None; leaked = []
                while time.perf_counter() - t < 12:
                    w = main_window(n); leaked = [x for x in u_windows() if x not in before]
                    if w or leaked or (p.poll() not in (None, 0)): break
                    time.sleep(0.2)
                time.sleep(1.5); leaked = [x for x in u_windows() if x not in before]; w = main_window(n)
                # Who owns the window that leaked? The process we started, or one the bus started for us?
                who = []
                for q in subprocess.run(["pgrep", "-u", os.environ["USER"], "-x", BIN[app][:15]], capture_output=True, text=True).stdout.split():
                    try:
                        e = dict(x.split("=", 1) for x in open(f"/proc/{q}/environ").read().split("\0") if "=" in x)
                        if e.get("HOME") == env["HOME"]:
                            who.append({"pid": int(q), "ours": int(q) == p.pid, "cmd": open(f"/proc/{q}/cmdline").read().replace("\0", " ")[:70], "WAYLAND_DISPLAY": e.get("WAYLAND_DISPLAY"), "GDK_BACKEND": e.get("GDK_BACKEND")})
                    except Exception: pass
                rec(app=app, way=way, i=i, on_xvfb=bool(w), leaked_windows=leaked, launcher_exit=p.poll(), procs=who[:3])
                stop_app(n, app, p); u_kill(BIN[app]); time.sleep(0.3)
    stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Q1 + Q6: the copy already running on the user's desktop --------------------
def u_native(app):
    e = env_u(); cmd = app_cmd(app, e["HOME"])
    if app in ("chrome", "vscode"): cmd = cmd[:1] + ["--ozone-platform=wayland"] + cmd[1:]
    fixture(e["HOME"]); return spawn(cmd, e, open(f"{OUT}/handoff-u.log", "a"))
def handoff():
    n = 63; subprocess.run([USHELL, "start"], check=True); start_x(n)
    for app in apps(["editor", "calculator", "nautilus", "lo-calc", "chrome", "vscode"]):
        for way in ("C", "D", "E"):
            for i in range(3):
                pre = u_native(app); t = time.perf_counter(); before = []
                while time.perf_counter() - t < 25:
                    before = u_windows()
                    if before: break
                    time.sleep(0.2)
                time.sleep(3 if app in ("chrome", "vscode", "lo-calc") else 1); before = u_windows()
                env = way_env("C" if way == "C" else "D", n)
                if way == "E": env = {**env, "HOME": env_u()["HOME"]}   # private bus, but the user's own HOME/profile
                p = launch(app, env, f"handoff-{way}"); t = time.perf_counter(); w = None
                while time.perf_counter() - t < 12:
                    w = main_window(n)
                    if w or len(u_windows()) > len(before): break
                    if p.poll() is not None and time.perf_counter() - t > 3: break
                    time.sleep(0.2)
                time.sleep(2); after = u_windows(); w = main_window(n)
                rec(app=app, way=way, i=i, u_windows_before=len(before), u_windows_after=len(after), u_window_titles=after[:4], on_xvfb=bool(w), launcher_exit=p.poll())
                stop_app(n, app, p); kill_tree(pre); u_kill(BIN[app]); time.sleep(0.5)
    stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Q2: read and act through the accessibility API -----------------------------
SET = {"editor": "", "calculator": "", "lo-calc": "", "chrome": "Amount", "vscode": ""}
PRESS = {  # element to press -> what must appear afterwards, to prove the press did something
    "editor": ("Main Menu", "toggle button", "Keyboard Shortcuts"),
    "calculator": None,
    "lo-calc": ("File", "menu", None),
    "chrome": ("Submit", "button", None),
    "vscode": ("File", "menu item", None),
    "nautilus": ("Main Menu", "toggle button", "Keyboard Shortcuts"),
}
def ax_suite(bus, n, app, pid, label):
    d = [ax(bus, "dump", pid) for _ in range(11)]
    good = [x["ms"] for x in d[1:] if "ms" in x]
    rec(app=app, topo=label, op="read", nodes=d[-1].get("nodes"), editable=d[-1].get("editable"), actionable=d[-1].get("actionable"), ms=summary(good) if good else None, err=d[-1].get("error"))
    if app in SET:
        res = [ax(bus, "settext", pid, f"t{token(6, True)}" if app != "calculator" else token(3, True), SET[app]) for _ in range(10)]
        rec(app=app, topo=label, op="settext", ok=sum(1 for r in res if r.get("ok")), n=10, sample=res[-1])
    if app == "calculator":
        ok = 0; last = None
        for _ in range(10):
            ax(bus, "press", pid, "C", "button")
            for k in ("7", "+", "3", "="): last = ax(bus, "press", pid, k, "button")
            # The display only shows the answer some time after "=": poll, up to 3 s, before calling it a failure.
            t = time.perf_counter(); hit = False
            while time.perf_counter() - t < 3 and not hit:
                txt = ax(bus, "text", pid); hit = isinstance(txt, list) and any(x.get("text", "").strip() == "10" for x in txt)
            ok += hit
        rec(app=app, topo=label, op="press 7+3=", ok=ok, n=10, last=last, read=txt)
    elif app in PRESS:
        name, role, _ = PRESS[app]; before = ax(bus, "dump", pid).get("nodes"); r = ax(bus, "press", pid, name, role); time.sleep(1.5); after = ax(bus, "dump", pid).get("nodes")
        f = f"{OUT}/ax-{app}-{label}.png"; w = main_window(n); c = capture(n, w["id"], f) if w else {}
        rec(app=app, topo=label, op=f"press {name}", result=r, nodes_before=before, nodes_after=after, shot=os.path.basename(f))
def ax_stage():
    n = 64; subprocess.run([USHELL, "start"], check=True); start_x(n); start_x(65)
    for app in apps(["editor", "calculator", "lo-calc", "chrome", "vscode", "nautilus", "xterm"]):
        # Topology 1: the app and the reader on the run's own private bus (way D)
        env = way_env("D", n); p = launch(app, env, "ax"); w, _ = wait_window(n); time.sleep(6); w = main_window(n)
        pid = w["pid"]; ax_suite(n, n, app, pid, "private-bus")
        seen = ax("U", "apps"); rec(app=app, topo="private-bus", op="visible-from-user-bus", names=[a.get("name") for a in seen] if isinstance(seen, list) else seen)
        stop_app(n, app, p); time.sleep(1)
        # Topology 2: the app on the user's bus (way C), read from the user's bus
        env = way_env("C", n); p = launch(app, env, "ax"); w, _ = wait_window(n); time.sleep(6); w = main_window(n)
        if w:
            ax_suite("U", n, app, w["pid"], "user-bus")
        else: rec(app=app, topo="user-bus", op="launch", ok=False)
        stop_app(n, app, p); u_kill(BIN[app]); time.sleep(1)
    # Two copies with the same name, one on each surface, on one registry: can the reader tell them apart?
    pre = u_native("chrome"); time.sleep(8); e = {**way_env("C", n)}
    p = spawn(app_cmd("chrome", e["HOME"] + "/second")[:1] + app_cmd("chrome", e["HOME"] + "/second")[1:], e, open(f"{OUT}/ax.log", "a")); time.sleep(8)
    rec(app="chrome", topo="same-registry-two-copies", op="apps", list=ax("U", "apps"), xvfb_window_pid=(main_window(n) or {}).get("pid"))
    kill_tree(p); kill_tree(pre); u_kill("chrome"); stop_x(n); stop_x(65); subprocess.run([USHELL, "stop"])

# ---------- Q2 follow-up: what the first ax pass could not settle -----------------------
def ax2():
    """Run with USHELL_WL=wayland-0. Way T = the spec's table + XDG_SESSION_TYPE=x11 (on the user's bus)."""
    n = 64; subprocess.run([USHELL, "start"], check=True); start_x(n)
    T = lambda: {**way_env("C", n), "XDG_SESSION_TYPE": "x11"}
    # Chrome/VS Code fields: which interfaces do they really offer? Then press something with a visible effect.
    for app, field, press in (("chrome", "Amount", ("New Tab", "button")), ("vscode", "note.txt", ("File", "menu item"))):
        for label, env, bus in (("private-bus", way_env("D", n), n), ("user-bus way T", T(), "U")):
            p = launch(app, env, "ax2"); w, _ = wait_window(n); time.sleep(8); w = main_window(n)
            if not w: rec(app=app, topo=label, op="launch", ok=False); stop_app(n, app, p); u_kill(BIN[app]); continue
            rec(app=app, topo=label, op="interfaces", result=ax(bus, "ifaces", w["pid"], field), all_editable=ax(bus, "text", w["pid"]))
            d = [ax(bus, "dump", w["pid"]) for _ in range(11)]; good = [x["ms"] for x in d[1:] if "ms" in x]
            rec(app=app, topo=label, op="read", nodes=d[-1].get("nodes"), ms=summary(good))
            res = [ax(bus, "settext", w["pid"], f"t{token(6, True)}", field) for _ in range(10)]
            rec(app=app, topo=label, op="settext", ok=sum(1 for r in res if r.get("ok")), n=10, sample=res[-1])
            ok = 0
            for i in range(10):
                b = ax(bus, "dump", w["pid"]).get("nodes"); r = ax(bus, "press", w["pid"], *press); time.sleep(1.5); a = ax(bus, "dump", w["pid"]).get("nodes"); ok += (a != b)
                if app == "vscode": x(n, "xdotool", "key", "Escape"); time.sleep(0.5)
            f = f"{OUT}/ax2-{app}-{label.split()[0]}.png"; capture(n, main_window(n)["id"], f)
            rec(app=app, topo=label, op=f"press {press[0]}", tree_changed=ok, n=10, last=r, shot=os.path.basename(f))
            stop_app(n, app, p); u_kill(BIN[app]); time.sleep(1)
    # LibreOffice on the user's bus: why 0 nodes?
    p = launch("lo-calc", T(), "ax2"); w, _ = wait_window(n); time.sleep(10); w = main_window(n)
    pids = subprocess.run(["pgrep", "-a", "soffice"], capture_output=True, text=True).stdout[:300]
    rec(app="lo-calc", topo="user-bus way T", op="registry", xvfb_window=w, registry=ax("U", "apps"), pids=pids, read=ax("U", "dump", w["pid"]) if w else None)
    stop_app(n, "lo-calc", p); u_kill("soffice")
    # Two copies, one each side, on one registry
    pre = u_native("chrome"); time.sleep(8); e = T()
    p = spawn(app_cmd("chrome", e["HOME"] + "/second"), e, open(f"{OUT}/ax2.log", "a")); time.sleep(8); w = main_window(n)
    reg = ax("U", "apps"); rec(app="chrome", topo="same-registry-two-copies", op="apps", list=reg, xvfb_window_pid=w and w["pid"], u_windows=u_windows())
    copies = [a for a in reg if a.get("name") == "Google Chrome"] if isinstance(reg, list) else []
    rec(app="chrome", topo="same-registry-two-copies", op="same name", copies=len(copies), pids=[a["pid"] for a in copies])
    kill_tree(p); kill_tree(pre); u_kill("chrome"); stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Q2: the spec's filtered path: xdg-dbus-proxy with --talk=org.a11y.Bus ------
def proxy():
    n = 66; subprocess.run([USHELL, "start"], check=True); start_x(n); U = env_u()
    OWN = {"editor": "org.gnome.TextEditor", "calculator": "org.gnome.Calculator"}
    for app in apps(["editor", "calculator", "chrome"]):
        for pre_running in (False, True):
            for i in range(3):
                sock = f"{U['XDG_RUNTIME_DIR']}/bus-app-{app}-{i}"; args = ["xdg-dbus-proxy", U["DBUS_SESSION_BUS_ADDRESS"], sock, "--filter", "--talk=org.a11y.Bus", "--talk=org.freedesktop.secrets", "--talk=org.freedesktop.Notifications", "--talk=org.freedesktop.portal.Desktop"]
                if app in OWN: args.append(f"--own={OWN[app]}")
                px = subprocess.Popen(args); time.sleep(0.5)
                pre = u_native(app) if pre_running else None
                if pre: time.sleep(4)
                before = u_windows(); e = {**way_env("C", n), "DBUS_SESSION_BUS_ADDRESS": f"unix:path={sock}"}
                p = launch(app, e, "proxy"); w, ms = wait_window(n, 12); time.sleep(4); w = main_window(n)
                apps_u = ax("U", "apps"); read = ax("U", "dump", w["pid"]) if w else None
                rec(app=app, pre_running=pre_running, i=i, on_xvfb=bool(w), u_windows_before=len(before), u_windows_after=len(u_windows()), launcher_exit=p.poll(), readable_from_user_bus=read and read.get("nodes"), registry=[a.get("name") for a in apps_u] if isinstance(apps_u, list) else apps_u)
                stop_app(n, app, p); kill_tree(pre) if pre else None; u_kill(BIN[app]); px.terminate(); px.wait(); time.sleep(0.5)
    stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Q4: fake input, XTest vs XSendEvent ---------------------------------------
INPUT_APPS = ["editor", "calculator", "lo-calc", "chrome", "vscode", "nautilus", "xterm"]
def readback(n, app, env, pid):
    if app == "xterm":
        try: return open(env["HOME"] + "/xterm-in.txt").read()
        except FileNotFoundError: return ""
    t = ax(n, "text", pid)
    return " ".join(x.get("text", "") for x in t) if isinstance(t, list) else ""
def norm(s): return re.sub(r"[^0-9a-z]", "", s.lower())
def focus_target(n, app, w):
    x(n, "xdotool", "windowactivate", "--sync", w["id"]); time.sleep(0.3)
    if app == "chrome":
        e = ax(n, "extents", w["pid"], "Amount", "entry")
        if e.get("ok"): x(n, "xdotool", "mousemove", "--window", w["id"], e["x"] + 10, e["y"] + 5, "click", 1); time.sleep(0.3)
def reset(n, app):
    if app in ("calculator", "lo-calc", "nautilus"): x(n, "xdotool", "key", "Escape")
    elif app != "xterm": x(n, "xdotool", "key", "ctrl+a", "BackSpace")
    time.sleep(0.2)
def typed(mode, n, w, s):
    # xdotool without --window = XTEST; with --window = XSendEvent to that window.
    a = ["xdotool", "type", "--delay", "12"] + (["--window", w["id"]] if mode == "sendevent" else []) + [s]
    if mode == "xtest+nl": pass
    return x(n, *a)
def input_stage():
    n = 67; subprocess.run([USHELL, "start"], check=True); start_x(n)
    canary = u_native("editor"); time.sleep(5); cp = next((a["pid"] for a in ax("U", "apps") if a.get("name") == "gnome-text-editor"), None)
    ax("U", "settext", cp, "CANARY"); rec(op="canary-set", read=ax("U", "text", cp))
    for app in apps(INPUT_APPS):
        env = way_env("D", n); p = launch(app, env, "input"); w, _ = wait_window(n); time.sleep(7); w = main_window(n)
        focus_target(n, app, w)
        for mode in ("xtest", "sendevent"):
            ok = 0; frame_changed = 0
            for i in range(11):           # first trial is warm-up
                reset(n, app)
                tok = token(6, True) if app == "calculator" else token()
                f0, f1 = f"{OUT}/f0.png", f"{OUT}/f1.png"; capture(n, main_window(n)["id"], f0)
                typed(mode, n, w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.5)
                capture(n, main_window(n)["id"], f1); ch = open(f0, "rb").read() != open(f1, "rb").read()
                got = tok in norm(readback(n, app, env, w["pid"]))
                if i: ok += got; frame_changed += ch
            rec(app=app, mode=mode, delivered=ok, n=10, frame_changed=frame_changed, sample=readback(n, app, env, w["pid"])[-60:], token=tok)
        if app not in ("calculator", "xterm", "nautilus"):
            for mode, keys in (("xtest", ["xdotool", "key", "ctrl+a", "BackSpace"]), ("sendevent", ["xdotool", "key", "--window", str(w["id"]), "ctrl+a", "BackSpace"])):
                ok = 0
                for i in range(10):
                    tok = token(); typed("xtest", n, w, tok); time.sleep(0.3); x(n, *keys); time.sleep(0.4); ok += tok not in norm(readback(n, app, env, w["pid"]))
                    x(n, "xdotool", "key", "ctrl+a", "BackSpace"); time.sleep(0.2)
                rec(app=app, mode=mode, op="chord ctrl+a BackSpace", delivered=ok, n=10)
        if app == "calculator":
            e = ax(n, "extents", w["pid"], "7", "button")
            for mode in ("xtest", "sendevent"):
                ok = 0
                for i in range(10):
                    x(n, "xdotool", "key", "Escape"); time.sleep(0.2)
                    cx, cy = e["x"] + e["w"] // 2, e["y"] + e["h"] // 2
                    if mode == "xtest": x(n, "xdotool", "mousemove", "--window", w["id"], cx, cy, "click", 1)
                    else: x(n, "xdotool", "mousemove", "--window", w["id"], cx, cy); x(n, "xdotool", "click", "--window", w["id"], 1)
                    time.sleep(0.4); ok += "7" in readback(n, app, env, w["pid"])
                rec(app=app, mode=mode, op="click on button 7", delivered=ok, n=10)
        stop_app(n, app, p); time.sleep(1)
    rec(op="canary-after", read=ax("U", "text", cp), expected="CANARY")
    kill_tree(canary); u_kill("gnome-text-editor"); stop_x(n); subprocess.run([USHELL, "stop"])

def nowm():
    n = 68; start_x(n); kill_x(n, "openbox", "-KILL"); time.sleep(0.5)
    for app in apps(["editor", "calculator", "chrome", "xterm"]):
        env = way_env("D", n); p = launch(app, env, "nowm"); w, _ = wait_window(n); time.sleep(6); w = main_window(n)
        if not w: rec(app=app, ok=False, why="no window without a WM"); stop_app(n, app, p); continue
        for cond in ("pointer-off-window", "pointer-on-window", "XSetInputFocus"):
            ok = 0
            for i in range(10):
                if cond == "pointer-off-window": x(n, "xdotool", "mousemove", "1900", "1060")
                elif cond == "pointer-on-window": x(n, "xdotool", "mousemove", "--window", w["id"], "150", "200")
                else: x(n, "xdotool", "mousemove", "1900", "1060"); x(n, "xdotool", "windowfocus", w["id"])
                if app == "chrome" and cond != "pointer-off-window":
                    e = ax(n, "extents", w["pid"], "Amount", "entry")
                    if e.get("ok"): x(n, "xdotool", "mousemove", "--window", w["id"], e["x"] + 10, e["y"] + 5, "click", 1)
                    if cond == "XSetInputFocus": x(n, "xdotool", "mousemove", "1900", "1060")
                time.sleep(0.2); tok = token(6, True) if app == "calculator" else token()
                typed("xtest", n, w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.5); ok += tok in norm(readback(n, app, env, w["pid"]))
            rec(app=app, wm=False, cond=cond, delivered=ok, n=10)
            # a clean field for the next condition
        stop_app(n, app, p); time.sleep(1)
    stop_x(n)

# ---------- Checks on results the first pass could not be trusted on -------------------
def verify():
    """Run with USHELL_WL=wayland-0."""
    n = 73; subprocess.run([USHELL, "start"], check=True); start_x(n); env = way_env("D", n); T = lambda: {**way_env("C", n), "XDG_SESSION_TYPE": "x11"}
    # 1. Which mechanism does each xdotool form really use? The receiving window reads the X event's own flag.
    for form in ("xtest", "sendevent"):
        p = subprocess.Popen([XS, "run", str(n), PY, f"{HERE}/keyflag.py", "4"], stdout=subprocess.PIPE, text=True); wid = p.stdout.readline().strip(); time.sleep(0.5)
        x(n, "xdotool", "windowfocus", "--sync", wid)
        x(n, "xdotool", "type", *([] if form == "xtest" else ["--window", wid]), "abcdefghij")
        rec(test="mechanism", form=form, received=json.loads(p.stdout.readline())); p.wait()
    # 2. XSendEvent / XTest while ANOTHER window on the display has the focus (the real PostMessage comparison)
    for app in apps(["editor", "chrome", "vscode", "xterm"]):
        p = launch(app, env, "verify"); w, _ = wait_window(n); time.sleep(7); w = main_window(n); focus_target(n, app, w)
        other = spawn(["xterm", "-geometry", "40x10+1400+700"], env, subprocess.DEVNULL); time.sleep(1)
        oid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]
        for mode in ("sendevent", "xtest"):
            ok = 0
            for i in range(10):
                x(n, "xdotool", "windowactivate", "--sync", oid); time.sleep(0.2); tok = token()
                typed(mode, n, w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.5); ok += tok in norm(readback(n, app, env, w["pid"]))
            rec(test="input while another window has focus", app=app, mode=mode, delivered=ok, n=10)
        kill_tree(other); stop_app(n, app, p); time.sleep(1)
    # 3. A covered window: does the picture stay right? Three covers, with and without Chrome's occlusion switch.
    OFF = ["--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows"]
    for flags, label in (([], "default flags"), (OFF, "occlusion off")):
        for cover in ("xterm-full", "chrome-full", "xterm-half"):
            for r in range(3):
                cmd = app_cmd("chrome", env["HOME"], WATCH); p = spawn(cmd[:1] + flags + cmd[1:], env, open(f"{OUT}/verify.log", "a")); w, _ = wait_window(n); time.sleep(4); w = main_window(n)
                x(n, "xdotool", "windowsize", w["id"], "900", "500"); x(n, "xdotool", "windowmove", w["id"], "0", "0"); time.sleep(1)
                f = f"{OUT}/cov.png"; capture(n, w["id"], f); pre = sigma_test(f)
                if cover == "chrome-full": cv = spawn(app_cmd("chrome", env["HOME"] + "/cover", FORM), env, open(f"{OUT}/verify.log", "a"))
                else: cv = spawn(["xterm", "-geometry", "300x100+0+0" if cover == "xterm-full" else "60x40+0+0"], env, subprocess.DEVNULL)
                time.sleep(3); cid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]
                if cover == "chrome-full": x(n, "xdotool", "windowmove", cid, "0", "0"); x(n, "xdotool", "windowsize", cid, "1920", "1080")
                x(n, "xdotool", "windowactivate", "--sync", cid); time.sleep(2)
                seen = []; res = None
                for i in range(11):
                    f = f"{OUT}/cov-{label[:3]}-{cover}.png"; capture(n, w["id"], f); seen.append(open(f, "rb").read()); res = sigma_test(f); time.sleep(1)
                # CLOCK: from the cover's removal to the first non-flat frame again
                kill_tree(cv); kill_x(n, "xterm", "-KILL") if cover != "chrome-full" else None; t = time.perf_counter(); back = None
                while time.perf_counter() - t < 8:
                    f = f"{OUT}/cov.png"; capture(n, w["id"], f)
                    if sigma_test(f)["verdict"] == "pass": back = (time.perf_counter() - t) * 1000; break
                rec(test="covered stopwatch", flags=label, cover=cover, r=r, before=pre["verdict"], distinct_of_11=len(set(seen)), covered=res, recovered_ms=back and round(back))
                kill_tree(p); kill_x(n, "chrome", "-KILL"); time.sleep(1)
    # The same, for apps that are not Chromium, and for Electron: one frame before and one while covered
    for app in apps(["editor", "calculator", "lo-calc", "vscode"]):
        for r in range(3):
            p = launch(app, env, "verify"); w, _ = wait_window(n); time.sleep(7); w = main_window(n); f = f"{OUT}/cov.png"; capture(n, w["id"], f); pre = sigma_test(f)
            cv = spawn(["xterm", "-geometry", "300x100+0+0"], env, subprocess.DEVNULL); time.sleep(2); cid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]; x(n, "xdotool", "windowactivate", "--sync", cid); time.sleep(3)
            capture(n, w["id"], f); rec(test="covered app", app=app, r=r, before=pre, covered=sigma_test(f))
            kill_tree(cv); kill_x(n, "xterm", "-KILL"); stop_app(n, app, p); time.sleep(1)
    # 4. Sound: the first pass's way C was void (Chrome had not started). Way T starts; R is T without the audio sockets in the runtime dir.
    U = env_u(); os.makedirs(f"{U['XDG_RUNTIME_DIR']}/pulse", exist_ok=True); hits = []; stop = threading.Event()
    def canary(path):
        s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen(16); s.settimeout(0.5)
        while not stop.is_set():
            try: c, _ = s.accept(); hits.append(path); c.close()
            except socket.timeout: pass
        s.close(); os.unlink(path)
    ts = [threading.Thread(target=canary, args=(f"{U['XDG_RUNTIME_DIR']}/{q}",), daemon=True) for q in ("pulse/native", "pipewire-0")]; [t.start() for t in ts]; time.sleep(0.3)
    tone = f"{OUT}/tone.html"; open(tone, "w").write("<title>tone</title><script>const a=new AudioContext();const o=a.createOscillator();o.connect(a.destination);o.start();</script>")
    empty = "/var/tmp/whd-ushell/run-empty"; os.makedirs(empty, mode=0o700, exist_ok=True)
    for way in "TR":
        for i in range(3):
            hits.clear(); e = T()
            if way == "R": e["XDG_RUNTIME_DIR"] = empty
            cmd = app_cmd("chrome", e["HOME"], f"file://{tone}"); p = spawn(cmd[:1] + ["--autoplay-policy=no-user-gesture-required"] + cmd[1:], e, open(f"{OUT}/verify.log", "a")); w, _ = wait_window(n, 10); time.sleep(6)
            rec(test="sound canary", way=way, i=i, chrome_up=bool(main_window(n)), reached_user_audio_socket=bool(hits), sockets=sorted(set(hits)))
            stop_app(n, "chrome", p); u_kill("chrome")
    stop.set(); [t.join() for t in ts]
    # 5. The spec's filtered proxy: notification, and Chrome under way T
    sock = f"{U['XDG_RUNTIME_DIR']}/bus-verify"; px = subprocess.Popen(["xdg-dbus-proxy", U["DBUS_SESSION_BUS_ADDRESS"], sock, "--filter", "--talk=org.a11y.Bus", "--talk=org.freedesktop.secrets", "--talk=org.freedesktop.Notifications", "--talk=org.freedesktop.portal.Desktop"]); time.sleep(0.5)
    e = {**T(), "DBUS_SESSION_BUS_ADDRESS": f"unix:path={sock}"}
    r = [subprocess.run(["notify-send", "-p", "Habit run", "leak test"], env=e, capture_output=True, text=True, timeout=30) for _ in range(3)]
    rec(test="notification through the spec's proxy", rc=[q.returncode for q in r], out=[q.stdout.strip() for q in r])
    for i in range(3):
        p = launch("chrome", e, "verify"); w, _ = wait_window(n, 12); time.sleep(5); w = main_window(n); rec(test="chrome through the proxy", i=i, on_xvfb=bool(w), read_from_user_bus=ax("U", "dump", w["pid"]) if w else None, u_windows=u_windows()); stop_app(n, "chrome", p); u_kill("chrome")
    px.terminate(); px.wait()
    # 6. Nautilus: did the typed text arrive? The tree showed no editable field, so keep the picture.
    p = launch("nautilus", env, "verify"); w, _ = wait_window(n); time.sleep(5); w = main_window(n); x(n, "xdotool", "windowactivate", "--sync", w["id"]); x(n, "xdotool", "type", "--delay", "12", "notetest"); time.sleep(1.5)
    capture(n, w["id"], f"{OUT}/nautilus-typed.png"); rec(test="nautilus typed", tree=ax(n, "dump", w["pid"], f"{OUT}/nautilus-typed.tree"), find=ax(n, "find", w["pid"], "notetest")); stop_app(n, "nautilus", p)
    stop_x(n); subprocess.run([USHELL, "stop"])

# ---------- Third pass: settling what the second pass exposed ---------------------------
def rawsend(n, mode, w, s):
    a = [PY, f"{HERE}/rawkey.py", mode] + ([w["id"]] if mode == "send" else []) + [s]
    return x(n, *a)
def final():
    """Run with USHELL_WL=wayland-0."""
    n = 74; subprocess.run([USHELL, "start"], check=True); start_x(n); env = way_env("D", n)
    # 1. Mechanism: the receiving window reads the event's own flag, for every form of sending.
    def flags(label, sender, focused):
        p = subprocess.Popen([XS, "run", str(n), PY, f"{HERE}/keyflag.py", "4"], stdout=subprocess.PIPE, text=True); wid = p.stdout.readline().strip(); time.sleep(0.5)
        o = spawn(["xterm", "-geometry", "20x5+1500+800"], env, subprocess.DEVNULL); time.sleep(1); oid = [c["id"] for c in client_windows(n) if str(c["id"]) != wid]
        if focused: x(n, "xdotool", "windowactivate", "--sync", wid) if False else x(n, "xdotool", "windowfocus", "--sync", wid)
        elif oid: x(n, "xdotool", "windowfocus", "--sync", oid[-1])
        time.sleep(0.2); sender(wid); rec(test="mechanism", form=label, target_focused=focused, received=json.loads(p.stdout.readline())); p.wait(); kill_tree(o); kill_x(n, "xterm", "-KILL")
    for focused in (True, False):
        flags("xdotool type", lambda w: x(n, "xdotool", "type", "abcdefghij"), focused)
        flags("xdotool type --window", lambda w: x(n, "xdotool", "type", "--window", w, "abcdefghij"), focused)
        flags("raw XTEST", lambda w: x(n, PY, f"{HERE}/rawkey.py", "xtest", "abcdefghij"), focused)
        flags("raw SendEvent", lambda w: x(n, PY, f"{HERE}/rawkey.py", "send", w, "abcdefghij"), focused)
    # 2. Each app against the raw APIs, target focused and target not focused
    for app in apps(["editor", "calculator", "lo-calc", "chrome", "vscode", "nautilus", "xterm"]):
        p = launch(app, env, "final"); w, _ = wait_window(n); time.sleep(7); w = main_window(n); focus_target(n, app, w)
        for mode in ("xtest", "send"):
            ok = 0; ch = 0
            for i in range(11):
                reset(n, app); tok = token(6, True) if app == "calculator" else token(); f0, f1 = f"{OUT}/f0.png", f"{OUT}/f1.png"; capture(n, w["id"], f0)
                rawsend(n, mode, w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.5); capture(n, w["id"], f1)
                got = tok in norm(readback(n, app, env, w["pid"])) or (app == "nautilus" and tok in norm(str(ax(n, "find", w["pid"], tok))))
                if i: ok += got; ch += open(f0, "rb").read() != open(f1, "rb").read()
            rec(test="raw api, target focused", app=app, api=mode, delivered=ok, frame_changed=ch, n=10)
        reset(n, app); o = spawn(["xterm", "-geometry", "40x10+1400+700"], env, subprocess.DEVNULL); time.sleep(1); oid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]
        ok = 0; ch = 0
        for i in range(10):
            x(n, "xdotool", "windowactivate", "--sync", oid); time.sleep(0.2); tok = token(6, True) if app == "calculator" else token(); f0, f1 = f"{OUT}/f0.png", f"{OUT}/f1.png"; capture(n, w["id"], f0)
            rawsend(n, "send", w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.5); capture(n, w["id"], f1)
            ok += tok in norm(readback(n, app, env, w["pid"])) or (app == "nautilus" and tok in norm(str(ax(n, "find", w["pid"], tok)))); ch += open(f0, "rb").read() != open(f1, "rb").read()
        rec(test="raw api, another window focused", app=app, api="send", delivered=ok, frame_changed=ch, n=10)
        kill_tree(o); kill_x(n, "xterm", "-KILL"); stop_app(n, app, p); time.sleep(1)
    # 3. Covered Chrome: why is this not what the earlier experiment saw? One switch at a time.
    CH = f"{APPS}/chrome/opt/google/chrome/chrome"; base = ["--no-sandbox", f"--user-data-dir={env['HOME']}/chrome", "--no-first-run", "--password-store=basic"]
    variants = {"earlier experiment's form (--app, no --force-renderer-accessibility)": base + ["--test-type", f"--app={WATCH}"],
                "--app + --force-renderer-accessibility": base + ["--test-type", "--force-renderer-accessibility", f"--app={WATCH}"],
                "normal window, no --force-renderer-accessibility": base + ["--test-type", WATCH],
                "normal window + --force-renderer-accessibility": base + ["--test-type", "--force-renderer-accessibility", WATCH]}
    for label, args in variants.items():
        for cover in ("xterm", "chrome"):
            for r in range(3):
                p = spawn([CH] + args, env, open(f"{OUT}/final.log", "a")); w, _ = wait_window(n); time.sleep(4); w = main_window(n)
                x(n, "xdotool", "windowsize", w["id"], "700", "300"); x(n, "xdotool", "windowmove", w["id"], "0", "0"); time.sleep(1)
                if cover == "chrome": cv = spawn(app_cmd("chrome", env["HOME"] + "/cover", FORM), env, open(f"{OUT}/final.log", "a"))
                else: cv = spawn(["xterm", "-geometry", "300x100+0+0"], env, subprocess.DEVNULL)
                time.sleep(3); cid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]
                if cover == "chrome": x(n, "xdotool", "windowmove", cid, "0", "0"); x(n, "xdotool", "windowsize", cid, "1920", "1080")
                x(n, "xdotool", "windowactivate", "--sync", cid)
                # frames every 200 ms for 3 s from the moment the cover is on top
                t = time.perf_counter(); v = []; f = f"{OUT}/cov-final.png"
                for i in range(15):
                    capture(n, w["id"], f); v.append((round((time.perf_counter() - t) * 1000), sigma_test(f)["verdict"])); time.sleep(0.2)
                first_flat = next((a for a, b in v if b == "degenerate"), None)
                nodes = ax(n, "dump", w["pid"]).get("nodes")
                rec(test="covered chrome variant", variant=label, cover=cover, r=r, first_flat_ms=first_flat, flat_frames=sum(b == "degenerate" for _, b in v), of=len(v), tree_nodes_while_covered=nodes)
                kill_tree(cv); kill_x(n, "xterm", "-KILL"); kill_tree(p); kill_x(n, "chrome", "-KILL"); time.sleep(1)
    # LibreOffice: look at the covered picture, not just its sigma
    p = launch("lo-calc", env, "final"); w, _ = wait_window(n); time.sleep(7); w = main_window(n); capture(n, w["id"], f"{OUT}/lo-before.png")
    cv = spawn(["xterm", "-geometry", "300x100+0+0"], env, subprocess.DEVNULL); time.sleep(2); cid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]; x(n, "xdotool", "windowactivate", "--sync", cid); time.sleep(3)
    capture(n, w["id"], f"{OUT}/lo-covered.png"); kill_tree(cv); kill_x(n, "xterm", "-KILL"); stop_app(n, "lo-calc", p); stop_x(n)
    # 4. The user's bus on a display with no session of its own (no AT_SPI_BUS published on it)
    b = 75; xv, ob = start_bare(b); U = env_u(); T = {**U, "DISPLAY": f":{b}", **TABLE, "XDG_SESSION_TYPE": "x11"}; T.pop("WAYLAND_DISPLAY")
    for app, press in (("chrome", ("New Tab", "button")), ("vscode", ("File", "menu item")), ("lo-calc", ("File", "menu"))):
        p = launch(app, T, "final"); w, _ = wait_window(b); time.sleep(8); w = main_window(b)
        d = [ax("U", "dump", w["pid"]) for _ in range(11)] if w else []; good = [q["ms"] for q in d[1:] if "ms" in q]
        rec(test="user bus, bare display", app=app, on_xvfb=bool(w), nodes=d[-1].get("nodes") if d else None, ms=summary(good) if good else None, press=ax("U", "press", w["pid"], *press) if w else None, registry=[a.get("name") for a in ax("U", "apps")])
        kill_tree(p); kill_x(b, BIN[app], "-KILL"); u_kill(BIN[app]); time.sleep(1)
    pre = u_native("chrome"); time.sleep(8); p = spawn(app_cmd("chrome", U["HOME"] + "/second"), T, open(f"{OUT}/final.log", "a")); time.sleep(8); w = main_window(b); reg = ax("U", "apps"); copies = [a for a in reg if a.get("name") == "Google Chrome"]
    rec(test="two copies, one registry", copies=len(copies), pids=[a["pid"] for a in copies], xvfb_pid=w and w["pid"], u_windows=u_windows(), same_visible_name=len({a["name"] for a in copies}) == 1)
    kill_tree(p); kill_tree(pre); u_kill("chrome")
    # 5. The spec's proxy again, on the bare display: Chrome, and a notification with its error text
    sock = f"{U['XDG_RUNTIME_DIR']}/bus-final"; px = subprocess.Popen(["xdg-dbus-proxy", U["DBUS_SESSION_BUS_ADDRESS"], sock, "--filter", "--talk=org.a11y.Bus", "--talk=org.freedesktop.secrets", "--talk=org.freedesktop.Notifications", "--talk=org.freedesktop.portal.Desktop"]); time.sleep(0.5)
    e = {**T, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={sock}"}
    r = [subprocess.run(["notify-send", "-p", "Habit run", "leak test"], env=e, capture_output=True, text=True, timeout=30) for _ in range(3)]
    rec(test="notification through the spec's proxy", rc=[q.returncode for q in r], out=[q.stdout.strip() for q in r], err=[q.stderr.strip()[:200] for q in r])
    r = [subprocess.run(["notify-send", "-p", "Habit run", "direct"], env=T, capture_output=True, text=True, timeout=30) for _ in range(3)]
    rec(test="notification direct on the user bus (control)", rc=[q.returncode for q in r], out=[q.stdout.strip() for q in r])
    for i in range(3):
        p = launch("chrome", e, "final"); w, _ = wait_window(b, 12); time.sleep(6); w = main_window(b); rd = ax("U", "dump", w["pid"]) if w else None
        rec(test="chrome through the proxy, bare display", i=i, on_xvfb=bool(w), read_from_user_bus=rd); kill_tree(p); kill_x(b, "chrome", "-KILL"); u_kill("chrome"); time.sleep(1)
    px.terminate(); px.wait(); ob.terminate(); xv.terminate(); subprocess.run([USHELL, "stop"])

# ---------- Fourth pass: redirection held open vs switched on at the moment of capture ---------
def redirect():
    n = 76; start_x(n); env = way_env("D", n); keepers = []
    def keep(*a):
        p = subprocess.Popen([XS, "run", str(n), PY, f"{HERE}/keeper.py", *map(str, a)], stdout=subprocess.PIPE, text=True); p.stdout.readline(); keepers.append(p); return p
    def same(a, b):
        A, B = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
        if A.size != B.size: return None
        pa, pb = A.tobytes(), B.tobytes(); return round(sum(pa[i:i + 3] == pb[i:i + 3] for i in range(0, len(pa), 3)) / (len(pa) / 3), 4)
    for mode in ("none", "held-from-start", "held-from-window"):
        for app in apps(["editor", "calculator", "lo-calc", "vscode", "chrome"]):
            for r in range(3):
                if mode == "held-from-start": keep("sub"); time.sleep(0.3)
                p = launch(app, env, "redirect", WATCH if app == "chrome" else None); w, _ = wait_window(n); time.sleep(6); w = main_window(n)
                if mode == "held-from-window": keep("win", w["id"]); time.sleep(0.3)
                pre = f"{OUT}/rd-pre.png"; c0 = capture(n, w["id"], pre); s0 = sigma_test(pre)
                cv = spawn(["xterm", "-geometry", "300x100+0+0"], env, subprocess.DEVNULL); time.sleep(2); cid = [c["id"] for c in client_windows(n) if c["id"] != w["id"]][-1]; x(n, "xdotool", "windowactivate", "--sync", cid); time.sleep(2)
                seen = []; f = f"{OUT}/rd-{mode}-{app}.png"
                for i in range(11):
                    c = capture(n, w["id"], f); seen.append(open(f, "rb").read() if c.get("ok") else None); time.sleep(1)
                t0 = time.perf_counter(); b = [capture(n, w["id"], f)["ms"] for _ in range(11)]
                rec(mode=mode, app=app, r=r, before=s0["verdict"], covered=sigma_test(f), identical_to_uncovered=same(pre, f), distinct_of_11=len(set(seen)), capture_ms=summary(b[1:]))
                kill_tree(cv); kill_x(n, "xterm", "-KILL"); stop_app(n, app, p)
                for k in keepers: k.kill(); k.wait()
                keepers.clear(); time.sleep(1)
    stop_x(n)
    # The spec's proxy and a notification: ask the service itself, no libnotify in between
    subprocess.run([USHELL, "start"], check=True); U = env_u(); sock = f"{U['XDG_RUNTIME_DIR']}/bus-rd"
    px = subprocess.Popen(["xdg-dbus-proxy", U["DBUS_SESSION_BUS_ADDRESS"], sock, "--filter", "--talk=org.a11y.Bus", "--talk=org.freedesktop.Notifications"]); time.sleep(0.5)
    r = subprocess.run(["gdbus", "call", "--address", f"unix:path={sock}", "--dest", "org.freedesktop.Notifications", "--object-path", "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify", "Habit", "0", "", "Habit run", "leak test", "[]", "{}", "5000"], capture_output=True, text=True, timeout=20)
    rec(test="Notify through the proxy, no libnotify", rc=r.returncode, out=r.stdout.strip()[:120], err=r.stderr.strip()[:200])
    r = subprocess.run(["notify-send", "-p", "Habit run", "again"], env={**U, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={sock}"}, capture_output=True, text=True, timeout=20)
    rec(test="notify-send through the proxy", rc=r.returncode, out=r.stdout.strip()[:80], err=r.stderr.strip()[:200])
    px.terminate(); px.wait(); subprocess.run([USHELL, "stop"])

# ---------- Q5: the clipboard ----------------------------------------------------------
def u_eval(js):
    r = subprocess.run([USHELL, "run", "gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell", "--method", "org.gnome.Shell.Eval", js], capture_output=True, text=True, timeout=10)
    return r.stdout.strip()
def u_set(s): return u_eval(f"const St=imports.gi.St; St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD,'{s}'); 'ok'")
def u_get():
    u_eval("const St=imports.gi.St; global._clip='(none)'; St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD,(c,t)=>{global._clip=t}); 'ok'"); time.sleep(0.3)
    return u_eval("String(global._clip)")
def x_set(n, s, secs=6):
    p = subprocess.Popen([XS, "run", str(n), PY, f"{HERE}/clip.py", "set", s, str(secs)], stdout=subprocess.PIPE, text=True); p.stdout.readline(); return p
def x_get(n):
    return json.loads(x(n, PY, f"{HERE}/clip.py", "get").stdout.strip().splitlines()[-1])
def clip():
    a, b = 69, 70; subprocess.run([USHELL, "start"], check=True); start_x(a); start_x(b)
    for i in range(10):
        t = token()
        u_set(t); rec(test="control U->U", i=i, match=t in u_get())
        r = x_get(a); rec(test="U->Xvfb", i=i, leaked=r.get("text") == t, read=r)
        t2 = token(); p = x_set(a, t2)
        r = x_get(a); rec(test="control Xvfb->Xvfb (another client)", i=i, match=r.get("text") == t2)
        rec(test="Xvfb->U", i=i, leaked=t2 in u_get())
        r = x_get(b); rec(test="Xvfb->second Xvfb", i=i, leaked=r.get("text") == t2)
        p.terminate(); p.wait(); time.sleep(0.2)
    # The app's own copy on the run's display, attributed the way the spec says
    env = way_env("D", a)
    for app in apps(["editor", "lo-calc", "chrome", "vscode", "xterm"]):
        p = launch(app, env, "clip"); w, _ = wait_window(a); time.sleep(7); w = main_window(a); focus_target(a, app, w); apid = w["pid"]
        for i in range(5):
            tok = token(); typed("xtest", a, w, tok + ("\n" if app == "xterm" else "")); time.sleep(0.4)
            if app == "lo-calc": x(a, "xdotool", "key", "Return"); time.sleep(.2); x(a, "xdotool", "key", "Up"); time.sleep(.2)
            if app == "xterm": x(a, "xdotool", "key", "ctrl+shift+c")
            else: x(a, "xdotool", "key", "ctrl+a"); time.sleep(.2); x(a, "xdotool", "key", "ctrl+c")
            time.sleep(0.5); r = x_get(a)
            pasted = None
            if app not in ("xterm", "lo-calc"):
                x(a, "xdotool", "key", "ctrl+a", "BackSpace"); time.sleep(.2); x(a, "xdotool", "key", "ctrl+v"); time.sleep(.4); pasted = tok in norm(readback(a, app, env, apid))
                x(a, "xdotool", "key", "ctrl+a", "BackSpace"); time.sleep(.2)
            rec(app=app, test="app copy on Xvfb", i=i, match=(r.get("text") or "").strip().endswith(tok) if r.get("text") else False, owner=r.get("owner"), owner_pid=r.get("owner_pid"), app_pid=apid, pid_matches=r.get("owner_pid") == apid, paste_back=pasted, user_clipboard_has_it=tok in u_get())
        stop_app(a, app, p); time.sleep(1); r = x_get(a); rec(app=app, test="after app exit", read=r)
    stop_x(a); stop_x(b); subprocess.run([USHELL, "stop"])

# ---------- Q3 + Q6 extras -------------------------------------------------------------
def extras():
    n = 71; subprocess.run([USHELL, "start"], check=True); start_x(n); U = env_u()
    # Does an app keep drawing when nobody can possibly be watching? Stopwatch in Chrome, one frame a second.
    env = way_env("D", n); p = launch("chrome", env, "extras", WATCH); w, _ = wait_window(n); time.sleep(4); w = main_window(n)
    for cond in ("alone", "covered"):
        if cond == "covered":
            xt = spawn(["xterm", "-geometry", "250x90+0+0"], env, subprocess.DEVNULL); time.sleep(1.5); x(n, "xdotool", "search", "--class", "xterm", "windowactivate", "--sync")
        seen = []
        for i in range(11):
            f = f"{OUT}/watch-{cond}-{i}.png"; c = capture(n, w["id"], f); seen.append(hash(open(f, "rb").read()) if c.get("ok") else None); time.sleep(1)
        rec(test="keeps drawing", cond=cond, frames=11, distinct=len(set(seen)), sigma=sigma_test(f))
    kill_tree(xt); stop_app(n, "chrome", p)
    # Notifications: on the user's bus they reach the user's screen; on a private bus?
    for way in "CD":
        e = way_env(way, n); r = [subprocess.run(["notify-send", "-p", "Habit run", "leak test"], env=e, capture_output=True, text=True, timeout=30) for _ in range(3)]
        rec(test="notification", way=way, rc=[x.returncode for x in r], out=[x.stdout.strip() or x.stderr.strip()[:120] for x in r])
    # Sound: a canary listening where the audio server's sockets would be; Chrome plays a tone.
    hits = []
    os.makedirs(f"{U['XDG_RUNTIME_DIR']}/pulse", exist_ok=True)
    def canary(path):
        s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen(16); s.settimeout(0.5)
        while not stop.is_set():
            try: c, _ = s.accept(); hits.append(path); c.close()
            except socket.timeout: pass
        s.close(); os.unlink(path)
    stop = threading.Event(); ts = [threading.Thread(target=canary, args=(f"{U['XDG_RUNTIME_DIR']}/{q}",), daemon=True) for q in ("pulse/native", "pipewire-0")]
    [t.start() for t in ts]; time.sleep(0.3)
    tone = f"{OUT}/tone.html"; open(tone, "w").write("<title>tone</title><script>const a=new AudioContext();const o=a.createOscillator();o.connect(a.destination);o.start();</script>")
    for way in "CD":
        for i in range(3):
            hits.clear(); e = way_env(way, n); cmd = app_cmd("chrome", e["HOME"], f"file://{tone}"); cmd = cmd[:1] + ["--autoplay-policy=no-user-gesture-required"] + cmd[1:]
            p = spawn(cmd, e, open(f"{OUT}/extras.log", "a")); time.sleep(8)
            rec(test="sound canary", way=way, i=i, reached_user_audio_socket=len(set(hits)) > 0, sockets=sorted(set(hits)))
            stop_app(n, "chrome", p); u_kill("chrome")
    stop.set(); [t.join() for t in ts]; stop_x(n); subprocess.run([USHELL, "stop"])

{"redirect": redirect, "final": final, "verify": verify, "ax2": ax2, "leak2": leak2, "xvfb": xvfb, "probe": probe, "leak": leak, "handoff": handoff, "ax": ax_stage, "proxy": proxy, "input": input_stage, "nowm": nowm, "clip": clip, "extras": extras}[STAGE]()
