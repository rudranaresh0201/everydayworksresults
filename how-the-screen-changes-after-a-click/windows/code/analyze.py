"""how-the-screen-changes-after-a-click: tables from one run (Markdown on stdout).

    python3 -I analyze.py /var/tmp/hsc-run/out/A-lx-xvfb > analysis.md
    python -I -X utf8 analyze.py OUT\A-win > analysis.md     (Windows: same file layout, UIA events)

Definitions (fixed before looking at the results):

- before snapshot: the last poll snapshot whose walk ENDED before the action.
- final snapshot: the last poll snapshot of the 6 s window.
- diff: the spec's ("Diff algorithm — O(n) fingerprint hash join"): nodes keyed
  by fingerprint (duplicates paired in order), ADDED / REMOVED, CHANGED when
  name, value, states or actions differ. Bounds NOT compared; nodes whose only
  difference is bounds are counted separately as "bounds-only".
- real settle time: (end of the walk of the last snapshot that differed from the
  snapshot before it) - action time. An upper bound: the change happened at
  most one poll interval + one walk earlier.
- spec rule ("After-snapshot timing"): wait 300 ms; then a 150 ms timer that
  every event resets; snapshot when it expires; cap 5 s. Events are the
  logger's object:/window:/focus:/document: events from the app.
  Fallback: if no event arrives in the first 200 ms after the 300 ms baseline
  (300-500 ms), compare FINGERPRINT SETS of consecutive 50 ms snapshots
  (taken from 300 ms on) and snapshot at the first identical pair.
- verdict: "early" if the poll snapshot that starts first at or after the spec
  rule's moment differs from the final snapshot (it would have caught a
  half-finished state); otherwise "wasteful" if the rule fired more than
  200 ms after the real settle time; otherwise "ok".
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

RUN = sys.argv[1]
BASE, QUIET, CAP, FALLBACK_WINDOW = 300.0, 150.0, 5000.0, 200.0


def load_poll(path):
    snaps = []
    with gzip.open(path, "rt") as f:
        for line in f:
            j = json.loads(line)
            snaps.append(j)
    return snaps


def keyed(nodes):
    seen = collections.Counter()
    m = {}
    for n in nodes:
        k = (n[0], seen[n[0]])
        seen[n[0]] += 1
        m[k] = n
    return m


def diff(a, b):
    """returns (added, removed, changed, bounds_only, changed_examples)"""
    ka, kb = keyed(a["nodes"]), keyed(b["nodes"])
    added = [k for k in kb if k not in ka]
    removed = [k for k in ka if k not in kb]
    changed, bonly = [], []
    for k in kb:
        if k in ka:
            x, y = ka[k], kb[k]
            if x[1:5] != y[1:5]:
                changed.append(k)
            elif x[5] != y[5]:
                bonly.append(k)
    return added, removed, changed, bonly


def total(d):
    return len(d[0]) + len(d[1]) + len(d[2])


def fpset(s):
    return set(keyed(s["nodes"]).keys())


def spec_rule(A, events, snaps):
    """Moment (ms after the action) the spec's rule would take its snapshot, and how."""
    ev = sorted(e - A for e in events if e >= A)
    if not any(BASE <= e < BASE + FALLBACK_WINDOW for e in ev):
        after = [s for s in snaps if s["t0"] - A >= BASE]
        for p, q in zip(after, after[1:]):
            if fpset(p) == fpset(q):
                return min(q["t1"] - A, CAP), "fallback: polling"
        return CAP, "fallback: polling, hit the cap"
    T = BASE
    for e in ev:
        if e < BASE:
            continue
        if e <= T + QUIET:
            T = e
        else:
            break
    t = T + QUIET
    return (CAP, "events, hit the 5 s cap") if t >= CAP else (t, "events")


def q(xs, p):
    xs = sorted(xs)
    return xs[round((len(xs) - 1) * p)]


