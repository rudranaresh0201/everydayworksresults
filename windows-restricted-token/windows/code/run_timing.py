"""Task 5: time an inheritable grant on a test tree, never on real folders. Real folders are only counted.

  python run_timing.py count     read-only: file and folder counts, DACL shape sample of the real app-data folders
  python run_timing.py tree      build trees and time grant/remove
"""
import json
import os
import random
import statistics
import subprocess
import sys
import time

import win32security

from wrtlib import *

TREE = ROOT + r"\tree"
# icacls refuses SIDs it cannot map, so all three methods use LOCAL SERVICE. It is on no test file by default.
SID = "S-1-5-19"
DEFAULT_SIZES = (10_000, 30_000, 100_000)
PER_DIR = 500


def build(n):
    root = f"{TREE}-{n}"
    if os.path.exists(root):
        return root
    t0 = time.perf_counter()
    made = 0
    d = 0
    while made < n:
        # two levels deep: about 22 folders under each of the top folders
        sub = os.path.join(root, f"a{d // 22:03d}", f"b{d:05d}")
        os.makedirs(sub)
        for i in range(min(PER_DIR, n - made)):
            with open(os.path.join(sub, f"f{i:04d}.dat"), "wb") as f:
                f.write(b"x")
        made += PER_DIR
        d += 1
    print(f"built {n} files in {time.perf_counter() - t0:.1f} s, {d} folders", flush=True)
    return root


def timed(args):
    t0 = time.perf_counter()
    r = subprocess.run(["icacls", *args], capture_output=True, text=True, creationflags=NO_WINDOW)
    ms = (time.perf_counter() - t0) * 1000
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    return ms, r.returncode, tail


def check_applied(root):
    """A deep file really carries (or no longer carries) the inherited entry."""
    deep = None
    for dp, _, fn in os.walk(root):
        if fn:
            deep = os.path.join(dp, fn[-1])
    sd = win32security.GetFileSecurity(deep, win32security.DACL_SECURITY_INFORMATION)
    d = sd.GetSecurityDescriptorDacl()
    return any(win32security.ConvertSidToStringSid(d.GetAce(i)[-1]) == SID for i in range(d.GetAceCount()))


def api_grant(root, add):
    """The call a daemon would make: SetNamedSecurityInfo walks the tree itself."""
    t0 = time.perf_counter()
    sd = win32security.GetNamedSecurityInfo(root, win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION)
    dacl = sd.GetSecurityDescriptorDacl()
    sid = win32security.ConvertStringSidToSid(SID)
    new = win32security.ACL()
    for i in range(dacl.GetAceCount()):
        a = dacl.GetAce(i)
        if a[-1] == sid:
            continue
        new.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS, a[0][1], a[1], a[-1])
    if add:
        new.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS, 3, 0x1200A9, sid)  # OI|CI, read + execute
    win32security.SetNamedSecurityInfo(root, win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION, None, None, new, None)
    return (time.perf_counter() - t0) * 1000


def tree(reps=5):
    out = os.path.join(OUT, "timing.jsonl")
    for n in DEFAULT_SIZES:
        root = build(n)
        for rep in range(reps):
            ms, code, tail = timed([root, "/grant", f"*{SID}:(OI)(CI)R", "/T", "/C", "/Q"])
            on = check_applied(root)
            # without /T: the same grant on the top folder only, letting Windows propagate
            jl(out, dict(kind="icacls-T", op="grant", files=n, rep=rep, ms=round(ms), code=code, deep_file_has_it=on))
            ms2, code2, _ = timed([root, "/remove", f"*{SID}", "/T", "/C", "/Q"])
            off = check_applied(root)
            jl(out, dict(kind="icacls-T", op="remove", files=n, rep=rep, ms=round(ms2), code=code2, deep_file_has_it=off))
            print(f"{n} /T rep {rep}: grant {ms:.0f} ms (deep {on}), remove {ms2:.0f} ms (deep {off})", flush=True)
            ms, code, tail = timed([root, "/grant", f"*{SID}:(OI)(CI)R", "/Q"])
            on = check_applied(root)
            jl(out, dict(kind="icacls-top", op="grant", files=n, rep=rep, ms=round(ms), code=code, deep_file_has_it=on))
            ms2, code2, _ = timed([root, "/remove", f"*{SID}", "/Q"])
            off = check_applied(root)
            jl(out, dict(kind="icacls-top", op="remove", files=n, rep=rep, ms=round(ms2), code=code2, deep_file_has_it=off))
            print(f"{n} top rep {rep}: grant {ms:.0f} ms (deep {on}), remove {ms2:.0f} ms (deep {off})", flush=True)
            ms = api_grant(root, True)
            on = check_applied(root)
            jl(out, dict(kind="SetNamedSecurityInfo", op="grant", files=n, rep=rep, ms=round(ms), deep_file_has_it=on))
            ms2 = api_grant(root, False)
            off = check_applied(root)
            jl(out, dict(kind="SetNamedSecurityInfo", op="remove", files=n, rep=rep, ms=round(ms2), deep_file_has_it=off))
            print(f"{n} api rep {rep}: grant {ms:.0f} ms (deep {on}), remove {ms2:.0f} ms (deep {off})", flush=True)


def count():
    """Read-only. Counts, and a sample of how many entries would block or refuse an inherited grant."""
    out = os.path.join(OUT, "timing.jsonl")
    me = win32security.ConvertSidToStringSid(win32security.LookupAccountName(None, os.environ["USERNAME"])[0])
    random.seed(20261102)
    for name, root in (("%LOCALAPPDATA%", LA), ("%APPDATA%", RA)):
        t0 = time.perf_counter()
        files, dirs, links, errors = 0, 0, 0, 0
        all_dirs = []
        for dp, dn, fn in os.walk(root, onerror=lambda e: None):
            keep = []
            for d in dn:
                full = os.path.join(dp, d)
                if os.path.islink(full) or (os.path.isdir(full) and os.stat(full, follow_symlinks=False).st_file_attributes & 0x400):
                    links += 1
                else:
                    keep.append(d)
                    all_dirs.append(full)
            dn[:] = keep
            files += len(fn)
            dirs += len(keep)
        secs = time.perf_counter() - t0
        sample = random.sample(all_dirs, min(4000, len(all_dirs)))
        prot, not_owner, unreadable, no_write_dac = 0, 0, 0, 0
        for d in sample:
            try:
                sd = win32security.GetFileSecurity(d, win32security.DACL_SECURITY_INFORMATION | win32security.OWNER_SECURITY_INFORMATION)
                ctrl, _ = sd.GetSecurityDescriptorControl()
                prot += bool(ctrl & win32security.SE_DACL_PROTECTED)
                not_owner += win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner()) != me
            except Exception:
                unreadable += 1
        rec = dict(kind="real-count", folder=name, files=files, folders=dirs, reparse_points_skipped=links, walk_seconds=round(secs, 1),
                   sample_folders=len(sample), protected_dacl=prot, owner_not_user=not_owner, unreadable=unreadable)
        jl(out, rec)
        print(rec, flush=True)


if __name__ == "__main__":
    {"count": count, "tree": tree}[sys.argv[1]]()
