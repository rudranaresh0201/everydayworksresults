"""capture.jsonl as a table: app x method, one row per context."""
import json
import os
import sys

rows = [json.loads(x) for x in open(sys.argv[1], encoding="utf8")]
apps, methods = [], ["wgc", "printfull", "print", "windc", "clientdc", "wmprint", "deskdc"]
for r in rows:
    if r.get("app") and r["app"] not in apps:
        apps.append(r["app"])
for a in apps:
    print("==", a)
    for ctx in ("thread", "proc", "default"):
        cells = []
        for m in methods:
            rs = [r for r in rows if r.get("app") == a and r.get("ctx") == ctx and r.get("method") == m]
            if not rs:
                continue
            ok = sum(1 for r in rs if r.get("ok"))
            first = rs[0]
            v = first.get("verdict")
            cells.append(f"{m}:{ok}/{len(rs)} {v or ''} s={first.get('sigma')} m={first.get('magenta')} {(first.get('err') or '')[:26]}")
        print(f"  {ctx}:")
        for c in cells:
            print("     ", c)
    for r in rows:
        if r.get("app") == a and r.get("kind") in ("dxgidup", "dwmthumb", "live", "not-on-hidden"):
            print("   ", r.get("ctx"), r.get("kind"), json.dumps(r.get("res") or {k: r.get(k) for k in ("distinct", "of", "where")})[:190])
    for r in rows:
        if r.get("app") == a and r.get("kind") == "info" and r["ctx"] == "thread":
            print("    info", json.dumps(r["info"])[:200])
