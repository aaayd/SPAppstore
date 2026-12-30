// SPAppstore - the VBFs on a USB stick, folder by folder: what is in them, and a button to install each.
// The service reads the stick (core/store/usb.c). While none is found this looks again every few seconds.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: dialog
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var usb: store.usb ? store.usb : ({ "stick": false, "looking": false, "look": 0, "more": 0, "dir": "", "folders": [], "files": [] })
    property var files: []                        // the rows: the folders first
    property string filesKey: ""
    property bool fresh: false                    // what is shown was read since this was opened
    onUsbChanged: {                               // only when it is another list: the rows and their pictures stay
        if (!usb.looking && usb.look !== askedAt) fresh = true
        var k = JSON.stringify([usb.dir, usb.folders, usb.files]), moved = usb.dir !== dir
        if (k === filesKey) return
        filesKey = k
        dir = usb.dir
        files = usb.folders.map(function (name, i) {
            return { "n": i, "state": "folder", "name": name, "file": name, "id": "", "version": "", "size": 0, "icon": "", "problem": "", "conflict": "", "supported": true, "self": false }
        }).concat(usb.files)
        if (moved) list.positionViewAtBeginning()
    }
    property string before: ""                    // what the page below said already: no news here, until it is said again
    property string heard: store.notice
    onHeardChanged: before = ""
    property string dir: ""                       // the folder shown, "" for the top
    property real askedAt: 0

    visible: false
    color: M.scrim
    function open() { fresh = false; visible = true; look(); before = store.notice }
    function look(where) { askedAt = usb.look; store.act("/api/usb/look" + (where ? where : "")) }
    function enter(f) { if (!usb.looking) look("?look=" + usb.look + "&open=" + f.n) }
    Timer { interval: 4000; repeat: true; running: dialog.visible && dialog.fresh && dialog.files.length === 0 && !store.busy
            onTriggered: if (!dialog.usb.looking) store.act("/api/usb/look") }

    function about(f) {
        return f.state === "folder" ? "Folder" : f.state === "bad" ? f.problem
             : !f.supported ? "Your IHU is not supported for this application"
             : f.state === "foreign" ? "Already on the unit, not installed by Homebrew, which leaves it alone."
             : f.state === "lost" ? "Already on the unit, but Homebrew has no record of it."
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
        Text { id: title; x: 28 * u; y: 32 * u; width: parent.width - 420 * u; elide: Text.ElideRight
               text: tr("Install from USB"); color: M.text; font.pixelSize: 34 * u }
        Text { objectName: "usbDir"; visible: dialog.dir !== ""; anchors.top: title.bottom; anchors.topMargin: 2 * u; x: 28 * u; width: parent.width - 56 * u; elide: Text.ElideLeft
               text: dialog.dir.split("\\").join(" / "); color: M.primary; font.pixelSize: 22 * u }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 24 * u; y: 20 * u; spacing: 10 * u
            StoreButton {
                u: dialog.u
                visible: dialog.dir !== ""
                width: 120 * u; height: 72 * u; kind: "tonal"
                label: "Back"
                active: store.online && !dialog.usb.looking
                onClicked: dialog.look("?up=1")
            }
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
            text: tr(!dialog.fresh ? "Reading the USB stick..."
                  : dialog.dir !== "" ? "There are no .vbf files and no folders in here."
                  : !dialog.usb.stick ? "No USB stick found. Plug one in: its .vbf files and folders are listed here after a few seconds."
                                      : "There are no .vbf files on the USB stick, and no folders.")
        }
        Item {                                    // what went wrong says so here: the page below is out of sight
            id: trouble
            property bool there: store.notice !== "" && store.notice !== dialog.before
            visible: there
            anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * u; x: 28 * u; width: parent.width - 56 * u; height: there ? troubleText.height + 16 * u : 0
            Text { id: troubleText; objectName: "usbTrouble"; y: 16 * u; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                   text: tr(store.notice); color: M.danger; font.pixelSize: 22 * u }
        }
        ListView {
            id: list
            visible: dialog.fresh
            anchors.top: title.bottom; anchors.topMargin: 36 * u; anchors.bottom: trouble.top
            x: 20 * u; width: parent.width - 40 * u; clip: true; spacing: 12 * u
            model: dialog.files
            delegate: Rectangle {
                id: row
                property bool folder: modelData.state === "folder"
                property bool usable: modelData.state !== "bad" && modelData.state !== "foreign" && modelData.supported
                width: list.width; height: (folder ? 108 : 160) * u; radius: 24 * u; color: usable ? M.card : "#18191a"
                MouseArea { anchors.fill: parent; enabled: row.folder; onClicked: dialog.enter(modelData) }
                Item {                            // a drawn folder
                    visible: row.folder
                    x: 18 * u; y: 20 * u; width: 68 * u; height: 68 * u
                    Rectangle { x: 6 * u; y: 10 * u; width: 28 * u; height: 20 * u; radius: 5 * u; color: M.primary }
                    Rectangle { x: 6 * u; y: 18 * u; width: 56 * u; height: 40 * u; radius: 5 * u; color: M.primary }
                }
                LetterIcon { visible: !row.folder; u: dialog.u; x: 18 * u; y: 20 * u; picture: store.pictureOf(modelData); name: modelData.name; appId: modelData.id; dim: !row.usable }
                Text { x: 102 * u; y: (row.folder ? 34 : 12) * u; width: parent.width - 306 * u; elide: Text.ElideRight
                       text: modelData.name; color: row.usable ? M.text : M.text3; font.pixelSize: 29 * u }
                Text { visible: !row.folder; x: 102 * u; y: 52 * u; width: parent.width - 306 * u; elide: Text.ElideMiddle
                       text: (modelData.version !== "" ? modelData.version + "  |  " : "") + store.sizeText(modelData.size) + (modelData.name !== modelData.file ? "  |  " + modelData.file : "")
                       color: row.usable ? M.text2 : "#6b6e6d"; font.pixelSize: 20 * u }
                Text { visible: !row.folder; x: 102 * u; y: 82 * u; width: parent.width - 306 * u; height: 70 * u; wrapMode: Text.WordWrap
                       maximumLineCount: 2; elide: Text.ElideRight
                       text: tr(dialog.about(modelData)); color: modelData.state === "bad" ? M.danger : M.text2; font.pixelSize: 21 * u }
                StoreButton {
                    u: dialog.u
                    anchors.right: parent.right; anchors.rightMargin: 16 * u; anchors.verticalCenter: parent.verticalCenter
                    width: 176 * u; height: 72 * u; textSize: 24
                    kind: modelData.state === "update" ? "good" : modelData.state === "available" || modelData.state === "conflict" || modelData.state === "lost" ? "filled" : "tonal"
                    label: row.folder ? "Open" : !row.usable ? "Not usable" : modelData.state === "update" ? "Update" : modelData.state === "older" ? "Go back"
                           : modelData.state === "installed" ? (modelData.self ? "Installed" : "Reinstall") : "Install"
                    active: row.folder ? !dialog.usb.looking : row.usable && store.canRemove && !(modelData.self && modelData.state === "installed")
                    onClicked: { if (row.folder) dialog.enter(modelData); else store.installUsb(modelData) }
                }
            }
            footer: Text { width: list.width; height: dialog.usb.more > 0 ? 60 * u : 0; visible: dialog.usb.more > 0; verticalAlignment: Text.AlignVCenter
                           text: tr("and " + dialog.usb.more + " more, which are not shown"); color: M.text2; font.pixelSize: 21 * u }
        }
    }
}
