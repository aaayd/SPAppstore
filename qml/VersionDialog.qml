// SPAppstore - the versions of an app, or of Homebrew itself, to go back to an older one (or forward again).
import QtQuick 2.0

ChoiceDialog {
    id: versions
    property var about: ({ "name": "", "code": 0, "list": [], "path": "", "self": false })

    function open(what) { about = what; show(0) }
    title: "Choose a version"
    explains: about.name
    address: true                                 // a name: not translated, and on one line
    model: about.list
    delegate: ChoiceRow {
        current: !modelData.path && modelData.versionCode === versions.about.code      // a path of its own: the one that was kept
        u: versions.u
        width: versions.rowWidth
        name: modelData.version
        note: current ? "installed" : modelData.path ? "the one before, kept here" : modelData.supported ? "" : "not for this IHU"
        active: current || (modelData.supported && !store.busy)
        onClicked: { versions.close(); if (!current) store.changeVersion(versions.about, modelData) }
    }
}
