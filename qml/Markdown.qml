// SPAppstore - shows the blocks that Markdown.js has read, one below the other: what an author wrote about the app.
// The pictures come from the service, which knows their size before they are read: nothing moves when one comes in. Only
// those near the part that is seen are held in memory.
import QtQuick 2.0

Column {
    id: md
    property real u: 1
    property string api: ""
    property var blocks: []
    property var pictures: ({})                   // by the address in the text: { state, w, h, url }
    property real viewTop: 0                      // which part of this is seen
    property real viewHeight: 1000
    property real shotHeight: 420 * u             // of several pictures side by side
    signal pictureAsked(var all, string url)

    function known(ref) { var p = pictures[ref]; return p ? p : { "state": "none", "w": 0, "h": 0, "url": "" } }
    // the ones of a block that can be shown, or may be soon
    function there(list) {
        var out = []
        for (var i = 0; i < list.length; i++) { var p = known(list[i].ref); if (p.state !== "none") out.push({ "alt": list[i].alt, "state": p.state, "w": p.w, "h": p.h, "url": p.url }) }
        return out
    }
    function missing(list) {
        var out = []
        for (var i = 0; i < list.length; i++) if (known(list[i].ref).state === "none" && list[i].alt !== "") out.push(list[i].alt)
        return out.join(", ")
    }

    // New blocks all lie at the top until they are placed: each picture would be near, and be read
    property bool placed: false
    onBlocksChanged: { placed = false; placing.restart() }
    Component.onCompleted: placing.restart()
    Timer { id: placing; interval: 100; onTriggered: md.placed = true }

    spacing: 14 * u
    Repeater {
        model: md.blocks
        Loader {
            property var b: modelData
            property bool near: md.placed && y + height > md.viewTop - md.viewHeight && y < md.viewTop + 2 * md.viewHeight
            width: md.width
            sourceComponent: b.kind === "text" ? words : b.kind === "head" ? head : b.kind === "item" ? entry : b.kind === "pictures" ? shots : b.kind === "quote" ? quote
                             : b.kind === "code" ? code : b.kind === "row" ? row : b.kind === "line" ? line : more
        }
    }

    Component { id: words
        Text { width: parent ? parent.width : 0; wrapMode: Text.Wrap; textFormat: Text.StyledText; lineHeight: 1.12
               text: b.text; color: paint.text2; font.pixelSize: 24 * md.u } }
    Component { id: head
        Item {
            height: said.height + (b.level < 3 ? 14 : 6) * md.u
            Text { id: said; anchors.bottom: parent.bottom; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.StyledText
                   text: b.text; color: paint.text; font.bold: true; font.pixelSize: (b.level === 1 ? 34 : b.level === 2 ? 30 : 26) * md.u }
        } }
    Component { id: entry                      // not "item": in the Loader above that is its own property
        Item {
            height: said.height
            Text { id: sign; x: (4 + b.depth * 28) * md.u; textFormat: Text.PlainText; text: b.sign; color: paint.primary; font.pixelSize: 24 * md.u }
            Text { id: said; x: sign.x + Math.max(26 * md.u, sign.width + 10 * md.u); width: parent.width - x; wrapMode: Text.Wrap; textFormat: Text.StyledText; lineHeight: 1.08
                   text: b.text; color: paint.text2; font.pixelSize: 24 * md.u }
        } }
    Component { id: quote
        Rectangle {
            height: said.height + 28 * md.u; radius: 16 * md.u; color: paint.infoCard
            Text { id: said; x: 20 * md.u; y: 14 * md.u; width: parent.width - 40 * md.u; wrapMode: Text.Wrap; textFormat: Text.StyledText
                   text: b.text; color: paint.overInfoCard; font.pixelSize: 23 * md.u }
        } }
    Component { id: code
        Rectangle {
            height: said.height + 28 * md.u; radius: 16 * md.u; color: paint.card
            Text { id: said; x: 20 * md.u; y: 14 * md.u; width: parent.width - 40 * md.u; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText
                   text: b.text; color: paint.overTonal; font.pixelSize: 20 * md.u }
        } }
    Component { id: row
        Item {
            id: across
            property var cells: b.cells
            height: inRow.height + 10 * md.u
            Row {
                id: inRow
                spacing: 14 * md.u
                Repeater {
                    model: across.cells
                    Text { width: (across.width - (across.cells.length - 1) * 14 * md.u) / across.cells.length; wrapMode: Text.Wrap; textFormat: Text.StyledText
                           text: modelData; color: b.head ? paint.text : paint.text2; font.bold: b.head; font.pixelSize: 22 * md.u }
                }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(1, Math.round(md.u)); color: paint.line }
        } }
    Component { id: line
        Item { height: 9 * md.u; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: Math.max(1, Math.round(md.u)); color: paint.line } } }
    Component { id: more
        Text { width: parent ? parent.width : 0; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: tr("The page goes on, but is too long to be shown here."); color: paint.text3; font.pixelSize: 22 * md.u } }

    Component { id: shots
        Item {
            id: strip
            property int count: md.there(b.list).length
            property string lost: md.missing(b.list)
            property bool one: count === 1
            height: (count > 0 ? pics.height : 0) + (gone.visible ? gone.height : 0)
            Flickable {                           // several lie side by side, and can be pushed along
                id: pics
                objectName: "pictureStrip"
                visible: strip.count > 0
                width: parent.width; height: along.height; clip: true
                contentWidth: along.width; contentHeight: height; interactive: contentWidth > width + 1
                flickableDirection: Flickable.HorizontalFlick; boundsBehavior: Flickable.StopAtBounds
                Row {
                    id: along
                    spacing: 14 * md.u
                    Repeater {
                        model: b.list                 // stays as it is when a picture comes in, so that the others are not read again
                        Rectangle {
                            id: shot
                            property var pic: md.known(modelData.ref)
                            property bool ready: pic.state === "ready"
                            property bool sized: false    // its width and height have followed: before that it would be read twice
                            Timer { interval: 30; running: shot.ready; onTriggered: shot.sized = true }
                            // as large as there is room for, but never larger than it is
                            property real most: strip.one ? strip.width : strip.width * 0.86
                            property real part: ready ? Math.min(1.5 * md.u, most / pic.w, (strip.one ? 1.6 * md.shotHeight : md.shotHeight) / pic.h) : 1
                            visible: pic.state !== "none"
                            property string label: "Picture " + (index + 1) + (modelData.alt !== "" ? ": " + modelData.alt : "")
                            width: Math.round(ready ? pic.w * part : strip.one ? strip.width : 0.6 * md.shotHeight)
                            height: Math.round(ready ? pic.h * part : strip.one ? 0.6 * md.shotHeight : md.shotHeight)
                            color: "transparent"
                            Rectangle {               // stands in for it, with a glow until it is there
                                anchors.fill: parent; radius: 16 * md.u; color: paint.card; visible: image.opacity < 1; opacity: 1 - image.opacity
                                Rectangle {
                                    anchors.fill: parent; radius: parent.radius; color: paint.raised; opacity: 0
                                    SequentialAnimation on opacity {
                                        running: md.visible && near && image.status !== Image.Ready && image.status !== Image.Error; loops: Animation.Infinite
                                        NumberAnimation { from: 0; to: 0.55; duration: 650; easing.type: Easing.InOutQuad }
                                        NumberAnimation { from: 0.55; to: 0; duration: 650; easing.type: Easing.InOutQuad }
                                    }
                                }
                            }
                            Image {
                                id: image
                                opacity: status === Image.Ready ? 1 : 0
                                Behavior on opacity { NumberAnimation { duration: 240 } }
                                anchors.fill: parent; smooth: true; asynchronous: true; cache: false
                                sourceSize.width: shot.width; sourceSize.height: shot.height
                                source: shot.ready && shot.sized && near ? md.api + shot.pic.url : ""
                            }
                            Text {
                                anchors.centerIn: parent; width: parent.width - 24 * md.u; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight
                                visible: image.status !== Image.Ready; textFormat: Text.PlainText
                                text: image.status === Image.Error ? (modelData.alt !== "" ? modelData.alt : tr("This picture cannot be shown")) : modelData.alt; color: paint.text3; font.pixelSize: 20 * md.u
                            }
                            Rectangle { anchors.fill: parent; color: paint.primary; opacity: touch.pressed ? 0.12 : 0 }
                            MouseArea { id: touch; anchors.fill: parent; enabled: image.status === Image.Ready; onClicked: md.pictureAsked(md.there(b.list), shot.pic.url) }
                        }
                    }
                }
            }
            Text { id: gone; visible: strip.lost !== ""; anchors.bottom: parent.bottom; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                   text: tr("Picture not shown: " + strip.lost); color: paint.text3; font.pixelSize: 20 * md.u }
        } }
}
