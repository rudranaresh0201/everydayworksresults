"""Driver for menus-and-shortcuts-without-hover on Windows (UI Automation only, no pointer).

  python run_msh.py machine                    versions                                         (safe)
  python run_msh.py inspect <target>           Task 1: the menu's items closed and open, patterns, shortcut fields
  python run_msh.py table [n] [targets...]     Task 3: n trials (default 10) + 1 warm-up per target
  python run_msh.py shortcuts                  Task 4: every menu item of Notepad and LibreOffice Calc, + the matcher
  python run_msh.py returntab                  Task 5: default button in Save As, SetFocus to the next field

Targets: notepad-saveas, calc-format-cells, explorer-rename, calc-cell-insert, vscode-recent,
settings-dropdown, chrome-select, chrome-hover, chrome-context.

Each trial records the pointer before and after (GetCursorPos), whether the item was in the tree
before anything was opened, how it was opened and chosen, and whether the effect was seen from
outside the call (a dialog window, a file renamed, the page's own text, the setting's value).
Output: out/<stage>.jsonl. The run takes the screen: leave the machine alone while it runs.

settings-dropdown changes Taskbar alignment (Settings > Personalization > Taskbar > Taskbar behaviors)
and puts it back after every trial. Chrome and VS Code run with private profiles in this folder.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import wapps as A
import winput as wi
import uia

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
TEST = os.path.join(A.known_folder("Documents"), "msh-test")
os.makedirs(OUT, exist_ok=True)
os.makedirs(TEST, exist_ok=True)
PAGES = os.path.join(HERE, "pages")


def write(stage, row):
    row["stage"] = stage
    row["when"] = time.strftime("%Y-%m-%d %H:%M:%S")
    s = A.tilde(json.dumps(row, ensure_ascii=False, default=str))
    with open(os.path.join(OUT, f"{stage}.jsonl"), "a", encoding="utf-8") as f:
        f.write(s + "\n")
    print(s[:300])


def wait(fn, timeout=5.0, step=0.05):
    t = time.perf_counter()
    while time.perf_counter() - t < timeout:
        v = fn()
        if v:
            return v, round((time.perf_counter() - t) * 1000, 1)
        time.sleep(step)
    return None, None


def pids(images):
    return set(A.running(images))


def new_window(images, title_has, before):
    for h in A.windows():
        if h not in before and A.image(A.pid_of(h)).lower() in [i.lower() for i in images] and title_has.lower() in A.title(h).lower():
            return h
    return None


def dialog_of(images, before, title_res):
    """A new top-level window of the app whose title matches one of the patterns."""
    for h in A.windows():
        if h in before:
            continue
        if A.image(A.pid_of(h)).lower() in [i.lower() for i in images]:
            t = A.title(h)
            if any(re.search(r, t, re.I) for r in title_res):
                return h
    return None


# ---------- the apps -----------------------------------------------------------------------------

def start_notepad():
    if not A.running(["notepad.exe"]):
        subprocess.Popen(["notepad.exe"])
    return A.find_window("Notepad", ["notepad.exe"], 20)


def start_calc():
    lo = A.libreoffice()
    p = os.path.join(TEST, "msh.xlsx")
    if not os.path.exists(p):
        csv = os.path.join(TEST, "msh.csv")
        open(csv, "w").write("a,b\n1,2\n")
        subprocess.run([lo, "--headless", "--convert-to", "xlsx", "--outdir", TEST, csv], timeout=120)
    h = A.find_window("msh.xlsx", ["soffice.bin"], 1)
    if not h:
        subprocess.Popen([lo, "--nologo", "--norestore", p])
        h = A.find_window("msh.xlsx", ["soffice.bin"], 120)  # was 40 s: first start can be slow
    return h


def start_explorer():
    f = os.path.join(TEST, "rename-me.txt")
    if not os.path.exists(f):
        open(f, "w").write("x")
    h = A.find_window("msh-test", ["explorer.exe"], 1)
    if not h:
        subprocess.Popen(["explorer.exe", TEST])
        h = A.find_window("msh-test", ["explorer.exe"], 20)
    return h


def chrome_exe():
    for c in (A.app_path("chrome.exe"), r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if c and os.path.exists(c):
            return c


def start_chrome(page, title):
    h = A.find_window(title, ["chrome.exe"], 1)
    if h:
        return h
    prof = os.path.join(HERE, "chrome-profile")
    url = "file:///" + os.path.join(PAGES, page).replace("\\", "/")
    subprocess.Popen([chrome_exe(), f"--user-data-dir={prof}", "--force-renderer-accessibility", "--no-first-run",
                      "--no-default-browser-check", "--new-window", url])
    return A.find_window(title, ["chrome.exe"], 30)


def start_vscode():
    h = A.find_window("recent.txt", ["code.exe"], 1)  # the test window only; the person's VS Code hosts the Claude terminal
    if h:
        return h
    data = os.path.join(HERE, "vscode-data")
    f = os.path.join(TEST, "recent.txt")
    open(f, "w").write("recent\n")
    subprocess.Popen([A.vscode(), "--user-data-dir", os.path.join(data, "user"), "--extensions-dir", os.path.join(data, "ext"),
                      "--force-renderer-accessibility", "--disable-workspace-trust", "--new-window", f])
    return A.find_window("recent.txt", ["code.exe"], 40)


# ---------- the trials ---------------------------------------------------------------------------

def menu_path(images, path, effect, cleanup, only=None):
    """Open each level with ExpandCollapse (or Invoke), choose the last item, then check the effect.
    only: restrict the search to these pids (the test instance), instead of every process of the image."""
    ps = only or pids(images)
    r = {"path": path, "present_before": uia.present_before(ps, "MenuItem", path[-1]), "steps": []}
    for i, name in enumerate(path):
        e, ms = uia.wait_find(ps if only else ps | pids(images), "MenuItem", name, 5)
        if e is None:
            r.update(opened=i > 0, chosen=False, failed_at=name)
            cleanup()
            return r
        try:
            how = uia.expand(e) if i < len(path) - 1 else uia.invoke(e)
        except Exception as x:  # noqa: BLE001
            r.update(opened=i > 0, chosen=False, failed_at=name, err=uia.hr(x))
            cleanup()
            return r
        r["steps"].append({"name": name, "appeared_ms": ms, "how": how, "info": uia.info(e)})
    r["opened"] = True
    v, ms = wait(effect, 6)
    r.update(chosen=bool(v), effect_ms=ms)
    cleanup()
    return r


def t_notepad_saveas():
    h = start_notepad()
    before = set(A.windows())
    images = ["notepad.exe"]
    found = {}

    def effect():
        found["d"] = dialog_of(images, before, [r"save as"])
        return found["d"]

    def cleanup():
        if found.get("d"):
            A.close(found["d"])
            A.window_gone(found["d"], 5)
    return menu_path(images, ["File", "Save as"], effect, cleanup)


def t_calc_format_cells():
    start_calc()
    before = set(A.windows())
    found = {}

    def effect():
        found["d"] = dialog_of(["soffice.bin"], before, [r"format cells"])
        return found["d"]

    def cleanup():
        if found.get("d"):
            A.close(found["d"])
            A.window_gone(found["d"], 5)
    return menu_path(["soffice.bin"], ["Format", "Cells"], effect, cleanup)


def context_trial(images, target_role, target_name, item_name, effect, cleanup, root_h, only=None):
    ps = only or pids(images)
    r = {"present_before": uia.present_before(ps, "MenuItem", item_name)}
    el = uia.find(uia.from_hwnd(root_h), target_role, target_name)
    if el is None:
        r.update(opened=False, chosen=False, failed_at="target element")
        return r
    r["target_patterns"] = uia.patterns(el)
    how, err = uia.show_context_menu(el)
    r["open_how"], r["open_err"] = how, err
    item = None
    for role in ("MenuItem", "Button"):  # Windows 11's new Explorer menu draws Rename as a button
        item, ms = uia.wait_find(ps if only else pids(images), role, item_name, 3)
        if item is not None:
            r["item_role"], r["appeared_ms"] = role, ms
            break
    if item is None:
        r.update(opened=bool(how), menu_seen=False, chosen=False)
        cleanup()
        return r
    r["opened"] = True
    r["menu_seen"] = True
    try:  # what the opened menu holds (names only), for the findings
        r["menu_items"] = [uia.info(e).get("name") for hh in A.windows() if A.klass(hh) in ("#32768", "Microsoft.UI.Content.PopupWindowSiteBridge") or A.pid_of(hh) in ps
                           for e in uia.all_of(uia.from_hwnd(hh), "MenuItem")][:40]
    except Exception:  # noqa: BLE001
        pass
    try:
        r["item_patterns"] = uia.patterns(item)
        r["choose_how"] = uia.invoke(item)
    except Exception as x:  # noqa: BLE001
        r.update(chosen=False, err=uia.hr(x))
        cleanup()
        return r
    v, ms = wait(effect, 5)
    r.update(chosen=bool(v), effect_ms=ms)
    cleanup()
    return r


def t_explorer_rename():
    h = start_explorer()
    ps = pids(["explorer.exe"])

    def effect():  # rename mode: an Edit appears holding the file's name
        for e in uia.all_of(uia.from_hwnd(h), "Edit"):
            try:
                if "rename-me" in (e.CurrentName or "") or "rename-me" in (uia.pat(e, uia.U.UIA_ValuePatternId, uia.U.IUIAutomationValuePattern).CurrentValue or ""):
                    return True
            except Exception:  # noqa: BLE001
                pass
        return False

    def cleanup():
        A.key_to(h, 0x1B)  # Escape: leaves rename mode without renaming (setup, not part of the measurement)
        time.sleep(0.5)
    # Explorer hides known extensions by default, so the list item is named "rename-me" (found on Windows)
    r = context_trial(["explorer.exe"], "ListItem", "rename-me", "Rename", effect, cleanup, h) | {"explorer_pids": len(ps)}
    return r


def t_calc_cell_insert():
    h = start_calc()
    before = set(A.windows())
    found = {}

    def effect():
        found["d"] = dialog_of(["soffice.bin"], before, [r"insert cells"])
        return found["d"]

    def cleanup():
        if found.get("d"):
            A.close(found["d"])
            A.window_gone(found["d"], 5)
        else:
            try:
                A.key_to(h, 0x1B)  # close the context menu if it is still open (setup, not measured)
            except A.NotInFront:
                pass
    r = None
    for name in ("B2", "A1"):
        r = context_trial(["soffice.bin"], "DataItem", name, "Insert", effect, cleanup, h)
        if r.get("failed_at") != "target element":
            r["cell"] = name
            break
    if r.get("failed_at") == "target element":
        r = context_trial(["soffice.bin"], "Custom", "B2", "Insert", effect, cleanup, h)
    if r.get("failed_at") == "target element":
        # found on Windows: LibreOffice exposes the sheet as an empty Table, no cell elements at all;
        # try the context menu of the sheet itself
        r = context_trial(["soffice.bin"], "Table", "Sheet msh", "Insert", effect, cleanup, h)
        r["cell"] = "whole sheet (cells are not in the tree)"
        r["cells_in_tree"] = False
    return r


def t_vscode_recent():
    h = start_vscode()
    images = ["code.exe"]

    def effect():  # "More..." opens the quick pick of recent items
        for e in uia.all_of(uia.from_hwnd(h), "ListItem"):
            try:
                if "recent.txt" in (e.CurrentName or ""):
                    return True
            except Exception:  # noqa: BLE001
                pass
        return False

    def cleanup():
        A.key_to(h, 0x1B)
        time.sleep(0.4)
    # only the test instance's window: the person's own VS Code (which hosts the Claude terminal) is never searched
    return menu_path(images, ["File", "Open Recent", "More"], effect, cleanup, only={A.pid_of(h)})


def t_settings_dropdown():
    subprocess.Popen(["explorer.exe", "ms-settings:taskbar"])
    h = A.find_window("Settings", None, 20)
    time.sleep(2)
    root = uia.from_hwnd(h)
    combo = None
    for e in uia.all_of(root, "ComboBox"):
        try:
            if "alignment" in (e.CurrentName or "").lower():
                combo = e
                break
        except Exception:  # noqa: BLE001
            pass
    if combo is None:
        # Taskbar behaviors is a collapsed section; expand it first
        g = uia.find(root, "Group", "Taskbar behaviors") or uia.find(root, "Button", "Taskbar behaviors")
        if g:
            uia.expand(g)
            time.sleep(1)
            for e in uia.all_of(uia.from_hwnd(h), "ComboBox"):
                if "alignment" in (e.CurrentName or "").lower():
                    combo = e
                    break
    if combo is None:
        return {"opened": False, "chosen": False, "failed_at": "Taskbar alignment combo"}
    sel = uia.pat(combo, uia.U.UIA_SelectionPatternId, uia.U.IUIAutomationSelectionPattern)

    def current():
        try:
            arr = sel.GetCurrentSelection()
            return arr.GetElement(0).CurrentName if arr.Length else None
        except Exception:  # noqa: BLE001
            v = uia.pat(combo, uia.U.UIA_ValuePatternId, uia.U.IUIAutomationValuePattern)
            return v.CurrentValue if v else None
    was = current()
    to = "Left" if was != "Left" else "Center"
    r = {"value_before": was, "present_before": uia.present_before({A.pid_of(h)}, "ListItem", to)}
    r["select_without_open"] = None
    item = uia.find(combo, "ListItem", to)
    if item is not None:  # the spec's first choice: Select without opening
        try:
            uia.select(item)
            time.sleep(0.8)
            r["select_without_open"] = current() == to
        except Exception as x:  # noqa: BLE001
            r["select_without_open_err"] = uia.hr(x)
    if not r["select_without_open"]:
        r["open_how"] = uia.expand(combo)
        item, ms = wait(lambda: uia.find(combo, "ListItem", to) or uia.find(uia.from_hwnd(h), "ListItem", to), 3)
        r["appeared_ms"] = ms
        if item is not None:
            r["choose_how"] = uia.select(item) or uia.invoke(item)
        uia.collapse(combo)
    v, ms = wait(lambda: current() == to, 4)
    r.update(opened=True, chosen=bool(v), effect_ms=ms, value_after=current())
    # put it back
    back = uia.find(combo, "ListItem", was)
    if back is None:
        uia.expand(combo)
        back, _ = wait(lambda: uia.find(uia.from_hwnd(h), "ListItem", was), 3)
    if back is not None:
        uia.select(back) or uia.invoke(back)
    uia.collapse(combo)
    time.sleep(0.8)
    r["restored"] = current() == was
    return r


def chrome_doc(h):
    return uia.from_hwnd(h)


def t_chrome_select():
    h = start_chrome("form.html", "Habit test form")
    time.sleep(1)
    combo = uia.find(chrome_doc(h), "ComboBox", "Category")
    if combo is None:
        return {"opened": False, "chosen": False, "failed_at": "Category combo"}

    def value():
        v = uia.pat(combo, uia.U.UIA_ValuePatternId, uia.U.IUIAutomationValuePattern)
        try:
            return v.CurrentValue if v else combo.CurrentName
        except Exception:  # noqa: BLE001
            return None
    was = value()
    to = "Meals" if was != "Meals" else "Travel"
    r = {"value_before": was, "present_before": bool(uia.find(combo, "ListItem", to))}
    item = uia.find(combo, "ListItem", to)
    if item is not None:
        try:
            uia.select(item)
            time.sleep(0.5)
            r["select_without_open"] = value() == to
        except Exception as x:  # noqa: BLE001
            r["select_without_open"] = False
            r["select_err"] = uia.hr(x)
    if not r.get("select_without_open"):
        r["open_how"] = uia.expand(combo)
        item, ms = wait(lambda: uia.find(uia.from_hwnd(h), "ListItem", to), 3)
        r["appeared_ms"] = ms
        if item is not None:
            r["choose_how"] = uia.select(item) or uia.invoke(item)
        time.sleep(0.3)
        r["still_open_after_choose"] = _expanded(combo)
        uia.collapse(combo)
    v, ms = wait(lambda: value() == to, 3)
    r.update(opened=True, chosen=bool(v), effect_ms=ms)
    return r


def _expanded(e):
    p = uia.pat(e, uia.U.UIA_ExpandCollapsePatternId, uia.U.IUIAutomationExpandCollapsePattern)
    try:
        return int(p.CurrentExpandCollapseState) if p else None
    except Exception:  # noqa: BLE001
        return None


def page_where(h):
    for e in uia.all_of(uia.from_hwnd(h), "Text"):
        try:
            n = e.CurrentName or ""
        except Exception:  # noqa: BLE001
            continue
        if n.startswith("at: "):
            return n
    return None


def t_chrome_hover():
    """The three hover menus: CSS (hidden links in the page), off-screen links, JS-added links."""
    h = start_chrome("hover.html", "Hover menu test")
    time.sleep(1)
    r = {}
    for link in ("History", "Lab", "Apply now"):
        e = uia.find(uia.from_hwnd(h), "Hyperlink", link)
        d = {"present": e is not None}
        if e is not None:
            d["offscreen"] = uia.info(e).get("offscreen")
            try:
                d["how"] = uia.invoke(e)
            except Exception as x:  # noqa: BLE001
                d["err"] = uia.hr(x)
            v, ms = wait(lambda: page_where(h) == "at: #" + link.split()[0].lower(), 3)
            d["page_says"] = page_where(h)
            d["effect"] = bool(v)
        r[link] = d
    r["opened"] = None
    r["chosen"] = all(x.get("effect") for x in r.values() if isinstance(x, dict))
    return r


def t_chrome_context():
    h = start_chrome("hover.html", "Hover menu test")
    images = ["chrome.exe"]

    def effect():  # "Open link in new tab" -> a new tab item
        return len(uia.all_of(uia.from_hwnd(h), "TabItem")) > 1

    def cleanup():
        A.key_to(h, 0x1B)
        tabs = uia.all_of(uia.from_hwnd(h), "TabItem")
        if len(tabs) > 1:
            A.key_to(h, [0x11, 0x09], chord=True)  # Ctrl+Tab to the new tab
            time.sleep(0.3)
            A.key_to(h, [0x11, ord("W")], chord=True)
        time.sleep(0.5)
    return context_trial(images, "Hyperlink", "About us", "Open link in new tab", effect, cleanup, h, only={A.pid_of(h)})


TARGETS = {"notepad-saveas": t_notepad_saveas, "calc-format-cells": t_calc_format_cells, "explorer-rename": t_explorer_rename,
           "calc-cell-insert": t_calc_cell_insert, "vscode-recent": t_vscode_recent, "settings-dropdown": t_settings_dropdown,
           "chrome-select": t_chrome_select, "chrome-hover": t_chrome_hover, "chrome-context": t_chrome_context}


def run_trial(name):
    p0 = wi.cursor()
    fg0 = wi.u32.GetForegroundWindow()
    t = time.perf_counter()
    try:
        r = TARGETS[name]()
    except Exception as x:  # noqa: BLE001  the failure is the result
        r = {"opened": False, "chosen": False, "exception": uia.hr(x)}
    r["trial_ms"] = round((time.perf_counter() - t) * 1000, 1)
    p1 = wi.cursor()
    r["pointer_before"], r["pointer_after"], r["pointer_moved"] = p0, p1, p0 != p1
    r["focus_after"] = {k: v for k, v in uia.focused().items() if k in ("role", "framework")}
    return r


def table(n=10, *names):
    for name in (names or TARGETS):
        for i in range(n + 1):
            r = run_trial(name)
            r.update(target=name, trial=i, warmup=i == 0)
            write("table", r)
            time.sleep(1)


def inspect(name):
    """Task 1: the menu bar item's patterns, the items present closed, then open."""
    starts = {"notepad": (start_notepad, ["notepad.exe"]), "calc": (start_calc, ["soffice.bin"]), "vscode": (start_vscode, ["code.exe"])}
    start, images = starts[name]
    h = start()
    time.sleep(2)
    root = uia.from_hwnd(h)
    closed = [uia.info(e) for e in uia.all_of(root, "MenuItem")]
    f = uia.find(root, "MenuItem", "File")
    open_ = []
    if f is not None:
        fi = uia.info(f) | {"patterns": uia.patterns(f)}
        uia.expand(f)
        time.sleep(1)
        for hh in A.windows():
            if A.pid_of(hh) == A.pid_of(h) or A.klass(hh) == "#32768":  # the test instance only
                open_ += [uia.info(e) | {"window_class": A.klass(hh)} for e in uia.all_of(uia.from_hwnd(hh), "MenuItem")]
        uia.collapse(f)
    else:
        fi = None
    write("inspect", {"app": name, "file_item": fi, "menuitems_closed": closed, "menuitems_open": open_})


