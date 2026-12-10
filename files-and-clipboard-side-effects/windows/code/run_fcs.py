"""Driver for files-and-clipboard-side-effects on Windows. The same actions as the Linux round, with
the same record format, so analyze.py works on both.

  python run_fcs.py machine                    versions, known folders, clipboard-history setting   (safe)
  python run_fcs.py notepad                    save new (Save As) and save existing (Ctrl+S); copy text
  python run_fcs.py lo                         Calc: Save As .xlsx, Export as PDF, copy a cell
  python run_fcs.py browser [chrome|edge]      download a PDF from a local server; copy text
  python run_fcs.py terminal                   `echo ... | clip` from cmd
  python run_fcs.py print                      Notepad -> Microsoft Print to PDF (refuses unless that printer is selected)
  python run_fcs.py screenshot                 Win+Shift+S over a blank full-screen window; the PNGs are deleted after
  python run_fcs.py idle [mins]                watcher only, nothing touched (default 10 min)
  python run_fcs.py history                    Q6: text with and without the spec's markers, then Win+V history checked

N = 10 repetitions after one warm-up. Each repetition: everything is prepared, the watchers' queues are
emptied, then the producing key or click is sent and its QPC time is t_act. Every file event and
clipboard change until 2 s of quiet (cap 15 s) is kept with it. Leave the machine alone while it runs.

Watched: Desktop, Documents, Downloads and Pictures\\Screenshots, found with SHGetKnownFolderPath.
Paths are stored with the home folder as ~, and every name that is not one of this script's test
files is replaced by a short hash, so the idle run does not keep the names of your own files.
Build the watcher first:  cargo build --release --manifest-path fswatch/Cargo.toml
"""
# Added on Windows: stop test browsers left running by an earlier run (private profiles in this folder only).
# They would otherwise count as the person's own browsers for the safety guard in winput.py, which is
# decided when winput is first imported.
import psutil as _ps
for _p in _ps.process_iter(["name", "cmdline"]):
    try:
        _c = " ".join(_p.info["cmdline"] or [])
        if (_p.info["name"] or "").lower() in ("chrome.exe", "msedge.exe") and ("chrome-profile" in _c or "edge-profile" in _c):
            _p.kill()
    except Exception:  # noqa: BLE001
        pass

import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import winreg

import wapps as A
import winput as wi

HERE = os.path.dirname(os.path.abspath(__file__))
WATCH = os.path.join(HERE, "fswatch", "target", "release", "fswatch.exe")
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
N = 10
DOCS = A.known_folder("Documents")
TEST = os.path.join(DOCS, "fcs-test")
os.makedirs(TEST, exist_ok=True)
ROOTS = [p for p in (A.known_folder("Desktop"), DOCS, A.known_folder("Downloads"), A.known_folder("Screenshots")) if p and os.path.isdir(p)]
KEEP = re.compile(r"^(fcs-test|new-\d+\.txt|existing\.txt|calc-\d+\.xlsx|export-\d+\.pdf|print-\d+\.pdf|report.*\.pdf.*|Screenshot.*\.png"
                  r"|~\$.*|\.~lock\..*|.*\.tmp|.*\.crdownload|Unconfirmed \d+\.crdownload|Desktop|Documents|Downloads|Pictures|Screenshots|desktop\.ini|Thumbs\.db)$", re.I)
VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "esc": 0x1B, "home": 0x24, "end": 0x23, "f6": 0x75, "tab": 0x09}


def redact(p):
    p = A.tilde(p)
    parts = re.split(r"[\\/]", p)
    out = []
    for i, c in enumerate(parts):
        if i == 0 or c == "~" or KEEP.match(c) or c == "":
            out.append(c)
        else:
            ext = os.path.splitext(c)[1] if "." in c else ""
            out.append("h:" + hashlib.sha1(c.encode()).hexdigest()[:8] + ext)
    return "\\".join(out)


