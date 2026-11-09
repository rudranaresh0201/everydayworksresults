#!/usr/bin/python3
"""Task 4. Runs inside a private display: shortcuts.py APPNAME PID OUT.json
1. Harvest: every menu item with what the tree says about its shortcut:
   - Action.get_key_binding(i) (AT-SPI's field; GTK/LibreOffice: "mnemonic;mnemonic path;accelerator")
   - the item's name, and child text elements (VS Code puts the shortcut text in the name and a child)
   Menus that only exist while open are opened one top-level menu at a time (DoAction), harvested, closed.
2. Match: for a list of chords whose correct menu item is known (from the app's own menus as drawn
   on screen / the test app's source), find the item(s) the tree says carry that chord.
Never records anything typed; names of menu items only."""
import json, re, sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msh
from msh import safe, st, actions, do, walk, app
from gi.repository import Atspi

ITEM = ("menu item", "check menu item", "radio menu item", "menu")
MODS = {"primary": "Ctrl", "control": "Ctrl", "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "mod1": "Alt",
        "super": "Super", "meta": "Super", "cmd": "Super"}

def norm_key(k):
    k = k.strip().lower()
    return {"return": "enter", "del": "delete", "esc": "escape", "pgup": "pageup", "pgdown": "pagedown"}.get(k, k)
def parse_gtk(acc):
    """'<Primary><Shift>s' -> ('Ctrl+Shift', 's')"""
    mods = sorted(MODS.get(m.lower(), m) for m in re.findall(r"<([^>]+)>", acc))
    key = re.sub(r"<[^>]+>", "", acc)
    return ("+".join(mods), norm_key(key)) if key else None
def parse_plus(txt):
    """'Ctrl+Shift+S' -> ('Ctrl+Shift', 's'); a two-step chord 'Ctrl+K Ctrl+O' -> tuple of both"""
    steps = []
    for part in txt.strip().split(" "):
        if not part: continue
        bits = part.split("+"); key = bits[-1] if bits[-1] else "+"
        mods = sorted(MODS.get(b.lower(), b) for b in bits[:-1])
        steps.append(("+".join(mods), norm_key(key)))
    return steps[0] if len(steps) == 1 else (tuple(steps) if steps else None)

def binding_chords(row):
    """Every chord the tree reports for this item, with where it came from."""
    out = []
    for a in row["actions"]:
        k = a["key"] or ""
        if ";" in k:                                   # GTK / LibreOffice: mnemonic;path;accelerator
            acc = k.split(";")[2] if len(k.split(";")) > 2 else ""
            if acc: out.append(("keybinding-accel", parse_gtk(acc)))
        elif k:                                        # Qt: one string, accelerator OR mnemonic (Alt+x)
            out.append(("keybinding", parse_plus(k)))
    for t in row.get("child_texts", []):              # VS Code: the shortcut drawn as its own text
        if re.match(r"^(Ctrl|Shift|Alt|Super|F\d)", t): out.append(("child-text", parse_plus(t)))
    return [(src, c) for src, c in out if c]

def harvest(pid, open_tops):
    a = app(pid); rows = []
    def take(tag):
        a2 = app(pid)
        for n, d in walk(a2, big=3000):
            if safe(n.get_role_name) not in ITEM: continue
            kids = [safe(lambda i=i: n.get_child_at_index(i)) for i in range(min(safe(n.get_child_count, 0) or 0, 8))]
            texts = []
            for k in kids:
                if k is None or safe(k.get_role_name) in ITEM: continue   # an open submenu's items are not this item's text
                for m, _ in walk(k, limit=2):
                    if safe(m.get_role_name) in ("static", "label") and safe(m.get_name): texts.append(safe(m.get_name))
            rows.append({"while": tag, "role": safe(n.get_role_name), "name": safe(n.get_name, "") or "",
                         "showing": "showing" in st(n), "actions": actions(n), "child_texts": texts, "depth": d})
    take("closed")
    if open_tops:
        bar = next((n for n, _ in walk(a) if safe(n.get_role_name) == "menu bar"), None)
        names = [safe(lambda i=i: bar.get_child_at_index(i).get_name()) for i in range(safe(bar.get_child_count, 0))] if bar else []
        for nm in names:
            t = msh.find(app(pid), nm, "menu item") or msh.find(app(pid), nm)
            if not t: continue
            do(t, ("select", "click", "press", "show menu")); time.sleep(1.2); take("open:" + nm)
            do(t, ("select", "click", "press", "show menu")); time.sleep(0.6)
    # one row per distinct item (an item seen both closed and open counts once, first sighting kept)
    seen, uniq = set(), []
    for r in rows:
        key = (r["role"], r["name"], r["depth"], json.dumps(r["actions"]))
        if key in seen: continue
        seen.add(key); uniq.append(r)
    return uniq

