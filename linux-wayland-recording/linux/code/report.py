#!/usr/bin/python3
"""Join events to actions by time. Usage: report.py DIR APP [ACTION]"""
import json, sys, collections
D, APP = sys.argv[1], sys.argv[2]; ONLY = sys.argv[3] if len(sys.argv) > 3 else None
ev = [json.loads(l) for l in open(f"{D}/{APP}.events.jsonl")]; ev = [e for e in ev if "t" in e]
for l in open(f"{D}/{APP}.actions.jsonl"):
    a = json.loads(l)
    if "action" not in a or (ONLY and a["action"] != ONLY): continue
    w = [e for e in ev if a["t0"] <= e["t"] <= a["t1"] + 1.0 and "role" in e]
    c = collections.Counter((e["type"].replace("object:", ""), e["role"], e.get("d1")) for e in w)
    print(f"== {a['action']} rep{a['rep']} err={a['err']} n={len(w)}")
    for k, v in c.most_common(14): print("  ", v, k)
    tx = [e for e in w if "text-changed:insert" in e["type"]]
    if tx: print("   inserted:", "".join(str(e.get("text", "")) for e in tx)[:60])
