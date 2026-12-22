"""Interactive verification of empty layer-shell input region."""

from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QLineEdit, QVBoxLayout
from PySide6.QtCore import QTimer
from dive.highlight import Highlight
from dive import desktop

app = QApplication([])
app.setApplicationName("omarchy-dive-fixture")
window = QWidget()
window.setWindowTitle("Dive highlight validation")
layout = QVBoxLayout(window)
button = QPushButton("Click through marker")
field = QLineEdit()
layout.addWidget(button)
layout.addWidget(field)
window.show()
marker = Highlight()
clicked = []
button.clicked.connect(lambda: clicked.append(True))


def test():
    win = desktop.hypr("activewindow")
    assert win["title"] == window.windowTitle(), "Fixture not focused"
    pos = button.geometry().center()
    print(
        "fixture", win["at"], win["size"], window.size(), button.geometry(), flush=True
    )
    x, y = win["at"][0] + pos.x(), win["at"][1] + pos.y()
    marker.show(x, y, 6)
    QTimer.singleShot(1000, lambda: interact(x, y))


def interact(x, y):
    assert marker.process.poll() is None, "Marker exited early"
    desktop.move(x, y)
    QTimer.singleShot(200, lambda: click_and_type(x, y))


def click_and_type(x, y):
    desktop.pointer("click", "left")
    print("clicked geometry", x, y, desktop.hypr("cursorpos"), flush=True)
    QTimer.singleShot(350, type_text)


def type_text():
    desktop.shortcut("Tab")
    QTimer.singleShot(150, lambda: desktop.write_text("click-through"))
    QTimer.singleShot(450, verify)


def verify():
    assert clicked and field.text() == "click-through", (clicked, field.text())
    assert marker.process.poll() is None
    print("Click and keyboard input received while marker visible", flush=True)
    QTimer.singleShot(5500, expire)


def expire():
    assert marker.process.poll() is None, "Persistent overlay exited"
    pid = marker.process.pid
    print("Marker expired automatically", flush=True)
    marker.show(100, 100, 6)
    marker.clear()
    assert marker.process.pid == pid and marker.key is None
    print("Cancellation clears marker", flush=True)
    app.quit()


QTimer.singleShot(700, test)
QTimer.singleShot(12000, lambda: app.exit(1))
app.aboutToQuit.connect(marker.close)
raise SystemExit(app.exec())