# The chords to test, with the item a person sees carrying them (read off the drawn menu / the test app's source).
TESTS = {
 "gtk3": [("Ctrl", "n", "New"), ("Ctrl", "o", "Open"), ("Ctrl", "s", "Save"), ("Ctrl+Shift", "s", "Save As…"), ("Ctrl", "q", "Quit"),
          ("Ctrl", "z", "Undo"), ("Ctrl+Shift", "z", "Redo"), ("Ctrl", "x", "Cut"), ("Ctrl", "c", "Copy"), ("Ctrl", "v", "Paste"),
          ("Ctrl", "a", "Select All"), ("Ctrl", "f", "Find…"), ("Alt", "e", None)],    # Alt+E opens the Edit menu: no item carries it
 "qt":   [("Ctrl", "n", "New"), ("Ctrl", "o", "Open"), ("Ctrl", "s", "Save"), ("Ctrl+Shift", "s", "Save As…"), ("Ctrl", "q", "Quit"),
          ("Ctrl", "z", "Undo"), ("Ctrl+Shift", "z", "Redo"), ("Ctrl", "x", "Cut"), ("Ctrl", "c", "Copy"), ("Ctrl", "v", "Paste"),
          ("Ctrl", "a", "Select All"), ("Ctrl", "f", "Find…"), ("Alt", "e", None)],
 "lo":   [("Ctrl", "o", "Open..."), ("Ctrl", "s", "Save"), ("Ctrl+Shift", "s", "Save As..."), ("Ctrl", "p", "Print..."),
          ("Ctrl", "z", "Undo"), ("Ctrl", "y", "Redo"), ("Ctrl", "x", "Cut"), ("Ctrl", "c", "Copy"), ("Ctrl", "f", "Find..."),
          ("Ctrl", "h", "Find and Replace..."), ("Ctrl", "1", "Cells..."), ("Ctrl+Shift", "v", "Paste Special..."), ("Ctrl", "q", "Exit LibreOffice")],
 "code": [("Ctrl", "n", "New Text File"), ("Ctrl", "o", "Open File..."), ("Ctrl", "s", "Save"), ("Ctrl+Shift", "s", "Save As..."),
          ("Ctrl", "w", "Close Editor"), ("Ctrl", "q", "Exit"), ("Ctrl", "z", "Undo"), ("Ctrl", "x", "Cut"), ("Ctrl", "c", "Copy"),
          ("Ctrl", "f", "Find"), ("Ctrl", "h", "Replace"), ("Ctrl+Shift", "p", "Command Palette..."),
          (("Ctrl", "k"), ("Ctrl", "o"), "Open Folder...")],
}
def base_name(r):
    nm = r["name"]
    for t in r.get("child_texts", []):              # VS Code: name = label + " " + shortcut
        if t and nm.endswith(" " + t) and len(nm) > len(t): nm = nm[: -len(t) - 1]
    return nm

def match(rows, test):
    if isinstance(test[0], tuple): want, expect = (test[0], test[1]), test[2]
    else: want, expect = (test[0], test[1]), test[2]
    hits = []
    for r in rows:
        for src, c in binding_chords(r):
            if c == want or (isinstance(c, tuple) and c and isinstance(c[0], tuple) and c == want):
                hits.append({"item": base_name(r), "source": src})
    names = sorted({h["item"] for h in hits})
    ok = (names == [expect]) if expect else (names == [])
    return {"chord": want, "expect": expect, "hits": names, "sources": sorted({h["source"] for h in hits}), "correct": ok}

def main():
    Atspi.init()
    appname, pid, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    rows = harvest(pid, appname in ("code",) or "--open" in sys.argv)
    items = [r for r in rows if r["role"] != "menu" or r["actions"]]
    with_binding = [r for r in items if binding_chords(r)]
    res = {"app": appname, "items": len(items), "items_with_chord_in_tree": len(with_binding),
           "by_source": {}, "matches": [match(rows, t) for t in TESTS.get(appname, [])]}
    for r in with_binding:
        for src, _ in binding_chords(r): res["by_source"][src] = res["by_source"].get(src, 0) + 1
    res["matcher_correct"] = sum(m["correct"] for m in res["matches"]); res["matcher_n"] = len(res["matches"])
    json.dump({"summary": res, "rows": rows}, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(res, ensure_ascii=False))

if __name__ == "__main__": main()
