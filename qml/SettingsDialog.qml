// SPAppstore - what the user can choose: opened with the gear in the header. The service keeps all of it.
import QtQuick 2.0
import "Material.js" as M

Rectangle {
    id: settings
    objectName: "settingsPage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var s: store.st ? store.st : ({})

    visible: false
    color: M.scrim
    signal channelAsked()
    signal logDaysAsked()
    function open() { visible = true; flick.contentY = 0 }

    MouseArea { anchors.fill: parent; onClicked: settings.visible = false }
    Rectangle {
        anchors.centerIn: parent; width: parent.width - 80 * u; radius: 28 * u; color: M.dialog
        MouseArea { anchors.fill: parent }        // a touch on the box does not close it
        height: Math.min(parent.height - 24 * u, flick.y + body.height + 28 * u)
        Item {
            id: top
            x: 28 * u; y: (store.widget ? 12 : 28) * u; width: parent.width - 56 * u; height: 72 * u
            Text { anchors.verticalCenter: parent.verticalCenter; text: "Settings"; color: M.text; font.pixelSize: 34 * u }
            StoreButton {
                u: settings.u
                anchors.right: parent.right; width: 150 * u; height: 72 * u; kind: "text"
                label: "Close"
                onClicked: settings.visible = false
            }
        }
        Rectangle {                               // there is more than fits: in the place on the home screen
            visible: flick.contentHeight > flick.height + 1
            anchors.right: parent.right; anchors.rightMargin: 10 * u; width: 6 * u; radius: 3 * u; color: M.line
            height: flick.height * flick.height / Math.max(1, flick.contentHeight)
            y: flick.y + (flick.height - height) * Math.max(0, Math.min(1, flick.contentY / Math.max(1, flick.contentHeight - flick.height)))
        }
        Flickable {
            id: flick
            objectName: "settingsList"
            anchors.top: top.bottom; anchors.topMargin: (store.widget ? 4 : 20) * u; anchors.bottom: parent.bottom; anchors.bottomMargin: 28 * u
            x: 28 * u; width: parent.width - 56 * u; clip: true
            contentWidth: width; contentHeight: body.height; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: body
                width: parent.width; spacing: (store.widget ? 8 : 20) * u
                SettingRow {                          // Homebrew's own updates: the releases, or a beta branch
                    u: settings.u
                    width: parent.width
                    visible: store.upd.canBeta === true
                    title: "Updates from: " + (store.upd.channel ? store.upd.channel + " (beta)" : "Releases")
                    about: store.upd.channel ? "Betas are not tried in a car first, and may not work." : "Change this to try a beta."
                    button: "Change"; active: store.online && !store.busy
                    onClicked: { settings.visible = false; settings.channelAsked() }
                }
                SettingRow {                          // only where the hardware leaves the version open
                    u: settings.u
                    width: parent.width
                    visible: store.ihuOpen
                    title: "IHU version: " + (settings.s.ihu ? settings.s.ihu.replace(", ", " or ") : "not known")
                    about: "This car's hardware does not say which one it is."
                    button: "Change IHU"; active: store.online
                    onClicked: { settings.visible = false; store.ihuAsk = true }
                }
                SettingRow {
                    u: settings.u
                    width: parent.width
                    title: "Override IHU checks"
                    about: "Lets you install apps that are not made for this IHU. They may not work."
                    on: settings.s.ihuAny === true; active: store.online
                    onClicked: store.act("/api/ihu-any?on=" + (on ? "0" : "1"))
                }
                SettingRow {
                    u: settings.u
                    width: parent.width
                    visible: store.discover !== null
                    title: "Ask before adding repositories"
                    about: "Shows a warning before one from Discover is added."
                    on: store.addAsk; active: store.online
                    onClicked: store.act("/api/ask?what=add&on=" + (on ? "0" : "1"))
                }
                SettingRow {
                    u: settings.u
                    width: parent.width
                    title: "Ask before installing apps"
                    about: "Shows a warning before an app is installed or updated on the Apps tab."
                    on: store.installAsk; active: store.online
                    onClicked: store.act("/api/ask?what=install&on=" + (on ? "0" : "1"))
                }
                SettingRow {
                    u: settings.u
                    width: parent.width
                    visible: settings.s.logDays !== undefined
                    title: "Delete old logs"
                    about: "Logs of homebrew apps on the unit go after this time."
                    button: settings.s.logDays ? store.count(settings.s.logDays, "day") : "Never"; active: store.online
                    onClicked: { settings.visible = false; settings.logDaysAsked() }
                }
                SettingRow {
                    u: settings.u
                    width: parent.width
                    title: "Clear cache and logs"
                    about: "Deletes the saved app lists, the pictures and the logs of homebrew apps."
                    button: "Clear"; active: store.online && !store.busy
                    onClicked: {
                        settings.visible = false
                        store.ask("Clear cache and logs?", "The saved app lists, the repositories Discover found and the app pictures are deleted, then read again. That needs an internet connection: without one the Apps tab stays empty.\n\n"
                                  + "The logs of homebrew apps on the unit are deleted for good, apart from any that are being written right now.\n\n"
                                  + "Your repositories, installed apps and settings stay.", "/api/cache/clear", "", "Clear")
                    }
                }
            }
        }
    }
}