# ---------- Task 4: shortcuts --------------------------------------------------------------------

MODS = {"ctrl": "ctrl", "control": "ctrl", "strg": "ctrl", "shift": "shift", "umschalt": "shift", "alt": "alt", "win": "win", "windows": "win"}


def parse_chord(s):
    """'Ctrl+Shift+S' / 'Ctrl+S' / 'F12' / 'Ctrl+Plus' -> (frozenset(mods), key). None if not a chord."""
    if not s:
        return None
    s = s.strip().replace(" ", "")
    if "," in s:  # 'Alt, F' is an access key path, not a chord
        return None
    parts = [p for p in re.split(r"\+(?=.)", s) if p]
    mods, key = set(), None
    for p in parts:
        m = MODS.get(p.lower())
        if m:
            mods.add(m)
        else:
            key = p.upper()
    if key is None:
        return None
    key = {"PLUS": "+", "MINUS": "-", "DEL": "DELETE", "ESC": "ESCAPE", "PGUP": "PAGEUP", "PGDN": "PAGEDOWN"}.get(key, key)
    return frozenset(mods), key


def shown_text(e):
    """Shortcut-looking text the item shows: a child Text element (WinUI), or text after a tab in the name (Win32)."""
    out = []
    try:
        n = e.CurrentName or ""
        if "\t" in n:
            out.append(n.split("\t", 1)[1])
    except Exception:  # noqa: BLE001
        pass
    for c in uia.all_of(e, "Text"):
        try:
            t = c.CurrentName or ""
        except Exception:  # noqa: BLE001
            continue
        if parse_chord(t) and parse_chord(t)[0]:
            out.append(t)
    return out


