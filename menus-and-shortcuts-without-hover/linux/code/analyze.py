#!/usr/bin/python3
"""Turn /var/tmp/msh-run/out/trials.jsonl into data/ tables.
The file is appended run after run; for each (app, target) the LAST block of trials is used, and the
warm-up trial (trial 0) is dropped. Shared targets (returntab, modal-sameconn, dialog-default) belong
to the app whose own targets came just before them in the run.
  analyze.py OUTDIR"""
import json, statistics, sys, collections
rows = [json.loads(l) for l in open("/var/tmp/msh-run/out/trials.jsonl")]
OUT = sys.argv[1]
APP_OF = lambda t: t.split("-")[0] if t.split("-")[0] in ("gtk3", "qt", "lo", "editor", "naut", "code", "chrome", "settings") else None

blocks, cur_app, prev = [], None, None
for r in rows:
    a = APP_OF(r["target"]) or cur_app
    cur_app = a
    key = (a, r["target"])
    if key != prev: blocks.append((key, [])); prev = key
    blocks[-1][1].append(r)
last = {}
for key, b in blocks: last[key] = b        # later blocks replace earlier ones

def pct(xs, p):
    xs = sorted(xs)
    if not xs: return None
    k = (len(xs) - 1) * p; f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)
def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs: return "-"
    return f"{statistics.median(xs):.0f} ({pct(xs, .1):.0f}–{pct(xs, .9):.0f}) n={len(xs)}"

def open_ms(r):
    # time for the item to appear after the level above was opened (menu bar routes: the 2nd step's found_ms)
    if "steps" in r and len(r["steps"]) > 1: return r["steps"][1].get("found_ms")
    return r.get("open_ms") or (r.get("route2") or {}).get("item_showing_ms")
def result_ms(r):
    if "steps" in r and r["steps"]: return r["steps"][-1].get("result_ms")
    return r.get("result_ms") or (r.get("route1") or {}).get("result_ms") or (r.get("route2") or {}).get("result_ms")

lines = ["| App | Target | Result (of n) | Opened | Pointer moved | Item in tree before opening | Item appears after opening, ms median (p10–p90) | Effect seen after choosing, ms median (p10–p90) | Method |",
         "|---|---|---|---|---|---|---|---|---|"]
summary = {}
for (a, t), b in last.items():
    m = [r for r in b if not r.get("warmup")]
    n = len(m); ok = sum(bool(r.get("result")) for r in m)
    op = sum(bool(r.get("opened")) for r in m); pm = sum(bool(r.get("pointer_moved")) for r in m)
    pb = collections.Counter(json.dumps(r.get("present_before"), sort_keys=True) if isinstance(r.get("present_before"), dict) else str(r.get("present_before")) for r in m)
    meth = collections.Counter(r.get("method", "") for r in m).most_common(1)[0][0] if m else ""
    lines.append(f"| {a} | {t} | {ok}/{n} | {op}/{n} | {pm}/{n} | {', '.join(f'{k}×{v}' for k, v in pb.items())[:80]} | "
                 f"{stats([open_ms(r) for r in m])} | {stats([result_ms(r) for r in m])} | {meth[:70]} |")
    summary[f"{a}/{t}"] = {"n": n, "result": ok, "opened": op, "pointer_moved": pm}
    if t == "modal-sameconn":
        d1 = [r["during"][0]["ms"] for r in m if r.get("during")]; d2 = [x["ms"] for r in m for x in r.get("during", [])[1:]]
        dok = sum(x["ok"] for r in m for x in r.get("during", [])); dn = sum(len(r.get("during", [])) for r in m)
        aok = sum(x["ok"] for r in m for x in r.get("after", [])); an = sum(len(r.get("after", [])) for r in m)
        summary[f"{a}/{t}"].update({"first_read_ms": stats(d1), "later_reads_ms": stats(d2), "reads_ok_during": f"{dok}/{dn}",
                                    "reads_ok_after_close": f"{aok}/{an}", "other_process_saw_app": sum(bool(r.get('other_process_sees_app')) for r in m)})
    if t.endswith("saveas") and a == "qt":
        summary[f"{a}/{t}"]["press_call_ms"] = stats([(r["steps"][-1].get("press") or {}).get("ms") for r in m])
        summary[f"{a}/{t}"]["menu_left_open"] = sum(bool(r.get("menu_left_open")) for r in m)
    if t.endswith("recent") or t.endswith("saveas") or t in ("lo-format-cells", "lo-insert-cells"):
        summary[f"{a}/{t}"]["menu_left_open"] = sum(bool(r.get("menu_left_open")) for r in m)
    if t in ("gtk3-combo", "qt-combo", "chrome-select", "settings-dropdown"):
        summary[f"{a}/{t}"]["route1_selection_ok"] = sum(bool((r.get("route1") or {}).get("result")) for r in m)
        summary[f"{a}/{t}"]["route1_ret"] = dict(collections.Counter(str((r.get("route1") or {}).get("ret")) for r in m))
        summary[f"{a}/{t}"]["route2_ok"] = sum(bool((r.get("route2") or {}).get("result")) for r in m)
        summary[f"{a}/{t}"]["popup_left_open"] = sum(bool(r.get("popup_left_open")) for r in m)
open(f"{OUT}/target-table.md", "w").write("\n".join(lines) + "\n")
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1, ensure_ascii=False)
print("\n".join(lines)); print(json.dumps(summary, indent=1, ensure_ascii=False))
