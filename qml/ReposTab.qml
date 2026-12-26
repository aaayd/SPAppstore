// SPAppstore - the repositories: the ways to get more apps, and below them the list of those that are in use.
// In the place on the home screen the ways are one row of buttons, so that the list has room.
import QtQuick 2.0
import "Material.js" as M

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

    Rectangle {                                   // the first choice: nothing to type
        id: discoverCard
        visible: repos.canDiscover && !repos.small
        width: parent.width; height: visible ? 116 * u : 0; radius: 24 * u; color: M.card
        Rectangle {
            x: 20 * u; anchors.verticalCenter: parent.verticalCenter; width: 68 * u; height: 68 * u; radius: 20 * u; color: M.tonal
            Image { anchors.centerIn: parent; width: 40 * u; height: 40 * u; smooth: true; source: "icon-search.png" }
        }
        Text { x: 106 * u; y: 22 * u; width: parent.width - 320 * u; elide: Text.ElideRight
               text: "Find repositories"; color: M.text; font.pixelSize: 29 * u }
        Text { x: 106 * u; y: 64 * u; width: parent.width - 320 * u; elide: Text.ElideRight
               text: "Public app lists on GitHub"; color: M.text2; font.pixelSize: 22 * u }
        StoreButton {
            u: store.u
            anchors.right: parent.right; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
            width: 180 * u; height: 72 * u
            label: "Discover"
            active: store.online
            onClicked: repos.discoverAsked()
        }
    }
    Row {
        id: ways
        property int shown: (repos.canUsb ? 1 : 0) + 1
        property real each: repos.small ? 288 * u : (repos.width - (shown - 1) * spacing) / shown
        anchors.top: discoverCard.bottom; anchors.topMargin: discoverCard.visible ? 12 * u : 0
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
               text: "Your repositories"; color: M.text; font.pixelSize: 27 * u }
        StoreButton {
            u: store.u
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            width: 72 * u; height: 72 * u; kind: repos.small ? "tonal" : "icon"
            label: "Refresh"; icon: "icon-refresh.png"
            active: !store.busy
            onClicked: store.look()
        }
    }

    function nameOf(r) { return r.name !== "" ? r.name : r.on === false ? store.repoText(r) : r.error !== "" ? "Could not be read" : "Not read yet" }
    function about(r) {
        return r.on === false ? "Off: its apps are not shown" : r.error !== "" ? r.error
             : r.loaded ? store.count(r.apps, "app") + (r.noBranches ? ", branches could not be read" : "") : store.looking ? "Reading..." : ""
    }

    SwipeList {
        id: tabList; store: repos.store
        anchors.top: heading.bottom; anchors.topMargin: (repos.small ? 14 : 6) * u; anchors.bottom: parent.bottom
        width: parent.width
        model: store.repos
        delegate: Rectangle {
            id: repoRow
            property bool on: modelData.on !== false            // off: listed, but greyed out and without apps
            property bool choice: on && !!modelData.branches && modelData.branches.length > 1
            property bool failed: on && modelData.error !== ""                 // what went wrong gets a line of its own
            x: tabList.rowX; width: tabList.width; height: (choice ? (failed ? 176 : 144) : 124) * u; radius: 24 * u; color: on ? M.card : "#18191a"
            Text { x: 24 * u; y: 12 * u; width: parent.width - 298 * u; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: repos.nameOf(modelData); color: repoRow.on ? M.text : M.text3; font.pixelSize: 29 * u }
            Text { x: 24 * u; y: 51 * u; width: parent.width - 298 * u; elide: Text.ElideMiddle; textFormat: Text.PlainText
                   text: store.repoText(modelData); color: repoRow.on ? M.text2 : M.text3; font.pixelSize: 22 * u }
            Chip {                          // only where there is something to choose
                id: chip
                u: store.u
                visible: repoRow.choice
                x: 24 * u; y: 88 * u; most: repoRow.width - 420 * u
                text: modelData.branch; label: "Branch: " + modelData.branch; icon: "icon-branch.png"; other: modelData.branch !== modelData.defaultBranch
                active: !store.busy
                onClicked: repos.branchAsked(modelData)
            }
            Text { x: repoRow.choice && !repoRow.failed ? chip.x + chip.width + 14 * u : 24 * u; y: (!repoRow.choice ? 83 : repoRow.failed ? 137 : 96) * u
                   width: parent.width - 274 * u - x; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: repos.about(modelData)
                   color: !repoRow.on ? M.text3 : repoRow.failed && !modelData.loaded ? M.danger : M.text2; font.pixelSize: 22 * u }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 10 * u; y: 18 * u; spacing: 4 * u
                StoreButton {
                    u: store.u
                    width: 72 * u; height: 88 * u; kind: "icon"
                    label: "Edit"; icon: "icon-edit.png"
                    active: !store.busy
                    onClicked: repos.editAsked(modelData.index, store.repoText(modelData))
                }
                StoreButton {
                    u: store.u
                    width: 72 * u; height: 88 * u; kind: "icon"
                    label: "Remove"; icon: "icon-remove.png"
                    active: !store.busy
                    onClicked: store.ask("Remove this repository?", store.repoText(modelData) + "\n\nApps already installed from it stay installed.",
                                         "/api/repo/remove?index=" + modelData.index, "", "Remove")
                }
                StoreSwitch {
                    u: store.u
                    width: 98 * u; height: 88 * u
                    label: (repoRow.on ? "Switch off " : "Switch on ") + store.repoText(modelData)
                    on: repoRow.on; active: !store.busy
                    onClicked: store.switchRepo(modelData.index, !repoRow.on)
                }
            }
        }
        Text {
            visible: store.online && store.repos.length === 0
            x: tabList.rowX + 4 * u; width: tabList.width - 8 * u; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 24 * u
            text: "None yet. " + (repos.canDiscover ? "Discover shows public ones to choose from. " : "") + "With Add repository you type a GitHub name (user/repo) or a web address."
        }
    }
}
