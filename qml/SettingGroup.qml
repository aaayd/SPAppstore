// SPAppstore - a group of SettingsPage: its name, and a card with the lines that belong together.
import QtQuick 2.0
import "Material.js" as M

Column {
    id: group
    property real u: 1
    property string title: ""
    default property alias rows: list.data

    width: parent.width; spacing: 10 * u
    Text { x: 24 * u; text: tr(group.title); color: M.primary; font.pixelSize: 24 * u }
    Rectangle {
        width: parent.width; height: list.height + 16 * u; radius: 24 * u; color: M.card
        Column { id: list; y: 8 * u; width: parent.width }
    }
}
