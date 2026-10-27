"""A second accessibility client, built on pyatspi (the library Accerciser, the
GNOME inspector, is built on). Run inside the private display: ./xs run N python3 probe.py ...

    probe.py apps                         names of the applications on the AT-SPI bus
    probe.py summary APP                  one read of APP's windows: node count, web content?, Submit?
    probe.py compare APP                  form.html's Submit and div button, every detail (task 5)
    probe.py native APP NAME              the same details for a native button called NAME
    probe.py press APP NAME               DoAction(0) on the first node called NAME
    probe.py doc APP                      the web document's attributes and the window title (task 6)
    probe.py aria APP                     what the ARIA test page exposes (spec point 5)

Every command prints one JSON object. Durations: time.perf_counter (monotonic).
"""
import json
import sys
import time

import pyatspi

WEB_DOC_ROLES = {"document web", "document frame"}


def app_by_name(name):
    d = pyatspi.Registry.getDesktop(0)
    for a in d:
        if a is not None and name.lower() in (a.name or "").lower():
            return a
    return None


def walk(acc, depth=0, out=None, limit=200000):
    """Depth-first walk; one record per node."""
    if out is None:
        out = []
    if acc is None or len(out) >= limit:
        return out
    try:
        role = acc.getRoleName()
        name = acc.name or ""
        n = acc.childCount
    except Exception:
        out.append({"role": "?", "name": "", "depth": depth, "error": True})
        return out
    out.append({"role": role, "name": name, "depth": depth, "acc": acc})
    # a grid that manages descendants can claim 2^31 children; never descend it
    try:
        if acc.getState().contains(pyatspi.STATE_MANAGES_DESCENDANTS):
            return out
    except Exception:
        pass
    for i in range(n):
        try:
            walk(acc.getChildAtIndex(i), depth + 1, out, limit)
        except Exception:
            out.append({"role": "?", "name": "", "depth": depth + 1, "error": True})
    return out


def web_summary(nodes):
    """How much is inside the web document(s): the part a browser can switch off."""
    docs = [i for i, n in enumerate(nodes) if n["role"] in WEB_DOC_ROLES]
    inside = 0
    for i in docs:
        d = nodes[i]["depth"]
        j = i + 1
        while j < len(nodes) and nodes[j]["depth"] > d:
            j += 1
        inside = max(inside, j - i - 1)
    submit = any(n["name"] == "Submit" and "button" in n["role"] for n in nodes)
    return {"web_docs": len(docs), "web_doc_descendants": inside, "submit_found": submit}


def details(acc):
    """Everything task 5 compares."""
    if acc is None:
        return None
    d = {"role": acc.getRoleName(), "name": acc.name, "description": acc.description}
    try:
        d["accessible_id"] = acc.accessibleId
    except Exception as e:
        d["accessible_id"] = f"<error {type(e).__name__}>"
    try:
        d["attributes"] = sorted(acc.getAttributes())
    except Exception:
        d["attributes"] = []
    d["states"] = sorted(pyatspi.stateToString(s) for s in acc.getState().getStates())
    d["interfaces"] = sorted(pyatspi.listInterfaces(acc))
    try:
        a = acc.queryAction()
        d["actions"] = [a.getName(i) for i in range(a.nActions)]
    except NotImplementedError:
        d["actions"] = []
    try:
        d["relations"] = [(pyatspi.relationToString(r.getRelationType()),
                           [r.getTarget(i).name for i in range(r.getNTargets())]) for r in acc.getRelationSet()]
    except Exception:
        d["relations"] = []
    return d


def find(nodes, pred):
    for n in nodes:
        if "acc" in n and pred(n):
            return n["acc"]
    return None


def main():
    cmd = sys.argv[1]
    if cmd == "apps":
        d = pyatspi.Registry.getDesktop(0)
        print(json.dumps({"apps": [a.name for a in d if a is not None]}))
        return
    app = app_by_name(sys.argv[2])
    if app is None:
        print(json.dumps({"cmd": cmd, "app_found": False}))
        return
    t = time.perf_counter()  # CLOCK START: one full read of the app
    nodes = walk(app)
    ms = (time.perf_counter() - t) * 1000  # CLOCK STOP
    res = {"cmd": cmd, "app_found": True, "app": app.name, "nodes": len(nodes), "read_ms": round(ms, 1),
           "windows": [c.name for c in app if c is not None]}
    if cmd == "summary":
        res.update(web_summary(nodes))
    elif cmd == "compare":
        res["submit"] = details(find(nodes, lambda n: n["name"] == "Submit" and "button" in n["role"]))
        res["div_button"] = details(find(nodes, lambda n: n["name"].startswith("Fake button")))
        res["amount_field"] = details(find(nodes, lambda n: n["name"].startswith("Amount") and n["role"] == "entry"))
        res["category"] = details(find(nodes, lambda n: n["role"] == "combo box"))
    elif cmd == "native":
        # exact name, or the name followed by a space (VS Code: "Explorer (Ctrl+Shift+E)")
        res["native"] = details(find(nodes, lambda n: (n["name"] == sys.argv[3] or n["name"].startswith(sys.argv[3] + " "))
                                     and ("button" in n["role"] or "tab" in n["role"])))
    elif cmd == "press":
        # exact name, or "name, …" as GitHub labels its folder links ("library, (Directory)")
        acc = find(nodes, lambda n: n["name"] == sys.argv[3] or n["name"].startswith(sys.argv[3] + ","))
        if acc is None:
            res["pressed"] = "not found"
        else:
            a = acc.queryAction()
            res["action"] = a.getName(0)
            res["node"] = f"{acc.getRoleName()} {acc.name!r}"
            res["pressed"] = bool(a.doAction(0))
    elif cmd == "doc":
        out = []
        for n in nodes:
            if n["role"] in WEB_DOC_ROLES:
                acc = n["acc"]
                entry = {"role": n["role"], "name": n["name"], "attributes": sorted(acc.getAttributes())}
                try:
                    doc = acc.queryDocument()
                    entry["doc_attributes"] = sorted(doc.getAttributes())
                    for k in ("DocURL", "URI", "MimeType", "Title"):
                        try:
                            entry[f"doc[{k}]"] = doc.getAttributeValue(k)
                        except Exception:
                            pass
                except NotImplementedError:
                    pass
                out.append(entry)
        res["documents"] = out
        res["headings"] = [n["name"] for n in nodes if n["role"] == "heading"][:15]
        res["entries"] = [details(n["acc"]) | {"text": text_of(n["acc"])} for n in nodes if n["role"] == "entry"][:5]
    elif cmd == "aria":
        res["save"] = details(find(nodes, lambda n: n["name"] == "Save" and "button" in n["role"]))
        res["search"] = details(find(nodes, lambda n: n["name"] == "Search" and n["role"] == "entry"))
        res["shadow_open"] = details(find(nodes, lambda n: n["name"] == "Shadow button open"))
        res["shadow_closed"] = details(find(nodes, lambda n: n["name"] == "Shadow button closed"))
    print(json.dumps(res, default=str))


def text_of(acc):
    try:
        t = acc.queryText()
        return t.getText(0, -1)[:200]
    except NotImplementedError:
        return None


if __name__ == "__main__":
    main()
