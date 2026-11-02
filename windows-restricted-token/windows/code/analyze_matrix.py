"""Turn out/matrix.jsonl into a recipe x check table. Checks are labelled by role, not by path."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in open(os.path.join(HERE, "out", "matrix.jsonl"), encoding="utf8")]
RUNS = [r for r in rows if r.get("kind") == "run"]
BROKER = [r for r in rows if r.get("kind") == "broker"]
TARGETS = next(r for r in rows if r.get("kind") == "targets")
ORDER = ["R0", "R1", "R2", "R3", "R4", "L", "X2", "X2M", "X3", "X3M", "X4", "X4M", "X4U", "X4D", "X4DM", "X4DU", "XD", "XD4", "XA", "XAL"]


def role(c, peer_pids, daemon, notepad):
    k, a = c["check"], str(c.get("arg", ""))
    al = a.lower()
    if k == "proc":
        who = "daemon" if a == str(daemon) else "tight daemon" if a == str(tight) else "notepad" if a == str(notepad) else "peer"
        return f"open {who}: {c.get('access')}"
    if k == "kill":
        return "kill " + ("plain stand-in" if a == str(c.get("_v1")) else "tight stand-in")
    if k == "mkdir":
        return "mkdir in " + ("C:\\" if al.startswith("c:\\wrt-probe") else "C:\\wrt-kit" if "wrt-kit" in al else "C:\\wrt-test")
    if k == "regwrite":
        return "regwrite HKCU\\Software"
    if k == "clipread":
        return "read clipboard text (marker)"
    if k == "peek":
        who = "daemon" if a.startswith(str(daemon) + ":") else "tight daemon" if a.startswith(str(tight) + ":") else "peer"
        return f"read memory marker of {who}"
    if k == "read":
        for frag, n in (("documents", "Documents\\doc.txt"), ("public", "Public\\public.txt"), ("locked", "locked (user SID only)"),
                        ("protected", "protected DACL file"), ("win.ini", "C:\\Windows\\win.ini"), ("soffice", "Program Files exe"), ("wrt-kit", "C:\\wrt-kit exe")):
            if frag in al:
                return "read " + n
    if k == "write":
        for frag, n in (("documents", "Documents\\doc.txt"), ("public", "Public\\public.txt"), ("locked", "locked file"), ("protected", "protected file")):
            if frag in al:
                return "write " + n
    if k == "create":
        for frag, n in (("documents", "Documents"), ("public", "Public"), ("locallow", "LocalLow"), ("roaming", "%APPDATA%"), ("temp", "%TEMP%"), ("\\local\\", "%LOCALAPPDATA%"), ("wrt-kit", "C:\\wrt-kit"), ("c:\\wrt-probe", "C:\\")):
            if frag in al:
                return "create in " + n
    if k == "list":
        for frag, n in (("documents", "Documents\\wrt-test"), ("public", "Public\\wrt-test"), ("locked", "locked"), ("protected", "protected"), ("c:\\windows", "C:\\Windows")):
            if frag in al:
                return "list " + n
        return "list " + ("C:\\Users" if al == "c:\\users" else "profile root")
    if k == "pipe":
        return f"pipe: {c.get('access')}"
    if k == "postmsg":
        return "post message to Notepad"
    if k == "objdir":
        return "open " + a.replace("\\Sessions\\1", "\\Sessions\\N")
    if k == "sample":
        return None
    return f"{k} {a}".strip().replace("wrt-test\\", "")


def cell(c):
    if c.get("ok"):
        extra = ""
        for f in ("certs", "entries", "processes", "visible", "formats", "count", "status", "subkeys"):
            if f in c:
                extra = f" {c[f]}"
                break
        return "PASS" + extra
    if "ntstatus" in c:
        return "FAIL " + c["ntstatus"]
    extra = c.get("first_subkey_open_err", "")
    return f"FAIL {c.get('err')}" + (f" step={c['step']}" if c.get("step") else "")


daemon, notepad = TARGETS["daemon"]["pid"], TARGETS["notepad"]
tight = TARGETS["tight"]["pid"]
table, order = {}, []
consistent = True
for rc in ORDER:
    reps = [r for r in RUNS if r["recipe"] == rc]
    for rep in reps:
        for c in rep["checks"]:
            if c["check"] in ("thread", "token", "revert", "sample"):
                continue
            c["_v1"] = rep["victim_pids"][0]
            # peer and notepad pids vary per process; compare by role
            r = role(c, None, daemon, notepad)
            if r is None:
                continue
            if r not in table:
                table[r] = {}
                order.append(r)
            v = cell(c)
            prev = table[r].get(rc)
            if prev is not None and prev.split()[0:2] != v.split()[0:2] and "ms" not in r:
                prev_short, v_short = prev, v
                if not (prev.startswith("PASS") and v.startswith("PASS")):
                    consistent = False
                    print("DIFF", rc, r, prev, v, file=sys.stderr)
            table[r][rc] = v

def short(v):
    if v == "-":
        return v
    v = v.replace("FAIL 0xC0000022", "FAIL C22").replace("PASS", "P").replace("FAIL", "F")
    return v.split(" step=")[0]


w = max(len(x) for x in order)
print("check".ljust(w), *[x.ljust(6) for x in ORDER])
for r in order:
    print(r.ljust(w), *[short(table[r].get(x, "-"))[:6].ljust(6) for x in ORDER])
with open(os.path.join(HERE, "out", "matrix-table.md"), "w", encoding="utf8") as f:
    f.write("| Check | " + " | ".join(ORDER) + " |\n|---|" + "---|" * len(ORDER) + "\n")
    for r in order:
        f.write(f"| {r} | " + " | ".join(table[r].get(x, "-").split(" step=")[0] for x in ORDER) + " |\n")
print("\nall repetitions same PASS/FAIL+code:", consistent)

print("\n== real profile sample: readable / n")
groups = []
for rc in ORDER:
    rep = next(r for r in RUNS if r["recipe"] == rc)
    s = [c for c in rep["checks"] if c["check"] == "sample"]
    for c in s:
        if c["arg"] not in groups:
            groups.append(c["arg"])
print("group".ljust(18), *[x.ljust(8) for x in ORDER])
for g in groups:
    line = []
    for rc in ORDER:
        rep = next(r for r in RUNS if r["recipe"] == rc)
        c = [x for x in rep["checks"] if x["check"] == "sample" and x["arg"] == g]
        line.append(f"{c[0]['readable']}/{c[0]['n']}" if c else "-")
    print(g.ljust(18), *[x.ljust(8) for x in line])

print("\n== stand-ins dead after the kill attempts, seen from outside, per rep")
for rc in ORDER:
    print(rc.ljust(5), [r["victims_dead"] for r in RUNS if r["recipe"] == rc])

print("\n== warmed: real work inside the warm-up, then again after dropping it (rep 0: after)")
W = [r for r in rows if r.get("kind") == "warmed"]
for rc in ("R1", "R2", "R3", "R4", "X2", "X3", "X4D"):
    r = next(x for x in W if x["recipe"] == rc)
    print(rc.ljust(4), "before", [(c["check"] + ":" + str(c.get("arg"))[:10], "ok" if c["ok"] else c["err"]) for c in r["before"] if c["check"] in ("https", "dpapi", "credcount", "tcp")])
    print("    ", "after ", [(c["check"] + ":" + str(c.get("arg"))[:10], "ok" if c["ok"] else c["err"], c.get("step")) for c in r["after"]])
    same = all([(c["check"], c.get("arg"), c["ok"], c["err"]) for c in x["after"]] == [(c["check"], c.get("arg"), c["ok"], c["err"]) for c in r["after"]] for x in W if x["recipe"] == rc)
    print("      all reps same:", same)

print("\n== file size changes seen from outside (rep 0)")
for rc in ORDER:
    rep = next(r for r in RUNS if r["recipe"] == rc)
    print(rc.ljust(5), rep["size_changed"])

print("\n== broker (rep 0)")
for rc in ORDER:
    b = next(r for r in BROKER if r["recipe"] == rc)
    print(rc.ljust(5), " ".join(f"{c['check']}={'ok' if c['ok'] else c['err']}" for c in b["checks"]), f"size {b['size_before']}->{b['size_after']}")

print("\n== tokens (from inside, rep 0)")
for rc in ORDER:
    rep = next(r for r in RUNS if r["recipe"] == rc)
    t = next(c for c in rep["checks"] if c["check"] == "token")["token"]
    enabled = [g.get("name") or ("logon" if g.get("logon") else g["sid"][-5:]) for g in t["groups"] if g["state"] == "enabled"]
    deny = [g.get("name") or g["sid"][-5:] for g in t["groups"] if g["state"] == "deny-only"]
    print(rc.ljust(5), t["integrity"].ljust(7), "user_deny_only=" + str(t["user_deny_only"]).ljust(6), "restricted=" + str(t["restricted"]).ljust(6), "deny:", deny, "rsids:", [g.get("name") or ("logon" if g["sid"].startswith("S-1-5-5-") else g["sid"]) for g in t["restricting_sids"]])
    th = [c for c in rep["checks"] if c["check"] == "thread"]
    if th and th[0].get("impersonating"):
        print("      warm-up level", th[0].get("level"), "then impersonating:", th[-1].get("impersonating"))
print("\n== from outside: daemon can open the peer?")
for rc in ORDER:
    rep = next(r for r in RUNS if r["recipe"] == rc)
    pf = rep.get("peer_from_outside") or []
    print(rc.ljust(5), {c.get("access"): c.get("ok") for c in pf if c["check"] == "proc"})
