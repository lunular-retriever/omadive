import QtQuick
import Quickshell
import Quickshell.Wayland

ShellRoot {
    id: root
    property real px: Number(Quickshell.env("DIVE_HIGHLIGHT_X"))
    property real py: Number(Quickshell.env("DIVE_HIGHLIGHT_Y"))
    Timer { interval: Number(Quickshell.env("DIVE_HIGHLIGHT_MS")); running: true; onTriggered: Qt.quit() }
    Variants {
        model: Quickshell.screens
        PanelWindow {
            required property var modelData
            screen: modelData
            visible: screen.name === Quickshell.env("DIVE_HIGHLIGHT_MONITOR")
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            color: "transparent"
            mask: Region {}
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "omarchy-dive-highlight"
            Rectangle {
                x: root.px - 24; y: root.py - 24
                width: 48; height: 48; radius: 24
                color: "transparent"; border.width: 3; border.color: Quickshell.env("DIVE_HIGHLIGHT_COLOR") || "#7dd3fc"
                Rectangle { anchors.centerIn: parent; width: 64; height: 64; radius: 32; color: "transparent"; border.width: 1; border.color: parent.border.color; opacity: 0.6 }
            }
        }
    }
}
