// SPAppstore - shown when main.qml cannot be loaded on this unit (view/main.cpp), so that there is never just a
// black tile: it says so, and can update Homebrew or go back to the version before. It uses no other file and only the plainest items.
import QtQuick 2.0

Item {
    id: plane
    width: 768; height: 1024
    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int touchY: 0
    property int layoutState: 0
    signal fullScreenAsked()

    property int freeY: touchY > safeY && layoutState === 3 ? touchY : safeY
    property string said: "Its screen does not work on this unit. An update can fix that."
    property bool working: false
    property bool installing: false
    property var before: null                     // the version that was kept, if there is one

    function request(method, path, done) {
        var xhr = new XMLHttpRequest()
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== 4) return
            var o = null
            try { o = JSON.parse(xhr.responseText) } catch (e) { o = null }
            done(o)
        }
        xhr.open(method, "http://127.0.0.1:47110" + path)
        xhr.send()
    }
    function start() {
        working = true; installing = false; said = "Looking for an update..."
        request("POST", "/api/refresh", function (r) { look.start() })
    }
    function goBack() {
        working = true; installing = true; said = "Going back to " + before.version + "..."
        request("POST", "/api/previous?id=0x000000C1", function (r) { if (r && !r.ok) stop(r.error); else look.start() })
    }
    Timer {                                       // the service may start later than this screen
        interval: 1500; repeat: true; triggeredOnStart: true; running: plane.before === null
        onTriggered: plane.request("GET", "/api/state", function (s) { if (s && s.update && s.update.previous) plane.before = s.update.previous })
    }
    function stop(text) { look.stop(); working = false; said = text }
    Timer {
        id: look
        interval: 1500; repeat: true
        onTriggered: plane.request("GET", "/api/state", function (s) {
            if (!plane.working) return
            if (!s) { plane.said = "Waiting for Homebrew's service..."; return }
            if (s.job.running) { plane.said = plane.installing ? "Working: " + s.job.phase : "Looking for an update..."; return }
            if (plane.installing) { plane.stop(s.job.error !== "" ? s.job.error : "Done. Close Homebrew and open it again."); return }
            if (!s.update.available) { plane.stop(s.update.error !== "" ? s.update.error : "There is no newer version than " + s.version + " yet."); return }
            plane.installing = true
            plane.request("POST", "/api/selfupdate", function (r) { if (r && !r.ok) plane.stop(r.error) })
        })
    }

    Rectangle {
        x: plane.safeX; y: plane.safeY; color: "#131314"
        width: plane.safeWidth > 0 ? plane.safeWidth : plane.width
        height: plane.safeHeight > 0 ? plane.safeHeight : plane.height
    }
    Column {
        x: plane.safeX + 40; y: plane.freeY + 40; spacing: 24
        width: (plane.safeWidth > 0 ? plane.safeWidth : plane.width) - 80
        Text { text: "Homebrew"; color: "#e3e3e3"; font.pixelSize: 40 }
        Text { objectName: "said"; width: parent.width; wrapMode: Text.WordWrap; text: plane.said; color: "#c4c7c5"; font.pixelSize: 28 }
        Rectangle {
            objectName: "update"
            width: 300; height: 84; radius: 42; color: plane.working ? "#2b2c2e" : "#a8c7fa"
            Text { anchors.centerIn: parent; text: "Update"; color: plane.working ? "#8e918f" : "#062e6f"; font.pixelSize: 28 }
            MouseArea { anchors.fill: parent; onClicked: if (!plane.working) plane.start() }
        }
        Rectangle {
            objectName: "goBack"
            visible: plane.before !== null
            width: 460; height: 84; radius: 42; color: "#2b2c2e"
            Text { anchors.centerIn: parent; text: plane.before ? "Go back to " + plane.before.version : ""; color: plane.working ? "#8e918f" : "#e3e3e3"; font.pixelSize: 28 }
            MouseArea { anchors.fill: parent; onClicked: if (!plane.working) plane.goBack() }
        }
    }
}
