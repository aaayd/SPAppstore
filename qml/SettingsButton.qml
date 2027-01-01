// SPAppstore - the gear that opens SettingsPage: round, as the "i" (InfoButton.qml) and the warning sign beside it. It turns under the finger.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: icon
    property real u: 1
    signal clicked()

    objectName: "settingsIcon"
    width: Math.round(64 * u); height: width; radius: width / 2
    color: touch.pressed ? M.raised : M.card
    scale: touch.pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutQuad } }
    Image {
        anchors.centerIn: parent; width: Math.round(38 * u); height: width; smooth: true; source: M.icon("icon-settings.png")
        rotation: touch.pressed ? 60 : 0
        Behavior on rotation { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
    }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -5 * u; onClicked: icon.clicked() }
}
