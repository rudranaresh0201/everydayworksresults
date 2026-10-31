#!/usr/bin/python3
"""Per app x action: which of the spec's subscribed events arrived, in how many of the reps. Window = action start to end + 1.0 s.
Usage: analyze.py DIR [APP...]. Output is a summary only: names and text are not printed unless they are our own test words."""
import collections, json, sys
D = sys.argv[1]; APPS = sys.argv[2:] or ["editor", "writer", "firefox", "chrome", "vscode"]
ACTS = ["toolbar", "plainbtn", "type", "menu", "right", "select", "check", "scroll", "save"]
KEEP = ("state-changed:pressed", "state-changed:armed", "state-changed:checked", "state-changed:selected", "state-changed:showing", "state-changed:expanded", "state-changed:focused",
        "text-changed:insert", "text-changed:delete", "text-selection-changed", "selection-changed", "value-changed", "property-change:accessible-value", "children-changed:add",
        "window:activate", "window:deactivate", "window:create", "document:load-complete", "bounds-changed")
out = {}
for app in APPS:
    ev = [json.loads(l) for l in open(f"{D}/{app}.events.jsonl")]; ev = [e for e in ev if "t" in e and "role" in e]
    acts = [json.loads(l) for l in open(f"{D}/{app}.actions.jsonl")]; acts = [a for a in acts if "action" in a]
    print(f"\n#### {app}: {len(ev)} events")
    for act in ACTS:
        reps = [a for a in acts if a["action"] == act]
        if not reps: continue
        c, tot = collections.Counter(), []
        for a in reps:
            w = [e for e in ev if a["t0"] <= e["t"] <= a["t1"] + 1.0]; tot.append(len(w)); seen = collections.Counter()
            for e in w:
                t = e["type"].replace("object:", "")
                if not any(t.startswith(k) for k in KEEP): continue
                if t.startswith("state-changed:focused") and e["d1"] == 0: continue
                if t.startswith("bounds-changed") and e["role"] != "frame": continue
                if t.startswith("children-changed:add") and e["role"] not in ("menu", "popup menu", "frame", "application", "window", "menu bar", "tool bar", "panel") : continue
                key = f"{t}/{e['role']}" + (f"={e['d1']}" if "state-changed" in t and "focused" not in t else "")
                seen[key] += 1
            for k, v in seen.items(): c[k] += 1; out.setdefault((app, act, k), []).append(v)
        ks = [(k, n, sum(out[(app, act, k)])) for k, n in c.most_common()]
        print(f"== {act} reps={len(reps)} events/rep={tot} errs={sum(1 for a in reps if a['err'])}")
        print("   " + "; ".join(f"{k} [{n}/{len(reps)} reps, {tot_} total]" for k, n, tot_ in sorted(ks, key=lambda x: (-x[1], x[0]))[:26]))
        if act == "type":
            txt = ["".join(str(e.get("text", "")) for e in ev if a["t0"] <= e["t"] <= a["t1"] + 1.0 and "text-changed:insert" in e["type"] and e["role"] in ("text", "entry", "paragraph", "section", "document text", "terminal")) for a in reps]
            print("   inserted:", [t[:50] for t in txt])
