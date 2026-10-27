"""photographing-one-window, Linux, unattended.

Run INSIDE a private Xvfb display (see ./xs), e.g.

    ./xs start 22 && ./xs run 22 python3 -I run_linux.py /var/tmp/pow-run/out A-lx-xvfb

and, for the big-window speed row, a second 3840x2160 display (the script
starts it itself, as :23).

Nothing here is timed in Python: every capture time comes from the Rust tool
`capture` (monotonic clock, "start capture" -> "pixels in memory"). Python only
arranges windows with xdotool, calls `capture`, and stores its JSON lines.

Output: <out>/<label>/
    machine.txt
    situations/    task 3: a..e x composite|screen, 10 shots each + held-pixmap tests
    speed.jsonl    task 4: cold (10 fresh processes) and warm (50) per window x method
    stream/        task 5: 2 fps x 30 s frame logs + frames
    corpus/        task 6: captures for the sigma / dHash check, corpus.jsonl describes each
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CAP = os.path.join(HERE, "capture/target/release/capture")
PAGES = os.path.join(HERE, "pages")
CHROME = "/var/tmp/xp-apps/chrome/opt/google/chrome/chrome"
CODE = "/var/tmp/xp-apps/code/VSCode-linux-x64/code"
OUT = os.path.join(sys.argv[1], sys.argv[2])
HOME = os.environ["HOME"]


def sh(*cmd, check=True):
    return subprocess.run(cmd, capture_output=True, text=True, check=check).stdout.strip()


def xdo(*a):
    return sh("xdotool", *a, check=False)


def spawn(*cmd, env=None):
    log = open(os.path.join(OUT, "apps.log"), "a")
    return subprocess.Popen(cmd, stdout=log, stderr=log, env={**os.environ, **(env or {})})


def find(name=None, cls=None, timeout=20):
    """First visible window whose title (or WM_CLASS) matches."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        args = ["search", "--onlyvisible"] + (["--name", name] if name else ["--class", cls])
        ids = xdo(*args).split()
        if ids:
            return ids[-1]
        time.sleep(0.2)
    raise SystemExit(f"window {name or cls} did not appear")


def place(w, x, y, wd, ht):
    xdo("windowsize", w, str(wd), str(ht))
    xdo("windowmove", w, str(x), str(y))
    time.sleep(0.5)


def raise_(w):
    xdo("windowactivate", "--sync", w)
    xdo("windowraise", w)
    time.sleep(0.7)


def capture(mode, w, method="composite", **kw):
    args = [CAP, mode, "--win", w, "--method", method]
    for k, v in kw.items():
        args += [f"--{k}", str(v)]
    r = subprocess.run(args, capture_output=True, text=True)
    lines = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    return lines


def chrome(url, prof, *extra):
    return spawn(CHROME, "--no-sandbox", f"--user-data-dir={HOME}/{prof}", "--no-first-run",
                 "--no-default-browser-check", "--disable-features=Translate", *extra, url)


def machine():
    os.makedirs(OUT, exist_ok=True)
    ac = sh("sh", "-c", "cat /sys/class/power_supply/AC*/online | head -1")
    info = [
        f"label: {sys.argv[2]}", time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        sh("lsb_release", "-ds"), sh("uname", "-r"),
        "session: private Xvfb display (Xvfb :N -screen 0 1920x1080x24 +extension Composite) + Openbox, no compositing manager",
        sh("sh", "-c", "Xvfb -version 2>&1 | head -2 | tr '\\n' ' '"),
        sh("sh", "-c", "openbox --version | head -1"),
        sh("sh", "-c", "lscpu | grep -E 'Model name|^CPU\\(s\\)'"),
        sh("sh", "-c", "free -m | head -2"),
        f"power: AC={ac} profile={sh('powerprofilesctl', 'get', check=False)}",
        f"chrome: {sh(CHROME, '--version')} (unpacked .deb, run with --no-sandbox: no root for the setuid sandbox)",
        f"gnome-text-editor: {sh('gnome-text-editor', '--version', check=False)}",
        f"capture: {sh('sh', '-c', f'sha256sum {CAP} | cut -c1-16')}",
        f"xdpyinfo composite: {sh('sh', '-c', 'xdpyinfo -queryExtensions 2>/dev/null | grep -i composite || echo n/a')}",
    ]
    open(os.path.join(OUT, "machine.txt"), "w").write("\n".join(info) + "\n")
    print("\n".join(info))
    if ac != "1":
        print("WARNING: on battery; timings will be marked as such")


