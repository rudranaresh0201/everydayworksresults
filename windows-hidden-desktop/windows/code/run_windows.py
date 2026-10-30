"""windows-hidden-desktop, the Windows round. One function per stage, one JSON line per trial.

  python run_windows.py OUT STAGE [APPS]
  stages: machine launch probe capture chrome uia post sendinput clip audio handoff winsta

Clock: time.perf_counter (QueryPerformanceCounter). Launch time runs from CreateProcessW to
the app's window appearing on the hidden desktop (the runner polls every 20 ms).
"""
import base64
import ctypes.wintypes as W
import io
import json
import os
import random
import shutil
import string
import subprocess
import sys
import time

import psutil

from cdp import CDP, free_port, targets
from whdlib import *

WIN = os.environ["SystemRoot"]
LA = os.environ["LOCALAPPDATA"]
PROFILES = os.path.join(HERE, "profiles")
NOTE = os.path.join(HERE, "fixtures", "note.txt")
FOLDER = os.path.join(HERE, "fixtures", "folder")
PAGE = "file:///" + os.path.join(HERE, "pages", "pattern.html").replace("\\", "/")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
# A private copy of the same VS Code version: the installed one is locked by a pending update
# on this machine ("vscode-updating is held"), on any desktop. See data/raw/vscode-debug.jsonl.
CODE = os.path.join(HERE, "vscode-copy", "Code.exe")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
MSPAINT = os.path.join(LA, r"Microsoft\WindowsApps\mspaint.exe")
PY = sys.executable
UIA = os.path.join(HERE, "uia_tool.py")
INP = os.path.join(HERE, "input_tool.py")
METHODS = ["wgc", "print", "printfull", "windc", "clientdc", "deskdc", "wmprint"]
CTX = ["thread", "proc", "default"]
os.makedirs(PROFILES, exist_ok=True)


def prof(name):
    return os.path.join(PROFILES, name)


def chrome_cmd(profile, port=None, extra=(), url=PAGE):
    c = [CHROME, f"--user-data-dir={prof(profile)}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
         "--hide-crash-restore-bubble", "--window-position=80,80", "--window-size=900,640", f"--app={url}"]
    if port:
        c.append(f"--remote-debugging-port={port}")
    return c + list(extra)


def code_cmd(profile, port=None, extra=()):
    c = [CODE, "--user-data-dir", prof(profile), "--extensions-dir", prof(profile + "-ext"), "--disable-workspace-trust",
         "--skip-welcome", "--skip-release-notes", "--disable-updates", "--new-window", NOTE]
    if port:
        c.append(f"--remote-debugging-port={port}")
    return c + list(extra)


APPS = {
    "notepad": dict(cmd=lambda p, x=(): [os.path.join(WIN, "System32", "notepad.exe"), NOTE], classes=["Notepad"], images=["Notepad.exe"]),
    "calc": dict(cmd=lambda p, x=(): [os.path.join(WIN, "System32", "calc.exe")], classes=["ApplicationFrameWindow", "Windows.UI.Core.CoreWindow"], images=["CalculatorApp.exe", "Calculator.exe", "calc.exe"]),
    "paint": dict(cmd=lambda p, x=(): [MSPAINT], classes=["MSPaintApp"], images=["mspaint.exe", "PaintApp.exe"]),
    "libreoffice": dict(cmd=lambda p, x=(): [SOFFICE, "--nologo", "--norestore", "--nofirststartwizard", "--calc", "-env:UserInstallation=file:///" + prof("lo").replace("\\", "/")], classes=["SALFRAME"], images=["soffice.bin", "soffice.exe"], fragment="profiles"),
    "chrome": dict(cmd=lambda p, x=(): chrome_cmd("chrome", p, x), classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("chrome"), title="WHD-PATTERN"),
    "vscode": dict(cmd=lambda p, x=(): code_cmd("vscode", p, x), classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("vscode"), title="Visual Studio Code"),
    "explorer": dict(cmd=lambda p, x=(): [os.path.join(WIN, "explorer.exe"), FOLDER], classes=["CabinetWClass"], images=[]),
    "explorer-separate": dict(cmd=lambda p, x=(): [os.path.join(WIN, "explorer.exe"), "/separate,", FOLDER], classes=["CabinetWClass"], images=[]),
}
ORDER = ["notepad", "calc", "paint", "libreoffice", "chrome", "vscode", "explorer", "explorer-separate"]


# ---------------------------------------------------------------- Notepad's own state
NP_STATE = os.path.join(LA, r"Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")
NP_DIRS = ("TabState", "WindowState")


def notepad_aside():
    """Notepad would restore the user's tabs into a test, and could write over them. Rename
    its session folders aside (lossless), so it starts empty. notepad_restore puts them back."""
    if any(True for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "notepad.exe"):
        raise SystemExit("Notepad is open: refusing to touch its session state")
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".whd-aside")
        if os.path.exists(src) and not os.path.exists(dst):
            os.rename(src, dst)


def notepad_restore():
    kill_new_images(["Notepad.exe"])
    time.sleep(0.5)
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".whd-aside")
        if os.path.exists(dst):
            if os.path.exists(src):
                shutil.rmtree(src)
            os.rename(dst, src)


