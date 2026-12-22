import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    property var state: ({annotations: [], text: ""})
    property int sequence: 0
    property var barState: null
    property string visualMonitor: ""
    property string barMonitor: ""
    Timer { id: visualRelease; interval: 2000; onTriggered: root.visualMonitor = "" }
    Timer { id: barRelease; interval: 2000; onTriggered: root.barMonitor = "" }

    function clearVisual() {
        root.state = ({annotations: [], text: ""})
        visualRelease.restart()
    }

    function control(command) {
        controlSocket.pending = command
        controlSocket.connected = true
    }

    Socket {
        id: controlSocket
        property string pending: ""
        path: Quickshell.env("DIVE_CONTROL_SOCKET") || (Quickshell.env("XDG_RUNTIME_DIR") + "/omarchy-dive/control.sock")
        onConnectionStateChanged: {
            if (connected && pending) {
                write(pending + "\n")
                flush()
                pending = ""
            }
        }
    }

    Socket {
        id: connection
        path: Quickshell.env("DIVE_PRESENTATION_SOCKET")
        connected: true
        onConnectionStateChanged: {
            if (!connected) Qt.quit()
        }
        parser: SplitParser {
            onRead: function(line) {
                try {
                    const next = JSON.parse(line)
                    if (next.sequence > root.sequence) {
                        root.sequence = next.sequence
                        if (next.bar !== undefined) {
                            root.barState = next.bar
                            if (next.bar) {
                                barRelease.stop()
                                root.barMonitor = next.bar.monitor
                            } else {
                                barRelease.restart()
                            }
                        } else {
                            root.state = next
                            expiry.stop()
                            if (next.monitor) {
                                visualRelease.stop()
                                root.visualMonitor = next.monitor
                            } else {
                                visualRelease.restart()
                            }
                            if (next.duration) {
                                expiry.interval = next.duration
                                expiry.restart()
                            }
                        }
                    }
                    connection.write("1")
                    connection.flush()
                } catch (error) {
                    Qt.quit()
                }
            }
        }
    }

    Timer {
        id: expiry
        onTriggered: root.clearVisual()
    }

    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: surface
            required property var modelData
            screen: modelData
            readonly property var presentation: root.state
            readonly property color accent: presentation.color || "#7dd3fc"
            visible: screen.name === root.visualMonitor
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            color: "transparent"
            mask: Region {}
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "omarchy-dive-highlight"

            Repeater {
                model: surface.presentation.annotations
                delegate: Item {
                    required property var modelData
                    readonly property string kind: modelData.kind
                    x: modelData.x
                    y: modelData.y
                    Rectangle {
                        visible: ["ring", "point", "rectangle", "region", "number"].includes(parent.kind)
                        width: parent.kind === "point" ? 12 : parent.kind === "number" ? 28 : parent.kind === "ring" ? 44 : parent.modelData.w
                        height: parent.kind === "point" || parent.kind === "ring" || parent.kind === "number" ? width : parent.modelData.h
                        x: parent.kind === "number" ? Math.max(4 - parent.x, Math.min(12, surface.width - parent.x - width - 4))
                           : ["ring", "point"].includes(parent.kind) ? -width / 2 : 0
                        y: parent.kind === "number" ? Math.max(4 - parent.y, -height - 6)
                           : ["ring", "point"].includes(parent.kind) ? -height / 2 : 0
                        radius: ["ring", "point", "number"].includes(parent.kind) ? width / 2 : 5
                        color: parent.kind === "region" ? Qt.alpha(surface.accent, .18) : parent.kind === "point" || parent.kind === "number" ? surface.accent : "transparent"
                        border.color: surface.accent
                        border.width: 2
                        Text {
                            anchors.centerIn: parent
                            visible: parent.parent.kind === "number"
                            text: parent.parent.modelData.label
                            color: surface.presentation.background || "#20242c"
                            font.bold: true
                        }
                    }
                    Rectangle {
                        visible: parent.kind === "number"
                        x: -9; y: -9; width: 18; height: 18; radius: 9
                        color: "transparent"
                        border.color: surface.accent
                        border.width: 2
                    }
                    Text {
                        visible: ["pointer", "arrow", "label"].includes(parent.kind)
                        x: parent.kind === "pointer" ? 0 : Math.max(4 - parent.x, Math.min(10, surface.width - parent.x - implicitWidth - 4))
                        y: parent.kind === "pointer" ? -5 : Math.max(4 - parent.y, Math.min(4, surface.height - parent.y - implicitHeight - 4))
                        text: parent.kind === "pointer" ? "◤" : parent.kind === "arrow" ? "↖  " + parent.modelData.label : parent.modelData.label
                        textFormat: Text.PlainText
                        font.pixelSize: parent.kind === "pointer" ? 32 : 16
                        color: surface.accent
                        style: Text.Outline
                        styleColor: surface.presentation.background || "#20242c"
                    }
                }
            }

            Rectangle {
                id: bubble
                visible: instruction.text.length > 0
                width: Math.min(surface.presentation.targeted ? 380 : 460, surface.width - 32)
                height: Math.min(content.implicitHeight + 32, surface.height - 32)
                readonly property var placement: {
                    if (!surface.presentation.targeted)
                        return [surface.width - width - 16, 24]
                    const px = surface.presentation.x || 0
                    const py = surface.presentation.y || 0
                    let left = px - 30, right = px + 30
                    let top = py - 30, bottom = py + 30
                    for (const mark of surface.presentation.annotations) {
                        const area = mark.kind === "rectangle" || mark.kind === "region"
                        left = Math.min(left, mark.x - (area ? 0 : 30))
                        top = Math.min(top, mark.y - (area ? 0 : 30))
                        right = Math.max(right, mark.x + (area ? mark.w : 30))
                        bottom = Math.max(bottom, mark.y + (area ? mark.h : 30))
                    }
                    const centeredY = Math.max(16, Math.min(surface.height - height - 16, py - height / 2))
                    const centeredX = Math.max(16, Math.min(surface.width - width - 16, px - width / 2))
                    const avoid = surface.presentation.avoid
                    if (avoid) {
                        if (avoid[0] + avoid[2] + 20 + width <= surface.width - 16)
                            return [avoid[0] + avoid[2] + 20, centeredY]
                        if (avoid[0] - 20 - width >= 16)
                            return [avoid[0] - 20 - width, centeredY]
                    }
                    if (right + 20 + width <= surface.width - 16)
                        return [right + 20, centeredY]
                    if (left - 20 - width >= 16)
                        return [left - 20 - width, centeredY]
                    if (bottom + 20 + height <= surface.height - 16)
                        return [centeredX, bottom + 20]
                    return [centeredX, Math.max(16, top - 20 - height)]
                }
                x: placement[0]
                y: placement[1]
                radius: 14
                color: surface.presentation.background || "#20242c"
                border.width: 1
                border.color: Qt.alpha(surface.accent, .8)
                Column {
                    id: content
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                    spacing: 9
                    Text {
                        text: surface.presentation.header || "DIVE"
                        color: surface.presentation.foreground || "#f2f4f8"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                    }
                    Text {
                        id: instruction
                        width: parent.width
                        text: surface.presentation.text
                        textFormat: Text.PlainText
                        font.pixelSize: 16
                        lineHeight: 1.15
                        color: surface.presentation.foreground || "#f2f4f8"
                        wrapMode: Text.Wrap
                        maximumLineCount: Math.max(1, Math.floor((surface.height - 88) / 22))
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: bar
            required property var modelData
            screen: modelData
            readonly property var barData: root.barState || ({})
            visible: screen.name === root.barMonitor
            anchors { bottom: true }
            margins.bottom: 28
            implicitWidth: Math.min(650, screen.width - 32)
            implicitHeight: 66
            exclusionMode: ExclusionMode.Ignore
            color: "transparent"
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "omarchy-dive-bar"
            mask: Region { item: root.barState !== null ? controls : null }
            Rectangle {
                visible: root.barState !== null
                anchors.fill: parent
                radius: 15
                color: bar.barData.background || "#20242c"
                border.color: Qt.alpha(bar.barData.accent || "#7dd3fc", .75)
                Row {
                    id: controls
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: 10 }
                    spacing: 5
                    Repeater {
                        model: [
                            {label: "Repeat", command: "repeat", show: bar.barData.repeat},
                            {label: bar.barData.muted ? "Mic off" : "Mic", command: "conversation-mute", show: bar.barData.mute},
                            {label: bar.barData.resume ? "Resume" : "Pause", command: bar.barData.resume ? "resume" : "pause", show: bar.barData.pause},
                            {label: "My control", command: "takeover", show: bar.barData.takeover},
                            {label: "Open", command: "expand", show: true},
                            {label: "Stop", command: "cancel", show: true}
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            visible: !!modelData.show
                            width: visible ? buttonText.implicitWidth + 18 : 0
                            height: 36
                            radius: 8
                            color: mouse.containsMouse ? Qt.alpha(bar.barData.accent || "#7dd3fc", .25) : Qt.alpha(bar.barData.foreground || "#fff", .08)
                            Text {
                                id: buttonText
                                anchors.centerIn: parent
                                text: modelData.label
                                color: bar.barData.foreground || "#f2f4f8"
                                font.pixelSize: 12
                                font.weight: Font.Medium
                            }
                            MouseArea {
                                id: mouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.control(modelData.command)
                            }
                        }
                    }
                }
                Text {
                    id: emblem
                    anchors { left: parent.left; verticalCenter: parent.verticalCenter; leftMargin: 14 }
                    width: 44
                    text: bar.barData.wave || "◈"
                    color: bar.barData.accent || "#7dd3fc"
                    font.pixelSize: 19
                    horizontalAlignment: Text.AlignHCenter
                }
                Column {
                    anchors { left: emblem.right; right: controls.left; verticalCenter: parent.verticalCenter; leftMargin: 10; rightMargin: 10 }
                    spacing: 4
                    Text {
                        width: parent.width
                        text: bar.barData.status || "Dive"
                        color: bar.barData.foreground || "#f2f4f8"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width
                        visible: text.length > 0
                        text: bar.barData.query || ""
                        textFormat: Text.PlainText
                        font.pixelSize: 12
                        color: bar.barData.foreground || "#f2f4f8"
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }

}
