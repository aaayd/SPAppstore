// SPAppstore - after how many days the logs in the folder that all homebrew apps share are deleted.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: keep
    objectName: "logDaysPage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property int days: store.st && store.st.logDays !== undefined ? store.st.logDays : 0

    visible: false
    color: M.scrim
    function open() { visible = true; list.positionViewAtBeginning() }

    MouseArea { anchors.fill: parent; onClicked: keep.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u
        height: Math.min(parent.height - 24 * u, 208 * u + about.height + list.contentHeight)
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 24 * u; text: tr("Delete old logs"); color: M.text; font.pixelSize: 34 * u }
        Text { id: about; anchors.top: title.bottom; anchors.topMargin: 8 * u; x: 28 * u; width: parent.width - 56 * u; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 23 * u
               text: tr("Logs of homebrew apps that are older than this are deleted now, and then every day. Copies on a USB stick stay.") }
        ListView {
            id: list
            anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: close.top; anchors.bottomMargin: 16 * u
            x: 12 * u; width: parent.width - 24 * u; clip: true
            model: [1, 3, 7, 14, 30, 90, 0]
            delegate: ChoiceRow {
                u: keep.u
                width: list.width; current: modelData === keep.days
                name: tr(modelData === 0 ? "Never" : "After " + store.count(modelData, "day"))
                onClicked: { keep.visible = false; if (!current) store.act("/api/logs/keep?days=" + modelData) }
            }
        }
        StoreButton {
            id: close
            u: keep.u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
            width: 180 * u; height: 72 * u; kind: "text"
            label: "Cancel"
            onClicked: keep.visible = false
        }
    }
}
