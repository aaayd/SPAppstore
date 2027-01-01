// SPAppstore - a button. It is dimmed, and does nothing, while not active.
import QtQuick 2.0

Rectangle {
    id: button
    property real u: 1
    property string label: ""
    property string icon: ""                       // a picture in place of the label (tools/make-icons.py)
    property bool bare: false                      // what is on it is drawn by the one who uses it; the label only names it
    property string iconOff: ""                    // the one while it is not active; without it the same, paler
    property string kind: "filled"                 // filled: the main thing to do; tonal; info: as the banner of an update; text, icon: no background; good; danger; red: removes something
    property color ink: !active || held ? paint.text3 : kind === "tonal" ? paint.overTonal : kind === "info" ? paint.overInfoCard : kind === "text" ? paint.primary : kind === "icon" ? paint.text2
                        : kind === "good" ? paint.overGood : kind === "danger" ? paint.overDanger : kind === "red" ? paint.overRed : paint.overPrimary
    property real textSize: 26
    property bool active: true
    property bool held: false                      // not now, for a reason that a tap tells: looks as if not active
    property real reach: 0                         // a touch this far beside it is meant for it too
    signal clicked()

    radius: height / 2
    color: kind === "text" || kind === "icon" ? "transparent" : !active || held ? paint.off : kind === "tonal" ? paint.tonal : kind === "info" ? paint.infoCard
           : kind === "good" ? paint.good : kind === "danger" ? paint.danger : kind === "red" ? paint.red : paint.primary
    Rectangle {                                    // under the finger
        anchors.fill: parent; radius: parent.radius; color: button.ink
        opacity: touch.pressed ? 0.18 : 0
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }
    Image { anchors.centerIn: parent; width: Math.round(36 * button.u); height: width; smooth: true; visible: button.icon !== ""
            sourceSize.width: width; sourceSize.height: width       // made smaller once, when it is read: at each drawing it gets pale edges
            source: paint.icon(!button.active && button.iconOff !== "" ? button.iconOff : button.icon); opacity: button.active && !button.held || button.iconOff !== "" ? 1 : 0.4 }
    Text {
        visible: button.icon === "" && !button.bare
        anchors.centerIn: parent; width: Math.min(implicitWidth, parent.width - 24 * button.u); elide: Text.ElideRight
        text: tr(button.label); color: button.ink; font.pixelSize: button.textSize * button.u
    }
    MouseArea {
        id: touch
        property var at: ({ "x": 0, "y": 0 })     // on the screen: the button may move along with a swipe
        anchors.fill: parent; anchors.margins: -button.reach; enabled: button.active
        onPressed: at = mapToItem(null, mouse.x, mouse.y)
        onClicked: {
            var p = mapToItem(null, mouse.x, mouse.y)
            if (Math.abs(p.x - at.x) < 30 * u && Math.abs(p.y - at.y) < 30 * u) button.clicked()     // else it was a swipe
        }
    }
}
