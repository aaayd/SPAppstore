// SPAppstore - all there is to know of one app, in the lower part of its card. Only where the settings ask for it.
import QtQuick 2.0
import "Material.js" as M

Column {
    id: details
    property real u: 1
    property var facts: []                        // [name, text]; one after the other they take half the width, or all of it with a third value
    property var lines: pair(facts)

    function pair(list) {
        var out = [], half = null
        for (var i = 0; i < list.length; i++) {
            if (list[i][1] === "" || list[i][1] === undefined || list[i][1] === null) continue        // not known: not shown
            if (list[i][2]) { half = null; out.push([list[i]]); continue }
            if (half) { half.push(list[i]); half = null } else { half = [list[i]]; out.push(half) }
        }
        return out
    }

    spacing: 14 * u
    Rectangle { width: parent.width; height: 1; color: M.line }
    Repeater {
        model: details.lines
        Row {
            id: line
            property var both: modelData
            spacing: 20 * details.u
            Repeater {
                model: line.both
                Column {
                    width: line.both[0][2] ? details.width : (details.width - line.spacing) / 2; spacing: 1 * details.u
                    Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: tr(modelData[0]); color: M.text3; font.pixelSize: 19 * details.u }
                    Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: modelData[1]; color: M.text; font.pixelSize: 21 * details.u }
                }
            }
        }
    }
}
