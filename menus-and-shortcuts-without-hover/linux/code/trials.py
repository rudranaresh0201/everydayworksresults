#!/usr/bin/python3
"""One trial of one target. Runs inside a private display (xs run N), prints one JSON line.
  trials.py TARGET TRIAL PID [ARG]

Every trial records:
  pointer_before / pointer_after   xdotool getmouselocation (nothing here moves it)
  present_before                   was the item to choose already in the tree before anything was opened?
  opened / chosen / result         each step, and the result checked from OUTSIDE the tree where possible
                                   (the test app's own log, a file on disk, the clipboard, gsettings)
  open_ms / result_ms              CLOCK: perf_counter from the DoAction call that opens (or presses)
                                   to the moment the next element / the result is seen (polled every 50 ms)
  method                           which action / interface did it
A press that opens a modal dialog is sent from a CHILD process (its own D-Bus connection) while this
process watches: the process that sent it cannot read the app while the dialog is open (target modal-sameconn).
Each trial ends by putting the app back (closing the dialog by its Cancel button, choosing the old value, ...)."""
import gi, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msh
from msh import safe, st, actions, do, find, walk, app, all_apps, pointer
from gi.repository import Atspi

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET, TRIAL, PID = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ARG = sys.argv[4] if len(sys.argv) > 4 else None
R = {"target": TARGET, "trial": TRIAL}

def wait(fn, timeout=5.0, step=0.05):
    """Poll fn() until truthy. CLOCK: returns (value, ms since the call)."""
    t = time.perf_counter()
    while True:
        v = safe(fn)
        if v: return v, round((time.perf_counter() - t) * 1000)
        if time.perf_counter() - t > timeout: return None, None
        time.sleep(step)
def showing(n): return n is not None and "showing" in st(n)
BUTTON = ("push button", "button")
def role_is(n, role):
    r = safe(n.get_role_name)
    return r in BUTTON if role in BUTTON else r == role
def find_showing(root, name, role=None, sub=False):
    for n, _ in walk(root, big=3000):
        nm = safe(n.get_name, "") or ""
        if role and not role_is(n, role): continue
        if (nm == name or (sub and nm.startswith(name))) and showing(n): return n
def dialog_anywhere(name, roles=("dialog", "file chooser", "frame", "window", "alert")):
    for a in all_apps():
        for n, d in walk(a, limit=4):
            if safe(n.get_role_name) in roles and safe(n.get_name) == name and showing(n): return n
def press_named(root, name, role="push button"):
    n = find_showing(root, name, role)
    return do(n) if n else {"ok": False, "why": f"{name} not found"}
def log_lines(path):
    try: return open(path).read().splitlines()
    except Exception: return []
def new_log_since(path, k, text):
    return any(text in l for l in log_lines(path)[k:])
def act_by_name(n, name):
    acts = [x["name"] for x in actions(n)]
    if name not in acts: return {"ok": False, "why": f"no action {name}", "has": acts}
    t = time.perf_counter(); r = safe(lambda: Atspi.Action.do_action(n.get_action_iface(), acts.index(name)), "exception")
    return {"ok": r is True, "action": name, "ret": str(r), "ms": round((time.perf_counter() - t) * 1000, 1)}

