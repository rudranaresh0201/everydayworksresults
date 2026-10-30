#!/usr/bin/env python3
"""linux-virtual-display. Usage: run_lvd.py OUTDIR STAGE [APPS]. Run with USHELL_WL=wayland-0.
Stages: display leak times ax input wm overlap geometry dialogs
Two private stand-ins for the person's desktop: LW = headless GNOME Shell (ushell), LX = Xvfb :80 + Openbox with its own bus (xs).
The run's own display has no session of its own, so nothing publishes AT_SPI_BUS on it. Each trial appends one JSON line to OUTDIR/<stage>.jsonl."""
import random, re, select, string
from lib import *
OUT, STAGE = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
PICK = sys.argv[3].split(",") if len(sys.argv) > 3 else None
LX = 80; RUN = 81
QT = {"PYTHONPATH": "/var/tmp/lvd-qt", "LD_LIBRARY_PATH": os.environ.get("LVD_LIBS", "")}
BIN = {"qt-a11y": "qtapp.py", "editor": "gnome-text-editor", "calculator": "gnome-calculator", "lo-calc": "soffice", "chrome": "chrome", "vscode": "code", "firefox": "firefox", "qt": "qtapp.py", "settings": "gnome-control-center"}
ALL = ["calculator", "editor", "lo-calc", "chrome", "vscode", "qt"]
def rec(**k):
    with open(f"{OUT}/{STAGE}.jsonl", "a") as f: f.write(json.dumps(k) + "\n")
    print(json.dumps(k)[:280], flush=True)
def apps(d): return [a for a in d if not PICK or a in PICK]
def token(n=8, digits=False): return "".join(random.choices(string.digits if digits else string.ascii_lowercase, k=n))
def start_session(s):
    if s == "LW": subprocess.run([USHELL, "start"], check=True, stdout=subprocess.DEVNULL)
    else: start_x(LX, size="1280x800")
def stop_session(s):
    subprocess.run([USHELL, "stop"]) if s == "LW" else stop_x(LX)
def base(s): return env_u() if s == "LW" else env_x(LX)
def session_env(s, way, n):
    """A inherits everything and sets DISPLAY. B also removes WAYLAND_DISPLAY. C is the spec's table. Cx adds XDG_SESSION_TYPE=x11."""
    e = {**base(s), "DISPLAY": f":{n}"}
    if way == "A": return e
    e.pop("WAYLAND_DISPLAY", None)
    if way == "B": return e
    e.update(TABLE)
    if way == "Cx": e["XDG_SESSION_TYPE"] = "x11"
    return e
def s_windows(s): return u_windows() if s == "LW" else [w["title"] for w in client_windows(LX)]
def bus(s): return "U" if s == "LW" else LX
def launch(app, env, name, url=None):
    home = env["HOME"]; os.makedirs(home, exist_ok=True); open(f"{home}/note.txt", "a").close()
    if app == "firefox": os.makedirs(f"{home}/ff", exist_ok=True)
    e = {**env, **QT} if app.startswith("qt") else env
    if app == "qt-a11y": e = {**e, "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"}
    return spawn(app_cmd("qt" if app.startswith("qt") else app, home, url), e, open(f"{OUT}/{name}.log", "a"))
def clean(env, app, pop=None):
    """Kill this app's processes, only those whose HOME is the stand-in's or the run's."""
    if pop: kill_tree(pop)
    h = f"HOME={env['HOME']}".encode()
    for p in subprocess.run(["pgrep", "-u", os.environ["USER"], "-f", BIN[app]], capture_output=True, text=True).stdout.split():
        try:
            if h in open(f"/proc/{p}/environ", "rb").read().split(b"\0"): os.kill(int(p), 9)
        except Exception: pass
    time.sleep(0.5)
def wait_window(n, secs=20):
    t = time.perf_counter()
    while time.perf_counter() - t < secs:
        w = main_window(n)
        if w: return w, (time.perf_counter() - t) * 1000
        time.sleep(0.02)
    return None, None
def dsp(n, *cmd, timeout=30):
    return subprocess.run(list(map(str, cmd)), env={"PATH": os.environ["PATH"], "DISPLAY": f":{n}", "HOME": f"/var/tmp/lvd-run/h{n}"}, capture_output=True, text=True, timeout=timeout)
