"""Recorder (Task 2) and finder (Task 3), around the Rust dumper.

    fsb.py probe  --app BUS --title T                       print what is under the mouse, every second
    fsb.py record --app BUS --title T --short S --k K --out DIR
    fsb.py auto   --app BUS --title T --short S --k K --pick name:Save --out DIR   (the recorder moves the mouse)
    fsb.py find   --app BUS --title T --short S --situation SIT --out DIR
    fsb.py place  --app BUS --title T                       move/size the window to the standard place
    fsb.py resize --app BUS --title T                       make it half as wide

record: reads the mouse, snapshots the window twice one second apart (the
second only for the handle check, Q6), hit-tests, computes every strategy and
how many nodes each matches, and writes DIR/rec/S-K.json.
find:   snapshots the window once and tries each recording of app S, every
strategy separately (grounding.find), appending one line per element to
DIR/results.jsonl. The snapshot is kept as DIR/snap/S-SIT.json.

The dumper is the release build in ./dumper/target/release, or set FSB_DUMPER.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # our own modules, also under python -I
import grounding as g
import screen

HERE = Path(__file__).resolve().parent
DUMPER = os.environ.get("FSB_DUMPER", str(HERE / "dumper" / "target" / "release" / ("dumper.exe" if sys.platform == "win32" else "dumper")))
PLACE = (0, 0, 1100, 900)  # x, y, width, height of every app window


def snapshot(args, out_dir, label):
    """One walk of the window with the dumper; returns the parsed tree."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [DUMPER, "--title", args.title, "--wait", "0", "--label", label, "--out", str(out_dir)]
    if args.app:  # Windows: UWP apps (Calculator, Settings) live in ApplicationFrameHost; find them by title only
        cmd += ["--app", args.app]
    subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return g.load(out_dir / f"{label}.json")


def point(snap, at=None):
    """Mouse position in the window's own coordinates. --at X,Y (testing only)
    gives the point in window coordinates directly and skips the mouse."""
    if at:
        x, y = (int(v) for v in at.split(","))
        return None, (x, y), {"rule": "--at (test, no mouse)"}
    mx, my = screen.mouse()
    (ox, oy), info = screen.window_origin(snap)
    return (mx, my), (mx - ox, my - oy), info


def short(n):
    aid = f" id={n['automation_id']}" if n["automation_id"] else ""
    return f"{n['role']} {n['name'][:40]!r}{aid}"


def cmd_probe(args):
    tmp = Path(args.out or tempfile.gettempdir()) / "probe"
    while True:
        snap = snapshot(args, tmp, "probe")
        _, (x, y), info = point(snap, args.at)
        hit, target, walked = g.hit_test(snap["nodes"], x, y)
        what = "nothing" if hit is None else short(snap["nodes"][target]) + (f"  (walked up from {short(snap['nodes'][hit])})" if walked else "")
        print(f"mouse at {x},{y} in the window [{info['rule']}]: {what}", flush=True)
        time.sleep(1)


