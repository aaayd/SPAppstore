// SPAppstore - the arrow of something that opens in its place: down when it is closed, up when it is open.
import QtQuick 2.0

Image {
    property real u: 1
    property bool open: false
    width: 36 * u; height: 36 * u; smooth: true; source: "icon-down.png"
    rotation: open ? 180 : 0
    Behavior on rotation { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
}