def cap(n, win, out, method="composite"):
    r = dsp(n, CAP, "shot", "--win", win, "--method", method, "--out", out)
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: return {"ok": False, "err": r.stderr[-200:]}
def plain_image(n, win, out):
    """What xwd does: XGetImage on the WINDOW itself, no Composite. xwd is not installed and there is no root here."""
    d = xdisplay.Display(f":{n}"); w = d.create_resource_object("window", win); g = w.get_geometry()
    try:
        i = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
        Image.frombytes("RGB", (g.width, g.height), i.data, "raw", "BGRX").save(out); return True
    except Exception as ex: return str(ex)[:120]
    finally: d.close()
def same(a, b):
    A, B = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if A.size != B.size: return None
    p, q = A.tobytes(), B.tobytes(); return round(sum(p[i:i + 3] == q[i:i + 3] for i in range(0, len(p), 3)) / (len(p) / 3), 4)
def client_message(n, win, atom, data):
    from Xlib.protocol import event
    d = xdisplay.Display(f":{n}"); root = d.screen().root; w = d.create_resource_object("window", win)
    root.send_event(event.ClientMessage(window=w, client_type=d.intern_atom(atom), data=(32, data)), event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask); d.sync(); d.close()
def maximise(n, win):
    d = xdisplay.Display(f":{n}"); a, b = d.intern_atom("_NET_WM_STATE_MAXIMIZED_VERT"), d.intern_atom("_NET_WM_STATE_MAXIMIZED_HORZ"); d.close()
    client_message(n, win, "_NET_WM_STATE", [1, a, b, 1, 0])
def fullscreen(n, win):
    d = xdisplay.Display(f":{n}"); a = d.intern_atom("_NET_WM_STATE_FULLSCREEN"); d.close()
    client_message(n, win, "_NET_WM_STATE", [1, a, 0, 1, 0])
def geom(n, win):
    d = xdisplay.Display(f":{n}"); g = d.create_resource_object("window", win).get_geometry(); d.close(); return g.width, g.height

# ---------- Task 2: bring up a virtual screen ------------------------------------------
def display():
    for i in range(21):
        r, w = os.pipe(); os.set_inheritable(w, True)
        # CLOCK START: spawn. CLOCK STOP: the display number arrives on the -displayfd pipe.
        t = time.perf_counter(); p = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x800x24", "-dpi", "96", "+extension", "COMPOSITE", "-nolisten", "tcp"], pass_fds=(w,), stderr=subprocess.DEVNULL)
        os.close(w); select.select([r], [], [], 5); num = os.read(r, 16).decode().strip(); ms = (time.perf_counter() - t) * 1000; os.close(r)
        rec(test="start", i=i, cold=i == 0, ms=round(ms, 2), display=num)
        if i == 1:
            d = xdisplay.Display(":" + num); root = d.screen().root; g = root.get_geometry(); raw = root.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff).data
            info = {"composite": d.has_extension("Composite"), "width": g.width, "height": g.height, "depth": g.depth, "root_all_black": not any(raw[:400000]), "wm_present": bool(root.get_full_property(d.intern_atom("_NET_SUPPORTING_WM_CHECK"), 0))}
            d.close(); e = {"PATH": os.environ["PATH"], "DISPLAY": ":" + num, "HOME": "/var/tmp/lvd-run/h0"}; os.makedirs(e["HOME"], exist_ok=True); o = subprocess.Popen(["openbox"], env=e, stderr=subprocess.DEVNULL); time.sleep(1)
            d = xdisplay.Display(":" + num); info["wm_after_openbox"] = bool(d.screen().root.get_full_property(d.intern_atom("_NET_SUPPORTING_WM_CHECK"), 0)); d.close(); o.terminate(); rec(test="fresh display", **info)
        p.terminate(); p.wait()