def list_menus(images, h):
    root = uia.from_hwnd(h)
    bar = [e for e in uia.all_of(root, "MenuItem") if _parent_role(e) == "MenuBar"] or uia.all_of(root, "MenuItem")[:12]
    tops = []
    for e in bar:
        try:
            tops.append(e.CurrentName)
        except Exception:  # noqa: BLE001
            pass
    items = []
    for top in tops:
        e = uia.find(uia.from_hwnd(h), "MenuItem", top)
        if e is None:
            continue
        try:
            uia.expand(e)
        except Exception:  # noqa: BLE001
            continue
        time.sleep(0.8)
        for hh in A.windows():
            if A.pid_of(hh) in pids(images) or A.klass(hh) == "#32768":
                for it in uia.all_of(uia.from_hwnd(hh), "MenuItem"):
                    d = uia.info(it)
                    if d.get("name") in tops:
                        continue
                    d["menu"] = top
                    d["shown"] = shown_text(it)
                    items.append(d)
        uia.collapse(e)
        A.key_to(h, 0x1B)  # close anything left open
        time.sleep(0.3)
    # the same item can be seen twice (popup + main window); keep one per (menu, name)
    seen, uniq = set(), []
    for d in items:
        k = (d["menu"], d.get("name"))
        if k not in seen:
            seen.add(k)
            uniq.append(d)
    return uniq