# ---------------------------------------------------------------- menu bar routes (GTK 3, Qt, LibreOffice)
def menu_route(path, result_fn, cleanup=None, blocking_last=False):
    """Open each level of PATH by DoAction, press the last. result_fn() -> truthy when the effect is seen."""
    pre = open_menus()
    if pre:   # a menu left open by the previous trial: close it first (recorded)
        R["pre_reset"] = {"open": pre, "do": do(find(app(PID), path[0]))}; time.sleep(0.5)
    a = app(PID)
    last = path[-1]
    R["present_before"] = find(a, last) is not None
    R["showing_before"] = showing(find(a, last))
    R["steps"] = []
    for i, name in enumerate(path):
        n, ms = wait(lambda: find_showing(app(PID), name) if i else find(app(PID), name), 3)
        step = {"name": name, "found_ms": ms, "found": n is not None}
        if not n: R["steps"].append(step); break
        if i == len(path) - 1 and blocking_last:
            # the press may block until a modal dialog closes: run it in a child process and watch
            child = subprocess.Popen([sys.executable, f"{HERE}/msh.py", "press", str(PID), name, safe(n.get_role_name)],
                                     stdout=subprocess.PIPE, text=True)
            t0 = time.perf_counter()
            v, ms2 = wait(result_fn, 20)
            step["result_ms"] = ms2; R["result"] = bool(v)
            if cleanup: R["cleanup"] = cleanup()
            out = child.communicate(timeout=40)[0]
            step["press_returned_after_ms"] = round((time.perf_counter() - t0) * 1000)
            step["press"] = json.loads(out) if out.strip() else None
            R["steps"].append(step); break
        t0 = time.perf_counter(); step.update(do(n)); R["steps"].append(step)
        if i == len(path) - 1:
            v, ms2 = wait(result_fn, 20); step["result_ms"] = ms2; R["result"] = bool(v)
            if cleanup: R["cleanup"] = cleanup()
    R["opened"] = all(s.get("found") for s in R["steps"][1:]) and len(R["steps"]) == len(path)
    R.setdefault("result", False)
    time.sleep(0.5)
    R["menu_left_open"] = open_menus()
    if R["menu_left_open"]:
        top = find(app(PID), path[0])
        R["reset"] = do(top) if top else "top not found"; time.sleep(0.5)
        R["menu_open_after_reset"] = open_menus()
def open_menus():
    """Menus / popup menus currently SHOWING whose items include a showing menu item (a menu that is open)."""
    out = []
    for n, d in walk(app(PID), big=3000):
        if safe(n.get_role_name) in ("popup menu", "menu") and showing(n):
            kids = [safe(lambda i=i: n.get_child_at_index(i)) for i in range(min(safe(n.get_child_count, 0) or 0, 60))]
            if any(k is not None and safe(k.get_role_name) in ("menu item", "check menu item", "radio menu item", "menu") and showing(k) for k in kids):
                out.append(f"{safe(n.get_role_name)}:{safe(n.get_name, '')}@{d}")
    return out

def cancel_dialog(name):
    def f():
        d, _ = wait(lambda: dialog_anywhere(name), 5)
        if not d: return "dialog not found"
        r = press_named(d, "Cancel") if find_showing(d, "Cancel", "push button") else press_named(d, "_Cancel")
        gone, ms = wait(lambda: not dialog_anywhere(name), 5)
        return {"press": r, "closed": bool(gone), "ms": ms}
    return f

def t_testapp_saveas(log):
    k = len(log_lines(log))
    menu_route(["File", "Save As…"], lambda: dialog_anywhere("Save File"), cancel_dialog("Save File"), blocking_last=True)
    R["app_log_saw"] = new_log_since(log, k, "menu Save As")
def t_testapp_recent(log, item):
    k = len(log_lines(log))
    menu_route(["File", "Open Recent", item], lambda: new_log_since(log, k, "menu " + item))