# ---------- Q1: every app, both stand-in sessions, the brief's three ways ----------------
def leak():
    xv, ob = start_bare(RUN)
    for s in ("LW", "LX"):
        start_session(s)
        for app in apps(ALL + ["firefox"]):
            for way in ("A", "B", "C", "Cx"):
                for i in range(1 if app == "firefox" else 3):
                    env = session_env(s, way, RUN); before = s_windows(s); t = time.perf_counter(); p = launch(app, env, f"leak-{s}-{way}"); w = None; leaked = []
                    bound = 25 if app == "firefox" else 15
                    while time.perf_counter() - t < bound:
                        w = main_window(RUN); leaked = [x for x in s_windows(s) if x not in before]
                        if w or leaked or (p.poll() not in (None, 0)): break
                        time.sleep(0.2)
                    ms = (time.perf_counter() - t) * 1000; time.sleep(1.5); leaked = [x for x in s_windows(s) if x not in before]; w = main_window(RUN)
                    rec(session=s, app=app, way=way, i=i, on_xvfb=bool(w), leaked=leaked, first_seen_ms=round(ms), exit=p.poll())
                    clean(env, app, p); time.sleep(0.3)
        stop_session(s)
    ob.terminate(); xv.terminate()

# ---------- Q5: time to a window, the way a run would launch ------------------------------
def times():
    xv, ob = start_bare(RUN)
    for s, way in (("LW", "Cx"), ("LX", "C")):
        start_session(s)
        for app in apps(ALL):
            for i in range(11):
                env = session_env(s, way, RUN)
                # CLOCK START: spawn. CLOCK STOP: the window is in the WM's client list.
                t = time.perf_counter(); p = launch(app, env, "times"); w, ms = wait_window(RUN, 20)
                rec(session=s, app=app, way=way, i=i, cold=i == 0, window_ms=ms and round(ms, 1))
                clean(env, app, p)
        stop_session(s)
    ob.terminate(); xv.terminate()

# ---------- Q2: the accessibility tree with the person's normal bus, with and without Openbox -----
PRESS = {"editor": ("Main Menu", "toggle button"), "chrome": ("New Tab", "button"), "vscode": ("File", "menu item"), "lo-calc": ("File", "menu"), "qt": ("Press me", None), "qt-a11y": ("Press me", None)}
def ax_stage():
    for s, way in (("LW", "Cx"), ("LX", "C")):
        start_session(s); b = bus(s)
        for wm in (True, False):
            xv, ob = start_bare(RUN)
            if not wm: ob.terminate(); ob.wait(); time.sleep(0.5)
            for app in apps(ALL + ["qt-a11y"]):
                env = session_env(s, way, RUN); p = launch(app, env, "ax"); w, _ = wait_window(RUN, 20); time.sleep(7); w = main_window(RUN)
                if not w: rec(session=s, wm=wm, app=app, op="launch", ok=False); clean(env, app, p); continue
                reg = ax(b, "apps"); listed = any(a.get("pid") == w["pid"] for a in reg) if isinstance(reg, list) else None
                d = [ax(b, "dump", w["pid"]) for _ in range(11)]; good = [q["ms"] for q in d[1:] if "ms" in q]
                rec(session=s, wm=wm, app=app, op="read", in_registry=listed, nodes=d[-1].get("nodes"), actionable=d[-1].get("actionable"), ms=summary(good) if good else None)
                if app == "calculator":
                    ok = 0
                    for _ in range(10):
                        for k in ("C", "7", "+", "3", "="): ax(b, "press", w["pid"], k, "button")
                        t = time.perf_counter(); hit = False
                        while time.perf_counter() - t < 3 and not hit:
                            q = ax(b, "text", w["pid"]); hit = isinstance(q, list) and any(i.get("text", "").strip() == "10" for i in q)
                        ok += hit
                    rec(session=s, wm=wm, app=app, op="press 7+3=", ok=ok, n=10)
                elif app in PRESS:
                    name, role = PRESS[app]; ok = 0; r = None; rounds = 1 if app in ("lo-calc", "vscode") else 10
                    f0, f1 = f"{OUT}/a0.png", f"{OUT}/a1.png"
                    for _ in range(rounds):
                        cap(RUN, w["id"], f0); r = ax(b, "press", w["pid"], name, *( [role] if role else [] )); time.sleep(1.2); cap(RUN, w["id"], f1); ok += open(f0, "rb").read() != open(f1, "rb").read()
                    cap(RUN, w["id"], f"{OUT}/ax-{s}-{'wm' if wm else 'nowm'}-{app}.png")
                    rec(session=s, wm=wm, app=app, op=f"press {name}", picture_changed=ok, n=rounds, last=r)
                clean(env, app, p)
            if wm: ob.terminate()
            xv.terminate(); xv.wait(); time.sleep(0.5)
        # Accerciser, on the same bus, with a test app running. Its own window is on a second Xvfb so we can photograph it.
        xv, ob = start_bare(RUN); x2, o2 = start_bare(82); env = session_env(s, way, RUN); p = launch("calculator", env, "ax"); wait_window(RUN); e2 = session_env(s, way, 82)
        ac = spawn(["accerciser"], e2, open(f"{OUT}/ax-accerciser.log", "a")); w, _ = wait_window(82, 25); time.sleep(10); w = main_window(82)
        if w: cap(82, w["id"], f"{OUT}/accerciser-{s}.png")
        rec(session=s, op="accerciser", window=bool(w), reg=[a.get("name") for a in ax(b, "apps")] if isinstance(ax(b, "apps"), list) else None)
        clean(e2, "calculator", ac); kill_tree(ac); clean(env, "calculator", p); ob.terminate(); xv.terminate(); o2.terminate(); x2.terminate(); xv.wait(); x2.wait(); stop_session(s)