# ---------------------------------------------------------------- one app on a desktop
class Run:
    """An app started on a desktop, its windows found, and everything of it removed at the end."""

    def __init__(self, name, hdesk, desk=desk_path(), port=None, extra=(), timeout=25):
        self.name, self.hdesk, self.port = name, hdesk, port
        self.app = APPS[name]
        self.dflt = open_default()
        self.base_default = set(desk_windows(self.dflt))
        self.t0 = mono_ms()
        cmd = self.app["cmd"](port, extra)
        self.proc = spawn_on(desk, subprocess.list2cmdline(cmd), no_window=False)
        self.hwnd, self.where, self.ms = None, None, None
        self.err = self.proc.error
        self.others = []
        if self.proc.handle:
            self._wait(timeout)

    def _match(self, h):
        if klass(h) not in self.app["classes"]:
            return False
        want = self.app.get("title")
        return (want in title(h)) if want else True

    def _wait(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            for h in desk_windows(self.hdesk):
                if self._match(h):
                    self.hwnd, self.where, self.ms = h, "hidden", mono_ms() - self.t0
                    return
            for h in desk_windows(self.dflt):
                if h not in self.base_default and self._match(h):
                    self.hwnd, self.where, self.ms = h, "default", mono_ms() - self.t0
                    return
            time.sleep(0.02)

    def new_on_default(self):
        return [h for h in desk_windows(self.dflt) if h not in self.base_default and self._match(h)]

    def describe(self):
        hid = [h for h in desk_windows(self.hdesk) if klass(h) != "UAC Input Indicator"]
        return {"exit": self.proc.exit_code(), "hidden_windows": [{"class": klass(h), "image": image_of(pid_of(h))} for h in hid],
                "default_new": [{"class": klass(h), "image": image_of(pid_of(h))} for h in self.new_on_default()]}

    def close(self):
        pids = [self.proc.pid]
        hidden = desk_windows(self.hdesk, visible=False)
        pids += [pid_of(h) for h in hidden]
        for h in self.new_on_default():
            pid = pid_of(h)
            if pid in PROTECTED:  # the user's shell or frame host opened it: ask, never kill
                user32.PostMessageW(h, 0x0010, 0, 0)
            else:
                pids.append(pid)
        kill_new(pids)
        if self.app.get("fragment"):
            kill_by_cmdline(self.app["fragment"])
        if self.app["images"]:
            kill_new_images(self.app["images"])
        for _ in range(40):
            if not [h for h in desk_windows(self.hdesk) if klass(h) != "UAC Input Indicator"]:
                break
            time.sleep(0.05)
        if self.proc.handle:
            kernel32.CloseHandle(self.proc.handle)
        user32.CloseDesktop(self.dflt)


def token(n=8):
    return "".join(random.choices(string.ascii_lowercase, k=n))


def shot(ctx, h, method, path=None, timeout_ms=8000):
    args = [HDCAP, "shot", "--hwnd", str(h), "--method", method, "--timeout-ms", str(timeout_ms)]
    if path:
        args += ["--out", path]
    r = run_tool(ctx, args, timeout=30)
    rec = dict(r[-1]) if r else {"ok": False, "err": "no output"}
    if path and rec.get("ok") and os.path.exists(path):
        rec.update(degenerate_test(path))
        rec["magenta"], rec["green"] = colour_share(path, MAGENTA), colour_share(path, GREEN)
        rec["hash"] = pixels_hash(path)
    return rec


# ---------------------------------------------------------------- stages
def machine(out, _):
    lines = [f"run: {time.strftime('%Y-%m-%d %H:%M:%S %z')}"]
    ps = "(Get-CimInstance Win32_OperatingSystem | ForEach-Object {$_.Caption + ' ' + $_.Version}); (Get-CimInstance Win32_Processor).Name; [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1); (Get-CimInstance Win32_VideoController).Name; (Get-CimInstance Win32_Battery).BatteryStatus; (Get-CimInstance Win32_Battery).EstimatedChargeRemaining; [string](Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion').DisplayVersion; [string](Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion').UBR"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    lines += r.stdout.strip().splitlines()
    for name, path in (("chrome", CHROME), ("code", CODE), ("soffice", SOFFICE)):
        v = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Item '{path}').VersionInfo.ProductVersion"], capture_output=True, text=True).stdout.strip()
        lines.append(f"{name}: {v}")
    v = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-AppxPackage | Where-Object {$_.Name -match 'WindowsNotepad|WindowsCalculator|Microsoft.Paint'} | ForEach-Object {$_.Name+' '+$_.Version}"], capture_output=True, text=True).stdout.strip()
    lines += v.splitlines()
    lines.append(f"input desktop: {input_desktop_name()}")
    lines.append(f"screen dpi: {user32.GetDpiForSystem()}, size {user32.GetSystemMetrics(0)}x{user32.GetSystemMetrics(1)}")
    open(os.path.join(out, "machine.txt"), "w", encoding="utf8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


def launch(out, apps):
    """Q1. Where does each app's window appear? n=5, first dropped from timing."""
    path = os.path.join(out, "launch.jsonl")
    d = create_desktop()
    for name in apps:
        for i in range(5 if not name.startswith("explorer") else 3):
            r = Run(name, d)
            time.sleep(0.8)
            rec = dict(app=name, i=i, where=r.where, ms=round(r.ms, 1) if r.ms else None, spawn_err=r.err, **r.describe())
            jl(path, rec)
            print(name, i, rec["where"], rec["ms"], rec["exit"], [w["class"] for w in rec["hidden_windows"]], [w["class"] for w in rec["default_new"]], flush=True)
            r.close()
            time.sleep(0.6)
    user32.CloseDesktop(d)


def probe(out, apps):
    """The spec's probe (WGC) and the same probe through PrintWindow, 8,000 ms bound, n=5."""
    path = os.path.join(out, "probe.jsonl")
    pics = os.path.join(out, "pictures")
    os.makedirs(pics, exist_ok=True)
    d = create_desktop()
    for name in apps:
        for i in range(5):
            r = Run(name, d)
            rec = dict(app=name, i=i, where=r.where, window_ms=round(r.ms, 1) if r.ms else None)
            if r.where == "hidden":
                w = shot("thread", r.hwnd, "wgc", timeout_ms=8000)
                rec["wgc"] = {k: w.get(k) for k in ("ok", "err", "ms", "notes")}
                t0, first, tries = mono_ms(), None, 0
                f = os.path.join(pics, f"_probe.png")
                while mono_ms() - t0 < 8000:
                    tries += 1
                    s = shot("thread", r.hwnd, "printfull", f)
                    if s.get("ok") and s.get("verdict") != "degenerate":
                        first = dict(ms_from_window=round(mono_ms() - t0, 1), since_spawn=round(mono_ms() - r.t0, 1), sigma=s["sigma"], verdict=s["verdict"], tries=tries)
                        break
                    time.sleep(0.05)
                rec["printfull_first"] = first
                time.sleep(3)
                f2 = os.path.join(pics, f"probe-{name}.png")
                s = shot("thread", r.hwnd, "printfull", f2)
                rec["printfull_settled"] = {k: s.get(k) for k in ("ok", "sigma", "verdict", "w", "h", "err")}
            jl(path, rec)
            print(name, i, json.dumps(rec)[:280], flush=True)
            r.close()
            time.sleep(0.5)
    user32.CloseDesktop(d)


def capture(out, apps):
    """Q3, the crucial one. Every method from each context, n=3, first picture kept."""
    path = os.path.join(out, "capture.jsonl")
    pics = os.path.join(out, "pictures")
    os.makedirs(pics, exist_ok=True)
    d = create_desktop()
    # our own windows first: known pixels, known renderer
    own = {}
    for mode in ("gdi", "flip"):
        own[mode] = spawn_on(desk_path(), subprocess.list2cmdline([TESTWIN, "--mode", mode, "--title", f"WHD-{mode}", "--log", os.path.join(out, f"testwin-hidden-{mode}.jsonl")]))
    time.sleep(1.5)
    targets_ = [(f"testwin-{m}", next(h for h in desk_windows(d) if title(h) == f"WHD-{m}")) for m in own]

    def all_methods(name, h):
        for ctx in CTX:
            info = run_tool(ctx, [HDCAP, "info", "--hwnd", str(h)])
            jl(path, dict(app=name, ctx=ctx, kind="info", info=info))
            for tool in ("dwmthumb", "dxgidup"):
                a = [HDCAP, tool] + (["--hwnd", str(h)] if tool == "dwmthumb" else [])
                jl(path, dict(app=name, ctx=ctx, kind=tool, res=run_tool(ctx, a, timeout=20)))
            for m in METHODS:
                n = 2 if m == "wgc" else 3
                for i in range(n):
                    f = os.path.join(pics, f"{name}-{ctx}-{m}.png") if i == 0 else None
                    rec = shot(ctx, h, m, f, timeout_ms=8000)
                    if m == "deskdc" and ctx == "default" and f and os.path.exists(f):
                        os.remove(f)  # could be the user's real screen
                    jl(path, dict(app=name, ctx=ctx, method=m, i=i, **{k: rec.get(k) for k in ("ok", "ms", "w", "h", "err", "notes", "sigma", "near_mode", "verdict", "magenta", "green", "hash", "attach_error", "spawn_error")}))
                print(name, ctx, m, rec.get("ok"), rec.get("verdict"), rec.get("sigma"), rec.get("magenta"), (rec.get("err") or "")[:70], (rec.get("notes") or "")[:40], flush=True)

    for name, h in targets_:
        all_methods(name, h)
        # is it live? 11 pictures one second apart through the one method that can
        hashes = []
        for i in range(11):
            f = os.path.join(pics, "_live.png")
            s = shot("thread", h, "printfull", f)
            hashes.append(s.get("hash"))
            time.sleep(1)
        jl(path, dict(app=name, kind="live", method="printfull", distinct=len(set(hashes)), of=len(hashes)))
        print(name, "live", len(set(hashes)), "of", len(hashes), flush=True)
    kill_new([s.pid for s in own.values()])
    time.sleep(0.5)

    for name in apps:
        r = Run(name, d)
        if r.where != "hidden":
            jl(path, dict(app=name, kind="not-on-hidden", where=r.where))
            print(name, "not on hidden:", r.where, flush=True)
            r.close()
            continue
        time.sleep(6)  # let it finish starting
        all_methods(name, r.hwnd)
        r.close()
        time.sleep(0.5)
    user32.CloseDesktop(d)


CHROME_VARIANTS = {
    "default": [],
    "no-occlusion": ["--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"],
    "no-gpu": ["--disable-gpu"],
    "no-dcomp": ["--disable-direct-composition"],
    "no-gpu-compositing": ["--disable-gpu-compositing"],
}


def cdp_page(port, want="WHD-PATTERN", tries=120):
    for _ in range(tries):
        try:
            for t in targets(port):
                if t.get("type") == "page" and want in (t.get("title") or "") + (t.get("url") or ""):
                    return CDP(t["webSocketDebuggerUrl"])
        except OSError:
            pass
        time.sleep(0.25)
    return None


def page_stats(c):
    a = c.js("({r:window.__raf,t:window.__tick,v:document.visibilityState,h:document.hidden,f:document.hasFocus()})")
    time.sleep(2)
    b = c.js("({r:window.__raf,t:window.__tick})")
    return dict(visibility=a["v"], hidden=a["h"], has_focus=a["f"], raf_per_s=round((b["r"] - a["r"]) / 2, 1), tick_per_s=round((b["t"] - a["t"]) / 2, 1))


def cdp_shots(c, out_prefix, n=3):
    res = []
    for i in range(n):
        t = mono_ms()
        try:
            r = c.call("Page.captureScreenshot", {"format": "png"}, timeout=10)
        except OSError as e:
            res.append(dict(ok=False, err=str(e)[:200], ms=round(mono_ms() - t, 1)))
            continue
        ms = mono_ms() - t
        f = f"{out_prefix}-{i}.png"
        with open(f, "wb") as fh:
            fh.write(base64.b64decode(r["data"]))
        res.append(dict(ok=True, ms=round(ms, 1), **degenerate_test(f), magenta=colour_share(f, MAGENTA), hash=pixels_hash(f)))
        time.sleep(1)
    return res


def chrome(out, _):
    """Does Chromium draw there, by which measure, and which flags change it? Plus a control
    on the user's desktop, and VS Code by CDP."""
    path = os.path.join(out, "chrome.jsonl")
    pics = os.path.join(out, "pictures")
    os.makedirs(pics, exist_ok=True)
    d = create_desktop()

    def measure(label, r, ctx_list, port):
        c = cdp_page(port, "WHD-PATTERN" if r.app.get("title") == "WHD-PATTERN" else "")
        rec = dict(variant=label, where=r.where, window_ms=round(r.ms, 1) if r.ms else None)
        time.sleep(2)
        if c:
            try:
                rec["page"] = page_stats(c)
            except (OSError, KeyError, TypeError) as e:
                rec["page_err"] = repr(e)[:200]
            rec["cdp_shots"] = cdp_shots(c, os.path.join(pics, f"cdp-{label}"))
        for ctx in ctx_list:
            for m in ("printfull", "print", "windc", "wgc"):
                res = []
                for i in range(3 if m != "wgc" else 1):
                    f = os.path.join(pics, f"chrome-{label}-{ctx}-{m}.png") if i == 0 else None
                    s = shot(ctx, r.hwnd, m, f)
                    res.append({k: s.get(k) for k in ("ok", "ms", "sigma", "verdict", "magenta", "green", "err", "notes")})
                rec[f"{ctx}:{m}"] = res
            hashes = []
            for i in range(11):
                s = shot(ctx, r.hwnd, "printfull", os.path.join(pics, "_live.png"))
                hashes.append(s.get("hash"))
                time.sleep(1)
            rec[f"{ctx}:live_printfull_distinct"] = len({x for x in hashes if x})
        if c:
            try:
                rec["page_after"] = page_stats(c)
            except (OSError, KeyError, TypeError) as e:
                rec["page_after_err"] = repr(e)[:200]
            c.close()
        return rec

    for label, flags in CHROME_VARIANTS.items():
        for rep in range(2):
            port = free_port()
            r = Run("chrome", d, port=port, extra=flags)
            if r.where != "hidden":
                jl(path, dict(variant=label, rep=rep, where=r.where))
                r.close()
                continue
            rec = measure(label, r, ["thread"], port)
            rec["rep"] = rep
            jl(path, rec)
            print(label, rep, json.dumps({k: rec.get(k) for k in ("page", "thread:live_printfull_distinct")}), [x.get("verdict") for x in rec.get("thread:printfull", [])], [x.get("magenta") for x in rec.get("thread:printfull", [])], flush=True)
            r.close()
            time.sleep(1)

    # VS Code, by CDP and by pictures
    port = free_port()
    r = Run("vscode", d, port=port)
    if r.where == "hidden":
        time.sleep(6)
        rec = dict(variant="vscode", where=r.where)
        c = cdp_page(port, "")
        if c:
            try:
                rec["page"] = c.js("({v:document.visibilityState,h:document.hidden,f:document.hasFocus()})")
            except (OSError, KeyError) as e:
                rec["page_err"] = repr(e)[:200]
            rec["cdp_shots"] = cdp_shots(c, os.path.join(pics, "cdp-vscode"))
            c.close()
        for m in ("printfull", "print", "windc", "wgc"):
            f = os.path.join(pics, f"vscode-thread-{m}.png")
            s = shot("thread", r.hwnd, m, f)
            rec[f"thread:{m}"] = {k: s.get(k) for k in ("ok", "ms", "sigma", "verdict", "err", "notes")}
        jl(path, rec)
        print(json.dumps(rec)[:600], flush=True)
    r.close()

    # control: the same on the user's desktop, in a small window of ours
    if not wait_idle(20, 600):
        jl(path, dict(variant="control", skipped="user active for 10 minutes"))
    else:
        port = free_port()
        r = Run("chrome", d, desk=None, port=port)
        # with no lpDesktop it inherits Default: its window is expected on Default
        rec = measure("control-on-default", r, ["default"], port)
        jl(path, rec)
        print("control", json.dumps({k: rec.get(k) for k in ("where", "page", "default:live_printfull_distinct")}), [x.get("verdict") for x in rec.get("default:wgc", [])], flush=True)
        r.close()
        own = {}
        for mode in ("gdi", "flip"):
            own[mode] = spawn_on(None, subprocess.list2cmdline([TESTWIN, "--mode", mode, "--title", f"WHD-{mode}", "--log", os.path.join(out, f"testwin-default-{mode}.jsonl"), "--x", "60", "--y", "60", "--w", "480", "--h", "300"]))
        time.sleep(1.5)
        dd = open_default()
        for mode in ("gdi", "flip"):
            h = next((x for x in desk_windows(dd) if title(x) == f"WHD-{mode}"), None)
            if not h:
                continue
            rec = dict(variant=f"control-testwin-{mode}")
            for m in ("wgc", "printfull", "print", "windc"):
                f = os.path.join(pics, f"control-testwin-{mode}-{m}.png")
                s = shot("default", h, m, f)
                rec[m] = {k: s.get(k) for k in ("ok", "ms", "sigma", "verdict", "magenta", "green", "err", "notes")}
            jl(path, rec)
            print(json.dumps(rec)[:500], flush=True)
        kill_new([s.pid for s in own.values()])
        user32.CloseDesktop(dd)
    user32.CloseDesktop(d)


UIA_PLAN = {
    "notepad": dict(set_types="Document,Edit", press="File", press_types="MenuItem,Button"),
    "calc": dict(press="Seven", press_types="Button"),
    "paint": dict(press="File", press_types="MenuItem,Button"),
    "libreoffice": dict(set_types="Edit", press="File", press_types="MenuItem"),
    "chrome": dict(set_types="Edit", press="Press me", press_types="Button", extra=["--force-renderer-accessibility"]),
    "vscode": dict(set_types="Edit,Document", press="File", press_types="MenuItem", extra=["--force-renderer-accessibility"]),
    "explorer-separate": dict(press="Home", press_types="TabItem,Button,MenuItem"),
}


def uia(out, apps):
    """Q2. Read and press, from each context. Tree reads n=11 (first dropped) from the attached
    thread and n=3 from elsewhere. Set value n=10."""
    path = os.path.join(out, "uia.jsonl")
    pics = os.path.join(out, "pictures")
    os.makedirs(pics, exist_ok=True)
    d = create_desktop()
    for name in apps:
        plan = UIA_PLAN.get(name)
        if not plan:
            continue
        port = free_port() if name in ("chrome", "vscode") else None
        r = Run(name, d, port=port, extra=plan.get("extra", ()))
        if r.where != "hidden":
            jl(path, dict(app=name, skipped=f"not on hidden: {r.where}"))
            print(name, "not on hidden", r.where, flush=True)
            r.close()
            continue
        time.sleep(5)
        for ctx in CTX:
            res = run_tool(ctx, [PY, UIA, "dump", "--hwnd", str(r.hwnd), "--n", "11" if ctx == "thread" else "3"], timeout=280)
            for x in res:
                jl(path, dict(app=name, ctx=ctx, op="dump", **x))
            print(name, ctx, "dump", json.dumps(res[-1])[:200], flush=True)
        if plan.get("set_types"):
            for ctx in ("thread", "proc", "default"):
                for i in range(10 if ctx == "thread" else 3):
                    tok = token()
                    res = run_tool(ctx, [PY, UIA, "setvalue", "--hwnd", str(r.hwnd), "--types", plan["set_types"], "--text", tok], timeout=60)
                    jl(path, dict(app=name, ctx=ctx, op="setvalue", i=i, **(res[-1] if res else {})))
                print(name, ctx, "setvalue", json.dumps(res[-1] if res else {})[:220], flush=True)
            f = os.path.join(pics, f"uia-{name}-after-set.png")
            s = shot("thread", r.hwnd, "printfull", f)
            jl(path, dict(app=name, op="picture-after-set", sigma=s.get("sigma"), hash=s.get("hash")))
        if name == "chrome":
            c = cdp_page(port)
            before = c.js("window.__clicks||0") if c else None
            res = run_tool("thread", [PY, UIA, "press", "--hwnd", str(r.hwnd), "--name", "Press me", "--types", "Button", "--settle", "0.5"], timeout=60)
            after = c.js("window.__clicks||0") if c else None
            jl(path, dict(app=name, ctx="thread", op="press", clicks_before=before, clicks_after=after, **(res[-1] if res else {})))
            print(name, "press", before, after, json.dumps(res[-1] if res else {})[:200], flush=True)
            if c:
                c.close()
        elif plan.get("press"):
            for ctx in ("thread", "proc", "default"):
                f0 = os.path.join(pics, "_b.png")
                s0 = shot("thread", r.hwnd, "printfull", f0)
                res = run_tool(ctx, [PY, UIA, "press", "--hwnd", str(r.hwnd), "--name", plan["press"], "--types", plan["press_types"]], timeout=90)
                time.sleep(0.5)
                f1 = os.path.join(pics, f"uia-{name}-after-press-{ctx}.png")
                s1 = shot("thread", r.hwnd, "printfull", f1)
                hid = [klass(h) for h in desk_windows(d) if klass(h) != "UAC Input Indicator"]
                jl(path, dict(app=name, ctx=ctx, op="press", pixels_changed=(s0.get("hash") != s1.get("hash")), hidden_classes=hid, **(res[-1] if res else {})))
                print(name, ctx, "press", s0.get("hash") != s1.get("hash"), json.dumps(res[-1] if res else {})[:220], flush=True)
                # close the menu between contexts: Escape posted to the window
                for h in (r.hwnd,):
                    user32.PostMessageW(h, 0x0100, 0x1B, 0)
                    user32.PostMessageW(h, 0x0101, 0x1B, 0xC0000000)
                time.sleep(0.5)
        r.close()
        time.sleep(0.5)
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- posted input
WM_KEYDOWN, WM_KEYUP, WM_CHAR, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE = 0x100, 0x101, 0x102, 0x201, 0x202, 0x200
user32.AttachThreadInput.argtypes = [W.DWORD, W.DWORD, W.BOOL]
user32.SetKeyboardState.argtypes = [ctypes.c_void_p]
user32.GetKeyboardState.argtypes = [ctypes.c_void_p]


def post_chars(h, text, also_keys=False):
    ok = True
    for ch in text:
        vk = ord(ch.upper())
        if also_keys:
            ok &= bool(user32.PostMessageW(h, WM_KEYDOWN, vk, 1))
        ok &= bool(user32.PostMessageW(h, WM_CHAR, ord(ch), 1))
        if also_keys:
            ok &= bool(user32.PostMessageW(h, WM_KEYUP, vk, 0xC0000001))
    return ok, ctypes.get_last_error()


def child_of_class(h, cls):
    return next((c for c in children(h) if klass(c) == cls), None)


def post(out, apps):
    """Q4, the spec's mechanism: PostMessage. From an attached thread and an unattached one."""
    path = os.path.join(out, "post.jsonl")
    d = create_desktop()

    def from_ctx(ctx, fn):
        if ctx == "thread":
            return in_thread_on(HIDDEN, fn)
        return {"value": fn()}

    # our own window: exact view of what arrives, and the key-state claim
    logf = os.path.join(out, "testwin-post.jsonl")
    own = spawn_on(desk_path(), subprocess.list2cmdline([TESTWIN, "--mode", "gdi", "--title", "WHD-gdi", "--log", logf]))
    time.sleep(1.0)
    h = next(x for x in desk_windows(d) if title(x) == "WHD-gdi")

    def log_since(pos):
        with open(logf, encoding="utf8") as f:
            f.seek(pos)
            return [json.loads(x) for x in f if x.strip()]

    for ctx in ("thread", "default"):
        for i in range(10):
            pos = os.path.getsize(logf)
            tok = token()
            res = from_ctx(ctx, lambda: post_chars(h, tok))
            time.sleep(0.2)
            got = "".join(chr(x["w"]) for x in log_since(pos) if x.get("msg") == "WM_CHAR")
            jl(path, dict(app="testwin", ctx=ctx, kind="WM_CHAR", i=i, match=got == tok, res=res))
        print("testwin", ctx, "WM_CHAR last match:", got == tok, res, flush=True)
    # posted Ctrl: does the key state change?
    pos = os.path.getsize(logf)
    res = from_ctx("thread", lambda: (user32.PostMessageW(h, WM_KEYDOWN, 0x11, 1), user32.PostMessageW(h, WM_KEYDOWN, 0x41, 1), user32.PostMessageW(h, WM_KEYUP, 0x41, 0xC0000001), user32.PostMessageW(h, WM_KEYUP, 0x11, 0xC0000001)))
    time.sleep(0.2)
    rows = [x for x in log_since(pos) if x.get("msg") == "WM_KEYDOWN"]
    jl(path, dict(app="testwin", kind="posted-ctrl", rows=rows))
    print("posted ctrl rows:", rows[:2], flush=True)

    # AttachThreadInput + SetKeyboardState: can the state be set for that thread's queue?
    def with_state():
        tid = user32.GetWindowThreadProcessId(h, None)
        me = kernel32.GetCurrentThreadId()
        a = user32.AttachThreadInput(me, tid, True)
        st = (ctypes.c_ubyte * 256)()
        user32.GetKeyboardState(st)
        st[0x11] = 0x80
        s = user32.SetKeyboardState(st)
        user32.PostMessageW(h, WM_KEYDOWN, 0x41, 1)
        user32.PostMessageW(h, WM_KEYUP, 0x41, 0xC0000001)
        time.sleep(0.15)
        st[0x11] = 0
        user32.SetKeyboardState(st)
        user32.AttachThreadInput(me, tid, False)
        return a, s, ctypes.get_last_error()

    pos = os.path.getsize(logf)
    res = in_thread_on(HIDDEN, with_state)
    time.sleep(0.2)
    rows = [x for x in log_since(pos) if x.get("msg") == "WM_KEYDOWN"]
    jl(path, dict(app="testwin", kind="attach-setkeyboardstate", res=res, rows=rows))
    print("attach+state:", res, rows[:1], flush=True)
    # mouse
    pos = os.path.getsize(logf)
    res = from_ctx("thread", lambda: (user32.PostMessageW(h, WM_LBUTTONDOWN, 1, (100 << 16) | 100), user32.PostMessageW(h, WM_LBUTTONUP, 0, (100 << 16) | 100)))
    time.sleep(0.2)
    jl(path, dict(app="testwin", kind="mouse", res=res, rows=[x["msg"] for x in log_since(pos) if "msg" in x]))
    kill_new([own.pid])

    # the apps
    for name in apps:
        port = free_port() if name in ("chrome", "vscode") else None
        r = Run(name, d, port=port, extra=["--force-renderer-accessibility"] if port else ())
        if r.where != "hidden":
            jl(path, dict(app=name, skipped=f"not on hidden: {r.where}"))
            print(name, "not on hidden", r.where, flush=True)
            r.close()
            continue
        time.sleep(6)
        kids = sorted({klass(c) for c in children(r.hwnd)})
        jl(path, dict(app=name, kind="children", classes=kids))
        print(name, "children", kids, flush=True)
        if name == "notepad":
            tgt = {"RichEditD2DPT": child_of_class(r.hwnd, "RichEditD2DPT"), "top": r.hwnd}
            has = lambda t: (run_tool("thread", [PY, UIA, "has", "--hwnd", str(r.hwnd), "--text", t], timeout=60) or [{}])[-1].get("found")
            for ctx in ("thread", "default"):
                for tn, th in tgt.items():
                    if not th:
                        continue
                    for i in range(10):
                        tok = token()
                        res = from_ctx(ctx, lambda: post_chars(th, tok))
                        time.sleep(0.25)
                        hit = has(tok)
                        jl(path, dict(app=name, ctx=ctx, target=tn, kind="WM_CHAR", i=i, match=bool(hit), res=res))
                    print(name, ctx, tn, "match", hit, res, flush=True)
            # chord through posting: Ctrl+A then a character replaces everything if it worked
            th = tgt.get("RichEditD2DPT") or r.hwnd
            tok = token()
            in_thread_on(HIDDEN, lambda: post_chars(th, tok))
            time.sleep(0.3)
            in_thread_on(HIDDEN, lambda: (user32.PostMessageW(th, WM_KEYDOWN, 0x11, 1), user32.PostMessageW(th, WM_KEYDOWN, 0x41, 1), user32.PostMessageW(th, WM_KEYUP, 0x41, 0xC0000001), user32.PostMessageW(th, WM_KEYUP, 0x11, 0xC0000001)))
            time.sleep(0.2)
            in_thread_on(HIDDEN, lambda: post_chars(th, "Q"))
            time.sleep(0.3)
            survived = has(tok)
            jl(path, dict(app=name, kind="posted-ctrl-a", earlier_text_survived=bool(survived)))
            print(name, "posted ctrl+a: earlier text survived:", survived, flush=True)
            # the same chord with the target thread's key state set first (AttachThreadInput)
            def state_chord():
                tid = user32.GetWindowThreadProcessId(th, None)
                me = kernel32.GetCurrentThreadId()
                a_ = user32.AttachThreadInput(me, tid, True)
                st = (ctypes.c_ubyte * 256)()
                user32.GetKeyboardState(st)
                st[0x11] = 0x80
                s_ = user32.SetKeyboardState(st)
                user32.PostMessageW(th, WM_KEYDOWN, 0x41, 1)
                user32.PostMessageW(th, WM_KEYUP, 0x41, 0xC0000001)
                time.sleep(0.25)
                st[0x11] = 0
                user32.SetKeyboardState(st)
                user32.AttachThreadInput(me, tid, False)
                return a_, s_
            for i in range(5):
                tok = token()
                in_thread_on(HIDDEN, lambda: post_chars(th, tok))
                time.sleep(0.3)
                res = in_thread_on(HIDDEN, state_chord)
                in_thread_on(HIDDEN, lambda: post_chars(th, "Q"))
                time.sleep(0.3)
                survived = has(tok)
                jl(path, dict(app=name, kind="attach-state-ctrl-a", i=i, res=res, earlier_text_survived=bool(survived)))
            print(name, "attach+state ctrl+a: earlier text survived:", survived, res, flush=True)
        elif name in ("chrome", "vscode"):
            c = cdp_page(port, "WHD-PATTERN" if name == "chrome" else "")
            render = child_of_class(r.hwnd, "Chrome_RenderWidgetHostHWND")
            tgt = {"top": r.hwnd, "render": render}
            if name == "chrome":
                reset = lambda: c.js("a.value='';a.focus();1")
                read = lambda t: t in (c.js("a.value") or "")
            else:
                reset = lambda: 1
                read = lambda t: t in (c.js("document.querySelector('.view-lines')?.innerText||''") or "")
            jl(path, dict(app=name, kind="focus-state", state=c.js("({f:document.hasFocus(),a:document.activeElement&&document.activeElement.tagName})")))
            for ctx in ("thread", "default"):
                for tn, th in tgt.items():
                    if not th:
                        continue
                    for how, keys in (("WM_CHAR", False), ("KEYDOWN+CHAR+KEYUP", True)):
                        for i in range(10):
                            reset()
                            tok = token()
                            res = from_ctx(ctx, lambda: post_chars(th, tok, keys))
                            time.sleep(0.3)
                            hit = read(tok)
                            jl(path, dict(app=name, ctx=ctx, target=tn, kind=how, i=i, match=bool(hit), res=res))
                        print(name, ctx, tn, how, "last match", hit, res, flush=True)
            if name == "chrome":
                # a mouse click on the button, posted
                rc = c.js("(()=>{const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,devicePixelRatio]})()")
                x, y = int(rc[0] * rc[2]), int(rc[1] * rc[2])
                for tn, th in tgt.items():
                    if not th:
                        continue
                    before = c.js("window.__clicks||0")
                    for i in range(5):
                        in_thread_on(HIDDEN, lambda: (user32.PostMessageW(th, WM_MOUSEMOVE, 0, (y << 16) | x), user32.PostMessageW(th, WM_LBUTTONDOWN, 1, (y << 16) | x), user32.PostMessageW(th, WM_LBUTTONUP, 0, (y << 16) | x)))
                        time.sleep(0.25)
                    after = c.js("window.__clicks||0")
                    jl(path, dict(app=name, target=tn, kind="mouse-click", n=5, clicks=after - before))
                    print(name, tn, "posted clicks registered:", after - before, "of 5", flush=True)
            c.close()
        elif name == "libreoffice":
            has = lambda t: (run_tool("thread", [PY, UIA, "has", "--hwnd", str(r.hwnd), "--text", t], timeout=90) or [{}])[-1].get("found")
            for how, keys in (("WM_CHAR", False), ("KEYDOWN+CHAR+KEYUP", True)):
                for i in range(5):
                    tok = token()
                    res = in_thread_on(HIDDEN, lambda: post_chars(r.hwnd, tok, keys))
                    time.sleep(0.5)
                    hit = has(tok)
                    jl(path, dict(app=name, ctx="thread", target="top", kind=how, i=i, match=bool(hit), res=res))
                    # Enter commits the cell, so the next token starts clean
                    in_thread_on(HIDDEN, lambda: (user32.PostMessageW(r.hwnd, WM_KEYDOWN, 0x0D, 1), user32.PostMessageW(r.hwnd, WM_KEYUP, 0x0D, 0xC0000001)))
                    time.sleep(0.3)
                print(name, how, "last match", hit, res, flush=True)
        elif name == "paint":
            pics = os.path.join(out, "pictures")
            os.makedirs(pics, exist_ok=True)
            kid = child_of_class(r.hwnd, "MSPaintView") or r.hwnd
            jl(path, dict(app=name, kind="canvas", target=klass(kid)))
            a = shot("thread", r.hwnd, "printfull", os.path.join(pics, "_p0.png"))
            for _ in range(3):
                in_thread_on(HIDDEN, lambda: [user32.PostMessageW(kid, WM_LBUTTONDOWN, 1, (300 << 16) | 200), *[user32.PostMessageW(kid, WM_MOUSEMOVE, 1, (300 << 16) | (200 + 6 * i)) for i in range(40)], user32.PostMessageW(kid, WM_LBUTTONUP, 0, (300 << 16) | 440)])
                time.sleep(0.3)
            b = shot("thread", r.hwnd, "printfull", os.path.join(pics, "post-paint-after-drag.png"))
            jl(path, dict(app=name, kind="drag", pixels_changed=a.get("hash") != b.get("hash")))
            print(name, "posted drag changed pixels:", a.get("hash") != b.get("hash"), flush=True)
        r.close()
        time.sleep(0.5)
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- SendInput
def sendinput(out, _):
    """Q4. SendInput from the hidden desktop. Where do the keys go? A catcher window of ours
    is verified foreground before every send, and a real key press stops the stage."""
    path = os.path.join(out, "sendinput.jsonl")
    d = create_desktop()
    logf = os.path.join(out, "testwin-sendinput.jsonl")
    own = spawn_on(desk_path(), subprocess.list2cmdline([TESTWIN, "--mode", "gdi", "--title", "WHD-gdi", "--log", logf]))
    np = Run("notepad", d)
    time.sleep(2)
    if not wait_idle(20, 900):
        jl(path, dict(skipped="user active for 15 minutes"))
        print("skipped: user active")
        np.close()
        kill_new([own.pid])
        return
    prev_fg = user32.GetForegroundWindow()
    catchf = os.path.join(out, "catcher.jsonl")
    catcher = spawn_on(None, subprocess.list2cmdline([PY, os.path.join(HERE, "catcher.py"), catchf]))
    dd = open_default()
    t_end = time.time() + 15
    ch = None
    while time.time() < t_end and not ch:
        ch = next((x for x in desk_windows(dd) if title(x) == "WHD-CATCHER"), None)
        time.sleep(0.1)
    if not ch:
        print("catcher did not appear")
        kill_new([catcher.pid, own.pid])
        np.close()
        return
    time.sleep(0.5)

    sys.path.insert(0, os.path.dirname(HERE))
    import winhelp  # F24 tap unlocks SetForegroundWindow

    def real_keys():
        try:
            return sum(1 for ln in open(catchf, encoding="utf8") if '"real"' in ln)
        except OSError:
            return 0

    def injected():
        try:
            return sum(1 for ln in open(catchf, encoding="utf8") if '"injected"' in ln)
        except OSError:
            return 0

    def field():
        try:
            return open(catchf + ".field", encoding="utf8").read()
        except OSError:
            return ""

    aborted = None
    for ctx in ("default", "thread", "proc"):
        for i in range(10):
            if real_keys():
                aborted = "real key press seen: stopped sending"
                break
            if not winhelp.foreground(ch) or user32.GetForegroundWindow() != ch:
                aborted = "could not hold the foreground on the catcher"
                break
            if input_desktop_name() != "Default":
                aborted = f"input desktop is {input_desktop_name()}"
                break
            tok = token()
            pos = os.path.getsize(logf)
            before = injected()
            res = run_tool(ctx, [PY, INP, "keys", "--text", tok], timeout=30)
            time.sleep(0.4)
            with open(logf, encoding="utf8") as f:
                f.seek(pos)
                rows = [json.loads(x) for x in f if x.strip()]
            got_hidden = "".join(chr(x["w"]) for x in rows if x.get("msg") == "WM_CHAR")
            nphit = (run_tool("thread", [PY, UIA, "has", "--hwnd", str(np.hwnd), "--text", tok], timeout=60) or [{}])[-1].get("found") if np.where == "hidden" else None
            rec = dict(ctx=ctx, i=i, sent=(res[-1] if res else {}), injected_seen_by_hook=injected() - before, in_catcher=tok in field(), in_hidden_testwin=got_hidden == tok, in_hidden_notepad=bool(nphit))
            jl(path, rec)
        if aborted:
            break
        print(ctx, json.dumps(rec)[:300], flush=True)
    # a one-pixel mouse move, from each context. The pointer is read back on the user's desktop.
    if not aborted:
        for ctx in ("default", "thread", "proc"):
            for i in range(3):
                p0 = W.POINT()
                user32.GetCursorPos(ctypes.byref(p0))
                res = run_tool(ctx, [PY, INP, "mouse", "--dx", "1"], timeout=30)
                time.sleep(0.15)
                p1 = W.POINT()
                user32.GetCursorPos(ctypes.byref(p1))
                jl(path, dict(ctx=ctx, kind="mouse", i=i, sent=(res[-1] if res else {}), moved=(p1.x != p0.x or p1.y != p0.y)))
                user32.SetCursorPos(p0.x, p0.y)
            print(ctx, "mouse moved:", p1.x != p0.x, res, flush=True)
    jl(path, dict(aborted=aborted, real_keys=real_keys()))
    print("aborted:", aborted, "real keys:", real_keys(), flush=True)
    kill_new([catcher.pid, own.pid])
    np.close()
    time.sleep(0.3)
    if prev_fg:
        winhelp.foreground(prev_fg)
    user32.CloseDesktop(dd)
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- clipboard
def clip(out, _):
    """Q5. The user's clipboard is saved first (in memory, never logged) and put back."""
    import win32clipboard as wc
    path = os.path.join(out, "clip.jsonl")
    d = create_desktop()
    saved = []
    for _try in range(20):
        try:
            wc.OpenClipboard()
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.25)
    try:
        fmt = wc.EnumClipboardFormats(0)
        while fmt:
            try:
                data = wc.GetClipboardDataHandle(fmt)
                if fmt not in (2, 3, 9, 14, 8, 17):  # GDI handles and synthesised formats
                    raw = wc.GetClipboardData(fmt)
                    saved.append((fmt, raw))
                elif fmt in (8, 17):
                    saved.append((fmt, wc.GetClipboardData(fmt)))
            except Exception:  # noqa: BLE001  a format that cannot be copied is not kept
                pass
            fmt = wc.EnumClipboardFormats(fmt)
    finally:
        wc.CloseClipboard()
    jl(path, dict(kind="saved-formats", count=len(saved)))
    print("clipboard formats saved:", len(saved), flush=True)
    try:
        for writer, reader in (("default", "thread"), ("default", "proc"), ("thread", "default"), ("proc", "default"), ("thread", "proc")):
            hits = 0
            for i in range(10):
                tok = "whd-" + token(10)
                w = run_tool(writer, [PY, INP, "clipset", "--text", tok], timeout=30)
                time.sleep(0.1)
                r = run_tool(reader, [PY, INP, "clipget", "--expect", tok], timeout=30)
                rr = r[-1] if r else {}
                hits += bool(rr.get("match"))
                jl(path, dict(kind="clip", writer=writer, reader=reader, i=i, w=w[-1] if w else None, r=rr))
            print("clipboard", writer, "->", reader, hits, "/ 10", rr, flush=True)
        tok = "whdatom" + token(6)
        add = run_tool("default", [PY, INP, "atomadd", "--text", tok])
        find = run_tool("thread", [PY, INP, "atomfind", "--text", tok])
        run_tool("default", [PY, INP, "atomdel", "--text", tok])
        jl(path, dict(kind="atom", add=add, find=find))
        print("atom", add, find, flush=True)
    finally:
        for _try in range(20):
            try:
                wc.OpenClipboard()
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        try:
            wc.EmptyClipboard()
            for f, raw in saved:
                try:
                    wc.SetClipboardData(f, raw)
                except Exception:  # noqa: BLE001
                    pass
        finally:
            wc.CloseClipboard()
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- sound
def audio(out, _):
    """Q6. A near-silent tone (gain 0.002) from Chrome on the hidden desktop. Does it open an
    audio session and move the output meter?"""
    sys.path.insert(0, os.path.join(HERE, "pylib"))
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
    from comtypes import CLSCTX_ALL
    path = os.path.join(out, "audio.jsonl")
    d = create_desktop()
    page = "file:///" + os.path.join(HERE, "pages", "tone.html").replace("\\", "/")
    with open(os.path.join(HERE, "pages", "tone.html"), "w") as f:
        f.write("<!doctype html><title>WHD-TONE</title><script>const c=new AudioContext();const o=c.createOscillator();const g=c.createGain();g.gain.value=0.002;o.connect(g).connect(c.destination);o.start();setTimeout(()=>{o.stop();c.close()},6000)</script>")
    APPS["chrome-tone"] = dict(cmd=lambda p, x=(): chrome_cmd("tone", p, ["--autoplay-policy=no-user-gesture-required"], url=page), classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("tone"), title="WHD-TONE")
    dev = AudioUtilities.GetSpeakers()
    raw = getattr(dev, "_dev", dev)
    meter = raw.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None).QueryInterface(IAudioMeterInformation)
    for i in range(3):
        r = Run("chrome-tone", d)
        time.sleep(2.5)
        peaks = []
        for _ in range(20):
            peaks.append(round(meter.GetPeakValue(), 6) if meter else None)
            time.sleep(0.1)
        kids = set()
        try:
            for p in psutil.process_iter(["pid", "cmdline"]):
                if any(prof("tone") in a for a in (p.info["cmdline"] or [])):
                    kids.add(p.pid)
        except psutil.Error:
            pass
        sess = []
        for s in AudioUtilities.GetAllSessions():
            if s.Process and s.Process.pid in kids:
                sess.append(dict(image=s.Process.name(), state=s.State))
        rec = dict(i=i, where=r.where, sessions=sess, peak_max=max(p for p in peaks if p is not None) if meter else None)
        jl(path, rec)
        print(json.dumps(rec), flush=True)
        r.close()
        time.sleep(1)
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- hand-off
def handoff(out, _):
    """A copy of the app already runs on another desktop, the way the user's would. Launching
    it for the run: where does the new window go? Uses a stand-in desktop first, then the
    real one for the two apps that matter (fixtures and fresh profiles only)."""
    path = os.path.join(out, "handoff.jsonl")
    d = create_desktop()
    std = create_desktop("HabitStandin")
    dflt = open_default()

    def count(hd, app):
        return [h for h in desk_windows(hd) if klass(h) in app["classes"] and (app.get("title") or "") in title(h)]

    for label, first_desk, first_hd in (("standin", desk_path("HabitStandin"), std), ("real-default", None, dflt)):
        for name in ("notepad", "chrome", "vscode", "libreoffice", "paint"):
            if label == "real-default" and name not in ("notepad", "chrome"):
                continue
            if label == "real-default" and not wait_idle(20, 300):
                jl(path, dict(app=name, label=label, skipped="user active"))
                continue
            for i in range(3):
                app = APPS[name]
                a = Run(name, first_hd if first_hd != dflt else d, desk=first_desk)
                # Run looks on the hidden handle it was given and on Default
                time.sleep(4)
                n_first, n_hidden = len(count(first_hd, app)), len(count(d, app))
                t = mono_ms()
                b = spawn_on(desk_path(), subprocess.list2cmdline(app["cmd"](None, ())), no_window=False)
                time.sleep(6)
                code = b.exit_code()
                m_first, m_hidden = len(count(first_hd, app)), len(count(d, app))
                rec = dict(app=name, label=label, i=i, first_before=n_first, hidden_before=n_hidden, first_after=m_first, hidden_after=m_hidden, launcher_exit=code)
                jl(path, rec)
                print(json.dumps(rec), flush=True)
                # remove everything: new windows on either desktop, then the app by profile or image
                for hd in (first_hd, d):
                    if hd == dflt:
                        continue
                    kill_new([pid_of(h) for h in desk_windows(hd, visible=False)])
                kill_new([b.pid])
                a.close()
                if app.get("fragment"):
                    kill_by_cmdline(app["fragment"])
                if app["images"]:
                    kill_new_images(app["images"])
                time.sleep(1)
    user32.CloseDesktop(dflt)
    user32.CloseDesktop(std)
    user32.CloseDesktop(d)


