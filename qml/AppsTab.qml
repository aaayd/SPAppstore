// SPAppstore - the apps the repositories offer, each once: Store.qml puts those together that several of them have.
import QtQuick 2.0
import "Material.js" as M
import "Search.js" as Search

Item {
    id: appsTab
    signal searchAsked()
    signal sourcesAsked(var offer)
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property alias slip: tabList.slip
    property string query: ""
    property var shown: pick(query, store.offers)

    function pick(text, offers) {
        var out = []
        for (var i = 0; i < offers.length; i++) {
            var o = offers[i], where = ""
            for (var k = 0; k < o.same.length; k++) {           // of every repository that has it; repoText has its owner in it
                var a = o.same[k], r = store.repos[a.repo]
                where += " " + a.name + " " + a.author + " " + a.version + " " + a.summary + " " + store.repoText(r) + (r ? " " + r.name : "")
            }
            if (Search.fits(text.trim(), where, o.app.id)) out.push(o)
        }
        return out
    }
    function search(text) { query = text.trim(); tabList.positionViewAtBeginning() }
    function countText(text) {
        if (text.trim() === "") return "Type part of an app's name, its author, its package ID, or the name or owner of its repository."
        var n = pick(text, store.offers).length
        return n === 0 ? "Nothing matches so far." : n === 1 ? "1 app matches." : n + " apps match."
    }

    SearchField {
        id: field
        u: store.u
        // in the place on the home screen only where there is more than fits: every line counts there
        visible: appsTab.query !== "" || store.offers.length > (store.widget ? 3 : 0)
        width: parent.width; height: visible ? 72 * u : 0
        text: appsTab.query; hint: "Search for apps"
        onAsked: appsTab.searchAsked()
        onCleared: appsTab.search("")
    }
    SwipeList {
        id: tabList; store: appsTab.store
        anchors.top: field.bottom; anchors.topMargin: field.visible ? 12 * u : 0; anchors.bottom: parent.bottom; width: parent.width
        rows: appsTab.shown
        delegate: Rectangle {
            id: appRow
            property var app: modelData.app
            // made for other IHU versions than this one: listed, but greyed out and not installable
            property bool unsupported: app.supported === false && app.state !== "self"
            property bool conflict: app.state === "conflict"         // another app with the same ID is installed
            property var queued: store.queuedAs(app)                 // its place among those being installed one after the other, or null
            property bool several: modelData.same.length > 1 && app.state !== "self" && app.state !== "foreign"
            x: tabList.rowX; width: tabList.width; height: (several ? 206 : 172) * u; radius: 24 * u; color: unsupported ? "#18191a" : M.card
            LetterIcon { u: store.u; x: 20 * u; y: 20 * u; picture: store.pictureOf(app); name: app.name; appId: app.id; dim: appRow.unsupported }
            Text { x: 106 * u; y: 12 * u; width: parent.width - 330 * u; elide: Text.ElideRight
                   textFormat: Text.PlainText; text: app.name; color: appRow.unsupported ? M.text3 : M.text; font.pixelSize: 30 * u }
            Text { x: 106 * u; y: 54 * u; width: parent.width - 330 * u; elide: Text.ElideRight
                   textFormat: Text.PlainText; text: app.version + (app.author !== "" ? "  |  " + app.author : "") + "  |  " + store.sizeText(app.size)
                         + (app.ihu ? "  |  IHU " + app.ihu : "")
                   color: appRow.unsupported ? "#6b6e6d" : M.text2; font.pixelSize: 22 * u }
            Text { x: 106 * u; y: 88 * u; width: parent.width - 330 * u; height: 60 * u; wrapMode: Text.WordWrap
                   maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: appRow.unsupported ? (store.st && store.st.ihu ? "Your IHU is not supported for this application"
                                                                      : "Your IHU's version could not be read, so this cannot be installed")
                         : app.state === "foreign" ? "Already on the unit, not installed by the Store. The Store leaves it alone."
                         : app.state === "self" ? "This is the Store itself."
                         : appRow.conflict ? "Conflicts with " + app.conflict + ", which is installed: both have the same ID."
                         : app.summary
                   color: appRow.unsupported ? M.text3 : M.text2; font.pixelSize: 22 * u }
            Chip {                                // where it comes from: only where there is something to choose
                u: store.u
                visible: appRow.several
                x: 106 * u; y: 150 * u; most: appRow.width - 330 * u
                text: modelData.from >= 0 ? "From " + store.repoText(store.repos[modelData.from]) : modelData.same.length + " repositories"
                label: "Repositories of " + app.name
                active: store.free && !appRow.queued
                onClicked: appsTab.sourcesAsked(modelData)
            }
            StoreButton {
                property bool canInstall: !appRow.unsupported && (app.state === "available" || app.state === "update" || appRow.conflict)
                u: store.u
                anchors.right: parent.right; anchors.rightMargin: 18 * u; anchors.verticalCenter: parent.verticalCenter
                width: 190 * u; height: 72 * u; textSize: 24
                kind: app.state === "update" ? "good" : "filled"
                label: appRow.queued ? (appRow.queued.state === "waiting" ? "Waiting" : appRow.queued.update ? "Updating" : "Installing")
                       : app.state === "installed" ? "Installed" : appRow.unsupported ? "Not supported"
                       : app.state === "available" || appRow.conflict ? "Install" : app.state === "update" ? "Update" : "Not available"
                active: canInstall && !appRow.queued && (appRow.conflict ? !store.busy : store.free)
                onClicked: if (store.hasToChoose(modelData)) appsTab.sourcesAsked(modelData); else store.install(app)
            }
        }
        Text {
            visible: store.online && appsTab.shown.length === 0 && (store.offers.length > 0 || store.jobText() === "")
            x: tabList.rowX + 4 * u; width: tabList.width - 8 * u; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 26 * u; textFormat: Text.PlainText
            text: store.offers.length > 0 ? "Nothing matches \"" + appsTab.query + "\". Discover, on the Repositories tab, may have a repository with it."
                  : store.repos.length === 0 ? "No repositories yet. On the Repositories tab, Discover shows public ones, and Add repository takes a GitHub name (user/repo) or a web address."
                  : store.allOff() ? "Every repository is switched off. Switch one on, on the Repositories tab."
                                          : "No apps listed. Refresh on the Repositories tab; the unit needs an internet connection."
        }
    }
}
