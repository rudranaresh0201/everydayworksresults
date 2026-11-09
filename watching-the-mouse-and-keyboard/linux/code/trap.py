#!/usr/bin/python3
"""Task 6, the Wayland trap, on the PRIVATE headless GNOME Shell (wshell, its own XWayland display),
never on the user's session. 3 rounds; in each, for an XWayland app (xterm) and a native Wayland app
(GNOME Text Editor): focus it (Shell Eval), inject 10 letter keys and 5 left clicks (rd.py, Mutter
RemoteDesktop), then compare what XRecord on the stand-in's XWayland saw with what the app received.
Key identities are never written: XRecord logs categories; the apps only receive the letter 'a'.
Output /var/tmp/wmk-run/out/trap.jsonl"""
import json, os, subprocess, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); W = f"{HERE}/wshell"
D = "/var/tmp/wmk-ushell"; HOME = f"{D}/home"; OUT = "/var/tmp/wmk-run/out"
XD = os.environ.get("TRAP_X", ":2")          # the stand-in's XWayland, from its session.log
import glob
XA = (glob.glob(f"{D}/run/.mutter-Xwaylandauth.*") or [""])[0]   # Mutter's XWayland wants this cookie

def run(*a, **k): return subprocess.run([W, "run", *a], capture_output=True, text=True, **k)
class Proc:
    def __init__(self, *a, stdin=False):
        self.p = subprocess.Popen([W, "run", *a], stdin=subprocess.PIPE if stdin else None, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = []; threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        for l in self.p.stdout:
            try: self.lines.append(json.loads(l))
            except Exception: pass
    def send(self, s):
        n = len(self.lines); self.p.stdin.write(s + "\n"); self.p.stdin.flush()
        t = time.time()
        while len(self.lines) == n and time.time() - t < 6: time.sleep(0.02)
        return self.lines[-1] if len(self.lines) > n else None

def editor_text_len():
    r = run("python3", "-c", """
import gi; gi.require_version('Atspi','2.0'); from gi.repository import Atspi
Atspi.init(); d=Atspi.get_desktop(0); best=0
def walk(n, k=0):
    if n is None or k>40: return
    yield n
    for i in range(min(n.get_child_count(),300)):
        yield from walk(n.get_child_at_index(i), k+1)
for i in range(d.get_child_count()):
    a=d.get_child_at_index(i)
    if a and a.get_name()=='gnome-text-editor':
        for n in walk(a):
            t=n.get_text_iface()
            if t and n.get_state_set().contains(Atspi.StateType.EDITABLE): best=max(best, Atspi.Text.get_character_count(t))
print(best)""")
    try: return int(r.stdout.strip().splitlines()[-1])
    except Exception: return None

def main():
    os.makedirs(OUT, exist_ok=True)
    open(f"{HOME}/note.txt", "w").write("")
    xin = f"{HOME}/xterm-in.txt"; open(xin, "w").close()
    subprocess.Popen([W, "run", "env", f"DISPLAY={XD}", f"XAUTHORITY={XA}", "xterm", "-e", "sh", "-c", f"stty -echo; cat > {xin}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen([W, "run", "env", "GDK_BACKEND=wayland", "gnome-text-editor", "--standalone", f"{HOME}/note.txt"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(6)
    xl = run("env", f"DISPLAY={XD}", f"XAUTHORITY={XA}", "xlsclients").stdout.strip()
    rec = Proc("env", f"DISPLAY={XD}", f"XAUTHORITY={XA}", "/var/tmp/wmk-target/release/xrec")
    time.sleep(1); ready = next((l for l in rec.lines if l.get("ready")), None)
    run("gsettings", "set", "org.gnome.desktop.interface", "enable-hot-corners", "false")   # the stand-in's own settings
    rd = Proc("python3", f"{HERE}/rd.py", stdin=True); time.sleep(1.5)
    rd.send("eval Main.overview.hide(); 'ok'"); time.sleep(1)                                # GNOME Shell starts in the overview
    focus = lambda cls: rd.send("eval " + "let w=global.get_window_actors().map(a=>a.meta_window).find(w=>(w.get_wm_class()||'').toLowerCase().includes('%s')); "
                                "if(w){w.activate(global.get_current_time()); w.maximize(); w.get_wm_class()+' '+w.get_client_type()} else 'none'" % cls)
    for rnd in range(3):
        for target, cls in (("xterm (XWayland)", "xterm"), ("Text Editor (native Wayland)", "text")):
            rd.send("eval Main.overview.hide(); 'ok'")          # in case a click opened the overview
            f = focus(cls); time.sleep(1.2)
            # park the pointer mid-window WITHOUT passing the top-left hot corner (it opens the overview)
            rd.send("move -5000 0"); rd.send("move 640 0"); rd.send("move 0 -5000"); rd.send("move 0 420")
            rd.send("key ffe1"); time.sleep(0.3)                    # a Shift first: the first key of a session was lost in testing
            x0 = os.path.getsize(xin); e0 = editor_text_len(); n0 = len(rec.lines); t0 = time.monotonic()
            for _ in range(10): rd.send("key 61"); time.sleep(0.05)
            for _ in range(5): rd.send("click 1"); time.sleep(0.15)
            if cls == "xterm": rd.send("key ff0d")                # Return: cat writes the line out
            time.sleep(1.5)
            evs = [l for l in rec.lines[n0:] if "ev" in l]
            d = {"round": rnd, "target": target, "focus": f.get("r") if f else None, "sent_keys": 10, "sent_clicks": 5,
                 "xrecord_key_presses": len([e for e in evs if e["ev"] == "key_press"]),
                 "xrecord_letter_presses": len([e for e in evs if e["ev"] == "key_press" and e.get("cat") == "letter"]),
                 "xrecord_button_presses": len([e for e in evs if e["ev"] == "button_press"]),
                 "app_received_keys": (os.path.getsize(xin) - x0 - 1) if cls == "xterm" else ((editor_text_len() or 0) - (e0 or 0)),  # xterm: minus the newline
                 "xrecord_ready": ready, "xlsclients": xl}
            with open(f"{OUT}/trap.jsonl", "a") as fo: fo.write(json.dumps(d) + "\n")
            print(json.dumps(d)[:400], flush=True)
    rec.p.terminate(); rd.p.terminate()

if __name__ == "__main__": main()
