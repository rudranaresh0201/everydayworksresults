"""Task 6b: single-page app. Press the `library` folder LINK on github.com/rust-lang/rust
through AT-SPI, then report what the tree says about where we are, before and after.
Run inside the private display: ./xs run N python3 -I spa_probe.py"""
import json
import time

import pyatspi


def walk(a, out):
    try:
        out.append(a)
        for c in a:
            walk(c, out)
    except Exception:
        pass
    return out


def state():
    app = next(a for a in pyatspi.Registry.getDesktop(0) if a is not None and "chrome" in a.name.lower())
    nodes = walk(app, [])
    docs = [n for n in nodes if n.getRoleName() == "document web" and n.name]
    doc = docs[0] if docs else None
    uri = doc.queryDocument().getAttributeValue("URI") if doc else None
    addr = [n.queryText().getText(0, -1) for n in nodes if n.getRoleName() == "entry" and "address" in (n.name or "").lower()]
    heads = [n.name for n in nodes if n.getRoleName() == "heading"][:6]
    return {"window": app[0].name, "nodes": len(nodes), "document_name": doc.name if doc else None, "document_URI": uri,
            "address_bar": addr, "headings": heads}, nodes


before, nodes = state()
link = next(n for n in nodes if n.getRoleName() == "link" and n.name.startswith("library"))
a = link.queryAction()
pressed = a.doAction(0)
time.sleep(6)
after, _ = state()
print(json.dumps({"before": before, "pressed": f"link 'library', action {a.getName(0)!r} -> {pressed}", "after": after}, indent=1))
