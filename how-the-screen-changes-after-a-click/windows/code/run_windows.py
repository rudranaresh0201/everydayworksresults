"""how-the-screen-changes-after-a-click, Windows runner (the twin of run_linux.py).

    python -I run_windows.py OUT all|ambient|diffbench [action ...]

For each action, 5 repetitions:
  1. starts the event logger (dumper events: UIA handlers on the desktop root, the app's pids)
  2. starts the poller          (dumper poll: every top-level window of the app, one cache
                                  request per window, every 50 ms, 6 s)
  3. waits 0.6 s (the "before" snapshots), records the action time (perf_counter = QPC,
     the dumper's clock), performs the action with SendInput, records when it returned
  4. writes reps/<action>-<rep>/{events.jsonl, poll.jsonl.gz, meta.json}
Then (ambient) each app is left untouched for 30 s: poll every 500 ms + events.

Apps are the standard set: Notepad (editor), Calculator (calc), File Explorer
(files; a test folder with Big (30 files), Archive, Notes, Reports), Settings on
the Display page. Each window is 1100x800 at 0,0 (Settings, Calculator: their own
minimums). Explorer shares its process with the taskbar, so it is observed by
window (--hwnd), not by process.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import winhelp as wh  # noqa: E402

DUMPER = os.path.join(ROOT, "dumper", "target", "release", "dumper.exe")
TMP = os.path.join(os.environ["TEMP"], "hsc-run")
DOCS = os.path.join(TMP, "hsc-docs")
NOTES = os.path.join(TMP, "notes.txt")
RECT = (0, 0, 1100, 800)


def fixtures():
    shutil.rmtree(DOCS, ignore_errors=True)
    for sub in ["Big", "Archive", "Notes", "Reports"]:
        os.makedirs(os.path.join(DOCS, sub))
    for i in range(30):
        with open(os.path.join(DOCS, "Big", f"file-{i:02d}.txt"), "w") as f:
            f.write(f"file {i}\n")
    with open(NOTES, "w") as f:
        f.write("First line\nSecond line\nThird line")


# ---------------------------------------------------------------- the apps
class App:
    def __init__(self, short):
        self.short = short
        self.h = None
        self.pids = []
        self.title = None

    def scope(self):
        """dumper arguments that select this app"""
        if self.short == "files":
            return ["--hwnd", str(self.h)]
        a = ["--pid", ",".join(map(str, self.pids))]
        if self.title:
            a += ["--title", self.title]
        return a


def start(short):
    a = App(short)
    if short == "editor":
        subprocess.Popen(["notepad.exe", NOTES])
        a.h = wh.wait_window(title_has="notes.txt", timeout=30)
        time.sleep(2)
        a.pids = [wh.pid_of(a.h)]
    elif short == "calc":
        subprocess.Popen(["calc.exe"])
        a.h = wh.wait_window(title_has="Calculator", klass_is="ApplicationFrameWindow", timeout=30)
        time.sleep(3)
        a.pids = wh.proc_pids("CalculatorApp.exe")
        a.title = "Calculator"  # the frame belongs to ApplicationFrameHost
    elif short == "files":
        subprocess.Popen(["explorer.exe", DOCS])
        a.h = wh.wait_window(title_has="hsc-docs", klass_is="CabinetWClass", timeout=30)
        time.sleep(3)
        a.pids = [wh.pid_of(a.h)]
    elif short == "settings":
        subprocess.Popen(["explorer.exe", "ms-settings:display"])
        time.sleep(4)
        a.h = wh.wait_window(title_has="Settings", klass_is="ApplicationFrameWindow", timeout=30)
        a.pids = wh.proc_pids("SystemSettings.exe")
        a.title = "Settings"
    wh.place(a.h, *RECT)
    time.sleep(1.5)
    wh.foreground(a.h)
    time.sleep(1)
    return a


def stop(a):
    if a.short == "editor":
        wh.foreground(a.h)
        wh.press(wh.VK["S"], (wh.VK["CTRL"],))  # our own temp file: save, so closing asks nothing
        time.sleep(0.8)
        wh.press(wh.VK["W"], (wh.VK["CTRL"],))  # close our tab so the user's Notepad session does not keep it
        time.sleep(1)
    if wh.find(pid=wh.pid_of(a.h)) and a.short != "settings":
        wh.close(a.h)
    time.sleep(2)


def locate(a, name, role=None):
    """Screen centre (physical px) of the first node named `name` in the app's window, via the dumper."""
    d = os.path.join(TMP, "where")
    os.makedirs(d, exist_ok=True)
    cmd = [DUMPER, "--wait", "0", "--snapshots", "1", "--mode", "cachetree", "--label", "where", "--out", d]
    cmd += ["--title", wh.title(a.h)]
    subprocess.run(cmd, capture_output=True, timeout=60)
    snap = json.load(open(os.path.join(d, "where.json"), encoding="utf-8"))
    sx, sy = snap["window"]["screen_rect"][:2]
    for n in snap["nodes"]:
        if n["name"] == name and (role is None or n["role"] == role) and n.get("bounds") and n["bounds"]["w"] > 0:
            b = n["bounds"]
            return sx + b["x"] + b["w"] // 2, sy + b["y"] + b["h"] // 2
    raise RuntimeError(f"{name!r} ({role}) not found in {a.short}")