# ---------------------------------------------------------------- a separate window station
def winsta(out, _):
    """The spec's route to clipboard isolation: a separate window station. Can our window live
    there, can it be read, is the clipboard separate, can it be photographed, and does a real
    app start there?"""
    path = os.path.join(out, "winsta.jsonl")
    user32.CreateWindowStationW.restype = W.HANDLE
    user32.CreateWindowStationW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID]
    user32.SetProcessWindowStation.argtypes = [W.HANDLE]
    user32.GetProcessWindowStation.restype = W.HANDLE
    # A name needs rights a normal user lacks (error 5, first run). No name: Windows picks one.
    ws = user32.CreateWindowStationW("HabitWS", 0, 0x37F, None)
    jl(path, dict(kind="create-winsta", named=True, ok=bool(ws), err=ctypes.get_last_error()))
    if not ws:
        ws = user32.CreateWindowStationW(None, 0, 0x37F, None)
        jl(path, dict(kind="create-winsta", named=False, ok=bool(ws), err=ctypes.get_last_error()))
    print("winsta:", bool(ws), ctypes.get_last_error(), flush=True)
    if not ws:
        return
    ws_name = object_name(ws)
    jl(path, dict(kind="winsta-name-kind", service_style=ws_name.startswith("Service-")))
    old = user32.GetProcessWindowStation()
    user32.SetProcessWindowStation(ws)
    dk = user32.CreateDesktopW("HabitDesk", None, None, 0, GENERIC_ALL, None)
    err = ctypes.get_last_error()
    user32.SetProcessWindowStation(old)
    jl(path, dict(kind="create-desktop", ok=bool(dk), err=err))
    print("desktop in winsta:", bool(dk), err, flush=True)
    if not dk:
        return
    dp = ws_name + r"\HabitDesk"
    logf = os.path.join(out, "testwin-winsta.jsonl")
    tw = spawn_on(dp, subprocess.list2cmdline([TESTWIN, "--mode", "gdi", "--title", "WHD-gdi", "--log", logf]))
    time.sleep(1.5)
    jl(path, dict(kind="testwin", exit=tw.exit_code(), log_size=os.path.getsize(logf) if os.path.exists(logf) else None))
    print("testwin exit:", tw.exit_code(), flush=True)
    pics = os.path.join(out, "pictures")
    os.makedirs(pics, exist_ok=True)
    tmp = os.path.join(out, "_ws.txt")
    # the capture tool, inside the same station; the window is found by title there
    for m in ("printfull", "print", "wgc"):
        f = os.path.join(pics, f"winsta-testwin-{m}.png")
        s = spawn_on(dp, subprocess.list2cmdline([HDCAP, "shot", "--title", "WHD-gdi", "--method", m, "--out", f, "--timeout-ms", "4000"]), stdout_path=tmp)
        s.wait(15000)
        txt = open(tmp, encoding="utf8", errors="replace").read() if os.path.exists(tmp) else ""
        os.remove(tmp)
        rec = dict(kind="capture", method=m, raw=txt[:400])
        if os.path.exists(f):
            rec.update(degenerate_test(f))
            rec["magenta"] = colour_share(f, MAGENTA)
        jl(path, rec)
        print(m, json.dumps(rec)[:300], flush=True)
    # clipboard: set inside the station, read outside, and back
    tok = "whd-" + token(10)
    s = spawn_on(dp, subprocess.list2cmdline([PY, INP, "clipset", "--text", tok]), stdout_path=tmp)
    s.wait(20000)
    inside_set = open(tmp, encoding="utf8", errors="replace").read()[:300] if os.path.exists(tmp) else ""
    if os.path.exists(tmp):
        os.remove(tmp)
    r = run_tool("default", [PY, INP, "clipget", "--expect", tok])
    jl(path, dict(kind="clip-out", inside_set=inside_set, outside_saw_it=(r[-1] if r else {}).get("match")))
    print("clip set inside:", inside_set[:120], "outside saw:", r[-1] if r else None, flush=True)
    # a real app there
    for name in ("notepad", "chrome"):
        app = APPS[name]
        b = spawn_on(dp, subprocess.list2cmdline(app["cmd"](None, ())), no_window=False)
        time.sleep(7)
        rec = dict(kind="app", app=name, spawn_err=b.error, exit=b.exit_code(), exit_hex=hex(b.exit_code()) if b.exit_code() else None)
        lst = desk_windows(dk)
        rec["windows"] = sorted({klass(h) for h in lst})
        jl(path, rec)
        print(json.dumps(rec), flush=True)
        kill_new([pid_of(h) for h in desk_windows(dk, visible=False)] + [b.pid])
        if app.get("fragment"):
            kill_by_cmdline(app["fragment"])
        if app["images"]:
            kill_new_images(app["images"])
    kill_new([tw.pid])
    time.sleep(0.5)
    user32.CloseDesktop(dk)
    user32.CloseWindowStation(ws)


