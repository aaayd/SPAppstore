// SPAppstore - a box with a list from which one is chosen, over the page: what the Source-, Branch-, Version-, Language- and LogDaysDialog
// have in common. They give the title, what is said below it, the list, and a ChoiceRow for each line of it.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: box
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property string title: ""
    property string explains: ""
    property bool address: false                  // that is an address: on one line, without its middle if it is too long
    property alias model: list.model
    property alias delegate: list.delegate
    property real rowWidth: list.width            // for the ChoiceRows

    visible: false
    color: M.scrim
    // at: the line to begin with, if the list is longer than the box
    function show(at) { visible = true; list.positionViewAtBeginning(); if (at > 0) list.positionViewAtIndex(at, ListView.Center) }
    function close() { visible = false }

    MouseArea { anchors.fill: parent; onClicked: box.close() }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u
        height: Math.min(parent.height - 24 * u, 208 * u + about.height + list.contentHeight)
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: head; x: 28 * u; y: 24 * u; width: parent.width - 56 * u; elide: Text.ElideRight
               text: tr(box.title); color: M.text; font.pixelSize: 34 * u }
        Text { id: about; anchors.top: head.bottom; anchors.topMargin: 8 * u; x: 28 * u; width: parent.width - 56 * u; textFormat: Text.PlainText
               wrapMode: box.address ? Text.NoWrap : Text.Wrap; elide: box.address ? Text.ElideMiddle : Text.ElideNone
               text: box.address ? box.explains : tr(box.explains); color: M.text2; font.pixelSize: 23 * u }
        ListView {
            id: list
            anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: cancel.top; anchors.bottomMargin: 16 * u
            x: 12 * u; width: parent.width - 24 * u; clip: true
        }
        StoreButton {
            id: cancel
            u: box.u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
            width: 180 * u; height: 72 * u; kind: "text"
            label: "Cancel"
            onClicked: box.close()
        }
    }
}
