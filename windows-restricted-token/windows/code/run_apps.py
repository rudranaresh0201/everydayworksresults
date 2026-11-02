"""Stage C apps, D job object, E grants and principals, F TLS through Python and Chrome.

  python run_apps.py notepad [recipes...]
  python run_apps.py libreoffice [recipes...]
  python run_apps.py job
  python run_apps.py grants
  python run_apps.py tls
  python run_apps.py chrome
"""
import hashlib
import json
import os
import subprocess
import sys
import time

import psutil
import win32security

from wrtlib import *

NOTEPAD = r"C:\Windows\System32\notepad.exe"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
LO_PY = r"C:\Program Files\LibreOffice\program\python.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NP_TOOL = os.path.join(HERE, "np_tool.py")
GR = ROOT + r"\grants"
ME = None


def me_sid():
    global ME
    if not ME:
        import win32security
        ME = win32security.ConvertSidToStringSid(win32security.LookupAccountName(None, os.environ["USERNAME"])[0])
    return ME


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def job_lines(res):
    b = [r for r in res if r.get("launch") == "job-before-close"]
    a = [r for r in res if r.get("launch") == "job-after-close"]
    return (b[-1]["processes"] if b else None), (a[-1]["processes"] if a else None)


def waited(res):
    w = [r for r in res if r.get("launch") == "waited"]
    return w[-1] if w else None