def uiactl(out, apps):
    """Control: the same UIA calls on the user's desktop, fixture files only. Is SetValue's
    time a property of the hidden desktop?"""
    path = os.path.join(out, "uiactl.jsonl")
    d = create_desktop()
    if not wait_idle(20, 600):
        jl(path, dict(skipped="user active"))
        return
    for name in apps:
        plan = UIA_PLAN[name]
        r = Run(name, d, desk=None, extra=plan.get("extra", ()))
        if r.where != "default":
            jl(path, dict(app=name, skipped=f"where={r.where}"))
            r.close()
            continue
        time.sleep(4)
        res = run_tool("default", [PY, UIA, "dump", "--hwnd", str(r.hwnd), "--n", "6"], timeout=120)
        for x in res:
            jl(path, dict(app=name, op="dump", **x))
        print(name, "dump", json.dumps(res[-1])[:160], flush=True)
        if plan.get("set_types"):
            for i in range(5):
                res = run_tool("default", [PY, UIA, "setvalue", "--hwnd", str(r.hwnd), "--types", plan["set_types"], "--text", token()], timeout=60)
                jl(path, dict(app=name, op="setvalue", i=i, **(res[-1] if res else {})))
            print(name, "setvalue", json.dumps(res[-1])[:160], flush=True)
        r.close()
        time.sleep(0.5)
    user32.CloseDesktop(d)


