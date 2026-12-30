// SPAppstore - three bars that go up and down: this app is open. On the button that cannot remove it meanwhile.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: bars
    property real u: 1

    width: 34 * u; height: width; radius: width / 2; color: M.good
    Repeater {
        model: 3
        Rectangle {
            property real up: [0.6, 1, 0.45][index]
            x: bars.width / 2 + (index * 6 - 8) * u; y: 24 * u - height
            width: 4 * u; height: 14 * u * up; radius: 2 * u; color: M.onGood
            SequentialAnimation on up {
                running: bars.visible; loops: Animation.Infinite
                NumberAnimation { to: [1, 0.35, 0.8][index]; duration: [420, 520, 360][index]; easing.type: Easing.InOutQuad }
                NumberAnimation { to: [0.4, 1, 0.3][index]; duration: [380, 460, 500][index]; easing.type: Easing.InOutQuad }
            }
        }
    }
}
