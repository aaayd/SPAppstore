// SPAppstore - one line of SettingsDialog: what it is, and a switch, or a button when "button" has a word.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: row
    property real u: 1
    property string title: ""
    property string about: ""
    property string button: ""
    property bool on: false
    property bool active: true
    signal clicked()

    height: Math.max(words.height, 72 * u)
    Column {
        id: words
        width: parent.width - 184 * u; spacing: 4 * u; anchors.verticalCenter: parent.verticalCenter
        Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: row.title; color: M.text; font.pixelSize: 26 * u }
        Text { width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: row.about; color: M.text2; font.pixelSize: 21 * u }
    }
    StoreButton {
        u: row.u
        visible: row.button !== ""
        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        width: 160 * u; height: 64 * u; kind: "tonal"
        label: row.button; textSize: 22; active: row.active
        onClicked: row.clicked()
    }
    StoreSwitch {
        u: row.u * 1.3
        visible: row.button === ""
        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        width: 104 * row.u; height: 72 * row.u
        label: row.title; on: row.on; active: row.active
        onClicked: row.clicked()
    }
}
