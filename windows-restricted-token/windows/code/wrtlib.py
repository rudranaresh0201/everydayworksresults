"""windows-restricted-token: recipes, running things under a recipe, safe cleanup.

Safety rules this file enforces:
- PROTECTED is every process alive when a stage began. kill_new refuses them.
- Notepad's session folders are renamed aside for a stage and renamed back, so the user's tabs are untouched.
- Test files live under C:\\wrt-test, Documents\\wrt-test, Public\\wrt-test, AppData\\...\\wrt-test.
  Real user files are only ever opened for read and closed. Only counts per folder are recorded.
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import shutil
import subprocess
import time

import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
KIT = r"C:\wrt-kit"
LAUNCH = KIT + r"\launch.exe"
PROBE = KIT + r"\probe.exe"
ROOT = r"C:\wrt-test"
USERPROFILE = os.environ["USERPROFILE"]
LA = os.environ["LOCALAPPDATA"]
RA = os.environ["APPDATA"]
DOCS = os.path.join(USERPROFILE, "Documents", "wrt-test")
PUB = r"C:\Users\Public\wrt-test"
NO_WINDOW = 0x08000000

SP = "INTERACTIVE,AuthUsers,USER"
CH = "Users,Everyone,LOGON,RESTRICTED"
CN = "Users,Everyone,RESTRICTED"
D_SID = "S-1-5-21-1111111111-2222222222-3333333333-4001"  # made up: no such account exists
A_SID = "S-1-5-21-1111111111-2222222222-3333333333-4002"
# name: (launcher args, needs warm-up to run a probe at all, description)
RECIPES = {
    "R0": ([], False, "control: nothing disabled, Medium"),
    "R1": (["--disable", "Users,Everyone,INTERACTIVE"], True, "brief: Users, Everyone, INTERACTIVE deny-only, Medium"),
    "R2": (["--disable", "Users,Everyone,INTERACTIVE", "--low"], True, "brief: same, Low"),
    "R3": (["--disable", "Users,Everyone,INTERACTIVE,USER"], True, "brief: + user SID deny-only, Medium"),
    "R4": (["--disable", "Users,Everyone,INTERACTIVE,USER", "--low"], True, "brief: same, Low"),
    "L": (["--low"], False, "extra: nothing disabled, Low"),
    "X2": (["--restrict", CH, "--low"], False, "extra: restricting SIDs Users, Everyone, logon, RESTRICTED, Low"),
    "X2M": (["--restrict", CH], False, "extra: same restricting SIDs, Medium"),
    "X3": (["--disable", SP, "--low"], False, "extra: INTERACTIVE, AuthUsers, user SID deny-only, Low"),
    "X3M": (["--disable", SP], False, "extra: same, Medium"),
    "X4": (["--restrict", CN, "--low"], False, "extra: restricting SIDs Users, Everyone, RESTRICTED (no logon SID), Low"),
    "X4M": (["--restrict", CN], False, "extra: same, Medium"),
    "X4U": (["--restrict", CN, "--low", "--uilimit"], False, "extra: X4 plus the job's UI limits"),
    "X4D": (["--restrict", CN, "--low", "--dacl-fix"], False, "extra: X4 with a default DACL covering the restricting SIDs"),
    "X4DM": (["--restrict", CN, "--dacl-fix"], False, "extra: same, Medium"),
    "X4DU": (["--restrict", CN, "--low", "--dacl-fix", "--uilimit"], False, "extra: X4D plus the job's UI limits"),
    "XD": (["--restrict", CH + "," + D_SID, "--low"], False, "extra: X2 plus a made-up stable driver SID"),
    "XD4": (["--restrict", CN + "," + D_SID, "--low", "--dacl-fix"], False, "extra: X4D plus the driver SID"),
    "XA": (["--restrict", CN + "," + A_SID, "--dacl-fix"], False, "extra: X4DM plus a made-up stable application SID"),
    "XAL": (["--restrict", CN + "," + A_SID, "--low", "--dacl-fix"], False, "extra: same, Low"),
}
BRIEF = ["R0", "R1", "R2", "R3", "R4"]
ALL = list(RECIPES)

PROTECTED = set()


def snapshot_protected():
    PROTECTED.update(psutil.pids())


def jl(path, rec):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def parse(path):
    res = []
    try:
        with open(path, encoding="utf8", errors="replace") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    res.append(json.loads(ln))
                except ValueError:
                    res.append({"raw": ln[:300]})
    except OSError:
        pass
    return res


def tmpout():
    os.makedirs(os.path.join(OUT, "tmp"), exist_ok=True)
    return os.path.join(OUT, "tmp", f"t{time.time_ns()}.txt")


def launch_args(recipe, warm=None, extra=()):
    a, need, _ = RECIPES[recipe]
    a = list(a)
    if warm is None:
        warm = need
    if warm:
        a += ["--warmup", "rsa"]
    return a + list(extra)


def start(recipe, cmd, warm=None, extra=(), cwd=KIT):
    """Start launch.exe in the background. Returns (Popen, output file path)."""
    path = tmpout()
    f = open(path, "wb")
    line = [LAUNCH] + launch_args(recipe, warm, extra) + ["--cwd", cwd, "--"] + list(cmd)
    p = subprocess.Popen(line, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    f.close()
    return p, path


def run(recipe, cmd, warm=None, extra=(), timeout=120, cwd=KIT):
    """Run a command under a recipe and wait. The launcher waits for the child."""
    p, path = start(recipe, cmd, warm, list(extra) + ["--wait", str(timeout * 1000)], cwd)
    try:
        p.wait(timeout + 10)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(5)
    time.sleep(0.05)
    res = parse(path)
    try:
        os.remove(path)
    except OSError:
        pass
    return res


def wait_line(path, pred, secs=10):
    end = time.time() + secs
    while time.time() < end:
        for r in parse(path):
            if pred(r):
                return r
        time.sleep(0.05)
    return None


def unconfined(args, timeout=60):
    r = subprocess.run([PROBE] + list(args), stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    out = []
    for ln in r.stdout.decode("utf8", "replace").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


def checks_only(res):
    return [r for r in res if "check" in r]


def outcome(res):
    """Launcher's verdict about the started process."""
    for r in res:
        if r.get("launch") == "error":
            return dict(start=False, step=r.get("step"), err=r.get("err"))
    w = [r for r in res if r.get("launch") == "waited"]
    if w:
        return dict(start=True, exited=w[-1]["exited"], exit_code=w[-1]["exit_code"], ms=w[-1]["ms"])
    return dict(start=None)