def analyse_rep(d):
    if not os.path.exists(f"{d}/meta.json"):  # a rep still running (or killed)
        return None
    meta = json.load(open(f"{d}/meta.json"))
    A = meta["action_mono_ms"]
    snaps = load_poll(f"{d}/poll.jsonl.gz")
    events = [json.loads(l) for l in open(f"{d}/events.jsonl") if '"event"' in l]
    before = [s for s in snaps if s["t1"] <= A]
    after = [s for s in snaps if s["t0"] >= A]
    if not before or not after:
        return None
    seq = [before[-1]] + after
    last_diff_end = None
    for p, s in zip(seq, seq[1:]):
        if total(diff(p, s)) > 0:
            last_diff_end = s["t1"]
    settle = (last_diff_end - A) if last_diff_end else 0.0
    final = seq[-1]
    churn = diff(seq[0], final)
    ev_t = [e["mono_ms"] for e in events]
    st, how = spec_rule(A, ev_t, snaps)
    at_rule = next((s for s in after if s["t0"] - A >= st), final)
    complete = total(diff(at_rule, final)) == 0
    verdict = "early" if not complete else ("wasteful" if st - settle > 200 else "ok")
    intervals = [b["t0"] - a["t0"] for a, b in zip(snaps, snaps[1:])]
    ev_after = [e for e in events if e["mono_ms"] >= A]
    return {
        "settle": settle, "spec": st, "how": how, "verdict": verdict, "churn": churn,
        "nodes": final["n"], "walk_ms": statistics.median(s["walk_ms"] for s in snaps),
        "interval": statistics.median(intervals) if intervals else None,
        "events_after": len(ev_after), "first_event": (ev_after[0]["mono_ms"] - A) if ev_after else None,
        "last_event": (ev_after[-1]["mono_ms"] - A) if ev_after else None,
        "kinds": collections.Counter(":".join(e["event"].split(":")[:2]) for e in events),
        "kinds_full": collections.Counter(e["event"] for e in events),
        "changed_examples": [k[0][:70] for k in churn[2][:4]],
        "added_roles": collections.Counter(k[0].split("|")[0] for k in churn[0]),
    }


print(f"# how-the-screen-changes-after-a-click — analysis of `{os.path.basename(RUN)}`\n")
print("Generated by `code/analyze.py`; definitions in its docstring. Times in ms after the action.\n")

reps = collections.defaultdict(list)
for d in sorted(glob.glob(f"{RUN}/reps/*/")):
    name, rep = os.path.basename(d.rstrip("/\\")).rsplit("-", 1)
    r = analyse_rep(d)
    if r:
        r["rep"] = int(rep)
        reps[name].append(r)

print("## Notification support (Q1): event kinds received, all reps of each action\n")
print("| Action (app) | Events after the action, per rep (median) | Kinds seen |")
print("|---|---|---|")
for name, rs in reps.items():
    k = collections.Counter()
    for r in rs:
        k.update(r["kinds_full"])
    kinds = ", ".join(f"`{x}` {n}" for x, n in k.most_common(8))
    print(f"| {name} | {statistics.median(r['events_after'] for r in rs)} | {kinds} |")
print()

