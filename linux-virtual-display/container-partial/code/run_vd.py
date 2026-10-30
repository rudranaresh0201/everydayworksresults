#!/usr/bin/env python3
"""linux-virtual-display: the parts the earlier Xvfb round did not cover.

Usage: run_vd.py OUTDIR STAGE [APPS]
Stages: env displayfd ways a11y input pixels geometry
Each stage appends one JSON line per trial to OUTDIR/<stage>.jsonl.

Clock: time.perf_counter (monotonic). Runs in a container or on a real Ubuntu desktop: the real
desktop is never touched either way, because every test uses private displays and stand-ins.
Display numbers 81-89 are ours.
"""
import hashlib, random, re, select, shutil, string
import psutil
from lib import *

OUT, STAGE = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
PICK = sys.argv[3].split(",") if len(sys.argv) > 3 else None
ALL = ["calculator", "editor", "lo-calc", "firefox", "chrome", "vscode", "kcalc"]
FF = shutil.which("firefox") if not os.path.exists("/opt/firefox/firefox") else "/opt/firefox/firefox"
SOFFICE = shutil.which("soffice") or "/opt/libreoffice26.8/program/soffice"
CHROME = shutil.which("google-chrome") or f"{APPS}/chrome/opt/google/chrome/chrome"
# The Electron binary, not the `code` launcher, which stops to ask for WSL setup on a WSL kernel.
CODE = "/usr/share/code/code" if os.path.exists("/usr/share/code/code") else f"{APPS}/code/VSCode-linux-x64/code"
XS_BIN, BARE_BASE = f"{HERE}/xs", "/var/tmp/lvd"


def rec(**k):
    with open(f"{OUT}/{STAGE}.jsonl", "a") as f:
        f.write(json.dumps(k) + "\n")
    print(json.dumps(k)[:300], flush=True)


def apps(default):
    return [a for a in default if not PICK or a in PICK]


def token(n=8, digits=False):
    return "".join(random.choices(string.digits if digits else string.ascii_lowercase, k=n))


def cmd_for(app, home):
    os.makedirs(home, exist_ok=True)
    open(f"{home}/note.txt", "a").close()
    return {
        "calculator": ["gnome-calculator"],
        "editor": ["gnome-text-editor", "--standalone", f"{home}/note.txt"],
        "lo-calc": [SOFFICE, "--calc", "--norestore", "--nologo", "--nolockcheck", f"-env:UserInstallation=file://{home}/lo"],
        "firefox": [FF, "--no-remote", "--profile", f"{home}/ff"],
        "chrome": [CHROME, "--no-sandbox", "--test-type", f"--user-data-dir={home}/chrome", "--no-first-run", "--no-default-browser-check",
                   "--password-store=basic", "--force-renderer-accessibility", FORM],
        "vscode": [CODE, "--no-sandbox", f"--user-data-dir={home}/vscode", f"--extensions-dir={home}/vsx", "--password-store=basic",
                   "--disable-workspace-trust", "--skip-welcome", "--force-renderer-accessibility", "--wait", "--new-window", f"{home}/note.txt"],
        "kcalc": ["kcalc"],
        "settings": ["gnome-control-center"],
    }[app]


PAT = {"calculator": "gnome-calculator", "editor": "gnome-text-editor", "lo-calc": "soffice", "firefox": "firefox", "chrome": "chrome", "vscode": "code", "kcalc": "kcalc", "settings": "gnome-control-center"}


def fresh_home(n, app):
    h = f"{BARE_BASE}/h-{n}-{app}"
    shutil.rmtree(h, ignore_errors=True)
    os.makedirs(h, exist_ok=True)
    os.makedirs(f"{h}/ff", exist_ok=True)
    return h


def killall(pop=None, pat=None):
    """By command line, never this runner or its parents (its own arguments may name an app)."""
    if pop is not None:
        kill_tree(pop)
    if pat:
        me = {os.getpid(), os.getppid()}
        for p in psutil.process_iter(["pid", "cmdline"]):
            try:
                if p.pid not in me and re.search(pat, " ".join(p.info["cmdline"] or [])) and "run_vd.py" not in " ".join(p.info["cmdline"] or []):
                    p.kill()
            except psutil.Error:
                pass
    time.sleep(0.5)


def wait_win(n, secs=15):
    t = time.perf_counter()
    while time.perf_counter() - t < secs:
        w = main_window(n)
        if w:
            return w, (time.perf_counter() - t) * 1000
        time.sleep(0.02)
    return None, None


