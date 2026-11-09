| App | Target | Result (of n) | Opened | Pointer moved | Item in tree before opening | Item appears after opening, ms median (p10–p90) | Effect seen after choosing, ms median (p10–p90) | Method |
|---|---|---|---|---|---|---|---|---|
| gtk3 | gtk3-saveas | 10/10 | 10/10 | 0/10 | True×10 | 12 (10–21) n=10 | 374 (340–381) n=10 |  |
| gtk3 | gtk3-recent | 10/10 | 10/10 | 0/10 | True×10 | 10 (9–16) n=10 | 50 (50–51) n=10 |  |
| gtk3 | gtk3-combo | 10/10 | 0/10 | 0/10 | True×10 | 24 (18–28) n=10 | 51 (50–51) n=10 | DoAction open + item |
| gtk3 | gtk3-context | 0/10 | 0/10 | 0/10 | None×10 | - | - |  |
| gtk3 | returntab | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| gtk3 | modal-sameconn | 0/10 | 0/10 | 0/10 | None×10 | - | - |  |
| gtk3 | dialog-default | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| qt | qt-saveas | 10/10 | 10/10 | 0/10 | True×10 | 12 (8–21) n=10 | 168 (152–190) n=10 |  |
| qt | qt-recent | 10/10 | 10/10 | 0/10 | True×10 | 11 (7–15) n=10 | 0 (0–0) n=10 |  |
| qt | qt-combo | 0/10 | 0/10 | 0/10 | True×10 | 38 (17–49) n=10 | - | none |
| qt | qt-context | 0/10 | 0/10 | 0/10 | None×10 | - | - |  |
| qt | returntab | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| qt | modal-sameconn | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| qt | dialog-default | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| lo | lo-format-cells | 10/10 | 10/10 | 0/10 | True×10 | 117 (104–129) n=10 | 1612 (1555–1655) n=10 |  |
| lo | lo-insert-cells | 10/10 | 10/10 | 0/10 | True×10 | 162 (148–176) n=10 | 631 (557–668) n=10 |  |
| lo | lo-cell-context | 0/10 | 0/10 | 0/10 | None×10 | - | - |  |
| lo | modal-sameconn | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| lo | dialog-default | 10/10 | 0/10 | 0/10 | None×10 | - | - |  |
| editor | editor-saveas | 10/10 | 10/10 | 0/10 | False×10 | 404 (350–465) n=10 | 57 (53–70) n=10 | DoAction on Main Menu, then the nameless menu item whose key binding i |
| naut | naut-rename-context | 10/10 | 10/10 | 0/10 | False×10 | 264 (246–316) n=10 | 251 (251–301) n=10 | Selection.select_child + action view.popup-menu + menu item by POSITIO |
| naut | naut-rename-direct | 10/10 | 0/10 | 0/10 | False×10 | - | 251 (251–256) n=10 | Selection.select_child + action view.rename (no menu at all) |
| code | code-recent | 10/10 | 10/10 | 0/10 | False×10 | 36 (31–44) n=10 | - | action 'select' on each level (Chromium); items matched by name prefix |
| code | code-context | 0/10 | 0/10 | 0/10 | False×10 | - | - |  |
| chrome | chrome-select | 10/10 | 0/10 | 0/10 | True×10 | 69 (60–85) n=10 | 66 (62–75) n=10 | DoAction open + item |
| chrome | chrome-hover | 10/10 | 0/10 | 0/10 | {"Apply now": null, "Fees": null, "History": null, "Lab": {"actions": ["jump", " | - | 86 (72–211) n=10 | action 'jump' on the off-screen link, menu never opened |
| chrome | chrome-context | 10/10 | 10/10 | 0/10 | False×10 | 284 (267–305) n=10 | 131 (127–162) n=10 | action showContextMenu on the link, then the native menu item |
| settings | settings-dropdown | 0/10 | 0/10 | 0/10 | False×10 | - | - |  |