class Tail:
    """A watcher child whose JSON lines are collected with t = QPC seconds."""

    def __init__(self, *args):
        self.q = queue.Queue()
        self.p = subprocess.Popen([WATCH, *args], stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()
        first = self.q.get(timeout=15)
        if not first.get("ready"):
            raise SystemExit(f"watcher did not start: {first}")
        self.ready = first

    def _read(self):
        for line in self.p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            d["t"] = d["q"] / wi.QPF
            if "paths" in d:
                d["paths"] = [redact(x) for x in d["paths"]]
            self.q.put(d)

    def take(self):
        out = []
        while True:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                return out

    def stop(self):
        self.p.kill()


def watchers():
    return Tail("files", *ROOTS), Tail("clip")


def settle(fw, cw, quiet=2.0, cap=15):
    ev, clip = [], []
    t = time.time()
    last = t
    while time.time() - t < cap:
        new, c = fw.take(), cw.take()
        ev += new
        clip += c
        if new or c:
            last = time.time()
        if time.time() - last > quiet:
            break
        time.sleep(0.1)
    return ev, clip


def act(fn):
    """Run the producing input; returns (t_act, t_act_end) in QPC seconds."""
    r = fn()
    return r["q_send"] / wi.QPF, r["q_returned"] / wi.QPF


def record(action, i, t, ev, clip, extra=None):
    d = {"action": action, "rep": i, "warmup": i == 0, "t_act": t[0], "t_act_end": t[1], "inject_ms": round((t[1] - t[0]) * 1000, 1),
         "events": ev, "clip": clip, **(extra or {})}
    with open(os.path.join(OUT, f"{action}.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
    first = min((e["t"] for e in ev), default=None)
    c = min((e["t"] for e in clip), default=None)
    fmt = lambda x: f"{(x - t[0]) * 1000:.0f}ms" if x else "-"
    print(f"  {action} #{i}: {len(ev)} file events first={fmt(first)} clip={fmt(c)}", flush=True)


def chord(*names):
    return wi.chord([VK[n] if n in VK else ord(n.upper()) for n in names])


def front(h):
    """Bring h to the front and WAIT for it (up to 2 min) instead of sending keys elsewhere. Added on Windows:
    if the person's own window comes to the front, the run pauses until theirs is out of the way."""
    end = time.time() + 120
    while time.time() < end:
        if A.force_foreground(h):
            return
        time.sleep(1)
    raise SystemExit("the test window could not be brought to the front in 120 s; stopping before any key is sent")


def guard(images):
    if any(A.running(images)):
        raise SystemExit(f"close {images} first: this stage force-quits them at the end")


# ---------------------------------------------------------------------------------- Notepad

NOTEPAD_STATE = os.path.expandvars(r"%LOCALAPPDATA%\Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")


class NotepadAside:
    """Added on Windows. Win11 Notepad saves its tabs and reopens them after a forced quit, so the test
    text would turn up in the person's Notepad. Move the saved state aside for the run, put it back after."""

    def __enter__(self):
        self.moved = []
        for d in ("TabState", "WindowState"):
            p = os.path.join(NOTEPAD_STATE, d)
            if os.path.isdir(p + ".fcs-aside"):  # an aborted earlier run left the person's state parked: put it back first
                shutil.rmtree(p, ignore_errors=True)
                os.rename(p + ".fcs-aside", p)
            if os.path.isdir(p):
                os.rename(p, p + ".fcs-aside")
                self.moved.append(p)
        return self

    def __exit__(self, *exc):
        A.kill_tree(["notepad.exe"])
        time.sleep(1)
        for p in self.moved:
            if os.path.isdir(p):
                import shutil
                shutil.rmtree(p, ignore_errors=True)
            os.rename(p + ".fcs-aside", p)


def a_notepad():
    guard(["notepad.exe"])
    with NotepadAside():
        _a_notepad()


def _a_notepad():
    fw, cw = watchers()
    subprocess.Popen(["notepad.exe"])
    h = A.find_window("Notepad", ["notepad.exe"], 20)
    time.sleep(2)
    settle(fw, cw)
    for i in range(N + 1):
        front(h)
        chord("ctrl", "n")
        time.sleep(1)
        wi.type_ascii(f"new document {i}")
        time.sleep(0.4)
        before = set(A.windows())
        chord("ctrl", "shift", "s")
        dlg, _ = _wait(lambda: _new_dialog(before, ["notepad.exe"], r"save as"), 10)
        time.sleep(1.2)
        chord("ctrl", "a")
        wi.type_ascii(os.path.join(TEST, f"new-{i}.txt"))
        time.sleep(0.5)
        fw.take(), cw.take()
        t = act(lambda: wi.key(VK["enter"]))
        ev, clip = settle(fw, cw)
        record("notepad-save-new", i, t, ev, clip, {"dialog_seen": bool(dlg)})
    ex = os.path.join(TEST, "existing.txt")
    open(ex, "w").write("start\n")
    subprocess.Popen(["notepad.exe", ex])
    h2 = A.find_window("existing.txt", ["notepad.exe"], 20)
    time.sleep(2)
    settle(fw, cw)
    for i in range(N + 1):
        front(h2)
        chord("ctrl", "end")
        wi.type_ascii(f" edit{i}")
        time.sleep(0.5)
        fw.take(), cw.take()
        t = act(lambda: chord("ctrl", "s"))
        ev, clip = settle(fw, cw)
        record("notepad-save-existing", i, t, ev, clip)
    for i in range(N + 1):
        front(h2)
        chord("ctrl", "a")
        time.sleep(0.3)
        fw.take(), cw.take()
        t = act(lambda: chord("ctrl", "c"))
        ev, clip = settle(fw, cw, quiet=1.5, cap=6)
        record("notepad-copy-text", i, t, ev, clip, {"app_pids": A.running(["notepad.exe"])})
    A.kill_tree(["notepad.exe"])
    fw.stop(), cw.stop()


def _wait(fn, timeout):
    t = time.time()
    while time.time() - t < timeout:
        v = fn()
        if v:
            return v, round((time.time() - t) * 1000)
        time.sleep(0.1)
    return None, None


def _new_dialog(before, images, title_re):
    for h in A.windows():
        if h not in before and A.image(A.pid_of(h)).lower() in images and re.search(title_re, A.title(h), re.I):
            return h
    return None


# ---------------------------------------------------------------------------------- LibreOffice

def _set_save_type(dlg, want):
    """In the Windows file dialog LibreOffice uses, pick the 'Save as type' entry containing `want`."""
    import uia
    root = uia.from_hwnd(dlg)
    for c in uia.all_of(root, "ComboBox"):
        if "type" in (c.CurrentName or "").lower():
            uia.expand(c)
            time.sleep(0.5)
            for it in uia.all_of(c, "ListItem"):
                if want.lower() in (it.CurrentName or "").lower():
                    uia.select(it) or uia.invoke(it)
                    uia.collapse(c)
                    return it.CurrentName
            uia.collapse(c)
    return None


def a_lo():
    guard(["soffice.bin", "soffice.exe"])
    import uia
    lo = A.libreoffice()
    fw, cw = watchers()
    subprocess.Popen([lo, "--calc", "--nologo", "--norestore"])
    h = A.find_window("LibreOffice Calc", ["soffice.bin"], 60)
    time.sleep(4)
    settle(fw, cw, cap=20)
    for i in range(N + 1):
        front(h)
        chord("ctrl", "home")
        wi.type_ascii(str(100 + i))
        wi.key(VK["enter"])
        before = set(A.windows())
        chord("ctrl", "shift", "s")
        dlg, _ = _wait(lambda: _new_dialog(before, ["soffice.bin"], r"save"), 15)
        time.sleep(1.2)
        typ = _set_save_type(dlg, "Excel 2007") if dlg else None
        front(dlg) if dlg else None
        chord("alt", "n")  # File name field
        chord("ctrl", "a")
        wi.type_ascii(os.path.join(TEST, f"calc-{i}.xlsx"))
        time.sleep(0.5)
        fw.take(), cw.take()
        t = act(lambda: wi.key(VK["enter"]))
        # LibreOffice's "Keep current format?" window has an EMPTY title on Windows (class SALSUBFRAME), so match
        # it by being a new soffice window, not by title (changed on Windows, see NOTES.md)
        keep, _ = _wait(lambda: next((w for w in A.windows() if w not in before | {dlg, h} and A.image(A.pid_of(w)).lower() == "soffice.bin"), None), 5)
        timed_from = "file dialog Enter"
        if keep:
            # "Non-standard file format" box: buttons "Use ODF Format" and "Use Excel 2007 Format", no default;
            # Enter alone does nothing. Two Tabs reach the Excel button (checked on a screenshot).
            time.sleep(0.8)
            wi.key(VK["tab"])
            wi.key(VK["tab"])
            time.sleep(0.4)
            fw.take(), cw.take()
            t = act(lambda: wi.key(VK["enter"]))
            timed_from = "Enter on the Keep-format box"
        ev, clip = settle(fw, cw)
        record("lo-save-xlsx", i, t, ev, clip, {"dialog_seen": bool(dlg), "type_chosen": typ, "keep_format_dialog": bool(keep), "timed_from": timed_from})
    for i in range(N + 1):
        front(h)
        before = set(A.windows())
        ok = None
        try:
            ps = set(A.running(["soffice.bin"]))
            f, _ = uia.wait_find(ps, "MenuItem", "File", 5)
            uia.expand(f)
            # LibreOffice 26.8 on Windows lists "Export as PDF..." directly under File; the older path
            # File > Export As > Export as PDF is the fallback (changed on Windows, see NOTES.md)
            p, _ = uia.wait_find(ps, "MenuItem", "Export as PDF", 3)
            if p is None:
                e, _ = uia.wait_find(ps, "MenuItem", "Export As", 5)
                uia.expand(e)
                p, _ = uia.wait_find(ps, "MenuItem", "Export as PDF", 5)
            uia.invoke(p)
            ok = True
        except Exception as x:  # noqa: BLE001
            ok = uia.hr(x)
        opts, _ = _wait(lambda: _new_dialog(before, ["soffice.bin"], r"pdf options"), 10)
        time.sleep(1)
        if opts:
            wi.key(VK["enter"])  # Export
        dlg, _ = _wait(lambda: _new_dialog(before | ({opts} if opts else set()), ["soffice.bin"], r"export"), 10)
        time.sleep(1.2)
        chord("alt", "n")
        chord("ctrl", "a")
        wi.type_ascii(os.path.join(TEST, f"export-{i}.pdf"))
        time.sleep(0.5)
        fw.take(), cw.take()
        t = act(lambda: wi.key(VK["enter"]))
        ev, clip = settle(fw, cw)
        record("lo-export-pdf", i, t, ev, clip, {"menu": ok, "options_dialog": bool(opts), "file_dialog": bool(dlg)})
    for i in range(N + 1):
        front(h)
        chord("ctrl", "home")
        time.sleep(0.3)
        fw.take(), cw.take()
        t = act(lambda: chord("ctrl", "c"))
        ev, clip = settle(fw, cw, quiet=1.5, cap=6)
        record("lo-copy-cell", i, t, ev, clip, {"app_pids": A.running(["soffice.bin"])})
    A.kill_tree(["soffice.bin", "soffice.exe"])
    for n in os.listdir(TEST):
        if n.startswith(".~lock."):
            os.remove(os.path.join(TEST, n))
    fw.stop(), cw.stop()


# ---------------------------------------------------------------------------------- browsers

def a_browser(which="chrome"):
    exe = {"chrome": A.app_path("chrome.exe") or r"C:\Program Files\Google\Chrome\Application\chrome.exe",
           "edge": A.app_path("msedge.exe") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"}[which]
    image = os.path.basename(exe).lower()
    prof = os.path.join(HERE, f"{which}-profile")
    os.makedirs(os.path.join(prof, "Default"), exist_ok=True)
    pref = os.path.join(prof, "Default", "Preferences")
    if not os.path.exists(pref):
        json.dump({"download": {"default_directory": A.known_folder("Downloads"), "prompt_for_download": False}}, open(pref, "w"))
    fw, cw = watchers()
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, "serve.py"), "8765"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    subprocess.Popen([exe, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check", "--new-window", "http://127.0.0.1:8765/"])
    h = A.find_window("Download test", [image], 60)
    time.sleep(5)
    settle(fw, cw, cap=20)
    for i in range(N + 1):
        front(h)
        wi.key(VK["esc"])
        chord("ctrl", "l")
        time.sleep(0.3)
        wi.type_ascii(f"127.0.0.1:8765/report.pdf?n={i}")
        time.sleep(0.3)
        fw.take(), cw.take()
        t = act(lambda: wi.key(VK["enter"]))
        ev, clip = settle(fw, cw, quiet=3)
        record(f"{which}-download", i, t, ev, clip)
    for i in range(N + 1):
        if i == 0:
            front(h)
            chord("ctrl", "l")
            wi.type_ascii("127.0.0.1:8765/")
            wi.key(VK["enter"])
            time.sleep(2)
        front(h)
        wi.key(VK["esc"])
        # put focus on the page itself through UI Automation. F6 twice (the kit's first idea) ended on a
        # different element each repetition in Chrome and the copy was empty in 6 of 11 (changed on Windows)
        import uia
        docs = uia.all_of(uia.from_hwnd(h), "Document")
        if docs:
            docs[0].SetFocus()
        else:
            wi.key(VK["f6"])
            wi.key(VK["f6"])
        time.sleep(0.3)
        chord("ctrl", "a")
        time.sleep(0.4)
        fw.take(), cw.take()
        t = act(lambda: chord("ctrl", "c"))
        ev, clip = settle(fw, cw, quiet=1.5, cap=6)
        record(f"{which}-copy-text", i, t, ev, clip, {"app_pids": A.running([image])})
    srv.terminate()
    fw.stop(), cw.stop()
    A.close(h)  # added on Windows: close only the test window (private profile), never the person's browser
    time.sleep(2)


# ---------------------------------------------------------------------------------- terminal

def a_terminal():
    fw, cw = watchers()
    settle(fw, cw)
    for i in range(N + 1):
        fw.take(), cw.take()
        q0 = wi.qpc()
        p = subprocess.Popen(["cmd", "/c", f"echo fcs test {i}| clip"], creationflags=0x08000000)
        q1 = wi.qpc()
        ev, clip = settle(fw, cw, quiet=1.5, cap=6)
        record("terminal-clip-exe", i, (q0 / wi.QPF, q1 / wi.QPF), ev, clip, {"app_pids": [p.pid], "note": "the producing step is starting `clip.exe`"})


# ---------------------------------------------------------------------------------- print to PDF

def a_print():
    guard(["notepad.exe"])
    with NotepadAside():
        _a_print()


def _a_print():
    import uia
    fw, cw = watchers()
    ex = os.path.join(TEST, "print-me.txt")
    open(ex, "w").write("print test\n")
    subprocess.Popen(["notepad.exe", ex])
    h = A.find_window("print-me.txt", ["notepad.exe"], 20)
    time.sleep(2)
    settle(fw, cw)
    for i in range(N + 1):
        front(h)
        before = set(A.windows())
        chord("ctrl", "p")
        time.sleep(3)
        # the Windows 11 print dialog: a window titled Print; find the printer combo and read what it says
        dlg = None
        for w in A.windows():
            if w not in before and A.title(w).lower().endswith("print") and A.klass(w) == "ApplicationFrameWindow":
                dlg = w  # Windows 11 titles it "Notepad - Print" and hosts it in ApplicationFrameHost (found on Windows)
        chosen = None
        if dlg:
            root = uia.from_hwnd(dlg)
            for c in uia.all_of(root, "ComboBox"):
                if "printer" in (c.CurrentName or "").lower():
                    uia.expand(c)
                    time.sleep(0.6)
                    for it in uia.all_of(uia.from_hwnd(dlg), "ListItem"):
                        if (it.CurrentName or "").strip() == "Microsoft Print to PDF":
                            uia.select(it) or uia.invoke(it)
                    uia.collapse(c)
                    time.sleep(0.8)
                    v = uia.pat(c, uia.U.UIA_ValuePatternId, uia.U.IUIAutomationValuePattern)
                    sel = uia.pat(c, uia.U.UIA_SelectionPatternId, uia.U.IUIAutomationSelectionPattern)
                    try:
                        chosen = v.CurrentValue if v else sel.GetCurrentSelection().GetElement(0).CurrentName
                    except Exception:  # noqa: BLE001
                        chosen = None
        if chosen != "Microsoft Print to PDF":
            # SAFETY: never press Print unless the PDF printer is the one selected
            if dlg:
                front(dlg)
                wi.key(VK["esc"])
            record("print-to-pdf", i, (0, 0), [], [], {"refused": True, "selected_printer_was_pdf": False})
            time.sleep(1)
            continue
        btn = uia.find(uia.from_hwnd(dlg), "Button", "Print", exact=True)
        uia.invoke(btn)
        save, _ = _wait(lambda: _new_dialog(before | {dlg}, ["notepad.exe", "printdialog.exe", "splwow64.exe", "explorer.exe", "applicationframehost.exe"], r"save print output|save"), 15)
        time.sleep(1.2)
        if save:
            front(save)
        chord("alt", "n")
        chord("ctrl", "a")
        wi.type_ascii(os.path.join(TEST, f"print-{i}.pdf"))
        time.sleep(0.5)
        fw.take(), cw.take()
        t = act(lambda: wi.key(VK["enter"]))
        ev, clip = settle(fw, cw, quiet=3)
        record("print-to-pdf", i, t, ev, clip, {"save_dialog": bool(save)})
    A.kill_tree(["notepad.exe"])
    fw.stop(), cw.stop()


# ---------------------------------------------------------------------------------- screenshot

def a_screenshot():
    import tkinter as tk
    shots = A.known_folder("Screenshots")
    existing = set(os.listdir(shots)) if shots and os.path.isdir(shots) else set()
    fw, cw = watchers()
    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.configure(bg="#777")
    root.update()
    time.sleep(1)
    settle(fw, cw)
    for i in range(N + 1):
        root.update()
        root.focus_force()
        root.update()
        front(A.owner_root(root.winfo_id()))  # wait until this grey window really is in front (added on Windows)
        chord("win", "shift", "s")
        time.sleep(2.5)
        wi.move_to(200, 200)
        wi._send(wi.mouse(wi.LDOWN))
        for k in range(10):
            wi.move_to(200 + k * 30, 200 + k * 20)
            time.sleep(0.03)
        fw.take(), cw.take()
        t = act(lambda: wi._send(wi.mouse(wi.LUP)))
        ev, clip = settle(fw, cw, quiet=3)
        record("screenshot", i, t, ev, clip, {"note": "producing input = releasing the button at the end of the region drag"})
        wi.key(VK["esc"])  # dismiss the Snipping Tool notification if it took focus
        root.update()
        time.sleep(2)
    root.destroy()
    fw.stop(), cw.stop()
    # the pictures are of a grey window, but delete them anyway; only the ones this stage made
    if shots and os.path.isdir(shots):
        for n in set(os.listdir(shots)) - existing:
            if n.lower().startswith("screenshot") and n.lower().endswith(".png"):
                os.remove(os.path.join(shots, n))
    print("Note: the screenshots also went to the clipboard, and to Win+V history if that is on. Clear them there if you like.")


# ---------------------------------------------------------------------------------- idle, history

def a_idle(mins=10):
    fw, cw = watchers()
    t0 = wi.qpc() / wi.QPF
    time.sleep(mins * 60)
    ev, clip = fw.take(), cw.take()
    record(f"idle-{mins}min", 0, (t0, t0), ev, clip, {"warmup": False, "roots": [A.tilde(r) for r in ROOTS],
                                                       "onedrive_running": bool(A.running(["OneDrive.exe"]))})
    fw.stop(), cw.stop()


def history_on():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Clipboard") as k:
            return winreg.QueryValueEx(k, "EnableClipboardHistory")[0] == 1
    except OSError:
        return None


def a_history():
    if not history_on():
        print("Clipboard history (Win+V) is off. Turn it on in Settings > System > Clipboard to test Q6, then run this again.")
        write_row("history", {"history_on": history_on(), "skipped": True})
        return
    import clipmark
    tokens = {}
    for marked in (False, True, False, True):
        tok = clipmark.put(marked)
        tokens[tok] = marked
        time.sleep(1.5)
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "history.ps1"), *tokens],
                       capture_output=True, text=True, timeout=60)
    try:
        found = json.loads(r.stdout)
    except ValueError:
        found = {"error": (r.stdout + r.stderr)[-400:]}
    write_row("history", {"history_on": True, "tokens": [{"marked": m, "in_history": (found.get("found") or {}).get(t)} for t, m in tokens.items()],
                          "history_status": found.get("status"), "history_items": found.get("count"), "error": found.get("error")})
    print("Also look yourself: press Win+V. The marked items (fcs-marked-...) should be missing, the plain ones (fcs-plain-...) present.")


def write_row(name, row):
    with open(os.path.join(OUT, f"{name}.jsonl"), "a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row)[:400])


def machine():
    write_row("machine", {"build": subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip(),
                          "roots": [A.tilde(r) for r in ROOTS], "clipboard_history_on": history_on(),
                          "onedrive_running": bool(A.running(["OneDrive.exe"])),
                          "notepad": A.version_of(A.app_path("notepad.exe") or r"C:\Windows\notepad.exe"),
                          "libreoffice": A.version_of(A.libreoffice() or ""), "chrome": A.version_of(A.app_path("chrome.exe") or ""),
                          "edge": A.version_of(A.app_path("msedge.exe") or ""), "qpf": wi.QPF,
                          "notify_backend": "ReadDirectoryChangesW (notify 8 RecommendedWatcher)"})


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "machine"
    rest = sys.argv[2:]
    {"machine": machine, "notepad": a_notepad, "lo": a_lo, "terminal": a_terminal, "print": a_print, "screenshot": a_screenshot,
     "history": a_history, "browser": lambda *a: a_browser(*a), "idle": lambda *a: a_idle(*[int(x) for x in a])}[st](*rest)
