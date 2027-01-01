// SPAppstore - the repositories: the ways to get more apps, and below them the list of those that are in use.
// In the place on the home screen the ways are one row of buttons, so that the list has room.
import QtQuick 2.0

Item {
    id: repos
    signal discoverAsked()
    signal addAsked()
    signal usbAsked()
    signal editAsked(int index, string address)
    signal branchAsked(var repo)
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property bool small: store.widget
    property bool canDiscover: store.discover !== null       // an older service cannot
    property bool canUsb: store.usb !== null
    property alias slip: tabList.slip
    property alias list: tabList
    property real above: 0                        // what lies over the list, and over its end (Store.qml)
    property real tail: 0

    Component {
        id: start
        Item {
            width: parent ? parent.width : 0; height: heading.y + heading.height + (repos.small ? 14 : 6) * u
            Rectangle {                                   // the first choice: nothing to type
                id: discoverCard
                property bool there: repos.canDiscover && !repos.small     // not "visible": that is false on a tab that is not shown
                visible: there
                width: parent.width; height: there ? (store.canAuto ? 192 : 116) * u : 0; radius: 24 * u; color: paint.card
                Rectangle {
                    x: 20 * u; y: 24 * u; width: 68 * u; height: 68 * u; radius: 20 * u; color: paint.tonal
                    Image { anchors.centerIn: parent; width: 40 * u; height: 40 * u; smooth: true; source: "icon-search.png" }
                }
                Text { x: 106 * u; y: 22 * u; width: parent.width - 320 * u; elide: Text.ElideRight
                       text: tr("Find repositories"); color: paint.text; font.pixelSize: 29 * u }
                Text { x: 106 * u; y: 64 * u; width: parent.width - 320 * u; elide: Text.ElideRight
                       text: tr("Public app lists on GitHub"); color: paint.text2; font.pixelSize: 22 * u }
                StoreButton {
                    u: store.u
                    anchors.right: parent.right; anchors.rightMargin: 20 * u; y: 22 * u
                    width: 180 * u; height: 72 * u
                    label: "Discover"
                    active: store.online
                    onClicked: repos.discoverAsked()
                }
                Rectangle { visible: store.canAuto; x: 20 * u; y: 116 * u; width: parent.width - 40 * u; height: 1; color: paint.line }
                Text { visible: store.canAuto; x: 24 * u; y: 117 * u; width: parent.width - 170 * u; height: 74 * u; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                       text: tr(store.autoAdd && store.discover.looking ? "Looking for new repositories..." : "Add repositories automatically"); color: paint.text; font.pixelSize: 24 * u }
                StoreSwitch {                             // the same switch is in the settings
                    u: store.u * 1.2
                    visible: store.canAuto
                    anchors.right: parent.right; anchors.rightMargin: 20 * store.u; y: 118 * store.u
                    width: 104 * store.u; height: 72 * store.u
                    label: "Add repositories automatically"
                    on: store.autoAdd; active: store.online
                    onClicked: store.act("/api/auto-add?on=" + (store.autoAdd ? "0" : "1"))
                }
            }
            Row {
                id: ways
                property int shown: (repos.canUsb ? 1 : 0) + 1
                property real each: repos.small ? 288 * u : (repos.width - (shown - 1) * spacing) / shown
                height: 72 * u; anchors.top: discoverCard.bottom; anchors.topMargin: discoverCard.there ? 12 * u : 0
                spacing: 12 * u
                StoreButton {
                    u: store.u
                    visible: repos.canDiscover && repos.small
                    width: 200 * u; height: 72 * u
                    label: "Discover"
                    active: store.online
                    onClicked: repos.discoverAsked()
                }
                StoreButton {
                    u: store.u
                    width: ways.each; height: 72 * u; kind: repos.canDiscover ? "tonal" : "filled"
                    label: "Add repository"
                    onClicked: repos.addAsked()
                }
                StoreButton {                             // apps from VBFs on a stick
                    u: store.u
                    width: ways.each; height: 72 * u; kind: "tonal"
                    label: "Install from USB"
                    visible: repos.canUsb; active: store.online
                    onClicked: repos.usbAsked()
                }
            }
            Item {                                        // over the list: what it is, and reading it again
                id: heading
                anchors.top: repos.small ? parent.top : ways.bottom; anchors.topMargin: repos.small ? 0 : 14 * u
                width: parent.width; height: 72 * u
                Text { visible: !repos.small; x: 4 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 100 * u; elide: Text.ElideRight
                       text: tr("Your repositories"); color: paint.text; font.pixelSize: 27 * u }
                StoreButton {
                    u: store.u
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    width: 72 * u; height: 72 * u; kind: repos.small ? "tonal" : "icon"
                    label: "Refresh"; icon: "icon-refresh.png"
                    active: !store.busy
                    onClicked: store.look()
                }
            }
        }
    }

    function nameOf(r) { return r.name !== "" ? r.name : r.on === false ? store.repoText(r) : tr(r.error !== "" ? "Could not be read" : "Not read yet") }
    function about(r) {
        return r.on === false ? "Off: its apps are not shown" : r.error !== "" ? r.error
             : r.loaded ? store.count(r.apps, "app") + (r.auto === true ? ", added automatically" : "") + (r.noBranches ? ", branches could not be read" : "") : store.looking ? "Reading..." : ""
    }

    SwipeList {
        id: tabList; store: repos.store
        anchors.fill: parent; intro: start; lead: repos.above; tail: repos.tail
        rows: store.repos                         // each switch and each reading makes a new list: it stays where it is
        keyOf: function (r) { return r.url }
        delegate: Rectangle {
            id: repoRow
            property var one: tabList.now(index, modelData)
            property bool on: repoRow.one.on !== false            // off: listed, but greyed out and without apps
            property bool choice: on && !!repoRow.one.branches && repoRow.one.branches.length > 1
            property bool failed: on && repoRow.one.error !== ""                 // what went wrong gets a line of its own
            x: tabList.rowX; width: tabList.width; height: (choice ? (failed ? 176 : 144) : 124) * u; radius: 24 * u; color: on ? paint.card : paint.cardOff
            Text { x: 24 * u; y: 12 * u; width: parent.width - 298 * u; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: repos.nameOf(repoRow.one); color: repoRow.on ? paint.text : paint.text3; font.pixelSize: 29 * u }
            Text { x: 24 * u; y: 51 * u; width: parent.width - 298 * u; elide: Text.ElideMiddle; textFormat: Text.PlainText
                   text: store.repoText(repoRow.one); color: repoRow.on ? paint.text2 : paint.text3; font.pixelSize: 22 * u }
            Chip {                          // only where there is something to choose
                id: chip
                u: store.u
                visible: repoRow.choice
                x: 24 * u; y: 88 * u; most: repoRow.width - 468 * u   // leave room for the app count after a long branch
                text: repoRow.one.branch; label: "Branch: " + repoRow.one.branch; icon: "icon-branch.png"; other: repoRow.one.branch !== repoRow.one.defaultBranch
                active: !store.busy
                onClicked: repos.branchAsked(repoRow.one)
            }
            Text { x: repoRow.choice && !repoRow.failed ? chip.x + chip.width + 14 * u : 24 * u; y: (!repoRow.choice ? 83 : repoRow.failed ? 137 : 96) * u
                   width: parent.width - 274 * u - x; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: tr(repos.about(repoRow.one))
                   color: !repoRow.on ? paint.text3 : repoRow.failed && !repoRow.one.loaded ? paint.danger : paint.text2; font.pixelSize: 22 * u }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 10 * u; y: 18 * u; spacing: 4 * u
                StoreButton {
                    u: store.u
                    width: 72 * u; height: 88 * u; kind: "icon"
                    label: "Edit"; icon: "icon-edit.png"
                    active: !store.busy
                    onClicked: repos.editAsked(repoRow.one.index, store.repoText(repoRow.one))
                }
                StoreButton {
                    u: store.u
                    width: 72 * u; height: 88 * u; kind: "icon"
                    label: "Remove"; icon: "icon-remove.png"
                    active: !store.busy
                    onClicked: store.ask("Remove this repository?", store.repoText(repoRow.one) + "\n\nApps already installed from it stay installed." + (store.autoAdd ? " It is not added automatically again." : ""),
                                         "/api/repo/remove?index=" + repoRow.one.index, "", "Remove")
                }
                StoreSwitch {
                    u: store.u
                    width: 98 * u; height: 88 * u
                    label: (repoRow.on ? "Switch off " : "Switch on ") + store.repoText(repoRow.one)
                    on: repoRow.on; active: !store.busy
                    onClicked: store.switchRepo(repoRow.one.index, !repoRow.on)
                }
            }
        }
        Text {
            parent: tabList.contentItem
            visible: store.online && store.repos.length === 0
            x: tabList.rowX + 4 * u; width: tabList.width - 8 * u; wrapMode: Text.WordWrap; color: paint.text2; font.pixelSize: 24 * u
            text: tr("None yet. " + (repos.canDiscover ? "Discover shows public ones to choose from. " : "") + "With Add repository you type a GitHub name (user/repo) or a web address.")
        }
    }
}
