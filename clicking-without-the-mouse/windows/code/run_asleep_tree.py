"""With the display off, is the tree of a packaged app really empty, and does it come back when the display wakes?

For Calculator and Settings: counts elements with the display on, off for 90 s, and on again. Nothing here presses anything
until the display is back on, then one press without autofocus shows the app still answers without being brought forward.
"""
import json
import subprocess
import time

import run_cwm as R
from run_treeprobe_child import count


def main():
    R.prepare()
    R.notepad_aside()
    R.WATCH = R.Watch()
    cover = None
    opened = []
    R.set_display_timeout(1)
    try:
        for T, image, role, name in ((R.Calc, "CalculatorApp.exe", 50000, "Seven"), (R.Settings, "SystemSettings.exe", 50002, R.Settings.box)):
            t = T()
            t.open()
            opened.append((t, image, role, name))
        for phase in ("display on", "display off", "display on again"):
            if phase == "display off":
                off, took, low = R.wait_display_off(300)
                R.jl("asleep_tree.jsonl", dict(event="display off", off=off, after_s=took, lowest_idle=low))
                print("display", R.WATCH.state, "after", took, flush=True)
                if not off:
                    return
                time.sleep(30)
            elif phase == "display on again":
                R.display_on()
                time.sleep(5)
            for t, image, role, name in opened:
                r = count(t, image, role, name)
                R.jl("asleep_tree.jsonl", dict(event="count", phase=phase, test=t.name, display=R.WATCH.state, result=r))
                print(phase.ljust(17), t.name.ljust(11), "display", R.WATCH.state, json.dumps(r)[:220], flush=True)
        calc = opened[0][0]
        fg = R.u.GetForegroundWindow()
        calls = calc.act(False)
        time.sleep(0.5)
        v = calc.verify()
        R.jl("asleep_tree.jsonl", dict(event="press after wake", calls=calls, verify=v, foreground_changed=fg != R.u.GetForegroundWindow()))
        print("press after wake", v, "foreground changed", fg != R.u.GetForegroundWindow(), flush=True)
    finally:
        R.set_display_timeout(0)
        for t, *_ in opened:
            t.close()
        R.display_on()
        R.notepad_restore()


main()
