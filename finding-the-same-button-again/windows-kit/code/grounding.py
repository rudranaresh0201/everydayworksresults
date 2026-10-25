"""The grounding strategies, the hit test, and the found/wrong/ambiguous/missing
verdict: one implementation for every OS, working only on the dumper's JSON.

Definitions, fixed before any data is taken (do not tune them to the results):

- Structural roles (spec: NON_INTERACTIVE_ROLES = window, group, generic,
  unknown "and their per-platform equivalents"): role_norm "window" or "group",
  or raw role "unknown"/"invalid". role_norm comes from the dumper's model.rs.
- Hit test (replay-engine.md, the rehearsal hit test): among nodes whose bounds
  contain the point and whose role is not structural, take the deepest. Ties at
  the same depth: the smaller box. If that node has no press-like action and is
  not a field, walk up to the nearest ancestor that has one ("label inside a
  button", brief's Traps); the walk is recorded, never hidden.
- The four strategies (brief's table; spec "Grounding-strategy synthesis"):
    automation_id    nodes with the same automation id
    role_name        nodes with the same raw role and name (name must be non-empty)
    role_position    nodes with the same raw role whose box contains the recorded
                     centre point (what a positional click would hit)
    anchor_relative  anchor = nearest ancestor with a non-empty name; matches are
                     nodes with the same role and name that have an ancestor with
                     the anchor's role and name
  plus one variant, reported separately and never mixed in:
    anchor_skip_window  as anchor_relative, but the anchor may not be the window
                        itself (its name is the window title, which holds the
                        document name; Task 1 showed this breaks)
- Recording rule (spec): keep a strategy only if it matches exactly one node;
  a step passes if at least two are kept.
- Truth for the finder: the node with the same raw role, name, automation id and
  chain of named ancestors (window title left out). Exactly one such node =
  the right element. None or several = truth unknown, shown for review by eye.
- Verdicts: found (one match, the right one), wrong (one match, a different
  node), ambiguous (several), missing (none), unverified (one match, truth unknown).
"""

import json
from pathlib import Path

PRESS_LIKE = {"click", "press", "push", "activate", "invoke", "toggle", "axpress", "select", "expand_collapse", "set_value"}
FIELD_NORMS = {"text_field", "combo_box", "document"}
STRUCTURAL_NORMS = {"window", "group"}
STRUCTURAL_RAW = {"unknown", "invalid"}
STRATEGIES = ["automation_id", "role_name", "role_position", "anchor_relative"]
VARIANTS = ["anchor_skip_window"]


def load(path):
    snap = json.loads(Path(path).read_text(encoding="utf-8"))
    return snap


def structural(n):
    return n["role_norm"] in STRUCTURAL_NORMS or n["role"].lower() in STRUCTURAL_RAW


def actionable(n):
    return any(a.lower() in PRESS_LIKE for a in n["actions"]) or n["role_norm"] in FIELD_NORMS


def contains(n, x, y):
    b = n["bounds"]
    return b is not None and b["w"] > 0 and b["h"] > 0 and b["x"] <= x < b["x"] + b["w"] and b["y"] <= y < b["y"] + b["h"]


