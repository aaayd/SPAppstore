// SPAppstore - stands in for the author's page while that is read: the outline of pictures and lines, with a glow that runs down them.
import QtQuick 2.0
import "Material.js" as M

Column {
    id: bones
    objectName: "loadingPage"
    property real u: 1
    property real shotHeight: 300 * u
    property real phase: 0                        // one animation for all of them
    function glow(n) { return 0.3 + 0.55 * Math.abs(Math.cos(Math.PI * (phase - n * 0.09))) }

    spacing: 18 * u
    opacity: visible ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 200 } }
    NumberAnimation on phase { from: 0; to: 1; duration: 1300; loops: Animation.Infinite; running: bones.visible }

    Repeater {
        model: [0.96, 0.7]
        Rectangle { width: bones.width * modelData; height: 22 * bones.u; radius: height / 2; color: M.raised; opacity: bones.glow(index) }
    }
    Item {
        width: parent.width; height: bones.shotHeight; clip: true
        Repeater {
            model: 2
            Rectangle { x: index * (width + 14 * bones.u); width: Math.round(bones.shotHeight * 0.87); height: bones.shotHeight; radius: 16 * bones.u; color: M.raised; opacity: bones.glow(2 + index * 1.5) }
        }
    }
    Repeater {
        model: [0.4, 0.92, 0.98, 0.55]
        Rectangle { width: bones.width * modelData; height: (index === 0 ? 30 : 22) * bones.u; radius: height / 2; color: M.raised; opacity: bones.glow(4 + index) }
    }
}
