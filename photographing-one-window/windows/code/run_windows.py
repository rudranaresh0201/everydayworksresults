"""photographing-one-window, Windows runner (the twin of run_linux.py).

    python -I run_windows.py OUT situations|speed|stream|corpus|all

The capture tool (../capture) times itself; this script only arranges windows.
Targets are windows this script starts: Notepad with BANANA 42 (zoomed to 500%),
Chrome/VS Code with fresh, empty profiles, and a red Tk window as the cover.
Notepad 900x600 at (100,100), as on Linux (900x600 editor).
"""
import glob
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

CAPTURE = os.path.join(ROOT, "capture", "target", "release", "capture.exe")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CODE = os.path.join(os.environ["LOCALAPPDATA"], r"Programs\Microsoft VS Code\Code.exe")
PAGES = os.path.join(ROOT, "pages-pow")
TMP = os.path.join(os.environ["TEMP"], "pow-run")
PY = sys.executable
NOTEPAD_RECT = (100, 100, 900, 600)


def page(name):
    return "file:///" + os.path.join(PAGES, name).replace("\\", "/")


def cap(*args, timeout=60):
    r = subprocess.run([CAPTURE, *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    lines = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    dev = [json.loads(l) for l in r.stderr.splitlines() if l.startswith("{")]
    if dev:
        for l in lines:
            l.update(dev[0])
    if not lines:
        lines = [{"ok": False, "err": (r.stderr.strip().splitlines() or ["no output"])[-1]}]
    return lines


def jl(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


# ---------------------------------------------------------------- the actors
def notepad(text, name, zoom_steps=40):
    os.makedirs(TMP, exist_ok=True)
    f = os.path.join(TMP, name)
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(text)
    before = set(wh.windows())
    subprocess.Popen(["notepad.exe", f])
    h = wh.wait_window(title_has=name, timeout=30)
    time.sleep(1.5)
    wh.place(h, *NOTEPAD_RECT)
    wh.foreground(h)
    time.sleep(0.5)
    for _ in range(zoom_steps):  # Ctrl+Plus: 10% per step, Notepad stops at 500%
        wh.press(wh.VK["OEM_PLUS"], (wh.VK["CTRL"],))
        time.sleep(0.03)
    wh.press(wh.VK["END"], (wh.VK["CTRL"],))  # caret to the end, nothing selected
    time.sleep(1)
    return h


def close_notepad(h):
    """Close our tab (Ctrl+W) so it is not restored into the user's next Notepad session, then the window."""
    if not h:
        return
    wh.foreground(h)
    wh.press(wh.VK["W"], (wh.VK["CTRL"],))
    time.sleep(1)
    if wh.find(pid=wh.pid_of(h)) == h:
        wh.close(h)
        time.sleep(1)


class Cover:
    def __init__(self, color, x, y, w, h, title):
        self.p = subprocess.Popen([PY, "-I", os.path.join(HERE, "cover.py"), color, str(x), str(y), str(w), str(h), title])
        self.h = wh.wait_window(title_has=title, timeout=20)
        time.sleep(0.5)
        wh.foreground(self.h)
        time.sleep(0.8)

    def close(self):
        self.p.kill()
        time.sleep(0.5)


class Chromium:
    def __init__(self, url, title, size=(900, 600), pos=(100, 100), app=True, flag=False, maximise=False, exe=CHROME):
        self.prof = os.path.join(TMP, f"chrome-prof-{int(time.time() * 1000)}")
        args = [exe, f"--user-data-dir={self.prof}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                f"--window-position={pos[0]},{pos[1]}", f"--window-size={size[0]},{size[1]}"]
        args += [f"--app={url}"] if app else ["--new-window", url]
        self.p = subprocess.Popen(args)
        self.h = wh.wait_window(title_has=title, timeout=60)
        time.sleep(3)
        if maximise:
            wh.maximize(self.h)
            time.sleep(1.5)
        wh.foreground(self.h)
        time.sleep(0.5)

    def close(self):
        ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(self.prof)}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
        subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)
        time.sleep(1.5)
        shutil.rmtree(self.prof, ignore_errors=True)


class VSCode:
    def __init__(self, pos=(100, 100), size=(900, 600)):
        self.prof = os.path.join(TMP, f"code-prof-{int(time.time() * 1000)}")
        ws = os.path.join(TMP, "pow-vscode-ws")
        os.makedirs(ws, exist_ok=True)
        os.makedirs(os.path.join(self.prof, "User"), exist_ok=True)
        with open(os.path.join(self.prof, "User", "settings.json"), "w") as f:
            json.dump({"workbench.startupEditor": "none", "telemetry.telemetryLevel": "off", "update.mode": "none",
                       "workbench.colorTheme": "Default Dark Modern"}, f)
        self.p = subprocess.Popen([CODE, "--user-data-dir", self.prof, "--extensions-dir", self.prof + "-ext",
                                   "--disable-workspace-trust", "--new-window", ws])
        self.h = wh.wait_window(title_has="pow-vscode-ws", timeout=60)
        time.sleep(6)
        wh.place(self.h, *pos, *size)
        wh.foreground(self.h)
        time.sleep(1.5)

    def close(self):
        ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(self.prof)}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
        subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)
        time.sleep(1.5)
        shutil.rmtree(self.prof, ignore_errors=True)
        shutil.rmtree(self.prof + "-ext", ignore_errors=True)


