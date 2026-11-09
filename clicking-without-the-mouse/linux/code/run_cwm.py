#!/usr/bin/python3
"""Linux round of clicking-without-the-mouse. All on private displays; the real desktop is not touched.
  run_cwm.py SURFACE STAGE [situations...]    SURFACE = x11 (Xvfb+Openbox, the spec's surface) | wayland (private headless GNOME Shell)
  stages: smoke matrix speed tricky
Results: /var/tmp/cwm-run/out/<surface>-<stage>.jsonl, one line per trial. Every cell is checked from outside the action:
display text, file on disk, gsettings value, page's own state in the title. The window state is verified before a row counts."""
import json, os, subprocess, sys, time, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = "/var/tmp/cwm-run/out"; os.makedirs(OUT, exist_ok=True)
PY = "/usr/bin/python3"; CHROME = "/var/tmp/xp-apps/chrome/opt/google/chrome/chrome"; VSC = "/var/tmp/xp-apps/code/VSCode-linux-x64/code"
FORM = f"file://{HERE}/pages/form.html"; TESTS = ["calc-press", "editor-set", "checkbox", "web-set"]; REPS = int(os.environ.get("CWM_REPS", 10))
SCHEMA = ["org.gnome.desktop.a11y", "always-show-universal-access-status"]; SWITCH = "Always Show Accessibility Menu"

