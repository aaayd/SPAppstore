// SPAppstore - the language of the screen: English, those that are on the unit, and those that can be downloaded (core/store/language.c).
// One that is not here is downloaded when it is tapped, and chosen as soon as it is there. Its line says how far that is, and
// another tap on it calls it off.
import QtQuick 2.0
import "Words.js" as Words

ChoiceDialog {
    id: languages
    objectName: "languagePage"
    property var packs: store.packs
    property string waiting: ""                   // the one that was tapped, and is on its way
    property string now: store.st && store.st.language ? store.st.language : ""
    property var list: {
        var l = [{ "id": "", "name": "Automatic", "here": true }, { "id": "en", "name": "English", "here": true }], have = {}, i
        var here = store.st && store.st.languages ? store.st.languages : [], more = packs && packs.can ? packs.list : []
        for (i = 0; i < here.length; i++) { have[here[i].id] = true; l.push({ "id": here[i].id, "name": here[i].name, "here": true }) }
        for (i = 0; i < more.length; i++) if (!have[more[i].id]) l.push({ "id": more[i].id, "name": more[i].name, "here": false, "english": more[i].english, "size": more[i].size })
        // The unit speaks one of them, and the screen another: the user said no when it was offered, or chose English. It comes
        // right below Automatic, with a rim, and is not looked for among all the others
        var unit = Words.pick(store.spoken, ["en"].concat(l.slice(2).map(function (x) { return x.id })))
        for (i = 2; unit !== "" && unit !== "en" && unit !== store.language && i < l.length; i++) if (l[i].id === unit) {
            var mine = l.splice(i, 1)[0]
            mine.suggested = true
            l.splice(1, 0, mine)
            break
        }
        return l
    }

    sign: "icon-language.png"
    function open(button) { waiting = ""; show(0, button); if (packs && packs.can) store.request("POST", "/api/languages/look", function (r) {}) }
    onNowChanged: if (waiting !== "" && now === waiting) { waiting = ""; close() }
    title: "Choose a language"
    // while the list is read for the first time there are only the lines that are always there: below them a ring runs round and says so,
    // or it looks like all there is. Opening asks for the list, so one that was never read and has no error yet is on its way
    property bool looking: !!packs && packs.can && packs.list.length === 0 && (packs.loading || (!packs.read && !packs.listError))
    busy: looking ? "Looking for more languages..." : ""
    explains: !looking && packs && packs.listError ? packs.listError : "Names of apps, what their authors wrote, notifications and logs stay as they are."
    model: list
    delegate: ChoiceRow {
        property bool getting: modelData.id !== "" && !!languages.packs && languages.packs.getting === modelData.id
        property bool failed: modelData.id !== "" && !!languages.packs && languages.packs.failed === modelData.id && !getting
        // chosen, and it could not be downloaded: the service tries again by itself, also after a new start (core/store/language.c)
        property bool wanted: modelData.id !== "" && !!languages.packs && languages.packs.wanted === modelData.id && !getting && !modelData.here
        u: languages.u
        width: languages.rowWidth; current: modelData.id === languages.now
        suggested: modelData.suggested === true
        name: modelData.id === "" ? tr(modelData.name) : modelData.name
        label: name
        property real part: !getting || languages.packs.waiting || !(languages.packs.total > 0) ? 0 : Math.min(1, languages.packs.done / languages.packs.total)
        mark: getting ? paint.icon("icon-clear.png") : modelData.here ? "" : paint.icon("icon-install.png")       // a tap on one that is on its way calls it off
        note: getting ? (part > 0 ? Math.round(part * 100) + " %" : "Downloading") : modelData.here ? "" : Math.max(1, Math.round(modelData.size / 1024)) + " kB"
        progress: getting ? part : -1
        about: wanted ? (failed ? tr(languages.packs.error) + " " : "") + tr("Homebrew tries again by itself.") : failed ? tr(languages.packs.error) : !modelData.here ? modelData.english
             : modelData.id !== "" ? "" : tr(store.spoken.length ? "The unit says: " + store.spoken.join(", ") : "The unit does not say which language it has.")
        onClicked: {
            if (getting) { languages.waiting = ""; store.request("POST", "/api/language/cancel", function (r) {}); return }
            if (current) { languages.close(); return }
            if (modelData.here) languages.close(); else languages.waiting = modelData.id
            store.act("/api/language?id=" + modelData.id)
        }
    }
}
