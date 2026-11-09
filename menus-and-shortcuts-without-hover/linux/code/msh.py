#!/usr/bin/python3
"""The brief's program on Linux (AT-SPI, through PyGObject's Atspi 2.0 = libatspi over D-Bus).
Runs inside the private display (xs run N ...), prints one JSON line per command.

  apps                              apps on this display's accessibility bus
  inspect PID [OUT]                 every menu-like element: role, name, actions + key bindings,
                                    SHOWING/VISIBLE, child count  (written to OUT as JSON)
  menu PID PATH... [--expect NAME]  open each level by DoAction, press the last item,
                                    then wait up to 5 s for an element NAME anywhere on the bus
  context PID ROLE NAME             what the element offers for a context menu: actions, any
                                    'menu'-like action tried; then, are new popup menus showing?
  combo PID NAME ITEM               choose ITEM in a combo box: Selection.select_child, then DoAction route
  focus PID NAME                    Component.grab_focus on a field; is it FOCUSED afterwards?
  default PID                       buttons carrying the DEFAULT state in the app's windows
  press PID NAME [ROLE]             DoAction(0) on an element by name
  pressidx PID ROLE IDX             DoAction on the IDX-th showing element of ROLE
  shortcuts PID OUT [--open]        every menu item's name + every key binding the tree reports;
                                    --open first opens each top-level menu (items that only exist while open)

Pointer: read with `xdotool getmouselocation` before and after every action (the XTest pointer
of this display); nothing here moves it, so any change is the app's doing.
Clocks: time.perf_counter() (monotonic) around single AT-SPI calls, marked CLOCK."""
import gi, json, subprocess, sys, time, warnings
warnings.simplefilter("ignore")
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

MENU_ROLES = {"menu bar", "menu", "menu item", "check menu item", "radio menu item", "popup menu",
              "tearoff menu item", "combo box", "list", "list item", "push button menu", "toggle button"}

def safe(f, d=None):
    try: return f()
    except Exception: return d
def desk(): return Atspi.get_desktop(0)
def fresh(a):
    # libatspi caches children; this process runs no event loop, so it never hears about new
    # windows or menus. Clear the cache on every lookup so each poll reads the live tree.
    safe(a.clear_cache)
    return a
def app(pid):
    t = desk(); safe(t.clear_cache)
    for i in range(safe(t.get_child_count, 0)):
        a = safe(lambda: t.get_child_at_index(i))
        if a and safe(a.get_process_id) == pid: return fresh(a)
def all_apps():
    t = desk(); safe(t.clear_cache); return [fresh(a) for a in (safe(lambda i=i: t.get_child_at_index(i)) for i in range(safe(t.get_child_count, 0))) if a]
def walk(n, depth=0, limit=60, big=500):
    if n is None or depth > limit: return
    yield n, depth
    k = safe(n.get_child_count, 0) or 0
    if k > big: return            # LibreOffice sheets report a billion cells
    for i in range(k):
        c = safe(lambda: n.get_child_at_index(i))
        if c is not None: yield from walk(c, depth + 1, limit, big)
def st(n):
    s = safe(n.get_state_set)
    if not s: return []
    return [x.value_nick for x in Atspi.StateType.__enum_values__.values() if s.contains(x)] if hasattr(Atspi.StateType, "__enum_values__") else \
           [Atspi.StateType(i).value_nick for i in range(Atspi.StateType.LAST_DEFINED) if s.contains(Atspi.StateType(i))]
def actions(n):
    a = safe(n.get_action_iface)
    if not a: return []
    out = []
    for i in range(safe(lambda: Atspi.Action.get_n_actions(a), 0) or 0):
        out.append({"name": safe(lambda: Atspi.Action.get_action_name(a, i), ""),
                    "key": safe(lambda: Atspi.Action.get_key_binding(a, i), "")})
    return out
def info(n, depth=None):
    d = {"role": safe(n.get_role_name, ""), "name": safe(n.get_name, "") or "",
         "children": safe(n.get_child_count, 0), "states": [s for s in st(n) if s in
         ("showing", "visible", "focused", "focusable", "sensitive", "expanded", "expandable", "is-default", "selected", "checked", "active", "modal")],
         "actions": actions(n)}
    if depth is not None: d["depth"] = depth
    attrs = safe(n.get_attributes)
    if attrs: d["attrs"] = {k: v for k, v in attrs.items() if k in ("keyshortcuts", "accelerator", "keybinding", "toolkit")}
    desc = safe(n.get_description, "")
    if desc: d["description"] = desc
    return d