class Surface:
    procs = {}
    def run(self, *a, timeout=30):
        try: return subprocess.run(self.pre + [*map(str, a)], capture_output=True, text=True, timeout=timeout).stdout.strip()
        except subprocess.TimeoutExpired: return ""
    def spawn(self, *a): return subprocess.Popen(self.pre + [*a], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def tool(self, *a, timeout=25):
        t = time.perf_counter()
        try:
            p = subprocess.run(self.pre + [PY, f"{HERE}/cwm_tool.py", *map(str, a)], capture_output=True, text=True, timeout=timeout)
            r = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"ok": False, "why": "no output", "stderr": p.stderr[-160:]}
        except subprocess.TimeoutExpired: r = {"ok": False, "why": f"timeout {timeout}s"}
        if isinstance(r, dict): r["wall_ms"] = round((time.perf_counter() - t) * 1000)
        return r
    def apps(self):
        try: return {a.get("name"): a["pid"] for a in json.loads(self.run(PY, f"{HERE}/ax.py", "apps")) if "pid" in a}
        except Exception: return {}
    def wait_pid(self, name, secs=25):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            p = self.apps().get(name)
            if p: return p
            time.sleep(0.5)
    def gs(self): return self.run("gsettings", "get", *SCHEMA)
    def start_apps(self):
        h = self.home; self.note = f"{h}/note.txt"; open(self.note, "w").write("start\n")
        self.spawn("gnome-calculator"); self.spawn("gnome-text-editor", "--standalone", self.note)
        self.spawn(*self.settings_cmd); self.spawn(CHROME, "--no-sandbox", "--test-type", f"--user-data-dir={h}/chrome", "--no-first-run", "--no-default-browser-check", "--password-store=basic", "--force-renderer-accessibility", *self.chrome_flags, FORM)
        self.pids = {"calc-press": self.wait_pid("gnome-calculator"), "editor-set": self.wait_pid("gnome-text-editor"), "checkbox": self.wait_pid("gnome-control-center"), "web-set": self.wait_pid("Google Chrome")}
        time.sleep(4); return self.pids

    # ---- the four tests: each returns outcome (worked|did-nothing|error|empty), details
    def t_calc(self):
        p = self.pids["calc-press"]; d = self.tool("read", p, "text"); b = (d.get("text") or "")
        if not d.get("ok"): return "empty", {"read": d}
        r = self.tool("press", p, "7", "button"); time.sleep(0.2); a = self.tool("read", p, "text").get("text") or ""
        if not r.get("ok"): return ("empty" if r.get("why") == "not found" else "error"), {"call": r}
        return ("worked" if a.count("7") == b.count("7") + 1 else "did-nothing"), {"call": r, "sevens_before": b.count("7"), "sevens_after": a.count("7")}
    def t_editor(self):
        p = self.pids["editor-set"]; want = f"hello from habit {time.time_ns()}"
        s = self.tool("setvalue", p, "text", want)
        if not s.get("ok"): return ("empty" if s.get("why") == "not found" else "error"), {"set": s}
        m = self.tool("menu-index", p, "Main Menu", 1); time.sleep(0.8)
        disk = open(self.note).read().strip()
        d = {"set": s, "save": m, "disk_has_text": disk == want, "read_back": s.get("read") == want}
        if disk == want: return "worked", d
        return ("set-only" if s.get("read") == want else "did-nothing"), d
    def t_checkbox(self):
        p = self.pids["checkbox"]; b = self.gs(); r = self.tool("toggle", p, SWITCH, "switch"); time.sleep(0.4); a = self.gs()
        if not r.get("ok"): return ("empty" if r.get("why") == "not found" else "error"), {"call": r}
        return ("worked" if a != b else "did-nothing"), {"call": r, "gs_before": b, "gs_after": a}
    def t_web(self):
        p = self.pids["web-set"]; b = self.tool("frames", p).get("titles") or []
        s = self.tool("setvalue", p, "entry", "42.50", "Amount"); r = self.tool("press", p, "Submit"); time.sleep(0.5)
        t = self.tool("frames", p).get("titles") or []; f = next((x for x in t if "V[" in (x or "")), ""); f0 = next((x for x in b if "V[" in (x or "")), "")
        d = {"set": s, "press": r, "page_before": f0.split(" - ")[0], "page_after": f.split(" - ")[0]}
        if not f and not r.get("ok"): return "empty", d
        submitted = f != f0
        if s.get("ok") and "V[42.50]" in f: return "worked", d
        return ("no-set-press-worked" if submitted else "did-nothing"), d
    T = {"calc-press": t_calc, "editor-set": t_editor, "checkbox": t_checkbox, "web-set": t_web}

    def cell(self, sit, test, rep, f):
        tree = self.tool("count", self.pids[test]); o0 = self.observe(test); fe0 = self.tool("focus", self.pids[test])
        t0 = time.time(); out, det = self.T[test](self); o1 = self.observe(test); fe1 = self.tool("focus", self.pids[test])
        row = {"surface": self.name, "sit": sit, "test": test, "rep": rep, "t": t0, "outcome": out, "detail": det, "tree_nodes": tree.get("nodes"), "before": o0, "after": o1, "focus_elem_before": fe0, "focus_elem_after": fe1, "state": self.state()}
        row["side_effects"] = {k: [o0.get(k), o1.get(k)] for k in ("pointer", "active", "target_above_cover", "minimised", "target_ws", "current_ws") if o0.get(k) != o1.get(k)}
        f.write(json.dumps(row) + "\n"); f.flush(); print(sit, test, rep, out, tree.get("nodes"), flush=True); return row

    def matrix(self, sits):
        with open(f"{OUT}/{self.name}-matrix.jsonl", "a") as f:
            for sit in sits:
                for test in os.environ.get("CWM_TESTS", ",".join(TESTS)).split(","):
                    ok = self.enter(sit, test)
                    if not ok: print("SETUP FAILED", sit, test, self.observe(test), flush=True); f.write(json.dumps({"surface": self.name, "sit": sit, "test": test, "setup_failed": self.observe(test), "state": self.state()}) + "\n"); self.leave(sit, test); continue
                    for r in range(REPS if not sit.startswith("long") else 2): self.cell(sit, test, r, f)
                    self.leave(sit, test)
    def speed(self):
        p = self.pids["calc-press"]
        with open(f"{OUT}/{self.name}-speed.jsonl", "a") as f:
            for sit in ("front", "behind"):
                self.enter(sit, "calc-press")
                for r in range(4):  # first discarded as warm-up in the analysis
                    self.tool("press", p, "C", "button"); time.sleep(0.3)
                    x = self.tool("speed", p, "7", 100, "text", timeout=90); f.write(json.dumps({"surface": self.name, "sit": sit, "rep": r, **x}) + "\n"); f.flush()
                    print(sit, r, statistics.median(x.get("ms") or [0]), x.get("landed"), x.get("until_shown_s"), flush=True)
                self.leave(sit, "calc-press")
    def tricky(self):
        rows = []
        def rec(case, **k): rows.append({"surface": self.name, "case": case, **k}); print(case, k, flush=True)
        e = self.pids["web-set"]; self.enter("front", "web-set")
        title = lambda: next((x for x in (self.tool("frames", e).get("titles") or []) if "V[" in (x or "")), "").split(" - ")[0]
        for nm in ("Disabled button", "Fake button made from a div", "Submit"):
            b = title(); r = self.tool("press", e, nm); time.sleep(0.4); rec("web:" + nm, call=r.get("ok"), why=r.get("why"), actions=r.get("actions"), page_before=b, page_after=title())
        rec("web:readonly set", call=self.tool("setvalue", e, "entry", "x", "Readonly"))
        rec("web:amount interfaces", call=self.tool("setvalue", e, "entry", "x", "Amount"))
        c = self.pids["calc-press"]; self.enter("front", "calc-press")
        b = self.tool("read", c, "text").get("text"); r = self.tool("disabled", c); time.sleep(0.3); rec("calc:disabled element", call=r, before=b, after=self.tool("read", c, "text").get("text"))
        ed = self.pids["editor-set"]; self.enter("front", "editor-set")
        b = self.tool("frames", ed); r = self.tool("disabled", ed); time.sleep(0.3); rec("editor:disabled element", call=r, before=b.get("titles"), after=self.tool("frames", ed).get("titles"))
        # System dialog: the editor's Save As (nameless item 2) is a separate portal window; press Cancel there.
        r = self.tool("menu-index", ed, "Main Menu", 2); time.sleep(2.5); ap = self.apps(); hosts = {n: p for n, p in ap.items() if n in ("xdg-desktop-portal-gtk", "gnome-text-editor")}
        got = None
        for n, p in hosts.items():
            bt = self.tool("buttons", p).get("names") or []
            if bt: rec("dialog buttons", host=n, count=len(bt), has_cancel=[x for x in bt if "ancel" in x])
            if "Cancel" in bt and not got:
                got = n; x = self.tool("press", p, "Cancel", "button"); time.sleep(1.5)
                rec("save-as dialog cancel", host=n, call=x.get("ok"), why=x.get("why"), cancel_still_there="Cancel" in (self.tool("buttons", p).get("names") or []))
        if not got: rec("save-as dialog cancel", found=False, menu=r)
        with open(f"{OUT}/{self.name}-tricky.jsonl", "a") as f:
            for r in rows: f.write(json.dumps(r) + "\n")