# ---------- Task 5: synthetic input, with and without Openbox -------------------------------
def input_stage():
    start_session("LW"); env = session_env("LW", "Cx", RUN)
    for wm in (True, False):
        xv, ob = start_bare(RUN)
        if not wm: ob.terminate(); ob.wait(); time.sleep(0.5)
        p = launch("calculator", env, "input"); w, _ = wait_window(RUN); time.sleep(5); w = main_window(RUN)
        dsp(RUN, "xdotool", "mousemove", 1900, 1060); ok = 0; before = None
        for i in range(10):
            if wm: dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"])
            dsp(RUN, "xdotool", "key", "Escape"); time.sleep(0.2); dsp(RUN, "xdotool", "type", "--delay", "20", "12+3="); t = time.perf_counter(); hit = False
            while time.perf_counter() - t < 3 and not hit:
                q = ax("U", "text", w["pid"]); hit = isinstance(q, list) and any(k.get("text", "").strip() == "15" for k in q)
            ok += hit
        cap(RUN, w["id"], f"{OUT}/calc-{'wm' if wm else 'nowm'}.png"); rec(wm=wm, app="calculator", op="type 12+3=", ok=ok, n=10, pointer="off the window")
        clean(env, "calculator", p)
        # windowactivate (_NET_ACTIVE_WINDOW) needs a WM to answer. Does its absence show?
        r = dsp(RUN, "xdotool", "getactivewindow"); rec(wm=wm, op="xdotool getactivewindow", rc=r.returncode, err=r.stderr.strip()[:120])
        ob.terminate() if wm else None; xv.terminate(); xv.wait(); time.sleep(0.5)
    stop_session("LW")

# ---------- Spec point 4: maximise, fullscreen, dialogs, with and without Openbox ------------
def wm_stage():
    start_session("LW"); env = session_env("LW", "Cx", RUN)
    for wm in (True, False):
        xv, ob = start_bare(RUN)
        if not wm: ob.terminate(); ob.wait(); time.sleep(0.5)
        for app in apps(["editor", "lo-calc", "chrome"]):
            p = launch(app, env, "wm"); w, _ = wait_window(RUN); time.sleep(6); w = main_window(RUN); w0 = geom(RUN, w["id"]); got = 0
            for i in range(10):
                maximise(RUN, w["id"]); time.sleep(0.5); got += geom(RUN, w["id"])[0] > w0[0] and geom(RUN, w["id"])[1] > w0[1] or geom(RUN, w["id"])[0] >= 1900
            rec(wm=wm, app=app, op="maximise", start=w0, after=geom(RUN, w["id"]), took_effect=got, n=10)
            clean(env, app, p)
            p = launch(app, env, "wm"); w, _ = wait_window(RUN); time.sleep(6); w = main_window(RUN); fullscreen(RUN, w["id"]); time.sleep(1); rec(wm=wm, app=app, op="fullscreen", after=geom(RUN, w["id"])); clean(env, app, p)
        # Modal dialog: is it above its parent, and does it take the keys?
        for app, keys in (("editor", "ctrl+shift+s"), ("lo-calc", "ctrl+shift+s")):
            res = []
            for i in range(5):
                p = launch(app, env, "wm"); w, _ = wait_window(RUN); time.sleep(6); w = main_window(RUN); pid = w["pid"]
                if wm: dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"])
                else: dsp(RUN, "xdotool", "windowfocus", w["id"])
                dsp(RUN, "xdotool", "key", keys); time.sleep(3)
                d = xdisplay.Display(f":{RUN}"); root = d.screen().root; order = [c.id for c in root.query_tree().children]; d.close()
                wins = client_windows(RUN)
                others = [c for c in wins if c["id"] != w["id"]]
                # Each client's place in the root's stacking order: via its top-level (frame with a WM, itself without)
                def top(win):
                    d = xdisplay.Display(f":{RUN}"); q = d.create_resource_object("window", win); root = d.screen().root
                    while True:
                        par = q.query_tree().parent
                        if par.id == root.id: break
                        q = par
                    i = q.id; d.close(); return i
                pos = {c["id"]: order.index(top(c["id"])) for c in wins if top(c["id"]) in order}
                above = [c["title"][:40] for c in others if pos.get(c["id"], -1) > pos.get(w["id"], -1)]
                res.append({"others": [c["title"][:40] for c in others], "above_parent": above})
                if i == 0: cap(RUN, w["id"], f"{OUT}/dialog-{app}-{'wm' if wm else 'nowm'}-parent.png"); dsp(RUN, CAP, "shot", "--win", w["id"], "--method", "screen", "--out", f"{OUT}/dialog-{app}-{'wm' if wm else 'nowm'}-screen.png")
                clean(env, app, p)
                clean(env, "editor") if app == "editor" else None
            rec(wm=wm, app=app, op="dialog", trials=res)
        ob.terminate() if wm else None; xv.terminate(); xv.wait(); time.sleep(0.5)
    stop_session("LW")