# ---------------------------------------------------------------- combo boxes
def t_combo(name_now, to, log=None, check=None):
    """Route 1: Selection.select_child on the element that holds the items.
       Route 2 (if 1 fails): DoAction on the combo to open it, then DoAction on the item."""
    a = app(PID)
    c = find(a, name_now, "combo box") or next((n for n, _ in walk(a) if safe(n.get_role_name) == "combo box"), None)
    R["combo_name_before"] = safe(c.get_name) if c else None
    R["present_before"] = c is not None and any(safe(n.get_name) == to for n, _ in walk(c, limit=4))
    k = len(log_lines(log)) if log else 0
    seen = (lambda: new_log_since(log, k, "combo " + to)) if log else check
    # route 1
    holder = None
    for n, _ in walk(c, limit=4):
        if safe(n.get_selection_iface) and any(safe(lambda i=i: n.get_child_at_index(i).get_name()) == to for i in range(safe(n.get_child_count, 0) or 0)):
            holder = n; break
    if holder:
        idx = next(i for i in range(holder.get_child_count()) if safe(lambda: holder.get_child_at_index(i).get_name()) == to)
        t = time.perf_counter(); r = safe(lambda: Atspi.Selection.select_child(holder.get_selection_iface(), idx), "exception")
        R["route1"] = {"on": safe(holder.get_role_name), "ret": str(r), "ms": round((time.perf_counter() - t) * 1000, 1)}
        v, ms = wait(seen, 3); R["route1"]["result"] = bool(v); R["route1"]["result_ms"] = ms
    else:
        R["route1"] = {"why": "no Selection holder with that item"}
    if not R["route1"].get("result"):
        c = find(app(PID), name_now, "combo box") or next((n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "combo box"), c)
        o = do(c, ("press", "open", "show menu", "click")); R["route2"] = {"open": o}
        it, ms = wait(lambda: find_showing(app(PID), to, None), 3)
        R["route2"]["item_showing_ms"] = ms
        if it:
            R["route2"]["choose"] = do(it, ("click", "select", "press", "toggle"))
            v, ms = wait(seen, 3); R["route2"]["result"] = bool(v); R["route2"]["result_ms"] = ms
    R["result"] = bool(R["route1"].get("result") or R.get("route2", {}).get("result"))
    R["method"] = "Selection" if R["route1"].get("result") else ("DoAction open + item" if R["result"] else "none")

# ---------------------------------------------------------------- context menus
def t_context_structural(name, role=None):
    """Which actions does the right-click target offer at all? A context menu needs one that opens it."""
    n = find(app(PID), name, role)
    R["element"] = msh.info(n) if n else None
    acts = [x["name"] for x in actions(n)] if n else []
    R["menu_like_actions"] = [x for x in acts if any(k in x.lower() for k in ("menu", "context", "popup"))]
    R["opened"] = False; R["result"] = False

def gtk_clipboard():
    gi.require_version("Gtk", "3.0"); from gi.repository import Gtk, Gdk
    return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()

# ---------------------------------------------------------------- main
def main():
    Atspi.init()
    R["pointer_before"] = pointer()
    t = TARGET
    if t in ("gtk3-saveas", "qt-saveas"): t_testapp_saveas(ARG)
    elif t in ("gtk3-recent", "qt-recent"): t_testapp_recent(ARG, "a.txt" if TRIAL % 2 else "b.txt")
    elif t in ("gtk3-combo", "qt-combo"):
        c = next((n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "combo box"), None)
        cur = safe(c.get_name, "Travel") if c else "Travel"
        to = "Meals" if cur != "Meals" else "Office"
        t_combo(cur, to, ARG)
        R["combo_after"] = safe(next((n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "combo box")).get_name)
        R["popup_left_open"] = [x for x in open_menus()] + [safe(n.get_role_name) for n, _ in walk(app(PID))
                                if safe(n.get_role_name) == "list" and showing(n)]
        if R["popup_left_open"]:   # close it again the same way it was opened
            c = next((n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "combo box"))
            R["reset"] = do(c, ("press", "show menu", "click"))
    elif t in ("gtk3-context", "qt-context"): t_context_structural("report.txt")
    elif t == "lo-format-cells":
        menu_route(["Format", "Cells..."], lambda: dialog_anywhere("Format Cells"), cancel_dialog("Format Cells"), blocking_last=True)
    elif t == "lo-insert-cells":
        menu_route(["Sheet", "Insert Cells..."], lambda: dialog_anywhere("Insert Cells"), cancel_dialog("Insert Cells"), blocking_last=True)
    elif t == "lo-cell-context":
        a = app(PID); tb = next(n for n, d in walk(a) if safe(n.get_role_name) == "table")
        c = Atspi.Table.get_accessible_at(tb.get_table_iface(), 0, 0)
        R["element"] = msh.info(c); R["menu_like_actions"] = [x["name"] for x in actions(c)]
        R["opened"] = False; R["result"] = False
    elif t == "editor-saveas": t_editor_saveas()
    elif t in ("naut-rename-context", "naut-rename-direct"): t_naut_rename(t.endswith("context"))
    elif t == "code-recent": t_code_recent()
    elif t == "code-context": t_code_context()
    elif t == "chrome-select":
        cur = safe(lambda: find(app(PID), "Category", "combo box") and "Category")
        to = "Meals" if chrome_select_value() != "Meals" else "Travel"
        R["value_before"] = chrome_select_value()
        t_combo("Category", to, check=lambda: chrome_select_value() == to)
        time.sleep(0.5)
        c = find(chrome_doc("Habit test form"), "Category", "combo box")
        R["popup_left_open"] = "expanded" in st(c) or any(safe(n.get_role_name) == "menu" and showing(n) for n, _ in walk(c, limit=2))
        if R["popup_left_open"]: R["reset"] = do(c, ("open",)); time.sleep(0.4); R["open_after_reset"] = "expanded" in st(c)
    elif t == "chrome-context": t_chrome_context()
    elif t == "chrome-hover": t_chrome_hover()
    elif t == "settings-dropdown": t_settings_dropdown()
    elif t == "returntab": t_returntab()
    elif t == "modal-sameconn": t_modal_sameconn()
    elif t == "dialog-default": t_dialog_default()
    else: R["error"] = "unknown target"
    R["pointer_after"] = pointer()
    R["pointer_moved"] = R["pointer_before"] != R["pointer_after"]
    print(json.dumps(R, ensure_ascii=False))

