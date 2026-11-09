#!/usr/bin/python3
"""Unattended Linux round of files-and-clipboard-side-effects, on private Xvfb displays only.

For each producing action: one app alone on a fresh private display (code/xs), the file watcher
(fswatch files) on that display's Desktop, Documents, Downloads and Pictures/Screenshots, and the
clipboard watcher (fswatch clip) on that display. The "click" is a key or click injected with
xdotool (XTest) INTO THE PRIVATE DISPLAY ONLY.

CLOCK: t_act = time.monotonic() taken immediately before the xdotool call that delivers the
producing key, t_act_end immediately after it returns (CLOCK_MONOTONIC, the watcher's clock too).
Delay = watcher event t - t_act. (t_act_end - t_act) is reported as the injection uncertainty.

  run_fcs.py [ACTION ...]     default: all
Output: /var/tmp/fcs-run/out/<action>.jsonl  (one line per repetition: t_act, events, clip events)"""
import json, os, signal, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
XS = f"{HERE}/xs"; OUT = "/var/tmp/fcs-run/out"; APPS = "/var/tmp/xp-apps"
WATCH = os.environ.get("FCS_WATCH", "/var/tmp/fcs-target/release/fswatch")
N = int(os.environ.get("FCS_N", "10")); DISP = 52
H = f"/var/tmp/xs-{DISP}/home"
DIRS = [f"{H}/Desktop", f"{H}/Documents", f"{H}/Downloads", f"{H}/Pictures/Screenshots"]

def xs(*a, **k): return subprocess.run([XS, *map(str, a)], capture_output=True, text=True, **k)
def spawn(cmd, name, env=()):
    return subprocess.Popen([XS, "run", str(DISP), "env", *env, *cmd], stdout=open(f"{OUT}/{name}.out", "a"), stderr=subprocess.STDOUT)
def xdo(*a):
    """Inject into the private display. Returns (t_before, t_after) on CLOCK_MONOTONIC."""
    t0 = time.monotonic()
    subprocess.run([XS, "run", str(DISP), "xdotool", *map(str, a)], capture_output=True)
    return t0, time.monotonic()
def shot(name):
    xs("run", DISP, "ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", f":{DISP}",
       "-frames:v", "1", "-vf", "scale=960:540", f"{OUT}/shots/{name}.png")

class Tail:
    """Read a watcher's JSON lines on a thread; take() returns lines since the last take()."""
    def __init__(self, cmd):
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines, self.lock, self.ready = [], threading.Lock(), threading.Event()
        threading.Thread(target=self.run, daemon=True).start()
        self.ready.wait(10)
    def run(self):
        for l in self.p.stdout:
            try: d = json.loads(l)
            except Exception: continue
            if d.get("ready"): self.ready.set(); continue
            with self.lock: self.lines.append(d)
    def take(self):
        with self.lock: x, self.lines = self.lines, []
        return x
    def stop(self): self.p.terminate()

def setup():
    xs("stop", DISP); print(xs("start", DISP).stdout.strip(), flush=True)
    for d in DIRS: os.makedirs(d, exist_ok=True)
    os.makedirs(f"{H}/.config", exist_ok=True)
    open(f"{H}/.config/user-dirs.dirs", "w").write('XDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOCUMENTS_DIR="$HOME/Documents"\n'
        'XDG_DOWNLOAD_DIR="$HOME/Downloads"\nXDG_PICTURES_DIR="$HOME/Pictures"\n')
    fw = Tail([WATCH, "files", *DIRS])
    cw = Tail([XS, "run", str(DISP), WATCH, "clip"])
    return fw, cw
def settle(fw, cw, quiet=2.0, cap=15):
    """Wait until no file event for QUIET s (cap CAP s); return all events since the last take."""
    ev, clip = [], []; t = time.monotonic(); last = t
    while time.monotonic() - t < cap:
        new = fw.take(); c = cw.take(); ev += new; clip += c
        if new or c: last = time.monotonic()
        if time.monotonic() - last > quiet: break
        time.sleep(0.1)
    return ev, clip
def record(action, i, t, ev, clip, extra=None):
    d = {"action": action, "rep": i, "warmup": i == 0, "t_act": t[0], "t_act_end": t[1], "inject_ms": round((t[1] - t[0]) * 1000, 1),
         "events": ev, "clip": clip, **(extra or {})}
    with open(f"{OUT}/{action}.jsonl", "a") as f: f.write(json.dumps(d) + "\n")
    first = min((e["t"] for e in ev), default=None); lastt = max((e["t"] for e in ev), default=None)
    c = min((e["t"] for e in clip if e.get("selection") == "CLIPBOARD"), default=None)
    fmt = lambda x: f"{(x - t[0]) * 1000:.0f}ms" if x else "-"
    print(f"  {action} #{i}: {len(ev)} file events first={fmt(first)} last={fmt(lastt)} clip={fmt(c)}", flush=True)

def wait_window(name, timeout=40):
    t = time.time()
    while time.time() - t < timeout:
        r = xs("run", DISP, "xdotool", "search", "--onlyvisible", "--name", name)
        if r.stdout.strip(): return r.stdout.split()[0]
        time.sleep(0.5)