def cmd_record(args):
    out = Path(args.out)
    tag = f"{args.short}-{args.k}"
    snap = snapshot(args, out / "snap", f"rec-{tag}-a")
    screen_xy, (x, y), info = point(snap, args.at)
    nodes = snap["nodes"]
    hit, target, walked = g.hit_test(nodes, x, y)
    picked_by = "hit test"
    if args.name:
        # Fallback when the hit test misses (LibreOffice: toolbar bounds sit 22 px below
        # where the buttons are drawn). The user names the element they point at; take the
        # visible, non-structural node with that name whose box is closest to the mouse.
        cands = [n for n in nodes if n["name"] == args.name and n["bounds"] and n["bounds"]["w"] > 0
                 and n["bounds"]["x"] > -10000 and not g.structural(n)]
        if not cands:
            print(f"{tag}: no visible element named {args.name!r}; try again")
            sys.exit(3)
        def dist(n):
            cx, cy = g.centre(n)
            return (cx - x) ** 2 + (cy - y) ** 2
        target = min(cands, key=dist)["idx"]
        hit, walked, picked_by = target, False, f"name {args.name!r} ({len(cands)} visible with that name; nearest to the mouse)"
    if hit is None:
        print(f"{tag}: nothing under the mouse at {x},{y}; try again, or type its name")
        sys.exit(3)
    time.sleep(1)
    snap_b = snapshot(args, out / "snap", f"rec-{tag}-b")  # Q6: the same element read again
    key = g.identity(nodes, target)
    again = [n for n in snap_b["nodes"] if g.identity(snap_b["nodes"], n["idx"]) == key]
    strategies, kept = g.record_strategies(nodes, target)
    rec = {
        "app": args.short, "k": args.k, "hint": args.hint, "time": datetime.now().isoformat(timespec="seconds"),
        "window": snap["window"], "mouse_screen": screen_xy, "mouse_window": [x, y], "origin": info,
        "picked_by": picked_by if not getattr(args, "auto", None) else f"auto: mouse moved by the recorder to {args.auto['pick']}",
        "auto": getattr(args, "auto", None),
        "hit_agrees_with_pick": (g.identity_json(key) == args.auto["picked_identity"]) if getattr(args, "auto", None) else None,
        "hit": g.summary(nodes[hit]), "target": g.summary(nodes[target]), "walked_up": walked,
        "target_depth": nodes[target]["depth"], "target_actions": nodes[target]["actions"],
        "identity": g.identity_json(key), "strategies": strategies, "kept": kept, "passes_two_rule": len(kept) >= 2,
        # Brief's trap: the id may sit on an ancestor with the same box (GTK4 "Open").
        "id_on_same_box_ancestor": next((nodes[a]["automation_id"] for a in g.ancestors(nodes, target)
                                         if nodes[a]["automation_id"] and nodes[a]["bounds"] == nodes[target]["bounds"]), None),
        "handle_again_1s": again[0].get("handle") if len(again) == 1 else None,
        "snapshot": f"snap/rec-{tag}-a.json",
    }
    (out / "rec").mkdir(parents=True, exist_ok=True)
    (out / "rec" / f"{tag}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    same_handle = rec["handle_again_1s"] == nodes[target].get("handle")
    print(f"{tag}: {short(nodes[target])}" + (f"  (walked up from {short(nodes[hit])})" if walked else ""))
    print(f"   kept: {', '.join(kept) or 'none'}  -> two-strategy rule {'PASS' if len(kept) >= 2 else 'FAIL'};"
          f" handle equal 1 s later: {same_handle}")


def cmd_find(args):
    out = Path(args.out)
    snap = snapshot(args, out / "snap", f"{args.short}-{args.situation}")
    recs = sorted((out / "rec").glob(f"{args.short}-*.json"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    with open(out / "results.jsonl", "a", encoding="utf-8") as f:
        for p in recs:
            rec = json.loads(p.read_text(encoding="utf-8"))
            res = g.find(rec, snap["nodes"])
            truth = res.get("truth")
            line = {"app": args.short, "k": rec["k"], "situation": args.situation, "element": rec["target"],
                    "handle_recorded": rec["target"]["handle"], "handle_now": truth["handle"] if truth else None, **res}
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
            cells = "  ".join(f"{s}={res['strategies'][s]['verdict']}" for s in g.STRATEGIES + g.VARIANTS)
            flag = "" if res["truth_idx"] is not None else f"  [truth unknown: {res['truth_candidates']} candidates]"
            print(f"{args.situation:<8} {args.short}-{rec['k']} {short(rec['target']):<45} {cells}{flag}")


def pick(nodes, spec):
    """The element named by a pick spec, fixed in run_linux.sh before any run:
    "name:X" (accessible name), "id:X" (automation id) or "role:X" (raw role).
    Only visible boxes count (LibreOffice parks closed-menu items at -2^31, 1x1;
    zero-size boxes cannot be pointed at); the first in tree order is taken."""
    kind, _, value = spec.partition(":")
    key = {"name": "name", "id": "automation_id", "role": "role"}[kind]
    for n in nodes:
        b = n["bounds"]
        if n[key] == value and b and b["w"] > 1 and b["h"] > 1 and b["x"] > -10000 and not g.structural(n):
            return n["idx"]
    return None


def cmd_auto(args):
    """Move the mouse onto a named element (xdotool / SetCursorPos), then record exactly as a
    human hover would: the hit test, not the pick, decides what is recorded."""
    snap = snapshot(args, Path(args.out) / "snap", f"auto-{args.short}-{args.k}")
    i = pick(snap["nodes"], args.pick)
    if i is None:
        print(f"{args.short}-{args.k}: {args.pick!r} is not a visible element in this window; skipped")
        sys.exit(3)
    (ox, oy), _ = screen.window_origin(snap)
    cx, cy = g.centre(snap["nodes"][i])
    screen.move_mouse(ox + cx, oy + cy)
    time.sleep(0.5)  # let hover effects settle before the recording snapshot
    args.auto = {"pick": args.pick, "picked": g.summary(snap["nodes"][i]), "picked_identity": g.identity_json(g.identity(snap["nodes"], i))}
    cmd_record(args)


def cmd_place(args):
    snap = snapshot(args, Path(tempfile.gettempdir()) / "fsb-place", "place")
    screen.place(snap, *PLACE)


def cmd_close(args):
    try:
        snap = snapshot(args, Path(tempfile.gettempdir()) / "fsb-place", "place")
    except subprocess.CalledProcessError:
        return  # no such window open: nothing to close
    screen.close(snap)


def cmd_resize(args):
    snap = snapshot(args, Path(tempfile.gettempdir()) / "fsb-place", "place")
    screen.resize(snap, PLACE[2] // 2, PLACE[3])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["probe", "record", "auto", "find", "place", "resize", "close"])
    p.add_argument("--pick", help="auto: name:X, id:X or role:X")
    p.add_argument("--app", default="")
    p.add_argument("--title", required=True)
    p.add_argument("--short")
    p.add_argument("--k", type=int)
    p.add_argument("--hint", default="")
    p.add_argument("--situation")
    p.add_argument("--out")
    p.add_argument("--name", help="pick the element by its name instead of the hit test (fallback)")
    p.add_argument("--at", help="testing only: X,Y in window coordinates instead of the mouse")
    args = p.parse_args()
    {"probe": cmd_probe, "record": cmd_record, "auto": cmd_auto, "find": cmd_find, "place": cmd_place, "resize": cmd_resize, "close": cmd_close}[args.cmd](args)


if __name__ == "__main__":
    main()