# ---------------------------------------------------------------- task 3
def situations(editor, cover_x, browser):
    d = os.path.join(OUT, "situations")
    os.makedirs(d, exist_ok=True)
    log = open(os.path.join(d, "situations.jsonl"), "w")

    def shots(sit, n=10):
        for method in ("composite", "screen"):
            for i in range(n):
                f = os.path.join(d, f"{sit}-{method}-{i:02}.png")
                for l in capture("shot", editor, method, out=f):
                    l.update(situation=sit)
                    log.write(json.dumps(l) + "\n")
        log.flush()

    # (a) visible: editor in front, nothing over it
    raise_(editor)
    shots("a-visible")
    # (b) half-covered: the red xterm over the right half
    raise_(cover_x)
    shots("b-half-covered")
    # (c) fully covered: a maximised browser on top
    xdo("windowminimize", cover_x)
    raise_(browser)
    place(browser, 0, 0, 1920, 1080)
    raise_(browser)
    shots("c-fully-covered")
    xdo("windowminimize", browser)
    raise_(editor)
    # (d) minimised
    xdo("windowminimize", editor)
    time.sleep(1)
    shots("d-minimised")
    raise_(editor)
    # (e) on another Openbox desktop (current desktop stays 0)
    xdo("set_desktop_for_window", editor, "1")
    time.sleep(1)
    shots("e-other-desktop")
    xdo("set_desktop_for_window", editor, "0")
    raise_(editor)
    shots("a2-visible-again", n=3)

    # Held pixmap: name it while visible, then hide the window, then read it.
    # The editor gets a fresh line typed AFTER hiding is impossible (it is not
    # visible), so we type before hiding and check which content comes back.
    for sit, hide, show in (
        ("d-minimised", lambda: xdo("windowminimize", editor), lambda: raise_(editor)),
        ("e-other-desktop", lambda: xdo("set_desktop_for_window", editor, "1"),
         lambda: (xdo("set_desktop_for_window", editor, "0"), raise_(editor))),
    ):
        raise_(editor)
        p = subprocess.Popen([CAP, "hold", "--win", editor, "--secs", "4",
                              "--out", os.path.join(d, f"{sit}-held-pixmap.png")],
                             stdout=subprocess.PIPE, text=True)
        time.sleep(1.5)
        hide()
        out = p.communicate()[0]
        for l in out.splitlines():
            if l.startswith("{"):
                j = json.loads(l)
                j.update(situation=f"{sit}-hold")
                log.write(json.dumps(j) + "\n")
        show()
    log.close()


# ---------------------------------------------------------------- task 4
def speed(log, label, w):
    for method in ("composite", "screen"):
        for k in range(10):  # cold: a fresh process each time; its first capture
            for l in capture("bench", w, method, n=1):
                l.update(window=label, kind="cold", rep=k)
                log.write(json.dumps(l) + "\n")
        for l in capture("bench", w, method, n=51):  # warm: drop the first (warm-up)
            l.update(window=label, kind="warmup" if l["i"] == 0 else "warm")
            log.write(json.dumps(l) + "\n")
        log.flush()


# ---------------------------------------------------------------- task 5
def stream(name, w, method="composite"):
    d = os.path.join(OUT, "stream", name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "frames.jsonl"), "w") as f:
        for l in capture("stream", w, method, fps=2, secs=30, outdir=d):
            f.write(json.dumps(l) + "\n")


