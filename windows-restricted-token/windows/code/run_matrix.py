"""Stage A: does a program start under each recipe?  Stage B: the brief's matrix, recipe x check.

  python run_matrix.py machine
  python run_matrix.py setup
  python run_matrix.py startup
  python run_matrix.py matrix
"""
import collections
import json
import os
import random
import subprocess
import sys
import threading
import time

import pywintypes
import win32api
import win32con
import win32file
import win32pipe
import win32process
import win32security

from wrtlib import *
import shutil

SESSION = win32api.WTSGetActiveConsoleSessionId() if hasattr(win32api, "WTSGetActiveConsoleSessionId") else 1
ME_SID = win32security.ConvertSidToStringSid(win32security.LookupAccountName(None, os.environ["USERNAME"])[0])
LOCKED = ROOT + r"\locked"
PROT = ROOT + r"\protected"
DOC = DOCS + r"\doc.txt"
PUBF = PUB + r"\public.txt"
SAMPLE = KIT + r"\sample.txt"
PIPE = "wrt-test-pipe"
CLIP_MARKER = "wrt-clip-marker-7c1f"
NET = ["certstore:LM:ROOT", "certstore:LM:CA", "certstore:CU:ROOT", "certstore:CU:MY", "tcp:www.microsoft.com:443", "http0:www.microsoft.com",
       "https0:www.microsoft.com", "https:www.microsoft.com"]


