// SPAppstore - a box with a list from which one is chosen, over the page: what the Source-, Branch-, Version-, Language- and LogDaysDialog
// have in common. They give the title, what is said below it, the list, and a ChoiceRow for each line of it.
import QtQuick 2.0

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

    property string busy: ""                      // more lines are on their way: said below the last one, beside a ring that runs round
    property string sign: ""                      // the picture of the round button it opens out of; it goes along, to the title

    visible: false
    color: "transparent"
    // at: the line to begin with, if the list is longer than the box. button: the round one that was tapped - the box grows out of it
    // and goes back into it, as InfoDialog does (Unfold.qml). Without one it is there at once
    function show(at, button) {
        if (button) way.open(button)
        else { way.from = null; way.shown = 1; visible = true }
        list.positionViewAtBeginning(); if (at > 0) list.positionViewAtIndex(at, ListView.Center)
    }
    function close() { if (way.from) way.close(); else visible = false }
    Unfold { id: way; page: box }

    MouseArea { anchors.fill: parent; onClicked: box.close() }
    Rectangle { anchors.fill: parent; color: paint.scrim; opacity: way.shown }
    Rectangle {                                   // the button, that becomes the box
        id: sheet
        property real wide: box.width - 80 * u
        property real high: Math.min(box.height - 24 * u, 208 * u + about.height + list.contentHeight)
        property real leftEnd: (box.width - wide) / 2
        property real topEnd: (box.height - high) / 2
        property real lead: box.sign !== "" && way.from ? 52 * u : 0      // room for the picture before the title
        x: way.from ? way.between(way.from.x, leftEnd) : leftEnd; y: way.from ? way.between(way.from.y, topEnd) : topEnd
        width: way.from ? way.between(way.from.size, wide) : wide; height: way.from ? way.between(way.from.size, high) : high
        radius: way.from ? way.between(way.from.size / 2, 28 * u) : 28 * u; color: paint.dialog; clip: way.flies
        Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.card; opacity: 1 - way.shown }
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Item {
            width: sheet.wide; height: sheet.high         // as large as in the end: no word changes its line on the way
            Text { id: head; x: 28 * u + sheet.lead + 24 * u * (1 - way.part(0)); y: 24 * u; width: parent.width - 56 * u - sheet.lead; elide: Text.ElideRight; opacity: way.part(0)
                   text: tr(box.title); color: paint.text; font.pixelSize: 34 * u }
            Text { id: about; anchors.top: head.bottom; anchors.topMargin: 8 * u; x: 28 * u; width: parent.width - 56 * u; textFormat: Text.PlainText; opacity: way.part(1)
                   wrapMode: box.address ? Text.NoWrap : Text.Wrap; elide: box.address ? Text.ElideMiddle : Text.ElideNone
                   text: box.address ? box.explains : tr(box.explains); color: paint.text2; font.pixelSize: 23 * u }
            ListView {
                id: list
                anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: cancel.top; anchors.bottomMargin: 16 * u
                x: 12 * u; width: parent.width - 24 * u; clip: true; opacity: way.part(2)
                footer: Item {                    // as long as there is more to come: else the lines that are there look like all there is
                    objectName: "choiceBusy"
                    width: list.width; height: box.busy !== "" ? 76 * u : 0; visible: box.busy !== ""
                    Image {
                        id: turning
                        x: 18 * u; anchors.verticalCenter: parent.verticalCenter; width: Math.round(40 * u); height: width; smooth: true
                        source: parent.visible ? paint.icon("icon-turning.png") : ""
                        NumberAnimation on rotation { from: 0; to: 360; duration: 1100; loops: Animation.Infinite; running: turning.visible && box.visible }
                    }
                    Text { x: 72 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 90 * u; elide: Text.ElideRight
                           text: tr(box.busy); color: paint.text2; font.pixelSize: 24 * u }
                }
            }
            StoreButton {
                id: cancel
                u: box.u
                anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
                width: 180 * u; height: 72 * u; kind: "text"; opacity: way.part(4)
                label: "Cancel"
                onClicked: box.close()
            }
        }
    }
    Image {                                       // the picture of the button goes along, to the title
        visible: box.sign !== "" && way.from !== null
        property real size: Math.round(40 * u)
        property real small: way.from ? way.from.size * 0.6 : 0
        width: way.from ? way.between(small, size) : size; height: width; smooth: true; source: box.sign !== "" ? paint.icon(box.sign) : ""
        x: way.from ? way.between(way.from.x + (way.from.size - small) / 2, sheet.leftEnd + 28 * u) : 0
        y: way.from ? way.between(way.from.y + (way.from.size - small) / 2, sheet.topEnd + 26 * u) : 0
    }
}
