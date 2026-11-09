#!/usr/bin/python3
"""The real-desktop part of the Linux round: the one thing private displays cannot prove.
Run it from a terminal in your own GNOME session, about 6 minutes. It opens its own Calculator, Text Editor, Settings
and a scratch Chrome, plus a Calculator on a private Xvfb, and drives only those. It closes them at the end.
You do one thing: press Super+L when told, stay away, and unlock when you come back. No keys or clicks are injected.
Touches one real setting, the harmless "Always Show Accessibility Menu" switch, and puts it back at the end.
Results go to /var/tmp/cwm-run/out/real-matrix.jsonl: outcomes, counts and the test page's state, no window lists."""
import json, os, signal, subprocess, sys, time
sys.argv0 = sys.argv[0]; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from run_cwm import Surface, TESTS, SCHEMA, OUT, PY
TEST = bool(os.environ.get("CWM_REAL_TEST"))  # dry run against the private stand-in shell, used to check this script

class Real(Surface):
    name = "real-test" if TEST else "real"; chrome_flags = ["--ozone-platform=wayland"]; settings_cmd = ["gnome-control-center", "universal-access"]
    def __init__(self):
        self.pre = [f"{HERE}/ushell", "run"] if TEST else []
        self.home = "/var/tmp/whd-ushell/home" if TEST else "/var/tmp/cwm-real"; os.makedirs(self.home, exist_ok=True)
        self.xvfb = 74; self.children = []
    def spawn(self, *a):
        p = subprocess.Popen(self.pre + [*a], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); self.children.append(p); return p
    def bus(self, *a): return self.run("gdbus", "call", "--session", *a)
    def locked(self): return "true" in self.bus("--dest", "org.gnome.ScreenSaver", "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.GetActive")
    def power(self): return self.bus("--dest", "org.gnome.Mutter.DisplayConfig", "--object-path", "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Get", "org.gnome.Mutter.DisplayConfig", "PowerSaveMode")
    def set_power(self, v): return self.bus("--dest", "org.gnome.Mutter.DisplayConfig", "--object-path", "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Set", "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", f"<int32 {v}>")
    def xvfb_calc(self):
        # The spec's Linux surface: does the user's lock reach an app on a separate Xvfb?
        x = [f"{HERE}/xs", "run", str(self.xvfb)]; t = lambda *a: json.loads(subprocess.run(x + [PY, f"{HERE}/cwm_tool.py", *map(str, a)], capture_output=True, text=True, timeout=25).stdout.strip().splitlines()[-1])
        b = t("read", self.xp, "text").get("text") or ""; r = t("press", self.xp, "7", "button"); time.sleep(0.2); a = t("read", self.xp, "text").get("text") or ""
        return {"call": r.get("ok"), "worked": a.count("7") == b.count("7") + 1}
    def cell2(self, sit, f, reps):
        for test in TESTS:
            for rep in range(reps):
                tree = self.tool("count", self.pids[test]); out, det = self.T[test](self)
                row = {"surface": self.name, "sit": sit, "test": test, "rep": rep, "t": time.time(), "outcome": out, "detail": det, "tree_nodes": tree.get("nodes"), "locked": self.locked(), "power": self.power()}
                f.write(json.dumps(row) + "\n"); f.flush(); print(f"  {sit} {test} {rep}: {out}", flush=True)
        for rep in range(reps):
            f.write(json.dumps({"surface": self.name, "sit": sit, "test": "xvfb-calc", "rep": rep, "t": time.time(), **self.xvfb_calc(), "locked": self.locked(), "power": self.power()}) + "\n"); f.flush()

def main():
    s = Real(); is_real = not TEST
    if is_real:
        if os.environ.get("XDG_SESSION_TYPE") != "wayland": raise SystemExit("Run this from your GNOME Wayland desktop.")
        if subprocess.run(["pgrep", "-x", "gnome-calculator"], capture_output=True).returncode == 0: raise SystemExit("Close Calculator first, so the script opens its own.")
        if subprocess.run(["pgrep", "-x", "gnome-control-center"], capture_output=True).returncode == 0: raise SystemExit("Close Settings first.")
        if input("This opens test windows and asks you to lock the screen. No password is typed by the script. Type go: ").strip() != "go": return
    subprocess.run([f"{HERE}/xs", "start", str(s.xvfb), "a11y-on"], check=True, stdout=subprocess.DEVNULL)
    xp = subprocess.Popen([f"{HERE}/xs", "run", str(s.xvfb), "gnome-calculator"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(4)
    apps = json.loads(subprocess.run([f"{HERE}/xs", "run", str(s.xvfb), PY, f"{HERE}/ax.py", "apps"], capture_output=True, text=True).stdout)
    s.xp = next(a["pid"] for a in apps if a.get("name") == "gnome-calculator")
    switch0 = s.gs(); s.start_apps(); print("pids", s.pids, "switch was", switch0, flush=True)
    try:
        with open(f"{OUT}/{s.name}-matrix.jsonl", "a") as f:
            print("\n1/3 Baseline, unlocked. Use the machine as you like for a minute.", flush=True); s.cell2("unlocked", f, 3)
            if is_real: print("\n2/3 PRESS SUPER+L NOW, then leave the machine alone for about 4 minutes. Unlock when you are back.\n", flush=True)
            else: s.bus("--dest", "org.gnome.ScreenSaver", "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.Lock")
            end = time.monotonic() + 180
            while not s.locked():
                if time.monotonic() > end: raise SystemExit("No lock seen in 3 minutes, stopping.")
                time.sleep(1)
            time.sleep(30 if not TEST else 3); s.cell2("locked", f, 3)
            # GNOME turns the screen off by itself some time after locking. Wait up to 2 minutes for it.
            end = time.monotonic() + (120 if not TEST else 2)
            while "<0>" in s.power() and time.monotonic() < end: time.sleep(2)
            if "<0>" in s.power(): s.set_power(3); time.sleep(3); print("asked for display off", flush=True)
            s.cell2("locked+off", f, 3); s.set_power(0)
            if is_real: print("\nDone with the lock part. Unlock when you are back; the script waits for you.", flush=True)
            else: subprocess.run([f"{HERE}/ushell", "run", "gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell", "--method", "org.gnome.Shell.Eval", "Main.screenShield.deactivate(false);JSON.stringify(1)"], capture_output=True)
            while s.locked(): time.sleep(1)
            if is_real: input("\n3/3 Press Enter, then keep your hands off the mouse and keyboard for about 1.5 minutes. The screen goes off; move the mouse when the terminal says finished, or if it comes back by itself. ")
            s.set_power(3); time.sleep(30 if not TEST else 3)
            print("display", s.power(), "locked", s.locked(), flush=True); s.cell2("display-off", f, 3); s.set_power(0)
    finally:
        now = s.gs()
        if now != switch0: s.run("gsettings", "set", *SCHEMA, switch0)
        for p in s.pids.values():
            if p: 
                try: os.kill(p, signal.SIGTERM)
                except OSError: pass
        subprocess.run([f"{HERE}/xs", "stop", str(s.xvfb)]); s.set_power(0)
    print("\nFinished. The switch is back to", s.gs(), "- results:", f"{OUT}/{s.name}-matrix.jsonl")
main()
