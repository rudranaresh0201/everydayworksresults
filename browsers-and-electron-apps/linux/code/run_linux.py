"""browsers-and-electron-apps, Linux, unattended. Run in YOUR account, from this folder:

    python3 -I run_linux.py cold   OUTDIR      tasks 2-3: cold-start table (one run per cell)
    python3 -I run_linux.py switch OUTDIR      task 4: time to appear, 10 runs per working method
    python3 -I run_linux.py detail OUTDIR      tasks 5-6 + spec point 5 (content switched on)

Every run gets a FRESH private display (./xs): new Xvfb, new D-Bus session,
new AT-SPI bus, new HOME, new browser profile, no extensions. "Cold" therefore
really is cold: nothing has ever asked this browser a question.

Readers:
  dumper  our Rust tree dumper (atspi crate), a fresh process per read
  probe   pyatspi, the library the Accerciser inspector is built on (probe.py)

Timing: t = 0 is the moment the app's window is first mapped (xdotool sees it),
on time.monotonic. Read times are taken from that clock; each reader's own
walk time comes from its own monotonic clock.
"""
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
XS = os.path.join(HERE, "xs")
DUMPER = os.path.join(HERE, "dumper/target/release/dumper")
PAGES = os.path.join(HERE, "pages")
CAPTURE = "/home/rudra-naresh0201/projects/habit/wt-pow/experiments/photographing-one-window/code/capture/target/release/capture"
APPS = "/var/tmp/xp-apps"
DISPLAY_N = "31"
H = f"/var/tmp/xs-{DISPLAY_N}/home"

FORM = f"file://{PAGES}/form.html"
# name: (command, bus-name filter, window-title filter, marker the content is there)
SUBJECTS = {
    "chrome": (lambda extra, url=FORM: [f"{APPS}/chrome/opt/google/chrome/chrome", "--no-sandbox", f"--user-data-dir={H}/prof",
                                        "--no-first-run", "--no-default-browser-check", *extra, url],
               "chrome", "Habit test form", "Submit"),
    "firefox": (lambda extra, url=FORM: ["firefox", "--no-remote", "--new-instance", "--profile", f"{H}/ffprof", *extra, url],
                "firefox", "Habit test form", "Submit"),
    "vscode": (lambda extra, url=None: [f"{APPS}/code/VSCode-linux-x64/code", "--no-sandbox", f"--user-data-dir={H}/prof",
                                        f"--extensions-dir={H}/ext", "--disable-workspace-trust", "--new-window",
                                        # without this, VS Code asks the (locked) keyring, a gcr-prompter
                                        # prompt opens and VS Code drops off the AT-SPI bus (NOTES.md)
                                        "--password-store=basic", *extra],
               "code", "Visual Studio Code", "Explorer"),
    "discord": (lambda extra, url=None: [f"{APPS}/discord/Discord/discord", "--no-sandbox", *extra],
                "discord", "Discord", "Log In"),
}
FLAG = ["--force-renderer-accessibility"]
# an AT-SPI client that REGISTERS for events, as a screen reader does (the
# event logger from how-the-screen-changes-after-a-click, listening to every app)
LISTENER = "/home/rudra-naresh0201/projects/habit/wt-hsc/experiments/how-the-screen-changes-after-a-click/code/dumper/target/release/dumper"


def xs(*a, check=False, timeout=120):
    return subprocess.run([XS, *a], capture_output=True, text=True, timeout=timeout, check=check)


def xrun(*a, timeout=120):
    r = xs("run", DISPLAY_N, *a, timeout=timeout)
    return r.stdout.strip()


def fresh(a11y):
    xs("stop", DISPLAY_N)
    xs("start", DISPLAY_N, a11y, check=True)
    if "firefox" in SUBJECTS:
        os.makedirs(f"{H}/ffprof", exist_ok=True)


def launch(cmd, env=None):
    log = open(f"/var/tmp/xs-{DISPLAY_N}/app.log", "a")
    e = os.environ.copy()
    e.update(env or {})
    return subprocess.Popen([XS, "run", DISPLAY_N, *cmd], stdout=log, stderr=log, env=e)


def wait_window(title, timeout=60):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        ids = xrun("xdotool", "search", "--onlyvisible", "--name", title).split()
        if ids:
            return ids[-1], time.monotonic()
        time.sleep(0.1)
    return None, time.monotonic()