def kill_new(pids):
    done = []
    for pid in set(pids):
        if pid in PROTECTED or not pid:
            continue
        try:
            p = psutil.Process(pid)
            for c in p.children(recursive=True):
                if c.pid not in PROTECTED:
                    c.kill()
                    done.append(c.pid)
            p.kill()
            done.append(pid)
        except psutil.Error:
            pass
    return done


def new_procs(names):
    low = {n.lower() for n in names}
    out = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if p.info["pid"] not in PROTECTED and (p.info["name"] or "").lower() in low:
                out.append(p.info["pid"])
        except psutil.Error:
            pass
    return out


def kill_new_images(names):
    for pid in new_procs(names):
        try:
            psutil.Process(pid).kill()
        except psutil.Error:
            pass


# ------------------------------------------------------------------ windows
user32 = ctypes.WinDLL("user32", use_last_error=True)
EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, W.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]


def windows_of(pids):
    """Visible top-level windows of these processes: (hwnd, pid, class). Titles are read only by has_title."""
    want = set(pids)
    out = []

    def cb(h, _):
        if user32.IsWindowVisible(h):
            d = W.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(d))
            if d.value in want:
                b = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(h, b, 128)
                out.append((h, d.value, b.value))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return out


def title(h):
    b = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(h, b, 512)
    return b.value


def close_window(h):
    user32.PostMessageW(h, 0x10, 0, 0)  # WM_CLOSE


# ------------------------------------------------------------------ Notepad's own state
NP_STATE = os.path.join(LA, r"Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")
NP_DIRS = ("TabState", "WindowState")


def notepad_aside():
    if any(True for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "notepad.exe"):
        raise SystemExit("Notepad is open: refusing to touch its session state")
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".wrt-aside")
        if os.path.exists(src) and not os.path.exists(dst):
            os.rename(src, dst)


def notepad_restore():
    kill_new_images(["Notepad.exe"])
    time.sleep(0.7)
    for d in NP_DIRS:
        src, dst = os.path.join(NP_STATE, d), os.path.join(NP_STATE, d + ".wrt-aside")
        if os.path.exists(dst):
            if os.path.exists(src):
                shutil.rmtree(src, ignore_errors=True)
            os.rename(dst, src)


def icacls(*args):
    return subprocess.run(["icacls", *args], capture_output=True, text=True, creationflags=NO_WINDOW)
