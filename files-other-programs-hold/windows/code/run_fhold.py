"""Driver for files-other-programs-hold on Windows.

  python run_fhold.py machine        versions, which apps exist, where Documents really is, OneDrive?   (safe)
  python run_fhold.py setup          makes the test files in Documents\\fhold-test                     (safe)
  python run_fhold.py apps [reps]    Task 3: open / clean close / reopen / forced quit, probe after each  (takes the screen)
  python run_fhold.py saves          Task 4.2: 5 saves with a change + 3 without, per app               (takes the screen and keyboard)
  python run_fhold.py granularity    2,000 writes, how many distinct last-write times on NTFS             (safe)
  python run_fhold.py noise [mins]   Task 4.1: probe every 1 s while idle, then write and probe every 20 ms for 30 s (leave the machine alone)
  python run_fhold.py cost           Q6: lookup time at the natural process count, ~300 and ~600         (starts idle processes, then stops them)
  python run_fhold.py online         Task 4.3: NEEDS THE PERSON. OneDrive placeholder read online and offline

Results: out/<stage>.jsonl. Probe output is the Rust holders.exe; build it first:
  cargo build --release --manifest-path holders/Cargo.toml

Before `apps` and `saves`: close Notepad, LibreOffice, Excel and Word, and any VS Code window.
The script refuses to start otherwise, because it force-quits them by name. VS Code runs with a
private profile in .\\vscode-data so your own VS Code settings are not touched. Notepad's saved tabs
(TabState, WindowState) are moved aside during the run and put back at the end.
"""
import json
import os
import shutil
import subprocess
import sys
import time

import psutil

import wapps as A
import winput as wi

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "holders", "target", "release", "holders.exe")
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
DOCS = A.known_folder("Documents")
TEST = os.path.join(DOCS, "fhold-test")
NAMES = ["a", "quarterly_expense_report"]
NOTEPAD_STATE = os.path.expandvars(r"%LOCALAPPDATA%\Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")
APP_IMAGES = {"libreoffice": ["soffice.bin", "soffice.exe"], "notepad": ["notepad.exe"], "vscode": ["code.exe"],
              "excel": ["excel.exe"], "word": ["winword.exe"]}


def write(stage, row):
    row["stage"] = stage
    row["when"] = time.strftime("%Y-%m-%d %H:%M:%S")
    s = A.tilde(json.dumps(row))
    with open(os.path.join(OUT, f"{stage}.jsonl"), "a") as f:
        f.write(s + "\n")
    print(s[:300])


def probe(path, share=True):
    args = [PROBE, "probe", path] + ([] if share else ["--no-share"])
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"error": r.stderr.strip() or r.stdout.strip()}


def apps_available():
    have = {"libreoffice": A.libreoffice(), "notepad": shutil.which("notepad.exe"), "vscode": A.vscode(),
            "excel": A.app_path("excel.exe"), "word": A.app_path("winword.exe")}
    skip = set(filter(None, os.environ.get("FHOLD_SKIP", "").split(",")))  # e.g. FHOLD_SKIP=vscode (added on Windows)
    return {k: v for k, v in have.items() if v and k not in skip}


# which files each app opens (brief's Task 3 table)
PLAN = {"excel": ["xlsx", "csv"], "word": ["docx"], "libreoffice": ["xlsx"], "notepad": ["csv"], "vscode": ["csv"]}


def launch(app, exe, path):
    if app == "vscode":
        data = os.path.join(HERE, "vscode-data")
        return subprocess.Popen([exe, "--user-data-dir", os.path.join(data, "user"), "--extensions-dir", os.path.join(data, "ext"),
                                 "--disable-workspace-trust", "--skip-welcome", "--new-window", path])
    if app == "libreoffice":
        return subprocess.Popen([exe, "--nologo", "--norestore", path])
    return subprocess.Popen([exe, path])


def kill_app(app):
    """Forced quit of the test copy. For VS Code: only processes that did not exist at start."""
    if app == "vscode":
        out = []
        for p in A.running(APP_IMAGES["vscode"]):
            if p not in PERSON_VSCODE:
                try:
                    psutil.Process(p).kill()
                    out.append(p)
                except psutil.Error:
                    pass
        return out
    return A.kill_tree(APP_IMAGES[app])


def window_for(app, path, timeout=40):
    return A.find_window(os.path.basename(path), APP_IMAGES[app] + (["notepad.exe"] if app == "notepad" else []), timeout)