def tool(args, timeout=40):
    try:
        r = subprocess.run([sys.executable, NP_TOOL] + args, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return dict(ok=False, why="timeout")
    for ln in r.stdout.splitlines():
        try:
            return json.loads(ln)
        except ValueError:
            pass
    return dict(ok=False, why="no output", stderr=r.stderr[-200:])


def light_token(rows):
    """From a probe inspect line: what the window's host really runs as."""
    if not rows or not rows[0].get("ok"):
        return dict(inspect_failed=rows[0].get("err") if rows else None)
    t = rows[0]["token"]
    img = rows[0]["image"].lower()
    return dict(image=os.path.basename(rows[0]["image"]), kind="Store package" if "windowsapps" in img else "System32" if "system32" in img else "other", integrity=t["integrity"], restricted=t["restricted"], user_deny_only=t["user_deny_only"],
                deny=[g.get("name") or g["sid"][-6:] for g in t["groups"] if g["state"] == "deny-only" and g.get("name") not in ("BUILTIN\\Administrators", "Local account and member of Administrators")],
                restricting=[g.get("name") or "other" for g in t["restricting_sids"]])


# ---------------------------------------------------------------- Notepad
def notepad_case(rc, warm=False, label=None):
    label = label or rc
    target = DOCS + rf"\np-{label}.txt"
    start_text, saved_text = f"notepad start {label}", f"notepad saved {label}"
    with open(target, "w", newline="") as f:
        f.write(start_text)
    before = sha(target)
    p, path = start(rc, [NOTEPAD, target], warm=warm, extra=["--wait", "6000", "--close-after", "16000"], cwd=KIT)
    rec = dict(app="notepad", recipe=label, base=rc, warm=bool(warm))
    host, hwnd = None, None
    t0 = time.time()
    while time.time() - t0 < 10 and not hwnd:
        w = windows_of(new_procs(["Notepad.exe"]))
        w = [x for x in w if x[2] == "Notepad"] or w
        if w:
            hwnd, host, cls = w[0]
            rec["window_after_s"] = round(time.time() - t0, 2)
        time.sleep(0.1)
    rec["window"] = bool(hwnd)
    if hwnd:
        rec["host"] = light_token(unconfined([f"inspect:{host}"]))
        time.sleep(1.2)
        rec["title_has_file"] = f"np-{label}" in title(hwnd)
        rec["text_loaded"] = tool(["has", "--hwnd", str(hwnd), "--text", start_text]).get("ok")
        rec["save_call"] = tool(["save", "--hwnd", str(hwnd), "--text", saved_text])
        time.sleep(1.0)
        rec["file_changed"] = sha(target) != before
        rec["file_has_saved_text"] = saved_text in open(target, encoding="utf8", errors="replace").read()
    try:
        p.wait(30)
    except subprocess.TimeoutExpired:
        p.kill()
    res = parse(path)
    rec["launcher"] = [{k: r.get(k) for k in ("launch", "step", "err", "exited", "exit_code", "ms")} for r in res if r.get("launch") in ("error", "waited")]
    bf, af = job_lines(res)
    rec["job_before"], rec["job_after"] = bf, af
    if host:
        rec["host_in_job"] = any(x["pid"] == host for x in (bf or []))
        rec["host_alive_after_job_close"] = psutil.pid_exists(host)
    os.remove(path)
    kill_new_images(["Notepad.exe"])
    time.sleep(0.8)
    return rec


def notepad(recipes=None):
    snapshot_protected()
    out = os.path.join(OUT, "apps.jsonl")
    notepad_aside()
    try:
        for rc in recipes or ALL:
            r = notepad_case(rc)
            jl(out, r)
            print({k: r.get(k) for k in ("recipe", "window", "host", "title_has_file", "text_loaded", "save_call", "file_has_saved_text", "host_in_job", "host_alive_after_job_close")}, r["launcher"], flush=True)
        # an uncooperative app under a warm-up: it never calls RevertToSelf
        for rc in ("R2", "R4"):
            r = notepad_case(rc, warm=True, label=rc + "+warmup")
            jl(out, r)
            print({k: r.get(k) for k in ("recipe", "window", "host", "title_has_file", "text_loaded", "save_call", "file_has_saved_text", "host_in_job")}, r["launcher"], flush=True)
    finally:
        notepad_restore()


# ---------------------------------------------------------------- LibreOffice
def lo_profile(rc):
    return os.path.join(RA, "wrt-test", "lo-" + rc)


def lo_cases(rc, warm=False, label=None, profile=None, docdir=None):
    label = label or rc
    docdir = docdir or DOCS
    prof = profile or lo_profile(label)
    url = "file:///" + prof.replace("\\", "/")
    src = os.path.join(docdir, f"lo-{label}.txt")
    outdir = os.path.join(docdir, f"lo-out-{label}")
    with open(src, "w") as f:
        f.write(f"libreoffice test {label}\n")
    os.makedirs(outdir, exist_ok=True)
    rec = dict(app="libreoffice", recipe=label, base=rc, warm=bool(warm), profile="granted" if profile else "ordinary %APPDATA% folder", docs="granted" if docdir != DOCS else "Documents")
    # open and save with no UI
    t0 = time.time()
    res = run(rc, [SOFFICE, "--headless", "--norestore", "--nologo", f"-env:UserInstallation={url}", "--convert-to", "odt", "--outdir", outdir, src], warm=warm, timeout=70)
    produced = os.path.join(outdir, f"lo-{label}.odt")
    rec["headless"] = dict(outcome=outcome(res), seconds=round(time.time() - t0, 1), output_file=os.path.exists(produced), output_bytes=os.path.getsize(produced) if os.path.exists(produced) else 0)
    kill_new_images(["soffice.bin", "soffice.exe"])
    time.sleep(0.5)
    # the normal program with its window
    p, path = start(rc, [SOFFICE, "--norestore", "--nologo", f"-env:UserInstallation={url}", src], warm=warm, extra=["--wait", "3000", "--close-after", "26000"])
    host, hwnd, classes = None, None, set()
    t1 = time.time()
    while time.time() - t1 < 25 and not hwnd:
        w = windows_of(new_procs(["soffice.bin", "soffice.exe"]))
        classes |= {x[2] for x in w}
        doc = [x for x in w if x[2] == "SALFRAME" and f"lo-{label}" in title(x[0])]
        if doc:
            hwnd, host, _ = doc[0]
            rec["gui_doc_window_s"] = round(time.time() - t1, 1)
        time.sleep(0.2)
    rec["gui_doc_window"] = bool(hwnd)
    rec["gui_window_classes"] = sorted(classes)
    if hwnd:
        rec["host"] = light_token(unconfined([f"inspect:{host}"]))
    try:
        p.wait(40)
    except subprocess.TimeoutExpired:
        p.kill()
    res = parse(path)
    bf, af = job_lines(res)
    rec["gui_launcher"] = [{k: r.get(k) for k in ("launch", "step", "err", "exited", "exit_code")} for r in res if r.get("launch") in ("error", "waited")]
    rec["job_before"], rec["job_after"] = bf, af
    os.remove(path)
    kill_new_images(["soffice.bin", "soffice.exe"])
    time.sleep(0.5)
    return rec


def libreoffice(recipes=None):
    snapshot_protected()
    out = os.path.join(OUT, "apps.jsonl")
    show = ("recipe", "profile", "docs", "headless", "gui_doc_window", "gui_doc_window_s", "gui_window_classes", "host")
    for rc in recipes or ALL:
        r = lo_cases(rc)
        jl(out, r)
        print({k: r.get(k) for k in show}, r["gui_launcher"], flush=True)
    # an uncooperative app under a warm-up: it never calls RevertToSelf
    for rc in ("R2", "R4"):
        r = lo_cases(rc, warm=True, label=rc + "+warmup")
        jl(out, r)
        print({k: r.get(k) for k in show}, r["gui_launcher"], flush=True)
    # the spec's application profile: its region is granted, with a Low label, and its files are inside the grant
    region = ROOT + r"\lo-region"
    fresh(region, (A_SID, "M"))
    low_label(region)
    for rc in ("XA", "XAL"):
        r = lo_cases(rc, profile=region + rf"\profile-{rc}", docdir=region)
        jl(out, r)
        print({k: r.get(k) for k in show}, r["gui_launcher"], flush=True)


# ---------------------------------------------------------------- job object
def job(recipes=None):
    snapshot_protected()
    out = os.path.join(OUT, "job.jsonl")
    rcs = recipes or ["R0", "R1", "R2", "R3", "R4", "L", "X2", "X4D", "XD4", "XA"]
    for rc in rcs:
        for how in ("close-handle", "kill-launcher"):
            for rep in range(3):
                # the first process gets the warm-up if the recipe needs it. Its children have no such help.
                cmd = [PROBE, "revert", "chain:2:90000"]
                if how == "close-handle":
                    p, path = start(rc, cmd, extra=["--close-after", "2500"])
                    p.wait(30)
                    time.sleep(0.1)
                    res = parse(path)
                    bf, af = job_lines(res)
                    rec = dict(recipe=rc, how=how, rep=rep, listed=bf, after=af)
                else:
                    p, path = start(rc, cmd, extra=["--close-after", "60000"])
                    time.sleep(2.5)
                    res = parse(path)
                    pids = [r["pid"] for r in res if r.get("check") == "chain-sleep"]
                    p.kill()
                    p.wait(5)
                    time.sleep(1.0)
                    rec = dict(recipe=rc, how=how, rep=rep, chain_pids=pids, alive=[x for x in pids if psutil.pid_exists(x)])
                res = parse(path)
                rec["chain"] = [{k: r.get(k) for k in ("check", "ok", "err", "child", "arg")} for r in res if r.get("check") in ("chain", "chain-sleep")]
                rec["started"] = next((r.get("pid") for r in res if r.get("launch") == "started"), None)
                os.remove(path)
                jl(out, rec)
            print(rc, how, {k: rec.get(k) for k in ("listed", "after", "chain_pids", "alive")}, [(c["check"], c["ok"], c["err"]) for c in rec["chain"]], flush=True)
    # breaking away, and programs that ask something else to start a process
    for rc in ("R0", "X2", "X4D"):
        res = run(rc, [PROBE, "revert", f'spawnbreak:"{PROBE}" sleep:30000'], timeout=10)
        c = [x for x in res if x.get("check") == "spawnbreak"]
        jl(out, dict(recipe=rc, how="breakaway", result=c))
        print(rc, "breakaway", [(x["ok"], x["err"]) for x in c], flush=True)
    escape = ROOT + r"\escape-test"
    os.makedirs(escape, exist_ok=True)
    for rc in ("R0", "X2", "X4D"):
        before = {x[0] for x in windows_of([p.pid for p in psutil.process_iter()]) if x[2] == "CabinetWClass"}
        exp_before = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "explorer.exe"}
        p, path = start(rc, [PROBE, "revert", f"spawn:C:\\Windows\\explorer.exe {escape}"], extra=["--wait", "3000", "--close-after", "5000"])
        time.sleep(7)
        wins = [x for x in windows_of([q.pid for q in psutil.process_iter()]) if x[2] == "CabinetWClass" and x[0] not in before]
        mine = [x for x in wins if "escape-test" in title(x[0])]
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(0.5)
        res = parse(path)
        bf, af = job_lines(res)
        rec = dict(recipe=rc, how="explorer-handoff", window=bool(mine), host_token=light_token(unconfined([f"inspect:{mine[0][1]}"])) if mine else None,
                   window_survived_job_close=bool(mine) and any(x[0] == mine[0][0] for x in windows_of([q.pid for q in psutil.process_iter()])), listed=bf, spawn=[{k: x.get(k) for k in ("ok", "err")} for x in res if x.get("check") == "spawn"])
        jl(out, rec)
        print(rec, flush=True)
        for x in mine:
            close_window(x[0])
        time.sleep(1)
        os.remove(path)
        for pid in {q.pid for q in psutil.process_iter(["name"]) if (q.info["name"] or "").lower() == "explorer.exe"} - exp_before:
            if pid not in PROTECTED:
                try:
                    psutil.Process(pid).kill()
                except psutil.Error:
                    pass