# ---------------------------------------------------------------- GNOME Text Editor (GTK 4 popover, nameless items)
def t_editor_saveas():
    a = app(PID); mm = find(a, "Main Menu", "toggle button")
    before = [n for n, _ in walk(a) if safe(n.get_role_name) == "menu item"]
    R["present_before"] = len(before) > 0; R["menu_items_before"] = len(before)
    t0 = time.perf_counter(); R["open"] = do(mm)
    items, ms = wait(lambda: [n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "menu item" and showing(n)] or None, 3)
    R["open_ms"] = ms; R["opened"] = bool(items)
    if not items: R["result"] = False; return
    R["item_names"] = [safe(n.get_name, "") for n in items]
    R["item_keys"] = [[x["key"] for x in actions(n)] for n in items]
    # The items have no names, but each reports its shortcut ("A;;Shift+Control+S"): pick Save As BY ITS SHORTCUT.
    # (The first run picked position 1 counting from 0, which is Save, not Save As: see data/menus-run1-editor-wrong-index.)
    idx = next((i for i, k in enumerate(R["item_keys"]) if any(x.endswith(";Shift+Control+S") for x in k)), None)
    R["picked_index_by_shortcut"] = idx
    ch = subprocess.run([sys.executable, f"{HERE}/msh.py", "pressidx", str(PID), "menu item", str(idx)], capture_output=True, text=True, timeout=40)
    R["choose"] = json.loads(ch.stdout) if ch.stdout.strip() else ch.stderr[-300:]
    R["method"] = "DoAction on Main Menu, then the nameless menu item whose key binding is Shift+Control+S"
    v, ms = wait(lambda: dialog_anywhere("Save a File") or dialog_anywhere("Save File") or dialog_anywhere("Save As"), 10)
    R["result"] = bool(v); R["result_ms"] = ms
    if v:
        R["dialog_app"] = safe(lambda: v.get_application().get_name())
        R["cleanup"] = cancel_dialog(safe(v.get_name))()

