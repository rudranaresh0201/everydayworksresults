"""The situation matrix for clicking-without-the-mouse, Windows.

  python run_cwm.py smoke                  one run per target, in front
  python run_cwm.py matrix [situations]    front behind minimised minimised-long desktop
  python run_cwm.py asleep                 display off
  python run_cwm.py speed                  100 presses, front and behind
  python run_cwm.py tricky                 candidates for silent no-ops
  python run_cwm.py locked                 locks the screen. Only the user can unlock it, so run it last.

Each target opens fresh, is placed, is acted on through UI Automation only, then checked by something other than the call:
the saved file for Notepad, the page through DevTools for the web form, a fresh read for Calculator and Settings.
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request

import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "whd"))
from cdp import CDP, free_port, targets  # noqa: E402

OUT = os.path.join(HERE, "out")
ROOT = r"C:\cwm-test"
PY = sys.executable
TOOL = os.path.join(HERE, "cwm_tool.py")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NO_WIN = 0x08000000
LA = os.environ["LOCALAPPDATA"]
NP_STATE = os.path.join(LA, r"Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")
NP_DIRS = ("TabState", "WindowState")

u = ctypes.WinDLL("user32", use_last_error=True)
u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.EnumWindows.argtypes = [ENUM, W.LPARAM]
u.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
u.GetForegroundWindow.restype = W.HWND
u.IsIconic.argtypes = [W.HWND]
u.IsWindowVisible.argtypes = [W.HWND]
u.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
u.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
u.GetWindow.argtypes = [W.HWND, W.UINT]
u.GetWindow.restype = W.HWND
u.SetForegroundWindow.argtypes = [W.HWND]
u.BringWindowToTop.argtypes = [W.HWND]
u.AttachThreadInput.argtypes = [W.DWORD, W.DWORD, W.BOOL]
u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, ctypes.POINTER(ctypes.c_size_t)]
u.SendMessageTimeoutW.restype = ctypes.c_size_t
k32 = ctypes.WinDLL("kernel32")
k32.GetCurrentThreadId.restype = W.DWORD


def jl(name, rec):
    rec = dict(t=time.strftime("%H:%M:%S"), **rec)
    with open(os.path.join(OUT, name), "a", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def title(h):
    b = ctypes.create_unicode_buffer(300)
    u.GetWindowTextW(h, b, 300)
    return b.value


def klass(h):
    b = ctypes.create_unicode_buffer(100)
    u.GetClassNameW(h, b, 100)
    return b.value


def pid_of(h):
    d = W.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(d))
    return d.value


def windows():
    out = []

    def cb(h, _):
        out.append(h)
        return True

    u.EnumWindows(ENUM(cb), 0)
    return out


def wait_window(pred, secs=20):
    end = time.time() + secs
    while time.time() < end:
        for h in windows():
            if u.IsWindowVisible(h) and pred(h):
                return h
        time.sleep(0.1)
    return None


def pointer():
    p = W.POINT()
    u.GetCursorPos(ctypes.byref(p))
    return [p.x, p.y]


def rect(h):
    r = W.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    return [r.left, r.top, r.right, r.bottom]


def above(a, b):
    """Is a above b in the z-order?"""
    h = b
    for _ in range(3000):
        h = u.GetWindow(h, 3)  # GW_HWNDPREV
        if not h:
            return False
        if h == a:
            return True
    return False


def force_fg(h):
    for _ in range(4):
        if force_fg_once(h):
            return True
        time.sleep(0.3)
    return False


def force_fg_once(h):
    """Bring a window to the front the way a test harness may. Only used to set up a situation."""
    if u.IsIconic(h):
        u.ShowWindow(h, 9)
    fg = u.GetForegroundWindow()
    me = k32.GetCurrentThreadId()
    other = u.GetWindowThreadProcessId(fg, None) if fg else 0
    if other:
        u.AttachThreadInput(me, other, True)
    u.keybd_event(0x12, 0, 0, 0)
    u.keybd_event(0x12, 0, 2, 0)
    u.BringWindowToTop(h)
    u.SetForegroundWindow(h)
    if other:
        u.AttachThreadInput(me, other, False)
    time.sleep(0.25)
    return u.GetForegroundWindow() == h


def tool(*args, autofocus=True, timeout=30):
    cmd = [PY, TOOL, *args] + ([] if autofocus else ["--no-autofocus"])
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=timeout, creationflags=NO_WIN)
    except subprocess.TimeoutExpired:
        return dict(ok=False, stage="hang", secs=timeout)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    if not lines:
        return dict(ok=False, stage="no output", stderr=r.stderr[-300:], secs=round(time.perf_counter() - t0, 1))
    res = json.loads(lines[-1])
    res["process_ms"] = round((time.perf_counter() - t0) * 1000)
    return res


# ---------------------------------------------------------------- virtual desktops, by keyboard while nobody is at the machine
class VD:
    CLSID = "{AA509086-5CA9-4C25-8F95-589D3C07B48A}"
    IID = "{A5CD92FF-29BE-454C-8D04-D82879FB3F1B}"

    def __init__(self):
        import comtypes.client

        comtypes.CoInitialize()
        self.m = comtypes.CoCreateInstance(comtypes.GUID(self.CLSID), interface=_vdm(), clsctx=comtypes.CLSCTX_LOCAL_SERVER | 1)

    def on_current(self, h):
        return bool(self.m.IsWindowOnCurrentVirtualDesktop(h))


def _vdm():
    import comtypes

    class IVirtualDesktopManager(comtypes.IUnknown):
        _iid_ = comtypes.GUID(VD.IID)
        _methods_ = [comtypes.COMMETHOD([], ctypes.HRESULT, "IsWindowOnCurrentVirtualDesktop", (["in"], W.HWND, "w"), (["out", "retval"], ctypes.POINTER(W.BOOL), "r")),
                     comtypes.COMMETHOD([], ctypes.HRESULT, "GetWindowDesktopId", (["in"], W.HWND, "w"), (["out", "retval"], ctypes.POINTER(comtypes.GUID), "d")),
                     comtypes.COMMETHOD([], ctypes.HRESULT, "MoveWindowToDesktop", (["in"], W.HWND, "w"), (["in"], ctypes.POINTER(comtypes.GUID), "d"))]

    return IVirtualDesktopManager


def keys(*vk):
    for v in vk:
        u.keybd_event(v, 0, 0, 0)
    for v in reversed(vk):
        u.keybd_event(v, 0, 2, 0)
    time.sleep(0.9)


def vd_new():
    keys(0x5B, 0x11, 0x44)  # Win+Ctrl+D


def vd_left():
    keys(0x5B, 0x11, 0x25)


def vd_right():
    keys(0x5B, 0x11, 0x27)


def vd_close():
    keys(0x5B, 0x11, 0x73)  # Win+Ctrl+F4


# ---------------------------------------------------------------- cover window
COVER_PY = r'''
import ctypes, sys, tkinter as t
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
r = t.Tk(); r.title("cwm cover"); r.configure(bg="gray")
r.geometry(sys.argv[1]); r.mainloop()
'''


class Cover:
    def __init__(self):
        p = os.path.join(ROOT, "cover.py")
        with open(p, "w") as f:
            f.write(COVER_PY)
        self.p = subprocess.Popen([PY.replace("python.exe", "pythonw.exe"), p, "1900x1020+0+0"], creationflags=NO_WIN)
        self.h = wait_window(lambda h: title(h) == "cwm cover" and pid_of(h) == self.p.pid, 10)

    def close(self):
        self.p.kill()
        self.p.wait(5)


# ---------------------------------------------------------------- targets
def killall(image):
    subprocess.run(["taskkill", "/IM", image, "/F"], capture_output=True, creationflags=NO_WIN)


class Calc:
    name = "calc-press"

    def open(self):
        killall("CalculatorApp.exe")
        time.sleep(0.5)
        subprocess.Popen(["calc.exe"], creationflags=NO_WIN)
        self.h = wait_window(lambda h: klass(h) == "ApplicationFrameWindow" and title(h) == "Calculator", 15)
        time.sleep(1.5)
        return self.h

    def display(self):
        r = tool("read", "CalculatorApp.exe", "Text", "", "--id", "CalculatorResults", autofocus=False)
        return r.get("name") if r.get("ok") else None, r

    def act(self, autofocus):
        self.before, _ = self.display()
        return [tool("press", "CalculatorApp.exe", "Button", "Seven", autofocus=autofocus)]

    def verify(self):
        now, r = self.display()
        worked = now == "Display is 7" if self.before == "Display is 0" else (now or "").replace(" ", "").replace(",", "") == (self.before or "").replace(" ", "").replace(",", "") + "7"
        return dict(worked=worked, before=self.before, now=now, via=r.get("via"))

    def verify_restored(self):
        force_fg(self.h)
        time.sleep(0.5)
        return self.verify()

    def close(self):
        killall("CalculatorApp.exe")


class Editor:
    name = "editor-set"
    n = 0

    def open(self):
        killall("Notepad.exe")
        time.sleep(0.5)
        Editor.n += 1
        self.f = os.path.join(ROOT, f"np-{Editor.n}.txt")
        with open(self.f, "w", newline="") as f:
            f.write("start text\n")
        self.token = f"hello from habit {Editor.n}"
        subprocess.Popen(["notepad.exe", self.f], creationflags=NO_WIN)
        self.h = wait_window(lambda h: klass(h) == "Notepad" and f"np-{Editor.n}" in title(h), 15)
        time.sleep(1.2)
        return self.h

    def act(self, autofocus):
        self.k = getattr(self, "k", 0) + 1
        self.token = f"hello from habit {Editor.n}.{self.k}"
        a = tool("setvalue", "Notepad.exe", "Document", "", self.token, autofocus=autofocus)
        b = tool("save", "Notepad.exe", autofocus=autofocus, timeout=40)
        return [a, b]

    def verify(self):
        time.sleep(0.8)
        on_disk = open(self.f, encoding="utf8", errors="replace").read()
        shown = tool("read", "Notepad.exe", "Document", "", autofocus=False)
        return dict(worked=self.token in on_disk, saved_on_disk=self.token in on_disk, shown=self.token in (shown.get("value") or ""), via=shown.get("via"))

    verify_restored = verify

    def close(self):
        killall("Notepad.exe")
        time.sleep(0.5)
        for d in NP_DIRS:
            # no session carries into the next run
            shutil.rmtree(os.path.join(NP_STATE, d), ignore_errors=True)


class Settings:
    name = "checkbox"
    box = "Show recently added apps"
    original = 1  # on, read at 13:10 before any test changed it

    def open(self):
        killall("SystemSettings.exe")
        time.sleep(0.8)
        subprocess.Popen(["cmd", "/c", "start", "", "ms-settings:personalization-start"], creationflags=NO_WIN)
        self.h = wait_window(lambda h: klass(h) == "ApplicationFrameWindow" and "Settings" in title(h), 15)
        end = time.time() + 15
        while time.time() < end:
            r = self.state()
            if r is not None:
                break
            time.sleep(0.4)
        if Settings.original is None:
            Settings.original = self.state()
            jl("notes.jsonl", dict(note="settings checkbox original state", state=Settings.original))
        return self.h

    def state(self):
        r = tool("read", "SystemSettings.exe", "CheckBox", self.box, autofocus=False)
        return r.get("toggle") if r.get("ok") else None

    def act(self, autofocus):
        self.before = self.state()
        return [tool("toggle", "SystemSettings.exe", "CheckBox", self.box, autofocus=autofocus)]

    def verify(self):
        now = self.state()
        return dict(worked=now is not None and self.before is not None and now != self.before, before=self.before, now=now)

    def verify_restored(self):
        force_fg(self.h)
        time.sleep(0.5)
        return self.verify()

    def close(self):
        restore_checkbox(self)
        killall("SystemSettings.exe")


def restore_checkbox(t):
    """The setting goes back whatever the cell did."""
    for _ in range(3):
        now = t.state()
        if now == Settings.original or now is None:
            return now
        tool("toggle", "SystemSettings.exe", "CheckBox", t.box, autofocus=False)
        time.sleep(0.8)
    return t.state()


FORM = r"""<!doctype html>
<title>Habit test form</title>
<h1>Expense</h1>
<label>Amount <input id="amount" name="amount" value="0"></label>
<button id="submit">Submit</button>
<label>Read only <input id="ro" readonly value="locked"></label>
<button id="off" disabled>Disabled button</button>
<div role="button" tabindex="0" id="fake">Fake button made from a div</div>
<pre id="out">nothing submitted</pre>
<script>
  // state stands in for a framework's own copy of the field: it changes only when the page hears an input event
  var state = "0", events = 0, fake = 0;
  var amount = document.getElementById("amount");
  amount.addEventListener("input", function () { state = amount.value; events++; });
  document.getElementById("submit").addEventListener("click", function () {
    document.getElementById("out").textContent = JSON.stringify({ field: amount.value, state: state, input_events: events, focused: document.hasFocus(), hidden: document.hidden });
  });
  document.getElementById("fake").addEventListener("click", function () { fake++; });