# ---------------------------------------------------------------- grants and principals
# file rights, spelled out so the grant carries exactly what the row says
GRANT_MASKS = {"R": 0x120089, "RX": 0x1200A9, "M": 0x1301BF, "RW-noexec": 0x13019F}


def add_ace(d, sid, mask):
    """Inheritable allow entry for any SID, registered or not. Keeps the folder's DACL protected."""
    sd = win32security.GetNamedSecurityInfo(d, win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION)
    dacl = sd.GetSecurityDescriptorDacl()
    dacl.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS, 3, mask, win32security.ConvertStringSidToSid(sid))
    win32security.SetNamedSecurityInfo(d, win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION, None, None, dacl, None)


def fresh(d, *grants):
    """grants: (sid, name in GRANT_MASKS)"""
    if os.path.exists(d):
        icacls(d, "/reset", "/T", "/C")
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    r = icacls(d, "/inheritance:r", "/grant:r", f"*{me_sid()}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F")
    if r.returncode:
        raise RuntimeError(f"icacls failed {d} {r.stdout} {r.stderr}")
    for sid, right in grants:
        add_ace(d, sid, GRANT_MASKS[right])


def low_label(d):
    r = icacls(d, "/setintegritylevel", "(OI)(CI)low")
    if r.returncode:
        raise RuntimeError(f"label failed {d} {r.stdout} {r.stderr}")


