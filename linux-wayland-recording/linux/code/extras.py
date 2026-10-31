#!/usr/bin/python3
"""Tasks 3b, 5: double-click, programmatic fill, coordinates, clipboard. Usage: extras.py WHAT OUTDIR [APP]"""
import hashlib, json, os, signal, subprocess, sys, time
WHAT, OUT = sys.argv[1], sys.argv[2]; APPN = sys.argv[3] if len(sys.argv) > 3 else {"files": "files", "clip": "editor"}.get(WHAT, "chrome")
TAG = f"{WHAT}-{APPN}"
sys.argv = ["run.py", APPN, OUT, "1"]
import run; from run import wl, apps, Atspi
HERE = os.path.dirname(os.path.abspath(__file__)); RES = f"{OUT}/{TAG}.results.jsonl"; TB = "/var/tmp/wlr-tools/root/usr/bin"
class Up:
    """Start listener + app, maximise unless told not to; set run.py's globals so its helpers work."""
    def __init__(s, app, maxi=True, allow=(), settle=3.0): s.app, s.maxi, s.allow, s.settle = app, maxi, allow, settle
    def __enter__(s):
        wl.cleanup(); time.sleep(0.5)
        run.d = wl.Driver(); ev = f"{OUT}/{TAG}.events.jsonl"; s.ev = ev
        s.li = subprocess.Popen([sys.executable, f"{HERE}/listen.py", ev, *sum((["--allow", a] for a in s.allow), [])], stdout=subprocess.PIPE, text=True); s.li.stdout.readline(); time.sleep(0.5)
        s.p = subprocess.Popen(apps.cmd(s.app), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(120):
            run.A = run.find_app() if not s.allow else next((x for x in wl.apps() if wl.name(x) in s.allow), None)
            if run.A and run.frames(): break
            time.sleep(0.25)
        if not run.A: raise SystemExit(f"{s.app}: not on the bus")
        time.sleep(s.settle); run.LAST[0] = time.monotonic()
        if os.environ.get("WLR_STANDIN"): subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m", "org.gnome.Shell.Eval", "Main.overview.hide()"], stdout=subprocess.DEVNULL); time.sleep(1); run.d.press("shift"); run.LAST[0] = time.monotonic(); time.sleep(1)  # the headless seat only gives focus after a first key
        (idle_only() if s.app in ("qt", "qtf", "gtk3x") else run.guard())
        if s.maxi:
            for _ in range(4):
                run.d.press("super", "up"); run.LAST[0] = time.monotonic(); time.sleep(1.5)
                if not os.environ.get("WLR_WORK"): break
                if wl.ext(next(x for x in run.frames() if wl.showing(x)), Atspi.CoordType.WINDOW)[2] >= 1400: break
            if os.environ.get("WLR_STANDIN"): subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m", "org.gnome.Shell.Eval", "global.display.focus_window.maximize()"], stdout=subprocess.DEVNULL); time.sleep(1.5)
            f = next((x for x in run.frames() if wl.showing(x)), run.frames()[0]); run.FR = wl.ext(f, Atspi.CoordType.WINDOW); run.O = wl.origin(run.FR, run.d.logical)
        return s
    def __exit__(s, *a):
        run.d.release_all(); run.d.stop(); s.li.terminate(); s.li.wait(5)
        try: os.killpg(s.p.pid, signal.SIGTERM)
        except ProcessLookupError: pass
        wl.cleanup()
def idle_only():
    """Qt and XWayland windows may not report ACTIVE at all (that is measured here), so for their harmless window-move keys only the hands-off check applies."""
    since = (time.monotonic() - run.LAST[0]) * 1000
    if since > 1500 and run.idle_ms() < since - 800: raise SystemExit("ABORT: someone touched the machine")
def events(ev, t0, t1):
    return [e for e in map(json.loads, open(ev)) if "t" in e and "role" in e and t0 <= e["t"] <= t1]
def beat(): run.LAST[0] = time.monotonic()

def files():
    os.makedirs(f"{apps.H}/files/ADir", exist_ok=True); os.makedirs(f"{apps.H}/files/ADir/inner", exist_ok=True); os.makedirs(f"{apps.H}/files/BDir", exist_ok=True)
    with Up("files", allow=("org.gnome.Nautilus",), settle=2.5) as u:
        run.dump("files-start"); seq = []
        def item(nm):
            for r in ("list item", "table cell", "tree item", "icon", "grid cell", "button"):
                n = run.find(r, nm)
                if n: return n
        for rep in range(3):
            for kind in ("single", "double"):
                run.guard(); n = item("ADir")
                if not n: wl.jlog(RES, rep=rep, kind=kind, err="item not found"); continue
                x, y = run.centre(n); t0 = time.monotonic()
                run.d.click(x, y) if kind == "single" else run.d.double(x, y)
                beat(); time.sleep(1.5); t1 = time.monotonic(); evs = events(u.ev, t0, t1)
                wl.jlog(RES, rep=rep, kind=kind, n=len(evs), types=[(e["type"], e["role"], e["name"][:24], e["d1"]) for e in evs if e["type"] not in ("object:bounds-changed",) and "defunct" not in e["type"]][:60])
                if kind == "double": run.d.press("alt", "left"); beat(); time.sleep(1.2)
                else: run.d.press("esc"); beat(); time.sleep(0.5)

def fill():
    os.environ["WLR_PAGE"] = "fill.html"; apps.PAGE = f"{apps.HERE}/pages/fill.html"
    with Up(APPN, settle=5) as u:
        run.dump("fill"); clear = run.find("button", "Clear"); fl = run.find("button", "Fill by script")
        for rep in range(11):
            run.guard(); run.click_on(clear); time.sleep(0.4); t0 = time.monotonic(); run.click_on(fl); beat(); time.sleep(0.8); t1 = time.monotonic()
            E = events(u.ev, t0, t1); ins = [e for e in E if "text-changed:insert" in e["type"]]; foc = [e for e in E if "state-changed:focused" in e["type"] and e["d1"] == 1 and e["role"] == "entry"]
            ids = len({e["name"] for e in ins}); span = round((ins[-1]["t"] - ins[0]["t"]) * 1000, 1) if ins else None
            if rep: wl.jlog(RES, kind="script", rep=rep, inserts=len(ins), fields=ids, span_ms=span, field_focus_changes=len(foc), texts=[e.get("text") for e in ins][:8])
        # the human control: a person tabbing through three fields
        for rep in range(5):
            run.click_on(clear); time.sleep(0.3); run.click_on(run.find("entry", "First name")); t0 = time.monotonic()
            for ch in "xyz": run.d.type(ch, gap=0.01); run.d.press("tab", gap=0.005)
            beat(); time.sleep(0.8); E = events(u.ev, t0, time.monotonic()); ins = [e for e in E if "text-changed:insert" in e["type"]]; foc = [e for e in E if "state-changed:focused" in e["type"] and e["d1"] == 1]
            wl.jlog(RES, kind="tabbing", rep=rep, inserts=len(ins), fields=len({e["name"] for e in ins}), span_ms=round((ins[-1]["t"] - ins[0]["t"]) * 1000, 1) if ins else None, field_focus_changes=len(foc))
        if APPN == "firefox":      # real autofill from a saved fake address
            for rep in range(10):
                run.click_on(clear); time.sleep(0.4); run.click_on(run.find("entry", "First name")); time.sleep(0.7); run.d.press("down"); time.sleep(0.9)
                if rep == 0: wl.frame(run.d.node, f"{OUT}/autofill-popup.png")
                run.d.press("down"); time.sleep(0.25); t0 = time.monotonic(); run.d.press("enter"); beat(); time.sleep(1.2)
                E = events(u.ev, t0, time.monotonic()); ins = [e for e in E if "text-changed:insert" in e["type"]]; foc = [e for e in E if "state-changed:focused" in e["type"] and e["d1"] == 1 and e["role"] == "entry"]
                wl.jlog(RES, kind="autofill", rep=rep, inserts=len(ins), fields=len({e["name"] for e in ins}), span_ms=round((ins[-1]["t"] - ins[0]["t"]) * 1000, 1) if ins else None, field_focus_changes=len(foc), order=[e["name"][:12] for e in ins][:10])
            wl.frame(run.d.node, f"{OUT}/autofill-after.png")

def coords():
    from PIL import Image
    import numpy as np
    page = APPN in ("chrome", "firefox")
    if page: os.environ["WLR_PAGE"] = "coord.html"; apps.PAGE = f"{apps.HERE}/pages/coord.html"
    with Up(APPN, maxi=False, settle=6 if page else 2) as u:
        WORK = tuple(map(int, os.environ.get("WLR_WORK", "0,32,1536,832").split(",")))
        hx, hy = WORK[0] + WORK[2] * 0.72, WORK[1] + 10      # an empty part of a maximised window's title area
        steps = [("start", None), ("maximised", ("key", ("super", "up"))), ("dragged-1", ("drag", (hx, hy, 620, 240))), ("dragged-2", ("drag", (620, 240, 980, 420)))]
        for label, k in steps:
            (idle_only() if APPN in ("qt", "qtf", "gtk3x") else run.guard())
            if k and k[0] == "key": run.d.press(*k[1]); beat(); time.sleep(1.6)
            if k and k[0] == "drag": run.d.drag(*k[1], steps=25); beat(); time.sleep(1.6)
            n = next((x for r in ("button", "push button") for x in [run.find(r, "TargetBtn")] if x), None) or next((x for x, _ in wl.walk(run.A, limit=500) if "TargetBtn" in wl.name(x)), None)
            png = f"/var/tmp/wlr-run/coord-{TAG}.png"; ok = wl.frame(run.d.node, png); truth = None
            if ok:
                a = np.array(Image.open(png).convert("RGB")).astype(int); m = (a[:, :, 0] > 230) & (a[:, :, 1] < 40) & (a[:, :, 2] > 230); ys, xs = np.nonzero(m)
                if len(xs) > 50: k_ = run.d.k; truth = [round(xs.min() / k_, 1), round(ys.min() / k_, 1), round((xs.max() - xs.min() + 1) / k_, 1), round((ys.max() - ys.min() + 1) / k_, 1)]
            f = next((x for x in run.frames() if wl.showing(x)), None) or (run.A.get_child_at_index(0) if run.A.get_child_count() else None)
            wl.jlog(RES, app=APPN, pos=label, truth_logical=truth, screen=wl.ext(n) if n else None, window=wl.ext(n, Atspi.CoordType.WINDOW) if n else None, frame_screen=wl.ext(f) if f else None, frame_window=wl.ext(f, Atspi.CoordType.WINDOW) if f else None, frame_png_size=run.d.size, scale_k=run.d.k)

def clip():
    wi = subprocess.run([f"{TB}/wayland-info"], capture_output=True, text=True); names = sorted({l.split("'")[1] for l in wi.stdout.splitlines() if "interface: '" in l})
    wl.jlog(RES, kind="protocols", data_control=[n for n in names if "data_control" in n or "data-control" in n], data_device=[n for n in names if "data_device" in n], all=names)
    log = f"{OUT}/clip-watch.log"; open(log, "w").close()
    # Only a hash of the clipboard is kept, so what the person copied earlier cannot end up in a file.
    w = subprocess.Popen(["bash", "-c", f"exec {TB}/wl-paste --watch bash -c 'echo \"$(date +%s.%N) $(sha256sum | cut -c1-16)\" >> {log}'"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True); time.sleep(1.5)
    alive = w.poll() is None; wl.jlog(RES, kind="wl-paste-watch", alive=alive, returncode=w.poll(), stderr=(w.stderr.read()[:300] if not alive else None))
    xl = None
    try:
        sys.path.insert(0, "/var/tmp/whd-pylib"); xl = subprocess.Popen([sys.executable, f"{HERE}/xclipwatch.py", f"{OUT}/clip-x.log"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception: pass
    time.sleep(0.5)
    with Up("editor", settle=2) as u:
        run.focus_doc(); beat(); seen = []
        for i in range(5):
            run.guard(); s = f"clipword{i}"; run.d.press("ctrl", "a"); run.d.type(s, gap=0.03); time.sleep(0.2); run.d.press("ctrl", "a"); time.sleep(0.1); t0 = time.time(); run.d.press("ctrl", "c"); beat(); time.sleep(1.2)
            one = subprocess.run(f"timeout 4 {TB}/wl-paste -n 2>/dev/null | sha256sum | cut -c1-16", shell=True, capture_output=True, text=True).stdout.strip()
            seen.append({"i": i, "hash": hashlib.sha256(s.encode()).hexdigest()[:16], "t": t0, "oneshot_hash": one})
        wl.jlog(RES, kind="copies", copies=seen)
        run.d.press("ctrl", "a"); run.d.press("ctrl", "z")
    if alive: w.terminate()
    if xl: xl.terminate()
    wl.jlog(RES, kind="watch-results", wl_paste_lines=open(log).read().splitlines(), x_lines=(open(f"{OUT}/clip-x.log").read().splitlines()[:30] if os.path.exists(f"{OUT}/clip-x.log") else None))
{"files": files, "fill": fill, "coords": coords, "clip": clip}[WHAT]()
