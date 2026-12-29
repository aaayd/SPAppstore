// SPAppstore - the bar along the top: the logo, room for the switch between the sections (StoreTabs.qml), the gear that opens SettingsPage, the "i" that opens InfoDialog, and the warning sign.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: header
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    signal infoAsked(var button)
    signal settingsAsked(var button)
    signal warningsAsked(var sign)

    height: 96 * u
    color: M.surface
    Image {
        id: logo
        source: "logo.png"; smooth: true
        x: 20 * u; anchors.verticalCenter: parent.verticalCenter; width: 72 * u; height: 72 * u
    }
    Text {                                        // on the small tile, which has no sections
        visible: store.compact
        anchors.left: logo.right; anchors.leftMargin: 16 * u; anchors.verticalCenter: parent.verticalCenter
        text: "Homebrew"; color: M.text; font.pixelSize: 38 * u
    }
    Text {
        visible: store.compact && !store.online
        anchors.right: gear.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: parent.verticalCenter
        text: tr("starting..."); color: M.text2; font.pixelSize: 24 * u
    }
    SettingsButton {
        id: gear
        u: store.u
        visible: !store.compact
        anchors.right: icon.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.settingsAsked(gear)
    }
    WarningButton {
        id: sign
        u: store.u
        count: store.compact ? 0 : store.warnings.length; key: store.warningKey; seen: store.warningsSeen
        anchors.right: gear.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.warningsAsked(sign)
    }
    InfoButton {
        id: icon
        u: store.u
        visible: !store.compact
        anchors.right: parent.right; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.infoAsked(icon)
    }
}