def env_stage():
    lines = []
    for c in (["lsb_release", "-ds"], ["uname", "-r"], ["sh", "-c", "grep -m1 'model name' /proc/cpuinfo"], ["sh", "-c", "free -h | sed -n 2p"],
              ["sh", "-c", "[ -f /.dockerenv ] && echo in-a-container || echo not-in-a-container"], ["sh", "-c", "echo session=$XDG_SESSION_TYPE"],
              ["Xvfb", "-version"], ["openbox", "--version"], ["xdotool", "version"], ["gnome-shell", "--version"], ["gnome-calculator", "--version"], ["gnome-text-editor", "--version"],
              [SOFFICE, "--version"], [FF, "--version"], [CHROME, "--version"], ["sh", "-c", f"{CODE} --version --no-sandbox | head -1"], ["kcalc", "--version"], ["gnome-control-center", "--version"]):
        try:
            r = subprocess.run(c, capture_output=True, text=True, timeout=25, env={**os.environ, "DISPLAY": ""})
            lines.append((c[0] if c[0] != "sh" else c[2]) + " => " + (r.stdout + r.stderr).strip().splitlines()[0][:150])
        except Exception as e:  # noqa: BLE001
            lines.append(f"{c[0]} => {e}")
    open(f"{OUT}/machine.txt", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


def displayfd():
    for extra, label, k in ((["+extension", "COMPOSITE"], "composite-on", 21), (["-extension", "Composite"], "composite-off", 6)):
        for i in range(k):
            r, w = os.pipe()
            os.set_inheritable(w, True)
            # CLOCK START: spawn. CLOCK STOP: the display number arrives on the -displayfd pipe.
            t = time.perf_counter()
            p = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x800x24", "-dpi", "96", "-nolisten", "tcp", *extra], pass_fds=(w,), stderr=subprocess.DEVNULL)
            os.close(w)
            num = b""
            if select.select([r], [], [], 5)[0]:
                num = os.read(r, 16)
            ms = (time.perf_counter() - t) * 1000
            os.close(r)
            d = num.decode().strip()
            has = None
            if d:
                info = subprocess.run(["xdpyinfo", "-display", f":{d}"], capture_output=True, text=True, timeout=10).stdout
                has = "Composite" in info
                f = f"{OUT}/root-{label}.png"
                if i == 1:
                    subprocess.run(["import", "-display", f":{d}", "-window", "root", f], check=False, timeout=15)
            res = sigma_test(f) if d and i == 1 and os.path.exists(f) else None
            rec(label=label, i=i, cold=i == 0, ms=round(ms, 2), started=bool(num), composite_present=has, root_picture=res)
            p.terminate()
            p.wait()


class WaylandStandin:
    """Weston, headless, with the default socket name, in place of "the user's Wayland session".
    A real GNOME Shell needs logind, which a container has not got. Weston has no window list, so
    a leak here means: a client of the app stayed connected to the compositor's socket."""

    def __init__(self):
        self.d = f"{BARE_BASE}/wl"
        shutil.rmtree(self.d, ignore_errors=True)
        os.makedirs(f"{self.d}/run", mode=0o700)
        os.makedirs(f"{self.d}/home")
        e = {"PATH": os.environ["PATH"], "USER": os.environ.get("USER", "rudra"), "LANG": "en_US.UTF-8", "HOME": f"{self.d}/home", "XDG_RUNTIME_DIR": f"{self.d}/run"}
        self.bus = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"], stdout=subprocess.PIPE, env=e, text=True)
        e["DBUS_SESSION_BUS_ADDRESS"] = self.bus.stdout.readline().strip()
        self.p = subprocess.Popen(["weston", "--backend=headless", "--socket=wayland-0", "--idle-time=0"], env=e, stdout=subprocess.DEVNULL, stderr=open(f"{self.d}/weston.log", "w"))
        for _ in range(100):
            if os.path.exists(f"{self.d}/run/wayland-0"):
                break
            time.sleep(0.1)
        self.ok = os.path.exists(f"{self.d}/run/wayland-0")
        self.env = {**e, "WAYLAND_DISPLAY": "wayland-0", "XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "GNOME"}

    def clients(self):
        """Sockets bound to the compositor's path, minus the listener: its connected clients."""
        path = f"{self.d}/run/wayland-0"
        with open("/proc/net/unix") as f:
            return sum(1 for ln in f if ln.rstrip().endswith(path)) - 1

    def stop(self):
        self.p.terminate()
        self.bus.terminate()


class X11Standin:
    """A second Xvfb + openbox with its own bus, standing in for "the user's X11 session"."""

    def __init__(self, n=89):
        self.n = n
        start_x(n)
        self.env = {**env_x(n), "XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "XDG_SESSION_TYPE": "x11"}

    def stop(self):
        stop_x(self.n)


def ways_env(session, way, n, st):
    """From the stand-in session's whole environment, as a daemon started there would inherit it."""
    if session == "wayland":
        e = {**st.env, "DISPLAY": f":{n}"}
    else:
        e = {**st.env, "DISPLAY": f":{n}"}
    if way == "A":
        return e
    e.pop("WAYLAND_DISPLAY", None)
    if way == "B":
        return e
    e = {**e, **TABLE}
    if way == "T":
        e["XDG_SESSION_TYPE"] = "x11"
    return e


def ways():
    """Task 3. Stand-ins, not login sessions. C = the spec's table; T = C + XDG_SESSION_TYPE=x11."""
    n = 81
    start_x(n)
    target = n
    for session in ("wayland", "x11"):
        if session == "wayland":
            st = WaylandStandin()
            rec(kind="standin", session=session, ok=st.ok)
            if not st.ok:
                continue
        else:
            st = X11Standin()
        for app in apps(ALL):
            for way in ("A", "B", "C", "T") if session == "wayland" else ("A", "B", "C"):
                for i in range(3):
                    e = ways_env(session, way, target, st)
                    e["HOME"] = fresh_home(target, app) if way != "Z" else e["HOME"]
                    before = st.clients() if session == "wayland" else [w["id"] for w in client_windows(st.n)]
                    log = open(f"{OUT}/ways-{session}-{way}.log", "a")
                    t = time.perf_counter()
                    p = spawn(cmd_for(app, e["HOME"]), e, log)
                    w, leaked = None, []
                    while time.perf_counter() - t < 15:
                        w = main_window(target)
                        if session == "wayland":
                            leaked = [1] * max(0, st.clients() - before)
                        else:
                            leaked = [x["id"] for x in client_windows(st.n) if x["id"] not in before]
                        if w or leaked or (p.poll() is not None and time.perf_counter() - t > 8):
                            break
                        time.sleep(0.1)
                    ms = (time.perf_counter() - t) * 1000
                    time.sleep(2.5)  # a client that only probes the socket has gone by now
                    if session == "wayland":
                        leak_n = max(0, st.clients() - before)
                    else:
                        leak_n = len([x for x in client_windows(st.n) if x["id"] not in before])
                    rec(session=session, app=app, way=way, i=i, on_xvfb=bool(main_window(target)), leaked=leak_n, ms=round(ms), launcher_exit=p.poll())
                    killall(p, PAT[app] if app != "vscode" else "/usr/share/code")
                    time.sleep(0.3)
        st.stop()
    stop_x(n)


PRESS = {"editor": ("Main Menu", "toggle button"), "lo-calc": ("File", "menu"), "firefox": (None, None), "chrome": ("New Tab", None), "vscode": ("File", "menu"), "calculator": ("7", "button"), "kcalc": ("7", None)}


def a11y():
    """Task 4: read and press, with openbox and without. n=3 per app and condition."""
    for wm in (True, False):
        n = 82 if wm else 83
        start_x(n)
        if not wm:
            kill_x(n, "openbox", "-KILL")
            time.sleep(0.5)
        env = {**env_x(n), **TABLE, "XDG_SESSION_TYPE": "x11"}
        for app in apps(ALL):
            for i in range(3):
                home = fresh_home(n, app)
                e = {**env, "HOME": home}
                # the accessibility bus is found through the display's session bus
                log = open(f"{OUT}/a11y.log", "a")
                p = spawn(cmd_for(app, home), e, log)
                w, ms = wait_win(n, 25)
                time.sleep(5)
                w = main_window(n) or w
                res = dict(app=app, wm=wm, i=i, window=bool(w), window_ms=round(ms) if ms else None)
                if w:
                    pid = w["pid"] or (p.pid if app != "vscode" else 0)
                    listing = ax(n, "apps")
                    res["in_registry"] = any(a.get("pid") == pid for a in listing) if isinstance(listing, list) else False
                    res["registry_names"] = sorted({a.get("name", "") for a in listing}) if isinstance(listing, list) else listing
                    d = ax(n, "dump", pid)
                    res["nodes"], res["read_ms"] = d.get("nodes"), d.get("ms")
                    name, role = PRESS.get(app, (None, None))
                    if name:
                        args = [pid, name] + ([role] if role else [])
                        pr = ax(n, "press", *args)
                        res["press"] = {k: pr.get(k) for k in ("ok", "why", "role")}
                        time.sleep(1.2)
                        d2 = ax(n, "dump", pid)
                        res["nodes_after"] = d2.get("nodes")
                    if i == 0:
                        c = capture(n, w["id"], f"{OUT}/a11y-{app}-{'wm' if wm else 'nowm'}.png")
                        res["pic_ok"] = c.get("ok")
                rec(**res)
                killall(p, PAT[app] if app != "vscode" else "/usr/share/code")
        stop_x(n)


def input_stage():
    """Task 5: xdotool into Calculator with and without openbox, then Save As stacking."""
    for wm in (True, False):
        n = 84 if wm else 85
        start_x(n)
        if not wm:
            kill_x(n, "openbox", "-KILL")
            time.sleep(0.5)
        env = {**env_x(n), **TABLE, "XDG_SESSION_TYPE": "x11"}
        home = fresh_home(n, "calculator")
        p = spawn(cmd_for("calculator", home), {**env, "HOME": home}, open(f"{OUT}/input.log", "a"))
        w, _ = wait_win(n, 20)
        time.sleep(3)
        w = main_window(n) or w
        hits = 0
        for i in range(10):
            if wm:
                x(n, "xdotool", "windowactivate", "--sync", w["id"])
            else:
                x(n, "xdotool", "mousemove", "--window", w["id"], "150", "200")
            x(n, "xdotool", "key", "Escape")
            time.sleep(0.2)
            x(n, "xdotool", "type", "--delay", "40", "12+3=")
            time.sleep(1.2)
            t = ax(n, "text", w["pid"])
            hits += isinstance(t, list) and any(a.get("text", "").strip() == "15" for a in t)
        c = capture(n, w["id"], f"{OUT}/input-calc-{'wm' if wm else 'nowm'}.png")
        rec(kind="calc-12+3", wm=wm, ok=hits, n=10, pic=c.get("ok"))
        killall(p, "gnome-calculator")
        # Save As: is the dialog above its parent?
        for i in range(3):
            home = fresh_home(n, "editor")
            p = spawn(cmd_for("editor", home), {**env, "HOME": home}, open(f"{OUT}/input.log", "a"))
            w0, _ = wait_win(n, 20)
            time.sleep(3)
            w0 = main_window(n) or w0
            if wm:
                x(n, "xdotool", "windowactivate", "--sync", w0["id"])
            else:
                x(n, "xdotool", "mousemove", "--window", w0["id"], "200", "200", "click", "1")
            time.sleep(0.3)
            x(n, "xdotool", "key", "ctrl+shift+s")
            time.sleep(2.5)
            tree = x(n, "xwininfo", "-root", "-tree").stdout
            tops = re.findall(r"^\s+(0x[0-9a-f]+) \"([^\"]*)\"", tree, re.M)
            names = [nm for _, nm in tops]
            dialog_seen = any(re.search("save|open", nm, re.I) for nm in names)
            first_named = next((nm for nm in names if nm and nm != "Has no name"), None)
            f = f"{OUT}/input-saveas-{'wm' if wm else 'nowm'}-{i}.png"
            x(n, "import", "-window", "root", f)
            trans = None
            for wid, nm in tops:
                if re.search("save|open", nm, re.I):
                    trans = x(n, "xprop", "-id", wid, "WM_TRANSIENT_FOR").stdout.strip()[:80]
                    break
            rec(kind="saveas", wm=wm, i=i, dialog_seen=dialog_seen, topmost_named=first_named, names=names[:8], transient=trans, root_sigma=sigma_test(f) if os.path.exists(f) else None)
            killall(p, "gnome-text-editor")
        stop_x(n)


def same_pixels(a, b, box=None):
    A, B = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if A.size != B.size:
        return None
    if box:
        A, B = A.crop(box), B.crop(box)
    pa, pb = A.tobytes(), B.tobytes()
    same = sum(1 for i in range(0, len(pa), 3) if pa[i:i + 3] == pb[i:i + 3])
    return round(same / (len(pa) / 3), 4)


def pixels():
    """Task 6: half-cover one editor with another, read it with plain XGetImage (xwd) and with
    Composite redirection held open. Then the same with Composite off."""
    for label, ext in (("composite-on", "+extension Composite"), ("composite-off", "-extension Composite")):
        n = 86 if label == "composite-on" else 87
        xvfb = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", "1280x800x24", "-dpi", "96", *ext.split(), "-nolisten", "tcp", "-noreset"], stderr=subprocess.DEVNULL)
        time.sleep(1)
        home = f"{BARE_BASE}/h-px{n}"
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home)
        env = {"PATH": os.environ["PATH"], "HOME": home, "DISPLAY": f":{n}", "USER": os.environ.get("USER", "rudra"), "XDG_RUNTIME_DIR": home, "GDK_BACKEND": "x11", "LANG": "en_US.UTF-8", "XDG_SESSION_TYPE": "x11"}
        bus = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"], stdout=subprocess.PIPE, env=env, text=True)
        env["DBUS_SESSION_BUS_ADDRESS"] = bus.stdout.readline().strip()
        wm = spawn(["openbox"], env, subprocess.DEVNULL)
        time.sleep(0.8)
        keeper = None
        if label == "composite-on":
            keeper = spawn([PY, f"{HERE}/keeper.py", "sub"], env, subprocess.DEVNULL)
            time.sleep(0.5)
        run = lambda *c, **k: subprocess.run(list(map(str, c)), env=env, capture_output=True, text=True, timeout=25, **k)
        for rep in range(3):
            # two editors, a window title we can search for
            a_path, b_path = f"{home}/lower-{rep}.txt", f"{home}/upper-{rep}.txt"
            open(a_path, "w").write("BANANA\n")
            open(b_path, "w").write("COVER WINDOW\n")
            pa = spawn(["gnome-text-editor", "--standalone", a_path], env, subprocess.DEVNULL)
            time.sleep(3)
            lower = run("xdotool", "search", "--onlyvisible", "--name", f"lower-{rep}").stdout.split()
            lid = lower[-1] if lower else None
            res = dict(label=label, rep=rep, lower_found=bool(lid))
            if lid:
                run("xdotool", "windowsize", "--sync", lid, 600, 400)
                run("xdotool", "windowmove", "--sync", lid, 100, 100)
                time.sleep(0.8)
                ref = f"{OUT}/px-{label}-{rep}-uncovered-xwd.png"
                run("sh", "-c", f"xwd -silent -id {lid} | convert xwd:- png:{ref}")
                pb = spawn(["gnome-text-editor", "--standalone", b_path], env, subprocess.DEVNULL)
                time.sleep(3)
                up = run("xdotool", "search", "--onlyvisible", "--name", f"upper-{rep}").stdout.split()
                uid = up[-1] if up else None
                if uid:
                    run("xdotool", "windowsize", "--sync", uid, 600, 400)
                    run("xdotool", "windowmove", "--sync", uid, 400, 200)  # covers the lower one's right and bottom
                    run("xdotool", "windowactivate", "--sync", uid)
                    time.sleep(0.8)
                    f = f"{OUT}/px-{label}-{rep}-covered-xwd.png"
                    run("sh", "-c", f"xwd -silent -id {lid} | convert xwd:- png:{f}")
                    res["xwd_ok"] = os.path.exists(f)
                    if os.path.exists(f) and os.path.exists(ref):
                        res["xwd_all_vs_uncovered"] = same_pixels(f, ref)
                        res["xwd_covered_part_vs_uncovered"] = same_pixels(f, ref, (320, 120, 600, 400))
                        res["xwd_clear_part_vs_uncovered"] = same_pixels(f, ref, (0, 40, 280, 90))
                    g = f"{OUT}/px-{label}-{rep}-covered-composite.png"
                    c = subprocess.run([CAP, "shot", "--win", lid, "--method", "composite", "--out", g], env=env, capture_output=True, text=True, timeout=15)
                    res["composite_tool"] = (c.stdout + c.stderr).strip().splitlines()[-1][:200] if (c.stdout + c.stderr).strip() else ""
                    if os.path.exists(g) and os.path.exists(ref):
                        res["composite_all_vs_uncovered"] = same_pixels(g, ref)
                        res["composite_covered_part_vs_uncovered"] = same_pixels(g, ref, (320, 120, 600, 400))
                kill_tree(pb)
            kill_tree(pa)
            subprocess.run(["pkill", "-KILL", "-f", "gnome-text-editor"], check=False)
            time.sleep(0.8)
            rec(**res)
        for p in (keeper, wm):
            if p:
                kill_tree(p)
        bus.terminate()
        xvfb.terminate()
        xvfb.wait()


GEO = [(640, 480), (800, 600), (1024, 768), (1280, 720), (1280, 800), (1920, 1080), (3840, 2160)]
GEO_APPS = {"lo-calc": 12, "settings": 12, "editor": 6, "vscode": 12}


def state_counts(n, pid):
    """Every node's role and whether it is on screen; only structure, nothing typed."""
    js = """
import gi, json, sys
gi.require_version('Atspi','2.0')
from gi.repository import Atspi
Atspi.init()
pid=int(sys.argv[1]); d=Atspi.get_desktop(0); app=None
for i in range(d.get_child_count()):
    a=d.get_child_at_index(i)
    try:
        if a and a.get_process_id()==pid: app=a; break
    except Exception: pass
stats=dict(nodes=0,showing=0,bar_items=0,bar_showing=0,menu_top=0,more=0,bounds=[]); names=[]
def rec(x,depth,inbar):
    stats['nodes']+=1
    if stats['nodes']>25000: return
    try: role=x.get_role_name()
    except Exception: role=''
    try: st=x.get_state_set(); sh=st.contains(Atspi.StateType.SHOWING)
    except Exception: sh=False
    if sh: stats['showing']+=1
    name=''
    try: name=x.get_name() or ''
    except Exception: pass
    if inbar:
        stats['bar_items']+=1
        if sh: stats['bar_showing']+=1
        names.append((name[:40],role,bool(sh)))
    low=name.lower()
    if 'more' in low and role in ('push button','toggle button','menu item','button','menu'): stats['more']+=1
    try: n=x.get_child_count()
    except Exception: return
    if n>1000: return
    for i in range(n):
        try: c=x.get_child_at_index(i)
        except Exception: continue
        if c is not None: rec(c,depth+1,inbar or role in ('tool bar','toolbar'))
if app:
    rec(app,0,False)
    stats['sig']=sorted({f"{a}|{b}|{'S' if c else '-'}" for a,b,c in names})[:400]
print(json.dumps(stats))
"""
    pyf = f"{OUT}/_geo.py"
    open(pyf, "w").write(js)
    r = x(n, PY, pyf, str(pid), timeout=120)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {"error": (r.stderr or "")[-300:]}


def geometry():
    """Task 7. Each app maximised at each size. Two runs each."""
    for w_, h_ in GEO:
        n = 88
        start_x(n, size=f"{w_}x{h_}")
        env = {**env_x(n), **TABLE, "XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "GNOME"}
        for app, settle in GEO_APPS.items():
            if PICK and app not in PICK:
                continue
            for rep in range(2):
                home = fresh_home(n, app)
                e = {**env, "HOME": home}
                p = spawn(cmd_for(app, home), e, open(f"{OUT}/geometry.log", "a"))
                win, _ = wait_win(n, 40)
                time.sleep(settle)
                win = main_window(n) or win
                res = dict(app=app, size=f"{w_}x{h_}", rep=rep, window=bool(win))
                if win:
                    x(n, "wmctrl", "-i", "-r", hex(win["id"]), "-b", "add,maximized_vert,maximized_horz")
                    time.sleep(2.5)
                    win = main_window(n) or win
                    res["win_w"], res["win_h"] = win["w"], win["h"]
                    res["clipped"] = win["w"] > w_ or win["h"] > h_
                    s = state_counts(n, win["pid"] or p.pid)
                    res.update(s)
                    if rep == 0:
                        f = f"{OUT}/geo-{app}-{w_}x{h_}.png"
                        x(n, "import", "-window", "root", f)
                        res["picture_sigma"] = sigma_test(f)["sigma"] if os.path.exists(f) else None
                rec(**res)
                killall(p, PAT[app] if app != "vscode" else "/usr/share/code")
        stop_x(n)


{"env": env_stage, "displayfd": displayfd, "ways": ways, "a11y": a11y, "input": input_stage, "pixels": pixels, "geometry": geometry}[STAGE]()
