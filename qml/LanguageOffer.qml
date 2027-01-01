// SPAppstore - the unit speaks a language whose file is not on it: shall it be downloaded? Asked once, and in that language, of which
// Homebrew has only this (Offers.js). Nothing here goes through tr(): the words of the language are not there yet.
// After a yes it stays, and shows how far the download is; the no then calls it off. If it fails, it says why and asks again.
import QtQuick 2.0

Rectangle {
    id: offer
    objectName: "languageOffer"
    visible: false
    color: paint.scrim
    property real u: 1
    property var one: ({ "id": "", "name": "", "text": "", "yes": "", "no": "" })
    property bool busy: false                          // it is being downloaded
    property real part: 0                              // how much of it is here, 0 to 1
    property string trouble: ""                        // why it did not come, as the service says it
    signal answered(string id, bool yes)
    signal cancelled()
    function ask(o) { one = o; busy = false; part = 0; trouble = ""; visible = true }
    function failed(why) { busy = false; part = 0; trouble = why }
    onVisibleChanged: if (!visible) busy = false
    MouseArea { anchors.fill: parent }                 // swallow touches behind the box
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; height: body.height + 150 * u; radius: 28 * u; color: paint.dialog
        Column {
            id: body
            x: 36 * u; y: 32 * u; width: parent.width - 72 * u; spacing: 18 * u
            Text { text: offer.one.name; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.WordWrap; color: paint.text; font.pixelSize: 34 * u }
            Text { text: offer.one.text; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.Wrap; color: paint.text2; font.pixelSize: 24 * u }
            Text { objectName: "offerTrouble"; visible: offer.trouble !== ""; text: offer.trouble; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.Wrap; color: paint.text; font.pixelSize: 22 * u }
            Item {
                visible: offer.busy; width: parent.width; height: 30 * u
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter; width: parent.width - 90 * u; height: 8 * u; radius: 4 * u; color: paint.line
                    Rectangle { width: parent.width * Math.max(0.03, Math.min(1, offer.part)); height: parent.height; radius: parent.radius; color: paint.primary
                                Behavior on width { NumberAnimation { duration: 250 } } }
                }
                Text { objectName: "offerPercent"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: Math.round(offer.part * 100) + " %"; color: paint.text2; font.pixelSize: 22 * u }
            }
        }
        Row {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 26 * u; anchors.right: parent.right; anchors.rightMargin: 30 * u; spacing: 12 * u
            StoreButton {
                u: offer.u
                width: 180 * u; height: 72 * u; kind: "text"
                label: offer.one.no
                onClicked: { var was = offer.busy; offer.visible = false; if (was) offer.cancelled(); else offer.answered(offer.one.id, false) }
            }
            StoreButton {
                u: offer.u
                visible: !offer.busy
                width: 280 * u; height: 72 * u; kind: "filled"
                label: offer.one.yes
                onClicked: { offer.busy = true; offer.part = 0; offer.trouble = ""; offer.answered(offer.one.id, true) }
            }
        }
    }
}
