// SPAppstore - shown when the screen's own files are not all on the unit, which is what an installation that was interrupted
// leaves. It cannot be one of those files, so it is inside the program (build.py, view/main.cpp). It uses no other file.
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
            Text { width: parent.width; wrapMode: Text.WordWrap; text: "Homebrew is not completely installed"; color: "#e3e3e3"; font.pixelSize: 36 }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; color: "#c4c7c5"; font.pixelSize: 26
                text: "Some of its files are missing. The installation was probably interrupted before its end. To put it right:"
            }
            Repeater {
                model: [
                    "On a computer, put only this file on a USB stick (FAT32): Homebrew_v$VERSION_update.vbf, or that of a newer version. It is at github.com/aaayd/SPAppstore/releases",
                    "Put the stick in and accept the update. Pull the screen down and wait until nothing is installing any more, also if the message at the top is gone.",
                    "Leave the stick in, lock the car and wait 10 minutes.",
                    "Open Homebrew and wait a minute. If this page is still there, lock the car for 10 minutes once more, then open it again."
                ]
                Row {
                    width: page.width; spacing: 16
                    Text { width: 32; text: (index + 1) + "."; color: "#a8c7fa"; font.pixelSize: 26 }
                    Text { width: parent.width - 48; wrapMode: Text.Wrap; text: modelData; color: "#e3e3e3"; font.pixelSize: 26 }
                }
            }
            Text { width: parent.width; wrapMode: Text.WordWrap; text: "Please do not uninstall Homebrew: the car may refuse the same version afterwards."; color: "#c4c7c5"; font.pixelSize: 26 }
        }
    }
}