</script>
"""


class Web:
    name = "web-set"
    n = 0

    def open(self):
        self.kill()
        Web.n += 1
        self.value = str(4200 + Web.n)
        page = os.path.join(ROOT, "form.html")
        with open(page, "w") as f:
            f.write(FORM)
        self.port = free_port()
        self.prof = os.path.join(ROOT, "chrome-profile")
        self.p = subprocess.Popen([CHROME, f"--user-data-dir={self.prof}", f"--remote-debugging-port={self.port}", "--force-renderer-accessibility", "--no-first-run", "--no-default-browser-check", "--new-window", "file:///" + page.replace("\\", "/")], creationflags=NO_WIN)
        self.h = wait_window(lambda h: klass(h) == "Chrome_WidgetWin_1" and "Habit test form" in title(h) and self.is_mine(h), 20)
        self.app = f"hwnd:{int(self.h)}" if self.h else "none"
        for _ in range(30):
            r = tool("read", self.app, "Edit", "Amount", autofocus=False) if self.h else {}
            if r.get("ok"):
                break
            time.sleep(0.4)
        return self.h

    def is_mine(self, h):
        try:
            return self.prof.lower() in " ".join(psutil.Process(pid_of(h)).cmdline()).lower()
        except psutil.Error:
            return False

    def js(self, expr):
        t = [x for x in targets(self.port) if x.get("type") == "page" and "form.html" in x.get("url", "")][0]
        c = CDP(t["webSocketDebuggerUrl"])
        try:
            return c.js(expr)
        finally:
            c.close()

    def act(self, autofocus):
        self.k = getattr(self, "k", 0) + 1
        self.value = f"{Web.n}{self.k:03d}"
        pid = ["--also-pid", str(pid_of(self.h))]
        a = tool("setvalue", self.app, "Edit", "Amount", self.value, *pid, autofocus=autofocus)
        b = tool("press", self.app, "Button", "Submit", *pid, autofocus=autofocus)
        return [a, b]

    def verify(self):
        time.sleep(0.4)
        field = self.js("document.getElementById('amount').value")
        out = self.js("document.getElementById('out').textContent")
        try:
            sub = json.loads(out)
        except (TypeError, ValueError):
            sub = None
        return dict(worked=bool(sub and sub["field"] == self.value and sub["state"] == self.value), field_set=field == self.value, submitted=sub)

    verify_restored = verify

    def kill(self):
        for q in psutil.process_iter(["name", "cmdline"]):
            try:
                if (q.info["name"] or "").lower() == "chrome.exe" and any("cwm-test" in a for a in (q.info["cmdline"] or [])):
                    q.kill()
            except psutil.Error:
                pass

    def close(self):
        self.kill()
        time.sleep(0.5)


TARGETS = [Calc, Editor, Settings, Web]


# ---------------------------------------------------------------- one cell
def snap(t, cover, vd, anchor):
    h = t.h
    s = dict(fg_is_target=u.GetForegroundWindow() == h, fg_is_cover=bool(cover and u.GetForegroundWindow() == cover.h), iconic=bool(u.IsIconic(h)), pointer=pointer(), rect=rect(h))
    if cover:
        s["target_above_cover"] = above(h, cover.h)
    if vd:
        s["target_on_current_desktop"] = vd.on_current(h)
        if anchor:
            s["user_view_still_on_first_desktop"] = vd.on_current(anchor)
    return s


def run_cell(T, situation, rep, autofocus, vd=None):
    t = T()
    cover = None
    anchor = None
    wait = 1.0
    try:
        if situation == "desktop":
            anchor = Cover()
            force_fg(anchor.h)
            vd_new()
        h = t.open()
        if not h:
            return jl("matrix.jsonl", dict(test=t.name, situation=situation, rep=rep, autofocus=autofocus, setup="window never appeared"))
        if situation == "front":
            ok = force_fg(h)
        elif situation == "behind":
            cover = Cover()
            force_fg(h)
            ok = force_fg(cover.h)
        elif situation in ("minimised", "minimised-long"):
            force_fg(h)
            u.ShowWindow(h, 6)
            ok = bool(u.IsIconic(h))
            wait = 60 if situation == "minimised-long" else 2
        elif situation == "desktop":
            vd_left()
            ok = vd.on_current(anchor.h) and not vd.on_current(h)
        elif situation == "asleep":
            force_fg(h)
            display_off()
            wait = 6
            ok = True
        time.sleep(wait)
        if situation == "asleep":
            ok = WATCH.state == 0
        before = snap(t, cover, vd if situation == "desktop" else None, anchor.h if anchor else None)
        calls = t.act(autofocus)
        time.sleep(0.5)
        after = snap(t, cover, vd if situation == "desktop" else None, anchor.h if anchor else None)
        v = t.verify()
        display_after = None
        if situation == "asleep":
            display_after = WATCH.state
            display_on()
            time.sleep(1.5)
        return_to_user = None
        if situation == "desktop":
            # what the first check said is the result. Then go to the window to clean up.
            vd_right()
        v2 = t.verify_restored() if not v["worked"] else None
        rec = jl("matrix.jsonl", dict(test=t.name, situation=situation, rep=rep, autofocus=autofocus, setup_ok=ok, before=before, after=after, calls=calls, verify=v, verify_after_restore=v2, display_after=display_after))
        side = {k: (before.get(k), after.get(k)) for k in before if before.get(k) != after.get(k)}
        print(t.name.ljust(11), situation.ljust(15), f"rep{rep} af={int(autofocus)} setup={ok} worked={v['worked']} late={v2['worked'] if v2 else '-'} calls={[c.get('ok') if c.get('ok') else c.get('stage') for c in calls]} ms={[c.get('call_ms') for c in calls]} side={side}", flush=True)
        return rec
    finally:
        t.close()
        if cover:
            cover.close()
        if anchor:
            if situation == "desktop":
                vd_close()
            anchor.close()


# ---------------------------------------------------------------- the display's real state, from Windows
class Watch:
    """GUID_CONSOLE_DISPLAY_STATE through a hidden window: 0 off, 1 on, 2 dimmed. None means no report yet."""

    def __init__(self):
        import threading

        self.state = None
        threading.Thread(target=self.run, daemon=True).start()
        time.sleep(0.5)

    def run(self):
        import win32api
        import win32gui

        WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE = 0x218, 0x8013

        class SETTING(ctypes.Structure):
            _fields_ = [("guid", ctypes.c_byte * 16), ("len", W.DWORD), ("data", W.DWORD)]

        def proc(h, msg, wp, lp):
            if msg == WM_POWERBROADCAST and wp == PBT_POWERSETTINGCHANGE:
                self.state = ctypes.cast(lp, ctypes.POINTER(SETTING)).contents.data
                return 1
            return win32gui.DefWindowProc(h, msg, wp, lp)

        wc = win32gui.WNDCLASS()
        wc.lpszClassName = "cwm-watch"
        wc.lpfnWndProc = proc
        wc.hInstance = win32api.GetModuleHandle(None)
        win32gui.RegisterClass(wc)
        hwnd = win32gui.CreateWindow("cwm-watch", "cwm-watch", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
        import uuid

        g = uuid.UUID("6FE69556-704A-47A0-8F24-C28D936FDA47")
        buf = (ctypes.c_byte * 16).from_buffer_copy(g.bytes_le)
        ctypes.windll.user32.RegisterPowerSettingNotification.restype = ctypes.c_void_p
        ctypes.windll.user32.RegisterPowerSettingNotification.argtypes = [ctypes.c_void_p, ctypes.c_void_p, W.DWORD]
        ctypes.windll.user32.RegisterPowerSettingNotification(hwnd, buf, 0)
        win32gui.PumpMessages()


WATCH = None


def display_off():
    u.PostMessageW(0xFFFF, 0x112, 0xF170, 2)  # HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, off


def display_on():
    u.PostMessageW(0xFFFF, 0x112, 0xF170, -1 & 0xFFFFFFFFFFFFFFFF)
    u.mouse_event(1, 0, 0, 0, 0)  # zero movement: wakes the display without moving the pointer
    k32.SetThreadExecutionState(0x00000002)


def notepad_aside():
    if any((p.info["name"] or "").lower() == "notepad.exe" for p in psutil.process_iter(["name"])):
        raise SystemExit("Notepad is open: refusing to touch its session state")
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".cwm-aside")
        if os.path.exists(src) and not os.path.exists(dst):
            os.rename(src, dst)


def notepad_restore():
    killall("Notepad.exe")
    time.sleep(0.7)
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".cwm-aside")
        if os.path.exists(dst):
            shutil.rmtree(src, ignore_errors=True)
            os.rename(dst, src)


def prepare():
    os.makedirs(ROOT, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    if any((p.info["name"] or "") == "CalculatorApp.exe" for p in psutil.process_iter(["name"])):
        raise SystemExit("Calculator is open: refusing to close it")


def matrix(situations=None, reps=3):
    prepare()
    notepad_aside()
    vd = None
    try:
        for s in situations or ("front", "behind", "minimised", "minimised-long", "desktop"):
            if s == "desktop":
                vd = VD()
            n = 1 if s == "minimised-long" else reps
            for T in TARGETS:
                for af in (True, False):
                    for rep in range(n):
                        run_cell(T, s, rep, af, vd)
    finally:
        notepad_restore()


def smoke():
    matrix(["front"], reps=1)


def set_display_timeout(minutes):
    for which in ("monitor-timeout-ac", "monitor-timeout-dc"):
        subprocess.run(["powercfg", "/change", which, str(minutes)], capture_output=True, creationflags=NO_WIN)


def idle_s():
    class L(ctypes.Structure):
        _fields_ = [("s", ctypes.c_uint), ("t", ctypes.c_uint)]
    l = L()
    l.s = 8
    u.GetLastInputInfo(ctypes.byref(l))
    return round((k32.GetTickCount() - l.t) / 1000)


def wait_display_off(limit):
    """True once Windows reports the display off. Logs the lowest idle time seen, so a person at the machine shows up."""
    t0 = time.time()
    low = idle_s()
    while time.time() - t0 < limit and WATCH.state != 0:
        low = min(low, idle_s())
        time.sleep(1)
    return WATCH.state == 0, round(time.time() - t0), low


def asleep(reps=2):
    """All targets open, then nobody touches anything until Windows turns the display off. A cell only runs with the display reported off. Restores "never" afterwards."""
    global WATCH
    prepare()
    notepad_aside()
    WATCH = Watch()
    out = "asleep.jsonl"
    opened = {}
    set_display_timeout(1)
    try:
        for T in TARGETS:
            t = T()
            t.open()
            opened[t.name] = t
        jl(out, dict(event="ready", windows={k: bool(v.h) for k, v in opened.items()}, display=WATCH.state))
        print("waiting for the display to go off", flush=True)
        off, took, low = wait_display_off(600)
        jl(out, dict(event="display off", off=off, display=WATCH.state, after_s=took, lowest_idle=low))
        print("display", WATCH.state, "after", took, "s lowest idle", low, flush=True)
        if not off:
            return
        time.sleep(10)
        for name, t in opened.items():
            for af in (True, False):
                for rep in range(reps):
                    off, took, low = wait_display_off(300)
                    if not off:
                        jl(out, dict(event="skipped, display on", test=name, autofocus=af, rep=rep))
                        print(name, "skipped, display on", flush=True)
                        continue
                    time.sleep(2)
                    before = WATCH.state
                    idle0 = idle_s()
                    ptr = pointer()
                    calls = t.act(af)
                    time.sleep(0.5)
                    v = t.verify()
                    time.sleep(1)
                    jl(out, dict(event="cell", test=name, autofocus=af, rep=rep, waited_s=took, display_before=before, display_after=WATCH.state, idle_before=idle0, idle_after=idle_s(), pointer_moved=ptr != pointer(), calls=calls, verify=v))
                    print(name, "af", int(af), "rep", rep, "worked", v["worked"], "display", before, "->", WATCH.state, "idle", idle0, "->", idle_s(), [c.get("ok") if c.get("ok") else c.get("stage") for c in calls], flush=True)
        jl(out, dict(event="end", display=WATCH.state))
    finally:
        set_display_timeout(0)
        for t in opened.values():
            try:
                t.close()
            except Exception as e:  # noqa: BLE001
                jl(out, dict(event="close failed", test=t.name, error=repr(e)[:200]))
        display_on()
        notepad_restore()
        Web().kill()


def speed():
    prepare()
    for situation in ("front", "behind"):
        for af in (True, False):
            for rep in range(3):
                t = Calc()
                h = t.open()
                cover = None
                if situation == "behind":
                    cover = Cover()
                    force_fg(h)
                    setup = force_fg(cover.h)
                else:
                    setup = force_fg(h)
                time.sleep(1)
                r = tool("speed", "CalculatorApp.exe", "Button", "Seven", "100", autofocus=af, timeout=120)
                times = r.get("times") or []
                med = statistics.median(times) if times else None
                jl("speed.jsonl", dict(situation=situation, autofocus=af, rep=rep, setup_ok=setup, n=len(times), median_ms=med, min_ms=min(times) if times else None, max_ms=max(times) if times else None, sevens_seen_per_block=r.get("sevens_seen_per_block"), times=times, before=r.get("before"), after=r.get("after"), stage=r.get("stage"), err=r.get("err")))
                print(situation, "af", int(af), "rep", rep, "setup", setup, "n", len(times), "median", med, "blocks", r.get("sevens_seen_per_block"), r.get("stage") or "", flush=True)
                t.close()
                if cover:
                    cover.close()


def tricky():
    """Places a success report might not mean anything happened."""
    prepare()
    notepad_aside()
    out = "tricky.jsonl"
    try:
        # a disabled button in Calculator
        t = Calc()
        t.open()
        force_fg(t.h)
        for name in ("Memory recall", "Clear all memory"):
            before, _ = t.display()
            state_ = tool("read", "CalculatorApp.exe", "Button", name)
            r = tool("press", "CalculatorApp.exe", "Button", name)
            time.sleep(0.5)
            after, _ = t.display()
            rec = jl(out, dict(case="disabled Calculator button", name=name, enabled=state_.get("enabled"), call=r, display_changed=before != after))
            print(rec["case"], name, "enabled", state_.get("enabled"), "call ok", r.get("ok"), r.get("stage"), r.get("hr"), "display changed", before != after, flush=True)
        t.close()

        # a web page: disabled, read-only, and a div pretending to be a button
        t = Web()
        t.open()
        force_fg(t.h)
        pid = ["--also-pid", str(pid_of(t.h))]
        t.js("window.clicks = {}; for (const id of ['off','fake']) document.getElementById(id).addEventListener('click', () => { window.clicks[id] = (window.clicks[id]||0)+1 }); 1")
        for case, role, name, check in (("disabled web button", "Button", "Disabled button", "window.clicks.off||0"), ("div with role=button, click listener", "Button", "Fake button made from a div", "window.clicks.fake||0")):
            r = tool("press", t.app, role, name, *pid)
            time.sleep(0.4)
            seen = t.js(check)
            rec = jl(out, dict(case=case, call=r, page_saw_clicks=seen))
            print(case, "call ok", r.get("ok"), r.get("stage"), r.get("hr"), "page saw", seen, flush=True)
        r = tool("setvalue", t.app, "Edit", "Read only", "changed", *pid)
        time.sleep(0.3)
        v = t.js("document.getElementById('ro').value")
        rec = jl(out, dict(case="read-only web field", call=r, value_now=v))
        print(rec["case"], "call ok", r.get("ok"), r.get("stage"), r.get("hr"), "value", v, flush=True)
        # the field set, and the framework's copy, without Submit
        r = tool("setvalue", t.app, "Edit", "Amount", "555", *pid)
        time.sleep(0.3)
        seen = t.js("JSON.stringify({field: amount.value, state: state, events: events})")
        jl(out, dict(case="field against the page's own copy", call=r, page=seen))
        print("field against page copy", seen, flush=True)
        t.close()

        # a system dialog: Notepad's Save as, Cancel by accessibility
        t = Editor()
        t.open()
        force_fg(t.h)
        r = tool("menu", "Notepad.exe", "Save as", timeout=30)
        time.sleep(1.2)
        d = wait_window(lambda h: pid_of(h) in [pid_of(t.h)] and klass(h) == "#32770", 5)
        inner = tool("read", "Notepad.exe", "Button", "Cancel")
        c = tool("press", "Notepad.exe", "Button", "Cancel")
        time.sleep(1.0)
        again = tool("read", "Notepad.exe", "Button", "Cancel")
        rec = jl(out, dict(case="system Save as dialog, Cancel", opened=r, dialog_top_level=bool(d), cancel_found=inner.get("ok"), call=c, gone_after=not again.get("ok")))
        print(rec["case"], "menu", r.get("ok"), r.get("stage"), "top level", bool(d), "found", inner.get("ok"), "press", c.get("ok"), c.get("stage"), "gone after", not again.get("ok"), flush=True)
        t.close()

        # Electron: the private VS Code copy from the hidden-desktop round
        code = os.path.join(HERE, "..", "whd", "vscode-copy", "Code.exe")
        prof = os.path.join(ROOT, "code-profile")
        p = subprocess.Popen([code, f"--user-data-dir={prof}", f"--extensions-dir={prof}-ext", "--force-renderer-accessibility", "--disable-gpu", "--new-window", "--skip-welcome", "--skip-release-notes", "--disable-workspace-trust"], creationflags=NO_WIN)
        h = wait_window(lambda h: klass(h) == "Chrome_WidgetWin_1" and "Visual Studio Code" in title(h) and "code-copy" not in title(h) and "vscode-copy" in " ".join(_cmd(pid_of(h))), 40)
        jl(out, dict(case="vs code started", window=bool(h)))
        print("vs code window", bool(h), flush=True)
        if h:
            time.sleep(6)
            force_fg(h)
            app = f"hwnd:{int(h)}"
            for role, name, check_role, check_name in (("TabItem", "Search (Ctrl+Shift+F)", "Edit", "Search"), ("TabItem", "Extensions (Ctrl+Shift+X)", "Edit", "Search Extensions in Marketplace")):
                before = tool("read", app, check_role, check_name)
                r = tool("press", app, role, name, "--also-pid", str(pid_of(h)))
                time.sleep(1.5)
                after = tool("read", app, check_role, check_name)
                rec = jl(out, dict(case="VS Code activity bar", name=name, call={k: r.get(k) for k in ("ok", "stage", "err", "hr", "call_ms")}, panel_before=before.get("ok"), panel_after=after.get("ok")))
                print(rec["case"], name, "call", r.get("ok"), r.get("stage"), r.get("err"), "panel before", before.get("ok"), "after", after.get("ok"), flush=True)
            names = subprocess.run([PY, TOOL, "dump", app], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=60, creationflags=NO_WIN).stdout
            rows = [json.loads(l) for l in names.splitlines() if l.strip()]
            jl(out, dict(case="VS Code controls", counts=len(rows), buttons=[r.get("name") for r in rows if r.get("role") in ("TabItem",)][:20]))
            print("vs code tabs", [r.get("name") for r in rows if r.get("role") == "TabItem"][:12], flush=True)
        for q in psutil.process_iter(["name", "cmdline"]):
            try:
                if (q.info["name"] or "").lower() == "code.exe" and any("cwm-test" in a for a in (q.info["cmdline"] or [])):
                    q.kill()
            except psutil.Error:
                pass
    finally:
        notepad_restore()
        Web().kill()


def _cmd(pid):
    try:
        return psutil.Process(pid).cmdline()
    except psutil.Error:
        return []


def session_locked():
    """Is the input desktop the secure one? OpenInputDesktop is refused when it is."""
    k = ctypes.WinDLL("user32", use_last_error=True)
    k.OpenInputDesktop.restype = ctypes.c_void_p
    d = k.OpenInputDesktop(0, False, 0x0100)
    if d:
        k.CloseDesktop.argtypes = [ctypes.c_void_p]
        k.CloseDesktop(d)
        return False
    return True


def locked():
    """Locks the screen once. It cannot be unlocked from here, so everything happens in this one lock."""
    global WATCH
    prepare()
    notepad_aside()
    WATCH = Watch()
    out = "locked.jsonl"
    opened = {}
    try:
        for T in TARGETS:
            t = T()
            t.open()
            opened[t.name] = t
        jl(out, dict(event="ready", windows={k: bool(v.h) for k, v in opened.items()}, locked=session_locked(), display=WATCH.state))
        import threading
        import run_treeprobe_child as tree
        SEEN = dict(zip(("calc-press", "editor-set", "checkbox", "web-set"), (("CalculatorApp.exe", 50000, "Seven"), ("Notepad.exe", 50030, ""), ("SystemSettings.exe", 50002, Settings.box), ("chrome.exe", 50004, "Amount"))))

        def beat():
            # a gap in these lines means the machine stopped running code
            while True:
                jl("heartbeat.jsonl", dict(locked=session_locked(), display=WATCH.state, idle=idle_s()))
                time.sleep(5)

        threading.Thread(target=beat, daemon=True).start()
        for name, t in opened.items():
            jl(out, dict(event="tree", round="before locking", test=name, seen=tree.count(t, *SEEN[name])))
        time.sleep(3)
        ctypes.windll.user32.LockWorkStation()
        jl(out, dict(event="lock asked"))
        for round_name, at in (("30 s after locking", 30), ("5 min after locking", 300)):
            t0 = time.time()
            while time.time() - t0 < (at if round_name.startswith("30") else at - 30):
                time.sleep(1)
            jl(out, dict(event="round", round=round_name, locked=session_locked(), display=WATCH.state, fg=int(u.GetForegroundWindow() or 0)))
            for name, t in opened.items():
                seen = tree.count(t, *SEEN[name])
                jl(out, dict(event="tree", round=round_name, test=name, display=WATCH.state, seen=seen))
                print(round_name, name, "tree", seen, flush=True)
            for name, t in opened.items():
                for af in (True, False):
                    for rep in range(2):
                        calls = t.act(af)
                        time.sleep(0.5)
                        v = t.verify()
                        rec = jl(out, dict(event="cell", round=round_name, test=name, autofocus=af, rep=rep, locked=session_locked(), display=WATCH.state, calls=calls, verify=v))
                        print(round_name, name, "af", int(af), "rep", rep, "worked", v["worked"], [c.get("ok") if c.get("ok") else c.get("stage") for c in calls], flush=True)
            restore_checkbox(opened["checkbox"])
        # starting an application while locked
        for T in TARGETS:
            name = T.name
            opened[name].close()
            t = T()
            t0 = time.time()
            try:
                h = t.open()
                appeared = round(time.time() - t0, 1) if h else None
                calls = t.act(True) if h else []
                time.sleep(0.5)
                v = t.verify() if h else None
                jl(out, dict(event="started while locked", test=name, window_after_s=appeared, locked=session_locked(), calls=calls, verify=v))
            except Exception as e:  # noqa: BLE001  a failure here is a result
                jl(out, dict(event="started while locked", test=name, error=repr(e)[:300]))
            finally:
                t.close()
    finally:
        jl(out, dict(event="end", locked=session_locked(), display=WATCH.state))
        for t in opened.values():
            try:
                t.close()
            except Exception as e:  # noqa: BLE001
                jl(out, dict(event="close failed", test=t.name, error=repr(e)[:200]))
        notepad_restore()
        Web().kill()


if __name__ == "__main__":
    a = sys.argv[1]
    rest = sys.argv[2:]
    {"smoke": smoke, "matrix": lambda: matrix(rest or None), "asleep": asleep, "speed": speed, "tricky": tricky, "locked": locked}[a]()
