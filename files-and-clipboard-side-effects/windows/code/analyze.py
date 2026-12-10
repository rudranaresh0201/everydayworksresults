"""Task 4 + Task 5 analysis, Windows copy of the Linux analyze.py.  python analyze.py SUMMARYDIR [INDIR=out]
Reads INDIR/<action>.jsonl. Warm-up repetition (rep 0) dropped.

The brief quoted older noise rules (below, kept for reference); the analysis applies the CURRENT spec's
rules instead (see apply_rules):
  N1 discard names: .DS_Store, Thumbs.db, ~$*, *.crdownload, *.part, *.tmp, .dropbox*, iCloud staging
     (*.icloud), macOS *.sb-????????-??????
  N2 a create of X.tmp renamed to X within 500 ms collapses to one create of X
  N3 three or more events on one path at intervals within +-15% of each other = a sync loop, ignored
Raw notify events are first turned into the four kinds the rules talk about: create, modify, rename, delete.
inotify's open/close events (notify's Access kind) are not changes and are dropped, but CLOSE_WRITE on the
final path is kept as the "file complete" moment."""
import fnmatch, glob, json, os, re, statistics, sys, collections
OUT = sys.argv[1]; IN = sys.argv[2] if len(sys.argv) > 2 else "out"
NOISE = [".DS_Store", "Thumbs.db", "~$*", "*.crdownload", "*.part", "*.tmp", ".dropbox*", "*.icloud", "*.sb-????????-??????"]

def base(p): return re.split(r"[\\/]", p)[-1]
def noisy(p): return any(fnmatch.fnmatch(base(p), pat) for pat in NOISE)
def logical(events, t0):
    """notify events -> [(ms, kind, path, path2)]"""
    out, pending = [], None
    for e in events:
        k, ps, ms = e["kind"], e["paths"], round((e["t"] - t0) * 1000, 1)
        if k.startswith("Create"): out.append((ms, "create", ps[0], None))
        elif k.startswith("Remove"): out.append((ms, "delete", ps[0], None))
        elif k == "Modify(Name(Both))": out.append((ms, "rename", ps[0], ps[1]))
        elif k == "Modify(Name(From))": pending = ps[0]           # Windows: ReadDirectoryChangesW sends OLD_NAME then NEW_NAME
        elif k == "Modify(Name(To))":
            out.append((ms, "rename", pending or "?", ps[0])); pending = None
        elif k.startswith("Modify(Name"): continue
        elif k.startswith("Modify"): out.append((ms, "modify", ps[0], None))
    return out
def apply_rules(ops):
    """The CURRENT spec (teaching-pipeline.md, "Passive observation channels", lines 528-530), applied with
    hindsight over one repetition:
      R1 discard known-noise names (the list above)
      R2 discard the temp half of an atomic rename: a rename is reported as a create of its destination and its
         source is dropped, together with the source's earlier create/modify events
      R3 discard metadata-only changes (notify's Modify(Metadata), already not kept by logical())
      R4 ambient paths need several idle gaps; one repetition cannot show one, so R4 is not applied here.
    Returns (surviving ops, how long each dropped temp file existed before its rename, in ms)."""
    renamed_from = {o[2]: o[0] for o in ops if o[1] == "rename"}
    temp_life = {}
    for p, t in renamed_from.items():
        c = next((x for x in ops if x[1] == "create" and x[2] == p), None)
        if c: temp_life[base(p)] = round(t - c[0], 1)
    res = []
    for o in ops:
        t, k, p, p2 = o
        if k == "rename":
            if not noisy(p2): res.append((t, "create", p2, None))      # destination survives as a create
            continue
        if p in renamed_from: continue                                   # temp half: dropped (with hindsight)
        if noisy(p): continue
        res.append(o)
    return sorted(res), temp_life
def meaning(res):
    """What a recorder would conclude: the set of paths that 'came into being or changed'."""
    s = set()
    for t, k, p, p2 in res:
        if k in ("create", "modify"): s.add(("changed", base(p)))
        elif k == "rename": s.add(("renamed-to", base(p2))); s.add(("renamed-from", base(p)))
        elif k == "delete": s.add(("deleted", base(p)))
    return s
def pct(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p; f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)
def st(xs):
    xs = [x for x in xs if x is not None]
    if not xs: return {"n": 0}
    return {"n": len(xs), "median": round(statistics.median(xs), 1), "p10": round(pct(xs, .1), 1), "p90": round(pct(xs, .9), 1),
            "min": round(min(xs), 1), "max": round(max(xs), 1)}

