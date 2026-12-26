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