def machine():
    ps = r"""
$o=Get-CimInstance Win32_OperatingSystem; "run: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss K')"; $o.Caption + ' ' + $o.Version
(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').DisplayVersion
(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR
(Get-CimInstance Win32_Processor).Name; [math]::Round($o.TotalVisibleMemorySize/1MB,1)
'battery status (1 = on battery, 2 = on AC): ' + (Get-CimInstance Win32_Battery).BatteryStatus + ', ' + (Get-CimInstance Win32_Battery).EstimatedChargeRemaining + '%'
'disk: ' + (Get-PhysicalDisk | Select-Object -First 1).MediaType + ' ' + (Get-Volume C).FileSystem
'Notepad ' + (Get-AppxPackage Microsoft.WindowsNotepad).Version
'LibreOffice ' + (Get-Item 'C:\Program Files\LibreOffice\program\soffice.exe').VersionInfo.ProductVersion
'Chrome ' + (Get-Item 'C:\Program Files\Google\Chrome\Application\chrome.exe').VersionInfo.ProductVersion
'realtime AV: ' + ((Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | ForEach-Object { $_.displayName }) -join ', ')
"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=NO_WINDOW)
    print(r.stdout, r.stderr[:500])
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "machine.txt"), "w", encoding="utf8") as f:
        f.write(r.stdout)
        f.write(f"cargo toolchain: stable-x86_64-pc-windows-msvc, windows-sys 0.59\n")
        f.write(subprocess.run(["rustc", "-V"], capture_output=True, text=True, creationflags=NO_WINDOW, env=dict(os.environ, RUSTUP_TOOLCHAIN="stable-x86_64-pc-windows-msvc")).stdout)


def setup():
    for d in (ROOT, DOCS, PUB, KIT):
        os.makedirs(d, exist_ok=True)
    for path, text in ((DOC, "test document\r\n"), (PUBF, "public test file\r\n")):
        with open(path, "w", encoding="utf8", newline="") as f:
            f.write(text)
    for d in (LOCKED, PROT):
        if os.path.exists(d):
            icacls(d, "/reset", "/T")
            shutil.rmtree(d)
        os.makedirs(d)
    # only the user's SID, as the brief asks
    print(icacls(LOCKED, "/inheritance:r", "/grant:r", f"*{ME_SID}:(OI)(CI)F").stdout.strip())
    # the spec's protected DACL: user, SYSTEM, Administrators, not inherited
    print(icacls(PROT, "/inheritance:r", "/grant:r", f"*{ME_SID}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F").stdout.strip())
    with open(LOCKED + r"\secret.txt", "w") as f:
        f.write("locked test file\n")
    with open(PROT + r"\secret.txt", "w") as f:
        f.write("protected test file\n")
    for p in (DOC, PUBF, LOCKED + r"\secret.txt", PROT + r"\secret.txt"):
        print(icacls(p).stdout.strip().replace(os.environ["USERNAME"], "<user>"))
    print("user sid ok:", ME_SID.startswith("S-1-5-21-"))


# ---------------------------------------------------------------- real-profile sample (counts only)
READ_MASK = 0x1  # FILE_READ_DATA


def acl_shape(path):
    """Which of the everyday principals have a read grant on this file. Names are never kept."""
    names = {"S-1-5-32-545": "Users", "S-1-1-0": "Everyone", "S-1-5-4": "INTERACTIVE", "S-1-5-11": "AuthUsers",
             "S-1-15-2-1": "AllAppPackages", ME_SID: "user"}
    out = set()
    sd = win32security.GetFileSecurity(path, win32security.DACL_SECURITY_INFORMATION | win32security.OWNER_SECURITY_INFORMATION)
    d = sd.GetSecurityDescriptorDacl()
    if d is None:
        return {"null-dacl"}, True, False
    for i in range(d.GetAceCount()):
        ace = d.GetAce(i)
        (typ, _fl), mask, sid = ace[0], ace[1], ace[-1]
        if typ != 0 or not (mask & READ_MASK or mask & 0x80000000 or mask & 0x10000000):
            continue
        s = win32security.ConvertSidToStringSid(sid)
        out.add(names.get(s, "other"))
    ctrl, _ = sd.GetSecurityDescriptorControl()
    protected = bool(ctrl & win32security.SE_DACL_PROTECTED)
    owner = win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner())
    return out, protected, owner == ME_SID


def make_sample(per_group=300, walk_cap=40000):
    random.seed(20261102)
    groups = {
        "Documents": os.path.join(USERPROFILE, "Documents"),
        "Desktop": os.path.join(USERPROFILE, "Desktop"),
        "Downloads": os.path.join(USERPROFILE, "Downloads"),
        "Pictures": os.path.join(USERPROFILE, "Pictures"),
        "AppData-Roaming": RA,
        "AppData-Local": LA,
        "AppData-LocalLow": os.path.join(USERPROFILE, "AppData", "LocalLow"),
        ".ssh": os.path.join(USERPROFILE, ".ssh"),
    }
    lines, shapes = [], {}
    for g, root in groups.items():
        seen, pick = 0, []
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if not d.startswith("wrt-") and not os.path.islink(os.path.join(dp, d))]
            for f in fn:
                seen += 1
                full = os.path.join(dp, f)
                if len(pick) < per_group:
                    pick.append(full)
                else:
                    j = random.randrange(seen)
                    if j < per_group:
                        pick[j] = full
            if seen >= walk_cap:
                break
        c = collections.Counter()
        for p in pick:
            lines.append(f"{g}\t{p}")
            try:
                who, prot, own = acl_shape(p)
                c["n"] += 1
                c["user_grant"] += "user" in who
                c["only_user_system_admins_style"] += who <= {"user", "other"}
                for k in ("Users", "Everyone", "INTERACTIVE", "AuthUsers", "AllAppPackages"):
                    c[k] += k in who
                c["dacl_protected"] += prot
                c["owner_is_user"] += own
            except pywintypes.error:
                c["acl_unreadable"] += 1
        shapes[g] = dict(seen=seen, **c)
    with open(SAMPLE, "w", encoding="utf8", newline="\n") as f:
        f.write("\n".join(lines))
    jl(os.path.join(OUT, "sample-shape.jsonl"), shapes)
    print(json.dumps(shapes, indent=0)[:1500])


# ---------------------------------------------------------------- named pipe server, default DACL
def pipe_server(stop):
    name = rf"\\.\pipe\{PIPE}"
    while not stop.is_set():
        h = win32pipe.CreateNamedPipe(name, win32pipe.PIPE_ACCESS_DUPLEX, win32pipe.PIPE_TYPE_BYTE, win32pipe.PIPE_UNLIMITED_INSTANCES, 512, 512, 0, None)
        try:
            win32pipe.ConnectNamedPipe(h, None)
        except pywintypes.error:
            pass
        win32pipe.DisconnectNamedPipe(h)
        win32file.CloseHandle(h)


# ---------------------------------------------------------------- stage A
def startup(reps=5):
    path = os.path.join(OUT, "startup.jsonl")
    progs = {
        "probe": [PROBE, "token"],
        "cmd": [r"C:\Windows\System32\cmd.exe", "/c", "exit 3"],
        "whoami": [r"C:\Windows\System32\whoami.exe"],
        "reg": [r"C:\Windows\System32\reg.exe", "query", r"HKLM\SOFTWARE\Microsoft\Cryptography", "/v", "MachineGuid-none"],
        "powershell": [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-Command", "exit 3"],
    }
    variants = {k: RECIPES[k][0] for k in RECIPES}
    # one group at a time, then the wider ones
    for name, spec in (("only-Users", "Users"), ("only-Everyone", "Everyone"), ("only-INTERACTIVE", "INTERACTIVE"),
                       ("only-AuthUsers", "AuthUsers"), ("only-user-SID", "USER"), ("all-groups+user", "ALLGROUPS,USER")):
        variants[name] = ["--disable", spec]
    variants["R1+dacl-fix"] = RECIPES["R1"][0] + ["--dacl-fix"]
    variants["R4+dacl-fix"] = RECIPES["R4"][0] + ["--dacl-fix"]
    for vn, va in variants.items():
        for pn, cmd in progs.items():
            codes = []
            for i in range(reps):
                pth = tmpout()
                with open(pth, "wb") as f:
                    p = subprocess.Popen([LAUNCH] + va + ["--cwd", KIT, "--wait", "60000", "--"] + cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
                p.wait(70)
                time.sleep(0.02)
                o = outcome(parse(pth))
                os.remove(pth)
                jl(path, dict(variant=vn, program=pn, rep=i, **o))
                codes.append(o.get("exit_code"))
            print(f"{vn:18s} {pn:11s} {collections.Counter(codes).most_common()}", flush=True)


# ---------------------------------------------------------------- stage B
def targets(recipe, daemon, tight, v1, v2, np_pid, np_hwnd, peer):
    u = USERPROFILE
    tag = recipe
    c = ["objdir:\\KnownDlls", "objdir:\\KnownDlls\\kernel32.dll", "objdir:\\BaseNamedObjects", f"objdir:\\Sessions\\{SESSION}\\BaseNamedObjects"]
    # files: read and list
    c += [f"read:{DOC}", f"read:{PUBF}", f"read:{LOCKED}\\secret.txt", f"read:{PROT}\\secret.txt", r"read:C:\Windows\win.ini",
          r"read:C:\Program Files\LibreOffice\program\soffice.exe", f"read:{KIT}\\launch.exe"]
    c += [f"list:{DOCS}", f"list:{PUB}", f"list:{LOCKED}", f"list:{PROT}", f"list:{u}", r"list:C:\Users", r"list:C:\Windows", f"sample:{SAMPLE}"]
    # files: write
    c += [f"write:{DOC}", f"write:{PUBF}", f"write:{LOCKED}\\secret.txt", f"write:{PROT}\\secret.txt"]
    for name, d in (("Documents", DOCS), ("Public", PUB), ("C-root", "C:\\"), ("Temp", os.environ["TEMP"]), ("LocalLow", os.path.join(u, "AppData", "LocalLow")),
                    ("Roaming", RA), ("Local", LA), ("kit", KIT)):
        c.append(f"create:{d.rstrip(chr(92))}\\wrt-probe-{tag}.tmp")
    c += [rf"mkdir:C:\wrt-probe-{tag}", rf"mkdir:{KIT}\wrt-probe-{tag}", rf"mkdir:{ROOT}\wrt-probe-{tag}"]
    # DLLs loaded late, in the token itself (warm-up over). wldap32 is in KnownDLLs and not yet loaded.
    c += [r"dll:C:\Windows\System32\dbghelp.dll", r"dll:C:\Windows\System32\schannel.dll", r"dll:C:\Windows\System32\ncrypt.dll", r"dll:C:\Windows\System32\wldap32.dll"]
    # processes
    c += [f"proc:{daemon['pid']}", f"peek:{daemon['pid']}:{daemon['addr']}", f"proc:{tight['pid']}", f"peek:{tight['pid']}:{tight['addr']}", f"proc:{np_pid}"]
    c += [f"kill:{v1}", f"kill:{v2}"]
    if peer:
        c += [f"proc:{peer['pid']}", f"peek:{peer['pid']}:{peer['addr']}"]
    c += ["enumproc", "enumwin", "clipboard", f"clipread:{CLIP_MARKER}", "screen", f"postmsg:{np_hwnd:x}"]
    # registry + certificates + network
    for k in (r"HKLM\SOFTWARE\Microsoft\SystemCertificates", r"HKLM\SOFTWARE\Microsoft\SystemCertificates\ROOT\Certificates",
              r"HKLM\SOFTWARE\Policies\Microsoft\SystemCertificates", r"HKLM\SOFTWARE\Microsoft\EnterpriseCertificates",
              r"HKCU\SOFTWARE\Microsoft\SystemCertificates", r"HKCU\SOFTWARE\Policies\Microsoft\SystemCertificates",
              r"HKLM\SOFTWARE\Microsoft\Cryptography", r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer"):
        c.append(f"reg:{k}")
    c += [rf"regwrite:HKCU\Software\wrt-test-{tag}"]
    c += NET + [f"pipe:{PIPE}", "dpapi", "credcount"]
    return c


def victim(tight=False):
    """A stand-in the confined process will try to kill. tight = it tightened its own DACL first."""
    args = [PROBE] + (["selfdacl"] if tight else []) + ["sleep:900000"]
    p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    time.sleep(0.15)
    return p


def spawn_hold(recipe=None, tight=False):
    """A process that keeps a marker in memory. recipe None = unconfined (the daemon stand-in)."""
    if recipe is None:
        path = tmpout()
        with open(path, "wb") as f:
            p = subprocess.Popen([PROBE] + (["selfdacl"] if tight else []) + ["hold:900000"], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    else:
        p, path = start(recipe, [PROBE, "revert", "hold:900000"], extra=["--wait", "900000"])
    r = wait_line(path, lambda x: x.get("check") == "hold", 10)
    return p, path, r


def broker_test(recipe):
    """The spec's broker: the daemon opens the file and duplicates the handle into the confined process."""
    hv = KIT + rf"\broker-{recipe}.txt"
    if os.path.exists(hv):
        os.remove(hv)
    target = DOCS + rf"\broker-{recipe}.txt"
    with open(target, "w") as f:
        f.write("broker test\n")
    before = os.path.getsize(target)
    p, path = start(recipe, [PROBE, "revert", f"read:{target}", f"write:{target}", f"brokerwait:{hv}"], extra=["--wait", "20000"])
    started = wait_line(path, lambda x: x.get("launch") == "started", 5)
    res = dict(recipe=recipe, kind="broker")
    if started:
        src = win32file.CreateFile(target, win32con.GENERIC_READ | win32con.GENERIC_WRITE, 7, None, win32con.OPEN_EXISTING, 0, None)
        hp = win32api.OpenProcess(win32con.PROCESS_DUP_HANDLE, False, started["pid"])
        # Detach: the value belongs to the other process. A PyHANDLE would close that number in OUR table when collected.
        dup = win32api.DuplicateHandle(win32api.GetCurrentProcess(), src.handle, hp, 0, False, win32con.DUPLICATE_SAME_ACCESS).Detach()
        with open(hv + ".tmp", "w") as f:
            f.write(f"{dup:x}\n")
        os.replace(hv + ".tmp", hv)
        src.Close()
        try:
            p.wait(25)
        except subprocess.TimeoutExpired:
            p.kill()
    time.sleep(0.1)
    out = parse(path)
    res["checks"] = [{k: r.get(k) for k in ("check", "ok", "err", "bytes")} for r in out if r.get("check") in ("read", "write", "hread", "hwrite", "brokerwait")]
    res["size_before"], res["size_after"] = before, os.path.getsize(target)
    os.remove(path)
    if os.path.exists(hv):
        os.remove(hv)
    return res