def grants():
    snapshot_protected()
    out = os.path.join(OUT, "grants.jsonl")
    os.makedirs(GR, exist_ok=True)
    code, run_dir, region, excl = GR + r"\driver-code", GR + r"\driver-run", GR + r"\app-region", GR + r"\app-region\EverydayHabit"
    fresh(code, (D_SID, "RX"))
    # D6/D7: read + write, no execute, carrying a Low label
    fresh(run_dir, (D_SID, "RW-noexec"))
    low_label(run_dir)
    fresh(region, (A_SID, "M"))
    low_label(region)
    # the spec's exclusion: created inside the grant, inheritance stopped, only user + SYSTEM + Administrators
    os.makedirs(excl)
    icacls(excl, "/inheritance:r", "/grant:r", f"*{me_sid()}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F")
    files = {}
    for name, d in (("code", code), ("run", run_dir), ("region", region), ("excl", excl)):
        files[name] = d + rf"\f-{name}.txt"
        with open(files[name], "w") as f:
            f.write("grant test\n")
    # real code to load: a DLL copy in each folder, and a probe copy in the driver's code folder
    dll_src = r"C:\Windows\System32\dbghelp.dll"
    for name, d in (("code", code), ("run", run_dir), ("region", region), ("excl", excl)):
        shutil.copy(dll_src, d + r"\testload.dll")
    shutil.copy(PROBE, code + r"\probe-copy.exe")
    shutil.copy(PROBE, LOCKED_DIR() + r"\probe-copy.exe")
    for p in (code, run_dir, region, excl):
        print(icacls(p).stdout.replace(os.environ["USERNAME"], "<user>"))
    checks = []
    for name in ("code", "run", "region", "excl"):
        d = os.path.dirname(files[name])
        checks += [f"read:{files[name]}", f"write:{files[name]}", f"create:{d}\\wrt-new-x.tmp", f"list:{d}", f"dll:{d}\\testload.dll"]
    labels = {"code": "driver-code", "run": "driver-run", "region": "app-region", "excl": "app-region\\EverydayHabit (protected)"}
    for rc in ("R0", "L", "X2", "X4D", "XD", "XD4", "XAL", "XA"):
        for rep in range(3):
            res = run(rc, [PROBE] + checks, timeout=30)
            ck = checks_only(res)
            rows = []
            for c in ck:
                # list: names the folder itself, the others name a file in it
                d = c["arg"] if c["check"] == "list" else os.path.dirname(c["arg"])
                who = next(v for k, v in labels.items() if os.path.dirname(files[k]) == d)
                rows.append(dict(folder=who, check=c["check"], ok=c["ok"], err=c["err"]))
            jl(out, dict(kind="grant-matrix", recipe=rc, rep=rep, outcome=outcome(res), rows=rows))
        print(rc, outcome(res))
        for name in labels.values():
            print("   ", name.ljust(40), " ".join(f"{r['check']}={'ok' if r['ok'] else r['err']}" for r in rows if r["folder"] == name), flush=True)
    # does an exe have to be readable by the child's own token?
    for rc, exe, why in (("XD4", code + r"\probe-copy.exe", "driver code folder"), ("XA", code + r"\probe-copy.exe", "not granted to this token"), ("X4D", LOCKED_DIR() + r"\probe-copy.exe", "user-only folder"), ("X2", LOCKED_DIR() + r"\probe-copy.exe", "user-only folder")):
        res = run(rc, [exe, "token"], timeout=15, cwd=KIT)
        o = outcome(res)
        ck = checks_only(res)
        rec = dict(kind="image", recipe=rc, exe=why, outcome=o, ran=bool(ck))
        jl(out, rec)
        print(rec, flush=True)


