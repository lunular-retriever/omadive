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
button.clicked.connect(lambda: label.setText("Clicked"))
layout.addWidget(label)
layout.addWidget(button)
w.show()
app.exec()
