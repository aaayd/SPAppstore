// SPAppstore - the tabs, with a line under the one that is open.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: bar
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var names: ["Apps", "Installed", "Repositories"]
    property int current: store.tabs.indexOf(store.tab)

    height: 80 * u
    Row {
        anchors.fill: parent
        Repeater {
            model: bar.names
            Item {
                property string label: modelData
                width: bar.width / 3; height: bar.height
                Rectangle { anchors.fill: parent; anchors.margins: 6 * u; radius: 16 * u; color: M.primary; opacity: touch.pressed ? 0.14 : 0
                            Behavior on opacity { NumberAnimation { duration: 140 } } }
                Text { anchors.centerIn: parent; text: modelData; font.pixelSize: 27 * u; font.bold: bar.current === index
                       color: bar.current === index ? M.primary : M.text2 }
                MouseArea { id: touch; anchors.fill: parent; onClicked: { store.tab = store.tabs[index]; store.notice = "" } }
            }
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: M.line }
    Rectangle {
        anchors.bottom: parent.bottom; width: 120 * u; height: 5 * u; radius: 2.5 * u; color: M.primary
        x: (bar.current + 0.5) * bar.width / 3 - width / 2
        Behavior on x { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
    }
}
