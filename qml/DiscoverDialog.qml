// SPAppstore - repositories that others have published on GitHub, with a button to add each.
// The service finds them (core/store/discover.c) and says of each one what is in it now.
import QtQuick 2.0
import "Search.js" as Search

Rectangle {
    id: dialog
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var finding: store.discover ? store.discover : ({ "looking": false, "checked": 0, "total": 0, "skipped": 0, "error": "", "found": [] })
    property var found: []
    property string foundKey: ""
    property bool asked: false                    // the service has been asked, and has answered since
    onFindingChanged: {                            // only when it is another list: the rows stay where they are
        var k = JSON.stringify(finding.found)
        if (k !== foundKey) { var y = list.contentY; foundKey = k; found = finding.found; filter(); if (shown.length > 0) list.contentY = Math.max(0, Math.min(y, list.contentHeight - list.height)) }
    }

    // ---- the one that is open: its apps, to look at before it is added
    property string opened: ""
    property var openApps: []
    function toggle(full, row) {
        if (opened === full) { opened = ""; return }
        openApps = []
        opened = full
        store.request("GET", "/api/discover/apps?full=" + encodeURIComponent(full), function (r) {
            if (opened !== full) return
            openApps = r && r.apps ? r.apps : []
            settle.row = row; settle.restart()
        })
    }
    Timer {                                       // when its height is known: as much of it as there is room for
        id: settle
        property var row: null
        interval: 60
        onTriggered: {
            if (!row || !row.open) return
            var under = row.y + row.full - (list.contentY + list.height)
            if (row.y < list.contentY || under > 0) {
                reveal.to = row.full > list.height || row.y < list.contentY ? row.y : list.contentY + under
                reveal.restart()
            }
        }
    }
    NumberAnimation { id: reveal; target: list; property: "contentY"; duration: 220; easing.type: Easing.OutCubic }

    // ---- which of them are shown
    property var shown: []
    property int hiddenAdded: 0                   // fit the search, but are in the user's list already
    property string query: ""
    property bool all: false                      // also those that are in the user's list already
    property var fresh: ({})                      // could be added when the page was opened: they stay, with "Added" on them
    signal searchAsked()
    function fits(text) {                         // every word has to be somewhere in the name, the address or the names of the apps
        var out = []
        for (var i = 0; i < found.length; i++) if (Search.fits(text, found[i].name + " " + found[i].full + " " + found[i].names)) out.push(found[i])
        return out
    }
    function pick(list) {
        var out = []
        for (var i = 0; i < list.length; i++) if (all || !list[i].added || fresh[list[i].full]) out.push(list[i])
        return out
    }
    function filter() {
        for (var i = 0; i < found.length; i++) if (!found[i].added) fresh[found[i].full] = true
        var f = fits(query), p = pick(f)
        hiddenAdded = f.length - p.length
        shown = p
    }
    function search(text) { opened = ""; query = text.trim(); filter(); list.positionViewAtBeginning() }
    function show(everything) { opened = ""; all = everything; fresh = ({}); filter(); list.positionViewAtBeginning() }
    function countText(text) {
        if (text.trim() === "") return "Type part of a repository's name, its address or the name of an app."
        var n = pick(fits(text)).length
        return n === 0 ? "Nothing matches so far." : n === 1 ? "1 repository matches." : n + " repositories match."
    }

    visible: false
    color: paint.scrim
    function open() { visible = true; opened = ""; query = ""; show(false); look("") }
    function look(how) { asked = false; store.act("/api/discover" + how, function () { asked = true }) }
    property bool working: finding.looking || !asked

    MouseArea { anchors.fill: parent; onClicked: dialog.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 40 * u; height: parent.height - 40 * u
        radius: 28 * u; color: paint.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 32 * u; width: parent.width - 320 * u; elide: Text.ElideRight
               text: tr(store.widget ? "Discover" : "Discover repositories"); color: paint.text; font.pixelSize: 34 * u }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 24 * u; y: 20 * u; spacing: 10 * u
            StoreButton {
                u: dialog.u
                width: 72 * u; height: 72 * u; kind: "tonal"
                label: "Search again"; icon: "icon-refresh.png"
                active: store.online && !dialog.working
                onClicked: dialog.look("?again=1")
            }
            StoreButton {
                u: dialog.u
                width: 150 * u; height: 72 * u; kind: "text"
                label: "Close"
                onClicked: dialog.visible = false
            }
        }
        Item {                                    // on the home screen beside the title: every line counts there
            id: tools
            visible: dialog.working || dialog.found.length > 0
            x: (store.widget ? 180 : 20) * u; y: (store.widget ? 20 : 104) * u
            width: parent.width - (store.widget ? 460 : 40) * u; height: 72 * u
            SearchField {
                u: dialog.u
                width: parent.width - choice.width - 12 * u
                text: dialog.query; hint: "Search name or app"
                onAsked: dialog.searchAsked()
                onCleared: dialog.search("")
            }
            Rectangle {                           // one of the two
                id: choice
                property real longer: store.dictionary ? 44 * u : 0          // "All" is a longer word elsewhere
                anchors.right: parent.right; width: 256 * u + longer; height: parent.height; radius: height / 2
                color: "transparent"; border.color: paint.line; border.width: 2
                StoreButton {
                    u: dialog.u
                    width: 156 * u; height: parent.height; textSize: 23; kind: dialog.all ? "icon" : "tonal"
                    label: "Not added"
                    onClicked: dialog.show(false)
                }
                StoreButton {
                    u: dialog.u
                    anchors.right: parent.right; width: 100 * u + choice.longer; height: parent.height; textSize: 23; kind: dialog.all ? "tonal" : "icon"
                    label: "All"
                    onClicked: dialog.show(true)
                }
            }
        }
        Item {                                    // how far it is
            id: progress
            y: (store.widget || !tools.visible ? 104 : 190) * u; x: 28 * u; width: parent.width - 56 * u; height: 6 * u
            Rectangle { anchors.fill: parent; radius: height / 2; color: paint.line; visible: dialog.working }
            Rectangle {
                visible: dialog.working; height: parent.height; radius: height / 2; color: paint.primary
                width: parent.width * (dialog.finding.total > 0 ? Math.max(0.08, dialog.finding.checked / dialog.finding.total) : 0.08)
                Behavior on width { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
            }
        }
        Column {
            id: said
            anchors.top: progress.bottom; anchors.topMargin: 14 * u; x: 28 * u; width: parent.width - 56 * u; spacing: 12 * u
            Text {
                objectName: "discoverSaid"
                width: parent.width; wrapMode: Text.WordWrap; color: paint.text2; font.pixelSize: 23 * u
                text: tr(dialog.working ? (dialog.finding.total > 0 ? "Reading repository " + Math.min(dialog.finding.checked + 1, dialog.finding.total) + " of " + dialog.finding.total + "..." : "Searching GitHub...")
                      : dialog.shown.length > 0 ? ""
                      : dialog.found.length === 0 ? (dialog.finding.error !== "" ? "" : "No repositories were found.")
                      : dialog.query === "" ? "You have added every repository that was found."
                      : dialog.hiddenAdded > 0 ? "\"" + dialog.query + "\" only matches repositories that you have added."
                      : "Nothing matches \"" + dialog.query + "\". If you know the address of a repository, use Add repository.")
                visible: text !== ""; textFormat: Text.PlainText
            }
            Text {
                objectName: "discoverError"
                visible: text !== ""
                width: parent.width; wrapMode: Text.Wrap; color: paint.danger; font.pixelSize: 23 * u; textFormat: Text.PlainText
                text: dialog.working ? "" : tr(store.notice !== "" ? store.notice : dialog.finding.error)
            }
            StoreButton {
                u: dialog.u
                visible: !dialog.working && dialog.finding.error !== "" && dialog.found.length === 0
                width: 200 * u; height: 72 * u
                label: "Try again"
                active: store.online
                onClicked: dialog.look("?again=1")
            }
            Row {                                     // the ways out of a list that is empty
                visible: !dialog.working && dialog.found.length > 0 && dialog.shown.length === 0
                spacing: 12 * u
                StoreButton {
                    u: dialog.u
                    visible: dialog.hiddenAdded > 0
                    width: 200 * u; height: 72 * u; kind: "tonal"
                    label: "Show added"
                    onClicked: dialog.show(true)
                }
                StoreButton {
                    u: dialog.u
                    visible: dialog.query !== ""
                    width: 220 * u; height: 72 * u; kind: "tonal"
                    label: "Clear search"
                    onClicked: dialog.search("")
                }
            }
        }
        Column {                                  // the place of the first rows, until there are some
            visible: dialog.working && dialog.found.length === 0
            anchors.top: said.bottom; anchors.topMargin: 16 * u; x: 20 * u; width: parent.width - 40 * u; spacing: 12 * u
            Repeater {
                model: store.widget ? 1 : 3
                Rectangle {
                    width: dialog.width - 40 * u; height: 148 * u; radius: 24 * u; color: paint.card     // not of "parent": gone while the number changes
                    Rectangle { x: 24 * u; y: 24 * u; width: parent.width * 0.42; height: 22 * u; radius: 11 * u; color: paint.raised }
                    Rectangle { x: 24 * u; y: 62 * u; width: parent.width * 0.32; height: 16 * u; radius: 8 * u; color: paint.raised }
                    Rectangle { x: 24 * u; y: 96 * u; width: parent.width * 0.56; height: 16 * u; radius: 8 * u; color: paint.raised }
                }
            }
        }
        ListView {
            id: list
            objectName: "discoverList"
            anchors.top: said.bottom; anchors.topMargin: said.height > 0 ? 16 * u : 0; anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u
            x: 20 * u; width: parent.width - 40 * u; clip: true; spacing: 12 * u
            model: dialog.shown
            delegate: Rectangle {
                id: row
                property bool added: modelData.added
                property bool open: dialog.opened === modelData.full
                property real full: 148 * u + (open ? inside.height + 20 * u : 0)
                width: list.width; height: full; radius: 24 * u; color: paint.card; clip: true
                Behavior on height { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.primary; opacity: touch.pressed ? 0.08 : 0
                            Behavior on opacity { NumberAnimation { duration: 140 } } }
                MouseArea { id: touch; property string label: "Apps of " + modelData.full; width: parent.width; height: 148 * u; onClicked: dialog.toggle(modelData.full, row) }
                Column {
                    x: 24 * u; y: (148 * u - height) / 2; width: parent.width - 216 * u; spacing: 1 * u
                    Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                           text: modelData.name !== "" ? modelData.name : modelData.full; color: paint.text; font.pixelSize: 28 * u }
                    Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText
                           text: modelData.full; color: paint.primary; font.pixelSize: 21 * u }
                    Text { width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; textFormat: Text.PlainText
                           text: tr(store.count(modelData.apps, "app")) + (modelData.names !== "" && !row.open ? ": " + modelData.names : ""); color: paint.text2; font.pixelSize: 20 * u }
                }
                StoreButton {
                    u: dialog.u
                    anchors.right: parent.right; anchors.rightMargin: 18 * u; y: 20 * u
                    width: 156 * u; height: 72 * u; textSize: 24
                    label: row.added ? "Added" : "Add"
                    active: !row.added && store.online && !store.busy
                    onClicked: if (!store.addAsk) store.act("/api/repo/add?url=" + encodeURIComponent(modelData.full))
                               else store.ask("Add this repository?", modelData.full + "\n\nIts apps are then offered on the Apps tab. Apps have full access to the head unit, so add it only if you trust the person who publishes it.",
                                         "/api/repo/add?url=" + encodeURIComponent(modelData.full), "", "", "/api/ask?what=add&on=0")
                }
                Chevron { u: dialog.u; open: row.open; anchors.right: parent.right; anchors.rightMargin: 78 * u; y: 100 * u }
                Column {
                    id: inside
                    visible: row.open
                    x: 24 * u; y: 148 * u; width: parent.width - 48 * u; spacing: 14 * u
                    Rectangle { width: parent.width; height: 1; color: paint.line }
                    Repeater {
                        model: row.open ? dialog.openApps : []
                        Item {
                            width: inside.width; height: Math.max(51 * u, words.height)
                            LetterIcon { u: dialog.u * 0.75; name: modelData.name; appId: modelData.id; dim: other.visible }
                            Column {
                                id: words
                                x: 68 * u; y: Math.max(0, (51 * u - height) / 2); width: parent.width - x - (other.visible ? other.width + 16 * u : 0); spacing: 2 * u
                                Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: modelData.name
                                       color: other.visible ? paint.text3 : paint.text; font.pixelSize: 25 * u }
                                Text { visible: modelData.summary !== ""; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: modelData.summary
                                       color: other.visible ? paint.text3 : paint.text2; font.pixelSize: 21 * u }
                            }
                            Text { id: other; visible: !modelData.supported && !!store.st && !!store.st.ihu; anchors.right: parent.right; y: 6 * u
                                   text: tr("not for your IHU"); color: paint.text2; font.pixelSize: 20 * u }
                        }
                    }
                    Text { visible: row.open && dialog.openApps.length > 0 && modelData.apps > dialog.openApps.length; width: parent.width; color: paint.text2; font.pixelSize: 20 * u
                           text: tr("and " + (modelData.apps - dialog.openApps.length) + " more") }
                }
            }
            footer: Text { width: list.width; height: visible ? 64 * u : 0; visible: !dialog.working && dialog.finding.skipped > 0 && dialog.found.length > 0
                           verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter
                           text: tr(dialog.finding.skipped + " more could not be read just now"); color: paint.text2; font.pixelSize: 21 * u }
        }
    }
}
