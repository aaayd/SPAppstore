// SPAppstore - the gear that opens SettingsDialog. As large as the "i" beside it (InfoButton.qml).
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: icon
    property real u: 1
    signal clicked()

    objectName: "settingsIcon"
    width: 60 * u; height: 60 * u; radius: 30 * u
    color: touch.pressed ? M.raised : "transparent"
    Image { anchors.centerIn: parent; width: 46 * u; height: 46 * u; smooth: true; source: "icon-settings.png" }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -8 * u; onClicked: icon.clicked() }
}
