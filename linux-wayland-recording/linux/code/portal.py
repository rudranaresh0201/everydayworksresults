#!/usr/bin/python3
"""Task 6: the ScreenCast portal exactly as the spec asks: MONITOR, multiple, cursor EMBEDDED, persist_mode 2.
Writes what happens to OUT.jsonl. Keeps the token in TOKENFILE. Optionally counts frames for --secs.
  portal.py OUT.jsonl LABEL TOKENFILE [--use-token] [--register APPID] [--secs N] [--timeout N]
With --register, calls org.freedesktop.host.portal.Registry.Register before anything else, as the portal asks of host apps."""
import json, os, subprocess, sys, time
import gi; from gi.repository import Gio, GLib
OUT, LABEL, TOK = sys.argv[1:4]; opt = sys.argv[4:]
USE = "--use-token" in opt
def val(k, d=None): return opt[opt.index(k) + 1] if k in opt else d
REG, SECS, TO = val("--register"), float(val("--secs", 0)), float(val("--timeout", 90))
bus = Gio.bus_get_sync(Gio.BusType.SESSION); PN = "org.freedesktop.portal.Desktop"; PP = "/org/freedesktop/portal/desktop"; SC = "org.freedesktop.portal.ScreenCast"
rec = {"label": LABEL, "t_wall": time.strftime("%F %T"), "use_token": USE, "register": REG, "unit": open("/proc/self/cgroup").read().strip().split("/")[-1]}
if REG:
    try: bus.call_sync(PN, PP, "org.freedesktop.host.portal.Registry", "Register", GLib.Variant("(sa{sv})", (REG, {})), None, 0, 5000, None); rec["register_result"] = "ok"
    except GLib.Error as x: rec["register_result"] = str(x)[:160]
loop = GLib.MainLoop(); uniq = bus.get_unique_name()[1:].replace(".", "_"); seq = [0]
def request(method, args_fn):
    """Portal calls answer later, on a Request object whose path we can predict from a token we pick."""
    seq[0] += 1; tok = f"wlr{os.getpid()}_{seq[0]}"; path = f"/org/freedesktop/portal/desktop/request/{uniq}/{tok}"; box = {}
    def on(_c, _s, _p, _i, _n, params, *_): box["r"] = params.unpack(); loop.quit()
    sub = bus.signal_subscribe(PN, "org.freedesktop.portal.Request", "Response", path, None, 0, on)
    t0 = time.monotonic(); bus.call_sync(PN, PP, SC, method, args_fn(tok), None, 0, 30000, None)
    src = GLib.timeout_add(int(TO * 1000), lambda: (loop.quit(), False)[1]); loop.run()
    bus.signal_unsubscribe(sub)
    try: GLib.source_remove(src)
    except Exception: pass
    return box.get("r"), round((time.monotonic() - t0) * 1000)