FINAL = {"notepad-save-new": "new-{i}.txt", "notepad-save-existing": "existing.txt", "lo-save-xlsx": "calc-{i}.xlsx",
         "lo-export-pdf": "export-{i}.pdf", "chrome-download": "report*.pdf", "edge-download": "report*.pdf",
         "print-to-pdf": "print-{i}.pdf", "screenshot": "Screenshot*.png"}
report, md = {}, []
for f in sorted(glob.glob(f"{IN}/*.jsonl")):
    act = base(f)[:-6]
    reps = [json.loads(l) for l in open(f)]
    meas = [r for r in reps if not r.get("warmup")] if not act.startswith("idle") else reps
    R = {"n": len(meas)}
    if act in FINAL:
        first, final, closew, verdicts, seqs, temps = [], [], [], collections.Counter(), [], []
        for r in meas:
            ops = logical(r["events"], r["t_act"])
            fin = FINAL[act].format(i=r["rep"])
            first.append(min((round((e["t"] - r["t_act"]) * 1000, 1) for e in r["events"]), default=None))
            # final file complete: last CLOSE_WRITE on, or rename onto, the final name
            done = [round((e["t"] - r["t_act"]) * 1000, 1) for e in r["events"]
                    if any(fnmatch.fnmatch(base(p), fin) for p in e["paths"][-1:]) and
                    e["kind"] != "Access(Close(Write))"]          # Windows has no close-write: the last event on the final name
            final.append(max(done) if done else None)
            res, temp_life = apply_rules(ops)
            m = meaning(res)
            real = {x for x in m if fnmatch.fnmatch(x[1], fin)}
            extra = m - real
            v = "exactly one meaningful change to the final file" if real and not extra else \
                ("final file plus extra: " + ", ".join(sorted(f"{k} {n}" for k, n in extra)) if real else "final file missing")
            verdicts[re.sub(r"\d+", "N", re.sub(r"goutputstream-\w+", "goutputstream-XXXXXX", re.sub(r"Chrome\.\w+", "Chrome.XXXXXX", v)))] += 1
            seqs.append([(t, k, base(p), base(p2) if p2 else None) for t, k, p, p2 in ops])
            temps.append(temp_life)
        R.update({"click_to_first_event_ms": st(first), "click_to_final_complete_ms": st(final),
                  "after_spec_rules": dict(verdicts), "raw_sequence_rep1": seqs[0] if seqs else None,
                  "raw_events_per_rep": st([len(r["events"]) for r in meas]),
                  "temp_file_lived_before_rename_ms": st([v for d in temps for v in d.values()])})
    if any(r.get("clip") for r in meas) or act.endswith(("copy-cell", "copy-text")) or act.startswith("terminal"):
        d, own, fmts = [], collections.Counter(), collections.Counter()
        for r in meas:
            c = [e for e in r.get("clip", []) if e.get("clip")]
            d.append(round((c[0]["t"] - r["t_act"]) * 1000, 1) if c else None)
            if c:
                pids = set(r.get("app_pids", []))
                o = c[-1]
                own["GetClipboardOwner pid " + ("right" if o["owner_pid"] in pids else ("none (no owner window)" if o["owner_pid"] == 0 else "WRONG: " + o.get("owner_image", "")))] += 1
                if len(c) > 1: own[f"{len(c)} changes for one copy"] += 1
                fmts[tuple(o.get("formats", []))] += 1
            else: own["no change seen"] += 1
        R.update({"key_to_clipboard_update_ms": st(d), "owner_pid": dict(own), "format_lists": {" | ".join(k): v for k, v in fmts.items()}})
    if act.startswith("idle"):
        evs = meas[0]["events"]
        R.update({"seconds": round(max((e["t"] for e in evs), default=meas[0]["t_act"]) - meas[0]["t_act"], 1),
                  "events": len(evs), "clip_events": len(meas[0].get("clip", [])),
                  "by_kind": dict(collections.Counter(e["kind"] for e in evs))})
    R["inject_ms"] = st([r.get("inject_ms") for r in meas])
    report[act] = R
json.dump(report, open(f"{OUT}/summary.json", "w"), indent=1, ensure_ascii=False, default=str)
print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
