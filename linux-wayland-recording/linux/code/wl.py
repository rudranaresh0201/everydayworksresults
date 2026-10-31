"""Shared helpers: Mutter's RemoteDesktop service as a driver (it injects, it never watches), and AT-SPI tree search.
The driver's input takes the same path through Mutter as a virtual device, so apps receive ordinary Wayland input."""
import json, os, subprocess, time
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib

BTN_LEFT, BTN_RIGHT = 0x110, 0x111
XK = {"ctrl": 0xffe3, "shift": 0xffe1, "alt": 0xffe9, "super": 0xffeb, "esc": 0xff1b, "enter": 0xff0d, "tab": 0xff09,
      "down": 0xff54, "up": 0xff52, "left": 0xff51, "right": 0xff53, "home": 0xff50, "end": 0xff57, "f10": 0xffc7, "space": 0x20, "comma": 0x2c, "F12": 0xffc9, "pgdn": 0xff56, "pgup": 0xff55}

_BUS = Gio.bus_get_sync(Gio.BusType.SESSION)       # held for the whole run: Mutter ends a session when its creator's connection closes
def _bus(): return _BUS
def call(name, path, iface, method, args=None, rt=None, timeout=10000):
    return _bus().call_sync(name, path, iface, method, args, GLib.VariantType(rt) if rt else None, 0, timeout, None).unpack()