# ---------------------------------------------------------------- task 6
class Corpus:
    def __init__(self):
        self.d = os.path.join(OUT, "corpus")
        os.makedirs(self.d, exist_ok=True)
        self.log = open(os.path.join(self.d, "corpus.jsonl"), "w")
        self.n = 0

    def shot(self, w, desc, kind, expect, **extra):
        f = os.path.join(self.d, f"{self.n:03}-{kind}.png")
        self.n += 1
        lines = capture("shot", w, "composite", out=f)
        for l in lines:
            l.update(desc=desc, kind=kind, expect=expect, **extra)
            self.log.write(json.dumps(l) + "\n")
        self.log.flush()
        return lines[0] if lines else None

    def instant(self, cmd, cls, desc, kind, name=None):
        """Launch, capture the very first moment the window is viewable."""
        t0 = time.monotonic()
        p = spawn(*cmd)
        w = None
        while time.monotonic() - t0 < 30 and not w:
            ids = xdo("search", "--onlyvisible", *(["--name", name] if name else ["--class", cls])).split()
            w = ids[-1] if ids else None
        after = round((time.monotonic() - t0) * 1000)
        r = self.shot(w, desc, kind, "unknown (captured the instant it mapped)", ms_after_launch=after) if w else None
        time.sleep(4)
        r2 = self.shot(w, desc + ", 4 s later", kind + "-settled", "real") if w else None
        p.terminate()
        time.sleep(1)
        return r, r2


