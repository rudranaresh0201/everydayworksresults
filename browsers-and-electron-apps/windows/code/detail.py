"""browsers-and-electron-apps, Windows tasks 5-6 (content switched on with the flag).

    python -I detail.py OUT

Saves OUT/detail.json after every step. Reads with comtypes' UIA (the same COM
API as the dumper), plus the dumper for timed whole-window walks.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import winhelp as wh  # noqa: E402
from readers import DUMPER, msaa_read  # noqa: E402

import comtypes.client  # noqa: E402

U = comtypes.client.GetModule("UIAutomationCore.dll")
uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CODE = os.path.join(os.environ["LOCALAPPDATA"], r"Programs\Microsoft VS Code\Code.exe")
PAGES = os.path.join(ROOT, "pages-bea")
TMP = os.path.join(os.environ["TEMP"], "bea-detail")
CT = {50000: "Button", 50004: "Edit", 50003: "ComboBox", 50030: "Document", 50005: "Hyperlink", 50019: "TabItem", 50020: "Text",
      50025: "Custom", 50026: "Group", 50033: "Pane", 50032: "Window", 50011: "MenuItem", 50018: "Tab", 50021: "ToolBar"}


def page(n):
    return "file:///" + os.path.join(PAGES, n).replace("\\", "/")


def prop(el, pid):
    try:
        v = el.GetCurrentPropertyValue(pid)
        return v if not hasattr(v, "__len__") or isinstance(v, str) else list(v)
    except Exception as e:
        return f"error {e}"


def describe(el):
    if el is None:
        return None
    d = {
        "control_type": CT.get(el.CurrentControlType, el.CurrentControlType), "localized_type": el.CurrentLocalizedControlType,
        "name": el.CurrentName, "automation_id": el.CurrentAutomationId, "class_name": el.CurrentClassName,
        "framework": el.CurrentFrameworkId, "aria_role": el.CurrentAriaRole, "aria_properties": el.CurrentAriaProperties,
        "help_text": el.CurrentHelpText, "full_description": prop(el, U.UIA_FullDescriptionPropertyId),
        "is_required_for_form": bool(el.CurrentIsRequiredForForm), "is_data_valid_for_form": bool(prop(el, U.UIA_IsDataValidForFormPropertyId)),
        "keyboard_focusable": bool(el.CurrentIsKeyboardFocusable),
        "patterns": [n for n, pid in [("Invoke", U.UIA_IsInvokePatternAvailablePropertyId), ("Toggle", U.UIA_IsTogglePatternAvailablePropertyId),
                                      ("Value", U.UIA_IsValuePatternAvailablePropertyId), ("ExpandCollapse", U.UIA_IsExpandCollapsePatternAvailablePropertyId),
                                      ("SelectionItem", U.UIA_IsSelectionItemPatternAvailablePropertyId)] if prop(el, pid)],
        "legacy_default_action": prop(el, U.UIA_LegacyIAccessibleDefaultActionPropertyId),
    }
    try:
        d["value"] = prop(el, U.UIA_ValueValuePropertyId)
    except Exception:
        pass
    try:
        d["expand_collapse_state"] = prop(el, U.UIA_ExpandCollapseExpandCollapseStatePropertyId)
        d["described_by"] = [x.CurrentName for x in iter_arr(el.GetCurrentPropertyValue(U.UIA_DescribedByPropertyId))]
        d["controller_for"] = [x.CurrentName for x in iter_arr(el.GetCurrentPropertyValue(U.UIA_ControllerForPropertyId))]
    except Exception as e:
        d["relations_error"] = str(e)
    return d


def iter_arr(v):
    try:
        return list(v) if v else []
    except TypeError:
        return []


def find(root, name=None, ct=None, aid=None, timeout=10):
    conds = []
    if name is not None:
        conds.append(uia.CreatePropertyCondition(U.UIA_NamePropertyId, name))
    if ct is not None:
        conds.append(uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, ct))
    if aid is not None:
        conds.append(uia.CreatePropertyCondition(U.UIA_AutomationIdPropertyId, aid))
    c = conds[0] if len(conds) == 1 else uia.CreateAndConditionFromArray(conds)
    end = time.time() + timeout
    while time.time() < end:
        try:
            el = root.FindFirst(U.TreeScope_Descendants, c)
            if el:
                return el
        except Exception:
            pass
        time.sleep(0.3)
    return None


class Chrome:
    def __init__(self, url, title, flag=True, app=False, wait=6):
        self.prof = os.path.join(TMP, f"prof-{int(time.time() * 1000)}")
        args = [CHROME, f"--user-data-dir={self.prof}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                "--window-position=0,0", "--window-size=1100,900"] + (["--force-renderer-accessibility"] if flag else [])
        args += [f"--app={url}"] if app else ["--new-window", url]
        # a window with this title left over from an earlier step would be found instead of ours
        end = time.time() + 20
        while wh.find(title_has=title) and time.time() < end:
            time.sleep(0.5)
        subprocess.Popen(args)
        self.h = wh.wait_window(title_has=title, timeout=60)
        time.sleep(wait)
        self.root = uia.ElementFromHandle(self.h)

    def close(self):
        ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(self.prof)}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
        subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)
        time.sleep(2)
        shutil.rmtree(self.prof, ignore_errors=True)


def dump_times(title, app, label, out, n=11, mode="plain"):
    r = subprocess.run([DUMPER, "--title", title, "--app", app, "--wait", "0", "--snapshots", str(n), "--mode", mode, "--grid-limit", "100000000",
                        "--label", label, "--out", out], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    recs = [json.loads(l) for l in open(os.path.join(out, f"{label}.jsonl"), encoding="utf-8")]
    w = sorted(x["walk_ms"] for x in recs[1:])
    return {"nodes": recs[-1]["node_count"], "depth": recs[-1]["max_depth"], "n": len(w), "median_ms": round(w[len(w) // 2], 1),
            "min_ms": round(w[0], 1), "max_ms": round(w[-1], 1), "json_bytes": recs[-1]["json_bytes"], "gzip_bytes": recs[-1]["gzip_bytes"],
            "failed": sum(x["failed_calls"] for x in recs)}


def main():
    out = sys.argv[1]
    steps = sys.argv[2].split(",") if len(sys.argv) > 2 else ["form", "press", "aria", "wiki", "spa"]
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "detail.json")
    res = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}

    def save():
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1, ensure_ascii=False, default=str)

    if "form" in steps:
        form_step(res, save)
    if "press" in steps:
        press_step(res, save)
    if "aria" in steps:
        aria_step(res, save)
    if "wiki" in steps:
        wiki_step(res, save)
    if "spa" in steps:
        spa_step(res, save)
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str)[:6000])


def form_step(res, save):
    # Task 5: web button vs div button vs native button
    c = Chrome(page("form.html"), "Habit test form")
    res["form"] = {k: describe(find(c.root, *a)) for k, a in {
        "submit": ("Submit", U.UIA_ButtonControlTypeId), "div_button": ("Fake button made from a div", None),
        "amount": ("Amount", U.UIA_EditControlTypeId), "category": (None, U.UIA_ComboBoxControlTypeId)}.items()}
    res["msaa_on_form_with_flag"] = msaa_read(c.h, "Submit")
    save()
    c.close()
    subprocess.Popen(["calc.exe"])
    ch = wh.wait_window(title_has="Calculator", klass_is="ApplicationFrameWindow", timeout=20)
    time.sleep(2)
    res["native_calculator_equals"] = describe(find(uia.ElementFromHandle(ch), "Equals", U.UIA_ButtonControlTypeId))
    wh.close(ch)
    save()
    # VS Code's Explorer tab, with the flag
    prof = os.path.join(TMP, "code-prof")
    shutil.rmtree(prof, ignore_errors=True)
    ws = os.path.join(TMP, "bea-detail-ws")
    os.makedirs(ws, exist_ok=True)
    subprocess.Popen([CODE, "--user-data-dir", prof, "--extensions-dir", prof + "-ext", "--disable-workspace-trust",
                      "--force-renderer-accessibility", "--new-window", ws])
    vh = wh.wait_window(title_has="bea-detail-ws", timeout=60)
    time.sleep(6)
    res["vscode_explorer"] = describe(find(uia.ElementFromHandle(vh), "Explorer (Ctrl+Shift+E)"))
    ps = f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*code-prof*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
    subprocess.run(["powershell", "-NoProfile", "-c", ps], capture_output=True)
    save()


def press_step(res, save):
    # pressing through UIA (InvokePattern)
    c = Chrome(page("press.html"), "Press test")
    press = {}
    for name, label in [("Submit", "submit"), ("Fake button made from a div", "div_button")]:
        el = find(c.root, name)
        try:
            el.GetCurrentPattern(U.UIA_InvokePatternId).QueryInterface(U.IUIAutomationInvokePattern).Invoke()
            time.sleep(1)
            press[label] = {"invoked": True, "window_title_after": wh.title(c.h)}
        except Exception as e:
            press[label] = {"invoked": False, "error": str(e)}
    res["press"] = press
    save()
    c.close()


def aria_step(res, save):
    # Spec point 5: ARIA, Shadow DOM, URL
    c = Chrome(page("aria.html"), "Habit ARIA test")
    doc = find(c.root, None, U.UIA_DocumentControlTypeId)
    res["aria"] = {
        "save_button": describe(find(c.root, "Save", U.UIA_ButtonControlTypeId)),
        "search_input": describe(find(c.root, "Search", U.UIA_EditControlTypeId)),
        "shadow_open": describe(find(c.root, "Shadow button open", timeout=3)),
        "shadow_closed": describe(find(c.root, "Shadow button closed", timeout=3)),
        "document": describe(doc),
        "address_bar": describe(find(c.root, "Address and search bar", timeout=3)),
        "data_testid_anywhere": None,
    }
    save()
    c.close()


def wiki_step(res, save):
    # Task 6: Wikipedia, timed walks
    c = Chrome("https://en.wikipedia.org/wiki/Accessibility", "Accessibility", wait=10)
    res["wikipedia"] = {"plain": dump_times("Accessibility", "chrome", "wiki-plain", os.path.join(TMP, "wiki")),
                        "cachetree": dump_times("Accessibility", "chrome", "wiki-cachetree", os.path.join(TMP, "wiki"), mode="cachetree"),
                        "window_title": wh.title(c.h)}
    save()
    c.close()


def spa_step(res, save):
    # Task 6: single-page app (GitHub, logged out): press the "library" link, no reload
    c = Chrome("https://github.com/rust-lang/rust", "rust-lang/rust", wait=10)
    before = {"title": wh.title(c.h), "document": describe(find(c.root, None, U.UIA_DocumentControlTypeId))}
    link = None
    links = c.root.FindAll(U.TreeScope_Descendants, uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_HyperlinkControlTypeId))
    for i in range(links.Length):
        if links.GetElement(i).CurrentName.lower().startswith("library"):
            link = links.GetElement(i)
            break
    spa = {"before_title": before["title"], "before_url": (before["document"] or {}).get("value"), "link_found": link is not None,
           "link_name": link.CurrentName if link else None}
    if link:
        try:
            link.GetCurrentPattern(U.UIA_InvokePatternId).QueryInterface(U.IUIAutomationInvokePattern).Invoke()
            spa["invoked"] = True
        except Exception as e:
            spa["invoked"] = f"error {e}"
        time.sleep(5)
        d2 = describe(find(c.root, None, U.UIA_DocumentControlTypeId))
        spa.update(after_title=wh.title(c.h), after_url=(d2 or {}).get("value"), document_name_after=(d2 or {}).get("name"),
                   heading_library=describe(find(c.root, "library", U.UIA_TextControlTypeId, timeout=3)) is not None)
    res["spa_github"] = spa
    res["github_nodes"] = dump_times(wh.title(c.h)[:20], "chrome", "github-plain", os.path.join(TMP, "wiki"), n=2)
    save()
    c.close()


if __name__ == "__main__":
    main()