# ---------------------------------------------------------------- Files: right-click a file -> Rename
def t_naut_rename(via_menu):
    docs = os.path.expanduser("~/Documents")
    old = next((f for f in ("report.txt", "report-renamed.txt") if os.path.exists(f"{docs}/{f}")), None)
    new = "report-renamed.txt" if old == "report.txt" else "report.txt"
    R["rename"] = [old, new]
    a = app(PID)
    tb = find(a, "Content View", "table")
    cell, _ = wait(lambda: find(app(PID), old + ". File", None) or find(app(PID), old, "table cell", sub=True), 5)
    R["present_before"] = False   # the Rename item: is it in the tree before the menu opens?
    if not cell: R["error"] = "file cell not found"; R["result"] = False; return
    idx = safe(cell.get_index_in_parent)
    holder = safe(cell.get_parent)
    R["select"] = str(safe(lambda: Atspi.Selection.select_child(holder.get_selection_iface(), idx), "exception"))
    fr, _ = wait(lambda: next((n for n, d in walk(app(PID), limit=3) if safe(n.get_role_name) == "frame"), None), 2)
    if via_menu:
        R["present_before"] = any(safe(n.get_role_name) == "menu item" and showing(n) for n, _ in walk(app(PID)))
        R["open"] = act_by_name(fr, "view.popup-menu")
        items, ms = wait(lambda: [n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "menu item" and showing(n)] or None, 3)
        R["open_ms"] = ms; R["opened"] = bool(items)
        if not items: R["result"] = False; return
        R["n_items"] = len(items); R["item_names"] = [safe(n.get_name, "") for n in items]
        R["choose"] = do(items[6])                 # 7th = Rename… (read off the picture of the open menu)
        R["method"] = "Selection.select_child + action view.popup-menu + menu item by POSITION"
    else:
        R["opened"] = None
        R["choose"] = act_by_name(fr, "view.rename")
        R["method"] = "Selection.select_child + action view.rename (no menu at all)"
    # the rename popover: a text field holding the old name, and a Rename button
    ent, ms = wait(lambda: next((n for n, _ in walk(app(PID)) if safe(n.get_role_name) in ("text", "entry")
                                  and showing(n) and safe(lambda: n.get_text_iface()) and
                                  old.split(".")[0] in (msh_text(n) or "")), None), 4)
    R["rename_field_ms"] = ms
    if not ent: R["result"] = False; return
    et = ent.get_editable_text_iface()
    R["settext"] = str(safe(lambda: Atspi.EditableText.set_text_contents(et, new), "exception"))
    b = find_showing(app(PID), "Rename", "push button") or find_showing(app(PID), "_Rename", "push button")
    R["confirm"] = do(b) if b else {"ok": False, "why": "no Rename button"}
    v, ms = wait(lambda: os.path.exists(f"{docs}/{new}") and not os.path.exists(f"{docs}/{old}"), 5)
    R["result"] = bool(v); R["result_ms"] = ms
def msh_text(n):
    t = n.get_text_iface(); return Atspi.Text.get_text(t, 0, Atspi.Text.get_character_count(t))

# ---------------------------------------------------------------- VS Code: File -> Open Recent -> ~/other.txt
def code_tab(name):
    for n, _ in walk(app(PID)):
        if safe(n.get_role_name) == "page tab" and (safe(n.get_name, "") or "").startswith(name) and showing(n): return n
def code_item(name):
    for n, _ in walk(app(PID)):
        if safe(n.get_role_name) in ("menu item", "check menu item") and showing(n) or safe(n.get_role_name) == "menu item":
            nm = safe(n.get_name, "") or ""
            if nm == name or nm.startswith(name + " "): return n
def code_open_menu(path):
    steps = []
    for i, name in enumerate(path):
        n, ms = wait(lambda: code_item(name), 3)
        s = {"name": name, "found": n is not None, "found_ms": ms}
        if n: s.update(do(n, ("select", "click", "press")))
        steps.append(s)
        if not n: break
        time.sleep(0.3)
    return steps
def t_code_recent():
    # reset: close the editor through File -> Close Editor (itself a menu route), confirm the tab is gone
    R["reset_steps"] = code_open_menu(["File", "Close Editor"])
    gone, _ = wait(lambda: not code_tab("other.txt"), 4); R["reset_ok"] = bool(gone)
    R["present_before"] = code_item("~/other.txt") is not None
    R["steps"] = code_open_menu(["File", "Open Recent", "~/other.txt"])
    R["opened"] = all(s["found"] for s in R["steps"])
    v, ms = wait(lambda: code_tab("other.txt"), 5); R["result"] = bool(v); R["result_ms"] = ms
    R["method"] = "action 'select' on each level (Chromium); items matched by name prefix (name = label + shortcut)"

