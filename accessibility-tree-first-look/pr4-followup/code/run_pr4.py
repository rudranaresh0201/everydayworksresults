"""PR 4 follow-up (accessibility-tree-first-look review): can UIA read
(a) a window of more than 10,000 nodes and (b) a spreadsheet of 100,000+ rows x 50+ columns?

    python -I run_pr4.py OUT [chrome|sheet|all]

(a) Chrome 156, fresh profile, --force-renderer-accessibility (so the content is
    there; whether it appears WITHOUT the flag is browsers-and-electron-apps),
    showing bigtable.html (2,500 rows: 22,684 nodes through AT-SPI on Linux) and
    midtable.html (400 rows: 3,784). Window 1100x900 at 0,0.
(b) LibreOffice Calc 26.8.1 opening fixtures/sheet-100000x52.xlsx
    (100,001 rows x 52 columns = 5.2 M cells; Excel itself is not installed).

Each window: dumper plain / cache / cachetree, 1 warm-up + 10 snapshots, with
--grid-limit 100000000 so the dumper's own 10,000-cell guard never stops a grid
(the walk is the full tree the API gives). Then gridprobe on both.
Nothing is timed here; the dumper times itself.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import winhelp as wh  # noqa: E402

ROOT = os.path.dirname(HERE)
DUMPER = os.path.join(ROOT, "dumper", "target", "release", "dumper.exe")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
PAGES = os.path.join(ROOT, "pages-hsc")
SHEET = os.path.join(ROOT, "fixtures", "sheet-100000x52.xlsx")
LABEL = "PR4-win"


def log(out, *a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    with open(os.path.join(out, f"{LABEL}-console.txt"), "a", encoding="utf-8") as f:
        f.write(s + "\n")


def file_version(path):
    cmd = f'(Get-Item "{path}").VersionInfo.ProductVersion'
    return subprocess.run(["powershell", "-NoProfile", "-c", cmd], capture_output=True, text=True).stdout.strip()


def sha256(path):
    return subprocess.run(["certutil", "-hashfile", path, "SHA256"], capture_output=True, text=True).stdout.splitlines()[1].strip()


def machine(out):
    ver = subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip()
    lines = [
        f"label: {LABEL}", time.strftime("%Y-%m-%dT%H:%M:%S%z"), f"windows: {ver}",
        f"cpu logical: {os.cpu_count()}", f"power: {'AC' if wh.on_ac() else 'BATTERY'}",
        f"screen (physical): {wh.screen_size()}",
        f"chrome: {file_version(CHROME)}",
        f"libreoffice: {file_version(SOFFICE)}",
        f"dumper sha256: {sha256(DUMPER)[:16]}",
        f"sheet sha256: {sha256(SHEET)}",
    ]
    with open(os.path.join(out, f"{LABEL}-machine.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for l in lines:
        log(out, l)


def dump(out, title, app, label, mode, snapshots=11):
    cmd = [DUMPER, "--title", title, "--app", app, "--wait", "0", "--snapshots", str(snapshots), "--mode", mode,
           "--grid-limit", "100000000", "--label", label, "--out", out]
    log(out, ">", " ".join(cmd[1:]))
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    for line in (r.stdout + r.stderr).splitlines():
        log(out, "  ", line)
    log(out, f"  ({time.time() - t:.0f} s wall, exit {r.returncode})")


def gridprobe(out, title, app, label, extra):
    cmd = [DUMPER, "gridprobe", "--title", title, "--app", app] + extra
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    with open(os.path.join(out, f"{label}-gridprobe.jsonl"), "w", encoding="utf-8") as f:
        f.write(r.stdout)
    log(out, f"> gridprobe {label}")
    for line in (r.stdout + r.stderr).splitlines():
        log(out, "  ", line)


def chrome(out):
    prof = os.path.join(os.environ["TEMP"], "pr4-chrome-profile")
    shutil.rmtree(prof, ignore_errors=True)
    for page, title, label in [("midtable.html", "Mid table", "chrome-midtable"), ("bigtable.html", "Big table", "chrome-bigtable")]:
        url = "file:///" + os.path.join(PAGES, page).replace("\\", "/")
        p = subprocess.Popen([CHROME, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check",
                              "--force-renderer-accessibility", "--window-position=0,0", "--window-size=1100,900", "--new-window", url])
        h = wh.wait_window(title_has=title, timeout=60)
        if not h:
            log(out, f"STOP: no Chrome window titled {title}")
            return
        wh.place(h, 0, 0, 1100, 900)
        time.sleep(8)  # page load + tree build
        for mode in ["plain", "cache", "cachetree"]:
            dump(out, title, "chrome", f"{LABEL}-{mode}-{label}", mode)
        gridprobe(out, title, "chrome", f"{LABEL}-{label}", ["--rows", "40", "--cols", "4"])
        wh.close(h)
        time.sleep(3)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            wh.kill_pid(p.pid)
    shutil.rmtree(prof, ignore_errors=True)


def sheet(out):
    work = os.path.join(os.environ["TEMP"], "pr4-sheet")
    os.makedirs(work, exist_ok=True)
    src = os.path.join(work, "sheet-100000x52.xlsx")
    shutil.copy(SHEET, src)
    t0 = wh.mono_ms()
    p = subprocess.Popen([SOFFICE, "--calc", "--norestore", "--nologo", src])
    h = wh.wait_window(title_has="sheet-100000x52", timeout=600)
    t1 = wh.mono_ms()
    if not h:
        log(out, "STOP: LibreOffice never showed the sheet")
        return
    log(out, f"sheet window appeared {t1 - t0:.0f} ms after launch")
    wh.place(h, 0, 0, 1100, 900)
    # wait until a walk succeeds and the cell content is loaded (title is set early)
    time.sleep(20)
    for mode in ["plain", "cache", "cachetree"]:
        dump(out, "sheet-100000x52", "soffice", f"{LABEL}-{mode}-sheet100k", mode)
    gridprobe(out, "sheet-100000x52", "soffice", f"{LABEL}-sheet100k", ["--rows", "40", "--cols", "15", "--far", "100000,51;50000,25;0,51"])
    wh.close(h)
    time.sleep(5)
    subprocess.run(["taskkill", "/F", "/IM", "soffice.bin"], capture_output=True)
    subprocess.run(["taskkill", "/F", "/IM", "soffice.exe"], capture_output=True)


def main():
    out = sys.argv[1]
    what = sys.argv[2] if len(sys.argv) > 2 else "all"
    os.makedirs(out, exist_ok=True)
    machine(out)
    if what in ("chrome", "all"):
        chrome(out)
    if what in ("sheet", "all"):
        sheet(out)
    log(out, "FINISHED")


if __name__ == "__main__":
    main()
