"""Tables for findings-windows.md, from the raw JSON lines. Prints Markdown."""
import json
import os
import statistics as S
import sys

OUT = sys.argv[1]


def rows(name):
    p = os.path.join(OUT, name)
    return [json.loads(x) for x in open(p, encoding="utf8")] if os.path.exists(p) else []


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def line(what, v, unit="ms"):
    if not v:
        return f"| {what} | A-win | 0 | | | | | | {unit} |"
    return f"| {what} | A-win | {len(v)} | {S.median(v):.1f} | {pct(v, 10):.1f} | {pct(v, 90):.1f} | {min(v):.1f} | {max(v):.1f} | {unit} |"


print("## launch table\n")
print("| App | Launcher exit | Hidden desktop | User's desktop | n |")
print("|---|---|---|---|---|")
L = rows("launch.jsonl")
for a in dict.fromkeys(r["app"] for r in L):
    rs = [r for r in L if r["app"] == a]
    h = sum(1 for r in rs if r["where"] == "hidden")
    d = sum(1 for r in rs if r["where"] == "default")
    print(f"| {a} | {sorted({str(r['exit']) for r in rs})} | {h} | {d} | {len(rs)} |")
print("\n## capture: thread context, n=3 (wgc 2), first picture's sigma\n")
C = rows("capture.jsonl")
apps = list(dict.fromkeys(r["app"] for r in C if r.get("method")))
ms = ["wgc", "printfull", "print", "windc", "clientdc", "wmprint", "deskdc"]
print("| App | " + " | ".join(ms) + " |")
print("|" + "---|" * (len(ms) + 1))
for a in apps:
    cells = []
    for m in ms:
        rs = [r for r in C if r.get("app") == a and r.get("ctx") == "thread" and r.get("method") == m]
        ok = sum(1 for r in rs if r.get("ok"))
        f = rs[0] if rs else {}
        cells.append(f"{ok}/{len(rs)}" + (f" σ{f.get('sigma')}" if f.get("sigma") is not None else ""))
    print(f"| {a} | " + " | ".join(cells) + " |")
print("\n### same, by context: printfull ok count\n")
for ctx in ("thread", "proc", "default"):
    t = [r for r in C if r.get("ctx") == ctx and r.get("method") == "printfull"]
    print(ctx, sum(1 for r in t if r.get("ok")), "/", len(t), sorted({(r.get("err") or "")[:40] for r in t}))
    t = [r for r in C if r.get("ctx") == ctx and r.get("method") == "wgc"]
    print(ctx, "wgc", sum(1 for r in t if r.get("ok")), "/", len(t), sorted({(r.get("err") or "")[:100] for r in t}), sorted({(r.get("notes") or "").split(" pool")[0] for r in t}))
v = [r["ms"] for r in C if r.get("ctx") == "thread" and r.get("method") == "printfull" and r.get("ok") and r.get("i", 0) > 0]
print("\n## numbers\n")
print("| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |\n|---|---|---|---|---|---|---|---|---|")
for a in dict.fromkeys(r["app"] for r in L):
    t = [r["ms"] for r in L if r["app"] == a and r["ms"] and r["i"] > 0 and r["where"] == "hidden"]
    if t:
        print(line(f"Window appears on the hidden desktop: {a}", t))
P = rows("probe.jsonl")
for a in dict.fromkeys(r["app"] for r in P):
    t = [r["printfull_first"]["since_spawn"] for r in P if r["app"] == a and r.get("printfull_first") and r["i"] > 0]
    if t:
        print(line(f"First non-degenerate PrintWindow frame, from spawn: {a}", t))
for a in apps:
    t = [r["ms"] for r in C if r.get("app") == a and r.get("ctx") == "thread" and r.get("method") == "printfull" and r.get("ok")]
    if t:
        print(line(f"PrintWindow full content, one capture: {a}", t))
U = rows("uia.jsonl")
for a in dict.fromkeys(r["app"] for r in U):
    t = [r["ms"] for r in U if r["app"] == a and r.get("op") == "dump" and r.get("ctx") == "thread" and r.get("ok") and r.get("i", 0) > 0]
    if t:
        n = [r["nodes"] for r in U if r["app"] == a and r.get("op") == "dump" and r.get("ok")]
        print(line(f"UIA whole-tree read, attached thread: {a} ({n[-1]} nodes)", t))
    t = [r["set_ms"] for r in U if r["app"] == a and r.get("op") == "setvalue" and r.get("ok")]
    if t:
        print(line(f"UIA SetValue, hidden desktop: {a}", t))
