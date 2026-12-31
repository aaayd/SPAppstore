// SPAppstore - the branches of a repository, to choose the one to look at; or the betas of Homebrew itself.
import QtQuick 2.0

ChoiceDialog {
    id: branches
    property bool own: repo.index === -2          // Homebrew itself: "" stands for the releases
    property var repo: ({ "index": -1, "branches": [], "branch": "", "defaultBranch": "" })

    function open(r) { repo = r; show(r.branches.indexOf(r.branch)) }
    title: own ? "Updates from" : "Choose a branch"
    explains: repo.name ? repo.name : ""
    address: !own
    model: repo.branches
    delegate: ChoiceRow {
        u: branches.u
        width: branches.rowWidth; current: modelData === branches.repo.branch
        name: modelData === "" ? tr("Releases") : modelData
        note: branches.own ? (modelData === "" ? "" : "beta") : modelData === branches.repo.defaultBranch ? "default" : ""
        onClicked: { branches.close(); if (branches.own) store.pickChannel(modelData); else if (!current) store.pickBranch(branches.repo.index, modelData) }
    }
}
