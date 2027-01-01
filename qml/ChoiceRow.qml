// SPAppstore - one line of a list from which one is chosen (BranchDialog, VersionDialog): a round mark, what it is, and a note.
import QtQuick 2.0

Item {
    id: row
    property real u: 1
    property string name: ""
    property string note: ""
    property string about: ""                     // a second line, or ""
    property string label: name + (note !== "" ? "  (" + note + ")" : "")
    property bool current: false
    property bool suggested: false                // not chosen, but the likely one: a rim in the colour of the theme, which is that of the mood light
    property bool active: true
    property string mark: ""                      // a small picture at the right end, or ""
    property real progress: -1                    // 0 to 1: a bar along the bottom that says how far it is; below 0: none
    signal clicked()

    height: (about !== "" ? 92 : 72) * u
    Rectangle { anchors.fill: parent; radius: 16 * u; color: paint.primary; opacity: touch.pressed ? 0.18 : row.current ? 0.1 : row.suggested ? 0.05 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } } }
    Rectangle { anchors.fill: parent; radius: 16 * u; visible: row.suggested && !row.current; color: "transparent"; border.color: paint.primary; border.width: Math.max(1, Math.round(2 * u)); opacity: 0.7 }
    Rectangle {
        x: 18 * u; anchors.verticalCenter: parent.verticalCenter; width: 34 * u; height: 34 * u; radius: 17 * u
        color: "transparent"; border.color: row.current ? paint.primary : row.active ? paint.text2 : paint.line; border.width: 3 * u
        Rectangle { visible: row.current; anchors.centerIn: parent; width: 17 * u; height: 17 * u; radius: 8.5 * u; color: paint.primary }
    }
    Text { x: 72 * u; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: row.about !== "" ? -16 * u : 0; width: parent.width - 90 * u - (row.mark !== "" ? 46 * u : 0) - (hint.text !== "" ? hint.width + 16 * u : 0); elide: Text.ElideMiddle
           textFormat: Text.PlainText; text: row.name; color: row.active ? paint.text : paint.text3; font.pixelSize: 26 * u }
    Text { x: 72 * u; y: 50 * u; visible: row.about !== ""; width: parent.width - 90 * u - (row.mark !== "" ? 46 * u : 0) - (hint.text !== "" ? hint.width + 16 * u : 0); elide: Text.ElideRight
           textFormat: Text.PlainText; text: row.about; color: row.active ? paint.text2 : paint.text3; font.pixelSize: 21 * u }
    Image { id: sign; visible: row.mark !== ""; source: row.mark; smooth: true; width: 34 * u; height: 34 * u; opacity: row.active ? 1 : 0.4
            anchors.right: parent.right; anchors.rightMargin: 18 * u; anchors.verticalCenter: parent.verticalCenter }
    Text { id: hint; anchors.right: parent.right; anchors.rightMargin: (row.mark !== "" ? 64 : 18) * u; anchors.verticalCenter: parent.verticalCenter
           textFormat: Text.PlainText; text: tr(row.note); color: row.active ? paint.text2 : paint.text3; font.pixelSize: 21 * u }
    Rectangle {
        visible: row.progress >= 0; x: 72 * u; y: parent.height - 10 * u; width: parent.width - 90 * u; height: 6 * u; radius: 3 * u; color: paint.line
        Rectangle { width: parent.width * Math.max(0.03, Math.min(1, row.progress)); height: parent.height; radius: parent.radius; color: paint.primary
                    Behavior on width { NumberAnimation { duration: 250 } } }
    }
    MouseArea { id: touch; anchors.fill: parent; enabled: row.active; onClicked: row.clicked() }
}