def focus(win): xs("run", DISP, "xdotool", "windowactivate", "--sync", win); time.sleep(0.3)

# ------------------------------------------------------------------------------- editor (GTK 4 + portal file chooser)
def a_editor():
    fw, cw = setup()
    open(f"{H}/Documents/existing.txt", "w").write("start\n")
    spawn(["gnome-text-editor", "--new-window"], "editor")
    w = wait_window("Text Editor"); time.sleep(3); settle(fw, cw)
    for i in range(N + 1):
        # save NEW: new document, type, Save As, full path in the name field, Return = the producing key
        focus(w); xdo("key", "ctrl+n"); time.sleep(1.5); xdo("type", "--delay", "20", f"new document {i}"); time.sleep(0.5)
        xdo("key", "ctrl+shift+s")
        dlg = wait_window("Save", 15); time.sleep(1.5)
        if i == 0: shot("editor-saveas-dialog")
        xdo("key", "ctrl+a"); xdo("type", "--delay", "10", f"{H}/Documents/new-{i}.txt"); time.sleep(0.6)
        fw.take(); cw.take()
        t = xdo("key", "Return")
        ev, clip = settle(fw, cw); record("editor-save-new", i, t, ev, clip, {"dialog_seen": bool(dlg)})
        if i == 0: shot("editor-after-save")
    # save EXISTING: open existing.txt once, then change + Ctrl+S
    spawn(["gnome-text-editor", f"{H}/Documents/existing.txt"], "editor2")
    w2 = wait_window("existing.txt", 20); time.sleep(2); settle(fw, cw)
    for i in range(N + 1):
        focus(w2); xdo("key", "ctrl+End"); xdo("type", "--delay", "20", f" edit{i}"); time.sleep(0.6)
        fw.take(); cw.take()
        t = xdo("key", "ctrl+s")
        ev, clip = settle(fw, cw); record("editor-save-existing", i, t, ev, clip)
    # PRINT TO FILE is deliberately NOT run: the print dialog on the private display lists the machine's
    # real printer even with CUPS_SERVER pointed nowhere, so an unattended run could print on paper.
    fw.stop(); cw.stop()

# ------------------------------------------------------------------------------- LibreOffice Calc
def a_lo():
    fw, cw = setup()
    spawn(["/opt/libreoffice26.8/program/soffice", "--calc", "--norestore", "--nologo", "--nolockcheck", f"-env:UserInstallation=file://{H}/lo"], "lo")
    w = wait_window("LibreOffice Calc", 60); time.sleep(6); settle(fw, cw, cap=20)
    focus(w); xdo("type", "--delay", "30", "42"); xdo("key", "Return"); xdo("key", "Up"); time.sleep(0.5)
    for i in range(N + 1):
        # SAVE AS .xlsx: Ctrl+Shift+S, the full name with .xlsx typed into the Name field, Return; LibreOffice then
        # asks "Use Excel 2010-365 Spreadsheet Format!" in an UNTITLED window, whose focus is on a checkbox, so that
        # button is pressed through AT-SPI (axpress.py). That press is the last thing the user does: t = its time.
        focus(w); xdo("key", "ctrl+shift+s"); d = wait_window("Save", 15); time.sleep(2)
        if i == 0: shot("lo-saveas-dialog")
        xdo("key", "ctrl+a"); xdo("type", "--delay", "10", f"{H}/Documents/calc-{i}.xlsx"); time.sleep(0.5)
        fw.take(); cw.take()
        t_name = xdo("key", "Return")
        k = ax("soffice", "Use Excel*")
        extra = {"t_name_return": t_name[0], "keep_format": k}
        t = (k[0]["t_press"], k[0]["t_press"]) if k and k[0].get("found") else t_name
        ev, clip = settle(fw, cw, quiet=3); record("lo-save-xlsx", i, t, ev, clip, extra)
        if i == 0: shot("lo-after-save")
    for i in range(N + 1):
        # EXPORT AS PDF: File > Export as PDF... (AT-SPI), Export in the options dialog (AT-SPI), then the file
        # dialog: full name typed, Return = the producing key.
        focus(w); m = ax("soffice", "File", "Export as PDF...", "Export")
        d = wait_window("Export", 10); time.sleep(2)
        if i == 0: shot("lo-pdf-filedialog")
        xdo("key", "ctrl+a"); xdo("type", "--delay", "10", f"{H}/Documents/export-{i}.pdf"); time.sleep(0.5)
        fw.take(); cw.take()
        t = xdo("key", "Return")
        ev, clip = settle(fw, cw, quiet=3); record("lo-export-pdf", i, t, ev, clip, {"menu": m})
    for i in range(N + 1):
        # COPY A CELL: A1 selected, Ctrl+C
        focus(w); xdo("key", "ctrl+Home"); time.sleep(0.4); fw.take(); cw.take()
        t = xdo("key", "ctrl+c")
        ev, clip = settle(fw, cw, quiet=1.5, cap=6); record("lo-copy-cell", i, t, ev, clip, {"app_pids": pids("soffice.bin")})
        xdo("key", "Escape"); time.sleep(0.5)
    fw.stop(); cw.stop()

