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
                visible: instruction.text.length > 0
                x: Number(Quickshell.env("DIVE_GUIDE_X"))
                y: Number(Quickshell.env("DIVE_GUIDE_Y"))
                width: Number(Quickshell.env("DIVE_GUIDE_WIDTH"))
                height: instruction.implicitHeight + 44
                radius: 16
                color: Quickshell.env("DIVE_GUIDE_BG") || "#20242c"
                border.width: 1
                border.color: Quickshell.env("DIVE_HIGHLIGHT_COLOR") || "#7dd3fc"
                Text {
                    anchors { left: parent.left; top: parent.top; margins: 14 }
                    text: Quickshell.env("DIVE_GUIDE_HEADER") || "DIVE"
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    color: Quickshell.env("DIVE_HIGHLIGHT_COLOR") || "#7dd3fc"
                }
                Text {
                    id: instruction
                    anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 14; rightMargin: 14; topMargin: 30 }
                    text: Quickshell.env("DIVE_GUIDE_TEXT")
                    textFormat: Text.PlainText
                    font.pixelSize: 16
                    color: Quickshell.env("DIVE_GUIDE_FG") || "#f2f4f8"
                    wrapMode: Text.Wrap
                }
            }
            Rectangle {
                visible: Quickshell.env("DIVE_GUIDE_MARKER") !== "0"
                x: root.px - 24; y: root.py - 24
                width: 48; height: 48; radius: 24
                color: "transparent"; border.width: 3; border.color: Quickshell.env("DIVE_HIGHLIGHT_COLOR") || "#7dd3fc"
                Rectangle { anchors.centerIn: parent; width: 64; height: 64; radius: 32; color: "transparent"; border.width: 1; border.color: parent.border.color; opacity: 0.6 }
            }
        }
    }
}
