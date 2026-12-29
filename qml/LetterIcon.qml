// SPAppstore - an app's picture, or, where it has none, its first letter on a colour of its own.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: tile
    property real u: 1
    property string name: ""
    property string appId: ""
    property string picture: ""                    // its address, or ""
    property bool dim: false
    property real size: 68
    property bool here: false                      // installed on this unit
    property real landed: 1                        // the size of the tick, while that is on its way here (Landing.qml)
    property real mark: 0.42                       // how large that tick is, of the picture
    property string sign: "icon-here.png"          // what is on it
    property color under: M.card                   // what the picture lies on
    property bool shown: image.status === Image.Ready
    width: size * u; height: width; radius: width * 0.29
    color: shown ? "transparent" : dim ? M.dialog : M.tone(appId)[0]
    Text { anchors.centerIn: parent; visible: !tile.shown; text: tile.name.charAt(0).toUpperCase(); color: tile.dim ? M.text3 : M.tone(tile.appId)[1]
           font.pixelSize: tile.width / 2; font.bold: true }
    Image { id: image; anchors.fill: parent; source: tile.picture; visible: tile.shown; opacity: tile.dim ? 0.4 : 1
            fillMode: Image.PreserveAspectFit; smooth: true; sourceSize.width: 136; sourceSize.height: 136 }
    Rectangle {                                    // on this unit: a green tick on the corner
        id: badge
        objectName: "hereBadge"
        visible: tile.here && tile.landed > 0; scale: tile.landed
        width: Math.round(tile.width * tile.mark); height: width; radius: width / 2; color: tile.under
        x: tile.width - width * 0.74; y: x
        Rectangle {
            anchors.fill: parent; anchors.margins: Math.max(2, Math.round(tile.width * 0.045)); radius: width / 2; color: M.good
            Image { anchors.centerIn: parent; width: Math.round(parent.width * 0.86); height: width; smooth: true; source: tile.sign }
        }
    }
}
