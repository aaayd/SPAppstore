// SPAppstore - the language of the screen: English, and those the service found a file for (core/store/language.c).
import QtQuick 2.0

ChoiceDialog {
    id: languages
    objectName: "languagePage"
    property var list: [{ "id": "", "name": "Automatic" }, { "id": "en", "name": "English" }].concat(store.st && store.st.languages ? store.st.languages : [])

    function open() { show(0) }
    title: "Choose a language"
    explains: "Names of apps, what their authors wrote, notifications and logs stay as they are."
    model: list
    delegate: ChoiceRow {
        u: languages.u
        width: languages.rowWidth; current: modelData.id === (store.st && store.st.language ? store.st.language : "")
        name: modelData.id === "" ? tr(modelData.name) : modelData.name
        about: modelData.id !== "" ? "" : tr(store.spoken.length ? "The unit says: " + store.spoken.join(", ") : "The unit does not say which language it has.")
        onClicked: { languages.close(); if (!current) store.act("/api/language?id=" + modelData.id) }
    }
}
