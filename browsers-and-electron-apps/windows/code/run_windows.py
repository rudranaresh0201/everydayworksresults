"""browsers-and-electron-apps, Windows runner (the twin of run_linux.py).

    python -I run_windows.py cold    OUT [chrome,edge,vscode]
    python -I run_windows.py switch  OUT [chrome,edge,vscode]   10 cold starts per app and method, time to marker
    python -I run_windows.py persist OUT [chrome,edge,vscode]   once on, does it stay on after the reader quits?

"Cold" on Windows: every row starts the app with a NEW, empty profile
(--user-data-dir; VS Code also --extensions-dir), so no extension, password
manager or earlier accessibility client has touched that browser process. The
user's own Chrome/VS Code keep running in their own profiles; a new
--user-data-dir is a separate browser process tree. The system screen-reader
flag (SPI_GETSCREENREADER) is checked to be off before every row.

Readers are fresh processes per read (readers.py). Window 1100x900 at 0,0.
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
sys.path.insert(0, HERE)
import winhelp as wh  # noqa: E402
from readers import (DUMPER, dumper_read, msaa_read, netuia_read, screen_reader_flag,  # noqa: E402
                     set_screen_reader_flag)

CAPTURE = os.path.join(ROOT, "capture", "target", "release", "capture.exe")
TMP = os.path.join(os.environ["TEMP"], "bea-run")
PAGES = os.path.join(ROOT, "pages-bea")
FORM = "file:///" + os.path.join(PAGES, "form.html").replace("\\", "/")
FLAG = ["--force-renderer-accessibility"]
WS = os.path.join(TMP, "bea-vscode-ws")


def chromium(exe):
    def cmd(extra, prof):
        return [exe, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                "--window-position=0,0", "--window-size=1100,900", *extra, "--new-window", FORM]
    return cmd


def vscode(extra, prof):
    return [os.path.join(os.environ["LOCALAPPDATA"], r"Programs\Microsoft VS Code\Code.exe"),
            "--user-data-dir", prof, "--extensions-dir", prof + "-ext", "--disable-workspace-trust",
            "--skip-welcome", "--skip-release-notes", "--new-window", *extra, WS]


# subject -> (command, process image for the dumper's --app, window title text, marker)
SUBJECTS = {
    "chrome": (chromium(r"C:\Program Files\Google\Chrome\Application\chrome.exe"), "chrome", "Habit test form", "Submit"),
    "edge": (chromium(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"), "msedge", "Habit test form", "Submit"),
    "vscode": (vscode, "code", "bea-vscode-ws", "Explorer (Ctrl+Shift+E)"),
}


def fresh_profile(subject):
    prof = os.path.join(TMP, f"prof-{subject}")
    for p in (prof, prof + "-ext"):
        shutil.rmtree(p, ignore_errors=True)
    os.makedirs(WS, exist_ok=True)
    with open(os.path.join(WS, "notes.txt"), "w") as f:
        f.write("hello\n")
    if subject == "vscode":
        # no telemetry prompt, no welcome page: the Explorer must be the first view
        os.makedirs(os.path.join(prof, "User"), exist_ok=True)
        with open(os.path.join(prof, "User", "settings.json"), "w") as f:
            json.dump({"workbench.startupEditor": "none", "telemetry.telemetryLevel": "off",
                       "update.mode": "none", "workbench.tips.enabled": False}, f)
    return prof


def kill_profile(prof):
    """Every process whose command line names this profile (the whole browser tree)."""
    ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(prof)}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
    subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)


def mem_mb(prof):
    ps = f"(Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(prof)}*' }} | Measure-Object WorkingSetSize -Sum).Sum"
    out = subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True, text=True).stdout.strip()
    return round(int(out) / 2**20) if out.isdigit() else None


def launch(subject, extra):
    cmdf, app, title, marker = SUBJECTS[subject]
    prof = fresh_profile(subject)
    p = subprocess.Popen(cmdf(extra, prof), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t_launch = time.monotonic()
    h = wh.wait_window(title_has=title, timeout=90)
    t0 = time.monotonic()
    if h:
        wh.place(h, 0, 0, 1100, 900)
    return p, prof, h, t0, round(t0 - t_launch, 2)


def read(reader, subject, h, label, outdir):
    _, app, title, marker = SUBJECTS[subject]
    if reader.startswith("dumper"):
        return dumper_read(title, app, label, outdir, marker)
    if reader == "msaa":
        return msaa_read(h, marker)
    return netuia_read(h, marker)


def cold_run(subject, cond, reader, out, log):
    """cond: none | late | srflag-before | srflag-after | listener-before | flag"""
    assert not screen_reader_flag(), "the system screen-reader flag is on: not cold"
    listener = None
    if cond == "srflag-before":
        set_screen_reader_flag(True)
    if cond == "listener-before":
        # a UIA client with event handlers on the whole desktop, as Narrator registers them
        listener = subprocess.Popen([DUMPER, "events", "--secs", "120"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
    p, prof, h, t0, launch_s = launch(subject, FLAG if cond == "flag" else [])
    rec = {"subject": subject, "cond": cond, "reader": reader, "window": bool(h), "launch_to_window_s": launch_s,
           "screen_reader_flag_at_start": screen_reader_flag()}
    try:
        if not h:
            rec["why"] = "window never appeared"
            return rec
        schedule = [30] if cond == "late" else [0, 1, 5, 30]
        reads = []
        for at in schedule:
            while time.monotonic() - t0 < at:
                time.sleep(0.05)
            if cond == "srflag-after" and at == 1:
                set_screen_reader_flag(True)
                rec["screen_reader_flag_set_at_s"] = round(time.monotonic() - t0, 2)
            t = round(time.monotonic() - t0, 2)
            r = read(reader, subject, h, f"{subject}-{cond}-{reader}-{at}", os.path.join(TMP, "reads"))
            r.update(at_s=at, started_s=t)
            reads.append(r)
        rec["mem_mb_30s"] = mem_mb(prof)
        # click in the page (an empty spot below the form), then read again 1 s later
        x, y, _, _ = wh.rect(h)
        wh.foreground(h)
        wh.click(x + 600, y + 700)
        time.sleep(1)
        r = read(reader, subject, h, f"{subject}-{cond}-{reader}-click", os.path.join(TMP, "reads"))
        r.update(at_s="after click +1 s", started_s=round(time.monotonic() - t0, 2))
        reads.append(r)
        rec["reads"] = reads
        rec["mem_mb_end"] = mem_mb(prof)
        shot = os.path.join(out, "shots", f"{subject}-{cond}-{reader}.png")
        os.makedirs(os.path.dirname(shot), exist_ok=True)
        subprocess.run([CAPTURE, "shot", "--hwnd", str(h), "--method", "wgc", "--out", shot], capture_output=True, timeout=30)
        rec["shot"] = os.path.basename(shot)
        return rec
    finally:
        if cond.startswith("srflag"):
            set_screen_reader_flag(False)
        rec["screen_reader_flag_at_end"] = screen_reader_flag()
        log.write(json.dumps(rec) + "\n")
        log.flush()
        print(json.dumps({k: rec.get(k) for k in ("subject", "cond", "reader")}),
              [(r.get("at_s"), r.get("nodes"), r.get("marker_found")) for r in rec.get("reads", [])], flush=True)
        kill_profile(prof)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            wh.kill_pid(p.pid)
        if listener:
            listener.kill()
        time.sleep(2)


PLAN = [("none", "dumper"), ("late", "dumper"), ("none", "msaa"), ("none", "netuia"),
        ("srflag-before", "dumper"), ("srflag-after", "dumper"), ("listener-before", "dumper"), ("flag", "dumper")]


def cold(out, subjects):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "cold.jsonl"), "a", encoding="utf-8") as log:
        for s in subjects:
            for cond, reader in PLAN:
                cold_run(s, cond, reader, out, log)


def switch(out, subjects, methods=("repeat", "flag"), reps=10):
    """Time from the window appearing to the marker, reading with a new dumper
    process every 500 ms (the brief's Windows method). 'flag' = launched with
    --force-renderer-accessibility, 'repeat' = no flag: does asking wake it?"""
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "switch.jsonl"), "a", encoding="utf-8") as log:
        for s in subjects:
            _, app, title, marker = SUBJECTS[s]
            for method in methods:
                for rep in range(reps):
                    p, prof, h, t0, _ = launch(s, FLAG if method == "flag" else [])
                    polls, found_at = [], None
                    while h and time.monotonic() - t0 < 30:
                        t = time.monotonic() - t0
                        r = dumper_read(title, app, "poll", os.path.join(TMP, "reads"), marker)
                        polls.append((round(t, 2), r.get("nodes"), r.get("web_doc_descendants"), r.get("marker_found"), r.get("walk_ms")))
                        if r.get("marker_found"):
                            found_at = round(t, 3)
                            break
                        time.sleep(max(0.0, 0.5 - (time.monotonic() - t0 - t)))
                    rec = {"subject": s, "cond": method, "rep": rep, "found_at_s": found_at, "polls": polls}
                    log.write(json.dumps(rec) + "\n")
                    log.flush()
                    print(f"{s} {method} rep {rep}: found at {found_at} s ({len(polls)} reads)", flush=True)
                    kill_profile(prof)
                    time.sleep(2)


def persist(out, subjects, waits=(0, 5, 30, 60, 120)):
    """Wake it by repeated reads, quit the reader, then after each wait read ONCE
    with a different reader (MSAA) and the dumper: still there at once?"""
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "persist.jsonl"), "a", encoding="utf-8") as log:
        for s in subjects:
            _, app, title, marker = SUBJECTS[s]
            p, prof, h, t0, _ = launch(s, [])
            woke = None
            while time.monotonic() - t0 < 30:
                r = dumper_read(title, app, "poll", os.path.join(TMP, "reads"), marker)
                if r.get("marker_found"):
                    woke = round(time.monotonic() - t0, 2)
                    break
                time.sleep(0.5)
            rec = {"subject": s, "woke_at_s": woke, "after": []}
            last = time.monotonic()
            for w in waits:
                while time.monotonic() - last < w:
                    time.sleep(0.1)
                m = msaa_read(h, marker)
                d = dumper_read(title, app, "after", os.path.join(TMP, "reads"), marker)
                last = time.monotonic()
                rec["after"].append({"idle_s": w, "msaa": m, "dumper": d})
            log.write(json.dumps(rec) + "\n")
            log.flush()
            print(s, "woke", woke, [(a["idle_s"], a["msaa"].get("marker_found"), a["dumper"].get("nodes")) for a in rec["after"]], flush=True)
            kill_profile(prof)
            time.sleep(2)


def machine(out):
    ver = subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip()
    vers = {}
    for k, exe in [("chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                   ("edge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                   ("vscode", os.path.join(os.environ["LOCALAPPDATA"], r"Programs\Microsoft VS Code\Code.exe"))]:
        cmd = f'(Get-Item "{exe}").VersionInfo.ProductVersion'
        vers[k] = subprocess.run(["powershell", "-NoProfile", "-c", cmd], capture_output=True, text=True).stdout.strip()
    with open(os.path.join(out, "machine-A-win.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join([f"label: A-win", time.strftime("%Y-%m-%dT%H:%M:%S%z"), f"windows: {ver}",
                           f"power: {'AC' if wh.on_ac() else 'BATTERY'}", f"screen (physical): {wh.screen_size()}",
                           f"screen reader flag: {screen_reader_flag()}", *[f"{k}: {v}" for k, v in vers.items()]]) + "\n")


if __name__ == "__main__":
    what, out = sys.argv[1], sys.argv[2]
    subjects = sys.argv[3].split(",") if len(sys.argv) > 3 else ["chrome", "edge", "vscode"]
    os.makedirs(out, exist_ok=True)
    machine(out)
    {"cold": cold, "switch": switch, "persist": persist}[what](out, subjects)
    print("FINISHED", what, flush=True)
