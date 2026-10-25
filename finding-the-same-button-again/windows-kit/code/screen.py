"""The two things the hit test needs from the OS, outside the accessibility API:
where the mouse is, and where the window's top-left corner is on screen. The
dumper's bounds are window-relative (accessibility-tree-first-look: GTK4 gives
no screen coordinates), so mouse - window origin = the point to hit-test.

Linux (X11 only): xdotool and xprop. Wayland lets no program read either.
Windows: user32 through ctypes, DPI-aware (per-monitor v2) like the dumper, so the
mouse and the element bounds are both physical pixels at 150% scaling. The dumper
reports the window's screen rectangle and HWND itself (WindowInfo).
"""

import shutil
import subprocess
import sys

WINDOWS = sys.platform == "win32"
if WINDOWS:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def mouse():
    """Mouse position in screen pixels."""
    if sys.platform.startswith("linux"):
        out = dict(line.split("=", 1) for line in run("xdotool", "getmouselocation", "--shell").split())
        return int(out["X"]), int(out["Y"])
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move_mouse(x, y):
    """Put the mouse at screen pixel x, y (never clicks)."""
    if WINDOWS:
        user32.SetCursorPos(int(x), int(y))
    else:
        run("xdotool", "mousemove", "--sync", str(x), str(y))


def x_window(pid, title):
    """The X window of this process whose title equals the accessible window's title."""
    ids = run("xdotool", "search", "--onlyvisible", "--pid", str(pid)).split()
    for wid in ids:
        try:
            if run("xdotool", "getwindowname", wid).rstrip("\n") == title:
                return wid
        except subprocess.CalledProcessError:
            continue
    return None


def toolkit_origin(snap):
    """Origin from the toolkit's own screen coordinates (AT-SPI DESKTOP_COORDS).
    LibreOffice answers these correctly; GTK4 answers 0,0, so it is never used for GTK4.
    LibreOffice's window node extends 21 px above the X window (the title bar),
    which is why the X-window rule below put its menu bar 40 px too low."""
    import pyatspi
    w = snap["window"]
    for app in pyatspi.Registry.getDesktop(0):
        if app is None or app.get_process_id() != w["pid"]:
            continue
        for frame in app:
            if frame is not None and frame.name == w["title"]:
                comp = frame.queryComponent()
                sx, sy, _, _ = comp.getExtents(pyatspi.DESKTOP_COORDS)
                wx, wy, _, _ = comp.getExtents(pyatspi.WINDOW_COORDS)
                return (sx - wx, sy - wy), {"rule": "toolkit's own screen coordinates", "frame_screen": [sx, sy], "frame_window": [wx, wy],
                                            "origin": [sx - wx, sy - wy]}
    sys.exit(f"pid {w['pid']} has no accessible window titled {w['title']!r}")


def window_origin(snap):
    """Screen position of the point the dumper's window-relative bounds start from.

    GTK4 draws its own frame and, under a compositor, a shadow around it; the X
    window then includes that shadow and _GTK_FRAME_EXTENTS says how wide it is.
    Which origin AT-SPI's window coordinates use is decided from the sizes, not
    assumed: the accessible window's width is compared with the X window's width
    with and without the shadow. Anything else stops with an error.
    """
    if WINDOWS:
        # windows.rs subtracts exactly this corner from every node's box.
        left, top, _, _ = snap["window"]["screen_rect"]
        return (left, top), {"rule": "UIA window rectangle (dumper)", "origin": [left, top]}
    if not shutil.which("xdotool"):
        sys.exit("xdotool missing")
    if not snap["window"]["toolkit"].upper().startswith("GTK 4"):
        return toolkit_origin(snap)
    w = snap["window"]
    wid = x_window(w["pid"], w["title"])
    if wid is None:
        sys.exit(f"no X window for pid {w['pid']} titled {w['title']!r} (is this an X11 session?)")
    geo = dict(line.split("=", 1) for line in run("xdotool", "getwindowgeometry", "--shell", wid).split())
    gx, gy, gw = int(geo["X"]), int(geo["Y"]), int(geo["WIDTH"])
    ext = run("xprop", "-id", wid, "_GTK_FRAME_EXTENTS")
    l = r = t = b = 0
    if "=" in ext:
        l, r, t, b = (int(v) for v in ext.split("=", 1)[1].split(","))
    root = snap["nodes"][0]["bounds"]
    info = {"x_window": wid, "x_geometry": [gx, gy, gw, int(geo["HEIGHT"])], "gtk_frame_extents": [l, r, t, b],
            "accessible_window_bounds": root}
    if root is None:
        sys.exit("the window node has no bounds")
    if abs(root["w"] - gw) <= 1:
        info["rule"] = "accessible window = X window"
        origin = (gx, gy)
    elif abs(root["w"] - (gw - l - r)) <= 1:
        info["rule"] = "accessible window = X window minus GTK shadow"
        origin = (gx + l, gy + t)
    else:
        sys.exit(f"cannot line up the accessible window with the X window: {info}")
    # The window node itself may not start at 0,0 in its own coordinates.
    origin = (origin[0] - root["x"], origin[1] - root["y"])
    info["origin"] = list(origin)
    return origin, info