def main():
    machine()
    # The editor: banana.txt in a 72-pt bold monospace font, 900x600 at 100,100.
    for k, v in (("use-system-font", "false"), ("custom-font", "Monospace Bold 72"), ("restore-session", "false"),
                 ("show-line-numbers", "false")):
        sh("gsettings", "set", "org.gnome.TextEditor", k, v)
    open(os.path.join(HOME, "banana.txt"), "w").write("BANANA 42\n")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "banana.txt"))
    editor = find(name="banana")
    place(editor, 100, 100, 900, 600)
    # The half cover: a plain red xterm over the editor's right half.
    spawn("xterm", "-bg", "red", "-fg", "white", "-T", "COVER", "-e", "sleep", "100000")
    cover = find(name="COVER")
    place(cover, 550, 50, 700, 800)
    # The browser that covers fully, and later the big window.
    chrome(f"file://{PAGES}/bar-chart.html", "chrome-a")
    browser = find(name="Bar chart")
    print("windows:", dict(editor=editor, cover=cover, browser=browser))

    situations(editor, cover, browser)
    print("task 3 done")

    # ---- task 4: speed. Small = editor 900x600; big = maximised browser 1920x1080.
    xdo("windowminimize", cover)
    with open(os.path.join(OUT, "speed.jsonl"), "w") as log:
        raise_(editor)
        speed(log, "editor 900x600", editor)
        raise_(browser)
        place(browser, 0, 0, 1920, 1080)
        speed(log, "chrome maximised 1920x1080", browser)
    print("task 4 done (1080p)")

    # ---- task 5: 2 fps x 30 s
    raise_(editor)
    stream("1-editor-untouched", editor)
    chrome(f"file://{PAGES}/stopwatch.html", "chrome-sw", "--new-window")
    sw = find(name="Stopwatch")
    place(sw, 1000, 100, 800, 400)
    raise_(sw)
    stream("2-stopwatch-visible", sw)
    raise_(browser)  # cover the stopwatch completely
    stream("2b-stopwatch-covered", sw)
    xdo("set_desktop_for_window", sw, "1")
    time.sleep(1)
    stream("3-stopwatch-other-desktop", sw)
    xdo("set_desktop_for_window", sw, "0")
    print("task 5 done")

    # ---- task 6: corpus
    c = Corpus()
    xdo("windowminimize", browser)
    raise_(editor)
    for i in range(3):
        c.shot(editor, "editor, BANANA 42 at 72 pt", "editor-banana", "real")
    # dHash: one letter typed, before/after, at 72 pt (big change) ...
    for i in range(10):
        c.shot(editor, "editor before typing one letter (72 pt)", "type72-before", "real", pair=i)
        xdo("key", "--window", editor, "End")
        xdo("type", "--window", editor, "x")
        time.sleep(0.4)
        c.shot(editor, "editor after typing one letter (72 pt)", "type72-after", "real", pair=i)
    # ... and at the default 11 pt (a small change), in a document with a paragraph
    sh("gsettings", "set", "org.gnome.TextEditor", "use-system-font", "true")
    para = "\n".join(f"Line {i}: the quarterly expense report for the travel team, row {i}." for i in range(25))
    open(os.path.join(HOME, "para.txt"), "w").write(para + "\n")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "para.txt"))
    pe = find(name="para")
    place(pe, 100, 100, 900, 600)
    raise_(pe)
    for i in range(10):
        c.shot(pe, "editor before typing one letter (11 pt, paragraph)", "type11-before", "real", pair=i)
        xdo("key", "--window", pe, "ctrl+End")
        xdo("type", "--window", pe, "x")
        time.sleep(0.4)
        c.shot(pe, "editor after typing one letter (11 pt, paragraph)", "type11-after", "real", pair=i)
    for i in range(3):
        c.shot(pe, "editor, 25 lines of 11 pt text", "editor-paragraph", "real")
    open(os.path.join(HOME, "empty.txt"), "w").write("")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "empty.txt"))
    ee = find(name="empty")
    place(ee, 100, 100, 900, 600)
    raise_(ee)
    for i in range(3):
        c.shot(ee, "editor, empty document", "editor-empty", "real")

    for page, kind, expect in (
        ("blank-white.html", "page-white", "blank"), ("blank-black.html", "page-black", "blank"),
        ("thin-line.html", "page-thin-line", "real (one thin light-grey line)"),
        ("sparse-chart.html", "page-sparse-chart", "real"), ("bar-chart.html", "page-bar-chart", "real"),
        ("dark-sparse.html", "page-dark-sparse", "real"), ("form.html", "page-form", "real"),
    ):
        chrome(f"file://{PAGES}/{page}", f"chrome-{kind}", "--app=file://" + f"{PAGES}/{page}")
        title = {"page-white": "Blank white", "page-black": "Blank black", "page-thin-line": "Thin line",
                 "page-sparse-chart": "Sparse chart", "page-bar-chart": "Bar chart", "page-dark-sparse": "Dark sparse",
                 "page-form": "Habit test form"}[kind]
        w = find(name=f"^{title}$")
        time.sleep(3)
        place(w, 200, 100, 1000, 700)
        raise_(w)
        for i in range(3):
            c.shot(w, f"chrome app window: {page}", kind, expect)
        xdo("windowclose", w)
        time.sleep(1)

    # dark theme: VS Code's default dark theme, fresh profile
    spawn(CODE, "--no-sandbox", f"--user-data-dir={HOME}/code-prof", f"--extensions-dir={HOME}/code-ext",
          "--disable-workspace-trust", "--new-window")
    vc = find(name="Visual Studio Code", timeout=40)
    time.sleep(5)
    place(vc, 0, 0, 1400, 900)
    raise_(vc)
    for i in range(3):
        c.shot(vc, "VS Code, dark theme, Welcome page", "vscode-dark-welcome", "real")
    xdo("key", "--window", vc, "ctrl+k", "ctrl+w")  # close all editors -> empty dark workbench
    time.sleep(2)
    for i in range(3):
        c.shot(vc, "VS Code, dark theme, no editor open", "vscode-dark-empty", "real")
    sh("pkill", "-u", os.environ["USER"], "-f", f"{HOME}/code-prof", check=False)

    for cmd, cls, desc, kind in (
        (["gnome-calculator"], "gnome-calculator", "calculator", "calc"),
        (["nautilus", "--new-window", HOME], "nautilus", "files, private home", "files"),
        (["xterm", "-T", "plainxterm"], None, "xterm, white background", "xterm"),
        ([CHROME, "--no-sandbox", f"--user-data-dir={HOME}/chrome-inst", "--no-first-run",
          f"--app=file://{PAGES}/form.html"], None, "chrome app window just launched", "chrome-launch"),
        (["gnome-text-editor", "--standalone", os.path.join(HOME, "banana.txt")], None, "editor just launched", "editor-launch"),
    ):
        for rep in range(2):
            name = {"xterm": "plainxterm", "chrome-launch": "Habit test form", "editor-launch": "banana"}.get(kind)
            if kind == "editor-launch":
                xdo("windowclose", editor)
                time.sleep(1)
            c.instant(cmd, cls, desc, f"open-{kind}", name=name)
    print(f"task 6 done: {c.n} corpus captures")

    print("ALL DONE")


