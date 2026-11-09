#!/usr/bin/python3
"""The brief's program on Linux (AT-SPI). Runs on the bus under test, prints one JSON line.
  press PID NAME [ROLE]        find by exact name, Action.do_action("click"/"press"/first)
  setvalue PID ROLE TEXT       EditableText.set_text_contents on the first editable of that role
  toggle PID NAME [ROLE]       as press, on a check box / switch; reports CHECKED before and after
  read PID ROLE [NAME]         text of the first matching element
  state PID NAME [ROLE]        CHECKED/SENSITIVE/SHOWING of the first matching element
  count PID                    nodes in this app's tree (the "is it empty" check)
  names PID                    role | name list (only ever written to private scratch files)
  menu PID MENU ITEM           press MENU, retry finding ITEM for 3 s, press ITEM
  speed PID NAME N READROLE    N presses; per-press do_action time on the monotonic clock
Every action reports how long the call took (monotonic clock around the single AT-SPI call)."""
import gi, json, sys, time, warnings
warnings.simplefilter("ignore")
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

def safe(f, d=None):
    try: return f()
    except Exception: return d
def app(pid):
    t = Atspi.get_desktop(0)
    for i in range(t.get_child_count()):
        a = safe(lambda: t.get_child_at_index(i))
        if a and safe(a.get_process_id) == pid: return a
def walk(n, depth=0, seen=None):
    if depth > 60: return
    yield n
    for i in range(safe(n.get_child_count, 0) or 0):
        c = safe(lambda: n.get_child_at_index(i))
        if c is not None: yield from walk(c, depth + 1)
def find(pid, name=None, role=None, sub=False):
    a = app(pid)
    if not a: return None
    for n in walk(a):
        nm = safe(n.get_name, "") or ""
        if role and safe(n.get_role_name) != role: continue
        if name is None or nm == name or (sub and name in nm): return n
def states(n):
    s = safe(n.get_state_set)
    return {k: bool(s and s.contains(getattr(Atspi.StateType, k))) for k in ("CHECKED", "SENSITIVE", "SHOWING", "VISIBLE", "FOCUSED")}
def text_of(n):
    t = safe(n.get_text_iface)
    return Atspi.Text.get_text(t, 0, Atspi.Text.get_character_count(t)) if t else None
def do(n, prefer=("click", "press", "toggle", "activate")):
    ai = safe(n.get_action_iface)
    if ai is None: return {"ok": False, "why": "no action interface", "role": safe(n.get_role_name)}
    acts = [Atspi.Action.get_action_name(ai, i) for i in range(Atspi.Action.get_n_actions(ai))]
    idx = next((acts.index(p) for p in prefer if p in acts), 0)
    if not acts: return {"ok": False, "why": "no actions", "role": safe(n.get_role_name)}
    # CLOCK START/STOP: only the do_action call
    t = time.perf_counter()
    try: ret = Atspi.Action.do_action(ai, idx); err = None
    except Exception as e: ret = False; err = str(e)[:160]
    return {"ok": bool(ret), "err": err, "ms": round((time.perf_counter() - t) * 1000, 2), "actions": acts, "used": acts[idx], "role": safe(n.get_role_name)}

