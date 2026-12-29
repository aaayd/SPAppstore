// SPAppstore - the language of the screen: English, and those the service found a file for (core/store/language.c).
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: languages
    objectName: "languagePage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var list: [{ "id": "", "name": "Automatic" }, { "id": "en", "name": "English" }].concat(store.st && store.st.languages ? store.st.languages : [])

    visible: false
    color: M.scrim
    function open() { visible = true; rows.positionViewAtBeginning() }

    MouseArea { anchors.fill: parent; onClicked: languages.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u
        height: Math.min(parent.height - 24 * u, 208 * u + about.height + rows.contentHeight)
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 24 * u; text: tr("Choose a language"); color: M.text; font.pixelSize: 34 * u }
        Text { id: about; anchors.top: title.bottom; anchors.topMargin: 8 * u; x: 28 * u; width: parent.width - 56 * u; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 23 * u
               text: tr("Names of apps, what their authors wrote, notifications and logs stay as they are.") }
        ListView {
            id: rows
            anchors.top: about.bottom; anchors.topMargin: 16 * u; anchors.bottom: close.top; anchors.bottomMargin: 16 * u
            x: 12 * u; width: parent.width - 24 * u; clip: true
            model: languages.list
            delegate: ChoiceRow {
                u: languages.u
                width: rows.width; current: modelData.id === (store.st && store.st.language ? store.st.language : "")
                name: modelData.id === "" ? tr(modelData.name) : modelData.name
                about: modelData.id !== "" ? "" : tr(store.spoken.length ? "The unit says: " + store.spoken.join(", ") : "The unit does not say which language it has.")
                onClicked: { languages.visible = false; if (!current) store.act("/api/language?id=" + modelData.id) }
            }
        }
        StoreButton {
            id: close
            u: languages.u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; anchors.right: parent.right; anchors.rightMargin: 28 * u
            width: 180 * u; height: 72 * u; kind: "text"
            label: "Cancel"
            onClicked: languages.visible = false
        }
    }
}
