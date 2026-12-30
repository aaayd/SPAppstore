// SPAppstore - the lines above the lists: what is going on, and what needs an answer. What is only to be known is behind the
// warning sign (WarningButton.qml).
import QtQuick 2.0
import "Material.js" as M

Column {
    id: lines
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u

    spacing: 10 * u
    Rectangle {                           // 3.1 or 3.2?
        visible: store.online && store.ihuOpen && (store.ihuAsk || store.st.ihu === store.st.ihuCan)
        width: parent.width; height: ihuText.height + 112 * u; radius: 20 * u; color: M.card
        Text {
            id: ihuText
            x: 24 * u; y: 14 * u; width: parent.width - 48 * u; wrapMode: Text.WordWrap
            color: M.text; font.pixelSize: 24 * u
            text: tr("Which IHU does this car have? The 3.1 is only in 90-series cars built from week 46 of 2017 to week 16 of 2018. Later cars have the 3.2.")
                  + (store.st && store.st.board ? "\n" + tr("Board") + " " + store.st.board : "")
        }
        Row {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 14 * u; x: 24 * u; spacing: 14 * u
            Repeater {
                model: ["3.1", "3.2"]
                StoreButton {
                    u: store.u
                    width: 180 * u; height: 64 * u
                    kind: (store.st && store.st.ihu === modelData) ? "good" : "filled"
                    label: "IHU " + modelData
                    onClicked: { store.ihuAsk = false; store.act("/api/ihu?version=" + modelData) }
                }
            }
        }
    }
    Rectangle {                           // a newer Store, offered by its update source
        visible: store.online && store.upd.available && store.free     // while apps are installed it only waits: going away would move the list
        width: parent.width; height: 84 * u; radius: 20 * u; color: M.infoCard
        Text {
            x: 24 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 250 * u; elide: Text.ElideRight
            color: M.onInfoCard; font.pixelSize: 24 * u
            text: tr("Homebrew " + store.upd.version + " is available  (" + store.sizeText(store.upd.size) + ")")
        }
        StoreButton {
            u: store.u
            anchors.right: parent.right; anchors.rightMargin: 12 * u; anchors.verticalCenter: parent.verticalCenter
            width: 180 * u; height: 60 * u
            label: "Update"
            textSize: 24; active: !store.busy
            onClicked: store.ask("Update Homebrew to " + store.upd.version + "?",
                                 "The new version is downloaded and checked, then the Store's service starts again with it. Your repositories and installed apps stay as they are.",
                                 "/api/selfupdate", "Updating Homebrew")
        }
    }
    Rectangle {                           // several apps have a newer version: all at once. One of them has its button in the list
        id: updatesCard
        objectName: "updatesCard"
        property int all: store.updatesListed     // some may have a question of their own, and are not among them
        visible: store.online && store.canQueue && store.updates.length > (store.updating ? 0 : 1) && store.tab !== "repos" && store.free
        width: parent.width; height: 84 * u; radius: 20 * u; color: M.card
        Column {
            x: 24 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 272 * u; spacing: 2 * u
            Text { width: parent.width; elide: Text.ElideRight; color: M.text; font.pixelSize: 25 * u
                   text: tr(store.updating || store.updates.length === updatesCard.all ? store.count(store.updates.length, store.updating ? "more app" : "app") + (store.updates.length === 1 ? " has" : " have") + " an update" : store.updates.length + " of " + updatesCard.all + " updates can go in together") }
            Text { width: parent.width; elide: Text.ElideRight; color: M.text2; font.pixelSize: 21 * u; textFormat: Text.PlainText
                   text: tr(store.namesOf(store.updates, 99)) }
        }
        StoreButton {
            u: store.u
            anchors.right: parent.right; anchors.rightMargin: 12 * u; anchors.verticalCenter: parent.verticalCenter
            width: 224 * u; height: 60 * u; kind: "good"
            label: "Update all"
            textSize: 24
            onClicked: store.updateAll()
        }
    }
    Rectangle {                           // offline: the reason, and the switch for the unit's firewall
        visible: store.online && store.netError() !== "" && store.free
        width: parent.width; height: Math.max(netText.height, 60 * u) + 24 * u; radius: 20 * u; color: M.errorCard
        Text {
            id: netText
            x: 24 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - (allowButton.visible ? 330 : 32) * u
            wrapMode: Text.Wrap; color: M.danger; font.pixelSize: 22 * u
            text: tr((store.apps.length > 0 ? "No connection. The apps are those listed the last time. " : "") + store.netError())
        }
        StoreButton {
            u: store.u
            id: allowButton
            visible: store.online && !store.st.allowed
            anchors.right: parent.right; anchors.rightMargin: 12 * u; anchors.verticalCenter: parent.verticalCenter
            width: 290 * u; height: 60 * u
            label: "Allow internet access"
            textSize: 24
            onClicked: store.ask("Allow internet access?", "The unit's firewall may be blocking this app. This adds a permission for outgoing secure web connections and name lookups. It covers the whole unit, not only this app. Nothing incoming is opened, and you can take it back on the Repositories tab.",
                                 "/api/allow?on=1")
        }
    }
    Text {
        visible: store.notice !== ""
        width: parent.width; wrapMode: Text.WordWrap; text: tr(store.notice); color: store.notice === store.thanks ? M.text2 : M.danger; font.pixelSize: 24 * u
    }
    Text {
        visible: !store.online
        width: parent.width; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 26 * u
        text: tr("Waiting for the Store service. If this stays, tap the i, then Logs, and take a photo of what it says.")
    }
}
