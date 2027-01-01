// SPAppstore - the globe that opens LanguageDialog: round, as the gear beside it (SettingsButton.qml). A picture and no word, so that it is
// found by whoever ended up in a language they cannot read.
import QtQuick 2.0

Rectangle {
    id: icon
    property real u: 1
    signal clicked()

    objectName: "languageIcon"
    width: Math.round(64 * u); height: width; radius: width / 2
    color: touch.pressed ? paint.raised : paint.card
    scale: touch.pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutQuad } }
    Image { anchors.centerIn: parent; width: Math.round(38 * u); height: width; smooth: true; source: paint.icon("icon-language.png") }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -5 * u; onClicked: icon.clicked() }
}
