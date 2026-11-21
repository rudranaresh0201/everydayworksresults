#!/usr/bin/python3
"""Linux round of files-other-programs-hold, unattended. Apps run on a private Xvfb display (code/xs);
the probe (holders/, Rust) reads /proc from outside.

  run_fhold.py signals     Task 3: per app and file: open -> probe x5 -> clean close -> probe x5 ->
                           reopen -> force-quit (SIGKILL) -> probe x5.  3 cycles each.
  run_fhold.py saves       Task 4.2: 5 saves per app, stat (size, mtime ns, inode) before and after each
  run_fhold.py granularity ext4 timestamp step: 2000 writes in a row, distinct mtime_ns steps
  run_fhold.py cost        Q6: lookup time with the processes now running, +200 and +500 idle `sleep`s
Output: /var/tmp/fhold-run/out/<part>.jsonl"""
import json, os, signal, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
XS = f"{HERE}/xs"; OUT = "/var/tmp/fhold-run/out"; APPS = "/var/tmp/xp-apps"
PROBE = "/var/tmp/fhold-target/release/holders"; DISP = 62
H = f"/var/tmp/xs-{DISP}/home"; DOCS = f"{H}/Documents"
FCS_AX = "/home/rudra-naresh0201/projects/habit/wt-fcs/experiments/files-and-clipboard-side-effects/code/axpress.py"

def xs(*a, **k): return subprocess.run([XS, *map(str, a)], capture_output=True, text=True, **k)
def xdo(*a): subprocess.run([XS, "run", str(DISP), "xdotool", *map(str, a)], capture_output=True)
def probe(path):
    return json.loads(subprocess.run([PROBE, path], capture_output=True, text=True).stdout)
def probes(path, k=5, gap=0.4):
    out = []
    for _ in range(k): out.append(probe(path)); time.sleep(gap)
    return out
def write(part, d):
    with open(f"{OUT}/{part}.jsonl", "a") as f: f.write(json.dumps(d) + "\n")
def wait_window(name, timeout=40):
    t = time.time()
    while time.time() - t < timeout:
        r = xs("run", DISP, "xdotool", "search", "--onlyvisible", "--name", name)
        if r.stdout.strip(): return r.stdout.split()[0]
        time.sleep(0.5)
def gone(comm, timeout=15):
    t = time.time()
    while time.time() - t < timeout:
        if not app_pids(comm): return True
        time.sleep(0.3)
    return False
def app_pids(comm):
    out = []
    for p in subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", comm], capture_output=True, text=True).stdout.split():
        try:
            if f"HOME={H}".encode() in open(f"/proc/{p}/environ", "rb").read(): out.append(int(p))
        except Exception: pass
    return out
def make_docs():
    os.makedirs(DOCS, exist_ok=True)
    csv = "date,item,amount\n2026-11-01,taxi,240\n2026-11-02,lunch,180\n"
    for n in ("a.csv", "quarterly_expense_report.csv"): open(f"{DOCS}/{n}", "w").write(csv)
    # .xlsx files made by LibreOffice itself, headless, before the test
    for n in ("a", "quarterly_expense_report"):
        subprocess.run(["/opt/libreoffice26.8/program/soffice", f"-env:UserInstallation=file://{H}/lo-conv", "--headless",
                        "--convert-to", "xlsx", "--outdir", DOCS, f"{DOCS}/{n}.csv"], capture_output=True, timeout=120)

APPDEF = {
    # name: (command for a file, window title fragment, process name to look for, clean-close keys)
    "lo-calc": (lambda f: ["/opt/libreoffice26.8/program/soffice", "--calc", "--norestore", "--nologo", f"-env:UserInstallation=file://{H}/lo", f],
                lambda f: os.path.basename(f), "soffice.bin", "ctrl+q"),
    "text-editor": (lambda f: ["gnome-text-editor", "--standalone", f], lambda f: os.path.basename(f), "gnome-text-edit", "ctrl+q"),
    "vscode": (lambda f: [f"{APPS}/code/VSCode-linux-x64/code", "--no-sandbox", f"--user-data-dir={H}/vscode", f"--extensions-dir={H}/vsx",
                          "--password-store=basic", "--disable-workspace-trust", "--skip-welcome", "--new-window", f],
               lambda f: os.path.basename(f), "code", "ctrl+q"),
}
CASES = [("lo-calc", "a.xlsx"), ("lo-calc", "quarterly_expense_report.xlsx"), ("text-editor", "a.csv"), ("vscode", "a.csv")]