def pointer():
    o = subprocess.run(["xdotool", "getmouselocation"], capture_output=True, text=True).stdout.split()
    return {k: int(v) for k, v in (x.split(":") for x in o[:2])} if o else None
def find(root, name, role=None, showing=False, sub=False):
    for n, _ in walk(root):
        nm = safe(n.get_name, "") or ""
        if role and safe(n.get_role_name) != role: continue
        if (nm == name or (sub and name.lower() in nm.lower())) and (not showing or "showing" in st(n)): return n
def find_anywhere(name, role=None, sub=False):
    for a in all_apps():
        n = find(a, name, role, sub=sub)
        if n: return a, n
    return None, None
def do(n, prefer=("click", "press", "show menu", "activate", "open", "toggle")):
    acts = actions(n)
    idx = next((i for p in prefer for i, x in enumerate(acts) if x["name"].lower() == p), 0 if acts else None)
    if idx is None: return {"ok": False, "why": "no Action interface"}
    a = n.get_action_iface()
    t = time.perf_counter()                      # CLOCK START: one DoAction call
    r = safe(lambda: Atspi.Action.do_action(a, idx), "exception")
    ms = (time.perf_counter() - t) * 1000        # CLOCK STOP
    return {"ok": r is True, "action": acts[idx]["name"], "ret": str(r), "ms": round(ms, 1)}
def wait_find(root_fn, name, timeout=3.0, sub=False):
    t = time.perf_counter()
    while time.perf_counter() - t < timeout:
        r = root_fn()
        n = find(r, name, sub=sub) if r else None
        if n: return n, round((time.perf_counter() - t) * 1000)
        time.sleep(0.1)
    return None, None

def cmd_menu(pid, path, expect):
    out = {"path": path, "pointer_before": pointer(), "steps": []}
    a = app(pid)
    if not a: return {"error": "no app"}
    for i, name in enumerate(path):
        # CLOCK: how long until the level's element appears (items that exist only once the parent is open)
        n, found_ms = wait_find(lambda: app(pid), name, 3.0)
        step = {"name": name, "found": n is not None, "found_ms": found_ms}
        if n:
            step["before"] = info(n)
            step.update(do(n))
        out["steps"].append(step)
        if not n: break
        time.sleep(0.4)
    out["pointer_after"] = pointer()
    if expect:
        t = time.perf_counter(); hit = None
        while time.perf_counter() - t < 5:
            ap, hit = find_anywhere(expect)
            if hit: break
            time.sleep(0.1)
        out["expect"] = expect; out["expect_seen"] = hit is not None
        out["expect_app"] = safe(ap.get_name) if hit else None
    return out

def cmd_inspect(pid, outp=None):
    a = app(pid); rows = []
    for n, d in walk(a):
        if safe(n.get_role_name) in MENU_ROLES: rows.append(info(n, d))
    if outp: json.dump(rows, open(outp, "w"), indent=1)
    roles = {}
    for r in rows: roles[r["role"]] = roles.get(r["role"], 0) + 1
    return {"menu_like": len(rows), "roles": roles}

def cmd_context(pid, role, name):
    a = app(pid); n = find(a, name, role)
    if not n: return {"error": "not found"}
    out = {"element": info(n), "pointer_before": pointer(), "tries": []}
    def popups():
        c = 0
        for ap in all_apps():
            for m, _ in walk(ap, limit=8):
                if safe(m.get_role_name) in ("popup menu", "menu", "window") and "showing" in st(m) and \
                   any(safe(lambda: m.get_child_at_index(i).get_name(), "") in ("Rename", "Delete", "Insert...", "Insert…") for i in range(min(safe(m.get_child_count, 0) or 0, 40))):
                    c += 1
        return c
    out["popups_before"] = popups()
    for i, x in enumerate(actions(n)):
        if any(k in x["name"].lower() for k in ("menu", "context", "popup", "showmenu")):
            r = safe(lambda: Atspi.Action.do_action(n.get_action_iface(), i), "exception")
            time.sleep(1); out["tries"].append({"action": x["name"], "ret": str(r), "popups_after": popups()})
    out["pointer_after"] = pointer()
    return out