def big():
    """Task 4's big row, run on a separate 3840x2160 display (XS_SIZE=3840x2160 ./xs start 23)."""
    machine()
    chrome(f"file://{PAGES}/bar-chart.html", "chrome-big")
    b = find(name="Bar chart")
    place(b, 0, 0, 3840, 2160)
    raise_(b)
    time.sleep(2)
    with open(os.path.join(OUT, "speed.jsonl"), "w") as log:
        speed(log, "chrome maximised 3840x2160", b)
    capture("shot", b, out=os.path.join(OUT, "big.png"))
    print("ALL DONE (big)")


def typed(w, keys=None, text=None):
    """Real key presses (XTEST) into the ACTIVE window. `xdotool type --window`
    sends synthetic events that GTK4 and Electron ignore (first run, see NOTES)."""
    xdo("windowactivate", "--sync", w)
    time.sleep(0.3)
    if keys:
        xdo("key", "--delay", "150", *keys)
    if text:
        xdo("type", text)


def launch_ladder(c, cmd, title, kind):
    """Capture every ~50 ms for 2 s from the moment the window is first viewable."""
    t0 = time.monotonic()
    p = spawn(*cmd)
    w = None
    while time.monotonic() - t0 < 30 and not w:
        ids = xdo("search", "--onlyvisible", "--name", title).split()
        w = ids[-1] if ids else None
    found = round((time.monotonic() - t0) * 1000)
    d = os.path.join(c.d, "ladder", f"{kind}-{c.n:03}")
    c.n += 1
    lines = capture("stream", w, fps=20, secs=2, outdir=d)
    with open(os.path.join(d, "frames.jsonl"), "w") as f:
        for l in lines:
            l.update(kind=kind, ms_window_seen_after_launch=found)
            f.write(json.dumps(l) + "\n")
    p.terminate()
    time.sleep(1.5)