class X11(Surface):
    name = "x11"; n = 72; ws_other = 1; home = f"/var/tmp/xs-72/home"; chrome_flags = []
    def __init__(self):
        self.pre = [f"{HERE}/xs", "run", str(self.n)]
        subprocess.run([f"{HERE}/xs", "start", str(self.n), "a11y-on"], check=True, stdout=subprocess.DEVNULL)
        env = dict(l.rstrip("\n").split("=", 1) for l in open(f"/var/tmp/xs-{self.n}/env"))
        self.settings_cmd = ["env", "XDG_CURRENT_DESKTOP=GNOME", "gnome-control-center", "universal-access"]
        self.run("xdotool", "set_num_desktops", "2"); self.run("xdotool", "mousemove", "1500", "900")
        self.spawn("xterm", "-title", "cover", "-geometry", "400x150+0+0"); time.sleep(1); self.cover = int(self.run("xdotool", "search", "--class", "xterm").split()[-1]); self.start_apps()
        self.win = {t: self.window(p, t) for t, p in self.pids.items()}
    def window(self, pid, test):
        # The client list and _NET_WM_PID, biggest window of this pid: xdotool's --pid search returned one id for every app here.
        ids = self.run("sh", "-c", "xprop -root _NET_CLIENT_LIST").split("# ")[-1].replace(",", " ").split(); best = None
        for i in ids:
            x = self.run("xprop", "-id", i, "_NET_WM_PID"); g = self.run("xwininfo", "-id", i)
            if f"= {pid}" in x:
                wh = [int(l.split(":")[1]) for l in g.splitlines() if "Width:" in l or "Height:" in l]; area = wh[0] * wh[1] if len(wh) == 2 else 0
                if best is None or area > best[0]: best = (area, int(i, 16))
        return best[1] if best else None
    def state(self): return {"desktop": self.run("xdotool", "get_desktop")}
    def observe(self, test):
        w = self.win[test]; tree = self.run("sh", "-c", "xprop -root _NET_CLIENT_LIST_STACKING _NET_ACTIVE_WINDOW _NET_CURRENT_DESKTOP"); act = str(int(self.run("xprop", "-root", "_NET_ACTIVE_WINDOW").split("# ")[-1].split(",")[0], 16))
        stack = [int(x, 16) for x in tree.split("_NET_CLIENT_LIST_STACKING(WINDOW): window id # ")[-1].splitlines()[0].replace(",", " ").split()]
        ws = self.run("xdotool", "get_desktop_for_window", w); st = self.run("xprop", "-id", w, "WM_STATE")
        return {"pointer": self.run("xdotool", "getmouselocation", "--shell").split("\n")[:2], "active_is_target": act == str(w), "active_is_cover": act == str(self.cover), "active": act, "target_above_cover": stack.index(w) > stack.index(self.cover) if w in stack and self.cover in stack else None, "minimised": "Iconic" in st, "target_ws": ws, "current_ws": self.run("xdotool", "get_desktop")}
    def enter(self, sit, test):
        w = self.win[test]; self.run("xdotool", "set_desktop_for_window", w, "0"); self.run("xdotool", "set_desktop", "0")
        self.run("xdotool", "windowmap", w); self.run("xdotool", "windowactivate", "--sync", w); time.sleep(0.4)
        if sit == "front": ok = self.observe(test)["active_is_target"]
        elif sit == "behind":
            self.run("xdotool", "windowsize", self.cover, "1920", "1080"); self.run("xdotool", "windowactivate", "--sync", self.cover); time.sleep(0.5); o = self.observe(test); ok = o["active_is_cover"] and o["target_above_cover"] is False
        elif sit in ("minimised", "long-minimised"):
            self.run("xdotool", "windowminimize", "--sync", w); time.sleep(60 if sit.startswith("long") else 1); ok = self.observe(test)["minimised"]
        elif sit == "other-desktop":
            self.run("xdotool", "set_desktop_for_window", w, "1"); time.sleep(0.6); o = self.observe(test); ok = o["target_ws"] == "1" and o["current_ws"] == "0"
        else: raise SystemExit(sit)
        return ok
    def leave(self, sit, test):
        w = self.win[test]; self.run("xdotool", "set_desktop_for_window", w, "0"); self.run("xdotool", "windowmap", w); self.run("xdotool", "windowsize", self.cover, "400", "150"); time.sleep(0.3)

    def vscode(self):
        """VS Code buttons: press each named button once, in front. Scratch profile and file. Tree size before and after."""
        h = self.home; open(f"{h}/v.txt", "w").write("x\n")
        self.spawn(VSC, "--no-sandbox", f"--user-data-dir={h}/vsc", f"--extensions-dir={h}/vsx", "--password-store=basic", "--disable-workspace-trust", "--skip-welcome", "--force-renderer-accessibility", "--new-window", f"{h}/v.txt")
        time.sleep(15); ap = self.apps(); p = next((v for k, v in ap.items() if k and ("code" in k.lower() or "electron" in k.lower())), None)
        print("vscode", ap, p, flush=True); rows = []
        if p:
            names = self.tool("buttons", p).get("names") or []; rows.append({"case": "names", "n": len(names), "names": names[:40]})
            # Window buttons are left out: the first run's "Close" closed VS Code and ended that test.
            names = [x for x in names if x.split(" (")[0] not in ("Close", "Minimize", "Maximize", "Restore")]
            for nm in names[:12]:
                a = self.tool("count", p).get("nodes"); r = self.tool("press", p, nm); time.sleep(1.2); b = self.tool("count", p).get("nodes")
                rows.append({"case": "press", "name": nm, "call": r.get("ok"), "why": r.get("why"), "used": r.get("used"), "nodes_before": a, "nodes_after": b}); print(rows[-1], flush=True)
            e = self.tool("setvalue", p, "entry", "x"); rows.append({"case": "setvalue entry", "call": e})
        with open(f"{OUT}/{self.name}-vscode.jsonl", "a") as f:
            for r in rows: f.write(json.dumps(r) + "\n")