# ---------- Task 6: pixels of a half-covered window ----------------------------------------
def overlap():
    start_session("LW"); env0 = session_env("LW", "Cx", RUN)
    for setup in ("Composite on, nothing redirected", "Composite on, redirect held", "Composite extension off"):
        xv = subprocess.Popen(["Xvfb", f":{RUN}", "-screen", "0", "1600x1000x24", "-dpi", "96", "-extension" if "off" in setup else "+extension", "Composite", "-nolisten", "tcp", "-noreset"], stderr=subprocess.DEVNULL); time.sleep(1)
        e = {"PATH": os.environ["PATH"], "HOME": f"/var/tmp/lvd-run/h{RUN}", "DISPLAY": f":{RUN}"}; os.makedirs(e["HOME"], exist_ok=True); ob = subprocess.Popen(["openbox"], env=e, stderr=subprocess.DEVNULL); time.sleep(1)
        held = "held" in setup; short = {"Composite on, nothing redirected": "none", "Composite on, redirect held": "held", "Composite extension off": "noext"}[setup]
        for app in apps(["editor", "lo-calc", "chrome"]):
            for r in range(3):
                env = {**env0, "HOME": f"/var/tmp/lvd-run/ov-{short}-{r}"}; os.makedirs(env["HOME"], exist_ok=True); keeper = None
                if held: keeper = subprocess.Popen([PY, f"{HERE}/keeper.py", "sub"], env=e, stdout=subprocess.PIPE, text=True); keeper.stdout.readline()
                cmd = app_cmd(app, env["HOME"], FORM) if app != "editor" else ["gnome-text-editor", "--standalone"]
                p = spawn(cmd, env, open(f"{OUT}/overlap.log", "a")); w, _ = wait_window(RUN, 25); time.sleep(7); w = main_window(RUN)
                dsp(RUN, "xdotool", "windowmove", w["id"], 50, 50); dsp(RUN, "xdotool", "windowsize", w["id"], 800, 600); time.sleep(1); dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"])
                if app != "chrome": dsp(RUN, "xdotool", "type", "--delay", "20", "BANANA BANANA BANANA BANANA BANANA BANANA BANANA"); time.sleep(0.5)
                # The reference: this window, uncovered, read by this setup's own best method
                ref = f"{OUT}/ov-ref-{short}-{app}.png"
                if held: cap(RUN, w["id"], ref)
                else: plain_image(RUN, w["id"], ref)
                # The cover: a pure red window over the right half
                cv = spawn(["xterm", "-bg", "red", "-geometry", "80x50+450+50"], e, subprocess.DEVNULL); time.sleep(1.5); cid = [c["id"] for c in client_windows(RUN) if c["id"] != w["id"]][-1]; dsp(RUN, "xdotool", "windowactivate", "--sync", cid); time.sleep(1.5)
                out = {}
                def note(name, f, ok, err=None): out[name] = {"ok": ok is True or ok, "match_uncovered": same(ref, f) if ok is True else None, "red_share": red_share(f) if ok is True else None, "err": err}
                f = f"{OUT}/ov-{short}-{app}-window.png"; q = plain_image(RUN, w["id"], f); note("XGetImage on the window (what xwd does)", f, q, None if q is True else q)
                if not held:
                    f = f"{OUT}/ov-{short}-{app}-root.png"; q = cap(RUN, w["id"], f, "screen"); note("XGetImage on the root, window's rectangle", f, bool(q.get("ok")) or False, q.get("err"))
                f = f"{OUT}/ov-{short}-{app}-composite.png"; q = cap(RUN, w["id"], f); note("Composite pixmap" + (", redirect held" if held else ", redirect only during the capture"), f, bool(q.get("ok")) or False, q.get("err"))
                rec(setup=setup, app=app, r=r, methods=out)
                kill_tree(cv); kill_tree(p); clean(env, app); keeper.kill() if keeper else None; time.sleep(1)
        ob.terminate(); xv.terminate(); xv.wait(); time.sleep(0.5)
    stop_session("LW")
