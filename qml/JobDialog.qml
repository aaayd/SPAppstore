// SPAppstore - the dialog shown while an app is installed, updated or removed:
// what is happening, a spinner, a progress bar, and the outcome at the end.
// QtQuick 2.0 items only (no Canvas, no Shapes), as everything on this screen.
import QtQuick 2.0
import "Phases.js" as Phases

Rectangle {
    id: dlg
    visible: false
    color: paint.scrim

    property real u: 1
    property string title: ""
    property string phase: ""               // the service's word for the current step
    property real done: 0
    property real total: 0                  // bytes of the current step; 0 = not known
    property bool running: false
    property bool selfUpdate: false         // Homebrew itself: the unit closes it on the way
    property bool leaving: false            // Homebrew is being removed: the unit closes it for good
    property bool canCancel: false          // it is still being downloaded
    property bool could: false              // and was so in this job: the place of the button stays
    onCanCancelChanged: if (canCancel) could = true
    signal cancelAsked()
    property bool failed: false
    property bool unknown: false            // it is over, and nobody saw how it went
    property string result: ""              // what is said when it is over

    function start(what) { title = what; phase = "starting"; done = 0; total = 0; failed = false; unknown = false; result = ""; canCancel = false; could = false; running = true; visible = true }
    function finish(text, isError) { result = text; failed = isError; unknown = false; running = false; visible = true }
    function lose(text) { result = text; failed = false; unknown = true; running = false; visible = true }

    MouseArea { anchors.fill: parent }                     // nothing behind the dialog can be touched

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: parent.width - 96 * u; height: body.height + 72 * u
        radius: 28 * u; color: paint.dialog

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
                                    color: paint.primary; opacity: 0.15 + 0.85 * index / 11
                                }
                            }
                        }
                        NumberAnimation on rotation { from: 0; to: 360; duration: 1100; loops: Animation.Infinite; running: dlg.visible && dlg.running }
                    }
                    Rectangle {
                        anchors.fill: parent; radius: width / 2
                        visible: !dlg.running
                        color: dlg.unknown ? paint.text2 : dlg.failed ? paint.danger : paint.good
                        Item {                             // the tick: two bars
                            visible: !dlg.failed && !dlg.unknown
                            anchors.centerIn: parent; width: 44 * u; height: 44 * u; rotation: 45
                            Rectangle { x: 26 * u; y: 2 * u; width: 8 * u; height: 38 * u; radius: 4 * u; color: paint.overGood }
                            Rectangle { x: 10 * u; y: 32 * u; width: 24 * u; height: 8 * u; radius: 4 * u; color: paint.overGood }
                        }
                        Text { visible: dlg.failed; anchors.centerIn: parent; text: "!"; color: paint.overDanger; font.pixelSize: 54 * u; font.bold: true }
                        Text { visible: dlg.unknown; anchors.centerIn: parent; text: "?"; color: paint.dialog; font.pixelSize: 54 * u; font.bold: true }
                    }
                }

                Column {
                    width: parent.width - badge.width - 24 * u; spacing: 8 * u
                    anchors.verticalCenter: parent.verticalCenter
                    Text { width: parent.width; wrapMode: Text.WordWrap; color: paint.text; font.pixelSize: 34 * u
                           textFormat: Text.PlainText; text: dlg.unknown ? tr(dlg.title) + ": " + tr("result not seen") : tr(dlg.title) }
                    Text { width: parent.width; elide: Text.ElideRight; color: paint.text2; font.pixelSize: 24 * u
                           visible: dlg.running; text: tr(Phases.text(dlg.phase, dlg.done, dlg.total)) }
                }
            }

            // ---- progress: a filling bar when the size is known, a moving one when not ----
            Item {
                width: parent.width; height: 44 * u
                visible: dlg.running
                Rectangle {
                    id: track
                    width: parent.width - 96 * u; height: 10 * u; radius: 5 * u; color: paint.line
                    anchors.verticalCenter: parent.verticalCenter; clip: true
                    Rectangle {
                        visible: dlg.total > 0
                        height: parent.height; radius: 5 * u; color: paint.primary
                        width: Math.max(parent.height, parent.width * Math.min(1, dlg.total > 0 ? dlg.done / dlg.total : 0))
                        Behavior on width { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
                    }
                    Rectangle {
                        id: runner
                        visible: dlg.total <= 0
                        width: parent.width * 0.3; height: parent.height; radius: 5 * u; color: paint.primary
                        SequentialAnimation on x {
                            running: dlg.visible && dlg.running && dlg.total <= 0; loops: Animation.Infinite
                            NumberAnimation { from: -runner.width; to: track.width; duration: 1200; easing.type: Easing.InOutQuad }
                        }
                    }
                }
                Text {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    color: paint.text; font.pixelSize: 26 * u
                    text: dlg.total > 0 ? Math.floor(Math.min(1, dlg.done / dlg.total) * 100) + "%" : ""
                }
            }
            Text {
                width: parent.width; visible: dlg.running; wrapMode: Text.WordWrap; color: paint.text3; font.pixelSize: 20 * u
                text: tr(dlg.selfUpdate && dlg.phase === "handing over" ? "Homebrew closes now. Open it again in a moment."
                    : dlg.leaving ? "Homebrew closes by itself. If this stays for more than a minute, restart the unit and look whether it is gone."
                                                                    : "Keep the unit on until this is finished.")
            }

            StoreButton {
                u: dlg.u
                visible: dlg.running && dlg.could; opacity: dlg.canCancel ? 1 : 0; active: dlg.canCancel
                Behavior on opacity { NumberAnimation { duration: 180 } }
                anchors.right: parent.right
                width: 180 * u; height: 72 * u; kind: "tonal"
                label: "Cancel"
                onClicked: { dlg.canCancel = false; dlg.cancelAsked() }
            }

            // ---- the outcome ----
            Text {
                width: parent.width; visible: !dlg.running; wrapMode: Text.WordWrap
                color: dlg.failed ? paint.danger : paint.text2; font.pixelSize: 24 * u
                textFormat: Text.PlainText; text: tr(dlg.result)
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
