"""how-the-screen-changes-after-a-click, Linux, unattended. Run in YOUR account:

    python3 -I run_linux.py OUTDIR LABEL [actions|ambient|all]

Starts its own private display (./xs start 41: Xvfb + Openbox, own D-Bus and
AT-SPI bus, accessibility setting on), opens the apps, and for each of the
seven test actions, 5 times:

  1. starts the event logger   (dumper events: AT-SPI object:/window:/focus:/document:)
  2. starts the poller          (dumper poll: whole app tree every 50 ms, 6 s)
  3. ~0.6 s later does the action with xdotool (real X input through XTEST),
     recording the action time on time.monotonic (= CLOCK_MONOTONIC, the clock
     both Rust tools print), then waits for both tools to finish
  4. undoes the action and waits 2 s

Then (ambient) each app is left untouched for 30 s: poll every 500 ms + events.
Nothing is computed here; analyze.py does all of it from the raw files.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
XS = os.path.join(HERE, "xs")
DUMPER = os.path.join(HERE, "dumper/target/release/dumper")
N = "41"
HOME = f"/var/tmp/xs-{N}/home"
OUT = os.path.join(sys.argv[1], sys.argv[2])
WHAT = sys.argv[3] if len(sys.argv) > 3 else "all"
REPS = 5


def run(*cmd, check=False, timeout=60):
    return subprocess.run([XS, "run", N, *cmd], capture_output=True, text=True, timeout=timeout, check=check).stdout.strip()


def spawn(*cmd):
    log = open(os.path.join(OUT, "apps.log"), "a")
    return subprocess.Popen([XS, "run", N, *cmd], stdout=log, stderr=log)


def xdo(*a):
    return run("xdotool", *a)


def win(title, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        ids = xdo("search", "--onlyvisible", "--name", title).split()
        if ids:
            return ids[-1]
        time.sleep(0.2)
    return None


def activate(w):
    xdo("windowactivate", "--sync", w)
    time.sleep(0.6)


def where(app, name, role=None):
    # WHERE_OFFSET: see where.py. Set by the "rerun" mode for the two header-button actions.
    xy = run("env", f"WHERE_OFFSET={os.environ.get('WHERE_OFFSET', '0,0')}", "python3", "-I",
             os.path.join(HERE, "where.py"), app, name, *([role] if role else []))
    return xy.split() if xy else None


def machine():
    os.makedirs(OUT, exist_ok=True)
    ac = open(sorted(__import__("glob").glob("/sys/class/power_supply/AC*/online"))[0]).read().strip()
    info = [f"label: {sys.argv[2]}", time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            subprocess.run(["lsb_release", "-ds"], capture_output=True, text=True).stdout.strip(),
            os.uname().release,
            "session: private Xvfb :41 1920x1080 + Openbox (no compositor), own D-Bus + AT-SPI bus, toolkit-accessibility=true, animations on",
            subprocess.run(["sh", "-c", "lscpu | grep 'Model name'; free -m | head -2"], capture_output=True, text=True).stdout.strip(),
            f"power: AC={ac} profile={subprocess.run(['powerprofilesctl', 'get'], capture_output=True, text=True).stdout.strip()}",
            subprocess.run(["sh", "-c", "for p in gnome-text-editor gnome-calculator nautilus gnome-control-center libgtk-4-1 at-spi2-core; do echo $p $(dpkg-query -W -f '${Version}' $p); done"],
                           capture_output=True, text=True).stdout.strip(),
            f"dumper: {subprocess.run(['sh', '-c', f'sha256sum {DUMPER} | cut -c1-16'], capture_output=True, text=True).stdout.strip()}"]
    open(os.path.join(OUT, "machine.txt"), "w").write("\n".join(info) + "\n")
    print("\n".join(info), flush=True)


def observe(app, d, do, poll_secs=6.0, every_ms=50, lead=0.6):
    """Logger + poller around one action. `do` is called at the action moment."""
    os.makedirs(d, exist_ok=True)
    ev = subprocess.Popen([XS, "run", N, DUMPER, "events", "--app", app, "--secs", str(poll_secs + 2)],
                          stdout=open(os.path.join(d, "events.jsonl"), "w"), stderr=subprocess.DEVNULL)
    time.sleep(0.8)  # the logger registers with the registry before anything happens
    po = subprocess.Popen([XS, "run", N, DUMPER, "poll", "--app", app, "--every-ms", str(every_ms), "--secs", str(poll_secs),
                           "--out", os.path.join(d, "poll.jsonl.gz")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    po.stdout.readline()  # {"ready":...}: the first walk starts right after this
    time.sleep(lead)
    meta = {"app": app}
    if do is not None:
        # CLOCK: the action time, CLOCK_MONOTONIC ms, taken just before xdotool runs
        meta["action_mono_ms"] = time.monotonic() * 1000
        do()
        meta["action_done_mono_ms"] = time.monotonic() * 1000
    po.wait()
    ev.wait()
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))


def main():
    machine()
    subprocess.run([XS, "stop", N])
    subprocess.run([XS, "start", N, "a11y-on"], check=True)
    # fixtures: an editor document, a Documents folder with a 30-item subfolder
    os.makedirs(f"{HOME}/Documents/Big", exist_ok=True)
    for i in range(30):
        open(f"{HOME}/Documents/Big/item-{i:02}.txt", "w").write("x\n")
    for n in ("Archive", "Notes", "Reports"):
        os.makedirs(f"{HOME}/Documents/{n}", exist_ok=True)
    open(f"{HOME}/notes.txt", "w").write("Quarterly notes\nSecond line\n")
    run("gsettings", "set", "org.gnome.TextEditor", "restore-session", "false")

    # GDK_DEBUG=no-portals: the Save As dialog is then the editor's own window
    # (with the portal it is a window of xdg-desktop-portal-gtk, a different app).
    spawn("env", "GDK_DEBUG=no-portals", "gnome-text-editor", "--standalone", f"{HOME}/notes.txt")
    spawn("gnome-calculator")
    spawn("nautilus", "--new-window", f"{HOME}/Documents")
    spawn("env", "XDG_CURRENT_DESKTOP=GNOME", "gnome-control-center", "mouse")
    wins = {"editor": win("notes"), "calc": win("Calculator"), "files": win("Documents"), "settings": win("Settings|Mouse")}
    print("windows:", wins, flush=True)
    for k, w in wins.items():
        if w:
            xdo("windowsize", w, "1100", "800")
            xdo("windowmove", w, "0", "0")
    time.sleep(2)
    json.dump(wins, open(os.path.join(OUT, "windows.json"), "w"))

    tab_app, tab_win = ("gnome-control-center", wins["settings"]) if wins["settings"] else ("nautilus", wins["files"])
    # name: (window, app bus-name filter, prepare (not timed), action, undo)
    actions = {
        "type-letter": (wins["editor"], "gnome-text-editor", None, lambda: xdo("type", "a"), lambda: xdo("key", "BackSpace")),
        "calc-press-7": (wins["calc"], "gnome-calculator", None, None, lambda: xdo("key", "Escape")),
        "open-menu": (wins["editor"], "gnome-text-editor", None, None, lambda: xdo("key", "Escape")),
        "open-dialog": (wins["editor"], "gnome-text-editor", None, lambda: xdo("key", "ctrl+shift+s"), lambda: xdo("key", "Escape")),
        "navigate-folder": (wins["files"], "nautilus", None, None, lambda: xdo("key", "alt+Up")),
        "hover-tooltip": (wins["editor"], "gnome-text-editor", lambda: xdo("mousemove", "1500", "1000"), None,
                          lambda: xdo("mousemove", "1500", "1000")),
        "tab-focus": (tab_win, tab_app, None, lambda: xdo("key", "Tab"), lambda: xdo("key", "shift+Tab")),
    }
    if WHAT == "rerun":  # the two actions whose 34-px target was missed in the first run
        os.environ["WHERE_OFFSET"] = "17,16"
        actions = {k: v for k, v in actions.items() if k in ("open-menu", "hover-tooltip")}
    if WHAT in ("actions", "all", "rerun"):
        for name, (w, app, prep, act, undo) in actions.items():
            if w is None:
                print(f"{name}: window missing, skipped", flush=True)
                continue
            for rep in range(REPS):
                activate(w)
                if prep:
                    prep()
                    time.sleep(1)
                # positions are looked up BEFORE the action (not timed); the click itself is one xdotool call
                if name == "calc-press-7":
                    xy = where(app, "7", "button")
                    act = lambda xy=xy: xdo("mousemove", *xy, "click", "1")
                elif name == "open-menu":
                    xy = where(app, "Main Menu")
                    act = lambda xy=xy: xdo("mousemove", *xy, "click", "1")
                elif name == "navigate-folder":
                    xy = where(app, "Big")
                    act = lambda xy=xy: xdo("mousemove", *xy, "click", "--repeat", "2", "--delay", "80", "1")
                elif name == "hover-tooltip":
                    xy = where(app, "New Tab")
                    act = lambda xy=xy: xdo("mousemove", *xy)
                if act is None or (name in ("calc-press-7", "open-menu", "navigate-folder", "hover-tooltip") and not xy):
                    print(f"{name} rep {rep}: target not found, skipped", flush=True)
                    continue
                observe(app, os.path.join(OUT, "reps", f"{name}-{rep}"), act)
                undo()
                time.sleep(2)
                print(f"{name} rep {rep} done", flush=True)

    if WHAT in ("ambient", "all"):
        for k, app in (("editor", "gnome-text-editor"), ("calc", "gnome-calculator"), ("files", "nautilus"),
                       ("settings", "gnome-control-center")):
            if wins.get(k):
                activate(wins[k])
                xdo("mousemove", "1500", "1000")
                time.sleep(2)
                observe(app, os.path.join(OUT, "ambient", k), None, poll_secs=30, every_ms=500, lead=0)
                print(f"ambient {k} done", flush=True)
    subprocess.run([XS, "stop", N])
    print("ALL DONE", flush=True)


def diffbench():
    """Task 6: snapshot windows of ~200, ~2,000 and 10,000+ nodes twice (before and
    after pressing End, which scrolls and changes many nodes' states), then time
    the Rust diff on each pair, 100 runs after a warm-up."""
    chrome = "/var/tmp/xp-apps/chrome/opt/google/chrome/chrome"
    subprocess.run([XS, "stop", N])
    subprocess.run([XS, "start", N, "a11y-on"], check=True)
    d = os.path.join(OUT, "diffbench")
    os.makedirs(d, exist_ok=True)
    targets = [("calculator", ["gnome-calculator"], "Calculator", "gnome-calculator"),
               ("chrome 400-row table", [chrome, "--no-sandbox", "--test-type", "--force-renderer-accessibility",
                                         f"--user-data-dir={HOME}/c1", "--no-first-run", f"--app=file://{HERE}/pages/midtable.html"],
                "Mid table", "chrome"),
               ("chrome 2,500-row table", [chrome, "--no-sandbox", "--test-type", "--force-renderer-accessibility",
                                           f"--user-data-dir={HOME}/c2", "--no-first-run", f"--app=file://{HERE}/pages/bigtable.html"],
                "Big table", "chrome")]
    with open(os.path.join(OUT, "diffbench.jsonl"), "w") as log:
        for label, cmd, title, app in targets:
            p = spawn(*cmd)
            w = win(title, timeout=60)
            time.sleep(8)
            activate(w)
            files = []
            for k, key in ((0, None), (1, "End")):
                if key:
                    xdo("key", key)
                    time.sleep(2)
                f = os.path.join(d, f"{app}-{k}.jsonl.gz")
                subprocess.run([XS, "run", N, DUMPER, "poll", "--app", app, "--every-ms", "0", "--secs", "0.01", "--out", f],
                               capture_output=True, timeout=600)
                files.append(f)
            for pair, (a, b) in (("same window read twice", (files[0], files[0])), ("before / after pressing End", (files[0], files[1]))):
                r = subprocess.run([DUMPER, "diffbench", "--a", a, "--b", b, "--runs", "100"], capture_output=True, text=True)
                j = json.loads(r.stdout)
                j["label"] = f"{label}: {pair}"
                log.write(json.dumps(j) + "\n")
                print(j, flush=True)
            p.terminate()
            time.sleep(2)
    subprocess.run([XS, "stop", N])


if __name__ == "__main__":
    diffbench() if WHAT == "diffbench" else main()
