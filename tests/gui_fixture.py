"""Disposable native desktop fixture for manual end-to-end testing."""

from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton, QVBoxLayout
from PySide6.QtCore import Qt

app = QApplication([])
app.setApplicationName("omarchy-dive-fixture")
app.setDesktopFileName("omarchy-dive-fixture")
w = QWidget()
w.setWindowTitle("Dive validation fixture")
w.resize(650, 400)
layout = QVBoxLayout(w)
label = QLabel("Unclicked")
label.setAlignment(Qt.AlignmentFlag.AlignCenter)
button = QPushButton("ValidationButton")


def clicked():
    label.setText("Clicked")
    print("fixture clicked", flush=True)


button.clicked.connect(clicked)
danger = QPushButton("Delete test item")
danger.clicked.connect(lambda: print("fixture consequential clicked", flush=True))
layout.addWidget(label)
layout.addWidget(button)
layout.addWidget(danger)
w.show()
app.exec()
