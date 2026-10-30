#!/usr/bin/python3
"""AT-SPI helper. Runs ON the bus under test (xs run / ushell run), prints one JSON line.
  ax.py apps                      every application in this bus's registry
  ax.py dump PID [OUT]            walk the tree (node count, ms; optional role/name listing)
  ax.py settext PID TEXT [NAME]   EditableText.SetTextContents on the first editable (name filter), read it back
  ax.py layout PID OUT            every element's role, name, showing state and screen rectangle, as JSON
  ax.py extents PID NAME [ROLE]   element rectangle in window coordinates
  ax.py text PID                  text of every editable element
  ax.py press PID NAME [ROLE]     Action.doAction(0) on the first element with that name
  ax.py find PID NAME             does an element with this name (substring) exist?
"""
import gi, json, sys, time
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi
MAX_NODES = 30000
BIG_TABLE = 1000   # LibreOffice's sheet claims a billion cells: do not walk those

def app_by_pid(pid):
    d = Atspi.get_desktop(0)
    for i in range(d.get_child_count()):
        a = d.get_child_at_index(i)
        try:
            if a and a.get_process_id() == pid: return a
        except Exception: pass
    return None

def apps():
    d = Atspi.get_desktop(0); out = []
    for i in range(d.get_child_count()):
        a = d.get_child_at_index(i)
        if not a: continue
        try: out.append({"name": a.get_name(), "pid": a.get_process_id(), "children": a.get_child_count()})
        except Exception as e: out.append({"error": str(e)})
    return out

def walk(a, depth=0):
    yield a, depth
    try: n = a.get_child_count()
    except Exception: return
    if n > BIG_TABLE: return
    for i in range(n):
        try: c = a.get_child_at_index(i)
        except Exception: continue
        if c is not None: yield from walk(c, depth + 1)

def apps_for(pid):
    # Only this pid's registry entry. No entry = no accessibility tree (xterm): report zero nodes,
    # never fall back to walking someone else's application.
    a = app_by_pid(pid)
    return [a] if a else []

def nodes(pid):
    for a in apps_for(pid):
        for n, depth in walk(a):
            yield n, depth

def safe(f, default=""):
    try: return f()
    except Exception: return default

def editable(n):
    # Chrome reports its fields through the EDITABLE state; check that first.
    return safe(lambda: n.get_state_set().contains(Atspi.StateType.EDITABLE), False)

def text_of(n):
    t = n.get_text_iface()
    return Atspi.Text.get_text(t, 0, Atspi.Text.get_character_count(t)) if t else ""

def main():
    Atspi.init()
    c = sys.argv[1]
    if c == "apps": r = apps()
    elif c == "dump":
        pid = int(sys.argv[2]); out = open(sys.argv[3], "w") if len(sys.argv) > 3 else None
        # CLOCK START/STOP: whole-tree read on the monotonic clock
        t = time.perf_counter(); k = 0; ed = 0; act = 0
        for n, depth in nodes(pid):
            k += 1
            if editable(n): ed += 1
            if safe(lambda: n.get_action_iface() is not None, False): act += 1
            if out: print(" " * depth + f"{safe(n.get_role_name)} | {safe(n.get_name)!r}", file=out)
            if k >= MAX_NODES: break
        r = {"nodes": k, "editable": ed, "actionable": act, "ms": round((time.perf_counter() - t) * 1000, 1)}
    elif c == "settext":
        pid, s = int(sys.argv[2]), sys.argv[3]; want = sys.argv[4] if len(sys.argv) > 4 else ""
        r = {"ok": False, "why": "no editable element"}
        for n, _ in nodes(pid):
            if editable(n) and want in safe(n.get_name):
                ei = safe(n.get_editable_text_iface, None)
                if ei is None: r = {"ok": False, "why": "editable state but no EditableText interface", "role": n.get_role_name(), "name": n.get_name()}; continue
                ret = safe(lambda: Atspi.EditableText.set_text_contents(ei, s), None)
                time.sleep(0.2)
                r = {"ok": text_of(n) == s, "ret": ret, "read": safe(lambda: text_of(n))[:200], "role": n.get_role_name(), "name": safe(n.get_name)[:80]}
                break
    elif c == "text":
        r = [{"role": safe(n.get_role_name), "text": safe(lambda: text_of(n))[:300]} for n, _ in nodes(int(sys.argv[2])) if editable(n)][:20]
    elif c == "ifaces":
        pid, name = int(sys.argv[2]), sys.argv[3]; r = {"ok": False}
        for n, _ in nodes(pid):
            if name in safe(n.get_name) and editable(n):
                r = {"ok": True, "role": n.get_role_name(), "name": safe(n.get_name)[:60], "interfaces": list(safe(n.get_interfaces, [])),
                     "focusable": safe(lambda: n.get_state_set().contains(Atspi.StateType.FOCUSABLE), False)}; break
    elif c == "layout":
        # Every element with its rectangle in screen coordinates and whether it is showing: the geometry test.
        pid = int(sys.argv[2]); out = []
        for n, _ in nodes(pid):
            ss = safe(n.get_state_set, None); e = None
            try: e = n.get_component_iface().get_extents(Atspi.CoordType.SCREEN)
            except Exception: pass
            out.append([safe(n.get_role_name), safe(n.get_name)[:60], bool(ss and ss.contains(Atspi.StateType.SHOWING)), *( [e.x, e.y, e.width, e.height] if e else [0, 0, 0, 0])])
            if len(out) >= MAX_NODES: break
        json.dump(out, open(sys.argv[3], "w")); r = {"nodes": len(out)}
    elif c == "extents":
        pid, name = int(sys.argv[2]), sys.argv[3]; role = sys.argv[4] if len(sys.argv) > 4 else None
        r = {"ok": False}
        for n, _ in nodes(pid):
            if name == safe(n.get_name) and (role is None or role == safe(n.get_role_name)):
                e = n.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
                r = {"ok": True, "x": e.x, "y": e.y, "w": e.width, "h": e.height}; break
    elif c in ("press", "find"):
        pid, name = int(sys.argv[2]), sys.argv[3]; role = sys.argv[4] if len(sys.argv) > 4 else None
        r = {"ok": False, "why": "not found"}
        for n, _ in nodes(pid):
            nm = safe(n.get_name)
            if (name in nm if c == "find" else name == nm) and (role is None or role == safe(n.get_role_name)):
                if c == "find": r = {"ok": True, "role": n.get_role_name(), "name": n.get_name()}; break
                ai = safe(n.get_action_iface, None)
                if ai is None: r = {"ok": False, "why": "no action interface", "role": n.get_role_name()}; continue
                acts = [Atspi.Action.get_action_name(ai, i) for i in range(Atspi.Action.get_n_actions(ai))]
                ret = safe(lambda: Atspi.Action.do_action(ai, 0), None)
                r = {"ok": bool(ret), "role": n.get_role_name(), "name": n.get_name(), "actions": acts}; break
    print(json.dumps(r))
main()
