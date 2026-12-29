// SPAppstore - the bar along the bottom, with Full screen. It is there only on the home screen.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: bar
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u

    visible: store.canFullScreen && !store.compact
    property real full: visible ? 92 * u : 0
    height: Math.max(0, full - store.fold)        // it goes down out of the way with a scroll
    clip: true
    color: M.surface
    StoreButton {
        u: store.u
        visible: bar.height > 1
        anchors.horizontalCenter: parent.horizontalCenter; y: 12 * u
        width: parent.width - 40 * u; height: 68 * u
        kind: "tonal"; label: "Full screen"
        onClicked: store.fullScreenAsked()
    }
}
