"""X2/X3 TLS setup gave different results between runs: count how often it fails, next to recipes that pass."""
import collections
import os

from wrtlib import *
import run_apps as A

path = KIT + r"\tls_check.py"
with open(path, "w") as f:
    f.write(A.TLS_PY)
out = os.path.join(OUT, "tls-repeat.jsonl")
for rc in ("R0", "L", "X2", "X3", "X4D", "XA"):
    c = collections.Counter()
    for rep in range(15):
        res = run(rc, [A.LO_PY, "-I", path], warm=False, timeout=40)
        py = [r for r in res if "hosts" in r]
        if not py:
            key = "no output " + str(outcome(res).get("exit_code"))
        elif "ctx_error" in py[0]:
            key = "context error: " + py[0]["ctx_error"][:60]
        else:
            ms = py[0]["hosts"].get("www.microsoft.com", {})
            key = f"ctx_certs={py[0].get('ctx_certs')} verified={ms.get('verified')} status={ms.get('status_line')} error={ms.get('error', '')[:40]}"
        c[key] += 1
        jl(out, dict(recipe=rc, rep=rep, result=key))
    print(rc, dict(c), flush=True)
os.remove(path)
