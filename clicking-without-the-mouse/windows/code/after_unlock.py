"""Waits for the password, then makes sure the Settings checkbox is back to its original state. It could not be fixed reliably while locked."""
import time
import run_cwm as R
R.prepare()
while R.session_locked():
    time.sleep(5)
time.sleep(5)
t = R.Settings(); t.open()
before = t.state()
after = R.restore_checkbox(t)
R.jl("after_unlock.jsonl", dict(checkbox_before=before, checkbox_after=after, original=R.Settings.original))
print("after unlock checkbox", before, "->", after, "original", R.Settings.original, flush=True)
t.close()
