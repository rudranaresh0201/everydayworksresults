"""Task 4 + Task 6 analysis: one script for every OS's output.

    python analyze.py <data_dir> <out.md>

Reads every <label>.jsonl (one record per snapshot) and <label>.json (the last
snapshot's tree) in <data_dir>. A label is "<config>-<app>", e.g.
"A-lx-x11-sheet" (config A-lx-x11, app sheet) or "A-win-cache-sheet".

Writes <out.md> with: size and speed (Q1, Q2), Linux vs Windows on the same app
(Q3), depth of clickable nodes and the depth-8 cap (Q4), the spec's pruning
rules (Q5), JSON and gzip size (Q6), batching (Q7).

Definitions, fixed before analysing (do not tune them to the data):
- clickable ("press-like"): the node has an action whose lower-cased name is in
  PRESS_LIKE. This follows the brief ("AXPress, Invoke, click"). Toggle counts.
  GTK4's clipboard.* / menu.popup / link.* actions on labels do not.
- buttons without a press-like action are counted separately (GTK4 menu buttons
  and sidebar rows expose no action at all, yet the user clicks them).
- off-screen (pruning rule 3): the node's box has no area inside the window.
  Bounds are window-relative on every OS. "strict" counts only boxes outside the
  window; "lenient" also counts zero-size boxes.
- statistics: walk times exclude the warm-up (snapshot 0). Median, min, max, and
  p10/p90 by linear interpolation between closest ranks (statistics.quantiles,
  method="inclusive").
"""

import gzip
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

PRESS_LIKE = {"click", "press", "push", "activate", "invoke", "toggle", "axpress"}
BUTTONISH = {"button", "toggle_button", "check_box", "radio_button", "menu_item", "tab", "list_item", "link"}
APPS = ["calc", "editor", "files", "settings", "sheet"]
SPEC_FIELDS = ["idx", "parent_idx", "depth", "role", "name", "automation_id", "value", "states", "actions", "bounds", "child_count"]
CAP_DEPTH, CAP_NODES = 8, 10_000

# The spec's table (replay-engine.md, "Performance and pruning"):
# (nodes lo, hi), snapshot ms, JSON size, gzip size.
SPEC_ROWS = [
    ((50, 200), "5–20", "15–60 KB", "3–10 KB"),
    ((500, 2000), "30–80", "150–600 KB", "25–100 KB"),
    ((5000, 15000), "100–300", "1.5–5 MB", "250–800 KB"),
    ((20000, 10**9), "300–500", "5+ MB", "800 KB+"),
]


def load(data_dir: Path):
    runs = {}
    for jl in sorted(data_dir.glob("*.jsonl")):
        label = jl.stem
        config, _, app = label.rpartition("-")
        if app not in APPS:
            continue
        records = [json.loads(line) for line in jl.read_text().splitlines() if line.strip()]
        tree_file = jl.with_suffix(".json")
        tree = json.loads(tree_file.read_text()) if tree_file.exists() else None
        runs[(config, app)] = {"records": records, "tree": tree}
    return runs


def q(values, p):
    if len(values) < 2:
        return values[0] if values else float("nan")
    return statistics.quantiles(values, n=10, method="inclusive")[{10: 0, 90: 8}[p]]


def speed_row(records):
    measured = [r for r in records if not r["warmup"]]
    w = sorted(r["walk_ms"] for r in measured)
    last = measured[-1] if measured else records[-1]
    return {
        "n": len(w),
        "nodes": sorted({r["node_count"] for r in measured}),
        "depth": last["max_depth"],
        "median": statistics.median(w) if w else float("nan"),
        "p10": q(w, 10),
        "p90": q(w, 90),
        "min": w[0] if w else float("nan"),
        "max": w[-1] if w else float("nan"),
        "warmup": records[0]["walk_ms"] if records and records[0]["warmup"] else float("nan"),
        "calls": last["calls"],
        "failed": sum(r["failed_calls"] for r in measured),
        "json_ms": statistics.median(r["json_ms"] for r in measured) if measured else float("nan"),
        "ac": all(r.get("on_ac_power") is not False for r in records),
        "skipped": last.get("nodes_with_skipped_children", []),
        "window": last["window"],
    }


