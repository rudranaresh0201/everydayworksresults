#!/usr/bin/python3
"""The same test window in Qt 6 (PySide6 from /var/tmp/lvd-qt): menu bar with the same items and
shortcuts, a right-click menu on a label, a combo box, two fields and a default OK button.
Every activation is logged to argv[1]."""
import sys, time
sys.path.insert(0, "/var/tmp/lvd-qt")
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel, QComboBox,
                               QLineEdit, QPushButton, QMenu, QFileDialog, QDialog, QDialogButtonBox)
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtCore import Qt
LOG = open(sys.argv[1] if len(sys.argv) > 1 else "/dev/null", "a", buffering=1)
def log(what): LOG.write(f"{time.monotonic():.6f} {what}\n")

a = QApplication(sys.argv[:1]); w = QMainWindow(); w.setWindowTitle("Qt menu test"); w.resize(500, 320)
def act(menu, text, key=None, cb=None):
    x = QAction(text, w)
    if key: x.setShortcut(QKeySequence(key))
    x.triggered.connect(cb or (lambda *_: log("menu " + text.replace("&", ""))))
    menu.addAction(x); return x
def save_as(*_):
    log("menu Save As")
    d = QFileDialog(w, "Save File"); d.setAcceptMode(QFileDialog.AcceptSave)
    d.setOption(QFileDialog.DontUseNativeDialog, True); d.selectFile("untitled.txt")
    r = d.exec(); log(f"saveas-dialog response {r}")
f = w.menuBar().addMenu("&File")
act(f, "&New", "Ctrl+N"); act(f, "&Open", "Ctrl+O")
r = f.addMenu("Open &Recent"); act(r, "a.txt"); act(r, "b.txt")
act(f, "&Save", "Ctrl+S"); act(f, "Save &As…", "Ctrl+Shift+S", save_as); act(f, "&Quit", "Ctrl+Q")
e = w.menuBar().addMenu("&Edit")
for t, k in [("&Undo", "Ctrl+Z"), ("&Redo", "Ctrl+Shift+Z"), ("Cu&t", "Ctrl+X"), ("&Copy", "Ctrl+C"),
             ("&Paste", "Ctrl+V"), ("Select &All", "Ctrl+A"), ("&Find…", "Ctrl+F"), ("Pr&eferences", None)]:
    act(e, t, k)
c = QWidget(); v = QVBoxLayout(c); w.setCentralWidget(c)
lab = QLabel("report.txt"); lab.setContextMenuPolicy(Qt.CustomContextMenu); lab.setFocusPolicy(Qt.StrongFocus)
ctx = QMenu(w); act(ctx, "Rename"); act(ctx, "Delete")
lab.customContextMenuRequested.connect(lambda p: (log("context opened"), ctx.popup(lab.mapToGlobal(p))))
v.addWidget(lab)
cb = QComboBox(); cb.addItems(["Travel", "Meals", "Office"]); cb.setAccessibleName("Category")
cb.currentTextChanged.connect(lambda t: log("combo " + t)); v.addWidget(cb)
class Field(QLineEdit):
    def __init__(s, n): super().__init__(); s.n = n; s.setAccessibleName(n); s.setPlaceholderText(n)
    def focusInEvent(s, ev): log("focus " + s.n); super().focusInEvent(ev)
f1, f2 = Field("First"), Field("Second"); v.addWidget(f1); v.addWidget(f2)
ok = QPushButton("OK"); ok.setDefault(True); ok.clicked.connect(lambda: log("OK clicked")); v.addWidget(ok)
w.show(); log("started"); sys.exit(a.exec())
