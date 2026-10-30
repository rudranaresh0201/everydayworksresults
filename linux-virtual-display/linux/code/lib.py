"""Shared helpers for the Linux round of windows-hidden-desktop."""
import json, os, signal, statistics, subprocess, sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import X, display as xdisplay, Xatom
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
XS, USHELL, CAP, AX = (f"{HERE}/xs", f"{HERE}/ushell", f"{HERE}/bin/capture", f"{HERE}/ax.py")
APPS = "/var/tmp/xp-apps"
PY = "/usr/bin/python3"
FORM = f"file://{HERE}/pages/form.html"
WATCH = f"file://{HERE}/pages/stopwatch.html"
TABLE = {"GDK_BACKEND": "x11", "QT_QPA_PLATFORM": "xcb", "ELECTRON_OZONE_PLATFORM_HINT": "x11",
         "MOZ_ENABLE_WAYLAND": "0", "SDL_VIDEODRIVER": "x11"}  # the spec's table, minus the bus/home rows

def envfile(path):
    return dict(l.rstrip("\n").split("=", 1) for l in open(path) if "=" in l)
def env_x(n): return envfile(f"/var/tmp/xs-{n}/env")
def env_u():  return envfile("/var/tmp/whd-ushell/env")

def way_env(way, n):
    """A/B/C inherit the stand-in desktop's whole environment; D is the private session."""
    if way == "D": return {**env_x(n), **TABLE}
    e = {**env_u(), "DISPLAY": f":{n}"}
    if way == "A": return e
    e.pop("WAYLAND_DISPLAY")
    if way == "B": return e
    return {**e, **TABLE}

def app_cmd(app, home, url=None):
    return {
      "editor": ["gnome-text-editor"],
      "calculator": ["gnome-calculator"],
      "lo-calc": ["/opt/libreoffice26.8/program/soffice", "--calc", "--norestore", "--nologo", "--nolockcheck", f"-env:UserInstallation=file://{home}/lo"],
      "chrome": [f"{APPS}/chrome/opt/google/chrome/chrome", "--no-sandbox", "--test-type", f"--user-data-dir={home}/chrome", "--no-first-run",
                 "--no-default-browser-check", "--password-store=basic", "--force-renderer-accessibility", url or FORM],
      "vscode": [f"{APPS}/code/VSCode-linux-x64/code", "--no-sandbox", f"--user-data-dir={home}/vscode", f"--extensions-dir={home}/vsx",
                 "--password-store=basic", "--disable-workspace-trust", "--skip-welcome", "--force-renderer-accessibility", "--wait", "--new-window", f"{home}/note.txt"],
      "nautilus": ["nautilus", "--new-window", home],
      "xterm": ["xterm", "-e", f"cat > {home}/xterm-in.txt"],
      "qt": [PY, f"{HERE}/qtapp.py"],
      "settings": ["gnome-control-center"],
      "firefox": ["firefox", "--no-remote", "--profile", f"{home}/ff"],
    }[app]

APPS_ALL = ["editor", "calculator", "lo-calc", "chrome", "vscode", "nautilus", "xterm"]

def start_x(n, a11y="a11y-on", size="1920x1080"):
    subprocess.run([XS, "start", str(n), a11y], env={**os.environ, "XS_SIZE": size}, check=True, stdout=subprocess.DEVNULL)
def start_bare_size(n, size):
    e = {"PATH": os.environ["PATH"], "HOME": f"/var/tmp/lvd-run/h{n}", "DISPLAY": f":{n}"}; os.makedirs(e["HOME"], exist_ok=True)
    x = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", f"{size}x24", "-dpi", "96", "+extension", "Composite", "-nolisten", "tcp", "-noreset"], stderr=subprocess.DEVNULL)
    time.sleep(1); o = subprocess.Popen(["openbox"], env=e, stderr=subprocess.DEVNULL); time.sleep(1)
    return x, o
def start_bare(n):
    """An Xvfb + openbox with no session of its own: nothing publishes AT_SPI_BUS on this display."""
    e = {"PATH": os.environ["PATH"], "HOME": f"/var/tmp/lvd-run/h{n}", "DISPLAY": f":{n}"}; os.makedirs(e["HOME"], exist_ok=True)
    x = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", "1920x1080x24", "-dpi", "96", "+extension", "Composite", "-nolisten", "tcp", "-noreset"], stderr=subprocess.DEVNULL)
    time.sleep(1); o = subprocess.Popen(["openbox"], env=e, stderr=subprocess.DEVNULL); time.sleep(1)
    return x, o
