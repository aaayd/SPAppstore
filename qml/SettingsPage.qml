// SPAppstore - what the user can choose, as a page of its own: opened with the gear in the header. The service keeps all of it.
// At its top right the "i": what the Store found out about the unit (InfoDialog.qml).
// Questions and lists that a line opens come over the page, and it is still there after them.
import QtQuick 2.0

Rectangle {
    id: settings
    objectName: "settingsPage"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property var s: store.st ? store.st : ({})
    property var tells: store.notify ? store.notify : ({})
    property var proxy: s.proxy || ({})
    property bool proxySaving: false
    property string proxyPortHint: "We recommend port 443. Other ports may not work."
    property string before: ""                    // what the page below said already: no news here, until it is said again
    property string heard: store.notice
    onHeardChanged: before = ""

    visible: false
    opacity: store.compact ? 0 : 1                // the small tile shows its summary, and the page is back after it
    color: "transparent"
    signal channelAsked()
    signal logDaysAsked()
    signal languageAsked()
    signal infoAsked(var button)
    signal reportAsked()
    function open(button) { before = store.notice; flick.contentY = 0; way.open(button) }
    function close() { way.close() }
    Unfold { id: way; page: settings }
    function flip(on, path) { store.act(path + "on=" + (on ? "0" : "1")) }
    function saveProxy(on, host, port, editing) {
        before = ""
        store.notice = ""
        proxySaving = true
        store.request("POST", "/api/proxy?on=" + (on ? "1" : "0") + "&host=" + encodeURIComponent(host)
                      + "&port=" + encodeURIComponent(port), function (r) {
            if (!r || !r.ok) {
                proxySaving = false
                var error = r ? r.error : "The Store service did not answer."
                if (editing && settings.visible) proxyKeys.refuse(error)
                else store.notice = error
            } else store.poll(function () { proxySaving = false })
        })
    }

    MouseArea { anchors.fill: parent }            // nothing gets through to what is below
    Rectangle {                                   // the button, that becomes the page
        id: sheet
        property real size: way.from ? way.from.size : 0
        x: way.from ? way.between(way.from.x, 0) : 0; y: way.from ? way.between(way.from.y, 0) : 0
        width: way.from ? way.between(size, settings.width) : settings.width; height: way.from ? way.between(size, settings.height) : settings.height
        radius: way.shown < 1 ? size / 2 * (1 - way.shown) + 28 * u * Math.min(1, 6 * (1 - way.shown)) * way.shown : 0
        color: paint.surface; opacity: way.from ? 1 : way.shown
        Rectangle { anchors.fill: parent; radius: parent.radius; color: paint.card; opacity: 1 - way.shown }
    }
    Item {                                        // nothing of the page is seen beside the sheet while that grows
        x: sheet.x; y: sheet.y; width: sheet.width; height: sheet.height; clip: way.shown < 1
        Item {
            x: -sheet.x; y: -sheet.y; width: settings.width; height: settings.height
            Item {
                id: top
                width: parent.width; height: (store.widget ? 76 : 96) * u; opacity: way.part(0)
                StoreButton {
                    u: settings.u
                    x: 12 * u; anchors.verticalCenter: parent.verticalCenter; width: 72 * u; height: 72 * u; kind: "icon"
                    icon: "icon-back.png"; label: "Close"
                    onClicked: settings.close()
                }
                InfoButton {                      // about this unit, its logs and versions (InfoDialog.qml)
                    id: unitInfo
                    u: settings.u
                    anchors.right: parent.right; anchors.rightMargin: 20 * u; anchors.verticalCenter: parent.verticalCenter
                    onClicked: settings.infoAsked(unitInfo)
                }
                Text { x: gear.x + gear.width + 14 * u; anchors.verticalCenter: parent.verticalCenter; text: tr("Settings"); color: paint.text; font.pixelSize: (store.widget ? 32 : 38) * u }
            }
            Rectangle {                                   // a choice that could not be kept says so here: the page below is out of sight
                id: trouble
                property bool there: store.notice !== "" && store.notice !== settings.before
                visible: there
                anchors.top: top.bottom
                x: 20 * u; width: parent.width - 40 * u; height: there ? troubleText.height + 28 * u : 0; radius: 20 * u; color: paint.infoCard
                Text {
                    id: troubleText
                    x: 24 * u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48 * u; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: tr(store.notice); color: paint.overInfoCard; font.pixelSize: 22 * u
                }
            }
            Rectangle {                                   // how far down
                visible: flick.contentHeight > flick.height + 1; opacity: way.part(4)
                anchors.right: parent.right; anchors.rightMargin: 6 * u; width: 6 * u; radius: 3 * u; color: paint.line
                height: flick.height * flick.height / Math.max(1, flick.contentHeight)
                y: flick.y + (flick.height - height) * Math.max(0, Math.min(1, flick.contentY / Math.max(1, flick.contentHeight - flick.height)))
            }
            Flickable {
                id: flick
                objectName: "settingsList"
                anchors.top: trouble.bottom; anchors.topMargin: trouble.there ? 14 * u : 0; anchors.bottom: parent.bottom
                x: 20 * u; width: parent.width - 40 * u; clip: true
                contentWidth: width; contentHeight: body.height + 28 * u; boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: body
                    y: 60 * u * (1 - way.part(1)); width: parent.width; spacing: (store.widget ? 20 : 28) * u

                    SettingGroup {
                        u: settings.u; title: "Language"
                        visible: !!settings.s.languages && (settings.s.languages.length > 0 || (!!store.packs && store.packs.can))
                        SettingRow {                      // core/store/language.c; it says so in English too, for whoever ends up in the wrong one
                            u: settings.u
                            title: tr("Language") + (store.language !== "en" ? " / Language" : "")
                            about: { var l = settings.s.languages, name = "English"
                                     for (var i = 0; l && i < l.length; i++) if (l[i].id === store.language) name = l[i].name
                                     return settings.s.language === "" ? tr("Automatic") + ": " + name : name }
                            button: "Change"; active: store.online
                            onClicked: settings.languageAsked()
                        }
                    }
                    SettingGroup {
                        opacity: way.part(1)
                        u: settings.u; title: "Updates"
                        visible: store.upd.canBeta === true || store.back !== null
                        SettingRow {                      // Homebrew's own updates: the releases, or a beta branch
                            u: settings.u
                            visible: store.upd.canBeta === true
                            title: "Updates from: " + (store.upd.channel ? store.upd.channel + " (beta)" : "Releases")
                            about: store.upd.channel ? "Betas are not tried in a car first, and may not work." : "Change this to try a beta of Homebrew."
                            button: "Change"; active: store.online && !store.busy
                            onClicked: settings.channelAsked()
                        }
                        SettingRow {                      // apps and Homebrew, when the car starts (core/store/background.c)
                            u: settings.u
                            visible: store.back !== null
                            title: "Update in the background"
                            about: store.backText()
                            on: store.back !== null && store.back.state !== "off"; active: store.online
                            onClicked: { if (on) store.act("/api/background?on=0"); else store.backAsk() }
                        }
                    }
                    SettingGroup {                        // core/store/notify.c
                        opacity: way.part(2)
                        u: settings.u; title: "Notifications"
                        visible: store.notify !== null
                        SettingRow {
                            u: settings.u
                            title: "Show notifications"
                            about: settings.tells.why ? "Switched off to be safe. " + settings.tells.why : "In the car's own notifications."
                            on: settings.tells.all === true; active: store.online
                            onClicked: settings.flip(on, "/api/notify?what=all&")
                        }
                        SettingRow {
                            u: settings.u; sub: true
                            visible: settings.tells.all === true
                            title: "Installs and updates"
                            about: "Each app while it downloads, and when it is ready."
                            on: settings.tells.updating === true; active: store.online
                            onClicked: settings.flip(on, "/api/notify?what=updating&")
                        }
                        SettingRow {
                            u: settings.u; sub: true
                            visible: settings.tells.all === true
                            title: "Updates ready"
                            about: "When there are newer versions of your apps."
                            on: settings.tells.ready === true; active: store.online
                            onClicked: settings.flip(on, "/api/notify?what=ready&")
                        }
                        SettingRow {
                            u: settings.u; sub: true
                            visible: settings.tells.all === true
                            title: "New apps"
                            about: "When one of your repositories has a new app."
                            on: settings.tells.apps === true; active: store.online
                            onClicked: settings.flip(on, "/api/notify?what=apps&")
                        }
                        SettingRow {
                            u: settings.u; sub: true
                            visible: settings.tells.all === true
                            title: "New repositories"
                            about: "Discover looks for them once a day."
                            on: settings.tells.repos === true; active: store.online
                            onClicked: settings.flip(on, "/api/notify?what=repos&")
                        }
                        SettingSlider {
                            u: settings.u
                            visible: settings.tells.all === true && settings.tells.duration !== undefined
                            title: "Notification duration"
                            about: "How long one stays. Let go to see one."
                            value: settings.tells.duration !== undefined ? settings.tells.duration : 2; names: ["Short", "Medium", "Long", "Extra long"]; active: store.online
                            onPicked: store.act("/api/notify/duration?step=" + step)
                        }
                    }
                    SettingGroup {
                        opacity: way.part(3)
                        u: settings.u; title: "Apps"
                        SettingRow {
                            u: settings.u
                            title: "Ask before installing apps"
                            about: "Shows a warning at the first app from each repository, every time Homebrew starts."
                            on: store.installAsk; active: store.online
                            onClicked: { store.trusted = {}; settings.flip(on, "/api/ask?what=install&") }
                        }
                        SettingRow {
                            u: settings.u
                            visible: settings.s.uninstallAsk !== undefined
                            title: "Ask before uninstalling apps"
                            about: "Uninstalling deletes the app and its saved data."
                            on: store.uninstallAsk; active: store.online
                            onClicked: settings.flip(on, "/api/ask?what=uninstall&")
                        }
                        SettingRow {
                            u: settings.u
                            visible: settings.s.details !== undefined
                            title: "Show app details"
                            about: "An app's page also shows its folder, the address of its package and its checksum."
                            on: store.details; active: store.online
                            onClicked: settings.flip(on, "/api/details?")
                        }
                    }
                    SettingGroup {
                        opacity: way.part(4)
                        u: settings.u; title: "Repositories"
                        visible: store.canAuto || store.discover !== null
                        SettingRow {                      // the same switch is on the Repositories tab
                            u: settings.u
                            visible: store.canAuto
                            title: "Add repositories automatically"
                            about: "Everything Discover finds is added. One you remove stays away."
                            on: store.autoAdd; active: store.online
                            onClicked: settings.flip(on, "/api/auto-add?")
                        }
                        SettingRow {
                            u: settings.u
                            visible: store.discover !== null
                            title: "Ask before adding repositories"
                            about: "Shows a warning before one from Discover is added."
                            on: store.addAsk; active: store.online
                            onClicked: settings.flip(on, "/api/ask?what=add&")
                        }
                    }
                    SettingGroup {
                        opacity: way.part(5)
                        u: settings.u; title: "Network"
                        visible: settings.s.proxy !== undefined
                        SettingRow {
                            objectName: "proxySwitch"
                            u: settings.u
                            title: "HTTP proxy"
                            about: "Use an HTTP CONNECT proxy for HTTPS requests."
                            on: settings.proxy.on === true; active: store.online && !settings.proxySaving
                            onClicked: settings.saveProxy(!on, settings.proxy.host || "", settings.proxy.port || "", false)
                        }
                        SettingRow {
                            objectName: "proxyHost"
                            u: settings.u
                            title: "Proxy host"
                            about: settings.proxy.host || "Hostname or IPv4 address"
                            button: "Edit"; active: store.online && !settings.proxySaving
                            onClicked: { proxyKeys.host = true; proxyKeys.edit(0, settings.proxy.host || "") }
                        }
                        SettingRow {
                            objectName: "proxyPort"
                            u: settings.u
                            title: "Proxy port"
                            about: (settings.proxy.port ? String(settings.proxy.port) : "1 to 65535") + "\n" + settings.proxyPortHint
                            button: "Edit"; active: store.online && !settings.proxySaving
                            onClicked: { proxyKeys.host = false; proxyKeys.edit(0, settings.proxy.port ? String(settings.proxy.port) : "") }
                        }
                    }
                    SettingGroup {
                        opacity: way.part(6)
                        u: settings.u; title: "This car"
                        SettingRow {                      // Paint.qml
                            u: settings.u
                            visible: settings.s.mood !== undefined
                            title: "Match the ambient light"
                            about: "Homebrew takes on its color. When this is off, it is always blue."
                            on: settings.s.mood === true; active: store.online
                            onClicked: settings.flip(on, "/api/mood?")
                        }
                        SettingRow {                      // core/net/allow.c
                            u: settings.u
                            visible: settings.s.allowed !== undefined
                            title: "Allow internet access"
                            about: "A permission in the unit's firewall, for when it blocks Homebrew. Updates in the background need it."
                            on: settings.s.allowed === true; active: store.online
                            onClicked: { if (on) store.act("/api/allow?on=0"); else store.allowAsk() }
                        }
                        SettingRow {                      // only where the hardware leaves the version open
                            u: settings.u
                            visible: store.ihuOpen
                            title: "IHU version: " + (settings.s.ihu ? settings.s.ihu.replace(", ", " or ") : "not known")
                            about: "This car's hardware does not say which one it is."
                            button: "Change IHU"; active: store.online
                            onClicked: { settings.close(); store.ihuAsk = true }      // the question is on the page below
                        }
                        SettingRow {
                            u: settings.u
                            title: "Override IHU checks"
                            about: "Lets you install apps that are not made for this IHU. They may not work."
                            on: settings.s.ihuAny === true; active: store.online
                            onClicked: settings.flip(on, "/api/ihu-any?")
                        }
                    }
                    SettingGroup {                        // core/store/telemetry.c
                        opacity: way.part(7)
                        u: settings.u; title: "Privacy"
                        visible: store.telemetry !== null
                        SettingRow {
                            u: settings.u
                            title: "Share car metrics"
                            about: { var t = store.telemetry, s = t ? t.state : ""
                                     return t && t.preview ? "About this IHU and car. This test version sends nothing yet."
                                          : t && t.on && s === "sent" ? "Sent. Not sent again, unless we change what we ask for."
                                          : t && t.on && s === "failed" ? "They could not be sent. The next version of Homebrew tries again."
                                          : t && t.on && s === "waiting" ? "Sent as soon as there is an internet connection."
                                          : "Helps us improve Homebrew. About this IHU and car, never the VIN or your location." }
                            on: store.telemetry !== null && store.telemetry.on; active: store.online
                            onClicked: settings.flip(on, "/api/telemetry?")
                        }
                        SettingRow {
                            u: settings.u
                            title: "What is shared"
                            about: "Shows the whole report, word for word."
                            button: "Show"; active: store.online
                            onClicked: settings.reportAsked()
                        }
                    }
                    SettingGroup {
                        opacity: way.part(8)
                        u: settings.u; title: "Storage"
                        SettingRow {
                            u: settings.u
                            visible: settings.s.logDays !== undefined
                            title: "Delete old logs"
                            about: "Logs of homebrew apps on the unit go after this time."
                            button: settings.s.logDays ? store.count(settings.s.logDays, "day") : "Never"; active: store.online
                            onClicked: settings.logDaysAsked()
                        }
                        SettingRow {
                            u: settings.u
                            title: "Clear cache and logs"
                            about: "Deletes the saved app lists, the pictures and the logs of homebrew apps."
                            button: "Clear"; active: store.online && !store.busy
                            onClicked: store.ask("Clear cache and logs?", "The saved app lists, the repositories Discover found and the app pictures are deleted, then read again. That needs an internet connection: without one the Apps tab stays empty.\n\n"
                                                 + "The logs of homebrew apps on the unit are deleted for good, apart from any that are being written right now.\n\n"
                                                 + "Your repositories, installed apps and settings stay.", "/api/cache/clear", "", "Clear")
                        }
                    }
                    SettingGroup {                        // before the car is sold, for example (core/store/leave.c)
                        opacity: way.part(9)
                        u: settings.u; title: "Homebrew"
                        visible: settings.s.canLeave === true
                        SettingRow {
                            u: settings.u
                            title: "Remove Homebrew"
                            about: store.installed.length > 0 ? "Uninstall the apps first: Apps, then Manage."
                                                              : "Takes Homebrew off this unit, with its settings."
                            button: "Remove"; active: store.online && !store.busy && store.installed.length === 0
                            onClicked: store.ask("Remove Homebrew?", "Homebrew, its settings and your list of repositories are deleted from the unit. It closes by itself. Other apps stay on the unit.\n\n"
                                                 + "To get it back you need the USB stick again.", "/api/leave", "Removing Homebrew", "Remove")
                        }
                        SettingRow {                      // the same in one go, with the apps
                            u: settings.u
                            visible: settings.s.canReset === true
                            title: "Homebrew factory reset"
                            about: "Uninstalls all apps from Homebrew with their data, then Homebrew itself."
                            button: "Reset"; active: store.online && !store.busy
                            onClicked: store.askReset()
                        }
                    }
                }
            }
        }
    }
    Image {                                       // the gear goes along, and turns
        id: gear
        objectName: "settingsGear"
        property real size: Math.round((store.widget ? 38 : 44) * u)
        property real small: way.from ? way.from.size * 0.6 : 0
        width: way.from ? way.between(small, size) : size; height: width; smooth: true; source: paint.icon("icon-settings.png")
        x: way.from ? way.between(way.from.x + (way.from.size - small) / 2, 100 * u) : 100 * u
        y: way.from ? way.between(way.from.y + (way.from.size - small) / 2, (top.height - size) / 2) : (top.height - size) / 2
        rotation: way.from ? 180 * way.shown : 0; opacity: way.from ? 1 : way.shown
    }
    Keyboard {
        id: proxyKeys
        objectName: "proxyKeyboard"
        anchors.fill: parent
        u: Math.min(settings.width / 768, settings.height / 830)
        minimumLength: 0
        property bool host: true
        about: host ? "Enter the proxy hostname or IPv4 address." : "Enter the proxy port from 1 to 65535.\n" + settings.proxyPortHint
        onAccepted: settings.saveProxy(settings.proxy.on === true, host ? proxyKeys.text : settings.proxy.host || "",
                                       host ? settings.proxy.port || "" : proxyKeys.text, true)
    }
}
