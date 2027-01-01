// SPAppstore - apps under Manage, including those a previous Homebrew left behind (AppsTab.qml).
import QtQuick 2.0
import "Search.js" as Search

SwipeList {
    id: tabList
    signal versionsAsked(var item)
    signal sourcesAsked(var offer)
    property string query: ""
    // A previous Homebrew may have left the app behind. Only show what the service
    // recognises. Keep these out of the installed list until the user agrees.
    property var unrecorded: store.offers.filter(function (o) { return o.app.state === "lost" && !store.installedItem(o.app.id) }).map(function (o) {
        var a = o.app
        return { "id": a.id, "name": a.name, "version": a.installedVersion, "icon": a.icon, "repo": "", "offer": o }
    })
    function pick(text) { return fits(text, store.installed.concat(unrecorded)) }
    function fits(text, list) { return list.filter(function (a) { return Search.fits(text.trim(), a.name + " " + a.version + " " + (a.repoLabel ? a.repoLabel : a.repo), a.id) }) }
    rows: fits(query, store.landing.stock.concat(unrecorded))
    keyOf: function (item) { return item.id }
    // The room between the cards belongs to them here: when one goes, its place can close altogether
    spacing: 0
    delegate: Item {
        id: slot
        property var one: tabList.now(index, modelData)
        property real high: 2 * Math.round(86 * u)
        property real gone: store.landing.gone(slot.one.id)     // it has just been removed: how long ago, or -1
        x: tabList.rowX; width: tabList.width; height: (high + Math.round(12 * u)) * (1 - store.landing.shut(gone))
        onHeightChanged: if (gone >= 0) tabList.follow()
        Rectangle {
            id: row
            property bool auto: store.st && parseInt(store.st.autostart) === parseInt(slot.one.id)      // it is the one that starts with the car
            property bool leaves: store.removing !== "" && parseInt(store.removing) === parseInt(slot.one.id)       // it is being removed
            width: slot.width; height: slot.high; radius: 24 * u; color: paint.card; clip: true; opacity: 1 - store.landing.part(slot.gone, 780, 160)
            Rectangle { visible: slot.gone >= 0; anchors.fill: parent; radius: parent.radius; color: paint.red; opacity: 0.22 * Math.sin(Math.PI * store.landing.part(slot.gone, 420, 560)) }
            Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.primary; opacity: touch.pressed ? 0.08 : 0
                        Behavior on opacity { NumberAnimation { duration: 140 } } }
            MouseArea { id: touch; enabled: slot.gone < 0; property string label: "Details of " + slot.one.name; anchors.fill: parent; onClicked: store.openPageFrom(slot.one.id, slot.one.name, row, face) }
            scale: touch.pressed ? 0.985 : 1      // it gives way a little under the finger
            Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutQuad } }
            LetterIcon { id: face; u: store.u; opacity: store.flying === "" + slot.one.id ? 0 : 1 - store.landing.part(slot.gone, 430, 70); size: 88
                         property real way: store.landing.toss(slot.gone)
                         property real rest: Math.round((row.height - height) / 2)
                         x: 20 * u + (bin.x + bin.width / 2 - width / 2 - 20 * u) * way; y: rest - 46 * u * Math.sin(Math.PI * way); z: slot.gone >= 0 ? 1 : 0
                         scale: 1 - 0.72 * way; rotation: 50 * way
                         picture: store.pictureOf(slot.one); name: slot.one.name; appId: slot.one.id }
            property bool lost: !!slot.one.offer
            property var offer: lost ? slot.one.offer : store.updateOf(slot.one)
            property bool unsupported: lost && slot.one.offer.app.supported === false
            property var queued: offer ? store.queuedAs(offer.app) : null
            Column {
                x: 128 * u; anchors.verticalCenter: parent.verticalCenter; spacing: 6 * u
                width: parent.width - x - signs.width - 34 * u
                Item {
                    width: parent.width; height: title.height
                    Text { id: title; width: Math.min(implicitWidth, parent.width - 42 * u - versionChip.width); elide: Text.ElideRight
                           textFormat: Text.PlainText; text: slot.one.name; color: paint.text; font.pixelSize: 29 * u; font.bold: true }
                    VersionChip { id: versionChip; u: store.u; x: title.x + title.width + 12 * u; anchors.verticalCenter: title.verticalCenter; version: slot.one.version }
                    Image { objectName: "goSign"; anchors.left: versionChip.right; anchors.leftMargin: 6 * u; anchors.verticalCenter: title.verticalCenter; width: Math.round(24 * u); height: width; smooth: true; source: "icon-go.png" }
                }
                Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText
                       text: row.unsupported ? tr("Your IHU is not supported for this application") : row.lost ? tr("Install to manage this app again.")
                             : slot.one.repoLabel ? slot.one.repoLabel : slot.one.repo; color: paint.text2; font.pixelSize: 21 * u }
                StoreButton {                         // not offered any more: only there to switch it off where it is on
                    u: store.u
                    visible: row.auto
                    width: 220 * u; height: 56 * u; textSize: 22; kind: "tonal"
                    label: "Starts with car"
                    active: store.online
                    onClicked: store.act("/api/autostart?id=0")
                }
                Text { visible: !row.auto; width: parent.width; elide: Text.ElideRight; text: slot.one.id; color: paint.text3; font.pixelSize: 20 * u }
            }
            MouseArea { objectName: "guard"; anchors.right: parent.right; width: signs.width + 54 * u; height: parent.height }       // beside the buttons nothing opens the card
            Row {
                id: signs
                property real each: 2 * Math.round(38 * u)
                anchors.right: parent.right; anchors.rightMargin: Math.round(20 * u); anchors.verticalCenter: parent.verticalCenter; spacing: 12 * u
                enabled: slot.gone < 0; opacity: 1 - store.landing.part(slot.gone, 0, 140)
                StoreButton {
                    u: store.u
                    visible: row.offer !== null && !row.queued
                    width: signs.each; height: width; kind: row.lost ? "info" : "good"
                    label: row.unsupported ? "Not supported" : row.lost ? "Install" : "Update"
                    icon: row.lost ? "icon-install.png" : "icon-update.png"
                    iconOff: row.unsupported ? "icon-blocked.png" : row.lost ? "icon-install-off.png" : "icon-update-off.png"
                    active: row.lost ? store.online && !store.busy && !row.unsupported : store.free
                    onClicked: if (store.hasToChoose(row.offer)) tabList.sourcesAsked(row.offer); else store.install(row.offer.app)
                }
                StoreButton {
                    u: store.u
                    visible: store.mayCancel(row.queued)
                    width: signs.each; height: width; kind: "tonal"
                    label: "Cancel"; icon: "icon-clear.png"
                    onClicked: store.cancel(row.queued)
                }
                ProgressRing { u: store.u; visible: !!row.queued; width: signs.each; height: width
                               waiting: !!row.queued && row.queued.state === "waiting"; part: store.dropped(row.queued) ? 0 : !!row.queued && !waiting ? store.loaded : -1
                               label: !row.queued ? "" : waiting ? "Waiting" : "Updating" }
                StoreButton {                         // only where there is something to choose
                    u: store.u
                    visible: !row.lost && store.versionsOf(slot.one) !== null
                    width: signs.each; height: width; kind: "tonal"
                    label: "Versions"; icon: "icon-versions.png"
                    active: !store.busy
                    onClicked: tabList.versionsAsked(slot.one)
                }
                RemoveButton {
                    u: store.u; store: tabList.store; inUse: slot.one.inUse === true
                    visible: !row.lost && !row.leaves
                    width: signs.each; height: width
                    onClicked: store.uninstall(slot.one)
                }
                ProgressRing { u: store.u; visible: row.leaves; width: signs.each; height: width; label: "Uninstalling"; picture: "icon-remove.png" }
            }
            Bin { id: bin; visible: slot.gone >= 0; clock: store.landing; t: slot.gone; z: 2; width: signs.each; height: width; x: row.width - Math.round(20 * u) - width; anchors.verticalCenter: parent.verticalCenter }
        }
    }
    Text {
        parent: tabList.contentItem               // where the rows would be
        visible: store.online && tabList.count === 0
        x: tabList.rowX; width: tabList.width; wrapMode: Text.WordWrap; color: paint.text2; font.pixelSize: 26 * u
        text: tr(store.installed.length > 0 || tabList.unrecorded.length > 0 ? "Nothing installed matches \"" + tabList.query + "\"." : "Nothing installed by the Store yet. Apps that came with the unit are not listed here and are never changed.")
    }
}
