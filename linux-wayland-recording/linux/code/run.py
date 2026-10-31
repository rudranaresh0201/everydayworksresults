#!/usr/bin/python3
"""Task 2/3: do the brief's eight actions with real pointer and keyboard input, n times per app, while listen.py records.
Clock: time.monotonic() around each action (same clock as listen.py, so the two logs join by time).
Usage: run.py APP OUTDIR [REPS] [ACTIONS,comma]. Input goes wherever focus is, so every action first checks the test app is active."""
import json, os, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl, apps
from wl import Atspi
Atspi.init()
APP, OUT = sys.argv[1], sys.argv[2]; REPS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
ONLY = sys.argv[4].split(",") if len(sys.argv) > 4 else None
HERE = os.path.dirname(os.path.abspath(__file__)); os.makedirs(OUT, exist_ok=True)
WORD = "habitword"
d = None; A = None; O = (0, 0); FR = None

def act_log(**k): wl.jlog(f"{OUT}/{APP}.actions.jsonl", **k)
def find_app():
    for x in wl.apps():
        try:
            if wl.tagged(x.get_process_id()): return x
        except Exception: pass
def frames():
    out = []
    for i in range(A.get_child_count()):
        k = A.get_child_at_index(i)
        if k and wl.role(k) in ("frame", "window", "dialog", "alert", "file chooser"): out.append(k)
    return out
def states(n): return [Atspi.StateType(i).value_nick for i in range(45) if n.get_state_set().contains(Atspi.StateType(i))]
def other_active():
    """Is a window of some OTHER app reporting active? Read as a yes/no: names of other apps are never read."""
    for x in wl.apps():
        try:
            if wl.tagged(x.get_process_id()): continue
            for i in range(x.get_child_count()):
                k = x.get_child_at_index(i)
                if k and k.get_state_set().contains(Atspi.StateType.ACTIVE): return True
        except Exception: pass
    return False
LAST = [time.monotonic()]
def idle_ms():
    return wl.call("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime", None, "(t)")[0]
def ours_active():
    for f in frames():
        try:
            if f.get_state_set().contains(Atspi.StateType.ACTIVE): return True
        except Exception: pass
    return False
def guard():
    """Input goes wherever focus is, so: send nothing unless a window of OUR test app says it is active,
    no other app says so, and nobody has touched the machine since our own last injection."""
    for _ in range(12):
        if ours_active() and not other_active(): break
        time.sleep(0.25)
    else: raise SystemExit("ABORT: the test app is not the active window, no input sent")
    since = (time.monotonic() - LAST[0]) * 1000
    if since > 1500 and idle_ms() < since - 800: raise SystemExit(f"ABORT: someone touched the machine (idle {idle_ms()} ms, ours {since:.0f} ms ago)")
def find(role, nm=None, contains=True, scope=None, limit=8000):
    for n, _ in wl.walk(scope or A, limit=limit):
        if wl.role(n) != role or not wl.showing(n): continue
        if nm is None or (nm.lower() in wl.name(n).lower() if contains else wl.name(n) == nm): return n
def in_web(n):
    """Measured at scale 1.25: Chromium reports web content in physical pixels, and its frame and own toolbar in logical ones."""
    for _ in range(45):
        n = n.get_parent()
        if not n: return False
        if wl.role(n) == "document web": return True
    return False
def box(n):
    x, y, w, h = wl.ext(n, Atspi.CoordType.WINDOW)
    if APP in ("chrome", "vscode") and in_web(n): x, y, w, h = x / d.k, y / d.k, w / d.k, h / d.k
    return x, y, w, h
def centre(n):
    x, y, w, h = box(n); return O[0] + x + w / 2, O[1] + y + h / 2
def para():
    for n, _ in wl.walk(A, limit=8000):
        if wl.role(n) == "paragraph" and wl.showing(n):
            try:
                if Atspi.Text.get_text(n, 0, 9) == "The quick": return n
            except Exception: pass
