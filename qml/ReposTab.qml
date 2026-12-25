// SPAppstore - the repositories, and what can be done with them.
import QtQuick 2.0
import "Material.js" as M

Item {
    id: repos
    signal addAsked()
    signal usbAsked()
    signal editAsked(int index, string address)
    signal branchAsked(var repo)
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u

    Row {
        id: repoButtons
        spacing: 12 * u
        StoreButton {
            u: store.u
            width: 300 * u; height: 72 * u
            label: "Add repository"
            onClicked: repos.addAsked()
        }
        StoreButton {
            u: store.u
            width: 72 * u; height: 72 * u; kind: "tonal"
            label: "Refresh"; icon: "icon-refresh.png"
            active: !store.busy
            onClicked: store.act("/api/refresh")
        }
        StoreButton {                             // apps from VBFs on a stick
            u: store.u
            width: 300 * u; height: 72 * u; kind: "tonal"
            label: "Install from USB"
            visible: store.usb !== null; active: store.online
            onClicked: repos.usbAsked()
        }
    }
    property alias slip: tabList.slip
    SwipeList {
        id: tabList; store: repos.store
        anchors.top: repoButtons.bottom; anchors.topMargin: 14 * u; anchors.bottom: parent.bottom
        width: parent.width
        model: store.repos
        delegate: Rectangle {
            id: repoRow
            property bool on: modelData.on !== false            // off: listed, but greyed out and without apps
            property bool choice: on && !!modelData.branches && modelData.branches.length > 1
            x: tabList.rowX; width: tabList.width; height: (choice ? 212 : 136) * u; radius: 24 * u; color: on ? M.card : "#18191a"
            StoreSwitch {
                u: store.u
                x: 12 * u; y: 24 * u; width: 98 * u; height: 88 * u
                label: (repoRow.on ? "Switch off " : "Switch on ") + store.repoText(modelData)
                on: repoRow.on; active: !store.busy
                onClicked: store.switchRepo(modelData.index, !repoRow.on)
            }
            StoreButton {                         // only where there is something to choose
                u: store.u
                visible: parent.choice
                x: 18 * u; y: 136 * u; width: parent.width - 36 * u; height: 64 * u; kind: "tonal"
                label: "Branch: " + modelData.branch + "   (" + (parent.choice ? modelData.branches.length : 0) + " branches, tap to change)"
                textSize: 22
                active: !store.busy
                onClicked: repos.branchAsked(modelData)
            }
            Text { x: 122 * u; y: 14 * u; width: parent.width - 300 * u; elide: Text.ElideRight
                   text: modelData.name !== "" ? modelData.name : !repoRow.on ? store.repoText(modelData) : (modelData.error !== "" ? "(could not be read)" : "(not read yet)")
                   color: repoRow.on ? M.text : M.text3; font.pixelSize: 29 * u }
            Text { x: 122 * u; y: 54 * u; width: parent.width - 300 * u; elide: Text.ElideMiddle
                   text: store.repoText(modelData); color: repoRow.on ? M.text2 : "#6b6e6d"; font.pixelSize: 22 * u }
            Text { x: 122 * u; y: 86 * u; width: parent.width - 300 * u; elide: Text.ElideRight
                   text: !repoRow.on ? "Off: its apps are not shown" : modelData.error !== "" ? modelData.error : (modelData.loaded ? modelData.apps + " app(s)" + (modelData.noBranches ? ", branches could not be read" : "") : "")
                   color: !repoRow.on ? M.text3 : modelData.error !== "" && !modelData.loaded ? M.danger : M.text2; font.pixelSize: 22 * u }
            StoreButton {
                u: store.u
                anchors.right: parent.right; anchors.rightMargin: 98 * u; y: 34 * u
                width: 68 * u; height: 68 * u; kind: "tonal"
                label: "Edit"; icon: "icon-edit.png"
                active: !store.busy
                onClicked: repos.editAsked(modelData.index, store.repoText(modelData))
            }
            StoreButton {
                u: store.u
                anchors.right: parent.right; anchors.rightMargin: 18 * u; y: 34 * u
                width: 68 * u; height: 68 * u; kind: "red"
                label: "Remove"; icon: "icon-remove.png"
                onClicked: store.ask("Remove this repository?", store.repoText(modelData) + "\n\nApps already installed from it stay installed.",
                                     "/api/repo/remove?index=" + modelData.index)
            }
        }
    }
}
