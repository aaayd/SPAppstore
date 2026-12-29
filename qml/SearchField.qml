// SPAppstore - where a search is typed, or rather asked for: the keyboard covers the screen (Keyboard.qml).
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: field
    property real u: 1
    property string label: "Search"
    property string text: ""
    property string hint: ""                      // what is there without a text
    signal asked()
    signal cleared()

    height: 72 * u; radius: height / 2; color: M.card
    Image { x: 22 * u; anchors.verticalCenter: parent.verticalCenter; width: 32 * u; height: 32 * u; smooth: true; source: "icon-search.png" }
    Text { x: 66 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - (field.text !== "" ? 142 : 86) * u
           elide: Text.ElideRight; textFormat: Text.PlainText; font.pixelSize: 24 * u
           text: field.text !== "" ? field.text : tr(field.hint); color: field.text !== "" ? M.text : M.text2 }
    MouseArea { anchors.fill: parent; onClicked: field.asked() }
    StoreButton {
        u: field.u
        visible: field.text !== ""
        anchors.right: parent.right; width: 72 * u; height: parent.height; kind: "icon"
        label: "Clear search"; icon: "icon-clear.png"
        onClicked: field.cleared()
    }
}
