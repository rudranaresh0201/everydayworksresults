#!/usr/bin/python3
"""A small window with one magenta button named TargetBtn, in the toolkit asked for: gtk4, gtk3, qt."""
import sys
kind = sys.argv[1]; CSS = b".target{background:#ff00ff;background-image:none;color:#ff00ff;border:0;box-shadow:none;min-width:120px;min-height:60px}"
if kind == "qt":
    sys.path.insert(0, "/var/tmp/lvd-qt")
    from PySide6.QtWidgets import QApplication, QWidget, QPushButton
    a = QApplication(sys.argv); w = QWidget(); w.resize(460, 320); w.setWindowTitle("coord qt")
    b = QPushButton("TargetBtn", w); b.setAccessibleName("TargetBtn"); b.setGeometry(150, 120, 120, 60); b.setStyleSheet("background:#ff00ff;color:#ff00ff;border:0"); w.show(); sys.exit(a.exec())
import gi
gi.require_version("Gtk", "4.0" if kind == "gtk4" else "3.0")
from gi.repository import Gtk, Gdk
if kind == "gtk4":
    def act(app):
        p = Gtk.CssProvider(); p.load_from_data(CSS); Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), p, 800)
        w = Gtk.ApplicationWindow(application=app, title="coord gtk4", default_width=460, default_height=320)
        b = Gtk.Button(label="TargetBtn", halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER); b.add_css_class("target"); w.set_child(b); w.present()
    a = Gtk.Application(application_id="com.everydayhabit.CoordGtk4"); a.connect("activate", act); a.run([])
else:
    p = Gtk.CssProvider(); p.load_from_data(CSS); Gtk.init(); Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, 800)
    w = Gtk.Window(title="coord gtk3"); w.set_default_size(460, 320); b = Gtk.Button(label="TargetBtn", halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER); b.get_style_context().add_class("target"); w.add(b); w.connect("destroy", Gtk.main_quit); w.show_all(); Gtk.main()
