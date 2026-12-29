// SPAppstore - the branches of a repository, to choose the one to look at; or the betas of Homebrew itself.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: branches
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property bool own: repo.index === -2          // Homebrew itself: "" stands for the releases
    property var repo: ({ "index": -1, "branches": [], "branch": "", "defaultBranch": "" })

    visible: false
    color: M.scrim
    function open(r) { repo = r; visible = true; list.positionViewAtBeginning(); var i = r.branches.indexOf(r.branch); if (i > 0) list.positionViewAtIndex(i, ListView.Center) }

    MouseArea { anchors.fill: parent; onClicked: branches.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u
        height: Math.min(parent.height - 24 * u, 196 * u + about.height + 12 * u + list.contentHeight)
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 24 * u; width: parent.width - 56 * u; elide: Text.ElideRight
               text: tr(branches.own ? "Updates from" : "Choose a branch"); color: M.text; font.pixelSize: 34 * u }
        Text { id: about; anchors.top: title.bottom; anchors.topMargin: 6 * u; x: 28 * u; width: parent.width - 56 * u; wrapMode: branches.own ? Text.WordWrap : Text.NoWrap; elide: branches.own ? Text.ElideNone : Text.ElideMiddle
               text: !branches.repo.name ? "" : branches.own ? tr(branches.repo.name) : branches.repo.name; color: M.text2; font.pixelSize: 22 * u }
        ListView {
            id: list
            anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: close.top; anchors.bottomMargin: 16 * u
            x: 12 * u; width: parent.width - 24 * u; clip: true
            model: branches.repo.branches
            delegate: ChoiceRow {
                u: branches.u
                width: list.width; current: modelData === branches.repo.branch
                name: modelData === "" ? tr("Releases") : modelData
                note: branches.own ? (modelData === "" ? "" : "beta") : modelData === branches.repo.defaultBranch ? "default" : ""
                onClicked: { branches.visible = false; if (branches.own) store.pickChannel(modelData); else if (!current) store.pickBranch(branches.repo.index, modelData) }
            }
        }
        StoreButton {
            id: close
            u: branches.u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
            width: 180 * u; height: 72 * u; kind: "text"
            label: "Cancel"
            onClicked: branches.visible = false
        }
    }
}
