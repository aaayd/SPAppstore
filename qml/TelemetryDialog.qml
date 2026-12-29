// SPAppstore - "Help Us Help You": asked once and never again, whatever the answer is; the settings have a switch for it. The
// info page opens it to share them again.
// It shows the very text that is sent (core/store/telemetry.c). Nothing is sent before the user presses Share.
// The service is told as soon as the question is there, so that it does not come again if there is never an answer. The unit
// and the car are only read for the report when the user wants to see it, or shares it: a no needs nothing of that.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: share
    objectName: "telemetryPage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var t: store.telemetry
    property bool open: false                     // the report itself is shown, not what it is about
    property bool asking: true                    // the question; else it was opened from the settings only to look

    visible: false
    color: M.scrim
    property bool again: false                    // they were shared before, with another version
    function ask() { asking = true; again = false; open = false; show(); store.request("POST", "/api/telemetry/asked", function (r) {}) }
    function askAgain() { asking = true; again = true; open = false; show() }
    function look() { asking = false; again = false; open = true; show(); read() }
    function show() { flick.contentY = 0; visible = true }
    function read() { store.request("POST", "/api/telemetry/look", function (r) { store.poll() }) }
    function answer(on) {
        visible = false
        // when the state after it is there; an error is said already
        if (!again || on) store.act(again ? "/api/telemetry/again" : "/api/telemetry?on=" + (on ? "1" : "0"), function () { if (on && store.notice === "") store.shareTold = 0 })
    }

    // the report as lines that can be read; it is the same text, only spread out
    function lines(report) {
        if (report === "") return "Reading..."
        try { return JSON.stringify(JSON.parse(report), null, 2) } catch (e) { return report }
    }

    MouseArea { anchors.fill: parent }            // a touch beside the box is no answer
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; radius: 28 * u; color: M.dialog
        height: Math.min(parent.height - 24 * u, flick.y + body.height + 20 * u + buttons.height + 24 * u)
        Text {
            id: title
            x: 32 * u; y: (store.widget ? 14 : 28) * u; width: parent.width - 64 * u; wrapMode: Text.WordWrap
            text: tr(share.open ? "What is sent" : share.again ? "Share car metrics again?" : "Help Us Help You"); color: M.text; font.pixelSize: 34 * u
        }
        Rectangle {                               // there is more than fits
            visible: flick.contentHeight > flick.height + 1
            anchors.right: parent.right; anchors.rightMargin: 10 * u; width: 6 * u; radius: 3 * u; color: M.line
            height: flick.height * flick.height / Math.max(1, flick.contentHeight)
            y: flick.y + (flick.height - height) * Math.max(0, Math.min(1, flick.contentY / Math.max(1, flick.contentHeight - flick.height)))
        }
        Flickable {
            id: flick
            anchors.top: title.bottom; anchors.topMargin: (store.widget ? 8 : 16) * u; anchors.bottom: buttons.top; anchors.bottomMargin: 20 * u
            x: 32 * u; width: parent.width - 64 * u; clip: true
            contentWidth: width; contentHeight: body.height; boundsBehavior: Flickable.StopAtBounds
            Text {
                id: body
                objectName: "telemetryText"
                width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: M.text2; font.pixelSize: (share.open ? 22 : 24) * u
                text: share.open ? share.lines(share.t ? share.t.report : "")
                                   + tr("\n\nThe model year is worked out in the car from the VIN. The VIN itself is never sent.\n\nWhat each line means: github.com/aaayd/SPAppstore, docs/telemetry.md")
                    : tr((share.again ? "You have shared them before, with another version of Homebrew. This sends them once more."
                       : "Would you share some information about your hardware? It helps us understand which cars Homebrew runs on, and make it better.\n\n"
                         + "It is sent once, and again only if we change what we ask for. Never your VIN, your location or anything that names you.\n\n"
                         + "You can change your mind in the settings at any time.")
                      + (share.t && share.t.preview ? "\n\nThis test version sends nothing yet. You can see what it would send." : ""))
            }
        }
        Item {
            id: buttons
            x: 24 * u; width: parent.width - 48 * u; height: 72 * u
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u
            StoreButton {
                u: share.u
                visible: share.asking
                width: 250 * u; height: 72 * u; kind: "text"
                label: share.open ? "Back" : "See what is sent"
                onClicked: { share.open = !share.open; flick.contentY = 0; if (share.open) share.read() }
            }
            StoreButton {
                u: share.u
                visible: share.asking
                anchors.right: yes.left; anchors.rightMargin: 12 * u; width: 170 * u; height: 72 * u; kind: "text"
                label: share.again ? "Cancel" : "No thanks"
                onClicked: share.answer(false)
            }
            StoreButton {
                id: yes
                u: share.u
                anchors.right: parent.right; width: 150 * u; height: 72 * u; kind: share.asking ? "filled" : "text"
                label: share.asking ? "Share" : "Close"
                onClicked: { if (share.asking) share.answer(true); else share.visible = false }
            }
        }
    }
}