def _parent_role(e):
    try:
        p = uia.ua().ControlViewWalker.GetParentElement(e)
        return uia.ROLE_NAME.get(p.CurrentControlType)
    except Exception:  # noqa: BLE001
        return None


def match(items, mods, key):
    want = (frozenset(mods), key.upper())
    hits = []
    for d in items:
        for src in (d.get("accel"), d.get("legacy_shortcut"), *(d.get("shown") or [])):
            c = parse_chord(src)
            if c == want:
                hits.append(d.get("name"))
                break
    return hits


CHORDS = {
    "notepad": [(["ctrl"], "N", "New tab"), (["ctrl", "shift"], "N", "New window"), (["ctrl"], "O", "Open"), (["ctrl"], "S", "Save"),
                (["ctrl", "shift"], "S", "Save as"), (["ctrl"], "P", "Print"), (["ctrl"], "Z", "Undo"), (["ctrl"], "X", "Cut"),
                (["ctrl"], "F", "Find"), (["ctrl"], "H", "Replace")],
    "calc": [(["ctrl"], "O", "Open"), (["ctrl"], "S", "Save"), (["ctrl", "shift"], "S", "Save As"), (["ctrl"], "P", "Print"),
             (["ctrl"], "Z", "Undo"), (["ctrl"], "C", "Copy"), (["ctrl"], "F", "Find"), (["ctrl"], "H", "Find and Replace"),
             (["ctrl"], "1", "Cells"), ([], "F7", "Spelling")],
}