K = rows("uiactl.jsonl")
for a in dict.fromkeys(r["app"] for r in K):
    t = [r["set_ms"] for r in K if r["app"] == a and r.get("op") == "setvalue" and r.get("ok")]
    if t:
        print(line(f"UIA SetValue, user's desktop: {a}", t))
T = rows("press-time.jsonl")
for a in ("notepad", "libreoffice"):
    for w in ("hidden", "default"):
        t = [r["call_ms"] for r in T if r.get("app") == a and r.get("where") == w and r.get("ok")]
        if t:
            print(line(f"UIA Expand on the File menu, {w}: {a}", t))
print("\n## uia results\n")
for a in dict.fromkeys(r["app"] for r in U):
    for ctx in ("thread", "proc", "default"):
        d = [r for r in U if r["app"] == a and r.get("ctx") == ctx and r.get("op") == "dump"]
        s = [r for r in U if r["app"] == a and r.get("ctx") == ctx and r.get("op") == "setvalue"]
        p = [r for r in U if r["app"] == a and r.get("ctx") == ctx and r.get("op") == "press"]
        print(a, ctx, "dump ok", sum(1 for r in d if r.get("ok")), "/", len(d), "| set readback", sum(1 for r in s if r.get("readback")), "/", len(s), sorted({r.get("hr") or r.get("err") for r in s if not r.get("ok")}, key=str), "| press", [(r.get("ok"), r.get("pattern"), r.get("nodes_before"), r.get("nodes_after"), r.get("pixels_changed")) for r in p])
print("\n## post\n")
Q = rows("post.jsonl")
agg = {}
for r in Q:
    if "match" in r:
        k = (r["app"], r.get("ctx"), r.get("target"), r.get("kind"))
        agg.setdefault(k, [0, 0])
        agg[k][0] += bool(r["match"])
        agg[k][1] += 1
for k, v in agg.items():
    print(k, f"{v[0]}/{v[1]}")
print("\n## sendinput\n")
I = rows("sendinput.jsonl")
for ctx in ("default", "thread", "proc"):
    k = [r for r in I if r.get("ctx") == ctx and "in_catcher" in r]
    print(ctx, "n", len(k), "SendInput returned", sorted({r["sent"].get("sent") for r in k}), "err", sorted({r["sent"].get("err") for r in k}), "hook saw", sum(r["injected_seen_by_hook"] for r in k), "catcher", sum(r["in_catcher"] for r in k), "testwin", sum(r["in_hidden_testwin"] for r in k), "notepad", sum(r["in_hidden_notepad"] for r in k))
    m = [r for r in I if r.get("ctx") == ctx and r.get("kind") == "mouse"]
    print(ctx, "mouse moved", sum(r["moved"] for r in m), "/", len(m), sorted({r["sent"].get("err") for r in m}))
print([r for r in I if "aborted" in r])
print("\n## clip\n")
for r in rows("clip.jsonl"):
    if r["kind"] == "atom":
        print(r)
Z = [r for r in rows("clip.jsonl") if r["kind"] == "clip"]
for k in dict.fromkeys((r["writer"], r["reader"]) for r in Z):
    t = [r for r in Z if (r["writer"], r["reader"]) == k]
    print(k, sum(1 for r in t if r["r"].get("match")), "/", len(t))
print("\n## handoff\n")
H = rows("handoff.jsonl")
for k in dict.fromkeys((r["app"], r["label"]) for r in H):
    t = [r for r in H if (r["app"], r["label"]) == k]
    print(k, "exits", sorted({str(r.get("launcher_exit")) for r in t}), "new on first", [r["first_after"] - r["first_before"] for r in t], "new on hidden", [r["hidden_after"] - r["hidden_before"] for r in t])
print("\n## leakcheck\n")
for a in dict.fromkeys(r["app"] for r in rows("leakcheck.jsonl")):
    t = [r for r in rows("leakcheck.jsonl") if r["app"] == a]
    print(a, "n", len(t), "where", sorted({r["where"] for r in t}), "new-process events on user's desktop", [len(r["new_process_events"]) for r in t], "foreground changes", [len(r["foreground_changes"]) for r in t], "taskbar", [(r["taskbar_nodes_before"], r["taskbar_nodes_during"]) for r in t])
