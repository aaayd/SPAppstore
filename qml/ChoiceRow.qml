// SPAppstore - one line of a list from which one is chosen (BranchDialog, VersionDialog): a round mark, what it is, and a note.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: row
    property real u: 1
    property string name: ""
    property string note: ""
    property string about: ""                     // a second line, or ""
    property string label: name + (note !== "" ? "  (" + note + ")" : "")
    property bool current: false
    property bool active: true
    signal clicked()

    height: (about !== "" ? 92 : 72) * u
    Rectangle { anchors.fill: parent; radius: 16 * u; color: M.primary; opacity: touch.pressed ? 0.18 : row.current ? 0.1 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } } }
    Rectangle {
        x: 18 * u; anchors.verticalCenter: parent.verticalCenter; width: 34 * u; height: 34 * u; radius: 17 * u
        color: "transparent"; border.color: row.current ? M.primary : row.active ? M.text2 : M.line; border.width: 3 * u
        Rectangle { visible: row.current; anchors.centerIn: parent; width: 17 * u; height: 17 * u; radius: 8.5 * u; color: M.primary }
    }
    Text { x: 72 * u; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: row.about !== "" ? -16 * u : 0; width: parent.width - 90 * u - (hint.text !== "" ? hint.width + 16 * u : 0); elide: Text.ElideMiddle
           textFormat: Text.PlainText; text: row.name; color: row.active ? M.text : M.text3; font.pixelSize: 26 * u }
    Text { x: 72 * u; y: 50 * u; visible: row.about !== ""; width: parent.width - 90 * u - (hint.text !== "" ? hint.width + 16 * u : 0); elide: Text.ElideRight
           textFormat: Text.PlainText; text: row.about; color: row.active ? M.text2 : M.text3; font.pixelSize: 21 * u }
    Text { id: hint; anchors.right: parent.right; anchors.rightMargin: 18 * u; anchors.verticalCenter: parent.verticalCenter
           textFormat: Text.PlainText; text: tr(row.note); color: row.active ? M.text2 : M.text3; font.pixelSize: 21 * u }
    MouseArea { id: touch; anchors.fill: parent; enabled: row.active; onClicked: row.clicked() }
}
