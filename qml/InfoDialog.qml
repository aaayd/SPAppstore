// SPAppstore - what the Store found out about this unit: opened with the "i" in the header.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: info
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var s: store.st ? store.st : ({})
    property var lines: [["IHU version", s.ihu ? s.ihu.replace(", ", " or ") : "not known"],
                         ["Board", s.board ? s.board : "not known"],
                         ["Homebrew version", s.version ? s.version : "service not running"],
                         ["Free storage", s.freeMb >= 0 ? s.freeMb + " MB" : "not known"]]

    visible: false
    color: M.scrim
    signal logsAsked()
    signal versionsAsked()
    signal channelAsked()
    function open() { visible = true }

    MouseArea { anchors.fill: parent; onClicked: info.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; height: body.height + 56 * u; radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Column {
            id: body
            x: 28 * u; y: 28 * u; width: parent.width - 56 * u; spacing: 18 * u
            Text { text: "About this unit"; color: M.text; font.pixelSize: 34 * u }
            Repeater {
                model: info.lines
                Item {
                    width: body.width; height: 34 * u
                    Text { text: modelData[0]; color: M.text2; font.pixelSize: 24 * u }
                    Text { x: 230 * u; width: parent.width - x; elide: Text.ElideRight; text: modelData[1]; color: M.text; font.pixelSize: 24 * u }
                }
            }
            Rectangle { width: parent.width; height: 1; color: M.line }
            Item {                                // Homebrew's own updates: the releases, or a beta branch
                visible: store.upd.canBeta === true
                width: parent.width; height: Math.max(fromText.height, 64 * u)
                Column {
                    id: fromText
                    width: parent.width - 180 * u; spacing: 4 * u; anchors.verticalCenter: parent.verticalCenter
                    Text { width: parent.width; elide: Text.ElideRight; color: M.text; font.pixelSize: 24 * u
                           text: "Updates from: " + (store.upd.channel ? store.upd.channel + " (beta)" : "Releases") }
                    Text { width: parent.width; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 20 * u
                           text: store.upd.channel ? "Betas are not tried in a car first, and may not work." : "Change this to try a beta." }
                }
                StoreButton {
                    u: info.u
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    width: 160 * u; height: 64 * u; kind: "tonal"
                    label: "Change"
                    active: store.online && !store.busy
                    onClicked: { info.visible = false; info.channelAsked() }
                }
            }
            Item {                                // the switch: apps for other IHU versions can be installed too
                width: parent.width; height: Math.max(anyText.height, 56 * u)
                Column {
                    id: anyText
                    width: parent.width - 140 * u; spacing: 4 * u; anchors.verticalCenter: parent.verticalCenter
                    Text { text: "Override IHU checks"; color: M.text; font.pixelSize: 24 * u }
                    Text { width: parent.width; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 20 * u
                           text: "Lets you install apps that are not made for this IHU. They may not work." }
                }
                Rectangle {
                    objectName: "ihuAnySwitch"
                    property bool on: info.s.ihuAny === true
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    width: 104 * u; height: 56 * u; radius: 28 * u; color: on ? M.primary : M.raised; border.color: M.text3; border.width: on ? 0 : 2; opacity: store.online ? 1 : 0.55
                    Rectangle { x: parent.on ? parent.width - width - 6 * u : 12 * u; anchors.verticalCenter: parent.verticalCenter; width: (parent.on ? 44 : 32) * u; height: width; radius: width / 2
                                color: parent.on ? M.onPrimary : M.text3; Behavior on x { NumberAnimation { duration: 140 } } }
                    MouseArea { anchors.fill: parent; anchors.margins: -12 * u; enabled: store.online
                                onClicked: store.act("/api/ihu-any?on=" + (parent.on ? "0" : "1")) }
                }
            }
            Row {
                anchors.right: parent.right; spacing: 8 * u
                StoreButton {                     // the log files, and saving them to a USB stick
                    u: info.u
                    width: 130 * u; height: 72 * u; kind: "tonal"
                    label: "Logs"
                    onClicked: { info.visible = false; info.logsAsked() }
                }
                StoreButton {                     // going back to an older Homebrew, where its update source lists some
                    u: info.u
                    visible: store.ownVersions !== null
                    width: 160 * u; height: 72 * u; kind: "tonal"
                    label: "Versions"
                    active: !store.busy
                    onClicked: { info.visible = false; info.versionsAsked() }
                }
                StoreButton {                     // only where the hardware leaves the version open
                    u: info.u
                    visible: store.ihuOpen
                    width: 180 * u; height: 72 * u; kind: "text"
                    label: "Change IHU"
                    onClicked: { info.visible = false; store.ihuAsk = true }
                }
                StoreButton {
                    u: info.u
                    width: 130 * u; height: 72 * u
                    label: "Close"
                    onClicked: info.visible = false
                }
            }
        }
    }
}