def calc_routes(out):
    """Can a packaged (UWP) app be put on the hidden desktop by any route? Each may open on the
    user's desktop: that is what is being measured."""
    path = os.path.join(out, "calc-routes.jsonl")
    d = create_desktop()
    dd = open_default()
    aumid = "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"

    def activate():
        class G(ctypes.Structure):
            _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", ctypes.c_ubyte * 8)]

        def guid(s):
            g = G()
            ctypes.oledll.ole32.CLSIDFromString(s, ctypes.byref(g))
            return g

        ctypes.oledll.ole32.CoInitializeEx(None, 0)
        p = ctypes.c_void_p()
        hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(guid("{45BA127D-10A8-46EA-8AB7-56EA9078943C}")), None, 4, ctypes.byref(guid("{2e941141-7f97-4756-ba1d-9decde894a3d}")), ctypes.byref(p))
        if hr:
            return dict(cocreate=hex(hr & 0xFFFFFFFF))
        vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, W.LPCWSTR, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.DWORD))(vt[3])
        pid = W.DWORD()
        hr = fn(p, aumid, None, 0, ctypes.byref(pid))
        return dict(activate=hex(hr & 0xFFFFFFFF), pid=pid.value)

    pkg = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-AppxPackage Microsoft.WindowsCalculator).InstallLocation"], capture_output=True, text=True).stdout.strip()
    direct = os.path.join(pkg, "CalculatorApp.exe")
    routes = [("calc.exe", [os.path.join(WIN, "System32", "calc.exe")]),
              ("explorer-shell-appsfolder", [os.path.join(WIN, "explorer.exe"), f"shell:AppsFolder\\{aumid}"]),
              ("direct-package-exe", [direct])]
    cls = ["ApplicationFrameWindow", "Windows.UI.Core.CoreWindow"]
    for name, cmd in routes + [("activation-manager-from-attached-thread", None)]:
        for i in range(2):
            base = set(desk_windows(dd))
            res = dict(route=name, i=i)
            if cmd:
                sp = spawn_on(desk_path(), subprocess.list2cmdline(cmd), no_window=False)
                res["spawn_err"], res["pid"] = sp.error, sp.pid
            else:
                sp = None
                res["call"] = in_thread_on(HIDDEN, activate)
            time.sleep(5)
            res["hidden"] = sorted({klass(h) for h in desk_windows(d) if klass(h) in cls or image_of(pid_of(h)) == "CalculatorApp.exe"})
            newd = [h for h in desk_windows(dd) if h not in base and klass(h) in cls]
            res["on_user_desktop"] = len(newd)
            res["running"] = sum(1 for p in psutil.process_iter(["name"]) if p.info["name"] == "CalculatorApp.exe")
            jl(path, res)
            print(json.dumps(res)[:300], flush=True)
            for h in newd:
                user32.PostMessageW(h, 0x0010, 0, 0)
            kill_new_images(["CalculatorApp.exe"])
            if sp and sp.pid:
                kill_new([sp.pid])
            kill_new([pid_of(h) for h in desk_windows(d, visible=False)])
            time.sleep(1)
    user32.CloseDesktop(dd)
    user32.CloseDesktop(d)