class Driver:
    """One RemoteDesktop session linked to one ScreenCast of the monitor. Absolute pointer motion needs the stream."""
    RD, SC = "org.gnome.Mutter.RemoteDesktop", "org.gnome.Mutter.ScreenCast"
    def __init__(self):
        self.rd = call(self.RD, "/org/gnome/Mutter/RemoteDesktop", self.RD, "CreateSession", None, "(o)")[0]
        sid = call(self.RD, self.rd, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (self.RD + ".Session", "SessionId")), "(v)")[0]
        self.sc = call(self.SC, "/org/gnome/Mutter/ScreenCast", self.SC, "CreateSession",
                       GLib.Variant("(a{sv})", ({"remote-desktop-session-id": GLib.Variant("s", sid)},)), "(o)")[0]
        self.connector = monitor()
        self.stream = call(self.SC, self.sc, self.SC + ".Session", "RecordMonitor",
                           GLib.Variant("(sa{sv})", (self.connector, {"cursor-mode": GLib.Variant("u", 1)})), "(o)")[0]
        self.node = None
        def on_added(_c, _s, _p, _i, _n, params, *_): self.node = params.unpack()[0]
        self.sub = _bus().signal_subscribe(self.SC, self.SC + ".Stream", "PipeWireStreamAdded", self.stream, None, 0, on_added)
        self._rdcall("Start")
        ctx = GLib.MainContext.default(); end = time.monotonic() + 5
        while self.node is None and time.monotonic() < end: ctx.iteration(False); time.sleep(0.01)
        p = call(self.SC, self.stream, "org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (self.SC + ".Stream",)), "(a{sv})")[0]
        self.size = tuple(p.get("Parameters", {}).get("size", (0, 0))); self.held = set()
        self.logical = logical(); self.k = scale()   # measured: at 1.25 the stream reports 1536 wide, but its pixels and pointer space are 1920
    def _rdcall(self, m, args=None): call(self.RD, self.rd, self.RD + ".Session", m, args)
    def key(self, sym, down): self._rdcall("NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, down)))
    def press(self, *names, gap=0.03):
        syms = [XK[n] if n in XK else ord(n) for n in names]
        for s in syms: self.key(s, True); time.sleep(gap)
        for s in reversed(syms): self.key(s, False); time.sleep(gap)
    def type(self, text, gap=0.09):
        for c in text: self.key(ord(c), True); time.sleep(0.015); self.key(ord(c), False); time.sleep(gap)
    def move(self, x, y):
        self._rdcall("NotifyPointerMotionAbsolute", GLib.Variant("(sdd)", (self.stream, float(x) * self.k, float(y) * self.k)))
    def button(self, b, down): self._rdcall("NotifyPointerButton", GLib.Variant("(ib)", (b, down)))
    def click(self, x, y, b=BTN_LEFT, hold=0.06, settle=0.25):
        self.move(x, y); time.sleep(settle); self.button(b, True); time.sleep(hold); self.button(b, False)
    def double(self, x, y):
        self.click(x, y); time.sleep(0.09); self.click(x, y, settle=0)
    def drag(self, x0, y0, x1, y1, steps=12):
        self.move(x0, y0); time.sleep(0.25); self.button(BTN_LEFT, True); time.sleep(0.08)
        for i in range(1, steps + 1): self.move(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps); time.sleep(0.03)
        time.sleep(0.08); self.button(BTN_LEFT, False)
    def wheel(self, clicks):
        for _ in range(abs(clicks)):
            self._rdcall("NotifyPointerAxisDiscrete", GLib.Variant("(ui)", (0, 1 if clicks > 0 else -1))); time.sleep(0.05)
    def release_all(self):
        for s in list(XK.values()): 
            try: self.key(s, False)
            except Exception: pass
    def stop(self):
        try: self._rdcall("Stop")
        except Exception: pass

def monitor():
    st = call("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", "GetCurrentState")
    return st[1][0][0][0]
def logical():
    """Logical size of the first monitor: current mode's pixels divided by its scale."""
    st = call("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", "GetCurrentState")
    m = next(m for m in st[1][0][1] if m[6].get("is-current")); sc = st[2][0][2]
    return round(m[1] / sc), round(m[2] / sc)
def scale():
    st = call("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", "GetCurrentState")
    return st[2][0][2]

def frame(node, out):
    """One frame from the PipeWire stream to a PNG."""
    try:
        subprocess.run(["gst-launch-1.0", "-q", "pipewiresrc", f"path={node}", "keepalive-time=100", "num-buffers=3", "!", "videoconvert", "!", "pngenc", "snapshot=false",
                        "!", "multifilesink", f"location={out}", "max-files=1"], timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired: return False
    return os.path.exists(out) and os.path.getsize(out) > 0

def origin(fr, screen, work=None):
    """Top-left of a maximised window's surface. fr = its frame size, which on GTK3 includes 26 px of invisible shadow on each side.
    The work area is what the desktop leaves free: measured from a shadowless GTK4 window, default dock 67 left and top bar 32."""
    wx, wy, ww, wh = work or tuple(map(int, os.environ.get("WLR_WORK", f"0,32,{screen[0]},{screen[1]-32}").split(",")))
    return (wx - (fr[2] - ww) / 2, wy - (fr[3] - wh) / 2)
def apps():
    d = Atspi.get_desktop(0); return [d.get_child_at_index(i) for i in range(d.get_child_count())]
MARK = b"--user-data-dir=/var/tmp/" + b"wlr-run/ho" + b"me"          # VS Code re-launches itself detached and loses the env tag; its --user-data-dir still names our folder
def tagged(pid, tag="WLR_TEST=1"):
    """Is this process one this experiment launched? Only those are ever read."""
    try:
        if tag.encode() in open(f"/proc/{pid}/environ", "rb").read().split(b"\0"): return True
        return MARK in open(f"/proc/{pid}/cmdline", "rb").read()
    except OSError: return False
def cleanup():
    """Kill what this experiment started: carries our env tag or our exact --user-data-dir. Never by app name, and never a shell that merely mentions the path."""
    me = os.getpid()
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            if int(p) != me and tagged(int(p)): os.kill(int(p), 15)
        except OSError: pass
def find_app(tag="WLR_TEST=1", name=None):
    for a in apps():
        try:
            if name and name.lower() not in (a.get_name() or "").lower(): continue
            if name is None or tagged(a.get_process_id(), tag): 
                if tagged(a.get_process_id(), tag): return a
        except GLib.Error: pass
def walk(n, depth=0, maxd=40, limit=20000):
    """Depth-first over the tree, skipping nodes that fail."""
    stack, seen = [(n, 0)], 0
    while stack and seen < limit:
        x, d = stack.pop(); seen += 1
        yield x, d
        if d >= maxd: continue
        try: c = x.get_child_count()
        except GLib.Error: continue
        for i in range(min(c, 800) - 1, -1, -1):
            try:
                k = x.get_child_at_index(i)
                if k: stack.append((k, d + 1))
            except GLib.Error: pass
def role(n):
    try: return n.get_role_name()
    except GLib.Error: return ""
def name(n):
    try: return n.get_name() or ""
    except GLib.Error: return ""
def ext(n, kind=Atspi.CoordType.SCREEN):
    e = n.get_extents(kind); return (e.x, e.y, e.width, e.height)
def showing(n):
    try:
        s = n.get_state_set(); return s.contains(Atspi.StateType.SHOWING) and s.contains(Atspi.StateType.VISIBLE)
    except GLib.Error: return False
def jlog(path, **kw):
    with open(path, "a") as f: f.write(json.dumps(kw, ensure_ascii=False) + "\n")