def is_press_like(node):
    return any(a.lower() in PRESS_LIKE for a in node.get("actions", []))


def window_size(nodes):
    b = nodes[0].get("bounds") or {}
    return b.get("w", 0), b.get("h", 0)


def offscreen(node, W, H, lenient):
    b = node.get("bounds")
    if not b:
        return False  # no box reported: cannot say it is off-screen
    if b["w"] <= 0 or b["h"] <= 0:
        return lenient
    return b["x"] + b["w"] <= 0 or b["y"] + b["h"] <= 0 or b["x"] >= W or b["y"] >= H


def prune(nodes, lenient):
    """The spec's four rules. Returns {rule: set(idx removed by that rule)}."""
    by_idx = {n["idx"]: n for n in nodes}
    children = defaultdict(list)
    for n in nodes:
        if n["parent_idx"] is not None:
            children[n["parent_idx"]].append(n["idx"])
    W, H = window_size(nodes)

    sep = {n["idx"] for n in nodes if n.get("role_norm") == "separator"}
    static_in_label = {
        n["idx"] for n in nodes
        if n.get("role_norm") == "label" and n["parent_idx"] is not None and by_idx[n["parent_idx"]].get("role_norm") == "label"
    }
    deco = {n["idx"] for n in nodes if n.get("role_norm") == "image" and not n.get("name") and not n.get("actions")}

    # Rule 3: a node goes only if it AND every descendant is off-screen (whole invisible subtrees).
    all_off = {}
    for n in sorted(nodes, key=lambda n: -n["depth"]):  # children before parents
        all_off[n["idx"]] = offscreen(n, W, H, lenient) and all(all_off[c] for c in children[n["idx"]])
    invisible = {i for i, off in all_off.items() if off and i != 0}

    return {"separator": sep, "static text in label": static_in_label, "invisible subtree": invisible, "decorative image": deco}


def size_of(nodes, spec_only):
    if spec_only:
        nodes = [{k: n.get(k) for k in SPEC_FIELDS} for n in nodes]
    raw = json.dumps(nodes, separators=(",", ":")).encode()
    return len(raw), len(gzip.compress(raw, compresslevel=6))


def spec_row(nodes):
    """The spec row whose node range holds `nodes`, else the nearest one (marked ~)."""
    def distance(row):
        lo, hi = row[0]
        return 0 if lo <= nodes <= hi else min(abs(nodes - lo), abs(nodes - hi)) / max(nodes, 1)
    best = min(SPEC_ROWS, key=distance)
    return best, ("" if distance(best) == 0 else "~")


def spec_time_for(nodes):
    row, mark = spec_row(nodes)
    return f"{mark}{row[1]}"


def fmt(x, d=1):
    return "—" if x != x else f"{x:,.{d}f}"