# ---------------------------------------------------------------- VS Code: showContextMenu on the editor -> Copy
def t_code_context():
    ed = None
    for n, _ in walk(app(PID)):
        if safe(n.get_role_name) in ("entry", "text") and "editable" in st(n) and showing(n): ed = n; break
    if not ed: R["error"] = "editor text area not found"; R["result"] = False; return
    R["element"] = {"role": safe(ed.get_role_name), "name": (safe(ed.get_name, "") or "")[:40]}
    R["present_before"] = code_item("Copy") is not None
    R["open"] = act_by_name(ed, "showContextMenu")
    it, ms = wait(lambda: code_item("Copy"), 3); R["open_ms"] = ms; R["opened"] = bool(it)
    if not it: R["result"] = False; return
    R["menu_names_sample"] = sorted({(safe(n.get_name, "") or "") for n, _ in walk(app(PID)) if safe(n.get_role_name) == "menu item" and showing(n)})[:12]
    R["choose"] = do(it, ("select", "click", "press"))
    v, ms = wait(lambda: (gtk_clipboard() or "").strip() == "b", 3)   # other.txt holds one line "b"; empty selection copies the line
    R["result"] = bool(v); R["result_ms"] = ms
    R["method"] = "action showContextMenu on the editor, then 'select' on Copy"

# ---------------------------------------------------------------- Chrome
def chrome_doc(title):
    for n, _ in walk(app(PID)):
        if safe(n.get_role_name) == "document web" and safe(n.get_name) == title: return n
def chrome_select_value():
    c = find(chrome_doc("Habit test form"), "Category", "combo box")
    for n, _ in walk(c, limit=3):
        if safe(n.get_role_name) == "menu item" and "selected" in st(n): return safe(n.get_name)
def t_chrome_context():
    doc = chrome_doc("Hover menu test"); link = find(doc, "About us", "link")
    tabs0 = len([n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "page tab"])
    R["present_before"] = find(app(PID), "Open link in new tab", None) is not None
    R["open"] = act_by_name(link, "showContextMenu")
    it, ms = wait(lambda: find_showing(app(PID), "Open link in new tab", None), 3); R["open_ms"] = ms; R["opened"] = bool(it)
    if not it:
        R["result"] = False
        R["showing_menus"] = [safe(n.get_name) for n, _ in walk(app(PID)) if safe(n.get_role_name) in ("menu item", "popup menu") and showing(n)][:15]
        return
    R["item"] = msh.info(it)
    R["choose"] = do(it, ("press", "click", "doDefault", "select"))
    v, ms = wait(lambda: len([n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "page tab"]) > tabs0, 4)
    R["result"] = bool(v); R["result_ms"] = ms
    # put back: close the new (rightmost) tab with its Close button
    tabs = [n for n, _ in walk(app(PID)) if safe(n.get_role_name) == "page tab"]
    if v and len(tabs) > tabs0:
        cb = find(tabs[-1], "Close", "button"); R["cleanup"] = do(cb) if cb else "no close button"
    R["method"] = "action showContextMenu on the link, then the native menu item"
def t_chrome_hover():
    doc = chrome_doc("Hover menu test")
    pres = {nm: (lambda n: None if n is None else {"showing": showing(n), "actions": [x["name"] for x in actions(n)]})(find(doc, nm, "link"))
            for nm in ("History", "Our team", "Lab", "Papers", "Apply now", "Fees")}
    R["present_before"] = pres
    R["head_actions"] = {nm: [x["name"] for x in actions(find(doc, nm, "link"))] for nm in ("About us", "Research", "Admissions")}
    target = "Lab" if TRIAL % 2 else "Papers"
    n = find(doc, target, "link")
    R["choose"] = act_by_name(n, "jump") if n else {"ok": False, "why": "not in tree"}
    v, ms = wait(lambda: find(chrome_doc("Hover menu test"), "at: #" + target.lower(), None), 3)
    R["result"] = bool(v); R["result_ms"] = ms; R["opened"] = None
    R["method"] = "action 'jump' on the off-screen link, menu never opened"

# ---------------------------------------------------------------- GNOME Settings: Power -> Power Button Behavior
def gs_power_button():
    return subprocess.run(["gsettings", "get", "org.gnome.settings-daemon.plugins.power", "power-button-action"],
                          capture_output=True, text=True).stdout.strip().strip("'")
