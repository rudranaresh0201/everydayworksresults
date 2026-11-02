"""Follow-up runs that replace rows found invalid during review, and fill gaps.

  python run_followup.py invalid    move the invalid rows aside (kept, not published as results)
  python run_followup.py logrant    LibreOffice, application profile, real grant + Low label
  python run_followup.py npwarm     Notepad under R1 and R3 with a warm-up
"""
import json
import os
import shutil
import sys

from wrtlib import *
import run_apps as A

BAD = os.path.join(OUT, "invalid-rows")


def invalid():
    os.makedirs(BAD, exist_ok=True)
    apps = os.path.join(OUT, "apps.jsonl")
    keep, drop = [], []
    for line in open(apps, encoding="utf8"):
        r = json.loads(line)
        (drop if r.get("profile") == "granted" else keep).append(line)
    with open(os.path.join(BAD, "apps-lo-grant-never-applied.jsonl"), "a", encoding="utf8") as f:
        f.writelines(drop)
    with open(apps, "w", encoding="utf8", newline="\n") as f:
        f.writelines(keep)
    print("LibreOffice rows without a real grant moved:", len(drop))
    tls = os.path.join(OUT, "tls.jsonl")
    if os.path.exists(tls):
        shutil.move(tls, os.path.join(BAD, "tls-request-stalled-on-control.jsonl"))
        print("old TLS rows moved")


def logrant():
    snapshot_protected()
    out = os.path.join(OUT, "apps.jsonl")
    region = ROOT + r"\lo-region"
    A.fresh(region, (A_SID, "M"))
    A.low_label(region)
    print(A.icacls(region).stdout.replace(os.environ["USERNAME"], "<user>"), flush=True)
    show = ("recipe", "profile", "docs", "headless", "gui_doc_window", "gui_doc_window_s", "gui_window_classes", "host")
    for rc in ("XA", "XAL"):
        r = A.lo_cases(rc, profile=region + rf"\profile-{rc}", docdir=region)
        # how far the app got inside its own folder
        prof = region + rf"\profile-{rc}"
        r["profile_files_written"] = sum(len(f) for _, _, f in os.walk(prof))
        jl(out, r)
        print({k: r.get(k) for k in show}, r["gui_launcher"], "profile files", r["profile_files_written"], flush=True)


def npwarm():
    snapshot_protected()
    out = os.path.join(OUT, "apps.jsonl")
    notepad_aside()
    try:
        for rc in ("R1", "R3"):
            r = A.notepad_case(rc, warm=True, label=rc + "+warmup")
            jl(out, r)
            print({k: r.get(k) for k in ("recipe", "window", "host", "title_has_file", "text_loaded", "save_call", "file_changed", "file_has_saved_text", "host_in_job")}, r["launcher"], flush=True)
    finally:
        notepad_restore()


if __name__ == "__main__":
    {"invalid": invalid, "logrant": logrant, "npwarm": npwarm}[sys.argv[1]]()
