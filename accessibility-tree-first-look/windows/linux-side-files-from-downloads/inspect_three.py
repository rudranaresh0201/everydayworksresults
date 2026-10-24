"""Task 1 helper (Linux): print what Accerciser would show for chosen elements.

    /usr/bin/python3 inspect_three.py <app-name-substring> [element name ...]

Finds the running application whose AT-SPI name contains the substring, walks
its first window, and prints, for every node whose name matches one of the
given names (or, with no names, the first named button, text field and label):
role, name, value, actions, accessible id, states, depth.

This is a looking aid for Task 1, not the measured dumper (that is Rust, Task 2).
"""

import sys

import pyatspi

TEXT_ROLES = {"entry", "text", "password text", "spin button", "editbar", "terminal"}
BUTTON_ROLES = {"push button", "toggle button", "button"}
LABEL_ROLES = {"label", "static"}


def describe(node, depth):
    role = node.getRoleName()
    value = None
    try:
        value = node.queryValue().currentValue
    except NotImplementedError:
        pass
    try:
        text = node.queryText()
        value = text.getText(0, min(text.characterCount, 80))
    except NotImplementedError:
        pass
    actions = []
    try:
        act = node.queryAction()
        actions = [act.getName(i) for i in range(act.nActions)]
    except NotImplementedError:
        pass
    try:
        acc_id = node.accessibleId or ""
    except Exception:
        acc_id = "(not supported)"
    states = sorted(pyatspi.stateToString(s) for s in node.getState().getStates())
    return {"depth": depth, "role": role, "name": node.name, "value": value,
            "actions": actions, "accessible_id": acc_id, "states": states}


def walk(node, depth=0):
    yield node, depth
    # A grid that "manages descendants" (LibreOffice's sheet) reports up to
    # 2,147,483,647 children; walking them never ends, so stop at it.
    if node.getState().contains(pyatspi.STATE_MANAGES_DESCENDANTS):
        return
    for i in range(node.childCount):
        try:
            child = node.getChildAtIndex(i)
        except Exception:
            continue
        if child is not None:
            yield from walk(child, depth + 1)


def main():
    pyatspi.setTimeout(3000, 3000)
    want_app = sys.argv[1].lower()
    names = sys.argv[2:]
    desktop = pyatspi.Registry.getDesktop(0)
    app = next((a for a in desktop if a is not None and want_app in (a.name or "").lower()), None)
    if app is None:
        sys.exit(f"no running app matching {want_app!r}: " + ", ".join(sorted({a.name for a in desktop if a})))
    window = app.getChildAtIndex(0)
    print(f"app {app.name!r}, window role {window.getRoleName()!r} name {window.name!r}, toolkit {app.toolkitName} {app.toolkitVersion}")

    found = {}
    count = 0
    max_depth = 0
    for node, depth in walk(window):
        count += 1
        max_depth = max(max_depth, depth)
        role = node.getRoleName()
        if names:
            if node.name in names and node.name not in found:
                found[node.name] = describe(node, depth)
            continue
        kind = ("button" if role in BUTTON_ROLES and node.name else
                "text field" if role in TEXT_ROLES else
                "label" if role in LABEL_ROLES and node.name else None)
        if kind and kind not in found:
            found[kind] = describe(node, depth)
    print(f"nodes {count}, max depth {max_depth}")
    for key, d in found.items():
        print(f"  [{key}] {d}")


if __name__ == "__main__":
    main()
