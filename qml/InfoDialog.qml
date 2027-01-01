// SPAppstore - what the Store found out about this unit: opened with the "i" at the top right of the settings.
import QtQuick 2.0

Rectangle {
    id: info
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var s: store.st ? store.st : ({})
    property var lines: [["IHU version", s.ihu ? s.ihu.replace(", ", " or ") : "not known"],
                         ["Board", s.board ? s.board : "not known"],
                         ["Homebrew version", s.version ? s.version : "service not running"],
                         ["Free storage", s.freeMb >= 0 ? s.freeMb + " MB" : "not known"]]

    visible: false
    color: "transparent"
    objectName: "infoPage"
    signal logsAsked()
    signal versionsAsked()
    signal shareAsked()
    function open(button) { way.open(button) }
    function close() { way.close() }
    Unfold { id: way; page: info }

    MouseArea { anchors.fill: parent; onClicked: info.close() }
    Rectangle { anchors.fill: parent; color: paint.scrim; opacity: way.shown }
    Rectangle {                                   // the button, that becomes the box
        id: box
        property real wide: info.width - 80 * u
        property real high: body.height + 56 * u
        property real leftEnd: (info.width - wide) / 2
        property real topEnd: (info.height - high) / 2
        x: way.from ? way.between(way.from.x, leftEnd) : leftEnd; y: way.from ? way.between(way.from.y, topEnd) : topEnd
        width: way.from ? way.between(way.from.size, wide) : wide; height: way.from ? way.between(way.from.size, high) : high
        radius: way.from ? way.between(way.from.size / 2, 28 * u) : 28 * u; color: paint.dialog; clip: true; opacity: way.from ? 1 : way.shown
        Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.card; opacity: 1 - way.shown }
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Column {
            id: body
            x: 28 * u; y: 28 * u; width: box.wide - 56 * u; spacing: 18 * u       // as wide as in the end: no word changes its line on the way
            Text { x: 52 * u + 24 * u * (1 - way.part(0)); opacity: way.part(0); text: tr("About this unit"); color: paint.text; font.pixelSize: 34 * u }
            Repeater {
                model: info.lines
                Item {
                    width: body.width; height: 34 * u; opacity: way.part(1 + index)
                    Text { text: tr(modelData[0]); color: paint.text2; font.pixelSize: 24 * u }
                    Text { x: 230 * u; width: parent.width - x; elide: Text.ElideRight; text: tr(modelData[1]); color: paint.text; font.pixelSize: 24 * u }
                }
            }
            StoreButton {                         // they were shared by another version than this one: once more, if the user likes to
                u: info.u
                visible: store.telemetry !== null && store.telemetry.again === true
                opacity: way.part(4); width: parent.width; height: 72 * u; kind: "tonal"
                label: "Share car metrics again"
                onClicked: { info.close(); info.shareAsked() }
            }
            Row {
                opacity: way.part(4); anchors.right: parent.right; spacing: 8 * u
                StoreButton {                     // the log files, and saving them to a USB stick
                    u: info.u
                    width: 130 * u; height: 72 * u; kind: "tonal"
                    label: "Logs"
                    onClicked: { info.close(); info.logsAsked() }
                }
                StoreButton {                     // going back to an older Homebrew, where its update source lists some
                    u: info.u
                    visible: store.ownVersions !== null
                    width: 160 * u; height: 72 * u; kind: "tonal"
                    label: "Versions"
                    active: !store.busy
                    onClicked: { info.close(); info.versionsAsked() }
                }
                StoreButton {
                    u: info.u
                    width: 130 * u; height: 72 * u
                    label: "Close"
                    onClicked: info.close()
                }
            }
        }
    }
    Image {                                       // the i goes along, to its title
        property real size: Math.round(44 * u)
        property real small: way.from ? way.from.size * 0.6 : 0
        width: way.from ? way.between(small, size) : size; height: width; smooth: true; source: paint.icon("icon-info.png")
        x: way.from ? way.between(way.from.x + (way.from.size - small) / 2, box.leftEnd + 22 * u) : box.leftEnd + 22 * u
        y: way.from ? way.between(way.from.y + (way.from.size - small) / 2, box.topEnd + 28 * u) : box.topEnd + 28 * u
        opacity: way.from ? 1 : way.shown
    }
}
