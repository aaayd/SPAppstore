// SPAppstore - a filter of a list, beside its search: filled and with a tick while it is on. It does not change by itself.
import QtQuick 2.0

Rectangle {
    id: filter
    property real u: 1
    property string text: ""
    property string label: text
    property bool on: false
    property string icon: ""                      // in the place of the tick, while it is off
    signal clicked()

    width: name.width + (on || icon !== "" ? 78 : 48) * u; height: 72 * u; radius: height / 2; clip: true
    Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
    color: on ? paint.tonal : paint.card
    Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.overTonal; opacity: touch.pressed ? 0.18 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } } }
    Image { x: 20 * u; anchors.verticalCenter: parent.verticalCenter; width: 28 * u; height: 28 * u; smooth: true; visible: filter.on || filter.icon !== ""; source: paint.icon(filter.on ? "icon-tick.png" : filter.icon) }
    Text { id: name; x: (filter.on || filter.icon !== "" ? 54 : 24) * u; anchors.verticalCenter: parent.verticalCenter
           textFormat: Text.PlainText; text: tr(filter.text); color: filter.on ? paint.overTonal : paint.text2; font.pixelSize: 24 * u }
    MouseArea { id: touch; anchors.fill: parent; onClicked: filter.clicked() }
}
