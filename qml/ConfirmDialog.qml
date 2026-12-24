// SPAppstore - a question with Cancel and Yes, before anything that changes the unit. Without an action it is
// a message with OK.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: confirm
    visible: false
    color: M.scrim
    property real u: 1
    signal accepted(string action, string doing)
    property string action: ""
    property string doing: ""                          // title for the progress dialog; "" = no dialog
    property string yes: ""                            // the button's word, for what deletes something; "" = Yes
    function ask(title, detail, path, working, word) {
        confirmTitle.text = title; confirmDetail.text = detail; action = path; doing = working ? working : ""; yes = word ? word : ""; visible = true
    }
    MouseArea { anchors.fill: parent }                 // swallow touches behind the box
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; height: confirmBody.height + 150 * u; radius: 28 * u; color: M.dialog
        Column {
            id: confirmBody
            x: 36 * u; y: 32 * u; width: parent.width - 72 * u; spacing: 18 * u
            Text { id: confirmTitle; width: parent.width; wrapMode: Text.WordWrap; color: M.text; font.pixelSize: 34 * u }
            Text { id: confirmDetail; width: parent.width; wrapMode: Text.Wrap; color: M.text2; font.pixelSize: 24 * u }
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
                width: 180 * u; height: 72 * u; kind: confirm.yes !== "" ? "red" : "filled"
                label: confirm.yes !== "" ? confirm.yes : confirm.action !== "" ? "Yes" : "OK"
                onClicked: { confirm.visible = false; if (confirm.action !== "") confirm.accepted(confirm.action, confirm.doing) }
            }
        }
    }
}
