// SPAppstore - the unit speaks a language whose file is not on it: shall it be downloaded? Asked once, and in that language, of which
// Homebrew has only this (Offers.js). Nothing here goes through tr(): the words of the language are not there yet.
import QtQuick 2.0

Rectangle {
    id: offer
    objectName: "languageOffer"
    visible: false
    color: paint.scrim
    property real u: 1
    property var one: ({ "id": "", "name": "", "text": "", "yes": "", "no": "" })
    signal answered(string id, bool yes)
    function ask(o) { one = o; visible = true }
    MouseArea { anchors.fill: parent }                 // swallow touches behind the box
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; height: body.height + 150 * u; radius: 28 * u; color: paint.dialog
        Column {
            id: body
            x: 36 * u; y: 32 * u; width: parent.width - 72 * u; spacing: 18 * u
            Text { text: offer.one.name; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.WordWrap; color: paint.text; font.pixelSize: 34 * u }
            Text { text: offer.one.text; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.Wrap; color: paint.text2; font.pixelSize: 24 * u }
        }
        Row {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 26 * u; anchors.right: parent.right; anchors.rightMargin: 30 * u; spacing: 12 * u
            StoreButton {
                u: offer.u
                width: 180 * u; height: 72 * u; kind: "text"
                label: offer.one.no
                onClicked: { offer.visible = false; offer.answered(offer.one.id, false) }
            }
            StoreButton {
                u: offer.u
                width: 280 * u; height: 72 * u; kind: "filled"
                label: offer.one.yes
                onClicked: { offer.visible = false; offer.answered(offer.one.id, true) }
            }
        }
    }
}
