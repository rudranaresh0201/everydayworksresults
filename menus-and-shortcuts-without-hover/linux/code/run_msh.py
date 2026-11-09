#!/usr/bin/python3
"""Unattended runner. Each group = one app alone on its own fresh private display (code/xs):
the user's desktop is never touched. Trial 0 is a warm-up and is marked warmup=true (not counted).
  run_msh.py [GROUP ...]        default: all groups
Output: /var/tmp/msh-run/out/trials.jsonl (appended; old file archived first by run_all.sh)."""
import json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
XS = f"{HERE}/xs"; OUT = "/var/tmp/msh-run/out"; APPS = "/var/tmp/xp-apps"
N = int(os.environ.get("MSH_N", "10")); DISP = 42
QTENV = ["env", "LD_LIBRARY_PATH=/var/tmp/lvd-libs/root/usr/lib/x86_64-linux-gnu", "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1"]

def home(): return f"/var/tmp/xs-{DISP}/home"
def xs(*a, **k): return subprocess.run([XS, *map(str, a)], capture_output=True, text=True, **k)
def spawn(cmd, name):
    return subprocess.Popen([XS, "run", str(DISP), *cmd], stdout=open(f"{OUT}/{name}.out", "a"), stderr=subprocess.STDOUT)
def apps():
    r = xs("run", DISP, sys.executable, f"{HERE}/msh.py", "apps")
    try: return json.loads(r.stdout)
    except Exception: return []
def wait_app(name, timeout=40):
    t = time.time()
    while time.time() - t < timeout:
        for a in apps():
            if a["name"] == name: return a["pid"]
        time.sleep(1)
def trial(target, i, pid, arg=None):
    cmd = ["run", DISP, sys.executable, f"{HERE}/trials.py", target, i, pid] + ([arg] if arg else [])
    r = xs(*cmd, timeout=120)
    try: d = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: d = {"target": target, "trial": i, "error": "no JSON", "stderr": r.stderr[-800:]}
    d["warmup"] = (i == 0); d["t_wall"] = time.strftime("%H:%M:%S")
    with open(f"{OUT}/trials.jsonl", "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"  {target} #{i}: result={d.get('result')} opened={d.get('opened')} pointer_moved={d.get('pointer_moved')} {d.get('error','')}", flush=True)
    time.sleep(0.7)
    return d
def run_trials(targets, pid, arg=None):
    for t in targets:
        if isinstance(t, tuple): t, a = t
        else: a = arg
        for i in range(N + 1): trial(t, i, pid, a)

def setup_display(a11y="a11y-on"):
    xs("stop", DISP); print(xs("start", DISP, a11y).stdout.strip())
    h = home(); os.makedirs(f"{h}/Documents", exist_ok=True)
    open(f"{h}/Documents/report.txt", "w").write("hello\n"); open(f"{h}/note.txt", "w").write("a\n"); open(f"{h}/other.txt", "w").write("b\n")

def g_gtk3():
    setup_display(); log = f"{OUT}/gtk3-app.log"; spawn(["python3", f"{HERE}/gtk3app.py", log], "gtk3")
    pid = wait_app("gtk3app.py"); run_trials(["gtk3-saveas", "gtk3-recent", "gtk3-combo", "gtk3-context", "returntab",
                                       ("modal-sameconn", "File|Save As…|Save File"), ("dialog-default", "File|Save As…|Save File")], pid, log)
def g_qt():
    setup_display(); log = f"{OUT}/qt-app.log"; spawn(QTENV + ["python3", f"{HERE}/qtapp.py", log], "qt")
    pid = wait_app("qtapp.py"); run_trials(["qt-saveas", "qt-recent", "qt-combo", "qt-context", "returntab",
                                       ("modal-sameconn", "File|Save As…|Save File"), ("dialog-default", "File|Save As…|Save File")], pid, log)
def g_lo():
    setup_display(); h = home()
    spawn(["/opt/libreoffice26.8/program/soffice", "--calc", "--norestore", "--nologo", "--nolockcheck", f"-env:UserInstallation=file://{h}/lo"], "lo")
    pid = wait_app("soffice", 60); time.sleep(5); run_trials(["lo-format-cells", "lo-insert-cells", "lo-cell-context",
                                                    ("dialog-default", "Format|Cells...|Format Cells"), ("modal-sameconn", "Format|Cells...|Format Cells")], pid)
def g_editor():
    setup_display(); spawn(["gnome-text-editor", f"{home()}/note.txt"], "editor")
    pid = wait_app("gnome-text-editor"); time.sleep(2); run_trials(["editor-saveas"], pid)
def g_naut():
    setup_display(); spawn(["nautilus", "--new-window", f"{home()}/Documents"], "naut")
    pid = wait_app("org.gnome.Nautilus"); time.sleep(3); run_trials(["naut-rename-context", "naut-rename-direct"], pid)
def g_code():
    setup_display(); h = home()
    spawn([f"{APPS}/code/VSCode-linux-x64/code", "--no-sandbox", f"--user-data-dir={h}/vscode", f"--extensions-dir={h}/vsx",
           "--password-store=basic", "--disable-workspace-trust", "--skip-welcome", "--force-renderer-accessibility", "--new-window", f"{h}/other.txt"], "code")
    pid = wait_app("code", 60); time.sleep(8); run_trials(["code-recent", "code-context"], pid)
def g_chrome():
    setup_display(); h = home()
    spawn([f"{APPS}/chrome/opt/google/chrome/chrome", "--no-sandbox", "--test-type", f"--user-data-dir={h}/chrome", "--no-first-run",
           "--no-default-browser-check", "--password-store=basic", "--force-renderer-accessibility", f"file://{HERE}/pages/form.html"], "chrome")
    pid = wait_app("Google Chrome", 60); time.sleep(5); run_trials(["chrome-select"], pid)
    xs("stop", DISP); setup_display()
    spawn([f"{APPS}/chrome/opt/google/chrome/chrome", "--no-sandbox", "--test-type", f"--user-data-dir={home()}/chrome", "--no-first-run",
           "--no-default-browser-check", "--password-store=basic", "--force-renderer-accessibility", f"file://{HERE}/pages/hover.html"], "chrome2")
    pid = wait_app("Google Chrome", 60); time.sleep(5); run_trials(["chrome-hover", "chrome-context"], pid)
def g_settings():
    # Settings on these displays can show the machine's real Wi-Fi names: nothing here dumps its tree,
    # only the one combo row is read.
    setup_display(); spawn(["env", "XDG_CURRENT_DESKTOP=GNOME", "gnome-control-center", "power"], "settings")   # it refuses to start without this
    pid = wait_app("gnome-control-center", 40); time.sleep(4); run_trials(["settings-dropdown"], pid)

GROUPS = {"gtk3": g_gtk3, "qt": g_qt, "lo": g_lo, "editor": g_editor, "naut": g_naut, "code": g_code, "chrome": g_chrome, "settings": g_settings}
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for g in (sys.argv[1:] or list(GROUPS)):
        print(f"== {g}", flush=True)
        try: GROUPS[g]()
        except Exception as e: print("  group failed:", e, flush=True)
        finally: xs("stop", DISP)