def shortcuts():
    for app, (start, images) in {"notepad": (start_notepad, ["notepad.exe"]), "calc": (start_calc, ["soffice.bin"])}.items():
        h = start()
        time.sleep(2)
        items = list_menus(images, h)
        with_accel = [d for d in items if d.get("accel")]
        with_shown = [d for d in items if d.get("shown")]
        shown_and_reported = [d for d in with_shown if d.get("accel") or d.get("legacy_shortcut")]
        res = []
        for mods, key, expect in CHORDS[app]:
            hits = match(items, mods, key)
            ok = len(hits) == 1 and uia.norm(hits[0]).startswith(uia.norm(expect))
            res.append({"chord": "+".join(mods + [key]), "expect": expect, "hits": hits, "right": ok})
        write("shortcuts", {"app": app, "items": len(items), "items_with_accelerator_key": len(with_accel),
                            "items_showing_shortcut_text": len(with_shown), "showing_and_reporting": len(shown_and_reported),
                            "formats": sorted({d["accel"] for d in with_accel})[:60],
                            "access_keys": sorted({d["access"] for d in items if d.get("access")})[:40],
                            "matcher": res, "matcher_right": sum(r["right"] for r in res), "listing": items})


# ---------- Task 5 ------------------------------------------------------------------------------