def centre(n):
    b = n["bounds"]
    return None if b is None else (b["x"] + b["w"] // 2, b["y"] + b["h"] // 2)


def ancestors(nodes, i):
    p = nodes[i]["parent_idx"]
    while p is not None:
        yield p
        p = nodes[p]["parent_idx"]


def hit_test(nodes, x, y):
    """Returns (hit, target, walked_up). target is what gets recorded."""
    cands = [n for n in nodes if contains(n, x, y) and not structural(n)]
    if not cands:
        return None, None, False
    hit = max(cands, key=lambda n: (n["depth"], -n["bounds"]["w"] * n["bounds"]["h"]))["idx"]
    if actionable(nodes[hit]):
        return hit, hit, False
    for a in ancestors(nodes, hit):
        if actionable(nodes[a]) and not structural(nodes[a]):
            return hit, a, True
    return hit, hit, False


def anchor_of(nodes, i, skip_window=False):
    for a in ancestors(nodes, i):
        if nodes[a]["name"] and not (skip_window and nodes[a]["role_norm"] == "window"):
            return (nodes[a]["role"], nodes[a]["name"])
    return None


def describe(nodes, i):
    """What each strategy records for node i (None = this strategy has nothing to record)."""
    n = nodes[i]
    return {
        "automation_id": n["automation_id"] or None,
        "role_name": [n["role"], n["name"]] if n["name"] else None,
        "role_position": [n["role"], list(centre(n))] if centre(n) else None,
        "anchor_relative": [list(a), n["role"], n["name"]] if (a := anchor_of(nodes, i)) else None,
        "anchor_skip_window": [list(a), n["role"], n["name"]] if (a := anchor_of(nodes, i, True)) else None,
    }


def matches(nodes, strategy, record):
    """Indexes of the nodes in this snapshot that the recorded strategy picks out."""
    if record is None:
        return []
    if strategy == "automation_id":
        return [n["idx"] for n in nodes if n["automation_id"] == record]
    if strategy == "role_name":
        return [n["idx"] for n in nodes if [n["role"], n["name"]] == record]
    if strategy == "role_position":
        role, (x, y) = record
        return [n["idx"] for n in nodes if n["role"] == role and contains(n, x, y)]
    if strategy in ("anchor_relative", "anchor_skip_window"):
        anchor, role, name = record
        return [n["idx"] for n in nodes
                if n["role"] == role and n["name"] == name
                and any([nodes[a]["role"], nodes[a]["name"]] == anchor for a in ancestors(nodes, n["idx"]))]
    raise ValueError(strategy)


def identity(nodes, i):
    """The truth key: role, name, id, named ancestors (window title left out)."""
    n = nodes[i]
    chain = [(nodes[a]["role"], nodes[a]["name"]) for a in ancestors(nodes, i)
             if nodes[a]["name"] and nodes[a]["role_norm"] != "window"]
    return (n["role"], n["name"], n["automation_id"], tuple(chain))


def record_strategies(nodes, i):
    """At recording time: each strategy's record and how many nodes it matches now."""
    rec = describe(nodes, i)
    out = {}
    for s in STRATEGIES + VARIANTS:
        m = matches(nodes, s, rec[s])
        out[s] = {"record": rec[s], "matches_now": len(m), "kept": len(m) == 1 and m[0] == i}
    kept = [s for s in STRATEGIES if out[s]["kept"]]
    return out, kept


def verdict(found_idx, truth):
    if not found_idx:
        return "missing"
    if len(found_idx) > 1:
        return "ambiguous"
    if truth is None:
        return "unverified"
    return "found" if found_idx[0] == truth else "wrong"


def find(recording, nodes):
    """Try every strategy separately (not as a ladder) against a fresh snapshot."""
    key = identity_from_json(recording["identity"])
    same = [n["idx"] for n in nodes if identity(nodes, n["idx"]) == key]
    truth = same[0] if len(same) == 1 else None
    result = {"truth_idx": truth, "truth_candidates": len(same), "strategies": {}}
    for s in STRATEGIES + VARIANTS:
        rec = recording["strategies"][s]["record"]
        m = matches(nodes, s, rec)
        result["strategies"][s] = {
            "recorded": rec is not None,
            "kept_at_record": recording["strategies"][s]["kept"],
            "verdict": "not recorded" if rec is None else verdict(m, truth),
            "matched": [summary(nodes[j]) for j in m[:5]],
        }
    if truth is not None:
        result["truth"] = summary(nodes[truth])
    return result


def summary(n):
    return {"idx": n["idx"], "role": n["role"], "name": n["name"][:60], "automation_id": n["automation_id"],
            "bounds": n["bounds"], "handle": n.get("handle")}


def identity_json(key):
    role, name, aid, chain = key
    return [role, name, aid, [list(c) for c in chain]]


def identity_from_json(j):
    role, name, aid, chain = j
    return (role, name, aid, tuple(tuple(c) for c in chain))


def fingerprints(nodes):
    """The spec's fingerprint rule (replay-engine.md, "Node fingerprint")."""
    child_index = {}
    seen = {}
    for n in nodes:
        p = n["parent_idx"]
        child_index[n["idx"]] = seen.get(p, 0)
        seen[p] = seen.get(p, 0) + 1
    fp = {}
    for n in nodes:  # parents always come before children in the flat array
        parent = fp.get(n["parent_idx"], "")
        if n["automation_id"]:
            fp[n["idx"]] = f'{n["role"]}|{n["name"]}|{n["automation_id"]}'
        elif n["name"]:
            fp[n["idx"]] = f'{n["role"]}|{n["name"]}|@{parent}/{child_index[n["idx"]]}'
        else:
            fp[n["idx"]] = f'{n["role"]}|@{parent}/{child_index[n["idx"]]}'
    return fp
