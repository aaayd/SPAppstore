// SPAppstore - the bar along the top: the logo, room for the switch between the sections (StoreTabs.qml), the warning sign, the gear that opens SettingsPage, and the globe that opens LanguageDialog. The "i" is in the settings.
import QtQuick 2.0

Rectangle {
    id: header
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    signal languageAsked(var button)
    signal settingsAsked(var button)
    signal warningsAsked(var sign)

    height: 96 * u
    color: paint.surface
    Image {
        id: logo
        source: "logo.png"; smooth: true
        x: 20 * u; anchors.verticalCenter: parent.verticalCenter; width: 72 * u; height: 72 * u
    }
    Text {                                        // on the small tile, which has no sections
        visible: store.compact
        anchors.left: logo.right; anchors.leftMargin: 16 * u; anchors.verticalCenter: parent.verticalCenter
        text: "Homebrew"; color: paint.text; font.pixelSize: 38 * u
    }
    Text {
        visible: store.compact && !store.online
        anchors.right: gear.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: parent.verticalCenter
        text: tr("starting..."); color: paint.text2; font.pixelSize: 24 * u
    }
    SettingsButton {
        id: gear
        u: store.u
        visible: !store.compact
        anchors.right: icon.visible ? icon.left : parent.right; anchors.rightMargin: (icon.visible ? 10 : 20) * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.settingsAsked(gear)
    }
    WarningButton {
        id: sign
        u: store.u
        count: store.compact ? 0 : store.warnings.length; key: store.warningKey; seen: store.warningsSeen
        anchors.right: gear.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.warningsAsked(sign)
    }
    LanguageButton {                              // only where there is a choice: as the line "Language" of the settings
        id: icon
        u: store.u
        visible: !store.compact && !!store.st && !!store.st.languages && (store.st.languages.length > 0 || (!!store.packs && store.packs.can))
        anchors.right: parent.right; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
        onClicked: header.languageAsked(icon)
    }
}
