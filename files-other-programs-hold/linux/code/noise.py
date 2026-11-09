#!/usr/bin/python3
"""Task 4.1 (Q2), Linux, on the REAL ~/Documents of this machine (where the GNOME indexer localsearch-3 runs).
Creates one test file, ~/Documents/habit-holder-probe.txt, and deletes it at the end.

Every POLL ms, every /proc/<pid>/fd link is read; any process holding ANY file under ~/Documents is noted.
Privacy: only process names are recorded. For files other than the test file only a count is kept,
never their names.
  phase "idle":       IDLE_S seconds, polling every 1000 ms  (as the brief: probe every second)
  phase "after-write": the test file is rewritten by this script, then 30 s polling every 20 ms
Each holding is reported as one interval: first seen, last seen (CLOCK: time.monotonic())."""
import json, os, sys, time
DOCS = os.path.expanduser("~/Documents"); TEST = f"{DOCS}/habit-holder-probe.txt"
OUT = "/var/tmp/fhold-run/out/noise.jsonl"; ME = str(os.getpid())
IDLE_S = int(os.environ.get("IDLE_S", "600"))

def scan():
    seen = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or pid == ME: continue
        try: fds = os.listdir(f"/proc/{pid}/fd")
        except Exception: continue
        for fd in fds:
            try: t = os.readlink(f"/proc/{pid}/fd/{fd}")
            except Exception: continue
            if t.startswith(DOCS + "/"):
                try: comm = open(f"/proc/{pid}/comm").read().strip()
                except Exception: comm = "?"
                which = "test-file" if t == TEST else "other-file"
                seen[(pid, comm, which)] = seen.get((pid, comm, which), 0) + 1
    return seen

def phase(name, secs, poll):
    t0 = time.monotonic(); open_iv = {}; done = []; scans = 0; scan_ms = []
    while time.monotonic() - t0 < secs:
        ts = time.monotonic(); s = scan(); scan_ms.append((time.monotonic() - ts) * 1000); scans += 1
        now = round(ts - t0, 3)
        for k in s:
            if k in open_iv: open_iv[k][1] = now
            else: open_iv[k] = [now, now]
        for k in list(open_iv):
            if k not in s: done.append((k, *open_iv.pop(k)))
        time.sleep(max(0, poll / 1000 - (time.monotonic() - ts)))
    done += [(k, *v) for k, v in open_iv.items()]
    rows = [{"pid": int(k[0]), "comm": k[1], "which": k[2], "first_s": a, "last_s": b, "held_s_at_least": round(b - a, 3)} for k, a, b in done]
    rec = {"phase": name, "seconds": secs, "poll_ms": poll, "scans": scans,
           "scan_ms_median": sorted(scan_ms)[len(scan_ms) // 2], "holdings": rows}
    with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
    print(name, "scans", scans, "holders:", sorted({(r["comm"], r["which"]) for r in rows}), flush=True)

if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(TEST, "w").write("date,item,amount\n2026-11-09,taxi,240\n")
    try:
        phase("idle", IDLE_S, 1000)
        with open(TEST, "a") as f: f.write("2026-11-09,lunch,180\n")     # the write the brief asks for
        phase("after-write", 30, 20)
    finally:
        os.remove(TEST)
