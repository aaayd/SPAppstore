// SPAppstore - the warning sign beside the gear, while something is not as it should be (Store.qml: warnings). It pops up,
// shakes and sends out a ring; a few times more until it was looked at, then it keeps still: this is seen while driving, too.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: icon
    property real u: 1
    property int count: 0
    property string key: ""                       // which ones there are: another one is news
    property string seen: ""                      // those that were looked at: Store.qml keeps them, as there are two of this sign
    property bool on: count > 0
    property bool fresh: on && key !== seen
    property string label: "Warnings"
    property int nudges: 0
    signal clicked()

    objectName: "warningIcon"
    width: Math.round(64 * u); height: width
    visible: pop > 0
    property real pop: on ? 1 : 0                 // how much of it is there
    Behavior on pop { NumberAnimation { duration: 380; easing.type: icon.on ? Easing.OutBack : Easing.InQuad; easing.overshoot: 2.2 } }

    function nudge() { shake.restart(); ripple.restart() }
    onKeyChanged: { nudges = 0; hello.restart() }        // "fresh" may not have followed yet: the timer looks at it
    onOnChanged: if (on) { nudges = 0; hello.restart() }
    Component.onCompleted: hello.restart()
    Timer { id: hello; interval: 300; onTriggered: if (icon.fresh) icon.nudge() }
    Timer { interval: 5000; repeat: true; running: icon.fresh && icon.visible && icon.nudges < 3; onTriggered: { icon.nudges++; icon.nudge() } }

    Rectangle {                                   // the ring that goes out from it
        property real wave: 0
        id: ring
        anchors.centerIn: parent; width: (60 + 30 * wave) * u; height: width; radius: width / 2
        color: "transparent"; border.color: M.warn; border.width: Math.max(1, 4 * u * (1 - wave)); opacity: wave > 0 ? 0.8 * (1 - wave) : 0
        NumberAnimation { id: ripple; target: ring; property: "wave"; from: 0; to: 1; duration: 850; loops: 2; easing.type: Easing.OutCubic; onStopped: ring.wave = 0 }
    }
    Rectangle { anchors.fill: parent; radius: width / 2; color: M.warnCard; scale: Math.min(1, icon.pop) * (touch.pressed ? 0.92 : 1) }
    Image {
        id: sign
        objectName: "warningSign"
        anchors.centerIn: parent; width: Math.round(40 * u); height: width; smooth: true; source: "icon-warning.png"
        scale: Math.max(0, icon.pop); transformOrigin: Item.Bottom
        SequentialAnimation {
            id: shake
            NumberAnimation { target: sign; property: "rotation"; to: -13; duration: 80; easing.type: Easing.OutQuad }
            NumberAnimation { target: sign; property: "rotation"; to: 11; duration: 110; easing.type: Easing.InOutQuad }
            NumberAnimation { target: sign; property: "rotation"; to: -8; duration: 110; easing.type: Easing.InOutQuad }
            NumberAnimation { target: sign; property: "rotation"; to: 5; duration: 110; easing.type: Easing.InOutQuad }
            NumberAnimation { target: sign; property: "rotation"; to: 0; duration: 130; easing.type: Easing.InOutQuad }
        }
    }
    Rectangle {                                   // how many, if there are several
        visible: icon.count > 1
        anchors.right: parent.right; anchors.rightMargin: -4 * u; y: -4 * u; width: 26 * u; height: width; radius: width / 2; color: M.text
        Text { anchors.centerIn: parent; text: icon.count; color: M.surface; font.pixelSize: 18 * u; font.bold: true }
    }
    MouseArea { id: touch; anchors.fill: parent; anchors.margins: -5 * u; enabled: icon.on; onClicked: icon.clicked() }
}