def red_share(f):
    """Share of pixels that are the cover's pure red: the neighbour's pixels, in the wrong picture."""
    im = Image.open(f).convert("RGB"); b = im.tobytes(); return round(sum(b[i] > 240 and b[i + 1] < 16 and b[i + 2] < 16 for i in range(0, len(b), 3)) / (len(b) / 3), 4)

# ---------- Follow-up: file dialogs, stacking after a raise, and Qt on the Wayland stand-in ------
def top_of(n, win):
    d = xdisplay.Display(f":{n}"); q = d.create_resource_object("window", win); root = d.screen().root
    while True:
        par = q.query_tree().parent
        if par.id == root.id: break
        q = par
    i = q.id; d.close(); return i
def stack_order(n):
    d = xdisplay.Display(f":{n}"); o = [c.id for c in d.screen().root.query_tree().children]; d.close(); return o
def dialogs():
    KEYS = {"editor": "ctrl+s", "lo-calc": "ctrl+shift+s", "chrome": "ctrl+s", "vscode": "ctrl+shift+s"}
    for s, way in (("LW", "Cx"), ("LX", "C")):
        start_session(s); xv, ob = start_bare(RUN)
        for app in apps(list(KEYS)):
            for i in range(3):
                env = session_env(s, way, RUN); p = launch(app, env, "dialogs"); w, _ = wait_window(RUN, 20); time.sleep(7); w = main_window(RUN); dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"])
                if app in ("editor", "vscode"): dsp(RUN, "xdotool", "type", "--delay", "20", "hello"); time.sleep(0.5)
                before = s_windows(s); ids = {c["id"] for c in client_windows(RUN)}; dsp(RUN, "xdotool", "key", KEYS[app]); time.sleep(4)
                on_run = [c["title"][:40] for c in client_windows(RUN) if c["id"] not in ids]; on_user = [x[:40] for x in s_windows(s) if x not in before]
                reg = ax(bus(s), "apps"); names = sorted({a.get("name") for a in reg}) if isinstance(reg, list) else reg
                rec(session=s, app=app, i=i, dialog_on_run_display=on_run, dialog_on_user_desktop=on_user, registry=names)
                if i == 0: dsp(RUN, CAP, "shot", "--win", w["id"], "--method", "screen", "--out", f"{OUT}/dlg-{s}-{app}.png")
                clean(env, app, p); clean(env, "editor") if app == "editor" else None
                for b in ("xdg-desktop-portal-gtk",): pass
        ob.terminate(); xv.terminate(); xv.wait(); stop_session(s); time.sleep(0.5)
    # Stacking: a raised parent, with and without a window manager (LibreOffice's Save dialog appears on the display)
    start_session("LW"); env = session_env("LW", "Cx", RUN)
    for wm in (True, False):
        xv, ob = start_bare(RUN)
        if not wm: ob.terminate(); ob.wait(); time.sleep(0.5)
        res = []
        for i in range(5):
            p = launch("lo-calc", env, "dialogs"); w, _ = wait_window(RUN, 20); time.sleep(7); w = main_window(RUN)
            dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"]) if wm else dsp(RUN, "xdotool", "windowfocus", w["id"])
            dsp(RUN, "xdotool", "key", "ctrl+shift+s"); time.sleep(3); o = [c for c in client_windows(RUN) if c["id"] != w["id"]]
            if not o: res.append({"dialog": False}); clean(env, "lo-calc", p); continue
            pt, dt = top_of(RUN, w["id"]), top_of(RUN, o[0]["id"]); so = stack_order(RUN); first = so.index(dt) > so.index(pt)
            dsp(RUN, "xdotool", "windowraise", pt); time.sleep(1); so = stack_order(RUN); res.append({"dialog": o[0]["title"][:30], "above_when_opened": first, "above_after_parent_raised": so.index(dt) > so.index(pt)})
            if i == 0: dsp(RUN, CAP, "shot", "--win", w["id"], "--method", "screen", "--out", f"{OUT}/stack-{'wm' if wm else 'nowm'}-raised.png")
            clean(env, "lo-calc", p)
        rec(wm=wm, test="stacking after raising the parent", trials=res)
        ob.terminate() if wm else None; xv.terminate(); xv.wait(); time.sleep(0.5)
    stop_session("LW")
    # Qt reads 1 node on the Wayland stand-in and 5 on the X11 one. What differs?
    xv, ob = start_bare(RUN)
    for s in ("LW", "LX"):
        start_session(s); e0 = session_env(s, "Cx", RUN)
        for label, extra in (("as run", {}), ("QT_ACCESSIBILITY=1", {"QT_ACCESSIBILITY": "1"}), ("no XDG_CURRENT_DESKTOP, GSETTINGS default", {"XDG_CURRENT_DESKTOP": "", "GSETTINGS_BACKEND": ""})):
            e = {**e0, **extra}; p = launch("qt", e, "dialogs"); w, _ = wait_window(RUN); time.sleep(6); w = main_window(RUN)
            q = ax(bus(s), "dump", w["pid"], f"{OUT}/qt-{s}-{label[:6]}.tree") if w else None; rec(session=s, test="qt tree", variant=label, nodes=q and q.get("nodes"))
            clean(e, "qt", p); time.sleep(0.5)
        st = subprocess.run([USHELL if s == "LW" else XS, "run", *([] if s == "LW" else [str(LX)]), "gdbus", "call", "--session", "--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus", "--method", "org.freedesktop.DBus.Properties.GetAll", "org.a11y.Status"], capture_output=True, text=True, timeout=15)
        rec(session=s, test="org.a11y.Status", out=st.stdout.strip()[:120], err=st.stderr.strip()[:120]); stop_session(s)
    ob.terminate(); xv.terminate()