def returntab():
    h = start_notepad()
    before = set(A.windows())
    menu_path(["notepad.exe"], ["File", "Save as"], lambda: dialog_of(["notepad.exe"], before, [r"save as"]), lambda: None)
    d, _ = wait(lambda: dialog_of(["notepad.exe"], before, [r"save as"]), 5)
    r = {"dialog": bool(d)}
    if d:
        root = uia.from_hwnd(d)
        btns = []
        for b in uia.all_of(root, "Button"):
            i = uia.info(b)
            i["is_default"] = bool((i.get("legacy_state") or 0) & uia.STATE_SYSTEM_DEFAULT)
            btns.append({k: i.get(k) for k in ("name", "is_default", "legacy_default_action")})
        r["buttons"] = btns
        defaults = [b["name"] for b in btns if b["is_default"]]
        r["default_buttons"] = defaults
        # fill the name, then press the default button through Invoke: a file appears if it worked
        target = os.path.join(TEST, f"rt-{int(time.time())}.txt")
        edit = None
        for e in uia.all_of(root, "Edit"):
            if "file name" in (e.CurrentName or "").lower():
                edit = e
                break
        if edit is not None and defaults:
            uia.pat(edit, uia.U.UIA_ValuePatternId, uia.U.IUIAutomationValuePattern).SetValue(target)
            b = uia.find(root, "Button", defaults[0], exact=True)
            r["press_how"] = uia.invoke(b)
            v, ms = wait(lambda: os.path.exists(target), 5)
            r["default_button_saved_file"] = bool(v)
            r["save_ms"] = ms
        else:
            A.close(d)
    write("returntab", r | {"part": "return"})
    # Tab: in the web form, focus Amount, then SetFocus on the next field
    h = start_chrome("form.html", "Habit test form")
    time.sleep(1)
    root = uia.from_hwnd(h)
    amount = uia.find(root, "Edit", "Amount")
    combo = uia.find(root, "ComboBox", "Category")
    r = {"part": "tab"}
    if amount is not None and combo is not None:
        amount.SetFocus()
        time.sleep(0.3)
        r["focus_1"] = uia.focused().get("name")
        combo.SetFocus()
        time.sleep(0.3)
        r["focus_2"] = uia.focused().get("name")
        r["moved"] = r["focus_1"] != r["focus_2"] and uia.norm(r["focus_2"] or "") == "category"
    write("returntab", r)