def t_settings_dropdown():
    a = app(PID)
    row = None
    for n, _ in walk(a):
        if safe(n.get_role_name) == "combo box" and "Power Button" in (safe(n.get_name, "") or ""): row = n; break
    if not row: R["error"] = "Power Button Behavior combo not found"; R["result"] = False; return
    R["element"] = {"role": "combo box", "name": safe(row.get_name), "actions": [x["name"] for x in actions(row)],
                    "selection_iface": safe(row.get_selection_iface) is not None, "children": safe(row.get_child_count)}
    before = gs_power_button(); R["gsettings_before"] = before
    labels = {"suspend": "Suspend", "interactive": "Power Off", "nothing": "Nothing", "hibernate": "Hibernate"}
    want_key = "nothing" if before != "nothing" else "suspend"
    to = labels[want_key]
    R["present_before"] = any(safe(n.get_name) == to for n, _ in walk(row, limit=5))
    # route 1: Selection on the row or a descendant holding the option
    t_combo_generic(row, to, lambda: gs_power_button() == want_key)
def t_combo_generic(c, to, seen):
    holder = None
    for n, _ in walk(c, limit=5):
        if safe(n.get_selection_iface) and any(safe(lambda i=i: n.get_child_at_index(i).get_name()) == to for i in range(safe(n.get_child_count, 0) or 0)):
            holder = n; break
    if holder:
        idx = next(i for i in range(holder.get_child_count()) if safe(lambda: holder.get_child_at_index(i).get_name()) == to)
        r = safe(lambda: Atspi.Selection.select_child(holder.get_selection_iface(), idx), "exception")
        v, ms = wait(seen, 3); R["route1"] = {"ret": str(r), "result": bool(v), "result_ms": ms}
    else: R["route1"] = {"why": "no Selection holder"}
    if not R["route1"].get("result"):
        R["route2"] = {"open": do(c, ("press", "activate", "click", "open"))}
        it, ms = wait(lambda: find_showing(app(PID), to, None), 3); R["route2"]["item_showing_ms"] = ms
        if not it:
            R["route2"]["showing_after_open"] = [(safe(n.get_role_name), safe(n.get_name)) for n, _ in walk(app(PID))
                                                 if safe(n.get_role_name) in ("list item", "menu item", "label", "popup menu", "list") and showing(n)
                                                 and (safe(n.get_name, "") or "") in ("Suspend", "Power Off", "Nothing", "Hibernate", "")][:12]
        if it:
            R["route2"]["choose"] = do(it, ("click", "select", "press", "activate", "toggle"))
            v, ms = wait(seen, 3); R["route2"]["result"] = bool(v); R["route2"]["result_ms"] = ms
    R["result"] = bool(R["route1"].get("result") or R.get("route2", {}).get("result"))
    R["opened"] = R["result"] or bool(R.get("route2", {}).get("item_showing_ms"))

# ---------------------------------------------------------------- Task 5: Return -> default button, Tab -> next field
def t_returntab():
    """ARG = test-app log (GTK 3 / Qt). Second field gets focus by grab_focus; OK is found by the DEFAULT state and pressed."""
    log = ARG; k = len(log_lines(log))
    a = app(PID)
    first = find(a, "First"); second = find(a, "Second")
    tgt = second if TRIAL % 2 else first; nm = "Second" if TRIAL % 2 else "First"
    t = time.perf_counter(); r = safe(lambda: Atspi.Component.grab_focus(tgt.get_component_iface()), "exception")
    R["grab_focus"] = {"field": nm, "ret": str(r), "ms": round((time.perf_counter() - t) * 1000, 1)}
    v, ms = wait(lambda: "focused" in st(tgt) and new_log_since(log, k, "focus " + nm), 3)
    R["focus_moved"] = bool(v); R["focus_ms"] = ms
    defaults = [n for n, _ in walk(app(PID)) if safe(n.get_role_name) in BUTTON and "is-default" in st(n)]
    R["default_buttons"] = [safe(n.get_name) for n in defaults]
    if defaults:
        k2 = len(log_lines(log)); R["press_default"] = do(defaults[0])
        v, ms = wait(lambda: new_log_since(log, k2, "OK clicked"), 3); R["default_pressed"] = bool(v)
    R["result"] = bool(R["focus_moved"] and R.get("default_pressed"))

