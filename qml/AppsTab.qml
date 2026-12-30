// SPAppstore - the section Apps: the apps the repositories offer, each once (Store.qml puts those together that several of them have),
// or with the filter Manage those that are on the unit, to uninstall them or change their version (InstalledTab.qml). Store.qml's tab says which: "apps" or "installed".
import QtQuick 2.0
import "Material.js" as M
import "Search.js" as Search

Item {
    id: appsTab
    signal searchAsked()
    signal sourcesAsked(var offer)
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    signal versionsAsked(var item)
    property bool installedOnly: store.side === "installed"
    property bool tiles: store.view !== "list"
    property var list: installedOnly ? installedList : tiles ? grid : tabList
    property real slip: list.slip
    // the installed ones whose options are out, by ID: as many as one likes, and they stay so when the list is made anew
    property var opened: ({})
    function unfold(id, on) { var all = {}; for (var k in opened) all[k] = opened[k]; if (on) all[id] = true; else delete all[id]; opened = all }
    property real above: 0                        // what lies over the list, and over its end (Store.qml)
    property real tail: 0
    property alias lead: tabList.lead
    property alias searching: field.there
    property string query: ""
    property bool supportedOnly: true             // the filter beside the search: on each time the screen starts
    property var shown: pick(query, store.offers, supportedOnly)
    property int hiddenApps: pick(query, store.offers, false).length - shown.length     // how many the filter leaves out

    // The filter leaves out what cannot be installed on this unit. What is installed already always stays.
    function usable(app) { return app.supported !== false || app.state === "self" || app.state === "installed" || app.state === "update" || app.state === "lost" }
    // Updates come first, then what can be installed, then what this unit cannot use, and what is installed last.
    // In each of these they stay in the order of the repositories.
    function group(app) {
        var kept = store.held["" + parseInt(app.id)]
        if (kept !== undefined && app.state !== "conflict") return kept
        if (app.state === "installed" || app.state === "self" || app.state === "foreign") return 3
        if (app.supported === false) return app.state === "update" ? 3 : 2
        return app.state === "update" ? 0 : 1
    }
    function pick(text, offers, supported) {
        var groups = [[], [], [], []]
        for (var i = 0; i < offers.length; i++) {
            var o = offers[i], where = ""
            if (supported && !usable(o.app)) continue
            for (var k = 0; k < o.same.length; k++) {           // of every repository that has it; repoText has its owner in it
                var a = o.same[k], r = store.repos[a.repo]
                where += " " + a.name + " " + a.author + " " + a.version + " " + a.summary + " " + store.repoText(r) + (r ? " " + r.name : "")
            }
            if (Search.fits(text.trim(), where, o.app.id)) groups[group(o.app)].push(o)
        }
        return groups[0].concat(groups[1], groups[2], groups[3])
    }
    function search(text) { store.release(); query = text.trim(); tabList.toTop(); grid.toTop(); installedList.toTop() }
    function leftText() {
        return store.count(hiddenApps, "app") + (hiddenApps === 1 ? " is" : " are") + " hidden: " + (store.st && store.st.ihu ? "not supported on this IHU." : "your IHU's version could not be read.")
               + " Tap Supported to show " + (hiddenApps === 1 ? "it." : "them.")
    }
    function filter(on) { store.release(); supportedOnly = on; tabList.toTop(); grid.toTop() }
    function keyOf(offer) { return group(offer.app) + " " + offer.app.id + " " + offer.app.name.toLowerCase() }
    function change(view) {                       // cards or tiles: from the top, and they come in
        store.release()
        store.setView(view)
        list.toTop(); store.foldTo(0)
        if (tiles) grid.enter(); else fadeIn()
    }
    function fadeIn() { tabList.opacity = 1; installedList.opacity = 1; grid.opacity = 1; turns.restart() }
    property bool moves: list.moving
    onMovesChanged: if (moves) views.open = false
    function countText(text) {
        if (installedOnly && text.trim() !== "") { var here = installedList.pick(text).length; return here === 0 ? "Nothing matches so far." : here === 1 ? "1 app matches." : here + " apps match." }
        if (text.trim() === "") return "Type part of an app's name, its author, its package ID, or the name or owner of its repository."
        var n = pick(text, store.offers, supportedOnly).length, more = pick(text, store.offers, false).length - n
        return (n === 0 ? "Nothing matches so far." : n === 1 ? "1 app matches." : n + " apps match.")
               + (more > 0 ? " " + store.count(more, "app") + " not supported on this IHU " + (more === 1 ? "is" : "are") + " hidden." : "")
    }

    SwipeList {
        id: tabList; store: appsTab.store; visible: !appsTab.installedOnly && !appsTab.tiles
        anchors.fill: parent; lead: appsTab.above + searchBar.height; tail: appsTab.tail
        rows: appsTab.tiles ? [] : appsTab.shown
        keyOf: appsTab.keyOf
        delegate: Rectangle {
            id: appRow
            property var one: tabList.now(index, modelData)
            property var app: appRow.one.app
            // made for other IHU versions than this one: listed, but greyed out and not installable
            property bool unsupported: app.supported === false && app.state !== "self"
            property bool conflict: app.state === "conflict"         // another app with the same ID is installed
            property bool lost: app.state === "lost"                 // it is on the unit, but there is no record of it
            property var queued: store.queuedAs(app)                 // its place among those being installed one after the other, or null
            property bool several: appRow.one.same.length > 1 && app.state !== "self" && app.state !== "foreign"
            property var item: app.state === "installed" ? store.installedItem(app.id) : null
            property real since: store.landing.since(app.id)         // it has just been installed: how long ago, or -1
            property real gone: app.state === "installed" ? -1 : store.landing.gone(app.id)      // it has just been removed: how long ago, or -1
            property bool older: item !== null && store.versionsOf(item) !== null
            property bool leaves: item !== null && store.removing !== "" && parseInt(store.removing) === parseInt(app.id)
            property bool stops: store.mayCancel(queued)             // a cross beside the ring: not wanted after all
            property real cross: stops ? 1 : 0
            Behavior on cross { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
            property bool open: item !== null && (appsTab.opened[app.id] === true || leaves)
            property real out: open ? 1 : 0       // how far its options are out
            property real unfolded: open ? (older ? 2 : 1) * (options.side + options.gap) : gone >= 0 && gone < 850 || stops ? options.side + options.gap : 0
            Behavior on out { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
            property real low: 2 * Math.round((several ? 109 : 86) * u)
            property string otherIhu: app.madeFor === false && app.ihu ? "For IHU " + app.ihu : ""      // said only where it is not this car's
            x: tabList.rowX; width: tabList.width; height: low; radius: 24 * u; color: unsupported ? M.cardOff : M.card; clip: true
            Rectangle { anchors.fill: parent; radius: parent.radius; color: M.primary; opacity: touch.pressed ? 0.08 : 0
                        Behavior on opacity { NumberAnimation { duration: 140 } } }
            scale: touch.pressed ? 0.985 : 1      // it gives way a little under the finger
            Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutQuad } }
            Rectangle { visible: appRow.gone >= 0; anchors.fill: parent; radius: parent.radius; color: M.red; opacity: 0.2 * Math.sin(Math.PI * store.landing.part(appRow.gone, 420, 620)) }
            Rectangle { visible: appRow.since >= 0; anchors.fill: parent; radius: parent.radius; color: M.good      // it lights up when it is installed
                        opacity: 0.16 * store.landing.part(appRow.since, 0, 160) * (1 - store.landing.part(appRow.since, 500, 900)) }
            MouseArea { id: touch; property string label: "Details of " + app.name; anchors.fill: parent; onClicked: store.openPageFrom(app.id, app.name, appRow, face) }
            LetterIcon { id: face; u: store.u; size: 88; opacity: store.flying === "" + app.id ? 0 : 1; x: 20 * u; y: Math.round((appRow.low - height) / 2)
                         picture: store.pictureOf(app); name: app.name; appId: app.id; dim: appRow.unsupported
                         here: app.state === "installed" || app.state === "update"; landed: appRow.since < 0 ? 1 : store.landing.land(appRow.since); under: appRow.color }
            Column {
                x: 128 * u; y: Math.round((appRow.low - height) / 2); width: parent.width - 244 * u - appRow.unfolded; spacing: 5 * u
                Item {                            // the name, and its version right behind it
                    width: parent.width; height: title.height
                    Text { id: title; width: Math.min(implicitWidth, parent.width - versionChip.width - 42 * u); elide: Text.ElideRight
                           textFormat: Text.PlainText; text: app.name; color: appRow.unsupported ? M.text3 : M.text; font.pixelSize: 29 * u; font.bold: true }
                    VersionChip { id: versionChip; u: store.u; x: title.width + 12 * u; anchors.verticalCenter: title.verticalCenter
                                  version: app.version; newer: app.state === "update" && !appRow.unsupported; dim: appRow.unsupported }
                    Image { objectName: "goSign"; anchors.left: versionChip.right; anchors.leftMargin: 6 * u; anchors.verticalCenter: title.verticalCenter      // there is a page behind the card
                            width: Math.round(24 * u); height: width; smooth: true; source: "icon-go.png" }
                }
                Item {                            // who made it; and for which IHU, if not for this one
                    visible: app.author !== "" || appRow.otherIhu !== ""
                    width: parent.width; height: facts.height
                    Text { id: author; visible: app.author !== ""; width: app.author !== "" ? Math.min(implicitWidth, parent.width - facts.width - 16 * u) : 0; elide: Text.ElideRight
                           textFormat: Text.PlainText; text: app.author; color: appRow.unsupported ? M.text3 : M.text; font.pixelSize: 22 * u }
                    Text { id: facts; x: app.author !== "" ? author.width + 16 * u : 0
                           text: tr(appRow.otherIhu); color: appRow.unsupported ? M.text3 : M.text2; font.pixelSize: 22 * u }
                }
                Text { id: about; width: parent.width; wrapMode: Text.WordWrap; visible: text !== ""
                       maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText
                       text: appRow.unsupported ? tr(store.st && store.st.ihu ? "Your IHU is not supported for this application"
                                                                          : "Your IHU's version could not be read, so this cannot be installed")
                             : app.state === "foreign" ? tr("Already on the unit, not installed by the Store. The Store leaves it alone.")
                             : appRow.lost ? tr("Already on the unit, but Homebrew has no record of it.")
                             : app.state === "self" ? tr("This is the Store itself.")
                             : appRow.conflict ? tr("Conflicts with " + app.conflict + ", which is installed: both have the same ID.")
                             : app.summary
                       color: appRow.unsupported ? M.text3 : M.text2; font.pixelSize: 21 * u }
                Item {                            // where it comes from: only where there is something to choose
                    visible: appRow.several
                    width: parent.width; height: from.height + 5 * u
                    Chip {
                        id: from
                        u: store.u
                        anchors.bottom: parent.bottom; most: parent.width
                        text: tr(appRow.one.from >= 0 ? "From " + store.repoText(store.repos[appRow.one.from]) : appRow.one.same.length + " repositories")
                        label: "Repositories of " + app.name
                        active: store.free && !appRow.queued
                        onClicked: appsTab.sourcesAsked(appRow.one)
                    }
                }
            }
            // around the buttons nothing opens the card: a finger that lands beside Install did not mean that
            MouseArea { objectName: "guard"; anchors.right: parent.right; width: options.side + 54 * u + appRow.unfolded; height: parent.height }
            StoreButton {
                reach: 22 * u
                property bool canInstall: !appRow.unsupported && (app.state === "available" || app.state === "update" || appRow.conflict || appRow.lost)
                u: store.u
                anchors.right: parent.right; anchors.rightMargin: Math.round(20 * u); y: appRow.signY
                // a sign instead of a word leaves the room to the name; the words are in the question that follows, or in the card
                property string sign: app.state === "self" || app.state === "installed" ? "done" : appRow.unsupported || app.state === "foreign" ? "blocked"
                                      : app.state === "update" ? "update" : "install"
                width: 2 * Math.round(38 * u); height: width
                icon: "icon-" + sign + ".png"; iconOff: "icon-" + sign + (sign === "install" || sign === "update" ? "-off.png" : ".png")
                kind: app.state === "update" ? "good" : "info"
                visible: !appRow.queued && appRow.item === null && (appRow.gone < 0 || appRow.gone >= 850); opacity: appRow.gone < 0 ? 1 : store.landing.part(appRow.gone, 900, 200)
                label: appRow.unsupported ? "Not supported"
                       : app.state === "available" || appRow.conflict || appRow.lost ? "Install" : app.state === "update" ? "Update" : "Not available"
                active: canInstall && (appRow.conflict || appRow.lost ? !store.busy : store.free)
                onClicked: if (store.hasToChoose(appRow.one)) appsTab.sourcesAsked(appRow.one); else store.install(app)
            }
            Item {                                // it is here already: the dots turn into a cross, and Versions and Uninstall come out from under them
                id: options
                property real side: 2 * Math.round(38 * u)
                property real gap: 12 * u
                visible: !appRow.queued && appRow.item !== null; opacity: appRow.since < 0 ? 1 : store.landing.part(appRow.since, 1050, 380)
                anchors.right: parent.right; anchors.rightMargin: Math.round(20 * u); y: appRow.signY; height: side; width: side + appRow.unfolded
                StoreButton {
                    property real way: Math.max(0, Math.min(1, appRow.out * 1.35 - (appRow.older ? 0.35 : 0)))
                    u: store.u
                    visible: appRow.older && appRow.out > 0
                    x: parent.width - options.side - 2 * (options.side + options.gap) * way; width: options.side; height: width; kind: "tonal"
                    opacity: way; scale: 0.6 + 0.4 * way
                    label: "Versions"; icon: "icon-versions.png"
                    active: !store.busy && appRow.open
                    onClicked: appsTab.versionsAsked(appRow.item)
                }
                RemoveButton {
                    property real way: Math.max(0, Math.min(1, appRow.out * 1.35))
                    u: store.u; store: appsTab.store; ready: appRow.open; inUse: appRow.item !== null && appRow.item.inUse === true
                    visible: appRow.out > 0 && !appRow.leaves
                    x: parent.width - options.side - (options.side + options.gap) * way; width: options.side; height: width
                    opacity: way; scale: 0.6 + 0.4 * way
                    onClicked: store.uninstall(appRow.item)
                }
                ProgressRing { u: store.u; visible: appRow.leaves; x: parent.width - 2 * options.side - options.gap; width: options.side; height: width; label: "Uninstalling"; picture: "icon-remove.png" }
                StoreButton {
                    u: store.u
                    anchors.right: parent.right; width: options.side; height: width; kind: "tonal"
                    label: appRow.open ? "Fewer options" : "Options"; bare: true
                    onClicked: appsTab.unfold(app.id, !appRow.open)
                    Image { anchors.centerIn: parent; width: Math.round(36 * u); height: width; smooth: true; source: "icon-more.png"; rotation: 90 * appRow.out; opacity: 1 - appRow.out }
                    Image { anchors.centerIn: parent; width: Math.round(36 * u); height: width; smooth: true; source: "icon-clear.png"; rotation: 90 * appRow.out - 90; opacity: appRow.out }
                }
            }
            StoreButton {                         // comes out from under the ring, and goes back when it is too late
                u: store.u
                visible: appRow.cross > 0
                x: appRow.width - Math.round(20 * u) - options.side - (options.side + options.gap) * appRow.cross; y: appRow.signY
                width: options.side; height: width; kind: "tonal"; opacity: appRow.cross; scale: 0.6 + 0.4 * appRow.cross
                label: "Cancel"; icon: "icon-clear.png"; active: appRow.stops
                onClicked: store.cancel(appRow.queued)
            }
            ProgressRing {
                u: store.u
                visible: !!appRow.queued
                anchors.right: parent.right; anchors.rightMargin: Math.round(20 * u); y: appRow.signY
                width: 2 * Math.round(38 * u); height: width
                waiting: !!appRow.queued && appRow.queued.state === "waiting"; part: store.dropped(appRow.queued) ? 0 : !!appRow.queued && !waiting ? store.loaded : -1
                label: !appRow.queued ? "" : store.dropped(appRow.queued) ? "Cancelling" : waiting ? "Waiting" : appRow.queued.update ? "Updating" : "Installing"
            }
            Rectangle {                           // just removed: its badge goes into the bin, and that becomes the button to install it
                property real way: store.landing.toss(appRow.gone)
                visible: appRow.gone >= 0 && way < 1
                width: Math.round(face.width * 0.42) - 2 * flight.edge; height: width; radius: width / 2; color: M.good; scale: 1 - 0.5 * way; opacity: 1 - store.landing.part(appRow.gone, 430, 70)
                property real fromX: face.x + face.width - flight.mark * 0.74 + flight.edge
                property real fromY: face.y + face.width - flight.mark * 0.74 + flight.edge
                x: fromX + (bin.x + bin.width / 2 - width / 2 - fromX) * way; y: fromY + (appRow.low / 2 - height / 2 - fromY) * way - 60 * u * Math.sin(Math.PI * way)
                Image { anchors.centerIn: parent; width: Math.round(parent.width * 0.86); height: width; smooth: true; source: "icon-here.png" }
            }
            Bin {
                id: bin
                visible: appRow.gone >= 0 && appRow.gone < 1100; opacity: 1 - store.landing.part(appRow.gone, 920, 180)
                clock: store.landing; t: appRow.gone; width: options.side; height: width; y: appRow.signY
                x: appRow.width - Math.round(20 * u) - options.side - (options.side + options.gap) * (1 - store.landing.shut(appRow.gone + 100))
            }
            Item {                                // just installed: a tick in place of the ring, that flies to the picture and stays there as its badge
                id: flight
                objectName: "landingTick"
                property real way: store.landing.fly(appRow.since)
                property real mark: Math.round(face.width * 0.42)
                property real edge: Math.max(2, Math.round(face.width * 0.045))
                property real side: options.side + (mark - 2 * edge - options.side) * way
                property real fromX: appRow.width - Math.round(20 * u) - options.side
                visible: appRow.since >= 0 && way < 1
                x: fromX + (face.x + face.width - mark * 0.74 + edge - fromX) * way
                y: appRow.signY + (face.y + face.width - mark * 0.74 + edge - appRow.signY) * way - 34 * u * Math.sin(Math.PI * way)
                width: side; height: side
                Rectangle {                       // one wave goes out from it
                    property real wave: store.landing.part(appRow.since, 80, 620)
                    anchors.centerIn: parent; width: options.side * (1 + 0.95 * wave); height: width; radius: width / 2
                    color: "transparent"; border.color: M.good; border.width: Math.max(1, Math.round(5 * u * (1 - wave))); opacity: 0.8 * (1 - wave); visible: wave < 1
                }
                Rectangle {
                    anchors.fill: parent; radius: width / 2; color: M.good; scale: 0.55 + 0.45 * store.landing.pop(appRow.since)
                    Image { anchors.centerIn: parent; width: parent.width * (0.62 + 0.24 * flight.way); height: width; smooth: true; source: "icon-here.png" }
                }
            }
            property real signY: Math.round(low / 2) - Math.round(38 * u)
        }
        Text {
            visible: store.online && appsTab.shown.length === 0 && (store.offers.length > 0 || store.jobText() === "")
            parent: appsTab.tiles ? grid.contentItem : tabList.contentItem
            x: appsTab.list.rowX + 4 * u; width: tabList.width - 8 * u; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 26 * u; textFormat: Text.PlainText
            text: tr(appsTab.hiddenApps > 0 && appsTab.query !== "" ? "No supported app matches \"" + appsTab.query + "\". " + appsTab.leftText()
                  : appsTab.hiddenApps > 0 ? appsTab.leftText()
                  : store.offers.length > 0 ? "Nothing matches \"" + appsTab.query + "\". Discover, on the Repositories tab, may have a repository with it."
                  : store.repos.length === 0 ? "No repositories yet. On the Repositories tab, Discover shows public ones, and Add repository takes a GitHub name (user/repo) or a web address."
                  : store.allOff() ? "Every repository is switched off. Switch one on, on the Repositories tab."
                                          : "No apps listed. Refresh on the Repositories tab; the unit needs an internet connection.")
        }
    }
    AppGrid {
        id: grid; store: appsTab.store; visible: !appsTab.installedOnly && appsTab.tiles
        anchors.fill: parent; lead: tabList.lead; tail: appsTab.tail
        offers: appsTab.tiles ? appsTab.shown : []; keyOfApp: appsTab.keyOf; names: appsTab.store.view === "names"
        onSourcesAsked: appsTab.sourcesAsked(offer)
    }
    InstalledTab {
        id: installedList; store: appsTab.store; visible: appsTab.installedOnly
        anchors.fill: parent; lead: tabList.lead; tail: appsTab.tail; query: appsTab.query
        onVersionsAsked: appsTab.versionsAsked(item)
        onSourcesAsked: appsTab.sourcesAsked(offer)
    }
    onInstalledOnlyChanged: { views.open = false; fadeIn() }
    NumberAnimation { id: turns; target: appsTab.list; property: "opacity"; from: 0; to: 1; duration: 200; easing.type: Easing.OutQuad }
    Rectangle {                                   // over the list: it goes up behind the tabs, and comes back with a scroll up
        id: searchBar
        objectName: "searchBar"
        y: appsTab.above - store.folded; width: parent.width; height: field.there ? field.height + 12 * u : 0; color: M.surface
        // on its way behind the tabs it fades: half a field is not to be seen
        property real gone: Math.max(0, Math.min(1, (store.folded - store.strips) / (40 * u)))
        MouseArea { anchors.fill: parent }        // the rows under it are not touched
        SearchField {
            id: field
            opacity: 1 - searchBar.gone
            u: store.u
            property bool there: appsTab.query !== "" || store.offers.length > 0 || store.installed.length > 0 || appsTab.installedOnly || !appsTab.supportedOnly     // not "visible": that is false on a tab that is not shown, and the list would change its length
            visible: there
            width: parent.width - chips.width - chips.anchors.rightMargin - 12 * u; height: there ? 72 * u : 0
            text: appsTab.query; hint: appsTab.installedOnly ? "Search your apps" : "Search"
            onAsked: appsTab.searchAsked()
            onCleared: appsTab.search("")
        }
        Row {
            id: chips
            anchors.right: parent.right; anchors.rightMargin: appsTab.installedOnly ? 0 : views.width + 10 * u; spacing: 10 * u
            opacity: (1 - searchBar.gone) * (1 - views.out); visible: field.there; enabled: !views.open
            FilterChip {
                u: store.u
                text: "Manage"; label: "Manage installed apps"; icon: "icon-manage.png"
                on: appsTab.installedOnly
                onClicked: store.filterInstalled(!on)
            }
            FilterChip {                          // what is installed is always listed
                u: store.u
                visible: !appsTab.installedOnly
                text: "Supported"; label: "Supported apps only"
                on: appsTab.supportedOnly
                onClicked: appsTab.filter(!on)
            }
        }
        ViewSwitch {                              // the list of what is installed stays a list: there is more to do with each
            id: views
            u: store.u; view: store.view; room: chips.width + chips.anchors.rightMargin
            anchors.right: parent.right; opacity: 1 - searchBar.gone; visible: field.there && !appsTab.installedOnly
            onPicked: appsTab.change(view)
        }
    }
}