PERSON_VSCODE = set(A.running(["code.exe"]))  # added on Windows: the Claude terminal lives in the person's own VS Code


def guard():
    busy = {a: A.running(i) for a, i in APP_IMAGES.items() if a != "vscode"}
    busy = {a: p for a, p in busy.items() if p}
    if busy:
        raise SystemExit(f"close these first (they are force-quit by name during the run): {sorted(busy)}")
    print(f"VS Code: {len(PERSON_VSCODE)} existing process(es) are left alone; only the test copy's own processes are closed")


class NotepadAside:
    """Win11 Notepad reopens its tabs after a forced quit. Move its saved state aside, put it back after."""

    def __enter__(self):
        self.moved = []
        for d in ("TabState", "WindowState"):
            p = os.path.join(NOTEPAD_STATE, d)
            if os.path.isdir(p + ".fhold-aside"):  # an aborted earlier run left the person's state parked: put it back first
                shutil.rmtree(p, ignore_errors=True)
                os.rename(p + ".fhold-aside", p)
            if os.path.isdir(p):
                os.rename(p, p + ".fhold-aside")
                self.moved.append(p)
        return self

    def __exit__(self, *exc):
        A.kill_tree(APP_IMAGES["notepad"])
        time.sleep(1)
        for p in self.moved:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)  # what the test run left, not the person's tabs
            os.rename(p + ".fhold-aside", p)


def machine():
    have = apps_available()
    onedrive = os.environ.get("OneDrive")
    write("machine", {"apps": {k: A.version_of(v) for k, v in have.items()}, "documents": DOCS,
                      "documents_in_onedrive": bool(onedrive and DOCS.lower().startswith(onedrive.lower())),
                      "onedrive_folder": onedrive, "onedrive_running": bool(A.running(["OneDrive.exe"])),
                      "dropbox_running": bool(A.running(["Dropbox.exe"])), "processes": len(psutil.pids()),
                      "fs": subprocess.run(["fsutil", "fsinfo", "volumeinfo", DOCS[:3]], capture_output=True, text=True).stdout.count("NTFS") > 0,
                      "av": subprocess.run(["powershell", "-NoProfile", "-Command",
                                            "(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntivirusProduct).displayName -join ', '"],
                                           capture_output=True, text=True).stdout.strip()})


def setup():
    os.makedirs(TEST, exist_ok=True)
    lo = A.libreoffice()
    for n in NAMES:
        csv = os.path.join(TEST, f"{n}.csv")
        with open(csv, "w", newline="") as f:
            f.write("item,amount\ncoffee,3\nbus,2\n")
        txt = os.path.join(TEST, f"{n}.txt")
        with open(txt, "w") as f:
            f.write("A test document for files-other-programs-hold.\n")
        if lo:
            subprocess.run([lo, "--headless", "--convert-to", "xlsx", "--outdir", TEST, csv], timeout=120)
            subprocess.run([lo, "--headless", "--convert-to", "docx", "--outdir", TEST, txt], timeout=120)
        os.remove(txt)
    with open(os.path.join(TEST, "noise.txt"), "w") as f:
        f.write("noise test\n")
    write("setup", {"files": sorted(os.listdir(TEST))})


def clear_markers(path):
    """After a forced quit, remove the stale marker the app left (it was recorded first)."""
    d, n = os.path.split(path)
    removed = []
    for m in (f"~${n}", f"~${n[2:]}", f".~lock.{n}#"):
        p = os.path.join(d, m)
        if os.path.exists(p):
            os.remove(p)
            removed.append(m)
    return removed


def apps(reps=3):
    guard()
    have = apps_available()
    with NotepadAside():
        for app, exts in PLAN.items():
            if app not in have:
                write("apps", {"app": app, "skipped": "not installed"})
                continue
            for ext in exts:
                for n in NAMES:
                    path = os.path.join(TEST, f"{n}.{ext}")
                    if not os.path.exists(path):
                        write("apps", {"app": app, "file": f"{n}.{ext}", "skipped": "test file missing (run setup)"})
                        continue
                    for rep in range(reps):
                        row = {"app": app, "file": f"{n}.{ext}", "rep": rep}
                        row["before"] = probe(path)
                        launch(app, have[app], path)
                        h = window_for(app, path)
                        row["window_found"] = bool(h)
                        time.sleep(4)
                        row["open"] = probe(path)
                        if h:
                            A.close(h)
                            row["closed_window_gone"] = A.window_gone(h, 20)
                        time.sleep(3)
                        row["after_clean_close"] = probe(path)
                        row["still_running_after_close"] = [p for p in A.running(APP_IMAGES[app]) if not (app == "vscode" and p in PERSON_VSCODE)]
                        launch(app, have[app], path)
                        h = window_for(app, path)
                        time.sleep(4)
                        row["reopened"] = probe(path)
                        row["killed_pids"] = kill_app(app)
                        time.sleep(3)
                        row["after_forced_quit"] = probe(path)
                        row["stale_markers_removed"] = clear_markers(path)
                        write("apps", row)
                        kill_app(app)
                        time.sleep(2)