# ---------------------------------------------------------------- the process that opened a modal dialog
def t_modal_sameconn():
    """ARG = 'File|Save As…|Save File' (menu path..., dialog name). THIS process presses, then reads the
    app's name every second for 3 s while the dialog is open; a child closes the dialog; read 3 more times.
    CLOCK: each read is timed on its own (perf_counter around get_name + get_child_count)."""
    *path, dlg = ARG.split("|")
    for i, nm in enumerate(path):
        n, _ = wait(lambda: find(app(PID), nm), 3)
        R.setdefault("press", []).append(do(n) if n else "not found"); time.sleep(0.4)
    a = app(PID)
    def read():
        t = time.perf_counter(); nm = safe(a.get_name, None); k = safe(a.get_child_count, None)
        return {"ok": bool(nm) and (k or 0) > 0, "ms": round((time.perf_counter() - t) * 1000)}
    R["during"] = []
    for _ in range(3): time.sleep(1); R["during"].append(read())
    other = subprocess.run([sys.executable, f"{HERE}/msh.py", "apps"], capture_output=True, text=True, timeout=60).stdout
    R["other_process_sees_app"] = str(PID) in other
    # a child process presses Cancel (by name, in the dialog)
    for nm in ("Cancel", "_Cancel"):
        r = subprocess.run([sys.executable, f"{HERE}/msh.py", "press", str(PID), nm], capture_output=True, text=True, timeout=60).stdout
        if '"ok": true' in r: R["closed_by_child"] = True; break
    R["after"] = []
    for _ in range(3): time.sleep(1); R["after"].append(read())
    R["result"] = all(x["ok"] for x in R["during"])

# ---------------------------------------------------------------- Return in a dialog = its default button?
def t_dialog_default():
    """ARG = 'File|Save As…|Save File'. Open the dialog (last press from a child), list buttons with
    IS_DEFAULT inside it, press the first from a child, check the dialog closed (and, for Save, the file)."""
    *path, dlg = ARG.split("|")
    if dialog_anywhere(dlg):   # a dialog left from an earlier trial would be found at once and pressed instead
        R["leftover_closed"] = cancel_dialog(dlg)()
    for nm in path[:-1]:
        n, _ = wait(lambda: find(app(PID), nm), 3); do(n); time.sleep(0.4)
    subprocess.Popen([sys.executable, f"{HERE}/msh.py", "press", str(PID), path[-1]], stdout=subprocess.DEVNULL)
    d, ms = wait(lambda: dialog_anywhere(dlg), 15); R["dialog_ms"] = ms
    if not d: R["result"] = False; R["error"] = "dialog did not appear"; return
    defs = [n for n, _ in walk(d, big=3000) if safe(n.get_role_name) in BUTTON and "is-default" in st(n)]
    R["default_buttons"] = [(safe(n.get_name), showing(n)) for n in defs]
    vis = [n for n in defs if showing(n)]
    if not vis: R["result"] = False; R["cleanup"] = cancel_dialog(dlg)(); return
    nm = safe(vis[0].get_name)
    saved = os.path.expanduser("~/untitled.txt")
    if os.path.exists(saved): os.remove(saved)
    r = subprocess.run([sys.executable, f"{HERE}/msh.py", "press", str(PID), nm, safe(vis[0].get_role_name)], capture_output=True, text=True, timeout=60).stdout
    R["press_default"] = json.loads(r) if r.strip() else None
    gone, ms = wait(lambda: not dialog_anywhere(dlg), 5); R["closed"] = bool(gone); R["close_ms"] = ms
    R["file_written"] = os.path.exists(saved) if "Save" in dlg else None
    if not gone: R["cleanup"] = cancel_dialog(dlg)()
    R["result"] = bool(gone)

if __name__ == "__main__": main()