print("## Settle table (Q2)\n")
print("| Action | n | Real settle: median | max | First event after action (median) | Last event (median) | Spec rule fires (median) | How | Verdicts | Nodes | Poll interval actually achieved (median) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for name, rs in reps.items():
    s = [r["settle"] for r in rs]
    fe = [r["first_event"] for r in rs if r["first_event"] is not None]
    le = [r["last_event"] for r in rs if r["last_event"] is not None]
    hows = collections.Counter(r["how"] for r in rs)
    v = collections.Counter(r["verdict"] for r in rs)
    print(f"| {name} | {len(rs)} | {statistics.median(s):.0f} | {max(s):.0f} | "
          f"{statistics.median(fe):.0f} | {statistics.median(le):.0f} | " if fe else f"| {name} | {len(rs)} | {statistics.median(s):.0f} | {max(s):.0f} | — | — | ",
          end="")
    print(f"{statistics.median(r['spec'] for r in rs):.0f} | {', '.join(f'{h} ×{n}' for h, n in hows.items())} | "
          f"{', '.join(f'{x} ×{n}' for x, n in v.items())} | {statistics.median(r['nodes'] for r in rs):.0f} | "
          f"{statistics.median(r['interval'] for r in rs):.0f} ms (walk {statistics.median(r['walk_ms'] for r in rs):.0f} ms) |")
print()
print("Per repetition:\n")
print("| Action | rep | settle | spec rule | how | verdict | events after action |")
print("|---|---|---|---|---|---|---|")
for name, rs in reps.items():
    for r in rs:
        print(f"| {name} | {r['rep']} | {r['settle']:.0f} | {r['spec']:.0f} | {r['how']} | {r['verdict']} | {r['events_after']} |")
print()

print("## Churn list (Q3): diff(before, final), sorted by total\n")
print("| Action | rep | added | removed | changed | **total** | bounds-only (not counted) | ≥ 12? | Examples of changed nodes |")
print("|---|---|---|---|---|---|---|---|---|")
rows = [(name, r) for name, rs in reps.items() for r in rs]
rows.sort(key=lambda x: total(x[1]["churn"]))
for name, r in rows:
    a, rm, c, b = (len(x) for x in r["churn"])
    t = a + rm + c
    print(f"| {name} | {r['rep']} | {a} | {rm} | {c} | **{t}** | {b} | {'yes' if t >= 12 else 'no'} | {'; '.join(r['changed_examples'])} |")
print()
print("Per action (median total, min–max):\n")
for name, rs in reps.items():
    t = [total(r["churn"]) for r in rs]
    print(f"- {name}: median {statistics.median(t)}, range {min(t)}–{max(t)}; bounds-only median "
          f"{statistics.median(len(r['churn'][3]) for r in rs)}")
print()

print("## Ambient churn (Q4): 30 s untouched, poll every 500 ms\n")
print("| App | Snapshots | Snapshots that differ from the previous | Nodes involved | Events in 30 s | Event kinds |")
print("|---|---|---|---|---|---|")
for d in sorted(glob.glob(f"{RUN}/ambient/*/")):
    snaps = load_poll(f"{d}/poll.jsonl.gz")
    events = [json.loads(l) for l in open(f"{d}/events.jsonl") if '"event"' in l]
    n_diff, nodes = 0, collections.Counter()
    for p, s in zip(snaps, snaps[1:]):
        dd = diff(p, s)
        if total(dd) > 0:
            n_diff += 1
            for k in dd[0] + dd[1] + dd[2]:
                nodes[k[0][:60]] += 1
    kinds = collections.Counter(e["event"] for e in events)
    app_name = os.path.basename(os.path.normpath(d))
    print(f"| {app_name} | {len(snaps)} | {n_diff} | {'; '.join(f'{k} ×{n}' for k, n in nodes.most_common(4)) or '—'} | "
          f"{len(events)} | {', '.join(f'`{k}` {n}' for k, n in kinds.most_common(5)) or '—'} |")
print()
if os.path.exists(f"{RUN}/diffbench.jsonl"):
    print("## Diff speed (Q5): the spec's hash-join diff in Rust, 100 runs after 1 warm-up\n")
    print("| Snapshot pair | Nodes (a / b) | added / removed / changed | median ms | p10 | p90 | max |")
    print("|---|---|---|---|---|---|---|")
    for l in open(f"{RUN}/diffbench.jsonl"):
        j = json.loads(l)
        print(f"| {j['label']} | {j['nodes_a']} / {j['nodes_b']} | {j['added']} / {j['removed']} / {j['changed']} | "
              f"{j['median_ms']:.3f} | {j['p10_ms']:.3f} | {j['p90_ms']:.3f} | {j['max_ms']:.3f} |")
