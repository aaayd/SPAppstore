// SPAppstore - the "i" that opens InfoDialog.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: icon
    property real u: 1
    signal clicked()

    objectName: "infoIcon"
    width: 60 * u; height: 60 * u; radius: 30 * u
    color: touch.pressed ? M.raised : "transparent"
    Rectangle {
        anchors.centerIn: parent; width: 40 * u; height: 40 * u; radius: 20 * u
        color: "transparent"; border.color: M.text2; border.width: Math.max(2, 3 * u)
        Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 9 * u; width: 5 * u; height: 5 * u; radius: 2.5 * u; color: M.text2 }
        Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 17 * u; width: 5 * u; height: 14 * u; radius: 2 * u; color: M.text2 }
    }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -8 * u; onClicked: icon.clicked() }
}
