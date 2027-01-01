// SPAppstore - the "i" that opens InfoDialog: round, as the gear in the header (SettingsButton.qml). It is at the top right of SettingsPage.
import QtQuick 2.0

Rectangle {
    id: icon
    property real u: 1
    signal clicked()

    objectName: "infoIcon"
    width: Math.round(64 * u); height: width; radius: width / 2
    color: touch.pressed ? paint.raised : paint.card
    scale: touch.pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutQuad } }
    Image { anchors.centerIn: parent; width: Math.round(38 * u); height: width; smooth: true; source: paint.icon("icon-info.png") }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -5 * u; onClicked: icon.clicked() }
}