def facts(path):
    p = probe(path, share=False)
    return {k: p.get(k) for k in ("size", "mtime_ft", "ctime_ft", "file_index", "attrs")}


VK_CONTROL, VK_END, VK_RETURN, VK_HOME = 0x11, 0x23, 0x0D, 0x24


def do_save(app, h, change):
    if not A.force_foreground(h):
        return "not foreground"
    if change:
        if app == "libreoffice":
            wi.chord([VK_CONTROL, VK_HOME])  # A1
            wi.key(0x28)  # down: A2... always the same cell
            wi.type_ascii(str(int(time.time()) % 1000))
            wi.key(VK_RETURN)
        else:
            wi.chord([VK_CONTROL, VK_END])
            wi.type_ascii("x")
    q = wi.qpc()
    wi.chord([VK_CONTROL, ord("S")])
    time.sleep(1.5)
    fg = wi.u32.GetForegroundWindow()
    dialog = None
    if fg != h and A.pid_of(fg) in [A.pid_of(h)] + A.running(APP_IMAGES[app]):
        dialog = A.title(fg)  # LibreOffice: "Non-standard file format" box (empty title). It has no default
        if app == "libreoffice":  # button: Enter does nothing, Tab twice reaches "Use Excel 2007 Format" (found on Windows)
            time.sleep(0.5)
            wi.key(0x09)
            wi.key(0x09)
            time.sleep(0.3)
        wi.key(VK_RETURN)
        time.sleep(1.5)
    return {"q": q, "dialog": dialog}


def saves():
    guard()
    have = apps_available()
    todo = [(a, e) for a, exts in PLAN.items() if a in have for e in exts[:1]]
    if os.environ.get("SAVE_APPS"):
        todo = [t for t in todo if t[0] in os.environ["SAVE_APPS"].split(",")]
    with NotepadAside():
        for app, ext in todo:
            path = os.path.join(TEST, f"a.{ext}")
            launch(app, have[app], path)
            h = window_for(app, path)
            if not h:
                write("saves", {"app": app, "error": "no window"})
                continue
            time.sleep(4)
            for i in range(8):
                change = i < 5
                before = facts(path)
                r = do_save(app, h, change)
                time.sleep(3)
                after = facts(path)
                write("saves", {"app": app, "file": f"a.{ext}", "i": i, "changed_content": change, "save": r, "before": before, "after": after,
                                "size_changed": before["size"] != after["size"], "mtime_changed": before["mtime_ft"] != after["mtime_ft"],
                                "new_file_index": before["file_index"] != after["file_index"]})
            A.close(h)
            time.sleep(3)
            kill_app(app)
            clear_markers(path)
            time.sleep(2)