def leakcheck(out, apps):
    """Q6, per launch. For 6 s from the launch on the hidden desktop: what did the watcher on the
    user's desktop log, from processes that did not exist before the run?"""
    path = os.path.join(out, "leakcheck.jsonl")
    watch = os.path.join(out, "leakwatch.jsonl")
    d = create_desktop()
    user32.FindWindowW.restype = W.HWND
    user32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
    shell = user32.FindWindowW("Shell_TrayWnd", None)

    def taskbar_nodes():
        r = run_tool("default", [PY, UIA, "dump", "--hwnd", str(shell), "--n", "1"], timeout=40)
        return r[-1].get("nodes") if r else None

    for name in apps:
        for i in range(3):
            wait_idle(8, 120)
            before_nodes = taskbar_nodes()
            t1 = time.time()
            r = Run(name, d)
            time.sleep(6)
            during = taskbar_nodes()
            t2 = time.time()
            rows = []
            with open(watch, encoding="utf8") as f:
                for ln in f:
                    x = json.loads(ln)
                    if t1 <= x.get("t", 0) <= t2 and x.get("ev") in ("show", "foreground", "create"):
                        rows.append(x)
            ours = [x for x in rows if x["pid"] not in PROTECTED and x.get("image") not in ("python.exe", "hdcap.exe", None)]
            fg_any = [x for x in rows if x["ev"] == "foreground"]
            rec = dict(app=name, i=i, where=r.where, taskbar_nodes_before=before_nodes, taskbar_nodes_during=during,
                       new_process_events=[{k: x.get(k) for k in ("ev", "image", "class", "visible", "rect")} for x in ours][:12],
                       foreground_changes=[{k: x.get(k) for k in ("image", "class")} for x in fg_any][:8], default_new=r.describe()["default_new"])
            jl(path, rec)
            print(name, i, r.where, before_nodes, during, len(ours), [(x["ev"], x["image"], x["class"]) for x in ours][:4], [x["class"] for x in fg_any][:4], flush=True)
            r.close()
            time.sleep(0.7)
    user32.CloseDesktop(d)