def stop_x(n): subprocess.run([XS, "stop", str(n)], check=False, stderr=subprocess.DEVNULL)
def kill_x(n, pat, sig="-TERM"):
    subprocess.run([XS, "kill", str(n), pat, sig], check=False, stderr=subprocess.DEVNULL)

def client_windows(n):
    """Top-level windows of display :n. With a WM: _NET_CLIENT_LIST. Without: mapped children of root having a title."""
    d = xdisplay.Display(f":{n}")
    try:
        root = d.screen().root
        p = root.get_full_property(d.intern_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
        wins = [d.create_resource_object("window", w) for w in p.value] if p else []
        if not wins:
            for w in root.query_tree().children:
                try:
                    if w.get_attributes().map_state == X.IsViewable and w.get_full_property(d.intern_atom("WM_CLASS"), X.AnyPropertyType):
                        wins.append(w)
                except Exception: pass
        out = []
        for w in wins:
            try:
                nm = w.get_full_property(d.intern_atom("_NET_WM_NAME"), 0)
                pd = w.get_full_property(d.intern_atom("_NET_WM_PID"), Xatom.CARDINAL)
                g = w.get_geometry()
                out.append({"id": w.id, "title": nm.value.decode("utf8", "replace") if nm else "", "pid": pd.value[0] if pd else 0, "w": g.width, "h": g.height})
            except Exception: pass
        return out
    finally: d.close()

def main_window(n):
    ws = [w for w in client_windows(n) if w["w"] > 50 and w["h"] > 50]
    return max(ws, key=lambda w: w["w"] * w["h"]) if ws else None

def u_windows():
    r = subprocess.run([USHELL, "run", "gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell/Introspect",
                        "--method", "org.gnome.Shell.Introspect.GetWindows"], capture_output=True, text=True, timeout=15)
    import re
    return re.findall(r"'title': <'([^']*)'>", r.stdout) if r.returncode == 0 else ["<error>"]

def u_names():
    r = subprocess.run([USHELL, "run", "gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
                        "--method", "org.freedesktop.DBus.ListNames"], capture_output=True, text=True, timeout=15)
    import re
    return set(n for n in re.findall(r"'([^']+)'", r.stdout) if not n.startswith(":"))

def ax(n, *args, timeout=40):
    """Run the AT-SPI helper on the bus of display n ("U" = the stand-in desktop's bus)."""
    pre = [USHELL, "run"] if n == "U" else [XS, "run", str(n)]
    try:
        r = subprocess.run(pre + [PY, AX, *map(str, args)], capture_output=True, text=True, timeout=timeout)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {"error": r.stderr[-300:]}
    except subprocess.TimeoutExpired: return {"error": "timeout"}

def x(n, *cmd, timeout=30, **kw):
    return subprocess.run([XS, "run", str(n), *map(str, cmd)], capture_output=True, text=True, timeout=timeout, **kw)

def sigma_test(path):
    """The spec's degenerate test ("Artifact verification"): 64x64 grayscale, σ, modal share."""
    im = Image.open(path).convert("L").resize((64, 64), Image.BILINEAR)
    px = list(im.getdata()); sd = statistics.pstdev(px)
    mode = max(set(px), key=px.count); share = sum(abs(p - mode) <= 1 for p in px) / len(px)
    verdict = "degenerate" if sd < 0.5 or share >= 0.999 else ("suspicious" if sd < 2.0 else "pass")
    return {"sigma": round(sd, 2), "modal_share": round(share, 4), "verdict": verdict}

def capture(n, win, out, method="composite"):
    r = subprocess.run([XS, "run", str(n), CAP, "shot", "--win", str(win), "--method", method, "--out", out], capture_output=True, text=True, timeout=15)
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: return {"ok": False, "err": r.stderr[-200:]}

def spawn(cmd, env, log):
    return subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)

def kill_tree(pop):
    try: os.killpg(pop.pid, signal.SIGKILL)
    except Exception: pass

def pct(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]
def summary(v):
    return {"n": len(v), "median": round(statistics.median(v), 1), "p10": round(pct(v, 10), 1), "p90": round(pct(v, 90), 1), "min": round(min(v), 1), "max": round(max(v), 1)}