def granularity():
    p = os.path.join(TEST, "gran.txt")
    times = []
    for i in range(2000):
        with open(p, "a") as f:
            f.write("x")
        times.append(os.stat(p).st_mtime_ns)
    steps = sorted(b - a for a, b in zip(times, times[1:]) if b != a)
    write("granularity", {"writes": 2000, "distinct_mtimes": len(set(times)), "smallest_step_ns": steps[0] if steps else None,
                          "median_step_ns": steps[len(steps) // 2] if steps else None,
                          "note": "open-append-close each time; st_mtime_ns comes from the NTFS 100 ns FILETIME"})
    os.remove(p)


def noise(mins=10):
    path = os.path.join(TEST, "noise.txt")
    log = os.path.join(OUT, "noise-idle.raw.jsonl")
    with open(log, "w") as f:
        subprocess.run([PROBE, "loop", path, "1000", str(mins * 60)], stdout=f, timeout=mins * 60 + 120)
    idle = _summ(log)
    log2 = os.path.join(OUT, "noise-after-write.raw.jsonl")
    with open(log2, "w") as f:
        p = subprocess.Popen([PROBE, "loop", path, "20", "31"], stdout=f)
        time.sleep(1)
        with open(path, "a") as g:
            g.write(f"written {time.time()}\n")
        p.wait(120)
    write("noise", {"idle_minutes": mins, "idle": idle, "after_write": _summ(log2),
                    "onedrive_running": bool(A.running(["OneDrive.exe"])), "documents": DOCS})


def _summ(log):
    rows = [json.loads(x) for x in open(log) if x.strip()]
    seen = {}
    for r in rows:
        for h in r.get("holders", []):
            k = (h["image"], h["type"], h["app"], h["service"])
            s = seen.setdefault(k, {"image": h["image"], "type": h["type"], "app": h["app"], "service": h["service"], "counts": h["counts"], "probes": 0, "first_ms": r["unix_ms"], "last_ms": r["unix_ms"]})
            s["probes"] += 1
            s["last_ms"] = r["unix_ms"]
    rm = sorted(r["us"]["rm"] for r in rows) or [0]
    return {"probes": len(rows), "holders": list(seen.values()), "rm_us_median": rm[len(rm) // 2], "rm_us_max": rm[-1],
            "rm_errors": sorted({r.get("rm_err") for r in rows} - {0})}


def cost():
    path = os.path.join(TEST, "noise.txt")
    extra = []
    try:
        for target in (None, 300, 600):
            if target:
                while len(psutil.pids()) < target:
                    extra.append(subprocess.Popen([PROBE, "idle"], stdin=subprocess.PIPE, creationflags=0x08000000))
                time.sleep(3)
            r = json.loads(subprocess.run([PROBE, "cost", path, "200"], capture_output=True, text=True).stdout)
            r["processes"] = len(psutil.pids())
            r["target"] = target or "natural"
            write("cost", r)
    finally:
        for p in extra:
            try:
                p.stdin.close()
            except OSError:
                pass
        time.sleep(2)
        for p in extra:
            if p.poll() is None:
                p.kill()


def online():
    """Task 4.3 on OneDrive. Asks before it uploads a 1 MB random test file to the person's OneDrive."""
    od = os.environ.get("OneDrive")
    if not od or not A.running(["OneDrive.exe"]):
        write("online", {"skipped": "OneDrive not set up or not running"})
        return
    if input("This puts a 1 MB file of random bytes in your OneDrive (fhold-test), then deletes it. OK? [y/N] ").strip().lower() != "y":
        write("online", {"skipped": "declined"})
        return
    d = os.path.join(od, "fhold-test")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "online.bin")
    with open(p, "wb") as f:
        f.write(os.urandom(1 << 20))
    print("waiting 60 s for OneDrive to upload it...")
    time.sleep(60)
    for net in ("online", "offline"):
        if net == "offline":
            input("Turn on Airplane mode now (Wi-Fi off), then press Enter. ")
        subprocess.run(["attrib", "+U", "-P", p])  # "Free up space"
        t0 = time.time()
        while time.time() - t0 < 120 and not probe(p, False).get("recall_on_data_access"):
            time.sleep(2)
        before = probe(p, False)
        t = time.perf_counter()
        err = None
        n = 0
        try:
            with open(p, "rb") as f:  # this process opens the handle and reads through it
                n = len(f.read(4096))
        except OSError as e:
            err = {"winerror": getattr(e, "winerror", None), "errno": e.errno, "msg": str(e)}
        ms = (time.perf_counter() - t) * 1000
        after = probe(p, False)
        write("online", {"net": net, "placeholder_before": {k: before.get(k) for k in ("attrs", "recall_on_open", "recall_on_data_access", "offline", "unpinned")},
                         "read_bytes": n, "read_ms": round(ms, 1), "error": err,
                         "placeholder_after": {k: after.get(k) for k in ("attrs", "recall_on_open", "recall_on_data_access", "unpinned")}})
    input("Turn Airplane mode off again, then press Enter (the test file is deleted next). ")
    time.sleep(10)
    os.remove(p)
    try:
        os.rmdir(d)
    except OSError:
        pass


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "machine"
    args = [int(a) for a in sys.argv[2:]]
    {"machine": machine, "setup": setup, "apps": apps, "saves": saves, "granularity": granularity, "noise": noise,
     "cost": cost, "online": online}[st](*args)
