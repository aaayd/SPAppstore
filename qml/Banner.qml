// SPAppstore - fills the part of the home-screen place that lies under the unit's own banner. The unit takes the
// touches there, so there is nothing to press. The text stands at the bottom, clear of what the unit draws on top.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: banner
    property var store                            // Store.qml: the state
    property int updates: {
        var n = 0
        for (var i = 0; i < store.apps.length; i++) if (store.apps[i].state === "update") n++
        return n
    }
    color: M.surface                              // plain, one piece with the app below it
    Image {                                       // tools/make-icons.py draws it
        id: logo
        objectName: "bannerLogo"
        source: "logo.png"; smooth: true
        x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; width: 96; height: 96
    }
    Column {
        anchors.left: logo.right; anchors.leftMargin: 18; anchors.right: parent.right; anchors.rightMargin: 20
        anchors.verticalCenter: logo.verticalCenter; spacing: 2
        Text { objectName: "bannerTitle"; text: "Homebrew"; color: M.text; font.pixelSize: 44; font.bold: true }
        Text {
            width: parent.width; elide: Text.ElideRight; color: M.text2; font.pixelSize: 22
            text: !store.online ? "Starting..."
                  : store.installed.length + " installed, " + store.apps.length + " available"
                    + (banner.updates > 0 ? ", " + banner.updates + (banner.updates === 1 ? " update" : " updates") : "")
        }
    }
}
