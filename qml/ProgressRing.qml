// SPAppstore - in the place of an app's button while it is on its way: a clock while it waits for its turn, then a ring
// that fills with the download, or runs round while nobody knows how long it takes. No Canvas: the ring is one of the 64
// pictures in icon-ring.png (tools/make-icons.py), seen through a hole of its size.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: ring
    property real u: 1
    property string label: ""
    property string picture: "icon-install-off.png"      // in the middle, while there is no percentage
    property bool waiting: false
    property real part: -1                        // how much is done, 0 to 1, or -1 if that is not known
    property real filled: Math.max(0, Math.min(1, part))
    property int step: Math.round(filled * 63)
    property int row: Math.floor(step / 8)        // on its own: the unit's Qt 5.1 forgets to round in -Math.floor(...), and the ring slid up and down
    property bool turning: visible && !waiting
    Behavior on filled { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }

    Rectangle { anchors.fill: parent; anchors.margins: Math.round(ring.width / 80); radius: width / 2; color: M.dialog; border.color: M.raised; border.width: Math.round(5 * u) }
    Image {                                       // the part that runs round: paler behind a ring that fills
        anchors.fill: parent; smooth: true; visible: ring.turning; opacity: ring.part >= 0 ? 0.35 : 1
        source: ring.turning ? M.icon("icon-turning.png") : ""
        NumberAnimation on rotation { from: 0; to: 360; duration: 1100; loops: Animation.Infinite; running: ring.turning }
    }
    Item {
        anchors.fill: parent; clip: true; visible: ring.turning && ring.part >= 0
        Image {
            x: -(ring.step % 8) * ring.width; y: -ring.row * ring.width; width: 8 * ring.width; height: width
            sourceSize.width: width; sourceSize.height: width; source: ring.turning ? M.icon("icon-ring.png") : ""
        }
    }
    Text { anchors.centerIn: parent; visible: ring.turning && ring.part >= 0; text: Math.floor(ring.filled * 100) + "%"; color: M.text; font.pixelSize: 20 * u }
    Image {
        anchors.centerIn: parent; width: Math.round(32 * u); height: width; sourceSize.width: width; sourceSize.height: width; smooth: true
        visible: ring.waiting || ring.part < 0; source: !ring.visible ? "" : ring.waiting ? "icon-waiting.png" : ring.picture
    }
}