WEBGL = ("<!doctype html><title>WHD-WEBGL</title><body style='margin:0'><canvas id=c width=800 height=500></canvas><script>"
         "const g=c.getContext('webgl');window.__ok=!!g;window.__raf=0;function f(t){window.__raf++;const x=(t/1000)%1;"
         "g.enable(g.SCISSOR_TEST);g.scissor(0,0,800,500);g.clearColor(1,0,0.627,1);g.clear(g.COLOR_BUFFER_BIT);"
         "g.scissor(Math.floor(x*700),100,100,300);g.clearColor(0,0.753,0.251,1);g.clear(g.COLOR_BUFFER_BIT);requestAnimationFrame(f)}"
         "requestAnimationFrame(f)</script>")


def more_chrome(out):
    """What a run would actually meet: other windows on the same hidden desktop, minimising,
    an ordinary tab, GPU-drawn content."""
    path = os.path.join(out, "more-chrome.jsonl")
    pics = os.path.join(out, "pictures")
    d = create_desktop()
    open(os.path.join(HERE, "pages", "webgl.html"), "w").write(WEBGL)

    def live(h, n=6, tag=None):
        hs, last = [], None
        for i in range(n):
            f = os.path.join(pics, f"more-{tag}.png" if tag else "_live.png")
            last = shot("thread", h, "printfull", f)
            hs.append(last.get("hash"))
            time.sleep(0.8)
        return dict(distinct=len({x for x in hs if x}), of=n, ok=last.get("ok"), w=last.get("w"), h=last.get("h"), sigma=last.get("sigma"), verdict=last.get("verdict"), magenta=last.get("magenta"), green=last.get("green"))

    for rep in range(2):
        port = free_port()
        r = Run("chrome", d, port=port)
        time.sleep(3)
        c = cdp_page(port)
        rec = dict(case="alone", rep=rep, page=page_stats(c), picture=live(r.hwnd, tag="alone" if rep == 0 else None))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        cov = spawn_on(desk_path(), subprocess.list2cmdline([TESTWIN, "--mode", "gdi", "--title", "WHD-cover", "--log", os.path.join(out, "testwin-cover.jsonl"), "--x", "0", "--y", "0", "--w", "1920", "--h", "1040"]))
        time.sleep(4)
        rec = dict(case="fully-covered", rep=rep, page=page_stats(c), picture=live(r.hwnd, tag="covered" if rep == 0 else None))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        kill_new([cov.pid])
        time.sleep(2)
        rec = dict(case="cover-removed", rep=rep, page=page_stats(c), picture=live(r.hwnd))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        in_thread_on(HIDDEN, lambda: user32.ShowWindow(r.hwnd, 6))
        time.sleep(3)
        rec = dict(case="minimised", rep=rep, page=page_stats(c), picture=live(r.hwnd, tag="minimised" if rep == 0 else None))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        in_thread_on(HIDDEN, lambda: user32.ShowWindow(r.hwnd, 9))
        time.sleep(3)
        rec = dict(case="restored", rep=rep, page=page_stats(c), picture=live(r.hwnd))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        c.close()
        r.close()
        time.sleep(1)
    for rep in range(2):
        port = free_port()
        APPS["chrome-tab"] = dict(cmd=lambda p, x=(): [CHROME, f"--user-data-dir={prof('tab')}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--hide-crash-restore-bubble", "--new-window", PAGE, f"--remote-debugging-port={p}"], classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("tab"), title="WHD-PATTERN")
        r = Run("chrome-tab", d, port=port)
        time.sleep(3)
        c = cdp_page(port)
        rec = dict(case="ordinary-tab", rep=rep, page=page_stats(c) if c else None, picture=live(r.hwnd, tag="tab" if rep == 0 else None))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        if c:
            c.close()
        r.close()
        time.sleep(1)
    url = "file:///" + os.path.join(HERE, "pages", "webgl.html").replace("\\", "/")
    for rep in range(2):
        port = free_port()
        APPS["chrome-gl"] = dict(cmd=lambda p, x=(): chrome_cmd("gl", p, (), url=url), classes=["Chrome_WidgetWin_1"], images=[], fragment=prof("gl"), title="WHD-WEBGL")
        r = Run("chrome-gl", d, port=port)
        time.sleep(3)
        c = cdp_page(port, "WHD-WEBGL")
        a = c.js("({ok:window.__ok,r:window.__raf})") if c else None
        time.sleep(2)
        b = c.js("({ok:window.__ok,r:window.__raf})") if c else None
        rec = dict(case="webgl", rep=rep, webgl_ok=a and a["ok"], raf_per_s=(b["r"] - a["r"]) / 2 if a else None, picture=live(r.hwnd, tag="webgl" if rep == 0 else None))
        jl(path, rec)
        print(json.dumps(rec)[:330], flush=True)
        if c:
            c.close()
        r.close()
        time.sleep(1)
    user32.CloseDesktop(d)


def key_variants(out):
    """Why do KEYDOWN+CHAR+KEYUP fail on Chromium? What arrives, for each way of posting."""
    path = os.path.join(out, "key-variants.jsonl")
    d = create_desktop()
    for name in ("chrome", "vscode"):
        port = free_port()
        r = Run(name, d, port=port, extra=["--force-renderer-accessibility"])
        time.sleep(6)
        c = cdp_page(port, "WHD-PATTERN" if name == "chrome" else "")
        th = child_of_class(r.hwnd, "Chrome_RenderWidgetHostHWND")
        if name == "chrome":
            reset = lambda: c.js("a.value='';a.focus();1")
            read = lambda: c.js("a.value") or ""
        else:
            reset = lambda: c.js("1")
            read = lambda: c.js("document.querySelector('.view-lines')?.innerText||''") or ""

        def post_how(h, tok, how):
            for ch in tok:
                vk = ord(ch.upper())
                if how in ("down-up", "down-char-up"):
                    user32.PostMessageW(h, WM_KEYDOWN, vk, 1)
                if how in ("char", "down-char-up"):
                    user32.PostMessageW(h, WM_CHAR, ord(ch), 1)
                if how in ("down-up", "down-char-up"):
                    user32.PostMessageW(h, WM_KEYUP, vk, 0xC0000001)

        for how in ("char", "down-up", "down-char-up"):
            exact, doubled, contains, other = 0, 0, 0, 0
            for i in range(10):
                reset()
                time.sleep(0.05)
                tok = token()
                in_thread_on(HIDDEN, lambda: post_how(th, tok, how))
                time.sleep(0.5)
                v = read()
                dbl = "".join(ch * 2 for ch in tok)
                if name == "chrome" and v == tok:
                    exact += 1
                elif tok in v:
                    contains += 1
                elif dbl in v:
                    doubled += 1
                else:
                    other += 1
            rec = dict(app=name, how=how, exact=exact, contains=contains, doubled=doubled, other=other, n=10, last_len=len(v), token_len=len(tok))
            jl(path, rec)
            print(json.dumps(rec), flush=True)
        c.close()
        r.close()
        time.sleep(1)
    user32.CloseDesktop(d)


