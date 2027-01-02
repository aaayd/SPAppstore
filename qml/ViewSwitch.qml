// SPAppstore - how the apps are listed: as cards, as tiles with their names, or as pictures alone. A round button that shows how it is
// now; tapped, it opens over the filters beside it into a switch with the three signs, and closes again by itself.
import QtQuick 2.0

Item {
    id: views
    property real u: 1
    property string view: "list"
    property real room: 300 * u                   // how wide it gets when it is open
    property bool open: false
    property real out: open ? 1 : 0
    property var all: [["list", "List"], ["names", "Pictures and names"], ["pictures", "Pictures only"]]
    property string wanted: ""                    // tapped just now: the mark goes there first
    property int at: place(wanted !== "" ? wanted : view)
    signal picked(string view)
    Behavior on out { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }

    function place(name) { for (var i = 0; i < all.length; i++) if (all[i][0] === name) return i; return 0 }
    function pick(name) { if (wanted === "") { wanted = name; chosen.start() } }
    // The tiles are made while nothing moves: after the mark is where it goes, and before the switch closes
    Timer { id: chosen; interval: 190; onTriggered: { if (views.wanted !== views.view) views.picked(views.wanted); shut.start() } }
    Timer { id: shut; interval: 1; onTriggered: { views.open = false; views.wanted = "" } }
    Timer { interval: 5000; running: views.open && views.wanted === ""; onTriggered: views.open = false }

    width: 72 * u; height: 72 * u
    Rectangle {
        id: bar
        anchors.right: parent.right; width: views.width + (views.room - views.width) * views.out; height: parent.height; radius: height / 2
        color: paint.card; clip: true
        property real each: views.room / 3
        Rectangle {                               // where it is now
            property real edge: 6 * u
            x: views.at * bar.each + edge; y: edge; width: bar.each - 2 * edge; height: parent.height - 2 * edge; radius: height / 2
            color: paint.tonal; opacity: views.out
            Behavior on x { enabled: views.open; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        }
        Repeater {
            model: 3
            Item {
                property bool now: index === views.at
                property real middle: (bar.width - views.width / 2) * (1 - views.out) + (index + 0.5) * bar.each * views.out
                x: middle - width / 2; width: bar.each; height: views.height; opacity: now ? 1 : views.out
                Image { anchors.centerIn: parent; width: Math.round(36 * u); height: width; smooth: true; sourceSize.width: width; sourceSize.height: width
                        source: paint.icon("icon-view-" + views.all[index][0] + ".png"); scale: sign.pressed ? 0.86 : 1
                        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutQuad } } }
                MouseArea { id: sign; property string label: views.all[index][1]; visible: views.open; anchors.fill: parent; onClicked: views.pick(views.all[index][0]) }
            }
        }
        Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.overTonal; opacity: touch.pressed ? 0.18 : 0; Behavior on opacity { NumberAnimation { duration: 140 } } }
        MouseArea { id: touch; property string label: "Change view"; visible: !views.open; anchors.fill: parent; onClicked: views.open = true }
    }
}