def LOCKED_DIR():
    return ROOT + r"\locked"


# ---------------------------------------------------------------- TLS through Python, the sidecar's route
TLS_PY = r'''import json, socket, ssl, sys
CRLF = chr(13) + chr(10)
out = {"hosts": {}}
try:
    out["root_certs"] = len(ssl.enum_certificates("ROOT"))
except Exception as e:
    out["enum_error"] = repr(e)[:120]
try:
    ctx = ssl.create_default_context()
    out["ctx_certs"] = ctx.cert_store_stats().get("x509_ca")
    for host in ("www.microsoft.com", "github.com", "www.example.com"):
        r = out["hosts"][host] = {}
        try:
            with socket.create_connection((host, 443), timeout=10) as s:
                r["tcp"] = True
                with ctx.wrap_socket(s, server_hostname=host) as t:
                    r["verified"] = True
                    req = CRLF.join(["HEAD / HTTP/1.1", "Host: " + host, "User-Agent: wrt-test", "Connection: close", "", ""])
                    t.sendall(req.encode())
                    r["status_line"] = t.recv(64).decode("ascii", "replace").split(CRLF)[0]
        except Exception as e:
            r["error"] = repr(e)[:160]
except Exception as e:
    out["ctx_error"] = repr(e)[:160]
print(json.dumps(out))
'''


