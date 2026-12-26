// SPAppstore - something that can be chosen, small enough to stand in a line of text: a branch, or where an app comes from.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: chip
    property real u: 1
    property string text: ""
    property string label: text
    property string icon: ""
    property bool other: false                    // not the usual choice: filled
    property bool active: true
    property real most: 300 * u                   // how wide it may get: a longer name is cut
    signal clicked()

    width: name.x + name.width + 40 * u; height: 42 * u; radius: 12 * u
    color: other ? M.tonal : "transparent"; border.color: M.text3; border.width: other ? 0 : Math.max(1, 1.5 * u)
    opacity: active ? 1 : 0.55
    Rectangle { anchors.fill: parent; radius: parent.radius; color: M.onTonal; opacity: touch.pressed ? 0.18 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } } }
    Image { x: 10 * u; anchors.verticalCenter: parent.verticalCenter; width: 26 * u; height: 26 * u; smooth: true; visible: chip.icon !== ""; source: chip.icon }
    Text { id: name; x: (chip.icon !== "" ? 42 : 16) * u; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, chip.most - x - 40 * u); elide: Text.ElideMiddle
           textFormat: Text.PlainText; text: chip.text; color: chip.other ? M.onTonal : M.text; font.pixelSize: 21 * u }
    Image { anchors.right: parent.right; anchors.rightMargin: 9 * u; anchors.verticalCenter: parent.verticalCenter; width: 24 * u; height: 24 * u; smooth: true; source: "icon-down.png" }
    MouseArea {
        id: touch
        property var at: ({ "x": 0, "y": 0 })     // on the screen: it may move along with a swipe
        anchors.fill: parent; anchors.margins: -16 * u; enabled: chip.active
        onPressed: at = mapToItem(null, mouse.x, mouse.y)
        onClicked: {
            var p = mapToItem(null, mouse.x, mouse.y)
            if (Math.abs(p.x - at.x) < 30 * u && Math.abs(p.y - at.y) < 30 * u) chip.clicked()
        }
    }
}