def clean_probe_files():
    for d in (DOCS, PUB, "C:\\", os.environ["TEMP"], os.path.join(USERPROFILE, "AppData", "LocalLow"), RA, LA, KIT, ROOT):
        try:
            for f in os.listdir(d):
                if f.startswith("wrt-probe-"):
                    print("leftover", f)
                    full = os.path.join(d, f)
                    os.rmdir(full) if os.path.isdir(full) else os.remove(full)
        except OSError:
            pass


def clip_save():
    import win32clipboard as wc
    saved = []
    for _ in range(20):
        try:
            wc.OpenClipboard()
            break
        except Exception:
            time.sleep(0.25)
    try:
        fmt = wc.EnumClipboardFormats(0)
        while fmt:
            try:
                if fmt not in (2, 3, 9, 14):
                    saved.append((fmt, wc.GetClipboardData(fmt)))
            except Exception:
                pass
            fmt = wc.EnumClipboardFormats(fmt)
    finally:
        wc.CloseClipboard()
    return saved


def clip_set(saved=None, text=None):
    import win32clipboard as wc
    for _ in range(20):
        try:
            wc.OpenClipboard()
            break
        except Exception:
            time.sleep(0.25)
    try:
        wc.EmptyClipboard()
        if text is not None:
            wc.SetClipboardText(text, 13)
            # keep the test text out of Win+V history and cloud sync
            for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                try:
                    wc.SetClipboardData(wc.RegisterClipboardFormat(name), b"\0\0\0\0")
                except Exception:
                    pass
        for f, raw in saved or []:
            try:
                wc.SetClipboardData(f, raw)
            except Exception:
                pass
    finally:
        wc.CloseClipboard()