def click_on(n, b=wl.BTN_LEFT): x, y = centre(n); d.click(x, y, b)
def dump(tag):
    with open(f"{OUT}/{APP}.tree-{tag}.txt", "w") as f:
        for n, dep in wl.walk(A, limit=6000):
            if wl.showing(n) and wl.role(n) not in ("panel", "section", "filler", "static", "label"):
                f.write(f"{dep} {wl.role(n)} {wl.name(n)[:50]!r} W{wl.ext(n, Atspi.CoordType.WINDOW)}\n")

# ---- per-app knowledge: what to act on. pt = a point inside the text, relative to the window origin.
def doc_pt():
    W, H = FR[2], FR[3]
    return {"editor": (120, 130), "writer": (300, 300), "vscode": (800, 200)}.get(APP)
def act_toolbar():
    t = {"editor": ("toggle button", "Document Properties"), "writer": ("push button", "Bold"), "firefox": ("push button", "Reload"), "chrome": ("button", "Press me"), "vscode": ("check box", "Toggle Primary Side Bar")}[APP]
    if APP == "firefox": t = ("button", "Press me")
    n = find(*t) or find("button", t[1]) or find("toggle button", t[1]); click_on(n)
    time.sleep(0.8)
    if APP == "editor": d.press("esc")
def act_plainbtn():
    click_on(find("button", "New Tab")); time.sleep(0.8)
def focus_doc():
    if APP in ("chrome", "firefox"): click_on(find("entry", "Word"))
    else: x, y = doc_pt(); d.click(O[0] + x, O[1] + y)
    time.sleep(0.4)
def act_type():
    focus_doc(); time.sleep(0.2); act_log(sub="typing", t=time.monotonic()); d.type(WORD)
def act_menu():
    """Opened with a real click. The item is picked by keyboard: popups report positions relative to themselves, so a click cannot be aimed from the tree alone."""
    op = {"editor": ("toggle button", "Main Menu"), "writer": ("menu", "View"), "chrome": ("button", "Chrome"), "firefox": ("button", "Firefox"), "vscode": ("menu item", "View")}[APP]
    n = (find("button", "Chrome", contains=False) if APP == "chrome" else None) or find(*op) or find("toggle button", op[1]) or find("push button", op[1]) or find("button", op[1]); click_on(n); time.sleep(0.9); dump("menu")
    for k in {"editor": ["down", "enter"], "writer": ["down", "enter"], "chrome": ["down", "enter"], "firefox": ["down", "enter"], "vscode": ["down", "enter"]}[APP]: d.press(k); time.sleep(0.25)
    time.sleep(0.7)
    if APP in ("chrome", "firefox"): d.press("ctrl", "w")
    elif APP == "editor": d.press("esc")
    elif APP == "vscode": d.press("esc")
def act_right():
    if APP in ("chrome", "firefox"): x, y = centre(para())
    else: x, y = doc_pt(); x += O[0]; y += O[1]
    d.click(x, y, wl.BTN_RIGHT); time.sleep(0.9); dump("right"); d.press("esc")
def act_select():
    if APP in ("chrome", "firefox"):
        x, y, w, h = box(para()); y0 = O[1] + y + h / 2; d.drag(O[0] + x + 5, y0, O[0] + x + 260, y0)
    else:
        x, y = doc_pt(); d.drag(O[0] + x - 40, O[1] + y, O[0] + x + 140, O[1] + y)
    time.sleep(0.3); d.click(O[0] + FR[2] * 0.6, O[1] + FR[3] - 80)      # clear it, or the next drag would drag the selected text
def act_check():
    if APP in ("chrome", "firefox"): click_on(find("check box", "Tick")); return
    if APP == "editor":
        d.press("ctrl", "comma"); time.sleep(1.3); dump("settings")
        n = find("toggle button") or find("check box") or find("switch"); act_log(sub="target", role=wl.role(n) if n else None); click_on(n) if n else None; time.sleep(0.5); d.press("esc"); return
    if APP == "writer":
        d.press("alt", "F12") if False else None
        d.press("alt", "t"); time.sleep(0.5); d.press("o"); time.sleep(1.8); dump("settings"); n = find("check box"); click_on(n); time.sleep(0.5); click_on(n); time.sleep(0.4); d.press("esc"); return
    if APP == "vscode":
        d.press("ctrl", "comma"); time.sleep(2.5); dump("settings"); n = find("check box"); act_log(sub="target", role=wl.role(n) if n else None); click_on(n) if n else None; time.sleep(0.5); d.press("ctrl", "w")
