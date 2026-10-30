#!/usr/bin/python3
"""Holds Composite redirection open for as long as it runs, as a run's capture service would.
Redirection belongs to the X connection that asked for it, and ends when that connection closes.
  keeper.py sub        every top-level window, from now on (XCompositeRedirectSubwindows on the root)
  keeper.py win ID     one window (XCompositeRedirectWindow), the form the spec shows"""
import signal, sys, time
sys.path.insert(0, "/var/tmp/whd-pylib")
from Xlib import display
from Xlib.ext import composite
d = display.Display(); root = d.screen().root
if sys.argv[1] == "sub":
    root.composite_redirect_subwindows(composite.RedirectAutomatic)
else:
    w = d.create_resource_object("window", int(sys.argv[2]))
    # Redirect the top-level: Openbox's frame, the child of the root.
    while True:
        p = w.query_tree().parent
        if p.id == root.id: break
        w = p
    w.composite_redirect_window(composite.RedirectAutomatic)
d.sync(); print("ready", flush=True)
signal.pause()
