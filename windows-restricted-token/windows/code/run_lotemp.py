"""LibreOffice under the application profile, with TEMP and TMP inside the grant as well."""
import os

from wrtlib import *
import run_apps as A

snapshot_protected()
out = os.path.join(OUT, "apps.jsonl")
region = ROOT + r"\lo-region-temp"
A.fresh(region, (A_SID, "M"))
A.low_label(region)
temp = region + r"\tmp"
os.makedirs(temp)
os.environ["TEMP"] = temp
os.environ["TMP"] = temp
for rc in ("XA", "XAL"):
    prof = region + rf"\profile-{rc}"
    r = A.lo_cases(rc, label=rc + "+temp", profile=prof, docdir=region)
    r["profile_files_written"] = sum(len(f) for _, _, f in os.walk(prof))
    r["temp_files_left"] = sum(len(f) for _, _, f in os.walk(temp))
    jl(out, r)
    print({k: r.get(k) for k in ("recipe", "headless", "gui_doc_window", "gui_window_classes", "profile_files_written", "temp_files_left")}, r["gui_launcher"], flush=True)
