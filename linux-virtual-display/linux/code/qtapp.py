#!/usr/bin/python3
"""A small Qt 6 test window: one text field, one button, one label. No Qt desktop app is installed here."""
import sys
sys.path.insert(0, "/var/tmp/lvd-qt")
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLineEdit, QPushButton, QLabel
a = QApplication(sys.argv); w = QWidget(); w.setWindowTitle("Qt test"); w.resize(420, 220)
v = QVBoxLayout(w); e = QLineEdit(); e.setAccessibleName("Field"); b = QPushButton("Press me"); l = QLabel("pressed 0"); n = [0]
def on(): n[0] += 1; l.setText(f"pressed {n[0]}")
b.clicked.connect(on); v.addWidget(e); v.addWidget(b); v.addWidget(l); w.show(); sys.exit(a.exec())
