"""Same checks before and after the program drops the warm-up. Ordinary apps never drop it."""
import os

from wrtlib import *

out = os.path.join(OUT, "warm-no-revert.jsonl")
doc = DOCS + r"\doc.txt"
checks = [PROBE, "thread", f"read:{doc}", f"write:{doc}", "revert", "thread", f"read:{doc}", f"write:{doc}"]
for rc in ("R1", "R2", "R3", "R4"):
    for rep in range(3):
        res = run(rc, checks, warm=True, timeout=20)
        rows = [{k: c.get(k) for k in ("check", "ok", "err", "level", "impersonating")} for c in checks_only(res)]
        jl(out, dict(recipe=rc, rep=rep, outcome=outcome(res), rows=rows))
    print(rc, outcome(res).get("exit_code"), [(c["check"], "ok" if c["ok"] else c["err"]) for c in rows], flush=True)
    print("   raw thread line:", [c for c in checks_only(res) if c.get("check") == "thread"][:1], flush=True)
