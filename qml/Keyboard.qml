// SPAppstore - an on-screen keyboard for typing a repository address, or words to search for.
// Drawn in QML so it does not depend on any input method on the unit.
import QtQuick 2.0

Rectangle {
    id: kb
    visible: false
    color: "#f2" + paint.surface.slice(1)

    property real u: 1
    property string text: ""
    property bool shift: false
    property string error: ""                 // why the last address was refused
    property int editIndex: -1                // the repository being corrected, -1 for a new one
    property bool searching: false            // words: a space bar in place of the parts of an address
    property int minimumLength: 3
    property string about: "Type a GitHub repository as user/repo. That is all it needs: the Store finds the app list in it. A github.com link or any other web address (example.org/apps) works too."
    signal accepted(string text)

    function open() { text = ""; error = ""; editIndex = -1; shift = false; visible = true }
    function edit(index, address) { text = address; error = ""; editIndex = index; shift = false; visible = true }
    function refuse(why) { error = why; visible = true }      // back on screen with the text still there
    function press(k) {
        if (k === "DEL") text = text.slice(0, -1)
        else if (k === "CLEAR") text = ""
        else if (k === "SHIFT") shift = !shift
        else if (text.length < 280) { text += (shift && k.length === 1) ? k.toUpperCase() : k; shift = false }
    }

    MouseArea { anchors.fill: parent }                     // swallow touches behind the keyboard

    Column {
        anchors.bottom: parent.bottom; anchors.bottomMargin: 20 * u
        x: 12 * u; width: parent.width - 24 * u; spacing: 12 * u

        Text { width: parent.width; wrapMode: Text.WordWrap; color: paint.text2; font.pixelSize: 24 * u
               text: tr(kb.about) }
        Text { visible: kb.error !== ""; width: parent.width; wrapMode: Text.WordWrap; color: paint.danger; font.pixelSize: 24 * u
               text: tr(kb.error) }
        Rectangle {
            width: parent.width; height: 84 * u; radius: 16 * u; color: paint.card; border.color: paint.primary; border.width: 2
            Text { x: 14 * u; width: parent.width - 28 * u; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideLeft
                   horizontalAlignment: Text.AlignLeft; text: kb.text + "|"; color: paint.text; font.pixelSize: 26 * u }
        }
        Row {
            visible: !kb.searching
            spacing: 8 * u
            Repeater {
                model: ["https://", "github.com/", ".github.io/", ".com", ".org"]
                Rectangle {
                    width: (kb.width - 24 * u - 4 * 8 * u) / 5; height: 60 * u; radius: 16 * u; color: paint.tonal
                    Text { anchors.centerIn: parent; text: modelData; color: paint.text; font.pixelSize: 20 * u }
                    MouseArea { anchors.fill: parent; onClicked: kb.press(modelData) }
                }
            }
        }
        Repeater {
            model: kb.searching ?
                   [["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
                    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
                    ["a", "s", "d", "f", "g", "h", "j", "k", "l", "-"],
                    ["/", "z", "x", "c", "v", "b", "n", "m", ".", "DEL"],
                    ["CLEAR", " "]] :
                   [["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
                    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
                    ["a", "s", "d", "f", "g", "h", "j", "k", "l", "-"],
                    ["SHIFT", "z", "x", "c", "v", "b", "n", "m", "_", "DEL"],
                    ["/", ".", ":", "~", "?", "=", "&", "%", "+", "@"]]
            Row {
                property var keys: modelData
                spacing: 6 * u
                Repeater {
                    model: parent.keys
                    Rectangle {
                        property real one: (kb.width - 24 * u - 9 * 6 * u) / 10
                        property string label: modelData === " " ? "Space" : modelData
                        width: modelData === " " ? 8 * one + 7 * 6 * u : modelData === "CLEAR" ? 2 * one + 6 * u : one; height: 78 * u; radius: 16 * u
                        color: (modelData === "SHIFT" && kb.shift) ? paint.tonal : paint.raised
                        Text { anchors.centerIn: parent; color: "white"; font.pixelSize: (text.length > 1 ? 20 : 30) * u
                               text: modelData === " " ? tr("Space") : modelData === "CLEAR" ? tr("Clear") :
                                     modelData === "DEL" ? "⌫" : modelData === "SHIFT" ? "⇧" :
                                     kb.shift ? modelData.toUpperCase() : modelData }
                        MouseArea { anchors.fill: parent; onClicked: kb.press(modelData) }
                    }
                }
            }
        }
        Row {
            spacing: 12 * u
            StoreButton {
                u: kb.u; kind: "tonal"
                width: (kb.width - 24 * u - 12 * u) / 2; height: 80 * u
                label: "Cancel"
                onClicked: kb.visible = false
            }
            StoreButton {
                u: kb.u
                width: (kb.width - 24 * u - 12 * u) / 2; height: 80 * u
                active: kb.searching || kb.text.length >= kb.minimumLength
                label: kb.searching ? "Search" : kb.editIndex >= 0 ? "Save" : "Add"
                onClicked: { kb.visible = false; kb.accepted(kb.text) }
            }
        }
    }
}
