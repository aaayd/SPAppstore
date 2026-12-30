// SPAppstore - the repositories that have the same app, or another app with the same ID, to choose the one it comes from.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: sources
    objectName: "sourcePage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var list: []
    property string said: ""
    property bool mixed: false                    // not all of them are the same app
    property int from: -1                         // the repository that the installed one came from

    visible: false
    color: M.scrim
    function open(offer) {
        var i, inst = store.installedItem(offer.app.id)
        list = inst ? offer.same : offer.all
        mixed = false
        for (i = 1; i < list.length; i++) if (list[i].name.toLowerCase() !== list[0].name.toLowerCase()) mixed = true
        from = inst && offer.app.state !== "conflict" ? store.sourceOf(inst) : -1
        said = mixed ? "These are different apps with the same ID. The unit can only have one of them."
             : from >= 0 ? inst.name + " " + inst.version + " is installed from " + store.repoText(store.repos[from]) + ", and gets its updates from there."
             : offer.app.name + " is in " + list.length + " of your repositories. It gets its updates from the one you choose."
        visible = true
        rows.positionViewAtBeginning()
    }

    MouseArea { anchors.fill: parent; onClicked: sources.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u
        height: Math.min(parent.height - 24 * u, 208 * u + about.height + rows.contentHeight)
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 24 * u; width: parent.width - 56 * u; elide: Text.ElideRight
               text: tr(sources.mixed ? "Which app?" : "Which repository?"); color: M.text; font.pixelSize: 34 * u }
        Text { id: about; anchors.top: title.bottom; anchors.topMargin: 8 * u; x: 28 * u; width: parent.width - 56 * u; wrapMode: Text.Wrap
               text: tr(sources.said); textFormat: Text.PlainText; color: M.text2; font.pixelSize: 23 * u }
        ListView {
            id: rows
            anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: close.top; anchors.bottomMargin: 16 * u
            x: 12 * u; width: parent.width - 24 * u; clip: true
            model: sources.list
            delegate: ChoiceRow {
                u: sources.u
                width: rows.width
                current: modelData.repo === sources.from
                property string source: store.repoText(store.repos[modelData.repo])
                name: sources.mixed ? modelData.name : source
                about: sources.mixed ? source : store.repos[modelData.repo] ? store.repos[modelData.repo].name : ""
                note: modelData.supported === false ? "not for this IHU" : modelData.version
                active: modelData.supported !== false && (modelData.state === "conflict" || modelData.state === "lost" ? !store.busy : store.free)
                onClicked: { sources.visible = false; if (!current || modelData.state === "update") store.install(modelData) }
            }
        }
        StoreButton {
            id: close
            u: sources.u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
            width: 180 * u; height: 72 * u; kind: "text"
            label: "Cancel"
            onClicked: sources.visible = false
        }
    }
}