def machine():
    write("machine", {"notepad": A.version_of(shutil.which("notepad.exe") or ""), "libreoffice": A.version_of(A.libreoffice() or ""),
                      "chrome": A.version_of(chrome_exe() or ""), "vscode": A.version_of(A.vscode() or ""),
                      "build": subprocess.run(["cmd", "/c", "ver"], capture_output=True, text=True).stdout.strip()})


def close_test_chrome():
    """Added on Windows: close the private-profile Chrome windows this run opened (a leftover one would be
    treated as the person's own Chrome by the next run's safety guard)."""
    import psutil
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower() == "chrome.exe" and "chrome-profile" in " ".join(p.info["cmdline"] or []):
                for h in A.windows():
                    if A.pid_of(h) == p.pid and A.title(h):
                        A.close(h)
        except psutil.Error:
            pass


class NotepadAside:
    """Added on Windows: Win11 Notepad reopens its saved tabs, so the test text would show up in the person's
    Notepad. Move the saved state aside for the run and put it back after (and stop the test Notepad)."""
    STATE = os.path.expandvars(r"%LOCALAPPDATA%\Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState")

    def __enter__(self):
        self.moved = []
        for d in ("TabState", "WindowState"):
            p = os.path.join(self.STATE, d)
            if os.path.isdir(p):
                os.rename(p, p + ".msh-aside")
                self.moved.append(p)
        return self

    def __exit__(self, *exc):
        A.kill_tree(["notepad.exe"])
        close_test_chrome()
        time.sleep(1)
        for p in self.moved:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            os.rename(p + ".msh-aside", p)


def _guard_start():
    if A.running(["notepad.exe", "soffice.bin"]):
        raise SystemExit("close Notepad and LibreOffice first: this run force-quits them at the end")


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "machine"
    if st != "machine":
        _guard_start()
    _aside = NotepadAside().__enter__() if st != "machine" else None
    import atexit
    atexit.register(lambda: _aside.__exit__(None, None, None) if _aside else None)
    if st == "table":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        table(n, *sys.argv[3:])
    elif st == "inspect":
        inspect(sys.argv[2])
    else:
        {"machine": machine, "shortcuts": shortcuts, "returntab": returntab}[st]()
