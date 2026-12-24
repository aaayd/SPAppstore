// SPAppstore - an on/off switch. It does not change by itself: "on" follows the state of what it switches.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: toggle
    property real u: 1
    property string label: ""
    property bool on: false
    property bool active: true
    signal clicked()

    Rectangle {
        anchors.centerIn: parent
        width: 78 * u; height: 44 * u; radius: 22 * u
        color: toggle.on ? M.primary : M.raised; border.color: M.text3; border.width: toggle.on ? 0 : 2
        opacity: toggle.active ? 1 : 0.55
        Rectangle {
            x: toggle.on ? parent.width - width - 5 * u : 9 * u; anchors.verticalCenter: parent.verticalCenter
            width: (toggle.on ? 34 : 26) * u; height: width; radius: width / 2
            color: toggle.on ? M.onPrimary : M.text3
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }
    MouseArea {
        property var at: ({ "x": 0, "y": 0 })     // on the screen: the switch may move along with a swipe
        anchors.fill: parent; enabled: toggle.active
        onPressed: at = mapToItem(null, mouse.x, mouse.y)
        onClicked: {
            var p = mapToItem(null, mouse.x, mouse.y)
            if (Math.abs(p.x - at.x) < 30 * u && Math.abs(p.y - at.y) < 30 * u) toggle.clicked()
        }
    }
}
