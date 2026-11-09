#!/usr/bin/python3
"""A small GTK 3 window standing in for an X11 password prompt: with 'grab' it takes a keyboard grab
through GDK (XGrabKeyboard underneath), as pinentry and ssh-askpass do. It logs each key it receives
as a CATEGORY only, to argv[1].  grabber.py LOG grab|nograb"""
import sys, time, gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib
LOG = open(sys.argv[1], "w", buffering=1)
w = Gtk.Window(title="Password prompt stand-in"); w.set_default_size(300, 100)
e = Gtk.Entry(); e.set_visibility(False); w.add(e)
def key(_w, ev):
    c = "letter" if Gdk.keyval_to_unicode(ev.keyval) and chr(Gdk.keyval_to_unicode(ev.keyval)).isalpha() else "other"
    LOG.write(f"key {c} {time.monotonic():.6f}\n"); return False
w.connect("key-press-event", key)
def do_grab():
    if sys.argv[2] == "grab":
        seat = Gdk.Display.get_default().get_default_seat()
        st = seat.grab(w.get_window(), Gdk.SeatCapabilities.KEYBOARD, True, None, None, None)
        LOG.write(f"grab {st.value_nick}\n")
    else:
        LOG.write("grab none\n")
    return False
w.connect("destroy", Gtk.main_quit); w.show_all(); GLib.timeout_add(800, do_grab); Gtk.main()