def main():
    Atspi.init(); c = sys.argv[1]; pid = int(sys.argv[2]); a = sys.argv[3:]
    if not app(pid): return {"ok": False, "why": "no app in registry"}
    if c in ("press", "toggle"):
        # GTK4 Adwaita rows expose the name twice: a switch with no actions, then the real one with "toggle".
        role = a[1] if len(a) > 1 else None; n = None
        for x in walk(app(pid)):
            if (safe(x.get_name, "") or "") == a[0] and (role is None or safe(x.get_role_name) == role):
                ai = safe(x.get_action_iface)
                if ai is not None and Atspi.Action.get_n_actions(ai) > 0: n = x; break
                n = n or x
        if n is None: return {"ok": False, "why": "not found"}
        before = states(n); r = do(n); time.sleep(0.3)
        return {**r, "before": before, "after": states(n)}
    if c == "setvalue":
        n = None
        for x in walk(app(pid)):
            if safe(x.get_role_name) == a[0] and (len(a) < 3 or a[2] == (safe(x.get_name, "") or "")) and states(x)["SENSITIVE"]:
                s = safe(x.get_state_set)
                if s and s.contains(Atspi.StateType.EDITABLE): n = x; break
        if n is None: return {"ok": False, "why": "not found"}
        ei = safe(n.get_editable_text_iface)
        if ei is None: return {"ok": False, "why": "no EditableText interface", "role": safe(n.get_role_name), "ifaces": list(safe(n.get_interfaces, []) or [])}
        t = time.perf_counter()
        try: ret = Atspi.EditableText.set_text_contents(ei, a[1]); err = None
        except Exception as e: ret = False; err = str(e)[:160]
        ms = round((time.perf_counter() - t) * 1000, 2); time.sleep(0.2)
        return {"ok": bool(ret), "err": err, "ms": ms, "read": (text_of(n) or "")[:200]}
    if c == "read":
        n = find(pid, a[1] if len(a) > 1 else None, a[0], sub=True)
        return {"ok": n is not None, "text": (text_of(n) or "")[:5000] if n else None}
    if c == "state":
        n = find(pid, a[0], a[1] if len(a) > 1 else None)
        return {"ok": n is not None, **(states(n) if n else {})}
    if c == "count":
        k = sum(1 for _ in walk(app(pid))); return {"ok": True, "nodes": k}
    if c == "names":
        return [[safe(n.get_role_name), safe(n.get_name), bool(safe(n.get_action_iface))] for n in walk(app(pid))]
    if c == "menu":
        m = find(pid, a[0]);
        if m is None: return {"ok": False, "why": "menu not found"}
        r1 = do(m); end = time.monotonic() + 3; it = None
        while time.monotonic() < end and it is None:
            it = find(pid, a[1], None); time.sleep(0.1)
        if it is None: return {"ok": False, "why": "item not found", "menu": r1}
        return {**do(it), "menu_ok": r1["ok"]}
    if c == "menu-index":
        # GTK4 popover items have no name, role description or label child, so only their order identifies them.
        m = find(pid, a[0], "toggle button")
        if m is None: return {"ok": False, "why": "menu button not found"}
        r1 = do(m); k = int(a[1]); end = time.monotonic() + 3; items = []
        while time.monotonic() < end:
            items = [x for x in walk(app(pid)) if safe(x.get_role_name) == "menu item" and states(x)["SHOWING"]]
            if len(items) > k: break
            time.sleep(0.1)
        if len(items) <= k: return {"ok": False, "why": "menu items not in tree", "items": len(items), "menu_ok": r1["ok"]}
        return {**do(items[k]), "menu_ok": r1["ok"], "items": len(items)}
    if c == "frame":
        n = find(pid, None, "frame"); return {"ok": n is not None, "title": safe(n.get_name) if n else None}
    if c == "frames":
        return {"ok": True, "titles": [safe(x.get_name) for x in walk(app(pid)) if safe(x.get_role_name) == "frame"]}
    if c == "focus":
        for x in walk(app(pid)):
            s = safe(x.get_state_set)
            if s and s.contains(Atspi.StateType.FOCUSED): return {"ok": True, "role": safe(x.get_role_name), "name": (safe(x.get_name) or "")[:50]}
        return {"ok": True, "role": None, "name": None}
    if c == "disabled":
        # Press the first actionable element whose SENSITIVE state is off.
        for x in walk(app(pid)):
            if safe(x.get_action_iface) is not None and not states(x)["SENSITIVE"] and states(x)["SHOWING"]:
                return {**do(x), "name": (safe(x.get_name) or "")[:50]}
        return {"ok": False, "why": "no disabled element showing"}
    if c == "buttons":
        return {"ok": True, "names": sorted({safe(x.get_name) for x in walk(app(pid)) if safe(x.get_role_name) in ("button", "push button") and safe(x.get_name) and states(x)["SHOWING"] and states(x)["SENSITIVE"]})}
    if c == "speed":
        n = find(pid, a[0], "button"); k = int(a[1]); ai = n.get_action_iface(); out = []; okc = 0
        d = find(pid, None, a[2]); count = lambda: (text_of(d) or "").count("7")
        c0 = count(); t0 = time.perf_counter()
        for _ in range(k):
            # CLOCK START/STOP: one do_action call
            t = time.perf_counter(); okc += bool(Atspi.Action.do_action(ai, 0)); out.append(round((time.perf_counter() - t) * 1000, 3))
        calls = time.perf_counter() - t0; end = time.monotonic() + 30
        while time.monotonic() < end and count() < c0 + k: time.sleep(0.005)
        # CLOCK STOP: the display shows all k presses (or the 30 s limit)
        return {"ok": True, "ms": out, "calls_true": okc, "landed": count() - c0, "calls_s": round(calls, 3), "until_shown_s": round(time.perf_counter() - t0, 3)}
    return {"ok": False, "why": "unknown"}
print(json.dumps(main()))