class Wayland(Surface):
    name = "wayland"; home = "/var/tmp/whd-ushell/home"; chrome_flags = ["--ozone-platform=wayland"]
    G = ["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell", "--method", "org.gnome.Shell.Eval"]
    def __init__(self):
        self.pre = [f"{HERE}/ushell", "run"]
        subprocess.run([f"{HERE}/ushell", "start"], check=True, stdout=subprocess.DEVNULL)
        self.settings_cmd = ["gnome-control-center", "universal-access"]; self.spawn("zenity", "--text-info", "--title=cover", f"--filename={HERE}/run_cwm.py"); time.sleep(2)
        if os.environ.get("CWM_OPEN_OFF"): self.lock(); self.power(3); time.sleep(5)  # apps open with the screen locked and off
        self.start_apps()
        self.js("global.stage.get_context().get_backend().get_default_seat().warp_pointer(640,400);JSON.stringify(1)")  # so "pointer never moved" is not just 0,0
    def js(self, src):
        o = self.run(*self.G, src)
        try:
            v = json.loads(eval(o.replace("(true, ", "(True, ").replace("(false, ", "(False, "))[1])
            return json.loads(v) if isinstance(v, str) else v
        except Exception: return {"js_error": o[:200]}
    W = "const ws=()=>global.get_window_actors().map(a=>a.meta_window);const byp=p=>ws().find(w=>w.get_pid()==p);const cov=()=>ws().find(w=>w.get_title()=='cover');"
    def state(self):
        s = self.js("JSON.stringify({locked:Main.screenShield.locked,mode:Main.sessionMode.currentMode})"); s["power"] = self.run("gdbus", "call", "--session", "--dest", "org.gnome.Mutter.DisplayConfig", "--object-path", "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Get", "org.gnome.Mutter.DisplayConfig", "PowerSaveMode"); return s
    def observe(self, test):
        return self.js(self.W + f"const w=byp({self.pids[test]}),c=cov(),f=global.display.focus_window;const st=global.display.sort_windows_by_stacking(ws());JSON.stringify({{pointer:global.get_pointer().slice(0,2),active_is_target:f==w,active_is_cover:f==c,active:f?f.get_title():null,target_above_cover:st.indexOf(w)>st.indexOf(c),minimised:w?w.minimized:null,target_ws:w?w.get_workspace().index():null,current_ws:global.workspace_manager.get_active_workspace_index(),windows:ws().length}})")
    def power(self, v): return self.run("gdbus", "call", "--session", "--dest", "org.gnome.Mutter.DisplayConfig", "--object-path", "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Set", "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", "<int32 %d>" % v)
    def lock(self): self.run("gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver", "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.Lock"); time.sleep(3)
    def unlock(self): self.js("Main.screenShield.deactivate(false);JSON.stringify(1)"); time.sleep(2)
    def enter(self, sit, test):
        if sit == "opened-locked+off":
            s = self.state(); return s.get("locked") is True and "3" in s["power"]
        p = self.pids[test]; self.js(self.W + f"const w=byp({p});w.unminimize();w.change_workspace_by_index(0,false);global.workspace_manager.get_workspace_by_index(0).activate(global.get_current_time());w.activate(global.get_current_time());JSON.stringify(1)"); time.sleep(0.6)
        if sit == "front":
            # Mutter refuses the first activation right after Chrome opens (Chrome took focus on start); one retry.
            if not self.observe(test)["active_is_target"]:
                self.js(self.W + f"byp({p}).activate(global.get_current_time());JSON.stringify(1)"); time.sleep(0.8)
            return self.observe(test)["active_is_target"]
        if sit == "behind":
            self.js(self.W + "const c=cov();c.maximize&&c.maximize();c.activate(global.get_current_time());JSON.stringify(1)"); time.sleep(0.8); o = self.observe(test); return o["active_is_cover"] and not o["target_above_cover"]
        if sit in ("minimised", "long-minimised"):
            self.js(self.W + f"byp({p}).minimize();JSON.stringify(1)"); time.sleep(60 if sit.startswith("long") else 1); return self.observe(test)["minimised"]
        if sit == "other-desktop":
            self.js(self.W + f"const m=global.workspace_manager;if(m.n_workspaces<2)m.append_new_workspace(false,global.get_current_time());byp({p}).change_workspace_by_index(1,false);JSON.stringify(1)"); time.sleep(0.8); o = self.observe(test); return o["target_ws"] == 1 and o["current_ws"] == 0
        if sit == "locked":
            self.lock(); time.sleep(30); return self.state().get("locked") is True
        if sit == "long-locked":
            self.lock(); time.sleep(300); return self.state().get("locked") is True
        if sit == "display-off":
            self.power(3); time.sleep(30); return "3" in self.state()["power"] and self.state().get("locked") is False
        if sit == "locked+off":
            self.lock(); self.power(3); time.sleep(30); s = self.state(); return s.get("locked") is True and "3" in s["power"]
        if sit == "opened-locked+off":
            s = self.state(); return s.get("locked") is True and "3" in s["power"]
        raise SystemExit(sit)
    def leave(self, sit, test):
        if sit == "opened-locked+off": return
        if sit in ("display-off", "locked+off"): self.power(0)
        if "locked" in sit: self.unlock()
        time.sleep(0.5)

if __name__ == "__main__":
    surf = sys.argv[1]; stage = sys.argv[2]; s = (X11 if surf == "x11" else Wayland)()
    if stage == "smoke":
        print(s.pids)
        for t in TESTS: print(t, s.enter("front", t), s.observe(t)); print(s.T[t](s))
    elif stage == "matrix": s.matrix(sys.argv[3:])
    elif stage == "speed": s.speed()
    elif stage == "tricky": s.tricky()
    elif stage == "vscode": s.vscode()
    if surf == "x11": subprocess.run([f"{HERE}/xs", "stop", str(s.n)])
    else: subprocess.run([f"{HERE}/ushell", "stop"])
