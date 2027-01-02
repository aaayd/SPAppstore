// SPAppstore - the Store's own log files, shown on the screen.
// The files are read straight from the unit's disk, so that works even when the Store service does not
// answer. Saving them to a USB stick is done by the service (core/store/logs.c).
import QtQuick 2.0

Rectangle {
    id: diag
    visible: false
    color: paint.surface

    property real u: 1
    property var store                            // Store.qml: to ask the service
    property bool saving: false
    property string said: ""                      // how the saving went
    property bool saved: false
    property int which: 0
    property string shown: ""
    property string found: ""
    property var files: [
        { "name": "Service", "paths": ["../../data/store.log", "../data/store.log", "file:///HDD3/Qt/0x000000C1/data/store.log"] },
        { "name": "View", "paths": ["../../data/view.log", "../data/view.log", "file:///HDD3/Qt/0x000000C1/data/view.log"] },
        { "name": "Host", "paths": ["file:///Temp/SPAppstore.log", "file:///Temp/SPAppstore_boot.log"] }
    ]

    function open() { said = ""; visible = true; load(which) }

    function save() {
        saving = true; saved = false; said = "Saving..."
        store.request("POST", "/api/logs/save", function (r) {
            saving = false
            saved = !!(r && r.ok)
            said = !r ? "The Store service did not answer. Take a photo of the log instead." : r.ok ? r.said : r.error
        })
    }

    function load(i) {
        which = i
        shown = "reading..."
        found = ""
        attempt(files[i].paths, 0, "")
    }

    // tries each place in turn; shows the end of the first file that has something in it
    function attempt(paths, n, tried) {
        if (n >= paths.length) { shown = "No log found. Looked in:" + tried; return }
        var url = paths[n].indexOf("file:") === 0 ? paths[n] : Qt.resolvedUrl(paths[n])
        var xhr = new XMLHttpRequest()
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== 4) return
            var text = xhr.responseText
            if (text && text.length > 0) {
                var lines = text.split("\n")
                found = url + "  (" + lines.length + " lines, the last " + Math.min(lines.length, 90) + " shown)"
                shown = lines.slice(Math.max(0, lines.length - 90)).join("\n")
                flick.contentY = Math.max(0, logText.height - flick.height)
            } else attempt(paths, n + 1, tried + "\n  " + url)
        }
        try { xhr.open("GET", url); xhr.send() } catch (e) { attempt(paths, n + 1, tried + "\n  " + url + "  (" + e + ")") }
    }

    MouseArea { anchors.fill: parent }                     // nothing behind it can be touched

    Row {
        id: bar
        x: 16 * u; y: 16 * u; spacing: 10 * u
        Repeater {
            model: diag.files
            StoreButton {
                u: diag.u; width: 140 * u; height: 64 * u; textSize: 24
                kind: diag.which === index ? "filled" : "tonal"
                label: modelData.name
                onClicked: diag.load(index)
            }
        }
        StoreButton { u: diag.u; width: 124 * u; height: 64 * u; textSize: 24; kind: "text"; label: "Reload"; onClicked: diag.load(diag.which) }
        StoreButton { u: diag.u; width: 124 * u; height: 64 * u; textSize: 24; kind: "text"; label: "Close"; onClicked: diag.visible = false }
    }
    StoreButton {
        id: saveButton
        u: diag.u
        anchors.top: bar.bottom; anchors.topMargin: 10 * u; x: 16 * u
        width: 260 * u; height: 64 * u
        label: "Save to USB"; textSize: 24
        active: !diag.saving
        onClicked: diag.save()
    }
    Text {
        objectName: "logsSaid"
        anchors.left: saveButton.right; anchors.leftMargin: 14 * u; anchors.right: parent.right; anchors.rightMargin: 16 * u
        anchors.verticalCenter: saveButton.verticalCenter
        wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight; font.pixelSize: 19 * u
        color: diag.saving ? paint.text2 : diag.saved ? paint.good : paint.danger
        text: diag.said; textFormat: Text.PlainText
    }
    Text {
        id: where
        anchors.top: saveButton.bottom; anchors.topMargin: 10 * u; x: 16 * u; width: parent.width - 32 * u
        wrapMode: Text.WrapAnywhere; color: paint.text2; font.pixelSize: 16 * u
        text: "screen: " + Qt.resolvedUrl("main.qml") + (diag.found !== "" ? "\nfile: " + diag.found : "")
    }
    Flickable {
        id: flick
        anchors.top: where.bottom; anchors.topMargin: 10 * u; anchors.bottom: parent.bottom; anchors.bottomMargin: 10 * u
        x: 16 * u; width: parent.width - 32 * u; clip: true
        contentWidth: width; contentHeight: logText.height
        Text {
            id: logText
            width: flick.width; wrapMode: Text.WrapAnywhere
            color: paint.text; font.pixelSize: 17 * u
            text: diag.shown; textFormat: Text.PlainText
        }
    }
}
