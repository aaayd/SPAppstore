// SPAppstore - what the warning sign stands for (WarningButton.qml), in a box that comes out of it. A touch beside it closes it.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: panel
    objectName: "warningPanel"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var list: []                         // only another one when they say something else: OK is not made anew under the finger
    property string key: store.warningKey
    onKeyChanged: list = store.warnings
    Component.onCompleted: list = store.warnings
    property real fromX: 0                        // the middle of the sign, and its lower edge
    property real fromY: 0
    property real shown: 0
    property bool going: false

    visible: false
    opacity: store.compact ? 0 : 1
    function open(sign) {
        var p = sign.mapToItem(panel, sign.width / 2, sign.height)
        fromX = p.x; fromY = p.y; going = false; visible = true
        grow.stop(); grow.to = 1; grow.start()
    }
    function close() { going = true; grow.stop(); grow.to = 0; grow.start() }
    onListChanged: if (visible && !going && list.length === 0) close()
    onShownChanged: if (going && shown === 0) { going = false; visible = false }
    NumberAnimation { id: grow; target: panel; property: "shown"; duration: 190; easing.type: Easing.OutCubic }

    MouseArea { anchors.fill: parent; onClicked: panel.close() }
    Rectangle { anchors.fill: parent; color: M.scrim; opacity: panel.shown * 0.7 }
    Rectangle { x: panel.fromX - width / 2; y: box.y - height / 2; width: 26 * u; height: width; rotation: 45; color: M.dialog; opacity: panel.shown }     // it points to the sign
    Rectangle {
        id: box
        x: Math.max(20 * u, Math.min(parent.width - width - 20 * u, panel.fromX - width * 0.8)); y: panel.fromY + 18 * u
        width: Math.min(parent.width - 40 * u, 620 * u); height: Math.min(parent.height - y - 16 * u, rows.height + 48 * u)
        radius: 28 * u; color: M.dialog; opacity: panel.shown
        scale: 0.85 + 0.15 * panel.shown; transformOrigin: Item.TopRight
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Flickable {
            anchors.fill: parent; anchors.topMargin: 24 * u; anchors.bottomMargin: 24 * u; clip: true
            contentWidth: width; contentHeight: rows.height; boundsBehavior: Flickable.StopAtBounds; interactive: contentHeight > height + 1
            Column {
                id: rows
                x: 26 * u; width: parent.width - 52 * u; spacing: 26 * u
                Repeater {
                    model: panel.list
                    Item {
                        width: rows.width; height: words.height
                        Image { id: small; width: Math.round(40 * u); height: width; smooth: true; source: "icon-warning.png" }
                        Column {
                            id: words
                            x: 58 * u; width: parent.width - x; spacing: 8 * u
                            Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: tr(modelData.title); color: M.text; font.pixelSize: 27 * u; font.bold: true }
                            Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: tr(modelData.text); color: M.text2; font.pixelSize: 23 * u }
                            StoreButton {
                                u: panel.u
                                visible: modelData.done !== ""
                                width: 150 * u; height: 64 * u; kind: "tonal"; label: "OK"; textSize: 24
                                onClicked: panel.store.act(modelData.done)
                            }
                        }
                    }
                }
            }
        }
    }
}