def cmd_combo(pid, name, item):
    a = app(pid); c = find(a, name, "combo box") or find(a, name)
    if not c: return {"error": "combo not found"}
    out = {"combo": info(c), "pointer_before": pointer()}
    # Route A: Selection interface on the combo (or its list child): select the child named ITEM
    sel_ok = None
    for n, _ in walk(c, limit=4):
        s = safe(n.get_selection_iface)
        if not s: continue
        for i in range(safe(n.get_child_count, 0) or 0):
            ch = safe(lambda: n.get_child_at_index(i))
            if ch and safe(ch.get_name) == item:
                t = time.perf_counter(); sel_ok = safe(lambda: Atspi.Selection.select_child(s, i), "exception")
                out["selection"] = {"on": safe(n.get_role_name), "index": i, "ret": str(sel_ok), "ms": round((time.perf_counter() - t) * 1000, 1)}
                break
        if sel_ok is not None: break
    if sel_ok is None: out["selection"] = "no Selection interface holding a child with that name"
    time.sleep(0.5); out["combo_after_selection"] = safe(c.get_name)
    out["pointer_after"] = pointer()
    return out

def cmd_focus(pid, name):
    a = app(pid); n = find(a, name)
    if not n: return {"error": "not found"}
    comp = safe(n.get_component_iface)
    t = time.perf_counter(); r = safe(lambda: Atspi.Component.grab_focus(comp), "exception") if comp else "no Component"
    ms = round((time.perf_counter() - t) * 1000, 1); time.sleep(0.4)
    return {"ret": str(r), "ms": ms, "focused_after": "focused" in st(n), "pointer": pointer()}

def cmd_default(pid):
    out = []
    for ap in ([app(pid)] + [x for x in all_apps() if safe(x.get_process_id) != pid]):
        for n, _ in walk(ap):
            if safe(n.get_role_name) in ("push button", "button") and "is-default" in st(n):
                out.append({"app": safe(ap.get_name), "name": safe(n.get_name), "showing": "showing" in st(n)})
    return {"default_buttons": out}

def cmd_shortcuts(pid, outp, open_first):
    a = app(pid); rows = []
    tops = []
    if open_first:
        bar = next((n for n, _ in walk(a) if safe(n.get_role_name) == "menu bar"), None)
        tops = [safe(lambda i=i: bar.get_child_at_index(i)) for i in range(safe(bar.get_child_count, 0))] if bar else []
    def harvest(tag):
        for n, d in walk(a, big=2000):
            if safe(n.get_role_name) in ("menu item", "check menu item", "radio menu item", "menu"):
                r = info(n, d); r["while"] = tag; rows.append(r)
    harvest("closed")
    for t in tops:
        nm = safe(t.get_name, ""); do(t); time.sleep(0.8); harvest("open:" + nm); do(t); time.sleep(0.4)
    json.dump(rows, open(outp, "w"), indent=1)
    return {"rows": len(rows), "tops": [safe(t.get_name) for t in tops]}

def main():
    Atspi.init(); c, args = sys.argv[1], sys.argv[2:]
    if c == "apps": r = [{"name": safe(a.get_name), "pid": safe(a.get_process_id)} for a in all_apps()]
    elif c == "inspect": r = cmd_inspect(int(args[0]), args[1] if len(args) > 1 else None)
    elif c == "menu":
        exp = None
        if "--expect" in args: i = args.index("--expect"); exp = args[i + 1]; args = args[:i] + args[i + 2:]
        r = cmd_menu(int(args[0]), args[1:], exp)
    elif c == "context": r = cmd_context(int(args[0]), args[1], args[2])
    elif c == "combo": r = cmd_combo(int(args[0]), args[1], args[2])
    elif c == "focus": r = cmd_focus(int(args[0]), args[1])
    elif c == "default": r = cmd_default(int(args[0]))
    elif c == "press":
        n = find(app(int(args[0])), args[1], args[2] if len(args) > 2 else None)
        r = do(n) if n else {"error": "not found"}
    elif c == "pressidx":      # the IDX-th SHOWING element of ROLE (for nameless menu items)
        a = app(int(args[0])); hits = [n for n, _ in walk(a) if safe(n.get_role_name) == args[1] and "showing" in st(n)]
        i = int(args[2]); r = do(hits[i]) if len(hits) > i else {"error": f"only {len(hits)} showing"}
    elif c == "shortcuts": r = cmd_shortcuts(int(args[0]), args[1], "--open" in args)
    else: r = {"error": "unknown command"}
    print(json.dumps(r, ensure_ascii=False))

if __name__ == "__main__": main()