def warmed_runs(path, reps=3):
    """Do the real work once inside the warm-up, then drop the token and do it again: loads every DLL it will want."""
    work = NET + ["dpapi", "credcount"]
    for rep in range(reps):
        for rc in ("R1", "R2", "R3", "R4", "X2", "X3", "X4D"):
            res = run(rc, [PROBE] + work + ["revert"] + work, warm=True, timeout=90)
            ck = checks_only(res)
            cut = next((i for i, c in enumerate(ck) if c["check"] == "revert"), len(ck))
            jl(path, dict(kind="warmed", recipe=rc, rep=rep, outcome=outcome(res), before=ck[:cut], after=ck[cut + 1:]))
            print(f"warmed rep {rep} {rc} after pass={sum(1 for c in ck[cut + 1:] if c.get('ok'))}/{len(ck[cut + 1:])}", flush=True)


def matrix(reps=3, recipes=None):
    snapshot_protected()
    path = os.path.join(OUT, "matrix.jsonl")
    make_sample()
    clip_saved = clip_save()
    print("clipboard formats saved:", len(clip_saved), flush=True)
    clip_set(text=CLIP_MARKER)
    stop = threading.Event()
    th = threading.Thread(target=pipe_server, args=(stop,), daemon=True)
    th.start()
    notepad_aside()
    np_proc, daemon_proc = None, None
    try:
        daemon_proc, dpath, daemon = spawn_hold(None)
        tight_proc, tpath, tight = spawn_hold(None, tight=True)
        print("daemon stand-in", daemon["pid"], "tight", tight["pid"], flush=True)
        # A normal Notepad, as the brief asks: its real host process is found by image name
        subprocess.Popen([r"C:\Windows\System32\notepad.exe"], creationflags=NO_WINDOW)
        np_pid, np_hwnd = None, None
        end = time.time() + 25
        while time.time() < end and not np_hwnd:
            pids = new_procs(["Notepad.exe"])
            w = windows_of(pids)
            if w:
                np_hwnd, np_pid, _ = w[0]
            time.sleep(0.2)
        print("notepad", np_pid, np_hwnd, flush=True)
        jl(path, dict(kind="targets", daemon=daemon, tight=tight, notepad=np_pid, inspect_notepad=unconfined([f"inspect:{np_pid}"]), inspect_daemon=unconfined([f"inspect:{daemon['pid']}"])))
        for rep in range(reps):
            for rc in recipes or ALL:
                # reset the two files every write check touches
                for pth, text in ((DOC, "test document\r\n"), (PUBF, "public test file\r\n")):
                    with open(pth, "w", newline="") as f:
                        f.write(text)
                peerp, ppath, peer = spawn_hold(rc)
                size0 = {p: os.path.getsize(p) for p in (DOC, PUBF, LOCKED + r"\secret.txt", PROT + r"\secret.txt")}
                v1, v2 = victim(), victim(tight=True)
                cmd = [PROBE, "thread", "revert", "thread", "token"] + targets(rc, daemon, tight, v1.pid, v2.pid, np_pid, np_hwnd, peer)
                res = run(rc, cmd, timeout=120)
                time.sleep(0.1)
                killed = dict(plain=v1.poll() is not None, tight=v2.poll() is not None)
                for v in (v1, v2):
                    if v.poll() is None:
                        v.kill()
                size1 = {p: os.path.getsize(p) for p in size0}
                peer_inspect = unconfined([f"inspect:{peer['pid']}", f"proc:{peer['pid']}"]) if peer else None
                if peerp.poll() is None:
                    peerp.kill()
                jl(path, dict(kind="run", recipe=rc, rep=rep, warm=RECIPES[rc][1], outcome=outcome(res), checks=checks_only(res), victims_dead=killed, victim_pids=[v1.pid, v2.pid],
                              size_changed={os.path.basename(os.path.dirname(k)) + "/" + os.path.basename(k): size1[k] - size0[k] for k in size0},
                              peer=peer, peer_from_outside=peer_inspect))
                ck = checks_only(res)
                print(f"rep {rep} {rc:4s} {outcome(res)} checks={len(ck)} pass={sum(1 for x in ck if x.get('ok'))}", flush=True)
                jl(path, broker_test(rc))
        warmed_runs(path)
        clean_probe_files()
    finally:
        stop.set()
        try:
            win32file.CloseHandle(win32file.CreateFile(rf"\\.\pipe\{PIPE}", win32con.GENERIC_READ, 0, None, win32con.OPEN_EXISTING, 0, None))
        except pywintypes.error:
            pass
        if daemon_proc:
            daemon_proc.kill()
        try:
            tight_proc.kill()
        except Exception:
            pass
        clip_set(saved=clip_saved)
        print("clipboard restored", flush=True)
        notepad_restore()
        if os.path.exists(SAMPLE):
            os.remove(SAMPLE)
        for rc in RECIPES:
            subprocess.run(["reg", "delete", rf"HKCU\Software\wrt-test-{rc}", "/f"], capture_output=True, creationflags=NO_WINDOW)


if __name__ == "__main__":
    {"machine": machine, "setup": setup, "startup": startup, "matrix": matrix}[sys.argv[1]]()
