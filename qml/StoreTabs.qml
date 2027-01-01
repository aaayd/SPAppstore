// SPAppstore - the switch between the two sections, in the bar along the top: a pill, with a lighter one that slides to the one that is open.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: bar
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property int current: store.tab === "repos" ? 1 : 0
    property real pad: Math.round(6 * u)
    // the longer word gets more of the room
    property real first: Math.round((width - 2 * pad) * 0.43)

    height: Math.round(64 * u); radius: height / 2; color: M.card
    Rectangle {
        id: pill
        y: bar.pad; height: bar.height - 2 * bar.pad; radius: height / 2; color: M.tonal
        x: bar.current === 0 ? bar.pad : bar.pad + bar.first
        width: bar.current === 0 ? bar.first : bar.width - 2 * bar.pad - bar.first
        Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
    }
    Repeater {
        model: [{ "name": "Apps", "icon": "icon-apps.png" }, { "name": "Repositories", "icon": "icon-repos.png" }]
        Item {
            id: part
            property string label: modelData.name
            property bool on: bar.current === index
            x: index === 0 ? bar.pad : bar.pad + bar.first; width: index === 0 ? bar.first : bar.width - 2 * bar.pad - bar.first; height: bar.height
            scale: touch.pressed ? 0.95 : 1
            Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutQuad } }
            Row {
                anchors.centerIn: parent; spacing: 10 * u
                opacity: part.on ? 1 : 0.68
                Behavior on opacity { NumberAnimation { duration: 200 } }
                Image { anchors.verticalCenter: parent.verticalCenter; width: Math.round(28 * u); height: width; smooth: true; source: M.icon(modelData.icon) }
                Text { anchors.verticalCenter: parent.verticalCenter; text: tr(modelData.name); color: M.onTonal; font.pixelSize: 25 * u; font.bold: part.on }
            }
            MouseArea { id: touch; anchors.fill: parent; anchors.topMargin: -10 * u; anchors.bottomMargin: -10 * u; onClicked: store.goTo(index) }
        }
    }
}