def new_desktop():
    """Win+Ctrl+D: a new virtual desktop, switched to. Everything already open stays on the old one."""
    wh.key(wh.VK["LWIN"]); wh.key(wh.VK["CTRL"]); wh.key(wh.VK["D"])
    wh.key(wh.VK["D"], up=True); wh.key(wh.VK["CTRL"], up=True); wh.key(wh.VK["LWIN"], up=True)
    time.sleep(2.0)


def close_desktop():
    """Win+Ctrl+F4: close the current virtual desktop (back to the first)."""
    wh.key(wh.VK["LWIN"]); wh.key(wh.VK["CTRL"]); wh.key(wh.VK["F4"])
    wh.key(wh.VK["F4"], up=True); wh.key(wh.VK["CTRL"], up=True); wh.key(wh.VK["LWIN"], up=True)
    time.sleep(2.0)


# ---------------------------------------------------------------- task 3 (+ Q5)
METHODS = ["wgc", "screen", "printfull", "print"]


def situations(out):
    d = os.path.join(out, "situations")
    os.makedirs(d, exist_ok=True)
    log = os.path.join(d, "situations.jsonl")
    targets = []
    np_h = notepad("BANANA 42", "banana.txt")
    targets.append(("notepad", np_h))
    ch = Chromium(page("form.html"), "Habit test form", size=(900, 600), pos=(1000, 100), app=False)
    targets.append(("chrome", ch.h))
    vc = VSCode(pos=(1000, 400), size=(900, 600))
    targets.append(("vscode", vc.h))
    try:
        for name, h in targets:
            def run(sit, n=10):
                for m in METHODS:
                    for i in range(n):
                        f = os.path.join(d, f"{name}-{sit}-{m}-{i:02d}.png") if i < 2 else None
                        args = ["shot", "--hwnd", h, "--method", m] + (["--out", f] if f else [])
                        for r in cap(*args):
                            r.update(target=name, situation=sit, rep=i)
                            jl(log, r)
            n = 10 if name == "notepad" else 3
            wh.foreground(h)
            time.sleep(1)
            run("a-visible", n)
            if name == "notepad":
                x, y, w, hh = NOTEPAD_RECT
                c = Cover("red", x + w // 2, y - 20, w, hh + 40, "RED COVER")
                run("b-half-covered", n)
                c.close()
            # (c) fully covered: a maximised Chrome with the bar chart (Linux used the same)
            cov = Chromium(page("bar-chart.html"), "Bar chart", app=True, maximise=True)
            run("c-fully-covered", n)
            cov.close()
            if name == "notepad":
                wh.minimize(h)
                time.sleep(1.5)
                run("d-minimised", n)
                wh.restore(h)
                time.sleep(1.5)
                wh.foreground(h)
                time.sleep(1)
                new_desktop()
                run("e-other-desktop", n)
                close_desktop()
                wh.foreground(h)
                time.sleep(1)
                run("f-restored", 3)
    finally:
        ch.close()
        vc.close()
        close_notepad(np_h)


# ---------------------------------------------------------------- task 4
def speed(out):
    log = os.path.join(out, "speed.jsonl")
    np_h = notepad("BANANA 42", "banana.txt")
    try:
        for m in ["wgc", "screen", "printfull"]:
            for rep in range(10):  # cold: a new process each time
                for r in cap("shot", "--hwnd", np_h, "--method", m):
                    r.update(window="notepad 900x600", rep=rep)
                    jl(log, r)
            for r in cap("shot", "--hwnd", np_h, "--method", m, "--n", "51"):  # warm: 50 after the first
                r.update(window="notepad 900x600", rep="warm-run")
                jl(log, r)
    finally:
        close_notepad(np_h)
    big = Chromium(page("bar-chart.html"), "Bar chart", app=False, maximise=True)
    try:
        for m in ["wgc", "screen", "printfull"]:
            for rep in range(10):
                for r in cap("shot", "--hwnd", big.h, "--method", m, *(["--out", os.path.join(out, "speed-chrome-max.png")] if rep == 0 and m == "wgc" else [])):
                    r.update(window="chrome maximised", rep=rep)
                    jl(log, r)
            for r in cap("shot", "--hwnd", big.h, "--method", m, "--n", "51"):
                r.update(window="chrome maximised", rep="warm-run")
                jl(log, r)
    finally:
        big.close()


# ---------------------------------------------------------------- task 5
def stream_one(out, name, h, during=None, secs=30):
    d = os.path.join(out, "stream", name)
    shutil.rmtree(d, ignore_errors=True)
    p = subprocess.Popen([CAPTURE, "stream", "--hwnd", str(h), "--secs", str(secs), "--every-ms", "500", "--dir", d],
                         stdout=subprocess.PIPE, text=True, encoding="utf-8")
    first = p.stdout.readline()
    t0 = time.monotonic()
    # Drain the tool's stdout while `during` runs: a full pipe (4 KB, ~20 lines)
    # would block the tool's println! and stall the stream (the first run's fault).
    import threading
    chunks = []
    reader = threading.Thread(target=lambda: chunks.append(p.stdout.read()))
    reader.start()
    events = []
    if during:
        events = during(t0)
    p.wait()
    reader.join()
    rest = "".join(chunks)
    with open(os.path.join(out, "stream", f"{name}.jsonl"), "w", encoding="utf-8") as f:
        for l in (first + rest).splitlines():
            if l.startswith('{"i"'):
                f.write(l + "\n")
    with open(os.path.join(out, "stream", f"{name}-events.json"), "w") as f:
        json.dump(events, f)


def streams(out, only=None):
    os.makedirs(os.path.join(out, "stream"), exist_ok=True)
    want = lambda k: only is None or k in only
    np_h = notepad("BANANA 42", "banana.txt") if want("1") else None
    try:
        # 1. untouched editor; plus the yellow-border check: the screen while capturing
        def border_check(t0):
            time.sleep(3)
            # whole-screen picture while the stream runs: is the yellow border on screen?
            shot = os.path.join(out, "stream", "border-screen-while-capturing.png")
            subprocess.run([CAPTURE, "shot", "--hwnd", str(ctypes_desktop()), "--method", "screen", "--out", shot], capture_output=True)
            return [{"t": round(time.monotonic() - t0, 2), "what": "screen picture taken", "file": os.path.basename(shot)}]
        if want("1"):
            stream_one(out, "1-notepad-untouched", np_h, border_check)
    finally:
        close_notepad(np_h)
    sw = Chromium(page("stopwatch.html"), "Stopwatch", size=(800, 400), pos=(100, 100), app=True)
    try:
        if want("2"):
            stream_one(out, "2-stopwatch-visible", sw.h)

        def covered(t0):
            c = Cover("red", 0, 0, *wh.screen_size(), "RED FULL COVER")
            time.sleep(29)
            c.close()
            return [{"t": 0, "what": "fully covered by a red screen-size window"}]
        if want("2b"):
            stream_one(out, "2b-stopwatch-covered", sw.h, covered)

        def other_desktop(t0):
            time.sleep(2.0)
            new_desktop()
            ev = [{"t": round(time.monotonic() - t0, 2), "what": "switched to a new virtual desktop"}]
            time.sleep(max(0, 28 - (time.monotonic() - t0)))
            close_desktop()
            ev.append({"t": round(time.monotonic() - t0, 2), "what": "closed it (back to the first desktop)"})
            return ev
        if want("3"):
            stream_one(out, "3-stopwatch-other-desktop", sw.h, other_desktop, secs=32)
        wh.foreground(sw.h)
        time.sleep(1)

        def minimised(t0):
            time.sleep(2.0)
            wh.minimize(sw.h)
            ev = [{"t": round(time.monotonic() - t0, 2), "what": "minimised"}]
            time.sleep(max(0, 26 - (time.monotonic() - t0)))
            wh.restore(sw.h)
            ev.append({"t": round(time.monotonic() - t0, 2), "what": "restored"})
            return ev
        if want("4"):
            stream_one(out, "4-stopwatch-minimised", sw.h, minimised)
    finally:
        sw.close()


def ctypes_desktop():
    return wh.user32.GetDesktopWindow()


# ---------------------------------------------------------------- task 6
def corpus(out):
    d = os.path.join(out, "corpus")
    os.makedirs(d, exist_ok=True)
    log = os.path.join(d, "corpus.jsonl")
    n = [0]

    def shot(h, kind, desc, expect, k=3):
        for _ in range(k):
            f = os.path.join(d, f"{n[0]:03d}-{kind}.png")
            n[0] += 1
            for r in cap("shot", "--hwnd", h, "--method", "wgc", "--out", f):
                r.update(kind=kind, desc=desc, expect=expect)
                jl(log, r)
            time.sleep(0.3)

    # synthetic blanks
    from PIL import Image
    for kind, col in [("synthetic-black", (0, 0, 0)), ("synthetic-white", (255, 255, 255)), ("synthetic-1e1e1e", (30, 30, 30))]:
        f = os.path.join(d, f"{n[0]:03d}-{kind}.png")
        n[0] += 1
        Image.new("RGB", (900, 600), col).save(f)
        jl(log, {"ok": True, "file": f, "kind": kind, "desc": f"synthetic {kind[10:]} PNG", "expect": "blank", "method": "synthetic"})
    # Chrome app windows with the Linux pages (opened at their final size, no resize)
    for name, title, expect, desc in [
        ("blank-white.html", "Blank white", "blank", "blank white page"),
        ("blank-black.html", "Blank black", "blank", "blank black page"),
        ("dark-sparse.html", "Dark sparse", "real", "dark page, one dim line of text"),
        ("thin-line.html", "Thin line", "real", "white page, one 1-px light-grey line"),
        ("sparse-chart.html", "Sparse chart", "real", "sparse line chart"),
        ("bar-chart.html", "Bar chart", "real", "bar chart"),
        ("form.html", "Habit test form", "real", "the form page"),
    ]:
        c = Chromium(page(name), title, size=(900, 600), app=True)
        shot(c.h, "page-" + name[:-5], desc, expect)
        c.close()
    h = notepad("BANANA 42", "banana.txt")
    shot(h, "notepad-banana", "Notepad, BANANA 42 at 500%", "real")
    close_notepad(h)
    h = notepad("", "empty.txt", zoom_steps=0)
    shot(h, "notepad-empty", "Notepad, empty document", "real")
    close_notepad(h)
    v = VSCode()
    shot(v.h, "vscode-dark", "VS Code, Dark Modern, nothing open", "real")
    v.close()
    subprocess.Popen(["calc.exe"])
    ch = wh.wait_window(title_has="Calculator", timeout=20)
    time.sleep(2)
    wh.place(ch, 100, 100, 700, 900)
    wh.foreground(ch)
    time.sleep(1)
    shot(ch, "calc", "Calculator", "real")
    wh.close(ch)
    time.sleep(2)
    # typing one letter: before/after pairs at 100% and at 500%
    for zoom, label in [(0, "type-100pct"), (40, "type-500pct")]:
        text = "The quick brown fox jumps over the lazy dog. " * 3 if zoom == 0 else "BANANA 42"
        h = notepad(text, f"{label}.txt", zoom_steps=zoom)
        for i in range(10):
            fb = os.path.join(d, f"{label}-{i:02d}-before.png")
            fa = os.path.join(d, f"{label}-{i:02d}-after.png")
            rb = cap("shot", "--hwnd", h, "--method", "wgc", "--out", fb)[0]
            wh.type_text("x")
            time.sleep(0.6)
            ra = cap("shot", "--hwnd", h, "--method", "wgc", "--out", fa)[0]
            jl(log, {"pair": label, "i": i, "before": fb, "after": fa, "ok": rb.get("ok") and ra.get("ok")})
        # save our temp file (Ctrl+S), so closing the tab raises no "save changes?" prompt
        wh.press(wh.VK["S"], (wh.VK["CTRL"],))
        time.sleep(1)
        close_notepad(h)
        time.sleep(1)
    # launch ladders: from the moment the window exists, every 50 ms for 2 s
    for app, cmd, title in [("calc", ["calc.exe"], "Calculator"), ("notepad", ["notepad.exe", os.path.join(TMP, "ladder.txt")], "ladder.txt"),
                            ("chrome", None, "Blank white")]:
        for rep in range(5):
            ld = os.path.join(out, "ladders", f"{app}-{rep}")
            shutil.rmtree(ld, ignore_errors=True)
            lp = subprocess.Popen([CAPTURE, "ladder", "--title", title, "--secs", "2", "--every-ms", "50", "--dir", ld],
                                  stdout=subprocess.PIPE, text=True)
            lp.stdout.readline()
            if app == "notepad":
                open(os.path.join(TMP, "ladder.txt"), "w").write("ladder\n")
            if cmd:
                subprocess.Popen(cmd)
                c = None
            else:
                c = Chromium(page("blank-white.html"), "Blank white", size=(900, 600), app=True)
            rest = lp.stdout.read()
            lp.wait()
            with open(os.path.join(ld, "frames.jsonl"), "w") as f:
                f.write(rest)
            time.sleep(1)
            if c:
                c.close()
            else:
                h = wh.find(title_has=title)
                if app == "notepad":
                    close_notepad(h)
                elif h:
                    wh.close(h)
            time.sleep(2)


if __name__ == "__main__":
    out, what = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "machine-A-win.txt"), "w") as f:
        f.write(f"label: A-win\n{time.strftime('%Y-%m-%dT%H:%M:%S%z')}\npower: {'AC' if wh.on_ac() else 'BATTERY'}\n"
                f"screen (physical): {wh.screen_size()}\n")
    steps = {"situations": situations, "speed": speed, "stream": streams, "corpus": corpus}
    for s in (steps if what == "all" else [what]):
        print("==", s, flush=True)
        if s == "stream" and len(sys.argv) > 3:
            streams(out, sys.argv[3].split(","))
        else:
            steps[s](out)
    print("FINISHED", flush=True)