def corpus2():
    """Task 6 again, with the three fixes from the first run (see NOTES.md):
    Chrome with --test-type (no yellow --no-sandbox bar inside the picture),
    typing through XTEST into the active window, and launch ladders."""
    machine()
    c = Corpus()
    for k, v in (("use-system-font", "false"), ("custom-font", "Monospace Bold 72"), ("restore-session", "false"),
                 ("show-line-numbers", "false")):
        sh("gsettings", "set", "org.gnome.TextEditor", k, v)
    open(os.path.join(HOME, "banana.txt"), "w").write("BANANA 42\n")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "banana.txt"))
    editor = find(name="banana")
    place(editor, 100, 100, 900, 600)
    raise_(editor)
    for i in range(3):
        c.shot(editor, "editor, BANANA 42 at 72 pt", "editor-banana", "real")
    for i in range(10):
        c.shot(editor, "editor before typing one letter (72 pt)", "type72-before", "real", pair=i)
        typed(editor, keys=["ctrl+End"], text="x")
        time.sleep(0.5)
        c.shot(editor, "editor after typing one letter (72 pt)", "type72-after", "real", pair=i)
    sh("gsettings", "set", "org.gnome.TextEditor", "use-system-font", "true")
    para = "\n".join(f"Line {i}: the quarterly expense report for the travel team, row {i}." for i in range(25))
    open(os.path.join(HOME, "para.txt"), "w").write(para + "\n")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "para.txt"))
    pe = find(name="para")
    place(pe, 100, 100, 900, 600)
    for i in range(10):
        raise_(pe)
        c.shot(pe, "editor before typing one letter (11 pt, paragraph)", "type11-before", "real", pair=i)
        typed(pe, keys=["ctrl+Home"], text="x")
        time.sleep(0.5)
        c.shot(pe, "editor after typing one letter (11 pt, paragraph)", "type11-after", "real", pair=i)
    open(os.path.join(HOME, "empty.txt"), "w").write("")
    spawn("gnome-text-editor", "--standalone", os.path.join(HOME, "empty.txt"))
    ee = find(name="empty")
    place(ee, 100, 100, 900, 600)
    raise_(ee)
    for i in range(3):
        c.shot(ee, "editor, empty document", "editor-empty", "real")
    for w in (editor, pe, ee):
        xdo("windowminimize", w)

    titles = {"blank-white.html": "Blank white", "blank-black.html": "Blank black", "thin-line.html": "Thin line",
              "sparse-chart.html": "Sparse chart", "bar-chart.html": "Bar chart", "dark-sparse.html": "Dark sparse",
              "form.html": "Habit test form"}
    expects = {"blank-white.html": "blank", "blank-black.html": "blank", "thin-line.html": "real (one thin light-grey line)",
               "dark-sparse.html": "real (dark page, one dim line of text)"}
    for page, title in titles.items():
        chrome(f"file://{PAGES}/{page}", f"chrome-{page}", "--test-type", f"--app=file://{PAGES}/{page}")
        w = find(name=f"^{title}$")
        time.sleep(3)
        place(w, 200, 100, 1000, 700)
        raise_(w)
        for i in range(3):
            c.shot(w, f"chrome app window: {page}", "page-" + page.split(".")[0], expects.get(page, "real"))
        xdo("windowclose", w)
        time.sleep(1)

    spawn(CODE, "--no-sandbox", f"--user-data-dir={HOME}/code-prof", f"--extensions-dir={HOME}/code-ext",
          "--disable-workspace-trust", "--new-window")
    vc = find(name="Visual Studio Code", timeout=40)
    time.sleep(6)
    place(vc, 0, 0, 1400, 900)
    raise_(vc)
    for i in range(3):
        c.shot(vc, "VS Code, dark theme, Welcome page", "vscode-dark-welcome", "real")
    typed(vc, keys=["ctrl+k", "ctrl+w"])  # close all editors -> the empty dark workbench
    time.sleep(2)
    for i in range(3):
        c.shot(vc, "VS Code, dark theme, no editor open", "vscode-dark-empty", "real")
    typed(vc, keys=["ctrl+b"])  # hide the side bar too: almost nothing left
    time.sleep(1.5)
    for i in range(3):
        c.shot(vc, "VS Code, dark theme, no editor, side bar hidden", "vscode-dark-bare", "real")
    xdo("windowminimize", vc)

    for cmd, cls, desc, kind in (
        (["gnome-calculator"], "gnome-calculator", "calculator", "calc"),
        (["nautilus", "--new-window", HOME], "nautilus", "files, private home", "files"),
        (["xterm", "-T", "plainxterm"], None, "xterm, white background", "xterm"),
    ):
        for rep in range(2):
            c.instant(cmd, cls, desc, f"open-{kind}", name={"xterm": "plainxterm"}.get(kind))
    xdo("windowclose", editor)
    time.sleep(1)
    for rep in range(5):
        launch_ladder(c, ["gnome-text-editor", "--standalone", os.path.join(HOME, "banana.txt")], "banana", "ladder-editor")
        launch_ladder(c, ["gnome-calculator"], "Calculator", "ladder-calc")
        launch_ladder(c, [CHROME, "--no-sandbox", "--test-type", f"--user-data-dir={HOME}/chrome-ladder", "--no-first-run",
                          f"--app=file://{PAGES}/form.html"], "Habit test form", "ladder-chrome")
    print(f"corpus2 done: {c.n} items")


def pages3():
    """The page captures again: in corpus2 the window was resized after the page
    loaded and Chrome had not repainted the new strip on the right when it was
    captured. Here the window is opened at its final size and never resized."""
    machine()
    c = Corpus()
    titles = {"blank-white.html": "Blank white", "blank-black.html": "Blank black", "thin-line.html": "Thin line",
              "sparse-chart.html": "Sparse chart", "bar-chart.html": "Bar chart", "dark-sparse.html": "Dark sparse",
              "form.html": "Habit test form"}
    expects = {"blank-white.html": "blank", "blank-black.html": "blank", "thin-line.html": "real (one thin light-grey line)",
               "dark-sparse.html": "real (dark page, one dim line of text)"}
    for page, title in titles.items():
        chrome(f"file://{PAGES}/{page}", f"chrome3-{page}", "--test-type", "--window-size=1000,700",
               "--window-position=200,100", f"--app=file://{PAGES}/{page}")
        w = find(name=f"^{title}$")
        time.sleep(4)
        raise_(w)
        for i in range(3):
            c.shot(w, f"chrome app window: {page}", "page-" + page.split(".")[0], expects.get(page, "real"))
        xdo("windowclose", w)
        time.sleep(1)
    print(f"pages3 done: {c.n} items")


if __name__ == "__main__":
    {"big": big, "corpus": corpus2, "pages": pages3}.get(sys.argv[3] if len(sys.argv) > 3 else "", main)()
