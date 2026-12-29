// SPAppstore - the apps as tiles (AppTile.qml): what the Apps section shows instead of its cards when that is chosen (ViewSwitch.qml).
// A list whose rows have several tiles each: so it scrolls, folds the bar away and turns the page as every other list here does.
// (GridView was never looked up in the units' Qt.)
import QtQuick 2.0

SwipeList {
    id: grid
    signal sourcesAsked(var offer)
    property var offers: []
    property var keyOfApp: null
    property bool names: true
    property int across: Math.max(3, Math.floor((width + gap) / ((names ? 160 : 130) * u + gap)))
    property real gap: Math.round(12 * u)
    property real cell: (width - (across - 1) * gap) / across
    property real face: 2 * Math.round(62 * u)    // the picture
    property real rim: Math.round(12 * u)         // above it, for the cross on its corner
    property real arrive: 1                       // how far the tiles are in, from the first to the last
    NumberAnimation { id: arriving; target: grid; property: "arrive"; from: 0; to: 1; duration: 420 }
    function enter() { arriving.restart() }

    function lines(all, n) {
        var out = []
        for (var i = 0; i < all.length; i += n) out.push(all.slice(i, i + n))
        return out
    }
    rows: lines(offers, across)
    keyOf: function (line) { return line.map(keyOfApp).join("|") }
    spacing: Math.round((names ? 10 : 14) * u)
    delegate: Item {
        id: line
        property var one: grid.now(index, modelData)
        property int first: index * grid.across
        x: grid.rowX; width: grid.width; height: grid.rim + grid.face + (grid.names ? Math.round(40 * u) : 0)
        Repeater {
            model: line.one.length
            AppTile {
                store: grid.store; offer: line.one[index]; named: grid.names; face: grid.face; rim: grid.rim
                x: Math.round(index * (grid.cell + grid.gap)); width: grid.cell; height: line.height
                way: grid.arrive >= 1 ? 1 : Math.max(0, Math.min(1, grid.arrive * 2 - Math.min(1, (line.first + index) / 24)))
                onSourcesAsked: grid.sourcesAsked(offer)
            }
        }
    }
}