V = GLib.Variant
r, _ = request("CreateSession", lambda t: V("(a{sv})", ({"handle_token": V("s", t), "session_handle_token": V("s", f"s{os.getpid()}")},)))
sess = r[1]["session_handle"]; rec["version"] = bus.call_sync(PN, PP, "org.freedesktop.DBus.Properties", "Get", V("(ss)", (SC, "version")), None, 0, 3000, None).unpack()[0]
o = {"types": V("u", 1), "multiple": V("b", True), "cursor_mode": V("u", 2), "persist_mode": V("u", 2)}
if USE and os.path.exists(TOK): o["restore_token"] = V("s", open(TOK).read().strip())
r, ms = request("SelectSources", lambda t: V("(oa{sv})", (sess, {**o, "handle_token": V("s", t)}))); rec["select_code"], rec["select_ms"] = (r[0] if r else "timeout"), ms
print("portal: waiting for the Start response; a dialog appears unless the token works", flush=True)
r, ms = request("Start", lambda t: V("(osa{sv})", (sess, "", {"handle_token": V("s", t)})))
rec["start_ms"] = ms; rec["start_code"] = r[0] if r else "timeout"
if r and r[0] == 0:
    res = r[1]; rec["streams"] = [(s[0], {k: v for k, v in s[1].items() if k in ("size", "position", "source_type")}) for s in res.get("streams", [])]
    rec["got_token"] = bool(res.get("restore_token")); rec["token_same"] = (USE and os.path.exists(TOK) and res.get("restore_token") == open(TOK).read().strip()) if res.get("restore_token") else None
    if res.get("restore_token"): open(TOK, "w").write(res["restore_token"])
    if SECS and rec["streams"]:
        m = Gio.UnixFDList.new(); rv, fds = bus.call_with_unix_fd_list_sync(PN, PP, SC, "OpenPipeWireRemote", V("(oa{sv})", (sess, {})), GLib.VariantType("(h)"), 0, 5000, None, None)
        fd = fds.get(rv.unpack()[0]); node = rec["streams"][0][0]
        os.set_inheritable(fd, True); log = f"{OUT}.frames.txt"; open(log, "w").close()
        # Counts buffers as they arrive, clock = monotonic. Nothing is saved. Run in a child so PipeWire gets the fd plainly.
        # the stream's node id is not its target: pipewiresrc matches on object.serial, so read it from pw-dump
        serial = next((n["info"]["props"].get("object.serial") for n in json.loads(subprocess.run("pw-dump Node", shell=True, capture_output=True, text=True).stdout) if n["id"] == node), node); rec["serial"] = serial
        code = f"""
import gi, time, json
gi.require_version("Gst", "1.0")
from gi.repository import Gst, GLib
Gst.init(None); ts = []
p = Gst.parse_launch("pipewiresrc fd={fd} path={node} do-timestamp=true ! videoconvert ! fakesink name=s signal-handoffs=true sync=false")
p.get_by_name("s").connect("handoff", lambda *a: ts.append(time.monotonic()))
p.set_state(Gst.State.PLAYING); l = GLib.MainLoop(); GLib.timeout_add(int({SECS} * 1000), l.quit); l.run(); p.set_state(Gst.State.NULL)
print(json.dumps(ts))
"""
        c = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, pass_fds=[fd], timeout=SECS + 15)
        if "--debug" in opt:
            d = subprocess.run("pw-dump Node", shell=True, capture_output=True, text=True).stdout
            nodes = json.loads(d) if d.strip() else []
            rec["pw_nodes"] = [(n["id"], n["info"]["props"].get("object.serial"), n["info"]["props"].get("node.name"), n["info"]["props"].get("media.class"), n["info"].get("state")) for n in nodes if "Video" in str(n["info"]["props"].get("media.class"))]
            rec["gst"] = {}
            sr = next((n[1] for n in rec["pw_nodes"] if n[0] == node), node)
            for name, args in (("fd+serial", [f"fd={fd}", f"target-object={sr}"]), ("serial", [f"target-object={sr}"]), ("fd+serial+keepalive", [f"fd={fd}", f"target-object={sr}", "keepalive-time=100"]), ("serial+keepalive+always", [f"target-object={sr}", "keepalive-time=100", "always-copy=true"])):
                try:
                    g = subprocess.run(["gst-launch-1.0", "-m", "pipewiresrc", *args, "num-buffers=3", "!", "fakesink"], capture_output=True, text=True, pass_fds=[fd], timeout=7); rec["gst"][name] = "rc%d " % g.returncode + (g.stdout + g.stderr)[-300:]
                except subprocess.TimeoutExpired as x: rec["gst"][name] = "timeout: " + str(x.stdout)[-200:]
        try: ts = json.loads(c.stdout.strip().splitlines()[-1])
        except Exception: ts = []; rec["frame_err"] = c.stderr[-200:]
        gaps = sorted((b - a) * 1000 for a, b in zip(ts, ts[1:]))
        rec["frames"] = len(ts); rec["fps"] = round(len(ts) / SECS, 2); rec["gap_ms"] = {"median": round(gaps[len(gaps) // 2], 1), "p10": round(gaps[len(gaps) // 10], 1), "p90": round(gaps[len(gaps) * 9 // 10], 1), "max": round(gaps[-1], 1)} if len(gaps) > 3 else None
open(OUT, "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec))
