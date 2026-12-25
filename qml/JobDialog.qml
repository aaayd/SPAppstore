// SPAppstore - the dialog shown while an app is installed, updated or removed:
// what is happening, a spinner, a progress bar, and the outcome at the end.
// QtQuick 2.0 items only (no Canvas, no Shapes), as everything on this screen.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: dlg
    visible: false
    color: M.scrim

    property real u: 1
    property string title: ""
    property string phase: ""               // the service's word for the current step
    property real done: 0
    property real total: 0                  // bytes of the current step; 0 = not known
    property bool running: false
    property bool selfUpdate: false         // Homebrew itself: the unit closes it on the way
    property bool failed: false
    property string result: ""              // what is said when it is over

    function start(what) { title = what; phase = "starting"; done = 0; total = 0; failed = false; result = ""; running = true; visible = true }
    function finish(text, isError) { result = text; failed = isError; running = false; visible = true }

    function sizeText(n) {
        if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB"
        return Math.max(1, Math.round(n / 1024)) + " kB"
    }
    function phaseText() {
        var p = phase === "downloading" ? "Downloading" : phase === "verifying" ? "Checking the download"
              : phase === "reading" ? "Reading and checking the file" : phase === "keeping" ? "Keeping the installed version"
              : phase === "unpacking" ? "Unpacking" : phase === "installing" ? "Putting it into place"
              : phase === "handing over" ? "The unit is installing it"
              : phase === "removing" ? "Uninstalling" : "Starting"
        if (total > 0 && (phase === "downloading" || phase === "reading" || phase === "unpacking")) p += "  " + sizeText(done) + " of " + sizeText(total)
        return p
    }

    MouseArea { anchors.fill: parent }                     // nothing behind the dialog can be touched

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: parent.width - 96 * u; height: body.height + 72 * u
        radius: 28 * u; color: M.dialog

        Column {
            id: body
            x: 36 * u; y: 36 * u; width: parent.width - 72 * u; spacing: 26 * u

            Row {
                width: parent.width; spacing: 24 * u

                // ---- spinner while it runs, then a tick or an exclamation mark ----
                Item {
                    id: badge
                    width: 84 * u; height: 84 * u
                    Item {
                        id: spinner
                        anchors.fill: parent
                        visible: dlg.running
                        Repeater {
                            model: 12
                            Item {                         // one spoke: a dot at the rim, fading round the circle
                                width: spinner.width; height: spinner.height
                                rotation: index * 30
                                Rectangle {
                                    width: 11 * u; height: 11 * u; radius: 6 * u
                                    anchors.horizontalCenter: parent.horizontalCenter; y: 3 * u
                                    color: M.primary; opacity: 0.15 + 0.85 * index / 11
                                }
                            }
                        }
                        NumberAnimation on rotation { from: 0; to: 360; duration: 1100; loops: Animation.Infinite; running: dlg.visible && dlg.running }
                    }
                    Rectangle {
                        anchors.fill: parent; radius: width / 2
                        visible: !dlg.running
                        color: dlg.failed ? M.danger : M.good
                        Item {                             // the tick: two bars
                            visible: !dlg.failed
                            anchors.centerIn: parent; width: 44 * u; height: 44 * u; rotation: 45
                            Rectangle { x: 26 * u; y: 2 * u; width: 8 * u; height: 38 * u; radius: 4 * u; color: M.onGood }
                            Rectangle { x: 10 * u; y: 32 * u; width: 24 * u; height: 8 * u; radius: 4 * u; color: M.onGood }
                        }
                        Text { visible: dlg.failed; anchors.centerIn: parent; text: "!"; color: M.onDanger; font.pixelSize: 54 * u; font.bold: true }
                    }
                }

                Column {
                    width: parent.width - badge.width - 24 * u; spacing: 8 * u
                    anchors.verticalCenter: parent.verticalCenter
                    Text { width: parent.width; wrapMode: Text.WordWrap; color: M.text; font.pixelSize: 34 * u
                           text: dlg.title }
                    Text { width: parent.width; elide: Text.ElideRight; color: M.text2; font.pixelSize: 24 * u
                           visible: dlg.running; text: dlg.phaseText() }
                }
            }

            // ---- progress: a filling bar when the size is known, a moving one when not ----
            Item {
                width: parent.width; height: 44 * u
                visible: dlg.running
                Rectangle {
                    id: track
                    width: parent.width - 96 * u; height: 10 * u; radius: 5 * u; color: M.line
                    anchors.verticalCenter: parent.verticalCenter; clip: true
                    Rectangle {
                        visible: dlg.total > 0
                        height: parent.height; radius: 5 * u; color: M.primary
                        width: Math.max(parent.height, parent.width * Math.min(1, dlg.total > 0 ? dlg.done / dlg.total : 0))
                        Behavior on width { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
                    }
                    Rectangle {
                        id: runner
                        visible: dlg.total <= 0
                        width: parent.width * 0.3; height: parent.height; radius: 5 * u; color: M.primary
                        SequentialAnimation on x {
                            running: dlg.visible && dlg.running && dlg.total <= 0; loops: Animation.Infinite
                            NumberAnimation { from: -runner.width; to: track.width; duration: 1200; easing.type: Easing.InOutQuad }
                        }
                    }
                }
                Text {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    color: M.text; font.pixelSize: 26 * u
                    text: dlg.total > 0 ? Math.floor(Math.min(1, dlg.done / dlg.total) * 100) + "%" : ""
                }
            }
            Text {
                width: parent.width; visible: dlg.running; wrapMode: Text.WordWrap; color: M.text3; font.pixelSize: 20 * u
                text: dlg.selfUpdate && dlg.phase === "handing over" ? "Homebrew closes now. Open it again in a moment."
                                                                    : "Keep the unit on until this is finished."
            }

            // ---- the outcome ----
            Text {
                width: parent.width; visible: !dlg.running; wrapMode: Text.WordWrap
                color: dlg.failed ? M.danger : M.text2; font.pixelSize: 24 * u
                text: dlg.result
            }
            StoreButton {
                u: dlg.u
                visible: !dlg.running
                anchors.right: parent.right
                width: 180 * u; height: 72 * u
                label: "OK"
                onClicked: dlg.visible = false
            }
        }
    }
}
