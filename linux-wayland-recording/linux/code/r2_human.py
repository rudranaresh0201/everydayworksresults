#!/usr/bin/python3
"""Tier check with the person's real keyboard and mouse: a tagged editor on an empty workspace, r2.py listening, categories only.
listen.py runs too, as proof that typing reached the editor; only its insert COUNT is kept and its raw file is deleted."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wl, apps
OUT, SECS = sys.argv[1], sys.argv[2]; TMP = OUT + ".proof"; wl.cleanup(); time.sleep(.5); d = wl.Driver(); d.press("super", "pgdn"); time.sleep(1)
p = subprocess.Popen(apps.cmd("editor"), env={**os.environ, "WLR_TEST": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); time.sleep(2.5)
li = subprocess.Popen([sys.executable, "listen.py", TMP], stdout=subprocess.DEVNULL); time.sleep(.5)
subprocess.run([sys.executable, "r2.py", OUT, SECS]); li.terminate(); li.wait(5); wl.cleanup(); time.sleep(.5); d.press("super", "pgup"); time.sleep(1); d.stop()
n = sum(1 for l in open(TMP) if '"object:text-changed:insert"' in l); os.remove(TMP)
open(OUT, "a").write(json.dumps({"proof_inserts_seen_by_events": n}) + "\n")
