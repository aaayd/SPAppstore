// SPAppstore - a button. It is dimmed, and does nothing, while not active.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: button
    property real u: 1
    property string label: ""
    property string icon: ""                       // a picture in place of the label (tools/make-icons.py)
    property string kind: "filled"                 // filled: the main thing to do; tonal; text, icon: no background; good; danger; red: removes something
    property color ink: !active ? M.text3 : kind === "tonal" ? M.onTonal : kind === "text" ? M.primary : kind === "icon" ? M.text2
                        : kind === "good" ? M.onGood : kind === "danger" ? M.onDanger : kind === "red" ? M.onRed : M.onPrimary
    property real textSize: 26
    property bool active: true
    signal clicked()

    radius: height / 2
    color: kind === "text" || kind === "icon" ? "transparent" : !active ? "#2b2c2e" : kind === "tonal" ? M.tonal
           : kind === "good" ? M.good : kind === "danger" ? M.danger : kind === "red" ? M.red : M.primary
    Rectangle {                                    // under the finger
        anchors.fill: parent; radius: parent.radius; color: button.ink
        opacity: touch.pressed ? 0.18 : 0
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }
    Image { anchors.centerIn: parent; width: 36 * button.u; height: width; smooth: true; visible: button.icon !== ""
            source: button.icon; opacity: button.active ? 1 : 0.4 }
    Text {
        visible: button.icon === ""
        anchors.centerIn: parent; width: Math.min(implicitWidth, parent.width - 24 * button.u); elide: Text.ElideRight
        text: button.label; color: button.ink; font.pixelSize: button.textSize * button.u
    }
    MouseArea {
        id: touch
        property var at: ({ "x": 0, "y": 0 })     // on the screen: the button may move along with a swipe
        anchors.fill: parent; enabled: button.active
        onPressed: at = mapToItem(null, mouse.x, mouse.y)
        onClicked: {
            var p = mapToItem(null, mouse.x, mouse.y)
            if (Math.abs(p.x - at.x) < 30 * u && Math.abs(p.y - at.y) < 30 * u) button.clicked()     // else it was a swipe
        }
    }
}
