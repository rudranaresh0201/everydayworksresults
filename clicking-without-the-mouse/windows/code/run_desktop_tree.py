"""What a window on another virtual desktop looks like over time, with a guard: a sample counts only if the window is on another desktop at that moment.

Samples the tree 1 to 25 s after leaving the desktop, then acts once without autofocus, then goes back and samples again.
"""
import json
import time

import run_cwm as R
from run_treeprobe_child import count

CASES = [(R.Calc, "CalculatorApp.exe", 50000, "Seven"), (R.Settings, "SystemSettings.exe", 50002, R.Settings.box), (R.Editor, "Notepad.exe", 50030, ""), (R.Web, "chrome.exe", 50004, "Amount")]


def main():
    R.prepare()
    R.notepad_aside()
    vd = R.VD()
    try:
        for rep in range(2):
            for T, image, role, name in CASES:
                t = T()
                anchor = R.Cover()
                try:
                    R.force_fg(anchor.h)
                    R.vd_new()
                    h = t.open()
                    time.sleep(1)
                    R.vd_left()
                    t0 = time.time()
                    samples = []
                    for at in (1, 3, 6, 12, 25):
                        time.sleep(max(0, at - (time.time() - t0)))
                        away = vd.on_current(anchor.h) and not vd.on_current(h)
                        samples.append(dict(at=at, away=away, seen=count(t, image, role, name)))
                    away = vd.on_current(anchor.h) and not vd.on_current(h)
                    calls = t.act(False)
                    time.sleep(0.5)
                    v = t.verify()
                    still_away = vd.on_current(anchor.h) and not vd.on_current(h)
                    R.vd_right()
                    time.sleep(2)
                    back = count(t, image, role, name)
                    rec = R.jl("desktop_tree.jsonl", dict(test=t.name, rep=rep, away_before_act=away, away_after_act=still_away, samples=samples, calls=calls, verify=v, back=back))
                    print(t.name.ljust(11), "rep", rep, "away", away, still_away, "worked", v["worked"], [(s["at"], s["away"], s["seen"]) for s in samples][:5], "back", back, flush=True)
                finally:
                    t.close()
                    R.vd_close()
                    anchor.close()
                    time.sleep(1)
    finally:
        R.notepad_restore()
        R.Web().kill()


main()
print("done", flush=True)