def unmaximize(wid):
    """Ask the window manager to un-maximize (EWMH _NET_WM_STATE, remove). xdotool
    3.2016 has no windowstate command, so the client message is sent with Xlib."""
    import ctypes
    x = ctypes.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
    x.XFlush.argtypes = [ctypes.c_void_p]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]

    class ClientMessage(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                    ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                    ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]

    class XEvent(ctypes.Union):
        _fields_ = [("xclient", ClientMessage), ("pad", ctypes.c_long * 24)]

    dpy = x.XOpenDisplay(None)
    if not dpy:
        return  # no X display: nothing to un-maximize
    atom = lambda name: x.XInternAtom(dpy, name, 0)
    ev = XEvent()
    ev.xclient.type = 33  # ClientMessage
    ev.xclient.send_event = 1
    ev.xclient.window = int(wid)
    ev.xclient.message_type = atom(b"_NET_WM_STATE")
    ev.xclient.format = 32
    ev.xclient.data[:] = [0, atom(b"_NET_WM_STATE_MAXIMIZED_VERT"), atom(b"_NET_WM_STATE_MAXIMIZED_HORZ"), 1, 0]  # 0 = remove
    x.XSendEvent(dpy, x.XDefaultRootWindow(dpy), 0, (1 << 20) | (1 << 19), ctypes.byref(ev))
    x.XFlush(dpy)
    x.XCloseDisplay(dpy)


def resize(snap, width, height):
    """Set the window's size (X11: xdotool). Used for the "resize" situation."""
    if WINDOWS:
        r = snap["window"]["screen_rect"]
        user32.MoveWindow(wintypes.HWND(snap["window"]["hwnd"]), r[0], r[1], width, height, True)
        return
    wid = x_window(snap["window"]["pid"], snap["window"]["title"])
    run("xdotool", "windowsize", "--sync", wid, str(width), str(height))


def close(snap):
    """Ask the window to close (WM_CLOSE), as its own close button would.
    On Windows this also closes one Explorer window without stopping explorer.exe."""
    if WINDOWS:
        user32.PostMessageW(wintypes.HWND(snap["window"]["hwnd"]), 0x0010, 0, 0)
    else:
        run("xdotool", "windowclose", x_window(snap["window"]["pid"], snap["window"]["title"]))


def place(snap, x, y, width, height):
    """Put the window at a fixed place and size, so every app starts the same way."""
    if WINDOWS:
        hwnd = wintypes.HWND(snap["window"]["hwnd"])
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE: a maximized window ignores MoveWindow
        user32.MoveWindow(hwnd, x, y, width, height, True)
        return
    wid = x_window(snap["window"]["pid"], snap["window"]["title"])
    unmaximize(wid)  # LibreOffice reopens maximized; a maximized window ignores move/size
    run("xdotool", "windowmove", "--sync", wid, str(x), str(y))
    run("xdotool", "windowsize", "--sync", wid, str(width), str(height))