def dialogs2():
    """Through the spec's proxy, exactly its policy, then the same without the portal grant."""
    KEYS = {"editor": "ctrl+s", "chrome": "ctrl+s", "vscode": "ctrl+shift+s"}; OWN = {"editor": "org.gnome.TextEditor", "chrome": None, "vscode": None}
    start_session("LW"); U = env_u(); xv, ob = start_bare(RUN)
    for label, portal in (("spec policy", True), ("no portal grant", False)):
        for app in apps(list(KEYS)):
            for i in range(3):
                sock = f"{U['XDG_RUNTIME_DIR']}/bus-d-{app}-{i}"; args = ["xdg-dbus-proxy", U["DBUS_SESSION_BUS_ADDRESS"], sock, "--filter", "--talk=org.a11y.Bus", "--talk=org.freedesktop.secrets", "--talk=org.freedesktop.Notifications"]
                if portal: args.append("--talk=org.freedesktop.portal.Desktop")
                if OWN[app]: args.append(f"--own={OWN[app]}")
                px = subprocess.Popen(args); time.sleep(0.5); env = {**session_env("LW", "Cx", RUN), "DBUS_SESSION_BUS_ADDRESS": f"unix:path={sock}"}
                p = launch(app, env, "dialogs2"); w, _ = wait_window(RUN, 20); time.sleep(7); w = main_window(RUN)
                if not w: rec(policy=label, app=app, i=i, launch=False, exit=p.poll()); clean(env, app, p); px.terminate(); px.wait(); continue
                dsp(RUN, "xdotool", "windowactivate", "--sync", w["id"])
                if app in ("editor", "vscode"): dsp(RUN, "xdotool", "type", "--delay", "20", "hello"); time.sleep(0.5)
                before = u_windows(); ids = {c["id"] for c in client_windows(RUN)}; f0 = f"{OUT}/d0.png"; cap(RUN, w["id"], f0)
                # CLOCK: from the shortcut to a dialog appearing anywhere, bound 10 s
                dsp(RUN, "xdotool", "key", KEYS[app]); t = time.perf_counter(); on_run = on_user = []; seen = None
                while time.perf_counter() - t < 10:
                    on_run = [c["title"][:40] for c in client_windows(RUN) if c["id"] not in ids]; on_user = [x[:40] for x in u_windows() if x not in before]
                    if on_run or on_user: seen = round((time.perf_counter() - t) * 1000); break
                    time.sleep(0.1)
                time.sleep(1); f1 = f"{OUT}/d2-{label[:4]}-{app}.png"; cap(RUN, w["id"], f1); dsp(RUN, CAP, "shot", "--win", w["id"], "--method", "screen", "--out", f"{OUT}/d2-{label[:4]}-{app}-screen.png")
                alive = ax("U", "dump", w["pid"]).get("nodes")
                rec(policy=label, app=app, i=i, dialog_on_run_display=on_run, dialog_on_user_desktop=on_user, seen_ms=seen, app_tree_nodes_after=alive)
                clean(env, app, p); px.terminate(); px.wait(); time.sleep(0.5)
    ob.terminate(); xv.terminate(); xv.wait(); stop_session("LW")
    xv, ob = start_bare(RUN); start_session("LW"); e0 = session_env("LW", "Cx", RUN)
    for label, extra in (("as run", {}), ("no XDG_CURRENT_DESKTOP", {"XDG_CURRENT_DESKTOP": ""}), ("no GSETTINGS_BACKEND", {"GSETTINGS_BACKEND": ""})):
        for i in range(3):
            e = {**e0, **extra}; p = launch("qt", e, "dialogs2"); w, _ = wait_window(RUN); time.sleep(10); w = main_window(RUN); q = ax("U", "dump", w["pid"]) if w else {}; rec(test="qt tree, Wayland stand-in", variant=label, i=i, nodes=q.get("nodes")); clean(e, "qt", p); time.sleep(0.5)
    stop_session("LW"); start_session("LX"); e0 = session_env("LX", "C", RUN)
    for i in range(3):
        p = launch("qt", e0, "dialogs2"); w, _ = wait_window(RUN); time.sleep(10); w = main_window(RUN); q = ax(LX, "dump", w["pid"]) if w else {}; rec(test="qt tree, X11 stand-in", variant="as run", i=i, nodes=q.get("nodes")); clean(e0, "qt", p); time.sleep(0.5)
    stop_session("LX"); ob.terminate(); xv.terminate()

