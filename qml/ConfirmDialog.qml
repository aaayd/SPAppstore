// SPAppstore - a question with Cancel and Yes, before anything that changes the unit. Without an action it is
// a message with OK.
import QtQuick 2.0

Rectangle {
    id: confirm
    visible: false
    color: paint.scrim
    property real u: 1
    signal accepted(string action, string doing)
    property string action: ""
    property string doing: ""                          // title for the progress dialog; "" = no dialog
    property string yes: ""                            // the button's word, for what deletes something; "" = Yes
    property string never: ""                          // what to ask of the service when "Don't show again" is ticked; "" = no such box
    property bool ticked: false
    function ask(title, detail, path, working, word, unasked) {
        never = unasked ? unasked : ""; ticked = false
        confirmTitle.said = title; confirmDetail.said = detail; action = path; doing = working ? working : ""; yes = word ? word : ""; visible = true
    }
    MouseArea { anchors.fill: parent }                 // swallow touches behind the box
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; height: confirmBody.height + 150 * u; radius: 28 * u; color: paint.dialog
        Column {
            id: confirmBody
            x: 36 * u; y: 32 * u; width: parent.width - 72 * u; spacing: 18 * u
            Text { id: confirmTitle; property string said: ""; text: tr(said); textFormat: Text.PlainText; width: parent.width; wrapMode: Text.WordWrap; color: paint.text; font.pixelSize: 34 * u }
            Text { id: confirmDetail; property string said: ""; text: tr(said); textFormat: Text.PlainText; width: parent.width; wrapMode: Text.Wrap; color: paint.text2; font.pixelSize: 24 * u }
            Item {
                property string label: "Don't show again"
                visible: confirm.never !== ""
                width: neverText.x + neverText.width + 16 * u; height: 64 * u
                Rectangle {
                    objectName: "neverBox"
                    property bool on: confirm.ticked
                    anchors.verticalCenter: parent.verticalCenter; width: 36 * u; height: 36 * u; radius: 6 * u
                    color: on ? paint.primary : "transparent"; border.color: paint.text2; border.width: on ? 0 : 3 * u
                    Image { anchors.centerIn: parent; width: 30 * u; height: 30 * u; smooth: true; visible: confirm.ticked; source: paint.icon("icon-check.png") }
                }
                Text { id: neverText; x: 54 * u; anchors.verticalCenter: parent.verticalCenter; text: tr(parent.label); color: paint.text; font.pixelSize: 24 * u }
                MouseArea { anchors.fill: parent; onClicked: confirm.ticked = !confirm.ticked }
            }
        }
        Row {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 26 * u; anchors.right: parent.right; anchors.rightMargin: 30 * u; spacing: 12 * u
            StoreButton {
                u: confirm.u
                visible: confirm.action !== ""
                width: 180 * u; height: 72 * u; kind: "text"
                label: "Cancel"
                onClicked: confirm.visible = false
            }
            StoreButton {
                u: confirm.u
                width: 180 * u; height: 72 * u; kind: confirm.yes === "Clear" || confirm.yes === "Remove" || confirm.yes === "Reset" ? "red" : "filled"      // red: something goes
                label: confirm.yes !== "" ? confirm.yes : confirm.action !== "" ? "Yes" : "OK"
                onClicked: { confirm.visible = false; if (confirm.action !== "") confirm.accepted(confirm.action, confirm.doing) }
            }
        }
    }
}