def main():
    data_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
    runs = load(data_dir)
    configs = sorted({c for c, _ in runs})
    L = [f"# Analysis: accessibility-tree-first-look", "",
         f"Generated by `code/analyze.py` from `{data_dir.name}/`. Definitions are in the script's docstring.", "",
         "Configs: " + ", ".join(f"`{c}`" for c in configs), ""]

    # --- Q1/Q2 size and speed --------------------------------------------------
    L += ["## Size and speed (Q1, Q2)", "",
          "Walk = reading the whole window, one property per call (or batched, where the config says so). Excludes the warm-up. ms. "
          "Spec time: the spec's row for that node count; ~ = nearest row (count falls between rows).", "",
          "| Config | App | n | Nodes | Max depth | Median | p10 | p90 | Min | Max | Warm-up | Calls | ms / node | Failed calls | Spec time for this size |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    rows = {}
    for (config, app), run in sorted(runs.items(), key=lambda kv: (kv[0][0], APPS.index(kv[0][1]))):
        r = rows[(config, app)] = speed_row(run["records"])
        nodes = r["nodes"][-1] if r["nodes"] else 0
        L.append(f"| {config} | {app} | {r['n']} | {'/'.join(f'{x:,}' for x in r['nodes'])} | {r['depth']} | {fmt(r['median'])} | {fmt(r['p10'])} | {fmt(r['p90'])} | "
                 f"{fmt(r['min'])} | {fmt(r['max'])} | {fmt(r['warmup'])} | {r['calls']:,} | {fmt(r['median'] / max(nodes, 1), 2)} | {r['failed']} | {spec_time_for(nodes)} |")
    notes = [f"- `{c}-{a}`: power not AC on some snapshot" for (c, a), r in rows.items() if not r["ac"]]
    notes += [f"- `{c}-{a}`: children not walked under {r['skipped']} (node idx, role, reported child count)" for (c, a), r in rows.items() if r["skipped"]]
    if notes:
        L += [""] + notes
    L.append("")

    # --- Q3 Linux vs Windows ------------------------------------------------------
    lin = [c for c in configs if c.startswith("A-lx")]
    win = [c for c in configs if c.startswith("A-win") and c.count("-") == 1]  # plain unbatched Windows config
    if lin and win:
        L += ["## Linux vs Windows, same app (Q3)", "", "Spec: Linux is 1.5–2× slower for equivalent tree sizes.", "",
              "| App | Linux config | Linux ms (nodes) | Windows ms (nodes) | Linux ÷ Windows (time) | Linux ÷ Windows (ms per node) |", "|---|---|---|---|---|---|"]
        for lc in lin:
            for app in APPS:
                a, b = rows.get((lc, app)), rows.get((win[0], app))
                if a and b:
                    na, nb = a["nodes"][-1], b["nodes"][-1]
                    L.append(f"| {app} | {lc} | {fmt(a['median'])} ({na:,}) | {fmt(b['median'])} ({nb:,}) | {a['median'] / b['median']:.2f}× | "
                             f"{(a['median'] / na) / (b['median'] / nb):.2f}× |")
        L.append("")

    # --- Q4 depth of clickable nodes ---------------------------------------------
    L += ["## Depth of clickable nodes and the depth-8 cap (Q4)", "",
          f"Spec: past {CAP_NODES:,} nodes, stop expanding beyond depth {CAP_DEPTH}, because \"actionable elements live in the first 6–8 levels\".", "",
          "| Config | App | Clickable | Deepest | Clickable deeper than 8 | Nodes deeper than 8 | Cap would fire? | Buttons with no press-like action (depths) | Clickable by depth |",
          "|---|---|---|---|---|---|---|---|---|"]
    for (config, app), run in sorted(runs.items(), key=lambda kv: (kv[0][0], APPS.index(kv[0][1]))):
        if not run["tree"]:
            continue
        nodes = run["tree"]["nodes"]
        press = [n for n in nodes if is_press_like(n)]
        deep = [n for n in press if n["depth"] > CAP_DEPTH]
        deep_nodes = sum(1 for n in nodes if n["depth"] > CAP_DEPTH)
        silent = [n for n in nodes if n.get("role_norm") in BUTTONISH and not is_press_like(n)]
        silent_depths = Counter(n["depth"] for n in silent)
        hist = Counter(n["depth"] for n in press)
        L.append(f"| {config} | {app} | {len(press)} | {max((n['depth'] for n in press), default='—')} | **{len(deep)}** ({100 * len(deep) / max(len(press), 1):.0f}%) | "
                 f"{deep_nodes:,} ({100 * deep_nodes / len(nodes):.0f}%) | {'yes' if len(nodes) > CAP_NODES else 'no'} ({len(nodes):,} nodes) | "
                 f"{len(silent)} ({', '.join(f'{d}:{c}' for d, c in sorted(silent_depths.items())) or '—'}) | {', '.join(f'{d}:{c}' for d, c in sorted(hist.items()))} |")
    L.append("")

    # --- Q5 pruning -----------------------------------------------------------------
    L += ["## The spec's pruning rules (Q5)", "",
          "Spec: removes 20–40% of nodes \"without losing any actionable elements\". A removed clickable node is a Contradicts finding.", "",
          "| Config | App | Off-screen rule | Separators | Static text in label | Invisible subtrees | Decorative images | Total removed | Clickable nodes removed |",
          "|---|---|---|---|---|---|---|---|---|"]
    examples = []
    for (config, app), run in sorted(runs.items(), key=lambda kv: (kv[0][0], APPS.index(kv[0][1]))):
        if not run["tree"]:
            continue
        nodes = run["tree"]["nodes"]
        by_idx = {n["idx"]: n for n in nodes}
        for lenient in (False, True):
            rules = prune(nodes, lenient)
            removed = set().union(*rules.values())
            lost = [by_idx[i] for i in removed if is_press_like(by_idx[i])]
            cells = " | ".join(f"{len(s):,}" for s in rules.values())
            L.append(f"| {config} | {app} | {'lenient' if lenient else 'strict'} | {cells} | {len(removed):,} ({100 * len(removed) / len(nodes):.0f}%) | **{len(lost)}** |")
            for n in lost[:3]:
                examples.append(f"- `{config}-{app}` ({'lenient' if lenient else 'strict'}): {n['role']} \"{n['name']}\" depth {n['depth']}, actions {n['actions']}, bounds {n.get('bounds')}")
    if examples:
        L += ["", "Examples of clickable nodes the rules remove:"] + examples
    L.append("")

    # --- Q6 size ------------------------------------------------------------------------
    L += ["## JSON and gzip size (Q6)", "", "Spec: gzip to ~17% of the JSON; serialising costs 5–15 ms. Sizes of the last snapshot's node array, compact JSON, gzip level 6.", "",
          "| Config | App | Nodes | JSON as written (KB) | gzip (KB) | gzip ÷ JSON | Spec fields only (KB) | gzip (KB) | gzip ÷ JSON | Serialise ms (median) | Spec JSON / gzip for this size |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for (config, app), run in sorted(runs.items(), key=lambda kv: (kv[0][0], APPS.index(kv[0][1]))):
        if not run["tree"]:
            continue
        nodes = run["tree"]["nodes"]
        a, ag = size_of(nodes, False)
        s, sg = size_of(nodes, True)
        L.append(f"| {config} | {app} | {len(nodes):,} | {a / 1024:,.1f} | {ag / 1024:,.1f} | {100 * ag / a:.1f}% | {s / 1024:,.1f} | {sg / 1024:,.1f} | {100 * sg / s:.1f}% | "
                 f"{fmt(rows[(config, app)]['json_ms'], 2)} | {spec_row(len(nodes))[1]}{spec_row(len(nodes))[0][2]} / {spec_row(len(nodes))[0][3]} |")
    L.append("")

    # --- Q7 batching --------------------------------------------------------------------
    batched = [c for c in configs if c.startswith("A-win-") and c.split("-")[2] in ("cache", "cachetree")]
    if win and batched:
        L += ["## Batching on Windows (Q7)", "", "Spec: the cache request reduces snapshot time by 60–80%.", "",
              "| App | Unbatched ms (nodes) | Batched config | Batched ms (nodes) | Saved |", "|---|---|---|---|---|"]
        for bc in batched:
            for app in APPS:
                a, b = rows.get((win[0], app)), rows.get((bc, app))
                if a and b:
                    L.append(f"| {app} | {fmt(a['median'])} ({a['nodes'][-1]:,}) | {bc} | {fmt(b['median'])} ({b['nodes'][-1]:,}) | {100 * (1 - b['median'] / a['median']):.0f}% |")
        L.append("")

    out.write_text("\n".join(L) + "\n")
    print(f"wrote {out} ({len(runs)} runs, configs: {', '.join(configs)})")


if __name__ == "__main__":
    main()
