// SPAppstore - shown when the screen's own files are not all on the unit, which is what an installation that was interrupted
// leaves. It cannot be one of those files, so it is inside the program (build.py, view/main.cpp). It uses no other file:
// build.py puts its version and the translations (view/unfinished-words.json) into the two lines below.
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
    property int there: 0
    property int total: 0                                // the files of the screen, as main.cpp counts them
    signal fullScreenAsked()

    property string version: "$VERSION"
    property var words: ({})
    // what the unit says that it speaks, as in Store.qml and Words.js; the service cannot tell without the files
    property var spoken: { var l = [], q; try { q = Qt.locale(); if (q.uiLanguages) l = l.concat([].slice.call(q.uiLanguages)); if (q.name) l.push(q.name) } catch (e) {} return l }
    property string language: {
        for (var i = 0; i < spoken.length; i++) {
            var name = String(spoken[i]).replace(/_/g, "-").toLowerCase(), first = name.split("-")[0]
            if (first === "en") return ""
            if (first === "zh") first = /^zh-(hant|tw|hk|mo)/.test(name) ? "zh-hant" : "zh-hans"
            for (var id in words) if (id.toLowerCase() === name || id.toLowerCase() === first || id === "nb" && (first === "no" || first === "nn")) return id
        }
        return ""
    }
    function tr(text) { return words[language] && words[language][text] || text }

    property int freeY: touchY > safeY && layoutState === 3 ? touchY : safeY
    property int roomX: safeWidth > 0 ? safeWidth : width
    property int roomY: (safeHeight > 0 ? safeHeight : height) - (freeY - safeY)

    Rectangle {
        x: plane.safeX; y: plane.safeY; color: "#131314"
        width: plane.roomX
        height: plane.safeHeight > 0 ? plane.safeHeight : plane.height
    }
    Flickable {
        x: plane.safeX + 40; y: plane.freeY; clip: true
        width: plane.roomX - 80; height: plane.roomY
        contentHeight: page.height + 80
        Column {
            id: page
            objectName: "page"
            y: 40; spacing: 20; width: parent.width
            Text { width: parent.width; wrapMode: Text.WordWrap; text: plane.tr("Homebrew is not completely installed"); color: "#e3e3e3"; font.pixelSize: 36 }
            Rectangle {
                visible: plane.total > 0; width: parent.width; height: 12; radius: 6; color: "#444746"
                Rectangle { height: 12; radius: 6; color: "#a8c7fa"; width: plane.total > 0 ? parent.width * plane.there / plane.total : 0 }
            }
            Text {
                visible: plane.total > 0; width: parent.width; wrapMode: Text.WordWrap; color: "#e3e3e3"; font.pixelSize: 26
                text: plane.tr("%1 of %2 files are there. While this number grows, the car is still installing: just wait. Homebrew then opens by itself.").replace("%1", plane.there).replace("%2", plane.total)
            }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; color: "#c4c7c5"; font.pixelSize: 26
                text: plane.tr("Some of its files are missing. The installation was probably interrupted before its end. To put it right:")
            }
            Repeater {
                model: [
                    "On a computer, put only this file on a USB stick (FAT32): %1, or that of a newer version. It is at %2",
                    "Put the stick in and accept the update. Pull the screen down and wait until nothing is installing any more, also if the message at the top is gone.",
                    "Leave the stick in, lock the car and wait 10 minutes.",
                    "Open Homebrew and wait a minute. If this page is still there, lock the car for 10 minutes once more, then open it again."
                ]
                Row {
                    width: page.width; spacing: 16
                    Text { width: 32; text: (index + 1) + "."; color: "#a8c7fa"; font.pixelSize: 26 }
                    Text { width: parent.width - 48; wrapMode: Text.Wrap; text: plane.tr(modelData).replace("%1", "Homebrew_v" + plane.version + "_update.vbf").replace("%2", "github.com/aaayd/SPAppstore/releases"); color: "#e3e3e3"; font.pixelSize: 26 }
                }
            }
            Text { width: parent.width; wrapMode: Text.WordWrap; text: plane.tr("Please do not uninstall Homebrew: the car may refuse the same version afterwards."); color: "#c4c7c5"; font.pixelSize: 26 }
        }
    }
}
