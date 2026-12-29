// SPAppstore - what is new in an app, on its page (AppPage.qml): the newest version, or all of them.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: changes
    property var owner                            // AppPage.qml
    property var list                             // what it is scrolled in
    property real u: owner.u
    property var shown: visible ? owner.news : []

    width: parent ? parent.width : 0; height: column.height + 44 * u; radius: 24 * u; color: M.card; clip: folding
    opacity: visible ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 260 } }
    property bool folding: false                  // only a tap moves it: not what is read meanwhile
    Behavior on height { enabled: changes.folding; NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
    Timer { id: folded; interval: 320; onTriggered: changes.folding = false }
    Column {
        id: column
        x: 24 * u; y: 22 * u; width: parent.width - 48 * u; spacing: 16 * u
        Item {
            width: parent.width; height: 40 * u
            Text { anchors.verticalCenter: parent.verticalCenter; text: tr("What's new"); color: M.text; font.pixelSize: 30 * u; font.bold: true }
            StoreButton {
                u: changes.u
                visible: changes.owner.allChanges || changes.owner.log.length > changes.owner.news.length
                anchors.right: parent.right; anchors.rightMargin: -12 * u; anchors.verticalCenter: parent.verticalCenter; width: 190 * u; height: 64 * u; kind: "text"; textSize: 23
                label: changes.owner.allChanges ? "Show less" : "Show more"
                onClicked: { changes.folding = true; folded.restart(); changes.owner.allChanges = !changes.owner.allChanges }
            }
        }
        Repeater {
            model: changes.shown
            Column {
                id: one
                width: column.width; spacing: 10 * u
                Text { visible: text !== ""; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: modelData.title; color: M.primary; font.pixelSize: 25 * u; font.bold: true }
                Markdown {
                    width: parent.width; u: changes.u * 0.94; api: changes.owner.store.api
                    blocks: modelData.blocks; pictures: changes.owner.pictures
                    viewTop: changes.list.contentY - changes.y - column.y - one.y - y; viewHeight: changes.list.height; shotHeight: 300 * changes.u
                    onPictureAsked: changes.owner.pictureAsked(all, url)
                }
            }
        }
    }
}