def dumper_read(bus, label, outdir, marker):
    """One read with the Rust dumper. Returns node count, web content, marker found."""
    os.makedirs(outdir, exist_ok=True)
    t = time.monotonic()
    try:
        r = subprocess.run([XS, "run", DISPLAY_N, DUMPER, "--app", bus, "--wait", "0", "--snapshots", "1",
                            "--label", label, "--out", outdir], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        # an app that stops answering AT-SPI calls is a result, not a crash
        return {"reader": "dumper", "ok": False, "why": "read did not finish in 60 s (app not answering)"}
    if time.monotonic() - t > 10:
        print(f"  slow read: {time.monotonic() - t:.1f} s", flush=True)
    f = os.path.join(outdir, f"{label}.json")
    if r.returncode != 0 or not os.path.exists(f):
        return {"reader": "dumper", "ok": False, "why": (r.stderr.strip().splitlines() or ["?"])[-1]}
    snap = json.load(open(f))
    nodes = snap["nodes"]
    res = {"reader": "dumper", "ok": True, "nodes": snap["node_count"], "walk_ms": round(snap["walk_ms"], 1),
           "title": snap["window"]["title"], "toolkit": snap["window"]["toolkit"]}
    res.update(web_content(nodes, marker))
    os.remove(f)  # keep only the summary; full trees are large
    return res


def web_content(nodes, marker):
    roles = [n["role"].lower().replace("_", " ") for n in nodes]
    docs = [i for i, r in enumerate(roles) if r in ("document web", "document frame")]
    inside = 0
    for i in docs:  # nodes are in depth-first order: a subtree is a contiguous run
        d = nodes[i]["depth"]
        j = i + 1
        while j < len(nodes) and nodes[j]["depth"] > d:
            j += 1
        inside = max(inside, j - i - 1)
    found = any(n["name"].startswith(marker) for n in nodes)
    return {"web_docs": len(docs), "web_doc_descendants": inside, "marker_found": found}


def probe(*a):
    try:
        out = xrun("python3", "-I", os.path.join(HERE, "probe.py"), *a, timeout=60)
    except subprocess.TimeoutExpired:
        return {"error": "probe did not finish in 60 s (app not answering)"}
    try:
        return json.loads(out.splitlines()[-1])
    except Exception:
        return {"error": out[-300:]}


def probe_read(bus, marker):
    r = probe("summary", bus)
    if not r.get("app_found"):
        return {"reader": "probe", "ok": False, "why": "app not on the AT-SPI bus"}
    return {"reader": "probe", "ok": True, "nodes": r["nodes"], "walk_ms": r["read_ms"], "web_docs": r["web_docs"],
            "web_doc_descendants": r["web_doc_descendants"], "marker_found": r["submit_found"] if marker == "Submit" else None}


def rss_mb():
    """Sum of resident memory of every process in this display (the app's whole process tree)."""
    tot = 0
    for p in glob.glob("/proc/[0-9]*"):
        try:
            env = open(f"{p}/environ", "rb").read()
            if f"HOME={H}".encode() + b"\0" not in env:
                continue
            cmd = open(f"{p}/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
            if any(k in cmd for k in ("Xvfb", "dbus", "openbox", "at-spi", "sleep", "python3", "dumper", "xdotool", "gsettings")):
                continue
            for line in open(f"{p}/status"):
                if line.startswith("VmRSS:"):
                    tot += int(line.split()[1])
        except OSError:
            pass
    return round(tot / 1024)


def set_screen_reader(on):
    """Flip org.a11y.Status.ScreenReaderEnabled, the property Orca sets when it starts."""
    v = "true" if on else "false"
    return xrun("gdbus", "call", "--session", "--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus",
                "--method", "org.freedesktop.DBus.Properties.Set", "org.a11y.Status", "ScreenReaderEnabled", f"<{v}>")


def a11y_status():
    out = xrun("gdbus", "call", "--session", "--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus",
               "--method", "org.freedesktop.DBus.Properties.GetAll", "org.a11y.Status")
    return out


# ------------------------------------------------------------------ cold table
def cold_run(subject, cond, reader, outdir, log):
    cmdf, bus, title, marker = SUBJECTS[subject]
    a11y = "a11y-on" if cond.startswith("a11y-on") else "a11y-off"
    extra = FLAG if "flag" in cond else []
    fresh(a11y)
    listener = None
    if cond.endswith("srenabled-before"):
        set_screen_reader(True)
    if cond.endswith("listener-before"):
        listener = subprocess.Popen([XS, "run", DISPLAY_N, LISTENER, "events", "--app", "", "--secs", "90"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    status0 = a11y_status()
    p = launch(cmdf(extra), env={"ACCESSIBILITY_ENABLED": "1"} if cond.endswith("-env") else None)
    w, t0 = wait_window(title, timeout=90)
    rec = {"subject": subject, "cond": cond, "reader": reader, "window": bool(w), "a11y_status_at_start": status0}
    if not w:
        rec["why"] = "window never appeared"
        log.write(json.dumps(rec) + "\n"); log.flush()
        return rec
    schedule = [30] if reader == "dumper-late" else [0, 1, 5, 30]
    if cond.endswith(("srenabled", "listener-after")):
        schedule = [0, 1, 5, 30]
    reads = []
    for at in schedule:
        while time.monotonic() - t0 < at:
            time.sleep(0.05)
        if cond.endswith("srenabled") and at == 1:
            set_screen_reader(True)
            rec["screen_reader_set_at_s"] = round(time.monotonic() - t0, 2)
        if cond.endswith("listener-after") and at == 1:
            listener = subprocess.Popen([XS, "run", DISPLAY_N, LISTENER, "events", "--app", "", "--secs", "90"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            rec["listener_started_at_s"] = round(time.monotonic() - t0, 2)
        t = round(time.monotonic() - t0, 2)
        r = dumper_read(bus, f"{subject}-{cond}-{reader}-{at}", outdir, marker) if reader.startswith("dumper") else probe_read(bus, marker)
        r.update(at_s=at, started_s=t)
        reads.append(r)
    rec["rss_mb_30s"] = rss_mb()
    # click in the middle of the window, then read again 1 s later
    xrun("xdotool", "mousemove", "--window", w, "300", "300", "click", "1")
    time.sleep(1)
    r = dumper_read(bus, f"{subject}-{cond}-{reader}-click", outdir, marker) if reader.startswith("dumper") else probe_read(bus, marker)
    r.update(at_s="after click +1 s", started_s=round(time.monotonic() - t0, 2))
    reads.append(r)
    rec["reads"] = reads
    rec["a11y_status_at_end"] = a11y_status()
    rec["apps_on_bus"] = probe("apps").get("apps")
    rec["rss_mb_end"] = rss_mb()
    # picture of the window, for the side-effect comparison (Q4)
    shot = os.path.join(outdir, f"{subject}-{cond}-{reader}.png")
    subprocess.run([XS, "run", DISPLAY_N, CAPTURE, "shot", "--win", w, "--out", shot], capture_output=True)
    log.write(json.dumps(rec) + "\n"); log.flush()
    p.terminate()
    if listener:
        listener.terminate()
    return rec


EXTRA_CONDS = ["a11y-off-srenabled-before", "a11y-on-srenabled-before", "a11y-off-env",
               "a11y-off-listener-before", "a11y-off-listener-after", "a11y-on-listener-before"]


def cold(out, extra=False, subjects=("chrome", "vscode")):
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "cold.jsonl"), "a")
    plan = []
    if extra:
        plan = [(s, c, "dumper") for s in subjects for c in EXTRA_CONDS]
    for s in subjects if not extra else ():  # firefox, discord: blocked here, see NOTES.md
        conds = ["a11y-off", "a11y-on", "a11y-off-srenabled"]
        if s != "firefox":
            conds.append("a11y-off-flag")
        for c in conds:
            readers = ["dumper", "probe", "dumper-late"] if c in ("a11y-off", "a11y-on") else ["dumper"]
            plan += [(s, c, r) for r in readers]
    for i, (s, c, r) in enumerate(plan):
        rec = cold_run(s, c, r, os.path.join(out, "cold"), log)
        brief = [(x["at_s"], x.get("nodes"), x.get("web_doc_descendants"), x.get("marker_found")) for x in rec.get("reads", [])]
        print(f"[{i + 1}/{len(plan)}] {s:8} {c:20} {r:12} window={rec['window']} {brief}", flush=True)
    xs("stop", DISPLAY_N)


# ------------------------------------------------------------------ switch-on timing
def switch(out, methods):
    """Time from window mapped to the marker appearing, reading every 250 ms (new dumper process each time)."""
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "switch.jsonl"), "a")
    for subject, cond, reps in methods:
        cmdf, bus, title, marker = SUBJECTS[subject]
        for rep in range(reps):
            fresh("a11y-on" if cond.startswith("a11y-on") else "a11y-off")
            p = launch(cmdf(FLAG if "flag" in cond else []))
            w, t0 = wait_window(title, timeout=90)
            if cond.endswith("srenabled"):
                set_screen_reader(True)
            t_set = time.monotonic() - t0
            polls, found_at = [], None
            while time.monotonic() - t0 < 30:
                t = time.monotonic() - t0
                r = dumper_read(bus, "poll", os.path.join(out, "tmp"), marker)
                polls.append((round(t, 2), r.get("nodes"), r.get("web_doc_descendants"), r.get("marker_found")))
                if r.get("marker_found"):
                    found_at = round(t, 3)
                    break
                time.sleep(0.25)
            rec = {"subject": subject, "cond": cond, "rep": rep, "set_at_s": round(t_set, 3), "found_at_s": found_at,
                   "polls": polls}
            log.write(json.dumps(rec) + "\n"); log.flush()
            print(f"{subject} {cond} rep {rep}: found at {found_at} s after window map ({len(polls)} reads)", flush=True)
            p.terminate()
    xs("stop", DISPLAY_N)


# ------------------------------------------------------------------ details (content switched on with the flag)
def detail(out):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "detail.json")
    res = json.load(open(path)) if os.path.exists(path) else {}

    class Res(dict):
        """Saved to detail.json after every step, so a late failure loses nothing."""
        def __setitem__(self, k, v):
            super().__setitem__(k, v)
            json.dump(self, open(path, "w"), indent=1, default=str)
    res = Res(res)
    chrome_cmd = SUBJECTS["chrome"][0]

    def chrome_page(url, title, flag=True, wait=4):
        fresh("a11y-on")
        # --password-store=basic: in a fresh session the keyring is locked and Chrome's
        # network loads hang on it (pages stay "Loading..."; NOTES.md). Local files load either way.
        p = launch(chrome_cmd((FLAG if flag else []) + ["--password-store=basic"], url))
        w, _ = wait_window(title, timeout=60)
        time.sleep(wait)
        return p, w

    # task 5: web button vs div button (+ field, combo) on form.html
    p, w = chrome_page(FORM, "Habit test form")
    res["form"] = probe("compare", "chrome")
    p.terminate()
    # press through the accessibility API: the page changes its title when clicked
    for target in ("Submit", "Fake button made from a div"):
        p, w = chrome_page(f"file://{PAGES}/press.html", "Press test")
        r = probe("press", "chrome", target)
        time.sleep(1)
        r["title_after"] = xrun("xdotool", "getwindowname", w) if w else "window not found"
        res[f"press {target}"] = r
        p.terminate()
    # native GTK buttons for comparison
    fresh("a11y-on")
    p = launch(["gnome-calculator"])
    wait_window("Calculator")
    time.sleep(2)
    res["native calc ="] = probe("native", "calc", "=")
    res["press calc 7"] = probe("press", "calc", "7")
    p.terminate()
    # VS Code's own buttons (Electron, flag + no keyring)
    fresh("a11y-on")
    p = launch(SUBJECTS["vscode"][0](FLAG))
    wait_window("Visual Studio Code")
    time.sleep(6)
    res["vscode explorer"] = probe("summary", "code")
    out_vs = xrun("python3", "-I", os.path.join(HERE, "probe.py"), "native", "code", "Explorer", timeout=90)
    res["vscode button"] = json.loads(out_vs.splitlines()[-1]) if out_vs else None
    p.terminate()

    # spec point 5: ARIA attributes, Shadow DOM (open + closed)
    p, w = chrome_page(f"file://{PAGES}/aria.html", "Habit ARIA test")
    res["aria"] = probe("aria", "chrome")
    res["aria doc"] = probe("doc", "chrome")
    p.terminate()

    # task 6a: the big page. 11 snapshots with the dumper (first = warm-up)
    p, w = chrome_page("https://en.wikipedia.org/wiki/Accessibility", "Accessibility", wait=8)
    r = subprocess.run([XS, "run", DISPLAY_N, DUMPER, "--app", "chrome", "--wait", "0", "--snapshots", "11",
                        "--label", "wikipedia", "--out", out], capture_output=True, text=True, timeout=600)
    res["wikipedia dumper"] = r.stdout.strip().splitlines()
    res["wikipedia rss_mb flag"] = rss_mb()
    p.terminate()
    # memory without the flag, same page (Q4 side effect)
    p, w = chrome_page("https://en.wikipedia.org/wiki/Accessibility", "Accessibility", flag=False, wait=8)
    res["wikipedia rss_mb noflag"] = rss_mb()
    p.terminate()
    for k in range(2):  # two more pairs for the memory comparison
        for flag in (True, False):
            p, w = chrome_page(FORM, "Habit test form", flag=flag, wait=6)
            res.setdefault(f"form rss_mb {'flag' if flag else 'noflag'}", []).append(rss_mb())
            p.terminate()

    # task 6b: single-page app. A public GitHub repository, then a folder link pressed through AT-SPI.
    p, w = chrome_page("https://github.com/rust-lang/rust", "GitHub", wait=12)
    res["spa before"] = probe("doc", "chrome")
    res["spa before title"] = xrun("xdotool", "getwindowname", w) if w else "window not found"
    res["spa press"] = probe("press", "chrome", "library")
    time.sleep(6)
    res["spa after"] = probe("doc", "chrome")
    res["spa after title"] = xrun("xdotool", "getwindowname", w) if w else "window not found"
    p.terminate()
    xs("stop", DISPLAY_N)
    print("detail done", flush=True)


if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]
    if mode == "cold":
        cold(out, subjects=tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ("chrome", "vscode"))
    elif mode == "cold-extra":
        cold(out, extra=True, subjects=tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ("chrome", "vscode"))
    elif mode == "detail":
        detail(out)
    elif mode == "switch":
        spec = json.loads(sys.argv[3])  # [[subject, cond, reps], ...]
        switch(out, spec)