def ax(app, *names):
    r = subprocess.run([XS, "run", str(DISP), sys.executable, f"{HERE}/axpress.py", app, *names], capture_output=True, text=True, timeout=60)
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: return [{"found": False, "err": r.stderr[-300:]}]
def pids(comm):
    return [int(p) for p in subprocess.run(["pgrep", "-x", comm], capture_output=True, text=True).stdout.split()]

# ------------------------------------------------------------------------------- Chrome: download + copy text
def a_chrome():
    fw, cw = setup()
    srv = subprocess.Popen([sys.executable, f"{HERE}/serve.py", "8765"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    spawn([f"{APPS}/chrome/opt/google/chrome/chrome", "--no-sandbox", "--test-type", f"--user-data-dir={H}/chrome", "--no-first-run",
           "--no-default-browser-check", "--password-store=basic", "http://127.0.0.1:8765/"], "chrome")
    w = wait_window("Google Chrome", 60); time.sleep(6); settle(fw, cw, cap=20)
    for i in range(N + 1):
        # DOWNLOAD: the file's address typed into the address bar; Return starts it (Content-Disposition: attachment).
        # (Tab to the page's link failed after the first download: the downloads bubble takes the focus.)
        focus(w); xdo("key", "Escape"); xdo("key", "ctrl+l"); time.sleep(0.3)
        xdo("type", "--delay", "5", f"127.0.0.1:8765/report.pdf?n={i}"); time.sleep(0.3)
        fw.take(); cw.take()
        t = xdo("key", "Return")
        ev, clip = settle(fw, cw, quiet=3); record("chrome-download", i, t, ev, clip)
        if i == 0: shot("chrome-after-download")
    for i in range(N + 1):
        # COPY TEXT: back on the page, select it all (Ctrl+A), Ctrl+C
        if i == 0: xdo("key", "ctrl+l"); xdo("type", "127.0.0.1:8765/"); xdo("key", "Return"); time.sleep(2)
        focus(w); xdo("key", "Escape"); xdo("key", "F6"); xdo("key", "F6"); xdo("key", "ctrl+a"); time.sleep(0.4); fw.take(); cw.take()
        t = xdo("key", "ctrl+c")
        ev, clip = settle(fw, cw, quiet=1.5, cap=6); record("chrome-copy-text", i, t, ev, clip, {"app_pids": pids("chrome")})
    srv.terminate(); fw.stop(); cw.stop()

# ------------------------------------------------------------------------------- terminal: Ptyxis (GTK 4) and xterm
def a_term():
    """xterm: select by dragging the mouse IN THE PRIVATE DISPLAY. Default xterm offers only PRIMARY;
    a second xterm with selectToClipboard also takes CLIPBOARD. (Ptyxis could not start a shell on the
    private session: its window reads "Terminal (Failed)", so it has nothing to copy.)"""
    fw, cw = setup()
    for label, extra in (("xterm-select", []), ("xterm-select-to-clipboard", ["-xrm", "XTerm*selectToClipboard: true"])):
        spawn(["xterm", *extra, "-geometry", "80x10+0+0", "-e", "sh", "-c", "echo copy me from xterm; exec sleep 100000"], label)
        time.sleep(3)
        w = (xs("run", DISP, "xdotool", "search", "--onlyvisible", "--class", "xterm").stdout.split() or [None])[0]
        for i in range(N + 1):
            xdo("windowactivate", "--sync", w, "mousemove", "--window", w, 5, 8); fw.take(); cw.take()
            t = xdo("mousedown", 1)
            xdo("mousemove", "--window", w, 60, 8, "mousemove", "--window", w, 160, 8, "mouseup", 1)
            ev, clip = settle(fw, cw, quiet=1.5, cap=6); record(label, i, t, ev, clip, {"app_pids": pids("xterm")})
            xdo("mousemove", "--window", w, 300, 100, "click", 1); time.sleep(0.5)
        xs("kill", DISP, "xterm"); time.sleep(1)
    fw.stop(); cw.stop()

# ------------------------------------------------------------------------------- idle noise on the private display
def a_idle():
    fw, cw = setup()
    t = (time.monotonic(), time.monotonic()); time.sleep(int(os.environ.get("FCS_IDLE_S", "600")))
    record("idle-private", 0, t, fw.take(), cw.take()); fw.stop(); cw.stop()

ACTIONS = {"editor": a_editor, "lo": a_lo, "chrome": a_chrome, "term": a_term, "idle": a_idle}
if __name__ == "__main__":
    os.makedirs(f"{OUT}/shots", exist_ok=True)
    for a in (sys.argv[1:] or ["editor", "lo", "chrome", "term"]):
        print(f"== {a}", flush=True)
        try: ACTIONS[a]()
        except Exception as e: print("  failed:", repr(e), flush=True)
        finally: xs("stop", DISP)