def open_app(app, f):
    cmd, title, comm, _ = APPDEF[app]
    subprocess.Popen([XS, "run", str(DISP), *cmd(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = wait_window(title(f), 60); time.sleep(4)
    return w

def signals():
    for app, name in CASES:
        f = f"{DOCS}/{name}"; _, _, comm, closekeys = APPDEF[app]
        for cyc in range(3):
            w = open_app(app, f)
            rec = {"app": app, "file": name, "cycle": cyc, "window": bool(w), "app_pids": app_pids(comm)}
            rec["open"] = probes(f)
            # clean close: the app's own Quit (Ctrl+Q) into its window on the private display
            if w: xs("run", DISP, "xdotool", "windowactivate", "--sync", w); time.sleep(0.3)
            xdo("key", closekeys); rec["closed_cleanly"] = gone(comm); time.sleep(1)
            rec["after_clean_close"] = probes(f)
            if not rec["closed_cleanly"]:
                for p in app_pids(comm): os.kill(p, signal.SIGKILL)
                time.sleep(2)
            # reopen, then force-quit: SIGKILL every process of the app on this display
            w = open_app(app, f); rec["reopen"] = probes(f, 2)
            killed = app_pids(comm)
            for p in killed: os.kill(p, signal.SIGKILL)
            rec["killed"] = killed; gone(comm); time.sleep(1)
            rec["after_force_quit"] = probes(f)
            # a stale LibreOffice lock would make the next open ask questions: record it, then remove it
            stale = [m for m in os.listdir(DOCS) if m.startswith(".~lock.")]
            rec["stale_markers_removed"] = stale
            for m in stale: os.remove(f"{DOCS}/{m}")
            write("signals", rec)
            print(f"  {app} {name} #{cyc}: open holders={[h['comm'] for h in rec['open'][-1]['holders']]} markers={rec['open'][-1]['markers']} "
                  f"| clean close={rec['closed_cleanly']} holders={len(rec['after_clean_close'][-1]['holders'])} markers={rec['after_clean_close'][-1]['markers']} "
                  f"| force-quit holders={len(rec['after_force_quit'][-1]['holders'])} markers={rec['after_force_quit'][-1]['markers']}", flush=True)

def saves():
    todo = [("lo-calc", "a.xlsx"), ("text-editor", "a.csv"), ("vscode", "a.csv")]
    if os.environ.get("SAVE_APPS"): todo = [t for t in todo if t[0] in os.environ["SAVE_APPS"].split(",")]
    for app, name in todo:
        f = f"{DOCS}/{name}"; _, _, comm, _ = APPDEF[app]
        w = open_app(app, f)
        for i in range(6):                      # save 0 = warm-up, not counted
            xs("run", DISP, "xdotool", "windowactivate", "--sync", w); time.sleep(0.3)
            before = probe(f)["stat"]
            if app == "lo-calc": xdo("type", "--delay", "20", f"{i}"); xdo("key", "Return")
            else: xdo("key", "ctrl+End"); xdo("type", "--delay", "20", f"x{i}")
            time.sleep(0.4); xdo("key", "ctrl+s")
            if app == "lo-calc":
                subprocess.run([XS, "run", str(DISP), sys.executable, FCS_AX, "soffice", "Use Excel*"], capture_output=True, timeout=60)
            time.sleep(3); after = probe(f)["stat"]
            d = {"app": app, "file": name, "save": i, "warmup": i == 0, "before": before, "after": after,
                 "size_changed": before["size"] != after["size"],
                 "mtime_changed": (before["mtime"], before["mtime_ns"]) != (after["mtime"], after["mtime_ns"]),
                 "inode_changed": before["ino"] != after["ino"]}
            write("saves", d); print(f"  save {app} #{i}: size {before['size']}->{after['size']} mtime_changed={d['mtime_changed']} inode_changed={d['inode_changed']}", flush=True)
        # a save with NO change: Ctrl+S on the unmodified document
        before = probe(f)["stat"]; xs("run", DISP, "xdotool", "windowactivate", "--sync", w); xdo("key", "ctrl+s"); time.sleep(3)
        if app == "lo-calc": subprocess.run([XS, "run", str(DISP), sys.executable, FCS_AX, "soffice", "Use Excel*"], capture_output=True, timeout=60)
        time.sleep(1); after = probe(f)["stat"]
        write("saves", {"app": app, "file": name, "save": "unmodified", "before": before, "after": after,
                        "mtime_changed": (before["mtime"], before["mtime_ns"]) != (after["mtime"], after["mtime_ns"])})
        for p in app_pids(comm): os.kill(p, signal.SIGKILL)
        gone(comm); time.sleep(1)
        for m in [m for m in os.listdir(DOCS) if m.startswith(".~lock.")]: os.remove(f"{DOCS}/{m}")

def granularity():
    """ext4 here: how fine is mtime? 2000 small writes back to back; record each new mtime_ns."""
    p = f"/var/tmp/fhold-run/gran.txt"; vals = []
    for i in range(2000):
        with open(p, "a") as f: f.write("x")
        st = os.stat(p); vals.append(st.st_mtime_ns)
    steps = sorted({b - a for a, b in zip(vals, vals[1:]) if b != a})
    fs = subprocess.run(["stat", "-f", "-c", "%T", p], capture_output=True, text=True).stdout.strip()
    write("granularity", {"fs": fs, "writes": 2000, "distinct_mtimes": len(set(vals)), "smallest_step_ns": steps[:5],
                          "median_step_ns": sorted(b - a for a, b in zip(vals, vals[1:]) if b != a)[len(steps) // 2] if steps else None})
    print("  granularity", fs, len(set(vals)), steps[:5], flush=True)

def cost():
    """Q6: one lookup = scan every /proc/<pid>/fd. 50 lookups at each process count."""
    target = f"/var/tmp/fhold-run/cost-target.txt"; open(target, "w").write("x")
    extra = []
    for add in (0, 200, 500):
        while len(extra) < add: extra.append(subprocess.Popen(["sleep", "3600"]))
        time.sleep(1)
        for i in range(51):
            r = probe(target)
            write("cost", {"added": add, "i": i, "warmup": i == 0, "procs": r["procs"], "denied": r["denied"], "ms": r["ms"]})
        print(f"  cost +{add}: procs={r['procs']} last={r['ms']['all']:.1f} ms", flush=True)
    for p in extra: p.kill()

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    parts = sys.argv[1:] or ["granularity", "cost", "signals", "saves"]
    if any(p in ("signals", "saves") for p in parts):
        xs("stop", DISP); print(xs("start", DISP).stdout.strip()); make_docs()
    for p in parts:
        print("==", p, flush=True); globals()[p]()
    xs("stop", DISP)
