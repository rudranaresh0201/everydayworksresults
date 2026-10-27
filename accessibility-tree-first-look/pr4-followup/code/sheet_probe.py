"""PR 4: the big sheet's cells, by every other route than walking the tree.

    python -I sheet_probe.py OUT

Opens fixtures/sheet-100000x52.xlsx in LibreOffice (1100x900 at 0,0) and records:
  1. a WGC picture of the window (is the sheet really loaded?)
  2. the dumper's RAW view walk (all UIA elements, not just the control view)
  3. the MSAA reader (LibreOffice's own Windows bridge is MSAA/IAccessible2;
     UIA sees it through Windows' MSAA-to-UIA proxy)
  4. UIA's focused element (IUIAutomation.GetFocusedElement): name, value, control
     type, before and after keyboard jumps to far cells (Ctrl+End = the data corner
     AZ100001; Name Box jumps to AZ50001), with the time of each read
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
import winhelp as wh  # noqa: E402

import comtypes.client  # noqa: E402

UIA = comtypes.client.GetModule("UIAutomationCore.dll")
DUMPER = os.path.join(ROOT, "dumper", "target", "release", "dumper.exe")
CAPTURE = os.path.join(ROOT, "capture", "target", "release", "capture.exe")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
SHEET = os.path.join(ROOT, "fixtures", "sheet-100000x52.xlsx")


def focused(uia):
    t = time.perf_counter()
    el = uia.GetFocusedElement()
    name = el.CurrentName
    ct = el.CurrentControlType
    try:
        val = el.GetCurrentPropertyValue(UIA.UIA_ValueValuePropertyId)
    except Exception:
        val = None
    try:
        lv = el.GetCurrentPropertyValue(UIA.UIA_LegacyIAccessibleValuePropertyId)
    except Exception:
        lv = None
    grid_item = bool(el.GetCurrentPropertyValue(UIA.UIA_IsGridItemPatternAvailablePropertyId))
    return {"name": name, "control_type": ct, "value": val, "legacy_value": lv, "grid_item_pattern": grid_item,
            "framework": el.CurrentFrameworkId, "ms": round((time.perf_counter() - t) * 1000, 2)}


def main():
    out = sys.argv[1]
    # --sr: set the system screen-reader flag (SPI_SETSCREENREADER) before LibreOffice starts,
    # as NVDA/Narrator do; LibreOffice may build its accessibility bridge only then.
    sr = "--sr" in sys.argv
    tag = "-sr" if sr else ""
    if sr:
        sys.path.insert(0, os.path.join(ROOT, "bea"))
        from readers import set_screen_reader_flag
        set_screen_reader_flag(True)
    os.makedirs(out, exist_ok=True)
    work = os.path.join(os.environ["TEMP"], "pr4-sheet")
    os.makedirs(work, exist_ok=True)
    src = os.path.join(work, "sheet-100000x52.xlsx")
    shutil.copy(SHEET, src)
    subprocess.Popen([SOFFICE, "--calc", "--norestore", "--nologo", src])
    h = wh.wait_window(title_has="sheet-100000x52", timeout=600)
    wh.place(h, 0, 0, 1100, 900)
    time.sleep(25)
    wh.foreground(h)
    time.sleep(1)
    res = {}
    subprocess.run([CAPTURE, "shot", "--hwnd", str(h), "--method", "wgc", "--out", os.path.join(out, f"PR4-win-sheet100k{tag}.png")], capture_output=True)
    r = subprocess.run([DUMPER, "--title", "sheet-100000x52", "--app", "soffice", "--wait", "0", "--snapshots", "2", "--view", "raw",
                        "--grid-limit", "100000000", "--label", f"PR4-win-raw-sheet100k{tag}", "--out", out], capture_output=True, text=True)
    res["raw_view"] = r.stdout.strip().splitlines()
    m = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bea", "msaa_probe.py"), str(h), "1234567"], capture_output=True, text=True)
    res["msaa"] = m.stdout.strip() or m.stderr.strip()[-300:]
    uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation)
    res["focus"] = []
    res["focus"].append({"where": "after load (A1)", **focused(uia)})
    wh.press(wh.VK["END"], (wh.VK["CTRL"],))  # Ctrl+End: last used cell
    time.sleep(1.5)
    res["focus"].append({"where": "Ctrl+End (data corner)", **focused(uia)})
    wh.press(wh.VK["HOME"], (wh.VK["CTRL"],))
    time.sleep(1.5)
    res["focus"].append({"where": "Ctrl+Home", **focused(uia)})
    # Name Box: Ctrl+Shift+F5 focuses it in LibreOffice; type a cell address, Enter
    wh.press(0x74, (wh.VK["CTRL"], wh.VK["SHIFT"]))
    time.sleep(0.8)
    wh.type_text("Z50001")
    wh.press(wh.VK["ENTER"])
    time.sleep(1.5)
    res["focus"].append({"where": "Name Box -> Z50001", **focused(uia)})
    subprocess.run([CAPTURE, "shot", "--hwnd", str(h), "--method", "wgc", "--out", os.path.join(out, f"PR4-win-sheet100k{tag}-Z50001.png")], capture_output=True)
    for line in json.dumps(res, indent=1).splitlines():
        print(line)
    with open(os.path.join(out, f"PR4-win-sheet100k{tag}-probe.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    wh.close(h)
    time.sleep(4)
    if sr:
        set_screen_reader_flag(False)
    subprocess.run(["taskkill", "/F", "/IM", "soffice.bin"], capture_output=True)
    subprocess.run(["taskkill", "/F", "/IM", "soffice.exe"], capture_output=True)


if __name__ == "__main__":
    main()
