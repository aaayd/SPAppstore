// SPAppstore - the bin that an app has just been thrown into: it swallows it, with its lid rattling (Landing.qml says how far that is).
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: bin
    property var clock                            // Landing.qml
    property real t: -1                           // since the app is gone
    property real gulp: clock.part(t, 480, 330)
    objectName: "bin"
    radius: height / 2; color: M.red
    scale: width > height ? 1 : 1 + 0.2 * Math.sin(Math.PI * gulp)       // a wide one would go over the edge of its page
    Image {
        anchors.centerIn: parent; width: Math.round(bin.height * 0.5); height: width; smooth: true; source: "icon-remove.png"
        rotation: 16 * Math.sin(3 * Math.PI * bin.gulp) * (1 - bin.gulp); scale: 1 + 0.15 * Math.sin(Math.PI * bin.gulp)
    }
}