# ---------------------------------------------------------------- one observation
class Logger:
    """One event logger kept running across all 5 repetitions of an action, as a
    recorder's subscription would be. (A new logger per repetition, started 0.6 s
    before the action, missed every event in 14 of 35 repetitions in the first
    run: UIA takes a while to start delivering a new client's events.) Its lines
    are split per repetition by time afterwards."""

    def __init__(self, a, secs):
        import threading
        self.p = subprocess.Popen([DUMPER, "events", *a.scope(), "--secs", str(secs)], stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.ready = self.p.stdout.readline()
        self.chunks = []
        self.t = threading.Thread(target=lambda: self.chunks.append(self.p.stdout.read()))
        self.t.start()

    def finish(self):
        self.p.wait()
        self.t.join()
        return [l for l in "".join(self.chunks).splitlines() if l.startswith("{")]


def observe(a, d, do, poll_secs=6.0, every_ms=50, lead=0.6, logger=None):
    os.makedirs(d, exist_ok=True)
    if logger is None:
        ev = subprocess.Popen([DUMPER, "events", *a.scope(), "--secs", str(poll_secs + 2)], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        ready = ev.stdout.readline()
    po = subprocess.Popen([DUMPER, "poll", *a.scope(), "--every-ms", str(every_ms), "--secs", str(poll_secs),
                           "--out", os.path.join(d, "poll.jsonl.gz")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    po.stdout.readline()
    meta = {"app": a.short, "window_start_mono_ms": wh.mono_ms()}
    if do:
        time.sleep(lead)
        meta["action_mono_ms"] = wh.mono_ms()
        do()
        meta["action_done_mono_ms"] = wh.mono_ms()
    po.wait()
    meta["window_end_mono_ms"] = wh.mono_ms()
    if logger is None:
        rest = ev.stdout.read()
        ev.wait()
        with open(os.path.join(d, "events.jsonl"), "w", encoding="utf-8") as f:
            f.write(ready + rest)
    if do:
        with open(os.path.join(d, "meta.json"), "w") as f:
            json.dump(meta, f)


# ---------------------------------------------------------------- the actions
def actions():
    """name -> (app, prepare(a) -> do(), reset(a))"""
    def type_letter(a):
        wh.foreground(a.h)
        wh.press(wh.VK["END"], (wh.VK["CTRL"],))
        time.sleep(0.5)
        return lambda: wh.type_text("x")

    def press7(a):
        x, y = locate(a, "Seven", "Button")
        wh.foreground(a.h)
        wh.mouse_move(x, y)
        time.sleep(0.5)
        return lambda: wh.click()

    def open_menu(a):
        x, y = locate(a, "File", "MenuItem")
        wh.foreground(a.h)
        wh.mouse_move(x, y)
        time.sleep(0.5)
        return lambda: wh.click()

    def close_popup(a):
        wh.press(wh.VK["ESC"])
        time.sleep(1.5)
        wh.foreground(a.h)

    def save_as(a):
        wh.foreground(a.h)
        time.sleep(0.5)
        return lambda: wh.press(wh.VK["S"], (wh.VK["CTRL"], wh.VK["SHIFT"]))

    def folder(a):
        x, y = locate(a, "Big", "ListItem")
        wh.foreground(a.h)
        wh.mouse_move(x, y)
        time.sleep(0.5)
        return lambda: wh.click(double=True)

    def back(a):
        wh.foreground(a.h)
        wh.press(wh.VK["LEFT"], (wh.VK["ALT"],))
        time.sleep(2.5)

    def hover(a):
        x, y = locate(a, "Add New Tab", "Button")
        wh.foreground(a.h)
        wh.mouse_move(x, y + 200)  # start off the button
        time.sleep(1.0)
        return lambda: wh.mouse_move(x, y)

    def unhover(a):
        wh.mouse_move(550, 600)
        time.sleep(1.5)

    def tab(a):
        wh.foreground(a.h)
        time.sleep(0.5)
        return lambda: wh.press(wh.VK["TAB"])

    def calc_clear(a):
        wh.foreground(a.h)
        wh.press(wh.VK["ESC"])
        time.sleep(1)

    return {
        "type-letter": ("editor", type_letter, None),
        "calc-press-7": ("calc", press7, calc_clear),
        "open-menu": ("editor", open_menu, close_popup),
        "open-dialog": ("editor", save_as, close_popup),
        "navigate-folder": ("files", folder, back),
        "hover-tooltip": ("editor", hover, unhover),
        "tab-settings": ("settings", tab, None),
    }


def machine(out):
    ver = subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip()
    sha = subprocess.run(["certutil", "-hashfile", DUMPER, "SHA256"], capture_output=True, text=True).stdout.splitlines()[1].strip()[:16]
    pk = subprocess.run(["powershell", "-NoProfile", "-c",
                         "Get-AppxPackage Microsoft.WindowsNotepad,Microsoft.WindowsCalculator | ForEach-Object { $_.Name + ' ' + $_.Version }"],
                        capture_output=True, text=True).stdout.strip().replace("\n", "; ")
    with open(os.path.join(out, "machine-A-win.txt"), "w", encoding="utf-8") as f:
        f.write(f"label: A-win\n{time.strftime('%Y-%m-%dT%H:%M:%S%z')}\nwindows: {ver}\npower: {'AC' if wh.on_ac() else 'BATTERY'}\n"
                f"screen (physical): {wh.screen_size()}\napps: {pk}\ndumper sha256: {sha}\n")


def diffbench(out):
    """Task 6: snapshot windows of ~100, ~2,400 and 15,000 nodes twice (before and
    after pressing End), then time the Rust diff on each pair, 100 runs after a
    warm-up. Same pages and pairs as Linux."""
    chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    pages = os.path.join(ROOT, "pages-hsc")
    d = os.path.join(out, "diffbench")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(out, "diffbench.jsonl"), "w") as log:
        for label, page, title in [("calculator", None, "Calculator"), ("chrome 400-row table", "midtable.html", "Mid table"),
                                   ("chrome 2,500-row table", "bigtable.html", "Big table")]:
            prof = None
            if page:
                prof = os.path.join(TMP, f"chrome-db-{page}")
                shutil.rmtree(prof, ignore_errors=True)
                url = "file:///" + os.path.join(pages, page).replace("\\", "/")
                subprocess.Popen([chrome, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check",
                                  "--force-renderer-accessibility", "--window-position=0,0", "--window-size=1100,800", f"--app={url}"])
                h = wh.wait_window(title_has=title, timeout=60)
                time.sleep(8)
            else:
                a = start("calc")
                h = a.h
            wh.foreground(h)
            files = []
            for k, key in ((0, None), (1, wh.VK["END"])):
                if key:
                    wh.press(key)
                    time.sleep(2)
                f = os.path.join(d, f"{label.split()[0]}-{page or 'calc'}-{k}.jsonl.gz")
                subprocess.run([DUMPER, "poll", "--hwnd", str(h), "--every-ms", "0", "--secs", "0.01", "--out", f], capture_output=True, timeout=600)
                files.append(f)
            for pair, (fa, fb) in (("same window read twice", (files[0], files[0])), ("before / after pressing End", (files[0], files[1]))):
                r = subprocess.run([DUMPER, "diffbench", "--a", fa, "--b", fb, "--runs", "100"], capture_output=True, text=True)
                j = json.loads(r.stdout)
                j["label"] = f"{label}: {pair}"
                log.write(json.dumps(j) + "\n")
                print(j, flush=True)
            if prof:
                ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(prof)}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
                subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)
                time.sleep(2)
            else:
                stop(a)


def main():
    out, what = sys.argv[1], sys.argv[2]
    only = sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    machine(out)
    fixtures()
    acts = actions()
    if what in ("all", "actions"):
        by_app = {}
        for name, (app, prep, reset) in acts.items():
            if not only or name in only:
                by_app.setdefault(app, []).append((name, prep, reset))
        for app, items in by_app.items():
            a = start(app)
            try:
                for name, prep, reset in items:
                    logger = Logger(a, secs=110)
                    time.sleep(3)  # let UIA start delivering this client's events
                    dirs = []
                    for rep in range(5):
                        d = os.path.join(out, "reps", f"{name}-{rep}")
                        shutil.rmtree(d, ignore_errors=True)
                        do = prep(a)
                        observe(a, d, do, logger=logger)
                        dirs.append(d)
                        if reset:
                            reset(a)
                        time.sleep(1)
                        print(f"{name} rep {rep} done", flush=True)
                    lines = logger.finish()
                    for d in dirs:
                        m = json.load(open(os.path.join(d, "meta.json")))
                        with open(os.path.join(d, "events.jsonl"), "w", encoding="utf-8") as f:
                            f.write(logger.ready)
                            for l in lines:
                                t = json.loads(l).get("mono_ms", 0)
                                if m["window_start_mono_ms"] <= t <= m["window_end_mono_ms"]:
                                    f.write(l + "\n")
            finally:
                stop(a)
    if what in ("all", "ambient") and not only:
        for app in ["calc", "editor", "files", "settings"]:
            a = start(app)
            try:
                d = os.path.join(out, "ambient", app)
                shutil.rmtree(d, ignore_errors=True)
                wh.mouse_move(1500, 1000)  # pointer off the window
                observe(a, d, None, poll_secs=30, every_ms=500, lead=0)
                print(f"ambient {app} done", flush=True)
            finally:
                stop(a)
    if what in ("all", "diffbench"):
        diffbench(out)
    print("FINISHED", flush=True)


if __name__ == "__main__":
    main()