def lo_paint(out):
    """LibreOffice and Paint with posted input, judged from the picture as well as the tree."""
    path = os.path.join(out, "lo-paint.jsonl")
    pics = os.path.join(out, "pictures")
    d = create_desktop()
    r = Run("libreoffice", d)
    time.sleep(7)
    for how in ("char", "down-up"):
        a = shot("thread", r.hwnd, "printfull", os.path.join(pics, "_a.png"))
        tok = token()
        for ch in tok:
            vk = ord(ch.upper())
            if how == "char":
                user32.PostMessageW(r.hwnd, WM_CHAR, ord(ch), 1)
            else:
                user32.PostMessageW(r.hwnd, WM_KEYDOWN, vk, 1)
                user32.PostMessageW(r.hwnd, WM_KEYUP, vk, 0xC0000001)
        time.sleep(1)
        f = os.path.join(pics, f"post-libreoffice-{how}.png")
        b = shot("thread", r.hwnd, "printfull", f)
        has = run_tool("thread", [PY, UIA, "has", "--hwnd", str(r.hwnd), "--text", tok], timeout=90)
        jl(path, dict(app="libreoffice", how=how, pixels_changed=a.get("hash") != b.get("hash"), token_in_tree=(has[-1] if has else {}).get("found"), token=tok))
        print("libreoffice", how, a.get("hash") != b.get("hash"), has[-1] if has else None, flush=True)
        user32.PostMessageW(r.hwnd, WM_KEYDOWN, 0x0D, 1)
        user32.PostMessageW(r.hwnd, WM_KEYUP, 0x0D, 0xC0000001)
        time.sleep(0.6)
    r.close()
    time.sleep(1)
    r = Run("paint", d)
    time.sleep(5)
    kids = [(klass(c), c, rect(c)) for c in children(r.hwnd)]
    jl(path, dict(app="paint", children=[(k, list(rc)) for k, _, rc in kids]))
    print("paint kids", [(k, rc) for k, _, rc in kids], flush=True)
    wr = rect(r.hwnd)
    for k, c, rc in kids:
        # the middle of the canvas, in this child's client coordinates (from the earlier picture)
        cx, cy = wr[0] + 970, wr[1] + 630
        x0, y0 = cx - rc[0] - 150, cy - rc[1]
        if not (0 < x0 < rc[2] - rc[0] and 0 < y0 < rc[3] - rc[1]):
            continue
        a = shot("thread", r.hwnd, "printfull", os.path.join(pics, "_a.png"))
        user32.PostMessageW(c, WM_MOUSEMOVE, 0, (y0 << 16) | x0)
        user32.PostMessageW(c, WM_LBUTTONDOWN, 1, (y0 << 16) | x0)
        for i in range(30):
            user32.PostMessageW(c, WM_MOUSEMOVE, 1, (y0 << 16) | (x0 + 10 * i))
            time.sleep(0.01)
        user32.PostMessageW(c, WM_LBUTTONUP, 0, (y0 << 16) | (x0 + 300))
        time.sleep(0.8)
        f = os.path.join(pics, f"post-paint-{k}.png")
        b = shot("thread", r.hwnd, "printfull", f)
        jl(path, dict(app="paint", child=k, pixels_changed=a.get("hash") != b.get("hash")))
        print("paint drag on", k, a.get("hash") != b.get("hash"), flush=True)
    r.close()
    user32.CloseDesktop(d)


def press_time(out):
    """Does every UIA action pay the 2 s SetValue pays on the hidden desktop? Same call on each."""
    path = os.path.join(out, "press-time.jsonl")
    d = create_desktop()
    plan = [("notepad", "File", "MenuItem"), ("libreoffice", "File", "MenuItem")]
    for where in ("hidden", "default"):
        if where == "default" and not wait_idle(15, 300):
            break
        for name, label, types in plan:
            r = Run(name, d, desk=desk_path() if where == "hidden" else None)
            if r.where != where:
                jl(path, dict(app=name, want=where, got=r.where))
                r.close()
                continue
            time.sleep(6)
            ctx = "thread" if where == "hidden" else "default"
            for i in range(5):
                res = run_tool(ctx, [PY, UIA, "press", "--hwnd", str(r.hwnd), "--name", label, "--types", types, "--settle", "0.2"], timeout=60)
                x = res[-1] if res else {}
                jl(path, dict(app=name, where=where, i=i, **x))
                user32.PostMessageW(r.hwnd, WM_KEYDOWN, 0x1B, 0)
                user32.PostMessageW(r.hwnd, WM_KEYUP, 0x1B, 0xC0000000)
                time.sleep(0.4)
            print(name, where, json.dumps(x)[:200], flush=True)
            r.close()
            time.sleep(1)
    r = Run("explorer", d)
    time.sleep(4)
    res = run_tool("thread", [PY, UIA, "press", "--hwnd", str(r.hwnd), "--name", "Sort", "--types", "Button,MenuItem,SplitButton"], timeout=60)
    f = os.path.join(out, "pictures", "uia-explorer-after-press.png")
    s = shot("thread", r.hwnd, "printfull", f)
    jl(path, dict(app="explorer", op="press Sort", res=res[-1] if res else None, sigma=s.get("sigma")))
    print("explorer", res[-1] if res else None, flush=True)
    r.close()
    user32.CloseDesktop(d)


def followup(out, _):
    for fn in (more_chrome, key_variants, lo_paint, press_time, calc_routes):
        try:
            fn(out)
        except Exception:  # noqa: BLE001  keep going: each part stands alone
            import traceback
            jl(os.path.join(out, "followup-errors.jsonl"), dict(fn=fn.__name__, err=traceback.format_exc()[-800:]))
            print("ERROR", fn.__name__, traceback.format_exc()[-800:], flush=True)


def autofocus(out, _):
    """Is the 2 s of every UIA action on the hidden desktop UIA trying to set focus?
    The same action with IUIAutomation2.AutoSetFocus on and off, n=10 each."""
    path = os.path.join(out, "autofocus.jsonl")
    d = create_desktop()
    plan = [("notepad", "setvalue", ["--types", "Document,Edit"], ()), ("libreoffice", "setvalue", ["--types", "Edit"], ()), ("chrome", "setvalue", ["--types", "Edit"], ("--force-renderer-accessibility",)),
            ("notepad", "press", ["--name", "File", "--types", "MenuItem", "--settle", "0.2"], ()), ("libreoffice", "press", ["--name", "File", "--types", "MenuItem", "--settle", "0.2"], ()),
            ("vscode", "press", ["--name", "File", "--types", "MenuItem", "--settle", "0.2"], ("--force-renderer-accessibility",)), ("chrome", "press", ["--name", "Press me", "--types", "Button", "--settle", "0.2"], ("--force-renderer-accessibility",))]
    for name, op, args, extra in plan:
        r = Run(name, d, extra=extra)
        time.sleep(6)
        for flag in (False, True):
            vals, ok, back = [], 0, 0
            for i in range(10):
                a = [PY, UIA, op, "--hwnd", str(r.hwnd)] + args
                if op == "setvalue":
                    a += ["--text", token()]
                if flag:
                    a.append("--no-autofocus")
                res = run_tool("thread", a, timeout=60)
                x = res[-1] if res else {}
                jl(path, dict(app=name, op=op, no_autofocus=flag, i=i, **x))
                if x.get("ok"):
                    ok += 1
                    vals.append(x.get("set_ms") if op == "setvalue" else x.get("call_ms"))
                    back += bool(x.get("readback"))
                if op == "press":
                    user32.PostMessageW(r.hwnd, WM_KEYDOWN, 0x1B, 0)
                    user32.PostMessageW(r.hwnd, WM_KEYUP, 0x1B, 0xC0000000)
                    time.sleep(0.3)
            print(name, op, "AutoSetFocus", "off" if flag else "on", "ok", ok, "/10", "readback", back, "median ms", round(sorted(vals)[len(vals) // 2], 1) if vals else None, x.get("err") or x.get("hr") or "", flush=True)
        r.close()
        time.sleep(1)
    user32.CloseDesktop(d)


STAGES = dict(autofocus=autofocus, followup=followup, leakcheck=leakcheck, uiactl=uiactl, machine=machine, launch=launch, probe=probe, capture=capture, chrome=chrome, uia=uia, post=post, sendinput=sendinput, clip=clip, audio=audio, handoff=handoff, winsta=winsta)


if __name__ == "__main__":
    out, stage = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    apps = sys.argv[3].split(",") if len(sys.argv) > 3 else ORDER
    snapshot_protected()
    stay_awake(True)
    aside = stage in ("autofocus", "followup", "leakcheck", "uiactl", "launch", "probe", "capture", "uia", "post", "sendinput", "handoff", "winsta")
    if aside:
        notepad_aside()
    try:
        STAGES[stage](out, apps)
    finally:
        if aside:
            notepad_restore()
        stay_awake(False)
