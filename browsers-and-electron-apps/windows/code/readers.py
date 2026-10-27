"""The three readers of the Windows cold runs (each a fresh process per read,
so nothing is cached between reads), plus the switches.

  dumper  the accessibility-tree-first-look dumper: COM UIA (IUIAutomation), plain walk
  msaa    oleacc: AccessibleObjectFromWindow(OBJID_CLIENT) + AccessibleChildren,
          the MSAA route NVDA and older screen readers use (msaa_probe.py)
  netuia  .NET System.Windows.Automation (the managed UIA client older
          inspectors such as UISpy are built on), from PowerShell (netuia_probe.ps1)
"""
import ctypes
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DUMPER = os.path.join(ROOT, "dumper", "target", "release", "dumper.exe")


def web_content(nodes, marker):
    """Nodes inside the deepest-filled Document element (the web area), and the marker."""
    docs = [i for i, n in enumerate(nodes) if n["role"] == "Document"]
    inside = 0
    for i in docs:  # depth-first order: a subtree is a contiguous run
        d = nodes[i]["depth"]
        j = i + 1
        while j < len(nodes) and nodes[j]["depth"] > d:
            j += 1
        inside = max(inside, j - i - 1)
    found = any((n["name"] or "").startswith(marker) for n in nodes)
    return {"web_docs": len(docs), "web_doc_descendants": inside, "marker_found": found}


def dumper_read(title, app, label, outdir, marker, keep=False, mode="plain"):
    os.makedirs(outdir, exist_ok=True)
    cmd = [DUMPER, "--title", title, "--wait", "0", "--snapshots", "1", "--mode", mode, "--label", label, "--out", outdir]
    if app:
        cmd += ["--app", app]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        return {"reader": "dumper", "ok": False, "why": "read did not finish in 120 s"}
    f = os.path.join(outdir, f"{label}.json")
    jl = os.path.join(outdir, f"{label}.jsonl")
    if r.returncode != 0 or not os.path.exists(f):
        return {"reader": "dumper", "ok": False, "why": (r.stderr.strip().splitlines() or ["?"])[-1]}
    snap = json.load(open(f, encoding="utf-8"))
    nodes = snap["nodes"]
    res = {"reader": "dumper", "ok": True, "nodes": snap["node_count"], "walk_ms": round(snap["walk_ms"], 1),
           "title": snap["window"]["title"], "toolkit": snap["window"]["toolkit"]}
    res.update(web_content(nodes, marker))
    if not keep:
        os.remove(f)
        os.remove(jl)
    return res


def msaa_read(hwnd, marker):
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "msaa_probe.py"), str(hwnd), marker],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"reader": "msaa", "ok": False, "why": (r.stderr.strip().splitlines() or ["?"])[-1]}


def netuia_read(hwnd, marker):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "netuia_probe.ps1"),
                        str(hwnd), marker], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"reader": "netuia", "ok": False, "why": (r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["?"])[-1]}


# ---------------------------------------------------------------- the system screen-reader flag
SPI_GETSCREENREADER, SPI_SETSCREENREADER = 0x0046, 0x0047


def screen_reader_flag():
    v = ctypes.c_int()
    ctypes.windll.user32.SystemParametersInfoW(SPI_GETSCREENREADER, 0, ctypes.byref(v), 0)
    return bool(v.value)


def set_screen_reader_flag(on):
    """SPI_SETSCREENREADER, broadcast (SPIF_SENDCHANGE): what a screen reader sets at start."""
    ctypes.windll.user32.SystemParametersInfoW(SPI_SETSCREENREADER, 1 if on else 0, None, 0x2)
