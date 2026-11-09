#!/usr/bin/python3
"""A small GTK 3 test window with a classic menu bar (GNOME's own apps no longer have one).
File: New Ctrl+N, Open Ctrl+O, Open Recent > (a.txt, b.txt), Save Ctrl+S, Save As... Ctrl+Shift+S, Quit Ctrl+Q
Edit: Undo Ctrl+Z, Redo Ctrl+Shift+Z, Cut Ctrl+X, Copy Ctrl+C, Paste Ctrl+V, Select All Ctrl+A, Find... Ctrl+F, Preferences (no shortcut)
Body: a label with a right-click menu (Rename, Delete), a combo box (Travel/Meals/Office),
two text fields and an OK button that is the window's default.
Every activation is written to the file given as argv[1] (one line per event), so a result
is checked from outside the app, not from the tree."""
import sys, gi, time
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk
LOG = open(sys.argv[1] if len(sys.argv) > 1 else "/dev/null", "a", buffering=1)
def log(what): LOG.write(f"{time.monotonic():.6f} {what}\n")

w = Gtk.Window(title="GTK3 menu test"); w.set_default_size(500, 320)
acc = Gtk.AccelGroup(); w.add_accel_group(acc)
v = Gtk.VBox(); w.add(v)
bar = Gtk.MenuBar(); v.pack_start(bar, False, False, 0)

def item(menu, label, key=None, mods=0, cb=None):
    it = Gtk.MenuItem.new_with_mnemonic(label)
    it.connect("activate", cb or (lambda *_: log("menu " + label.replace("_", ""))))
    if key: it.add_accelerator("activate", acc, Gdk.keyval_from_name(key), mods, Gtk.AccelFlags.VISIBLE)
    menu.append(it); return it

C, S = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK
def save_as(*_):
    log("menu Save As")
    d = Gtk.FileChooserDialog(title="Save File", parent=w, action=Gtk.FileChooserAction.SAVE)
    d.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Save", Gtk.ResponseType.ACCEPT)
    d.set_default_response(Gtk.ResponseType.ACCEPT); d.set_current_name("untitled.txt")
    r = d.run(); log(f"saveas-dialog response {r}"); d.destroy()

top = Gtk.MenuItem.new_with_mnemonic("_File"); m = Gtk.Menu(); top.set_submenu(m); bar.append(top)
item(m, "_New", "n", C); item(m, "_Open", "o", C)
rec = Gtk.MenuItem.new_with_mnemonic("Open _Recent"); rm = Gtk.Menu(); rec.set_submenu(rm); m.append(rec)
item(rm, "a.txt"); item(rm, "b.txt")
item(m, "_Save", "s", C); item(m, "Save _As…", "s", C | S, save_as); item(m, "_Quit", "q", C)
top = Gtk.MenuItem.new_with_mnemonic("_Edit"); m = Gtk.Menu(); top.set_submenu(m); bar.append(top)
for l, k, mo in [("_Undo", "z", C), ("_Redo", "z", C | S), ("Cu_t", "x", C), ("_Copy", "c", C), ("_Paste", "v", C),
                 ("Select _All", "a", C), ("_Find…", "f", C), ("Pr_eferences", None, 0)]:
    item(m, l, k, mo)

ev = Gtk.EventBox(); lab = Gtk.Label(label="report.txt"); ev.add(lab); v.pack_start(ev, False, False, 8)
ctx = Gtk.Menu(); item(ctx, "Rename"); item(ctx, "Delete"); ctx.show_all(); ctx.attach_to_widget(ev)
def popup(_w, e):
    if e.button == 3: log("context opened by button 3"); ctx.popup_at_pointer(e)
ev.connect("button-press-event", popup)
# keyboard way to the same menu (Menu key / Shift+F10), as GTK widgets do
ev.set_can_focus(True)
ev.connect("popup-menu", lambda *_: (log("context opened by popup-menu signal"), ctx.popup_at_widget(ev, Gdk.Gravity.SOUTH, Gdk.Gravity.NORTH, None), True)[-1])

cb = Gtk.ComboBoxText(); [cb.append_text(t) for t in ("Travel", "Meals", "Office")]; cb.set_active(0)
cb.connect("changed", lambda c: log("combo " + c.get_active_text())); v.pack_start(cb, False, False, 4)
e1 = Gtk.Entry(); e1.set_placeholder_text("First"); e2 = Gtk.Entry(); e2.set_placeholder_text("Second")
e1.set_activates_default(True); e2.set_activates_default(True)
for e, n in ((e1, "First"), (e2, "Second")):
    e.get_accessible().set_name(n); e.connect("focus-in-event", lambda _w, _e, n=n: log("focus " + n)); v.pack_start(e, False, False, 2)
ok = Gtk.Button(label="OK"); ok.set_can_default(True); ok.connect("clicked", lambda *_: log("OK clicked"))
v.pack_start(ok, False, False, 4); ok.grab_default()
w.connect("destroy", Gtk.main_quit); w.show_all(); log("started"); Gtk.main()