# ---------- Task 7: how small is too small? --------------------------------------------------
def geometry():
    for s, way in (("LW", "Cx"),):
        start_session(s); b = bus(s)
        for size in ("1920x1080", "1280x800", "1024x768", "800x600"):
            W_, H_ = map(int, size.split("x")); xv, ob = start_bare_size(RUN, size)
            for app in apps(["lo-calc", "settings", "vscode", "chrome"]):
                for r in range(3):
                    env = session_env(s, way, RUN); p = launch(app, env, "geometry"); w, _ = wait_window(RUN, 25); time.sleep(9); w = main_window(RUN)
                    if not w: rec(size=size, app=app, r=r, ok=False, exit=p.poll()); clean(env, app, p); continue
                    maximise(RUN, w["id"]); time.sleep(3); w = main_window(RUN); j = f"{OUT}/geo-{app}-{size}-{r}.json"; q = ax(b, "layout", w["pid"], j, timeout=90)
                    if r == 0: cap(RUN, w["id"], f"{OUT}/geo-{app}-{size}.png")
                    rec(size=size, app=app, r=r, window=(w["w"], w["h"]), nodes=q.get("nodes"), err=q.get("error"), title=w["title"][:40])
                    clean(env, app, p)
            ob.terminate(); xv.terminate(); xv.wait(); time.sleep(0.5)
        stop_session(s)

{"dialogs2": dialogs2, "dialogs": dialogs, "display": display, "leak": leak, "times": times, "ax": ax_stage, "input": input_stage, "wm": wm_stage, "overlap": overlap, "geometry": geometry}[STAGE]()