def act_scroll():
    if APP in ("chrome", "firefox"): x, y = centre(find("heading", "Actions"))
    else: x, y = doc_pt(); x += O[0]; y += O[1]
    d.move(x, y); time.sleep(0.3); d.wheel(6); time.sleep(0.6); d.wheel(-6)
def act_save():
    focus_doc(); d.press("ctrl", "s"); time.sleep(1.5); dump("save"); 
    if APP in ("chrome", "firefox"): d.press("esc")
ACTIONS = {"toolbar": act_toolbar, "type": act_type, "menu": act_menu, "right": act_right, "select": act_select, "check": act_check, "scroll": act_scroll, "save": act_save, "plainbtn": act_plainbtn}

def main():
    global d, A, O, FR
    open(f"{apps.H}/doc.txt", "w").write("line one is here with several words\n" * 80) if os.makedirs(apps.H, exist_ok=True) is None else None
    wl.cleanup(); time.sleep(0.5)
    d = wl.Driver(); sc = d.logical
    ev = f"{OUT}/{APP}.events.jsonl"
    li = subprocess.Popen([sys.executable, f"{HERE}/listen.py", ev], stdout=subprocess.PIPE, text=True); li.stdout.readline(); time.sleep(0.5)
    t0 = time.monotonic()
    p = subprocess.Popen(apps.cmd(APP), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(120):
            A = find_app()
            if A and frames() and any(wl.showing(f) for f in frames()): break
            time.sleep(0.25)
        if not A: raise SystemExit("no tagged app on the bus: " + str([(x.get_process_id()) for x in wl.apps()]))
        act_log(event="app_up", s=round(time.monotonic() - t0, 2), name=A.get_name(), pid=A.get_process_id()); time.sleep(float(os.environ.get("WLR_SETTLE", "3")))
        if os.environ.get("WLR_STANDIN"): subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m", "org.gnome.Shell.Eval", "Main.overview.hide()"], stdout=subprocess.DEVNULL); time.sleep(1); d.press("shift"); LAST[0] = time.monotonic(); time.sleep(1)  # the headless seat only gives focus after a first key
        guard()
        for _ in range(4):      # Firefox can ignore the key while still starting
            d.press("super", "up"); LAST[0] = time.monotonic(); time.sleep(1.5)
            if not os.environ.get("WLR_WORK"): break
            f = next(x for x in frames() if wl.showing(x))
            if wl.ext(f, Atspi.CoordType.WINDOW)[2] >= 1400: break   # by width: Firefox grows a notification bar, not its height
        if os.environ.get("WLR_STANDIN"):      # the stand-in has no maximise binding of its own
            subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m", "org.gnome.Shell.Eval", "global.display.focus_window.maximize()"], stdout=subprocess.DEVNULL); time.sleep(1.5)
        f = next(x for x in frames() if wl.showing(x)); FR = wl.ext(f, Atspi.CoordType.WINDOW)
        O = wl.origin(FR, sc); act_log(event="geom", frame=FR, origin=O, screen=sc, ext_screen=wl.ext(f), frame_states=states(f))
        dump("start"); wl.frame(d.node, f"{OUT}/{APP}.start.png")
        for a in (ONLY or [x for x in ACTIONS if x != "plainbtn" or APP == "editor"]):
            for rep in range(REPS):
                guard(); t1 = time.monotonic(); err = None
                try: ACTIONS[a]()
                except SystemExit: raise
                except Exception as x: err = repr(x)[:200]
                LAST[0] = t2 = time.monotonic(); time.sleep(1.0); act_log(action=a, rep=rep, t0=round(t1, 4), t1=round(t2, 4), err=err)
                if rep == 0: wl.frame(d.node, f"{OUT}/{APP}.{a}.png"); d.press("esc"); LAST[0] = time.monotonic(); time.sleep(0.3)
    finally:
        d.release_all(); d.stop(); li.terminate(); li.wait(5)
        try: os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError: pass
        wl.cleanup()
if __name__ == "__main__": main()
