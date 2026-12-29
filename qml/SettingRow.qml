// SPAppstore - one line of SettingsPage: what it is, and a switch, or a button when "button" has a word. A touch anywhere on it
// counts: a small target is hard to hit in a car.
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
    property bool sub: false                      // belongs to the line above it
    signal clicked()

    width: parent ? parent.width : 0
    height: Math.max(words.height + 28 * u, (sub ? 84 : 96) * u)
    Rectangle { anchors.fill: parent; color: M.primary; opacity: touch.pressed ? 0.08 : 0; Behavior on opacity { NumberAnimation { duration: 140 } } }
    MouseArea {
        id: touch
        anchors.fill: parent; enabled: row.active
        onClicked: row.clicked()
    }
    Column {
        id: words
        x: (row.sub ? 56 : 24) * u; width: parent.width - x - 200 * u; spacing: 4 * u; anchors.verticalCenter: parent.verticalCenter
        Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: tr(row.title); color: row.active ? M.text : M.text3; font.pixelSize: (row.sub ? 24 : 26) * u }
        Text { width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: tr(row.about); color: M.text2; font.pixelSize: 21 * u }
    }
    StoreButton {
        u: row.u
        visible: row.button !== ""
        anchors.right: parent.right; anchors.rightMargin: 20 * row.u; anchors.verticalCenter: parent.verticalCenter
        width: 164 * u; height: 64 * u; kind: "tonal"
        label: row.button; textSize: 22; active: row.active
        onClicked: row.clicked()
    }
    StoreSwitch {
        u: row.u * 1.3
        visible: row.button === ""
        anchors.right: parent.right; anchors.rightMargin: 20 * row.u; anchors.verticalCenter: parent.verticalCenter
        width: 104 * row.u; height: 72 * row.u
        label: row.title; on: row.on; active: row.active
        onClicked: row.clicked()
    }
}