def tls():
    snapshot_protected()
    path = KIT + r"\tls_check.py"
    with open(path, "w") as f:
        f.write(TLS_PY)
    out = os.path.join(OUT, "tls.jsonl")
    for rc in ("R0", "L", "R1", "R2", "R3", "R4", "X2", "X3", "X4D", "XD4", "XA"):
        for rep in range(3):
            res = run(rc, [LO_PY, "-I", path], warm=False, timeout=40)
            o = outcome(res)
            py = [r for r in res if "hosts" in r]
            rec = dict(recipe=rc, rep=rep, outcome=o, python=py[0] if py else None, raw=[r.get("raw") for r in res if "raw" in r][:3])
            jl(out, rec)
        print(rc, o, rec["python"], rec["raw"][:1], flush=True)
    os.remove(path)


# ---------------------------------------------------------------- Chrome, the spec's automation browser route
def chrome():
    snapshot_protected()
    out = os.path.join(OUT, "chrome.jsonl")
    cases = [("R0", None, []), ("L", None, []), ("R2", None, []), ("R4", None, []), ("X2", "S-1-5-32-545", []), ("X4D", "S-1-5-32-545", []), ("XD4", D_SID, []), ("XD4", D_SID, ["--no-sandbox"])]
    for rc, sid, extra in cases:
        label = rc + ("+no-sandbox" if extra else "")
        d = ROOT + rf"\chrome-{label}"
        fresh(d, *([(sid, "M")] if sid else []))
        low_label(d)
        temp = d + r"\tmp"
        os.makedirs(temp)
        env = dict(os.environ, TEMP=temp, TMP=temp)
        pth = tmpout()
        cmd = [LAUNCH] + launch_args(rc, False) + ["--cwd", KIT, "--wait", "60000", "--", CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={d}\\p", "--dump-dom", "https://www.example.com/"] + extra
        t0 = time.time()
        with open(pth, "wb") as f:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW, env=env)
        try:
            p.wait(75)
        except subprocess.TimeoutExpired:
            p.kill()
        secs = round(time.time() - t0, 1)
        time.sleep(0.5)
        raw = open(pth, "rb").read()
        res = parse(pth)
        got = b"Example Domain" in raw
        rec = dict(recipe=label, seconds=secs, page_fetched=got, outcome=outcome(res), output_bytes=len(raw))
        jl(out, rec)
        print(rec, flush=True)
        if not got:
            tail = [ln.decode("utf8", "replace")[:220] for ln in raw.splitlines() if b"launch" not in ln[:12]][-4:]
            print("   tail:", tail, flush=True)
        os.remove(pth)
        for q in psutil.process_iter(["name", "cmdline"]):
            try:
                if q.pid not in PROTECTED and (q.info["name"] or "").lower() == "chrome.exe" and any(d in a for a in (q.info["cmdline"] or [])):
                    q.kill()
            except psutil.Error:
                pass


if __name__ == "__main__":
    import shutil

    a = sys.argv[1]
    rest = sys.argv[2:] or None
    {"notepad": lambda: notepad(rest), "libreoffice": lambda: libreoffice(rest), "job": lambda: job(rest), "grants": grants, "tls": tls, "chrome": chrome}[a]()
