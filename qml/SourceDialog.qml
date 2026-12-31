// SPAppstore - the repositories that have the same app, or another app with the same ID, to choose the one it comes from.
import QtQuick 2.0

ChoiceDialog {
    id: sources
    objectName: "sourcePage"
    property var list: []
    property bool mixed: false                    // not all of them are the same app
    property int from: -1                         // the repository that the installed one came from

    function open(offer) {
        var i, inst = store.installedItem(offer.app.id)
        list = inst ? offer.same : offer.all
        mixed = false
        for (i = 1; i < list.length; i++) if (list[i].name.toLowerCase() !== list[0].name.toLowerCase()) mixed = true
        from = inst && offer.app.state !== "conflict" ? store.sourceOf(inst) : -1
        explains = mixed ? "These are different apps with the same ID. The unit can only have one of them."
                 : from >= 0 ? inst.name + " " + inst.version + " is installed from " + store.repoText(store.repos[from]) + ", and gets its updates from there."
                 : offer.app.name + " is in " + list.length + " of your repositories. It gets its updates from the one you choose."
        show(0)
    }
    title: mixed ? "Which app?" : "Which repository?"
    model: list
    delegate: ChoiceRow {
        u: sources.u
        width: sources.rowWidth
        current: modelData.repo === sources.from
        property string source: store.repoText(store.repos[modelData.repo])
        name: sources.mixed ? modelData.name : source
        about: sources.mixed ? source : store.repos[modelData.repo] ? store.repos[modelData.repo].name : ""
        note: modelData.supported === false ? "not for this IHU" : modelData.version
        active: modelData.supported !== false && (modelData.state === "conflict" || modelData.state === "lost" ? !store.busy : store.free)
        onClicked: { sources.close(); if (!current || modelData.state === "update") store.install(modelData) }
    }
}
