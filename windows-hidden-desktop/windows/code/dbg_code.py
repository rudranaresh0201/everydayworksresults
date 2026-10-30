"""Why does VS Code not open on the hidden desktop? Variants, then a control on Default."""
import json, os, subprocess, sys, time
from run_windows import *

snapshot_protected()
d = create_desktop()
dd = open_default()
OUT = os.path.join(HERE, "out", "run", "vscode-debug.jsonl")


def trial(label, desk, extra, wait=45):
    p = "vsdbg-" + label
    shutil.rmtree(prof(p), ignore_errors=True)
    env = clean_env()
    env["ELECTRON_ENABLE_LOGGING"] = "1"
    log = os.path.join(HERE, "out", f"vs-{label}.txt")
    if os.path.exists(log):
        os.remove(log)
    cmd = [CODE, "--user-data-dir", prof(p), "--extensions-dir", prof(p + "-ext"), "--disable-workspace-trust", "--skip-welcome", "--skip-release-notes", "--disable-updates", "--new-window", NOTE] + list(extra)
    base = set(desk_windows(dd))
    t0 = mono_ms()
    s = spawn_on(desk, subprocess.list2cmdline(cmd), stdout_path=log, env=env, no_window=False)
    res = dict(label=label, extra=extra, spawn=s.error, window_ms=None, where=None)
    hd = d if desk else dd
    while mono_ms() - t0 < wait * 1000:
        for h in desk_windows(hd):
            if klass(h) == "Chrome_WidgetWin_1" and (not desk or True) and (h not in base):
                res["window_ms"], res["where"] = round(mono_ms() - t0, 1), "hidden" if desk else "default"
                break
        if res["window_ms"] or s.exit_code() is not None:
            break
        time.sleep(0.1)
    res["exit"] = s.exit_code()
    res["elapsed"] = round(mono_ms() - t0, 1)
    time.sleep(2)
    res["n_procs"] = sum(1 for x in psutil.process_iter(["cmdline"]) if any(prof(p) in a for a in (x.info["cmdline"] or [])))
    res["hidden_classes"] = sorted({klass(h) for h in desk_windows(d, visible=False)})[:14]
    txt = open(log, encoding="utf8", errors="replace").read() if os.path.exists(log) else ""
    res["log_tail"] = txt[-500:]
    jl(OUT, res)
    print(json.dumps({k: v for k, v in res.items() if k != "hidden_classes"})[:900], flush=True)
    kill_by_cmdline(prof(p))
    kill_new([s.pid])
    time.sleep(1)
    return res


trial("copy-hidden", desk_path(), [], wait=45)
user32.CloseDesktop(d)
