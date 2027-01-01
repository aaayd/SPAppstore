// SPAppstore - a line of SettingsPage with a slider, which has a step for each of "names". It tells its choice when the finger is lifted, not on the way.
import QtQuick 2.0

Item {
    id: row
    property real u: 1
    property string title: ""
    property string about: ""
    property int value: 0                         // what is kept
    property var names: []
    property int most: Math.max(1, names.length - 1)
    property bool active: true
    property int going: -1                        // where the finger is, and until the choice is kept; -1: nowhere
    property int now: going >= 0 ? going : value
    signal picked(int step)
    onValueChanged: if (!touch.pressed) going = -1

    width: parent ? parent.width : 0
    height: words.height + 104 * u
    Column {
        id: words
        x: 24 * u; y: 14 * u; width: parent.width - 200 * u; spacing: 4 * u
        Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: tr(row.title); color: row.active ? paint.text : paint.text3; font.pixelSize: 26 * u }
        Text { width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: tr(row.about); color: paint.text2; font.pixelSize: 21 * u }
    }
    Text {
        anchors.right: parent.right; anchors.rightMargin: 28 * u; anchors.verticalCenter: words.verticalCenter
        text: row.names[row.now] ? tr(row.names[row.now]) : ""; color: paint.primary; font.pixelSize: 26 * u
    }
    Item {
        id: track
        property real part: row.now / row.most
        x: 44 * u; width: parent.width - 88 * u; height: 72 * u; anchors.bottom: parent.bottom; anchors.bottomMargin: 8 * u
        opacity: row.active ? 1 : 0.55
        Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 8 * u; radius: 4 * u; color: paint.line }
        Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width * track.part; height: 8 * u; radius: 4 * u; color: paint.primary }
        Repeater {                                // where it can stand
            model: row.most + 1
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                x: track.width * index / row.most - width / 2; width: 16 * u; height: 16 * u; radius: 8 * u
                color: index <= row.now ? paint.primary : paint.text3
            }
        }
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            x: track.width * track.part - width / 2; width: (touch.pressed ? 48 : 40) * u; height: width; radius: width / 2; color: paint.primary
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }
    MouseArea {
        id: touch
        objectName: "sliderTouch"
        anchors.fill: track; anchors.leftMargin: -44 * u; anchors.rightMargin: -44 * u
        enabled: row.active; preventStealing: true        // the page does not scroll away with it
        function at(x) { row.going = Math.max(0, Math.min(row.most, Math.round((x - 44 * u) / track.width * row.most))) }
        onPressed: { settle.stop(); at(mouse.x) }
        onPositionChanged: if (pressed) at(mouse.x)
        onReleased: { at(mouse.x); if (row.going === row.value) row.going = -1; else { settle.restart(); row.picked(row.going) } }
        onCanceled: row.going = -1
    }
    Timer { id: settle; interval: 4000; onTriggered: row.going = -1 }      // it was not kept
}
