"""Disposable UI with a multi-stage settings flow for live M8 checks."""

from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton, QCheckBox, QVBoxLayout

app = QApplication([])
app.setApplicationName("omarchy-dive-context-fixture")
app.setDesktopFileName("omarchy-dive-context-fixture")
window = QWidget()
window.setWindowTitle("Dive context validation")
window.resize(650, 400)
layout = QVBoxLayout(window)
status = QLabel("Large text disabled")
settings = QPushButton("Settings")
large = QCheckBox("Large text")
layout.addWidget(status)
layout.addWidget(settings)
layout.addWidget(large)
large.hide()
settings.clicked.connect(lambda: (large.show(), settings.hide()))


def changed(checked):
    status.setText("Large text enabled" if checked else "Large text disabled")
    font = status.font()
    font.setPointSize(24 if checked else 12)
    status.setFont(font)
    print("Large text enabled" if checked else "Large text disabled", flush=True)


large.toggled.connect(changed)
window.show()
app.exec()
