// SPAppstore - the VBFs on a USB stick: what is in them, and a button to install each.
// The service reads the stick (core/store/usb.c). While none is found this looks again every few seconds.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: dialog
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var usb: store.usb ? store.usb : ({ "stick": false, "looking": false, "look": 0, "more": 0, "files": [] })
    property var files: []
    property string filesKey: ""
    property bool fresh: false                    // what is shown was read since this was opened
    onUsbChanged: {                               // only when it is another list: the rows and their pictures stay
        if (!usb.looking && usb.look !== askedAt) fresh = true
        var k = JSON.stringify(usb.files)
        if (k !== filesKey) { filesKey = k; files = usb.files }
    }
    property real askedAt: 0

    visible: false
    color: M.scrim
    function open() { fresh = false; visible = true; look() }
    function look() { askedAt = usb.look; store.act("/api/usb/look") }
    Timer { interval: 4000; repeat: true; running: dialog.visible && dialog.fresh && dialog.files.length === 0 && !store.busy
            onTriggered: if (!dialog.usb.looking) store.act("/api/usb/look") }

    function about(f) {
        return f.state === "bad" ? f.problem
             : !f.supported ? "Your IHU is not supported for this application"
             : f.state === "foreign" ? "Already on the unit, not installed by Homebrew, which leaves it alone."
             : f.state === "conflict" ? "Conflicts with " + f.conflict + ", which is installed: both have the same ID."
             : f.state === "update" || f.state === "older" ? "Version " + f.installedVersion + " is installed."
             : f.state === "installed" ? "This version is installed." : "Not installed yet."
    }

    MouseArea { anchors.fill: parent; onClicked: dialog.visible = false }
    Rectangle {
        id: box
        anchors.centerIn: parent; width: parent.width - 40 * u; height: parent.height - 40 * u
        radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        Text { id: title; x: 28 * u; y: 32 * u; width: parent.width - 320 * u; elide: Text.ElideRight
               text: "Install from USB"; color: M.text; font.pixelSize: 34 * u }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 24 * u; y: 20 * u; spacing: 10 * u
            StoreButton {
                u: dialog.u
                width: 72 * u; height: 72 * u; kind: "tonal"
                label: "Look again"; icon: "icon-refresh.png"
                active: store.online && !dialog.usb.looking
                onClicked: { dialog.fresh = false; dialog.look() }
            }
            StoreButton {
                u: dialog.u
                width: 150 * u; height: 72 * u; kind: "text"
                label: "Close"
                onClicked: dialog.visible = false
            }
        }
        Text {
            objectName: "usbSaid"
            anchors.top: title.bottom; anchors.topMargin: 44 * u; x: 28 * u; width: parent.width - 56 * u; wrapMode: Text.WordWrap
            visible: !dialog.fresh || dialog.files.length === 0; color: M.text2; font.pixelSize: 26 * u
            text: !dialog.fresh ? "Reading the USB stick..."
                  : !dialog.usb.stick ? "No USB stick found. Plug one in: its .vbf files are listed here after a few seconds."
                                      : "There are no .vbf files on the USB stick. They have to be outside of any folder."
        }
        ListView {
            id: list
            visible: dialog.fresh
            anchors.top: title.bottom; anchors.topMargin: 36 * u; anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u
            x: 20 * u; width: parent.width - 40 * u; clip: true; spacing: 12 * u
            model: dialog.files
            delegate: Rectangle {
                id: row
                property bool usable: modelData.state !== "bad" && modelData.state !== "foreign" && modelData.supported
                width: list.width; height: 160 * u; radius: 24 * u; color: usable ? M.card : "#18191a"
                LetterIcon { u: dialog.u; x: 18 * u; y: 20 * u; picture: store.pictureOf(modelData); name: modelData.name; appId: modelData.id; dim: !row.usable }
                Text { x: 102 * u; y: 12 * u; width: parent.width - 306 * u; elide: Text.ElideRight
                       text: modelData.name; color: row.usable ? M.text : M.text3; font.pixelSize: 29 * u }
                Text { x: 102 * u; y: 52 * u; width: parent.width - 306 * u; elide: Text.ElideMiddle
                       text: (modelData.version !== "" ? modelData.version + "  |  " : "") + store.sizeText(modelData.size) + (modelData.name !== modelData.file ? "  |  " + modelData.file : "")
                       color: row.usable ? M.text2 : "#6b6e6d"; font.pixelSize: 20 * u }
                Text { x: 102 * u; y: 82 * u; width: parent.width - 306 * u; height: 70 * u; wrapMode: Text.WordWrap
                       maximumLineCount: 2; elide: Text.ElideRight
                       text: dialog.about(modelData); color: modelData.state === "bad" ? M.danger : M.text2; font.pixelSize: 21 * u }
                StoreButton {
                    u: dialog.u
                    anchors.right: parent.right; anchors.rightMargin: 16 * u; anchors.verticalCenter: parent.verticalCenter
                    width: 176 * u; height: 72 * u; textSize: 24
                    kind: modelData.state === "update" ? "good" : modelData.state === "available" || modelData.state === "conflict" ? "filled" : "tonal"
                    label: !row.usable ? "Not usable" : modelData.state === "update" ? "Update" : modelData.state === "older" ? "Go back"
                           : modelData.state === "installed" ? (modelData.self ? "Installed" : "Reinstall") : "Install"
                    active: row.usable && store.canRemove && !(modelData.self && modelData.state === "installed")
                    onClicked: store.installUsb(modelData)
                }
            }
            footer: Text { width: list.width; height: dialog.usb.more > 0 ? 60 * u : 0; visible: dialog.usb.more > 0; verticalAlignment: Text.AlignVCenter
                           text: "and " + dialog.usb.more + " more files, which are not shown"; color: M.text2; font.pixelSize: 21 * u }
        }
    }
}
