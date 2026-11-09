#!/usr/bin/python3
"""Follow-ups on two results that looked like faults in the test:
  spacing  - 100 fast presses returned true but one landed. Vary the gap between presses; measure press-to-display latency.
  deferred - the Settings switch "did nothing" while hidden. Does the change arrive when the window is shown again? Does turning animations off change it?
  run_followup.py x11|wayland spacing|deferred"""
import json, os, sys, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_cwm import X11, Wayland, OUT, SCHEMA, SWITCH, HERE, PY
SP = r'''
import gi, json, sys, time, warnings
warnings.simplefilter("ignore")
sys.path.insert(0, %r)
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi
Atspi.init(); pid = int(sys.argv[1])
d = Atspi.get_desktop(0); app = [d.get_child_at_index(i) for i in range(d.get_child_count())]; app = [a for a in app if a and a.get_process_id() == pid][0]
def walk(n):
    yield n
    for i in range(n.get_child_count()):
        c = n.get_child_at_index(i)
        if c: yield from walk(c)
L = list(walk(app)); b = [n for n in L if n.get_role_name() == "button" and n.get_name() == "7"][0]; clr = [n for n in L if n.get_role_name() == "button" and n.get_name() == "C"][0]
t = [n for n in L if n.get_role_name() == "text"][0]; ti = t.get_text_iface(); ai = b.get_action_iface()
count = lambda: Atspi.Text.get_text(ti, 0, Atspi.Text.get_character_count(ti)).count("7")
out = []
for gap in [0, 20, 50, 100, 150, 200, 240, 260, 300, 500]:
    Atspi.Action.do_action(clr.get_action_iface(), 0); time.sleep(0.6); c0 = count(); true = 0; n = 30
    for i in range(n):
        true += bool(Atspi.Action.do_action(ai, 0)); time.sleep(gap / 1000)
    time.sleep(1.5); out.append({"kind": "gap", "gap_ms": gap, "n": n, "calls_true": true, "landed": count() - c0})
Atspi.Action.do_action(clr.get_action_iface(), 0); time.sleep(0.6)
for i in range(20):
    c0 = count(); s = time.perf_counter(); Atspi.Action.do_action(ai, 0); call = time.perf_counter() - s
    while count() == c0 and time.perf_counter() - s < 5: time.sleep(0.002)
    # CLOCK STOP: the display text changed
    out.append({"kind": "latency", "call_ms": round(call * 1000, 3), "shown_ms": round((time.perf_counter() - s) * 1000, 1)}); time.sleep(0.5)
print(json.dumps(out))
''' % HERE

def show(s, test):
    if s.name == "x11":
        w = s.win[test]; s.run("xdotool", "set_desktop_for_window", w, "0"); s.run("xdotool", "windowmap", w); s.run("xdotool", "windowsize", s.cover, "400", "150"); s.run("xdotool", "windowactivate", "--sync", w)
    else: s.enter("front", test)
def main():
    surf, stage = sys.argv[1:3]; s = (X11 if surf == "x11" else Wayland)(); rows = []
    def rec(**k): rows.append({"surface": surf, **k}); print(rows[-1], flush=True); open(f"{OUT}/{surf}-followup.jsonl", "a").write(json.dumps(rows[-1]) + "\n")
    if stage == "spacing":
        for sit in ("front", "behind"):
            s.enter(sit, "calc-press")
            r = s.run(PY, "-c", SP, s.pids["calc-press"], timeout=180)
            for x in json.loads(r): rec(stage="spacing", sit=sit, **x)
            s.leave(sit, "calc-press") if surf == "x11" else None
    if stage == "deferred":
        sits = {"x11": ["behind", "minimised", "other-desktop"], "wayland": ["behind", "minimised", "other-desktop"]}[surf]; p = s.pids["checkbox"]
        for anim in ("true", "false"):
            s.run("gsettings", "set", "org.gnome.desktop.interface", "enable-animations", anim); time.sleep(1)
            for sit in sits:
                for rep in range(10):
                    show(s, "checkbox"); time.sleep(0.8); assert s.enter(sit, "checkbox"), sit
                    a = s.gs(); c = s.tool("toggle", p, SWITCH, "switch"); time.sleep(3); b = s.gs(); ck = s.tool("state", p, SWITCH, "switch")
                    two = None
                    show(s, "checkbox"); time.sleep(2); d = s.gs()
                    rec(stage="deferred", animations=anim, sit=sit, rep=rep, call=c.get("ok"), before=a, after_3s_hidden=b, after_shown=d, checked_before=c.get("before", {}).get("CHECKED"), checked_after_call=c.get("after", {}).get("CHECKED"))
            # Two toggles while hidden: both, one, or none when shown again? And a long wait hidden.
            s.enter("minimised", "checkbox"); a = s.gs(); c1 = s.tool("toggle", p, SWITCH, "switch"); c2 = s.tool("toggle", p, SWITCH, "switch"); time.sleep(30); b = s.gs(); show(s, "checkbox"); time.sleep(2); rec(stage="deferred-two", animations=anim, calls=[c1.get("ok"), c2.get("ok")], before=a, after_30s_hidden=b, after_shown=s.gs())
        s.run("gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "true")
    if stage == "editor-min":
        # Re-minimise before every trial; observe after the text set and again after the menu Save.
        p = s.pids["editor-set"]
        for sit in ("minimised", "other-desktop"):
            for rep in range(10):
                show(s, "editor-set"); time.sleep(0.5); assert s.enter(sit, "editor-set"), sit
                o0 = s.observe("editor-set"); want = f"hello from habit {time.time_ns()}"
                st_ = s.tool("setvalue", p, "text", want); o1 = s.observe("editor-set")
                m = s.tool("menu-index", p, "Main Menu", 1); time.sleep(0.8); o2 = s.observe("editor-set")
                rec(stage="editor-min", sit=sit, rep=rep, set_ok=st_.get("ok"), save_ok=m.get("ok"), save_why=m.get("why"), disk=open(s.note).read().strip() == want,
                    minimised=[o0.get("minimised"), o1.get("minimised"), o2.get("minimised")], target_ws=[o0.get("target_ws"), o1.get("target_ws"), o2.get("target_ws")], current_ws=[o0.get("current_ws"), o1.get("current_ws"), o2.get("current_ws")],
                    active=[o0.get("active"), o1.get("active"), o2.get("active")])
            s.leave(sit, "editor-set") if surf == "x11" else None
    subprocess.run([f"{HERE}/xs", "stop", str(s.n)]) if surf == "x11" else subprocess.run([f"{HERE}/ushell", "stop"])
main()
