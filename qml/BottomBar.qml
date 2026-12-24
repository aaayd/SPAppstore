// SPAppstore - the bar along the bottom, with Full screen. It is there only on the home screen.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: bar
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u

    visible: store.canFullScreen && !store.compact
    height: visible ? 92 * u : 0
    color: M.surface
    StoreButton {
        u: store.u
        anchors.centerIn: parent
        width: parent.width - 40 * u; height: 68 * u
        kind: "tonal"; label: "Full screen"
        onClicked: store.fullScreenAsked()
    }
}
