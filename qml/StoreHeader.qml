// SPAppstore - the bar along the top: the name, the gear that opens SettingsDialog, and the "i" that opens InfoDialog.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: header
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    signal infoAsked()
    signal settingsAsked()

    height: 96 * u
    color: M.surface
    Image {
        id: logo
        source: "logo.png"; smooth: true
        x: 20 * u; anchors.verticalCenter: parent.verticalCenter; width: 72 * u; height: 72 * u
    }
    Text {
        anchors.left: logo.right; anchors.leftMargin: 16 * u; anchors.verticalCenter: parent.verticalCenter
        text: "Homebrew"; color: M.text; font.pixelSize: 38 * u
    }
    Text {
        visible: !store.online
        anchors.right: gear.left; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
        text: "starting..."; color: M.text2; font.pixelSize: 24 * u
    }
    SettingsButton {
        id: gear
        u: store.u
        visible: !store.compact
        anchors.right: icon.left; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.settingsAsked()
    }
    InfoButton {
        id: icon
        u: store.u
        visible: !store.compact
        anchors.right: parent.right; anchors.rightMargin: 24 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.infoAsked()
    }
}
