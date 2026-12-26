// SPAppstore - the apps the Store has installed.
import QtQuick 2.0
import "Material.js" as M

SwipeList {
    id: tabList
    signal versionsAsked(var item)
    rows: store.installed
    delegate: Rectangle {
        id: row
        property bool auto: store.st && parseInt(store.st.autostart) === parseInt(modelData.id)      // it is the one that starts with the car
        x: tabList.rowX; width: tabList.width; height: 180 * u; radius: 24 * u; color: M.card
        LetterIcon { u: store.u; x: 20 * u; y: 16 * u; picture: store.pictureOf(modelData); name: modelData.name; appId: modelData.id }
        Text { x: 106 * u; y: 12 * u; width: parent.width - 126 * u; elide: Text.ElideRight
               textFormat: Text.PlainText; text: modelData.name + "  " + modelData.version; color: M.text; font.pixelSize: 30 * u }
        Text { x: 106 * u; y: 56 * u; width: parent.width - 126 * u; elide: Text.ElideMiddle
               text: modelData.id + "  |  " + (modelData.repoLabel ? modelData.repoLabel : modelData.repo); color: M.text2; font.pixelSize: 20 * u }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 18 * u; y: 96 * u; spacing: 10 * u
            StoreButton {
                u: store.u
                width: 230 * u; height: 72 * u; textSize: 24; kind: row.auto ? "filled" : "tonal"
                label: row.auto ? "Starts with car" : "Start with car"
                active: store.online
                onClicked: store.act("/api/autostart?id=" + (row.auto ? "0" : modelData.id))
            }
            StoreButton {                         // only where there is something to choose
                u: store.u
                visible: store.versionsOf(modelData) !== null
                width: 150 * u; height: 72 * u; textSize: 24; kind: "tonal"
                label: "Versions"
                active: !store.busy
                onClicked: tabList.versionsAsked(modelData)
            }
            StoreButton {
                u: store.u
                width: 150 * u; height: 72 * u; textSize: 24; kind: "red"
                label: "Uninstall"
                active: store.canRemove
                onClicked: store.ask("Uninstall " + modelData.name + "?", "The app and its saved data are deleted from the unit.",
                                     "/api/uninstall?id=" + modelData.id, "Uninstalling " + modelData.name)
            }
        }
    }
    Text {
        visible: store.online && store.installed.length === 0
        x: tabList.rowX; width: tabList.width; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 26 * u
        text: "Nothing installed by the Store yet. Apps that came with the unit are not listed here and are never changed."
    }
}
