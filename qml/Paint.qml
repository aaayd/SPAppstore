// SPAppstore - the colours of the whole app: Material Design 3, dark, by the role they play. Change them here only.
// main.qml has the one that every file sees, as "paint". All of them are properties, so the whole screen follows when one changes.
import QtQuick 2.0
import "Material.js" as Table

Item {
    id: self
    visible: false
    // The mood light of the car, 2 to 8 as the unit counts its colours, or 0: then all is as it says below. Green, red and yellow
    // mean something and stay.
    property int mood: 0
    property var usual: null
    onMoodChanged: {
        var i, n = Table.names, to = []
        for (i = 0; i < n.length; i++) to.push(self[n[i]])
        if (!usual) usual = to
        to = Table.moods[mood] || usual
        for (i = 0; i < n.length; i++) self[n[i]] = to[i]
    }

    // over...: what is written on that one. Not "on...", which QML takes for the handler of a signal.
    property string surface: "#131314"            // behind everything
    property string card: "#1e1f20"               // cards and bars
    property string cardOff: "#18191a"            // the card of an app that is not for this unit
    property string dialog: "#282a2c"
    property string raised: "#37393b"             // keys, the off state of a switch
    property string line: "#444746"
    property string off: "#2b2c2e"                // a button that is not active
    property string text: "#e3e3e3"
    property string text2: "#c4c7c5"              // less important text
    property string text3: "#8e918f"
    property string scrim: "#b3000000"            // over the page, behind a dialog

    property string primary: "#a8c7fa"
    property string overPrimary: "#062e6f"
    property string tonal: "#364050"
    property string overTonal: "#d7e3f8"
    property string good: "#6dd58c"
    property string overGood: "#0a3818"
    property string goodCard: "#0f5223"           // the same, quieter: a version that can be updated to
    property string overGoodCard: "#c4eed0"
    property string danger: "#f2b8b5"
    property string overDanger: "#601410"
    property string red: "#c62828"                // the button that removes something
    property string overRed: "#ffffff"

    property string errorCard: "#4a1512"
    property string overErrorCard: "#f9dedc"
    property string warn: "#ffca45"                // the warning sign
    property string warnCard: "#453600"
    property string overWarnCard: "#ffdf99"
    property string infoCard: "#0f3057"
    property string overInfoCard: "#d3e3fd"

    function tone(id) { return Table.tones[(parseInt(id, 16) || 0) % Table.tones.length] }

    // the icons that are pale blue, or of the accent's colour, have another picture with a mood light (tools/make-icons.py)
    function icon(file) {
        if (!Table.moods[mood] || file.substr(0, 5) !== "icon-") return file
        var name = file.slice(5, -4)
        return name === "ring" || name === "turning" ? "icon-" + name + "-" + mood + ".png" : Table.pale.indexOf(name) >= 0 ? "icon-" + name + "-mood.png" : file
    }
}
