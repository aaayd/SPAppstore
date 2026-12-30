// SPAppstore - the page of one app: who made it, the button to install it, what is new, and what its author wrote.
//
// Every app has one, also without a page from its author. The author's words and pictures are read by the service
// (core/store/page.c) when the page is opened, and made into blocks here (Markdown.js). Questions, and the choice of a
// version or a repository, come over the page, and it is still there after them.
import QtQuick 2.0
import "Material.js" as M
import "Markdown.js" as Markdown
import "Phases.js" as Phases

Rectangle {
    id: page
    objectName: "appPage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    signal sourcesAsked(var offer)
    signal versionsAsked(var item)
    signal pictureAsked(var all, string url)

    property string appId: ""
    property string name: ""
    property var offer: null                      // as Store.qml puts it together; or null: no repository has it
    property var item: null                       // as it is installed, or null
    property var app: offer ? offer.app : null
    property bool update: !!app && app.state === "update"
    property bool unsupported: !!app && app.supported === false && app.state !== "self"
    property var queued: app ? store.queuedAs(app) : null
    property bool leaves: !!item && store.removing !== "" && parseInt(store.removing) === parseInt(item.id)
    property real since: store.landing.since(appId)        // it has just been installed: how long ago, or -1
    property real gone: item !== null ? -1 : store.landing.gone(appId)       // the same for one that has just been removed
    property bool drops: gone >= 0 && gone < 850
    property bool here: item !== null || gone >= 0 && gone < 300
    property real badge: gone >= 0 ? 1 - store.landing.part(gone, 0, 280) : since < 0 ? 1 : store.landing.land(since)
    property bool cheers: since >= 0 && since < 1430 && !queued
    property string before: ""                    // what the page below said already: no news here, until it is said again
    property string heard: store.notice
    onHeardChanged: before = ""

    // ---- what the author wrote
    property int opening: 0                       // answers to an opening before this one are not used
    property bool reading: false
    property bool asked: false                    // the service knows which one to read
    property bool lingers: false                  // it takes long enough to say so: what is kept is there at once
    property bool empty: reading && !later && words.length === 0 && log.length === 0        // its text is still to come
    property bool loads: lingers && empty
    Timer { interval: 150; running: page.reading && page.grown === 1; onTriggered: page.lingers = true }
    property int have: 0                          // which of its texts the service has sent already
    property string trouble: ""
    property bool later: false                    // it waits for an installation
    property var words: []
    property var log: []                          // the changelog: [{ version, title, blocks }]
    property var pictures: ({})
    property string picturesKey: ""
    property bool allChanges: false
    property var news: allChanges ? log : Markdown.news(log, app ? app.version : "")

    // ---- how it comes and goes: it grows out of the card that was tapped, and its picture goes along. Opened by something
    // else it comes up from a little below. All of that follows one number
    property real grown: 0                        // 0: the card, 1: the page
    property bool closing: false
    property var origin: null                     // where the card is, and the picture on it
    property bool scrolled: flick.contentY > icon.height * 0.7
    property bool flies: !!origin && grown < 1
    NumberAnimation { id: grow; target: page; property: "grown" }
    function between(a, b) { return a + (b - a) * grown }
    onGrownChanged: {
        if (closing && grown === 0) { closing = false; visible = false; words = []; log = [] }
        else if (!closing && grown === 1 && asked) look()          // what is read is made into a page only now: that would hold up the picture
    }

    visible: false
    opacity: store.compact ? 0 : 1                // the small tile shows its summary, and the page is back after it
    color: "transparent"

    function open(id, called, card, face) {
        grow.stop(); closing = false; asked = false; lingers = false
        origin = null
        if (card && face) {
            var c = card.mapToItem(page, 0, 0), f = face.mapToItem(page, 0, 0)
            origin = { "x": c.x, "y": c.y, "w": card.width, "h": card.height, "fx": f.x, "fy": f.y, "size": face.size }
        }
        grown = 0
        appId = id; name = called
        offer = null; item = null
        words = []; log = []; pictures = {}; picturesKey = ""; allChanges = false; have = 0; trouble = ""; later = false
        before = store.notice
        renew()
        flick.contentY = 0
        visible = true
        grow.to = 1; grow.duration = 280; grow.easing.type = Easing.OutCubic; grow.start()
        read()
    }
    function close() {
        if (!visible || closing) return
        closing = true; reading = false; opening++
        grow.stop(); grow.to = 0; grow.duration = 200; grow.easing.type = Easing.InOutQuad
        if (grown === 0) grown = 0.01             // else nothing would change, and it would stay
        grow.start()
    }

    // The lists change while it is open: it follows its app. One that is not listed for a moment stays as it was
    property var offers: store.offers
    property var installed: store.installed
    onOffersChanged: if (visible) renew()
    onInstalledChanged: if (visible) renew()
    function renew() {
        for (var i = 0; store.offers && i < store.offers.length; i++) {
            var o = store.offers[i]
            if (o.app.id === appId && o.app.name.toLowerCase() === name.toLowerCase()) offer = o
        }
        if (!offer) {                             // installed under another name than it is listed with now
            var was = store.installedItem(appId), now = was ? store.listedAs(was) : null
            for (i = 0; now && i < store.offers.length; i++) if (store.offers[i].app === now) offer = store.offers[i]
        }
        item = app && (app.state === "conflict" || app.state === "foreign" || app.state === "lost") ? null : store.installedItem(appId)
    }

    function read() {
        var mine = ++opening
        reading = false
        if (!app || app.page !== true) return     // nothing there, or an older service
        reading = true
        store.request("POST", "/api/page/open?repo=" + app.repo + "&id=" + app.id, function (r) {
            if (mine !== page.opening) return
            if (r && r.ok) { page.asked = true; if (page.grown === 1) page.look(); return }
            page.reading = false; page.trouble = r ? r.error : "The Store service did not answer."
        })
    }
    Timer { interval: 350; repeat: true; running: page.visible && page.reading && page.asked && page.grown === 1; onTriggered: page.look() }
    function look() {
        var mine = opening
        store.request("GET", "/api/page?have=" + have, function (r) { if (mine === page.opening && r && r.pictures) page.take(r) })
    }
    function take(r) {
        if (!app || r.repo !== app.repo || parseInt(r.id) !== parseInt(app.id)) return
        var k = JSON.stringify(r.pictures)
        if (k !== picturesKey) {                  // before the texts: they look for them
            var all = {}
            for (var i = 0; i < r.pictures.length; i++) all[r.pictures[i].ref] = r.pictures[i]
            picturesKey = k; pictures = all
        }
        if (r.page !== undefined) {
            have = r.rev
            var b = Markdown.read(r.page), c = Markdown.read(r.changes), v = Markdown.versions(c)
            if (b.length > 0 && b[0].kind === "head" && b[0].raw.toLowerCase() === name.toLowerCase()) b.shift()       // the name is above it already
            words = b
            log = v.length > 0 || c.length === 0 ? v : [{ "version": "", "title": "", "blocks": c }]
        }
        trouble = r.error; later = r.waits
        if (!r.loading) reading = false
    }

    MouseArea { anchors.fill: parent }            // nothing gets through to what is below
    Rectangle {
        id: sheet
        x: page.origin ? page.between(page.origin.x, 0) : 0; y: page.origin ? page.between(page.origin.y, 0) : page.between(70 * u, 0)
        width: page.origin ? page.between(page.origin.w, page.width) : page.width; height: page.origin ? page.between(page.origin.h, page.height) : page.height
        radius: page.grown < 1 ? page.between(24 * u, 0) : 0; color: M.surface
        opacity: Math.min(1, page.grown * (page.origin ? 5 : 1.6))
        Rectangle { anchors.fill: parent; radius: parent.radius; color: M.card; visible: page.flies; opacity: 1 - page.grown }
    }
    Item {                                        // seen through the sheet, and in its place from the start: nothing is laid out anew on the way
        anchors.fill: sheet; clip: page.grown < 1
        Item {
            x: -sheet.x; y: -sheet.y + page.between(26 * u, 0); width: page.width; height: page.height
            enabled: !page.closing; opacity: Math.max(0, page.grown * 1.7 - 0.7)
            Item {
                id: top
                width: parent.width; height: (store.widget ? 76 : 96) * u
                StoreButton {
                    u: page.u
                    x: 12 * u; anchors.verticalCenter: parent.verticalCenter; width: 72 * u; height: 72 * u; kind: "icon"
                    icon: "icon-back.png"; label: "Close"
                    onClicked: page.close()
                }
                Item {                                    // the picture and the name, once those below are out of sight
                    objectName: "pageTitle"
                    x: 100 * u; width: parent.width - x - 20 * u - (acts.width + 14 * u) * acts.way; height: parent.height
                    opacity: page.scrolled ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 140 } }
                    LetterIcon { id: small; u: page.u; here: page.here; landed: page.badge; under: M.surface; opacity: page.flies ? 0 : 1; size: store.widget ? 48 : 56; anchors.verticalCenter: parent.verticalCenter; picture: icon.picture; name: page.name; appId: page.appId }
                    Text { anchors.left: small.right; anchors.leftMargin: 16 * u; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; textFormat: Text.PlainText
                           text: page.name; color: M.text; font.pixelSize: 32 * u }
                }
                Row {                                     // and the buttons, as signs, once those are out of sight
                    id: acts
                    objectName: "pageActions"
                    property bool wanted: flick.contentY > buttons.y + buttons.height * 0.6
                    property real way: wanted ? 1 : 0
                    property real each: 2 * Math.round(32 * u)
                    Behavior on way { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
                    visible: way > 0; opacity: way; spacing: 10 * u
                    x: parent.width - 20 * u - width + 36 * u * (1 - way); anchors.verticalCenter: parent.verticalCenter
                    StoreButton {
                        u: page.u
                        visible: !page.queued && !page.cheers && !page.drops && buttons.can
                        width: acts.each; height: width; scale: 0.6 + 0.4 * acts.way; kind: page.update ? "good" : "info"
                        label: page.update ? "Update" : "Install"; icon: page.update ? "icon-update.png" : "icon-install.png"; iconOff: page.update ? "icon-update-off.png" : "icon-install-off.png"
                        active: mainButton.active
                        onClicked: mainButton.clicked()
                    }
                    Bin { visible: page.drops; clock: store.landing; t: page.gone; width: acts.each; height: width }
                    Rectangle {
                        visible: page.cheers
                        width: acts.each; height: width; radius: width / 2; color: M.good; scale: 0.55 + 0.45 * store.landing.pop(page.since)
                        Image { anchors.centerIn: parent; width: Math.round(40 * u); height: width; smooth: true; source: "icon-here.png" }
                    }
                    StoreButton {
                        u: page.u
                        visible: store.mayCancel(page.queued)
                        width: acts.each; height: width; scale: 0.6 + 0.4 * acts.way; kind: "tonal"; label: "Cancel"; icon: "icon-clear.png"
                        onClicked: store.cancel(page.queued)
                    }
                    ProgressRing { u: page.u; visible: !!page.queued; width: acts.each; height: width; waiting: ring.waiting; part: ring.part; label: "On its way" }
                    StoreButton {
                        u: page.u
                        visible: !!page.item && store.versionsOf(page.item) !== null
                        width: acts.each; height: width; scale: 0.6 + 0.4 * acts.way; kind: "tonal"; label: "Versions"; icon: "icon-versions.png"
                        active: versionsButton.active
                        onClicked: versionsButton.clicked()
                    }
                    RemoveButton {
                        u: page.u; store: page.store; inUse: removeButton.inUse
                        visible: !!page.item && !page.leaves
                        width: acts.each; height: width; scale: 0.6 + 0.4 * acts.way
                        active: removeButton.active
                        onClicked: removeButton.clicked()
                    }
                    ProgressRing { u: page.u; visible: page.leaves; width: acts.each; height: width; label: "Uninstalling"; picture: "icon-remove.png" }
                }
            }
            Rectangle {                                   // what went wrong says so here: the page below is out of sight
                id: said
                property string text: store.notice !== "" && store.notice !== page.before ? store.notice : store.outcome && store.outcome.failed ? store.outcome.title + ". " + store.outcome.detail : ""
                visible: text !== ""
                anchors.top: top.bottom
                x: 20 * u; width: parent.width - 40 * u; height: visible ? saidText.height + 28 * u : 0; radius: 20 * u; color: M.infoCard
                Text { id: saidText; x: 24 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48 * u; wrapMode: Text.Wrap; textFormat: Text.PlainText
                       text: tr(said.text); color: M.onInfoCard; font.pixelSize: 22 * u }
            }
            Rectangle {                                   // how far down
                visible: flick.contentHeight > flick.height + 1
                anchors.right: parent.right; anchors.rightMargin: 6 * u; width: 6 * u; radius: 3 * u; color: M.line
                height: Math.max(40 * u, flick.height * flick.height / Math.max(1, flick.contentHeight))
                y: flick.y + (flick.height - height) * Math.max(0, Math.min(1, flick.contentY / Math.max(1, flick.contentHeight - flick.height)))
            }
            Flickable {
                id: flick
                objectName: "appPageList"
                anchors.top: said.bottom; anchors.topMargin: said.visible ? 14 * u : 0; anchors.bottom: parent.bottom
                x: 28 * u; width: parent.width - 56 * u; clip: true
                contentWidth: width; contentHeight: body.height + 36 * u; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
                Column {
                    id: body
                    width: parent.width; spacing: (store.widget ? 18 : 26) * u

                    Item {                                // the picture, the name, who made it
                        width: parent.width; height: Math.max(icon.height, about.height)
                        LetterIcon { id: icon; u: page.u; here: page.here; landed: page.badge; under: M.surface; opacity: page.flies ? 0 : 1; size: store.widget ? 96 : 132; picture: page.app ? store.pictureOf(page.app) : page.item ? store.pictureOf(page.item) : ""; name: page.name; appId: page.appId }
                        Column {
                            id: about
                            anchors.verticalCenter: icon.verticalCenter; x: icon.width + 24 * u; width: parent.width - x; spacing: 6 * u
                            Text { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText
                                   text: page.name; color: M.text; font.pixelSize: (store.widget ? 32 : 38) * u; font.bold: true }
                            Text { visible: text !== ""; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: page.app ? page.app.author : ""; color: M.primary; font.pixelSize: 24 * u }
                            Row {
                                spacing: 12 * u
                                VersionChip { id: chip; u: page.u; version: page.item ? page.item.version : page.app ? page.app.version : "" }
                                Text { visible: page.update && !!page.item; anchors.verticalCenter: chip.verticalCenter; text: "\u2192"; color: M.text2; font.pixelSize: 22 * u }
                                VersionChip { visible: page.update && !!page.item; u: page.u; version: page.app ? page.app.version : ""; newer: true }
                                Text { visible: !!page.app; anchors.verticalCenter: chip.verticalCenter; textFormat: Text.PlainText; text: page.app ? store.sizeText(page.app.size) : ""; color: M.text2; font.pixelSize: 21 * u }
                            }
                        }
                    }

                    Row {                                 // what can be done with it
                        id: buttons
                        // nothing to install: Uninstall and Versions get the room, and say so in words
                        property bool words: !page.cheers && !!page.item && !!page.app && page.app.state === "installed" && !page.queued || !!page.item && !page.app
                        property real half: (width - spacing) / 2
                        property bool can: !!page.app && !page.unsupported && (page.app.state === "available" || page.app.state === "update" || page.app.state === "conflict" || page.app.state === "lost")
                        property real rest: (versionsButton.visible ? 84 * u : 0) + (removeButton.visible || leaving.visible ? 84 * u : 0) + 2 * u
                        width: parent.width; height: 72 * u; spacing: 12 * u
                        StoreButton {
                            id: mainButton
                            u: page.u
                            visible: !page.queued && !buttons.words && !page.cheers && !page.drops
                            width: buttons.width - buttons.rest; height: 72 * u; textSize: 28
                            kind: page.update ? "good" : "filled"
                            label: !page.app ? "Not in any repository" : page.app.state === "installed" ? "Installed" : page.app.state === "self" ? "This is Homebrew itself" : page.app.state === "foreign" ? "On the unit already"
                                   : page.unsupported ? "Not for this IHU" : page.update ? "Update" : "Install"
                            active: buttons.can && (page.app.state === "conflict" || page.app.state === "lost" ? !store.busy : store.free)
                            onClicked: if (store.hasToChoose(page.offer)) page.sourcesAsked(page.offer); else store.install(page.app)
                        }
                        Bin { visible: page.drops; clock: store.landing; t: page.gone; width: buttons.width - buttons.rest; height: 72 * u }
                        Rectangle {                       // and when it has just come
                            visible: page.cheers
                            width: buttons.width - buttons.rest; height: 72 * u; radius: height / 2; color: M.good; scale: Math.min(1, 0.9 + 0.1 * store.landing.pop(page.since))
                            Image { anchors.centerIn: parent; width: Math.round(46 * u); height: width; smooth: true; source: "icon-here.png"; scale: store.landing.pop(page.since) }
                        }
                        Rectangle {                       // in its place while it is on its way
                            visible: !!page.queued
                            width: buttons.width - buttons.rest; height: 72 * u; radius: height / 2; color: M.card
                            ProgressRing { id: ring; u: page.u; x: 4 * u; anchors.verticalCenter: parent.verticalCenter; width: 64 * u; height: width
                                           waiting: !!page.queued && page.queued.state === "waiting"; part: store.dropped(page.queued) ? 0 : !!page.queued && !waiting ? store.loaded : -1; label: "On its way" }
                            StoreButton {
                                id: stopButton
                                u: page.u
                                visible: store.mayCancel(page.queued)
                                anchors.right: parent.right; anchors.rightMargin: 4 * u; anchors.verticalCenter: parent.verticalCenter; width: 64 * u; height: width; kind: "tonal"
                                label: "Cancel"; icon: "icon-clear.png"
                                onClicked: store.cancel(page.queued)
                            }
                            Text { anchors.left: ring.right; anchors.leftMargin: 18 * u; anchors.right: parent.right; anchors.rightMargin: (stopButton.visible ? 80 : 20) * u; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                                   text: !page.queued ? "" : tr(ring.waiting ? "Waiting for its turn" : Phases.text(store.st.job.phase, store.st.job.done, store.st.job.total)); color: M.text; font.pixelSize: 24 * u }
                        }
                        StoreButton {
                            id: versionsButton
                            u: page.u
                            visible: !!page.item && store.versionsOf(page.item) !== null
                            width: buttons.words ? buttons.half : 72 * u; height: 72 * u; kind: "tonal"; label: "Versions"; icon: buttons.words ? "" : "icon-versions.png"
                            active: !store.busy
                            onClicked: page.versionsAsked(page.item)
                        }
                        RemoveButton {
                            id: removeButton
                            u: page.u; store: page.store; inUse: !!page.item && page.item.inUse === true
                            visible: !!page.item && !page.leaves
                            width: buttons.words ? buttons.half : 72 * u; height: 72 * u; icon: buttons.words ? "" : "icon-remove.png"
                            onClicked: store.uninstall(page.item)
                        }
                        ProgressRing { id: leaving; u: page.u; visible: page.leaves; width: 72 * u; height: 72 * u; label: "Uninstalling"; picture: "icon-remove.png" }
                    }
                    Text {                                // why it cannot be installed, or what stands in its way
                        visible: text !== ""
                        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: M.onWarnCard; font.pixelSize: 23 * u
                        text: tr(!page.app ? "" : page.app.state === "conflict" ? "Conflicts with " + page.app.conflict + ", which is installed: both have the same ID."
                              : page.app.state === "lost" && !page.unsupported ? "Already on the unit, but Homebrew has no record of it. Install it again to get updates."
                              : page.app.state === "foreign" ? "It was not installed by the Store, which leaves it alone."
                              : page.unsupported ? (page.app.ihu ? "It is made for IHU " + page.app.ihu + "." : "Your IHU's version could not be read.") : "")
                    }

                    Changes { owner: page; list: flick; visible: page.update && page.news.length > 0 }                // before an update that is what one wants to know
                    Text {
                        visible: page.words.length === 0 && text !== ""
                        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: page.app ? page.app.summary : ""; color: M.text2; font.pixelSize: 25 * u; lineHeight: 1.12
                    }
                    Text {
                        visible: text !== ""
                        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: M.text3; font.pixelSize: 22 * u
                        text: tr(page.reading && page.words.length === 0 && page.log.length === 0 ? (page.later ? "The author's page is read after the installation." : "")
                              : !page.reading && page.trouble !== "" && page.words.length === 0 ? "The author's page could not be read: " + page.trouble : "")
                    }
                    Skeleton { u: page.u; width: parent.width; shotHeight: store.widget ? 150 * u : 260 * u; visible: page.loads }
                    Markdown {
                        id: authors
                        opacity: visible ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: 260 } }
                        objectName: "authorsPage"
                        visible: page.words.length > 0
                        width: parent.width; u: page.u; api: store.api
                        blocks: page.words; pictures: page.pictures
                        viewTop: flick.contentY - y; viewHeight: flick.height; shotHeight: store.widget ? 250 * u : 440 * u
                        onPictureAsked: page.pictureAsked(all, url)
                    }
                    Changes { owner: page; list: flick; visible: !page.update && page.news.length > 0 }
                    AppDetails { u: page.u; width: parent.width; visible: !page.empty; facts: page.visible && (page.app || page.item) ? store.factsOf(page.app, page.item, false) : [] }
                }
            }
        }
    }
    LetterIcon {                                  // the picture on its way from the card to its place here, or to the one in the bar
        objectName: "flyingIcon"
        here: page.here; landed: page.badge; under: M.card
        property real toX: page.scrolled ? 100 * u : flick.x
        property real toY: page.scrolled ? (top.height - small.height) / 2 : flick.y - flick.contentY
        visible: page.flies
        u: page.u; size: page.origin ? page.between(page.origin.size, page.scrolled ? small.size : icon.size) : 88
        x: page.origin ? page.between(page.origin.fx, toX) : 0; y: page.origin ? page.between(page.origin.fy, toY) : 0
        picture: icon.picture; name: page.name; appId: page.appId
    }
}
