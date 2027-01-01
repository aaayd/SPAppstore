// SPAppstore - the app itself (main.qml puts it into place). QtQuick 2.0 only, as on the IHU's Qt 5.1.
// All work is done by the Store service. ServiceLink.qml holds the state it gives; this file decides what follows from that and what
// is asked of the service. The parts of the screen are in files of their own: they show the state, and call the functions here.
import QtQuick 2.0
import "Phases.js" as Phases
import "Search.js" as Search
import "Words.js" as Words
import "Offers.js" as Offers

Rectangle {
    id: root
    width: 768; height: 1024
    color: paint.surface
    clip: true

    property alias api: service.api
    property bool widget: height < 600            // the place on the home screen, 748 x 397
    property real u: widget ? Math.max(0.66, height / 680) : width / 768   // size unit: smaller there, so that lists and buttons fit
    property bool compact: height < 250           // too small for anything but a summary
    property bool canFullScreen: false
    // Every opening of the app reads the repositories and looks for a newer Store. The unit often only hides
    // the app and shows the same screen again, and the service runs on, so neither one starting is enough.
    property bool onScreen: true
    RefreshState { id: refresh; active: root.onScreen && !(root.st && root.st.job.running); onDue: root.poll() }       // which one runs, which is to come, and when to try again
    property double lookedAt: 0
    property alias lookTries: refresh.tries       // the phone's connection may come up later than the app
    onOnScreenChanged: {
        release()
        if (!onScreen) return
        if (Date.now() - lookedAt > 60000) { lookTries = 0; refresh.want("auto") }
        poll()                                    // out of sight it is seldom done
    }
    signal fullScreenAsked()
    function openPage(id, name) { appPage.open(id, name, null, null) }        // all there is to know of an app (AppPage.qml)
    property string flying: appPage.visible && appPage.flies ? "" + appPage.appId : ""      // the app whose picture is on its way: not on its card, too
    function openPageFrom(id, name, card, face) { appPage.open(id, name, card, face) }        // the same, out of its card in a list
    // The last state from the service. No alias of service.st: the unit's Qt 5.1 copies all that is in a "var" each time it is read through
    // one, and the state is read hundreds of times for each answer. That held the screen up for most of a download
    property var st: null
    property alias online: service.online
    property string tab: "apps"
    // what is shown: "apps", "installed" (the same section with its filter Manage) or "repos"; side: which of the first two it was last
    property string side: "apps"
    property string notice: ""                    // one-line message under the header
    // A refresh goes on in the background: what was listed the last time is there to be used, and anything the user
    // does takes the place of the refresh. Only the other jobs make the buttons wait.
    property bool looking: !!(st && st.job.running && st.job.kind === "refresh")
    property bool busy: !!(st && st.job.running) && !looking
    property bool canRemove: online && !busy
    // Apps installed one after the other (queue.c). They have no dialog, and more can be added on the way: "free" is what
    // may be tapped then too. An older service has no such list.
    property bool canQueue: !!(st && st.queue)
    property bool updating: !!(st && st.job.running && st.job.kind === "update")
    property bool free: !busy || updating
    // updates without the screen: what the service says of them, or null if it does not know them
    property var back: (st && st.background) ? st.background : null
    property var updates: canQueue ? updatesIn(offers) : []       // what "Update all" does
    property int updatesListed: {
        var n = 0
        for (var i = 0; i < offers.length; i++) if (offers[i].app.state === "update" && !queuedAs(offers[i].app)) n++
        return n
    }
    // Apps that are or were on their way, or have been removed, keep their place for as long as the list is looked at: the next
    // tap must not hit another app because one has moved, and none seems to vanish. They are sorted anew when the list is out of sight. The group (AppsTab.qml) each is kept in, by its ID
    property var held: ({})
    property string heldKey: "{}"
    function hold(changed) {                      // changed: the apps are not those of the last answer
        var h = JSON.parse(heldKey)
        for (var i = 0; updating && i < st.queue.length; i++) { var id = "" + parseInt(st.queue[i].id); if (h[id] === undefined) h[id] = st.queue[i].update ? 0 : 1 }
        var was = {}
        for (i = 0; changed && onScreen && i < apps.length; i++) was["" + parseInt(apps[i].id)] = apps[i].state
        for (i = 0; changed && onScreen && i < st.apps.length; i++) {        // installed or removed in any other way
            var now = st.apps[i].state, old = was["" + parseInt(st.apps[i].id)]
            if (h["" + parseInt(st.apps[i].id)] !== undefined || old === now) continue
            if (now === "installed" && (old === "available" || old === "update")) h["" + parseInt(st.apps[i].id)] = old === "update" ? 0 : 1
            else if (now === "available" && (old === "installed" || old === "update")) h["" + parseInt(st.apps[i].id)] = old === "update" ? 0 : 3
        }
        var k = JSON.stringify(h)
        if (k !== heldKey) { heldKey = k; held = h }
    }
    function release() { if (!updating && removing === "" && heldKey !== "{}") { heldKey = "{}"; held = {} } }
    Landing { id: landing; quiet: root.updating; watched: root.tab === "installed"; installed: root.installed; offers: root.offers }
    property alias landing: landing
    // how much of the app is downloaded that is on its way, 0 to 1; -1 before and after that
    property real loaded: updating && st.job.phase === "downloading" && st.job.total > 0 ? Math.min(1, st.job.done / st.job.total) : -1

    // The repositories the user has said yes to since Homebrew started: a tap on an app is enough there
    property var trusted: ({})
    function trust(path) {
        var one = /[?&]repo=(\d+)/.exec(path), list = one ? [one[1]] : path.indexOf("/api/queue?apps=") === 0 ? path.substring(16).split(",") : []
        for (var i = 0; i < list.length; i++) { var r = repos[parseInt(list[i])]; if (r) trusted[r.url] = true }
    }
    property var outcome: null                    // how it went, for the banner, until it is closed or has been there for a while
    Timer { interval: 8000; running: !!root.outcome && !root.outcome.failed; onTriggered: root.outcome = null }
    property bool lookAsked: false                // the user tapped Refresh: show how it goes, whatever comes
    property var apps: []
    property var installed: []
    property var repos: []
    property string appsKey: ""
    property string installedKey: ""
    property string reposKey: ""
    property bool seenJob: false
    // where the hardware leaves two IHU versions open (3.1 and 3.2) the user is asked once, and again from InfoDialog
    property bool ihuOpen: !!(st && st.ihuCan && st.ihuCan.indexOf(",") > 0)
    property bool ihuAsk: false
    property string seenVersion: ""               // the service's version at the last poll
    // what the service says about updates of the Store itself (absent from a service older than this screen)
    property var upd: (st && st.update) ? st.update : ({ "source": false, "available": false, "pending": false, "version": "", "size": 0 })

    // the VBFs on the USB stick, or null with a service that knows nothing of them
    property var usb: (st && st.usb) ? st.usb : null

    // repositories that others have published, or null with a service that does not look for them
    property var discover: (st && st.discover) ? st.discover : null

    property bool canAuto: !!(st && st.autoAdd !== undefined && st.discover)       // an older service does not add any by itself
    property bool autoAdd: canAuto && st.autoAdd === true         // what Discover finds goes into the list by itself
    property bool addAsk: !st || st.addAsk !== false              // Discover asks before it adds one
    property var notify: (st && st.notify) ? st.notify : null      // the unit's notifications: which are on. null: the service is older
    property bool details: !!(st && st.details)                   // a card can be opened, to see all there is to know of the app
    property bool installAsk: !st || st.installAsk !== false      // so does the Apps tab before it installs one
    property bool uninstallAsk: !st || st.uninstallAsk !== false  // and the Installed tab before it removes one
    // how the Apps section lists them: "list", "names" (tiles) or "pictures". The service keeps it; an older one cannot, and it lasts as long as the screen
    property string viewNow: ""
    property string view: viewNow !== "" ? viewNow : st && st.view ? st.view : "list"
    function setView(name) {
        viewNow = name
        if (st && st.view) request("POST", "/api/view?as=" + name, function (r) { if (!r || !r.ok) notice = r ? r.error : "The choice could not be saved." })
    }
    property string removing: ""                  // the ID of the app that is being removed

    // ---- the language of the screen
    // All texts are English up to where they are drawn: tr() is there for that, and the files of this folder can call it as it is.
    // Names, addresses and what the author of an app wrote are not given to it.
    property var dictionary: null                 // null: English
    property string language: "en"                // the one that is drawn
    // what the unit says that it speaks, like ["pl_PL"]. Whether Volvo's menu sets it is not known: "Automatic" shows what came
    property var spoken: { var l = [], q; try { q = Qt.locale(); if (q.uiLanguages) l = l.concat([].slice.call(q.uiLanguages)); if (q.name) l.push(q.name) } catch (e) {} return l }
    function chosen(s) { return s.language !== "" ? s.language : Words.pick(spoken, (s.languages || []).map(function (l) { return l.id })) || "en" }
    function tr(text) { return dictionary ? Words.say(dictionary, text) : text }
    property string languageRev: ""               // which file of it: a newer one may be downloaded while it is shown
    function revOf(s, id) { var l = s.languages || []; for (var i = 0; i < l.length; i++) if (l[i].id === id) return l[i].rev || ""; return "" }
    function speak(id, rev) {
        language = id; languageRev = rev
        if (id === "en") { dictionary = null; return }
        request("GET", "/api/language?id=" + id, function (r) {
            if (language !== id) return
            if (r && r.words) dictionary = Words.read(r)
            else language = "?"                   // the next poll tries again
        })
    }
    // Only English comes with Homebrew. The others are downloaded (core/store/language.c): "languagePacks" of the state, null with a service
    // that knows nothing of that. When the unit speaks one of them and it is not here, the user is asked once, in that language: Offers.js
    property var packs: (st && st.languagePacks) ? st.languagePacks : null
    property bool offerLooked: false
    property string offerGot: ""                  // the one that is downloaded because the user said yes
    function offerOf(s) {
        if (!s.languagePacks || !s.languagePacks.can || !s.languagePacks.ask || s.language !== "" || chosen(s) !== "en") return null
        var ids = ["en"].concat(Offers.list.map(function (o) { return o.id })), id = Words.pick(spoken, ids)
        for (var i = 0; i < Offers.list.length; i++) if (Offers.list[i].id === id) return Offers.list[i]
        return null
    }

    // ---- talking to the service ------------------------------------------------
    function request(method, path, done) { service.request(method, path, done) }
    function poll(done) { service.poll(done) }
    ServiceLink {
        id: service
        // The unit mostly hides the app instead of closing it: unseen, it asks seldom
        // Language downloads run outside the normal job, but show progress too.
        every: !root.onScreen ? 5000 : root.busy || root.looking || !online || (root.discover && root.discover.looking)
                                      || (root.packs && (root.packs.getting || root.packs.loading)) ? 500 : 1500
        onStChanged: root.st = st
        onAnswered: root.follow(first, same)
    }

    // What follows from an answer of the service: the lists, how the job goes, and what the screen does by itself
    function follow(first, same) {
        var s = st
        if (first) {
            // Automatic: after an update the service needs to know which of the old files to keep.
            var used = s.language === "" ? chosen(s) : ""
            // With a known locale but no matching file, English is the answer too.
            // If Qt gave us no language (e.g. C or und), leave the decision for a later start.
            if (used === "en" && !spoken.some(function (name) {
                return /^(?!und(?:[-_]|$))[a-z]{2,3}([-_][a-z0-9]{1,8})*$/i.test(name)
            })) used = ""
            var query = used ? "?language=" + encodeURIComponent(used) : ""
            request("POST", "/api/shown" + query, function (r) {})
        }
        if (s.language !== undefined && (chosen(s) !== language || revOf(s, language) !== languageRev)) speak(chosen(s), revOf(s, chosen(s)))
        if (!offerLooked && s.language !== undefined) {
            offerLooked = true
            var o = offerOf(s)
            if (o) languageOffer.ask(o)
        }
        if (offerGot !== "" && s.languagePacks) {       // the question stays until it is there, and says how far it is
            var lp = s.languagePacks
            if (lp.getting === offerGot) languageOffer.part = lp.waiting || !(lp.total > 0) ? 0 : Math.min(1, lp.done / lp.total)
            else {
                if (lp.failed === offerGot) languageOffer.failed(lp.error); else languageOffer.visible = false
                offerGot = ""
            }
        }
        if (!same) {
            var k = JSON.stringify(s.apps)
            hold(k !== appsKey)               // before the lists change
            if (k !== appsKey) { appsKey = k; apps = s.apps }
            k = JSON.stringify(s.installed)
            if (k !== installedKey) { installedKey = k; installed = s.installed }
            k = JSON.stringify(s.repos)
            if (k !== reposKey) { reposKey = k; repos = s.repos }
            k = appsKey + installedKey + reposKey
            if (k !== offersKey) { offersKey = k; offers = together() }
            letGo()
        }
        var shown = s.job.kind !== "refresh" && s.job.kind !== "" && s.job.kind !== "update" && s.job.kind !== "test"      // jobs that get the dialog
                    && (s.job.kind !== "uninstall" || (!s.job.running && s.job.error !== ""))      // a removal only if it went wrong
        if (s.job.running) {
            seenJob = true
            if (s.job.kind === "update" || s.job.kind === "uninstall") outcome = null
            if (shown) {
                if (!progress.visible || !progress.running) progress.start(jobTitle(s.job))
                else progress.title = jobTitle(s.job)
                progress.selfUpdate = s.job.kind === "selfupdate"
                progress.leaving = s.job.kind === "leave" || (s.job.kind === "reset" && s.job.app === "Homebrew")
                progress.canCancel = s.job.cancel === true
                progress.phase = s.job.phase; progress.done = s.job.done; progress.total = s.job.total
            }
        } else if (seenJob) {
            seenJob = false
            removing = ""
            if (s.job.kind === "refresh") lookAsked = refresh.next === "full"
            var said = s.job.error !== "" ? s.job.error
                     : s.job.kind === "install" ? s.job.app + (s.job.live ? " is installed and ready. No restart is needed."
                                                                         : " is installed. It appears after the next restart of the unit.") + keptText(s)
                     : s.job.kind === "selfupdate" ? (s.restartNeeded ? "Homebrew is now version " + s.version + ". This screen changes with it after the next restart of the unit."
                                                                        : "The new version is checked and ready. The Store's service starts again to use it.")
                     : ""
            if (shown && s.job.error.indexOf("Cancelled.") === 0) { progress.running = false; progress.visible = false; notice = "" }      // the user knows
            else if (shown) {
                progress.title = jobTitle(s.job, true)
                progress.finish(said, s.job.error !== "")
                notice = ""
            } else notice = said
            if (s.job.kind === "update" && s.queue) outcome = outcomeOf(s.queue)
            if (s.job.kind === "uninstall" && !shown) outcome = { "title": jobTitle(s.job, true), "count": "", "part": 1, "failed": false,
                "detail": s.job.live ? "No restart is needed." : "It disappears after the next restart of the unit." }
        }
        if (first && s.stayed) tell("Homebrew is still here", "The unit was asked to remove it and did not. Restart the unit and try again.")
        if (channelLook && !s.job.running) { channelLook = false; offerChannel(s) }
        // the service is another version than a moment ago: an update of the Store went in
        if (seenVersion !== "" && s.version !== seenVersion) {
            var now = "Homebrew is now version " + s.version + ". It closes once more to finish: open it again then."
            if (progress.visible) { progress.title = "Homebrew is updated"; progress.finish(now, false) }
            else notice = now
            refresh.want("auto")              // the new service has not read anything yet
        }
        seenVersion = s.version
        if (first && s.apps.length === 0) refresh.want("auto")
        if (!s.job.running) refresh.ended(s.job.kind === "refresh", lookFailed(s))
        if (refresh.next !== "none" && onScreen && !s.job.running) {
            var kind = refresh.take()
            if (s.repos.length > 0 || (s.update && s.update.source)) {
                lookedAt = Date.now()
                request("POST", kind === "full" ? "/api/refresh" : "/api/refresh?auto=1", function (r) { if (r && r.ok) { seenJob = true; refresh.started(kind) } else refresh.refused(); poll() })
            }
        }
        offerShare()
        tellShare()
    }

    // The report about the hardware (core/store/telemetry.c): null where this build has none. The question comes once, ever, when
    // the first look at the repositories is over and nothing else is in front.
    property var telemetry: st && st.telemetry ? st.telemetry : null
    property bool shareAsked: false
    property string thanks: "The car metrics were shared. Thank you."      // the one line there that is no trouble
    property int shareTold: -1                    // the user has just pressed Share: 0 and up until it was said what came of it
    function tellShare() {
        if (shareTold < 0 || !telemetry || telemetry.preview) { shareTold = -1; return }
        var s = telemetry.state
        if (looking || busy || s === "sending") { shareTold = 0; return }
        if (s === "waiting" && ++shareTold < 3) return          // between the look at the repositories and the sending
        shareTold = -1
        notice = s === "failed" ? "The car metrics could not be sent. The next version of Homebrew can try again."
               : s === "waiting" ? "There is no internet connection. The car metrics are sent when there is one."
               : s === "sent" ? thanks : notice
    }
    function offerShare() {
        if (shareAsked || !telemetry || telemetry.asked || !online || !onScreen || compact || looking || busy || refresh.next !== "none" || lookedAt === 0) return
        if (progress.visible || confirm.visible || settings.visible || info.visible || appPage.visible || warningPanel.visible || usbList.visible || discoverList.visible || keyboard.visible || searchKeys.visible
            || sourceChoice.visible || branchChoice.visible || versionChoice.visible || logs.visible) return
        shareAsked = true
        share.ask()
    }

    // after an installation from a USB stick: that it can be undone
    function keptText(s) {
        for (var i = 0; i < s.installed.length; i++) {
            var a = s.installed[i]
            if (a.name === s.job.app && a.previous) return "\n\nIf it does not work, Versions beside the app under Manage goes back to " + a.previous.version + "."
        }
        return ""
    }

    // did the last look miss a repository or the update source for want of a connection
    function lookFailed(s) {
        if (s.update && offline(s.update)) return true
        for (var i = 0; i < s.repos.length; i++) if (!s.repos[i].loaded && offline(s.repos[i])) return true
        return false
    }
    // is it the network that it could not be read for; a service older than this screen only has the text
    function offline(what) { return what.offline !== undefined ? what.offline : !!what.error && what.error.indexOf("Cannot reach") === 0 }

    function look() {
        lookAsked = true
        if (!looking) act("/api/refresh")
        else refresh.want("full")
    }

    // "answered", if given, is called when the state after it is there
    function act(path, answered) {
        var add = path.indexOf("/api/repo/add") === 0
        notice = ""
        if (looking && !add && path.indexOf("/api/repo/") === 0) refresh.interrupted()     // it stops the refresh: do that again
        request("POST", path, function (r) {
            if (r && r.ok && path === "/api/refresh") refresh.started("full")
            if (!r) notice = "The Store service did not answer."
            else if (!r.ok) notice = r.error
            else if (path === "/api/allow?on=1") { lookAsked = true; if (looking) { refresh.next = "full"; poll() } else act("/api/refresh"); return }      // try again: at once, or after the one that runs
            else if (add || path === "/api/cache/clear") { act("/api/refresh"); return }      // read it
            if (r && r.ok && path.indexOf("/api/queue?") === 0) { seenJob = true; outcome = null }      // a quick one may be over before the next look
            poll(answered)
        })
    }

    // Removes an app, after the question. The banner and the app itself show how it goes; only a failure gets the dialog.
    function uninstall(item) {
        var path = "/api/uninstall?id=" + item.id
        if (item.inUse) {
            tell(item.name + " is open", "The unit does not remove an app that is open. It may still be running in the background.\n\n"
                 + "Disconnect any phone using the app, switch to the radio and open another app. When the bars disappear, try again.")
            return
        }
        if (!uninstallAsk) { remove(path); return }
        ask("Uninstall " + item.name + "?", "The app and its saved data are deleted from the unit.", path, "", "",
            st.uninstallAsk !== undefined ? "/api/ask?what=uninstall&on=0" : "")       // an older service cannot keep that choice
    }
    // Everything that Homebrew brought, for example before the car is sold. What it did not install it leaves alone.
    function askReset() {
        for (var i = 0, names = [], open = ""; i < installed.length; i++) { names.push(installed[i].name); if (installed[i].inUse) open = installed[i].name }
        if (open !== "") {
            tell(open + " is open", "The unit does not remove an app that is open. It may still be running in the background.\n\n"
                 + "Disconnect any phone using the app, switch to the radio and open another app. When the bars disappear, try again.")
            return
        }
        var more = names.length - 6
        ask("Homebrew factory reset?", (names.length > 0 ? "These apps are deleted with their saved data: " + (more > 1 ? names.slice(0, 6).join(", ") + " and " + more + " more" : names.join(", ")) + "\n\n" : "")
            + "Homebrew, its settings and the logs of the apps are deleted too, and it closes by itself. This cannot be undone. To get it back you need the USB stick again.\n\n"
            + "Phones, addresses and accounts in the car stay. The car's own factory reset deletes those.", "/api/reset", "Homebrew factory reset", "Reset")
    }
    function remove(path) {
        var id = path.substring(path.indexOf("=") + 1), item = installedItem(id), name = item ? item.name : "The app"
        notice = ""; outcome = null; removing = id
        request("POST", path, function (r) {
            if (r && r.ok) seenJob = true         // it may be over before the next look at the service
            else { removing = ""; progress.title = name + " was not removed"; progress.finish(r ? r.error : "The Store service did not answer.", true) }
            poll()
        })
    }

    // Starts a job that is followed in the dialog: installing in another way than one after the other, updating the Store.
    function actShown(path, title) {
        notice = ""
        progress.start(title)
        request("POST", path, function (r) {
            if (!r) progress.finish("The Store service did not answer.", true)
            else if (!r.ok) progress.finish(r.error, true)
            else seenJob = true                   // a quick job may be over before the next look at the service
            poll()
        })
    }

    // ---- room for the lists: with a scroll down what is over them goes up behind the bar at the top, and in the place on the home screen the
    // bar with Full screen goes, too. A scroll up brings it back, wherever one is. It moves as far as the finger does, so the rows stay under it
    property real fold: 0                         // how far, in pixels
    property real strips: status.height > 0 ? status.height + 22 * u : 8 * u
    property real lead: tab === "repos" ? strips : appsTab.lead
    property real foldMost: Math.max(lead, bottomBar.full)
    property real folded: Math.min(fold, lead)    // of it, what is above the list
    onFoldMostChanged: if (fold > foldMost) fold = foldMost
    property string before: "apps"
    property var foldOf: ({})                     // on each tab, to find it again as it was left
    onTabChanged: {
        notice = ""
        release()
        var turned = tab !== "repos" && tab !== side && before !== "repos"
        if (tab !== "repos") side = tab
        before = tab
        var was = foldOf[tab] || 0, list = tab === "repos" ? reposTab.list : appsTab.list
        if (turned) { list.toTop(); was = 0 }     // the filter: its list begins at the top, and the search stays
        foldTo(was > 0 && list.far() > 0 ? Math.min(was, list.far()) : 0)
    }
    onWidgetChanged: { foldOf = {}; foldTo(0) }
    onCompactChanged: { foldOf = {}; foldTo(0) }
    function foldTo(to) { bars.stop(); if (fold !== to) { bars.to = to; bars.start() } }
    function scrolled(by, far) {                  // far may be a guess: down it only holds back, it never opens anything
        if (by !== 0) bars.stop()
        if (bars.running) return
        fold = by > 0 ? Math.max(fold, Math.min(fold + by, foldMost, far)) : Math.max(0, Math.min(fold + by, far))
        foldOf[tab] = fold
    }
    // A list was let go: the bars are never left halfway. Answers where it should go on to, or -1: the bars go by themselves
    function barsTo(far) {
        if (fold <= 0 || fold >= foldMost - 0.5) return -1
        var to = fold > foldMost / 2 ? foldMost : 0
        if (fold >= far - 1) return to
        foldOf[tab] = far >= foldMost ? to : 0
        foldTo(foldOf[tab])
        return -1
    }
    NumberAnimation { id: bars; target: root; property: "fold"; duration: 180; easing.type: Easing.OutCubic; onStopped: if (root.fold > root.foldMost) root.fold = root.foldMost }

    // to the section on the right (1) or on the left (-1), if there is one
    function turn(step) {
        if ((tab === "repos") !== (step < 0)) return
        tab = tab === "repos" ? side : "repos"
        entering.stop(); pager.enter = step * 0.4 * width; entering.start()
    }
    function goTo(section) {                      // the switch at the top. Again on Apps: all of them, from the top
        if ((tab === "repos") !== (section === 1)) turn(section === 1 ? 1 : -1)
        else if (tab === "installed") filterInstalled(false)
        else { (section === 1 ? reposTab : appsTab).list.toTop(); foldTo(0) }
    }
    function filterInstalled(on) { tab = on ? "installed" : "apps" }
    function updateOf(item) {                     // what the repositories have for one that is installed, if that is newer; or null
        var list = offersBy[idKey(item.id)] || []
        for (var i = 0; i < list.length; i++) if (list[i].app.state === "update" && list[i].app.supported !== false) return list[i]
        return null
    }

    // ---- the same app in several repositories
    // What the Apps tab lists, each app once. "same": the entries of all repositories that have it; "all": and those of
    // other apps with its ID; "app": the one that counts; "from": the repository the installed one came from, or -1.
    // An installed app follows the repository it came from: that another one has a higher number is no update.
    property var offers: []
    property string offersKey: ""
    function together() {
        var out = [], done = {}, byId = {}
        for (var i = 0; i < apps.length; i++) { if (!byId[apps[i].id]) byId[apps[i].id] = []; byId[apps[i].id].push(apps[i]) }
        for (i = 0; i < apps.length; i++) {
            var a = apps[i], key = a.id + " " + a.name.toLowerCase(), same = [], all = byId[a.id]
            if (done[key]) continue
            done[key] = true
            for (var k = 0; k < all.length; k++) if (all[k].name.toLowerCase() === a.name.toLowerCase()) same.push(all[k])
            var inst = installedItem(a.id), from = inst ? sourceOf(inst) : -1, best = null, own = null
            for (k = 0; k < same.length; k++) {
                if (same[k].repo === from) own = same[k]
                if (!best || (same[k].supported !== false && (best.supported === false || same[k].versionCode > best.versionCode))) best = same[k]
            }
            out.push({ "app": own ? own : best, "same": same, "all": all, "from": own ? from : -1, "text": Search.plain(textOf(same)), "ids": Search.ids(a.id) })
        }
        return out
    }
    function textOf(same) {                       // what the search of the Apps tab looks in: of every repository that has it; repoText has its owner in it
        var text = ""
        for (var i = 0; i < same.length; i++) {
            var a = same[i], r = repos[a.repo]
            text += " " + a.name + " " + a.author + " " + a.version + " " + a.summary + " " + repoText(r) + (r ? " " + r.name : "")
        }
        return text
    }
    // The lists by what is looked for in them: each row asks several times whenever anything changes. By the number of the ID, as text
    property var installedBy: { var by = {}; for (var i = 0; i < installed.length; i++) by[idKey(installed[i].id)] = installed[i]; return by }
    property var offersBy: { var by = {}; for (var i = 0; i < offers.length; i++) { var k = idKey(offers[i].app.id); if (by[k]) by[k].push(offers[i]); else by[k] = [offers[i]] } return by }
    property var queuedBy: {                      // only those that are on their way: of these there is one for each ID
        var by = {}
        for (var i = 0; updating && i < st.queue.length; i++) if (st.queue[i].state === "waiting" || st.queue[i].state === "running") by[idKey(st.queue[i].id)] = st.queue[i]
        return by
    }
    property var reposBy: {                       // the first at an address, and the first with a name, on whichever branch
        var by = { "url": {}, "name": {} }
        for (var i = 0; i < repos.length; i++) {
            var name = repoText(repos[i]).split("@")[0].toLowerCase()
            if (by.url[repos[i].url] === undefined) by.url[repos[i].url] = i
            if (by.name[name] === undefined) by.name[name] = i
        }
        return by
    }
    function idKey(id) { return "" + parseInt(id) }
    function installedItem(id) { return installedBy[idKey(id)] || null }
    function sourceOf(item) {                     // another branch of it counts too, where the one it came from is not in the list
        var at = reposBy.url[item.repo], near = item.repoLabel ? reposBy.name[item.repoLabel.split("@")[0].toLowerCase()] : undefined
        return at !== undefined ? at : near !== undefined ? near : -1
    }
    // An app left by a previous Homebrew already occupies the ID. Only offer sources
    // the service recognises as that app, even before it has an installed record.
    function sourcesOf(offer) {
        if (offer.app.state === "lost") return offer.same.filter(function (a) { return a.state === "lost" })
        return installedItem(offer.app.id) ? offer.same : offer.all
    }
    // several repositories could give it, and none of them is the one it came from
    function hasToChoose(offer) {
        var list = sourcesOf(offer), n = 0
        for (var i = 0; i < list.length; i++) if (list[i].supported !== false) n++
        return offer.from < 0 && n > 1
    }
    // ---- several apps one after the other
    // What is still being downloaded, or waits for that, can be called off; an older service cannot do it
    property var dropping: ({})                   // those the user has called off just now, until the service has let go of them
    function dropped(q) { return !!q && dropping["" + parseInt(q.id)] === true }
    function mayCancel(q) { return !!q && !!st && st.job.cancel !== undefined && !dropped(q) && (q.state === "waiting" || q.state === "running" && st.job.cancel === true) }
    function cancel(q) {
        if (!mayCancel(q)) return
        var id = "" + parseInt(q.id)
        mark(id, true)
        request("POST", "/api/queue/cancel?id=" + q.id, function (r) { if (!r || !r.ok) mark(id, false); poll() })
    }
    function mark(id, on) { var all = {}; for (var k in dropping) if (k !== id) all[k] = true; if (on) all[id] = true; dropping = all }
    function letGo() {
        for (var k in dropping) {
            var there = false
            for (var i = 0; st.queue && i < st.queue.length; i++) if ("" + parseInt(st.queue[i].id) === k && (st.queue[i].state === "waiting" || st.queue[i].state === "running")) there = true
            if (!there || !updating) mark(k, false)
        }
    }
    function running() { for (var i = 0; updating && i < st.queue.length; i++) if (st.queue[i].state === "running") return st.queue[i]; return null }
    function queuedAs(app) {
        var q = queuedBy[idKey(app.id)]           // from whichever repository: the user may have chosen another one than the list shows first
        return q && (q.repo === app.repo || q.name.toLowerCase() === app.name.toLowerCase()) ? q : null
    }
    // those that need no question of their own: from the repository they came from, or the only one, and made for this IHU
    function updatesIn(list) {
        var out = []
        for (var i = 0; i < list.length && out.length < 60; i++) {
            var a = list[i].app, inst = installedItem(a.id)
            if (a.state !== "update" || a.supported === false || a.madeFor === false || !inst || queuedAs(a) || hasToChoose(list[i])) continue
            if (strange(inst, a.repo)) continue
            out.push(a)
        }
        return out
    }
    // is it another repository than the installed app came from. One from a USB stick came from none: any that the user
    // has added will do, but not one that was added by itself
    function strange(inst, repo) { return sourceOf(inst) !== repo && (inst.repo.indexOf("https://") === 0 || (!!repos[repo] && repos[repo].auto === true)) }
    function namesOf(list, most) {
        var names = []
        for (var i = 0; i < list.length && i < most; i++) names.push(list[i].name)
        return names.join(", ") + (list.length > most ? " and " + (list.length - most) + " more" : "")
    }
    function updateAll() {
        var list = []
        for (var i = 0; i < updates.length; i++) list.push(updates[i].repo + ":" + updates[i].id)
        var path = "/api/queue?apps=" + list.join(",")
        if (!installAsk) { act(path); return }
        ask("Update " + count(updates.length, "app") + "?", namesOf(updates, 8) + "\n\nThey are updated one after the other, from the repositories they came from. You can go on using Homebrew meanwhile.\n\n"
            + "Apps run with full access to the head unit. Install only from sources you trust.\n\nAfter a yes, a tap is enough for other apps from there, until Homebrew starts again.", path, "", "", "/api/ask?what=install&on=0")
        trusting = path
    }
    function outcomeOf(all) {
        var queue = all.filter(function (q) { return q.state !== "cancelled" })      // the user knows of those
        var good = 0, news = 0, later = 0, failed = 0, skipped = 0, bad = []
        for (var i = 0; i < queue.length; i++) {
            var q = queue[i]
            if (!q.update) news++
            if (q.state === "done") { good++; if (!q.live) later++ }
            else if (q.state === "failed") { failed++; bad.push(queue.length > 1 ? q.name + ": " + q.error : q.error) }
            else skipped++
        }
        if (queue.length === 0) return null
        var did = news === 0 ? "updated" : "installed", fine = good === queue.length
        if (skipped > 0) bad.push(count(skipped, "app") + (skipped === 1 ? " was" : " were") + " not started.")
        return { "title": queue.length === 1 ? queue[0].name + (fine ? " is " : " was not ") + did : (fine ? "" : good + " of ") + count(queue.length, "app") + " " + did,
                 "detail": bad.length > 0 ? bad.join("\n") : later > 0 ? "Finished after the next restart of the unit." : "Ready to use.",
                 "count": "", "part": 1, "failed": failed > 0 }
    }

    // It is on the unit, but the record of it went with an earlier Homebrew. Who put it there cannot be told: the user has to know
    function lostText(app) {
        return app.name + " " + app.installedVersion + " is on the unit already, but Homebrew has no record of it. That is so when Homebrew itself was removed and installed again.\n\n"
               + "If you go on, version " + app.version + " takes its place and the saved data stays. After that Homebrew can update and uninstall it. If the app came with the car, leave it as it is."
    }
    // one entry of the list, after the question that belongs to it
    function install(app) {
        var conflict = app.state === "conflict", lost = app.state === "lost", foreign = app.madeFor === false, source = repoText(repos[app.repo])
        var inst = conflict ? null : installedItem(app.id)
        var moves = !!inst && strange(inst, app.repo)        // it came from another repository
        var path = "/api/install?repo=" + app.repo + "&id=" + app.id + (conflict || lost ? "&replace=1" : "")
        var working = (app.state === "update" ? "Updating " : "Installing ") + app.name
        if (canQueue && !conflict && !lost) { path = "/api/queue?apps=" + app.repo + ":" + app.id; working = "" }      // shown on the app itself, and more can be tapped meanwhile
        if ((!installAsk || (repos[app.repo] && trusted[repos[app.repo].url])) && !conflict && !lost && !foreign && !moves) { goingTo = ""; if (working !== "") actShown(path, working); else act(path); return }
        ask(conflict ? "This conflicts with an installed app" : lost ? "Take over " + app.name + "?" : moves ? "Get " + app.name + " from another repository?"
                     : (app.state === "update" ? "Update " : "Install ") + app.name + " " + app.version + "?",
            (conflict ? app.name + " has the same ID as " + app.conflict + ", which is installed. The unit can have only one of them.\n\n"
                        + "If you go on, " + app.conflict + " and its saved data are deleted, and " + app.name + " " + app.version + " takes its place.\n\n" : "")
            + (lost ? lostText(app) + "\n\n" : "")
            + (moves ? "You have version " + inst.version + " from " + repoText({ "label": inst.repoLabel, "url": inst.repo }) + ". Version " + app.version + " from " + source
                       + " takes its place. The saved data stays, and updates come from there after that." : "From: " + source)
            + (foreign ? "\n\nThis app is not made for your IHU" + (st.ihu ? " " + st.ihu.replace(", ", " or ") : "") + ". It may not work, or cause trouble." : "")
            + "\n\nApps run with full access to the head unit. Install only from sources you trust."
            + (conflict || lost || foreign || moves ? "" : "\n\nAfter a yes, a tap is enough for other apps from there, until Homebrew starts again."),
            path, working, conflict ? "Replace" : "", conflict || lost || foreign || moves ? "" : "/api/ask?what=install&on=0")        // these four always ask
        if (!conflict && !lost && !foreign && !moves) trusting = path
    }

    // the versions of an installed app: the one listed now, and the older ones. The repository it came from counts;
    // where that lists it no more, any other that does.
    function versionsOf(item) {
        var from = null, same = offersBy[idKey(item.id)], all = same ? same[0].all : []
        for (var i = 0; i < all.length; i++) {
            var a = all[i], r = repos[a.repo]
            if (a.state !== "conflict" && a.versions && a.versions.length > 0 && (!from || (r && r.url === item.repo))) from = a
        }
        var kept = keptOf(item.previous, item.id)
        if (!from) return kept.length === 0 ? null : { "name": item.name, "code": item.versionCode, "self": false, "path": "",
                                                       "list": [{ "version": item.version, "versionCode": item.versionCode, "supported": true }].concat(kept) }
        return { "name": item.name, "code": item.versionCode, "self": false, "path": "/api/install?repo=" + from.repo + "&id=" + from.id + "&version=",
                 "list": [{ "version": from.version, "versionCode": from.versionCode, "supported": from.supported }].concat(from.versions, kept) }
    }
    function keptOf(p, id) { return p ? [{ "version": p.version, "versionCode": p.versionCode, "supported": true, "path": "/api/previous?id=" + id }] : [] }
    function pictureOf(item) { return item.icon ? api + item.icon : "" }
    // and those of Homebrew itself
    property var ownVersions: (st && ((upd.older && upd.older.length > 0) || upd.previous))
        ? { "name": "Homebrew", "code": -1, "self": true, "path": "/api/selfupdate?version=", "list": keptOf(upd.previous, st.storeId).concat(upd.older ? upd.older : []) } : null

    function changeVersion(about, v) {
        var older = about.self || v.path || v.versionCode < about.code
        ask((older ? "Go back to " : "Install ") + about.name + " " + v.version + "?",
            about.self ? "Homebrew closes on the way: open it again then. Your repositories and apps stay. It will offer you the update to the newest version again."
                       : "The app's saved data stays." + (older ? " It may have been changed by the newer version, so the older one may not understand all of it." : ""),
            v.path ? v.path : about.path + v.versionCode, (about.self ? "Changing " : "Installing ") + about.name + (about.self ? " to " + v.version : ""))
        askedFor = v.version
    }
    // a file on the USB stick
    function installUsb(f) {
        var what = (f.name + " " + f.version).trim(), over = f.state === "conflict", lost = f.state === "lost", path = "/api/usb/install?look=" + usb.look + "&n=" + f.n
        var text = f.file + "\n\n" + (f.self ? "Homebrew closes on the way: open it again then. Your repositories and apps stay. "
                                    : f.state === "available" || lost ? "" : over ? "" : "The app's saved data stays. ")
        askedFor = f.self ? f.version : ""
        if (over) text += f.conflict + " has the same ID, so only one of the two can be installed. " + f.conflict + " and its saved data are deleted."
        else if (lost) text += lostText(f) + "\n\nOnly install files from people you trust. Leave the stick in until it is done."
        else if (f.state === "available") text += "Only install files from people you trust. Leave the stick in until it is done."
        else text += "Version " + f.installedVersion + " is kept, and can be gone back to. Leave the stick in until it is done."
        ask(over ? "This conflicts with an installed app" : lost ? "Take over " + f.name + "?" : f.state === "update" ? "Update " + f.name + " to " + f.version + "?" : (f.state === "older" ? "Go back to " : "Install ") + what + "?", text,
            path + (over || lost ? "&replace=1" : ""), f.self ? "Changing Homebrew to " + f.version : "Installing " + f.name, over ? "Replace" : "")
    }
    property string askedFor: ""
    property string goingTo: ""                   // the older Homebrew that is being put in, after the yes

    function jobTitle(j, over) {
        if (j.kind === "selfupdate" && goingTo !== "") return over ? (j.error !== "" ? "Homebrew was not changed" : "Homebrew " + goingTo + " is ready") : "Changing Homebrew to " + goingTo
        if (j.kind === "selfupdate") return over ? (j.error !== "" ? "Homebrew was not updated" : st.restartNeeded ? "Homebrew is updated" : "Update downloaded") : "Updating Homebrew"
        if (j.kind === "reset") return over ? "The reset is not complete" : j.app !== "" && j.app !== "Homebrew" ? "Uninstalling " + j.app : "Removing Homebrew"
        if (j.kind === "leave") return over ? "Homebrew was not removed" : "Removing Homebrew"       // when it was, nobody is there to say so
        var name = j.app !== "" ? j.app : "The app"
        if (j.kind === "uninstall") return over ? (j.error !== "" ? name + " was not removed" : name + " removed") : "Uninstalling " + (j.app !== "" ? name : "the app")
        return over ? (j.error !== "" ? name + " was not installed" : name + " installed") : "Installing " + (j.app !== "" ? name : "the app")
    }

    // Adds a repository and reads it straight away. "replaces" is the index of the
    // entry this address corrects (-1 for a new one): the new one takes its place.
    function addRepo(address, replaces) {
        notice = ""
        if (replaces >= 0 && repos[replaces] && (repos[replaces].url === address || repoText(repos[replaces]) === address)) return
        request("POST", "/api/repo/add?url=" + encodeURIComponent(address) + (replaces >= 0 ? "&instead=" + replaces : ""), function (r) {
            if (!r) { notice = "The Store service did not answer."; return }
            if (!r.ok) { keyboard.refuse(r.error); return }
            act("/api/refresh")
        })
    }

    // uses a repository and reads it straight away, or keeps it in the list without its apps
    function switchRepo(index, on) {
        notice = ""
        if (looking && !on) refresh.interrupted()
        request("POST", "/api/repo/switch?index=" + index + "&on=" + (on ? 1 : 0), function (r) {
            if (!r || !r.ok) { notice = r ? r.error : "The Store service did not answer."; return }
            if (on) act("/api/refresh")
            else poll()
        })
    }

    // looks at another branch of a repository, and reads it straight away
    function pickBranch(index, branch) {
        notice = ""
        request("POST", "/api/repo/branch?index=" + index + "&name=" + encodeURIComponent(branch), function (r) {
            if (!r || !r.ok) { notice = r ? r.error : "The Store service did not answer."; return }
            act("/api/refresh")
        })
    }

    // where Homebrew's own updates come from: "" for the releases, or a beta. Reads it, then offers its newest build
    property bool channelLook: false
    function ownBranches() {
        var betas = upd.channels ? upd.channels : [], list = [""].concat(betas)
        if (upd.channel && betas.indexOf(upd.channel) < 0) list.push(upd.channel)
        return { "index": -2, "branches": list, "branch": upd.channel ? upd.channel : "", "defaultBranch": "",
                 "name": betas.length > 0 ? "Releases are tried in a car. Betas are not, and may not work." : "There are no betas right now." }
    }
    function pickChannel(name) {
        notice = ""
        request("POST", "/api/channel?name=" + encodeURIComponent(name), function (r) {
            if (!r || !r.ok) { notice = r ? r.error : "The Store service did not answer."; return }
            request("POST", "/api/refresh", function (x) {
                if (!x || !x.ok) { notice = x ? x.error : "The Store service did not answer."; return }
                channelLook = true; seenJob = true; poll()
            })
        })
    }
    function offerChannel(s) {
        var up = s.update, from = up.channel ? "the beta " + up.channel : "the releases", old = up.older && up.older.length > 0 ? up.older[0] : null
        var text = "This is the newest build from " + from + ". " + (up.channel ? "It was not tried in a car and may not work. " : "")
                   + "Homebrew closes on the way: open it again then. Your repositories and apps stay."
        if (up.error !== "") tell("Updates come from " + from, "It could not be read: " + up.error)
        else if (up.available) ask("Install Homebrew " + up.version + "?", text, "/api/selfupdate", "Updating Homebrew")
        else if (old && old.versionCode === up.newestCode && old.supported) {
            askedFor = old.version
            ask("Install Homebrew " + old.version + "?", text + " It has a lower number than the one you have.", "/api/selfupdate?version=" + old.versionCode, "Changing Homebrew to " + old.version)
        } else tell("Updates come from " + from, "You have its newest build already, " + s.version + ".")
    }

    // a repository as a person would type it: aaa/bbb for GitHub, example.org/apps for a web address
    function repoText(r) { return r ? (r.label ? r.label : r.url) : "" }

    function allOff() {
        for (var i = 0; i < repos.length; i++) if (repos[i].on !== false) return false
        return repos.length > 0
    }

    // the message of a repository that could not be reached, "" when all is well
    function netError() {
        for (var i = 0; i < repos.length; i++) if (!repos[i].loaded && offline(repos[i])) return repos[i].error
        return ""
    }

    property string trusting: ""                  // the question that is open says that its yes counts for the repository, too: what it asks for
    // asks first; "path" is requested on a yes, followed in the dialog when "working" gives it a title
    function ask(title, detail, path, working, word, unasked) { trusting = ""; confirm.ask(title, detail, path, working, word, unasked) }
    function tell(title, detail) { confirm.ask(title, detail, "") }

    function count(n, what) { return n + " " + what + (n === 1 ? "" : "s") }
    function sizeText(n) { return Phases.size(n) }
    function versionsText(list) {
        var out = []
        for (var i = 0; list && i < list.length; i++) out.push(list[i].version)
        return out.join(", ")
    }
    // what the page of an app says at its end. app: as a repository lists it, or null; item: as it is installed, or null
    function factsOf(app, item, unread) {
        var r = app ? repos[app.repo] : null, out = [], id = (app || item).id
        if (app) out.push([item ? "Newest version" : "Version", tr(app.version + " (number " + app.versionCode + ")")])
        if (item) out.push(["Installed version", tr(item.version + " (number " + item.versionCode + ")")])
        else out.push(["Installed", tr(app.state === "self" ? "Yes, this is the Store" : app.state === "foreign" ? "Yes, but not by the Store" : app.state === "lost" ? "Yes, but there is no record of it" : "No")])
        if (app) out.push(["Download size", sizeText(app.size)], ["Made for", app.ihu ? "IHU " + app.ihu : tr("Every IHU version")], ["Author", app.author])
        out.push(["App ID", id])
        if (item) out.push(["Starts with the car", st && parseInt(st.autostart) === parseInt(id) ? tr("Yes") : ""], ["Kept to go back to", item.previous ? item.previous.version : ""])
        if (app) out.push(["Older versions", versionsText(app.versions)], ["Description", unread ? app.summary : "", true])
        out.push(["Repository", r ? (r.name !== "" ? r.name + "  (" + repoText(r) + ")" : repoText(r)) : item ? (item.repoLabel ? item.repoLabel : item.repo) : "", true])
        out.push(["Folder on the unit", item && item.folder ? item.folder : app ? app.folder : "", true])
        if (app) out.push(["Package", app.url, true], ["SHA-256 of the package", app.sha256, true])
        return out
    }
    function listedAs(item) {                     // what the repositories list for one that is installed, or null
        var list = offersBy[idKey(item.id)] || []
        for (var i = 0; i < list.length; i++) if (list[i].app.state !== "conflict") return list[i].app
        return null
    }

    function jobText() {
        if (!(busy || looking) || (progress.visible && !root.compact)) return ""
        if (st && st.job.kind === "test") return ""       // of updates in the background: only a failure is shown
        // shown when the app is opened, too; only what it tries again without a connection, every 20 seconds, is not
        if (looking && !lookAsked && !channelLook && (root.compact || (lookTries > 1 && apps.length > 0))) return ""
        var s = jobSays()
        return tr(s.title) + ": " + tr(s.detail) + (s.count !== "" ? "  " + tr(s.count) : "")
    }

    function allowAsk() {
        ask("Allow internet access?", "The unit's firewall may be blocking this app. This adds a permission for outgoing secure web connections and name lookups. It covers the whole unit, not only this app. Nothing incoming is opened, and you can take it back in the settings.", "/api/allow?on=1")
    }

    // What is not as it should be, but asks for nothing: behind the warning sign. done: tells the service that it was read
    property var warnings: warningsNow()
    property string warningKey: { var k = ""; for (var i = 0; i < warnings.length; i++) k += warnings[i].title + "|" + warnings[i].text + "|"; return k }
    property string warningsSeen: ""
    function warningsNow() {
        var out = []
        if (!online || !st) return out
        if (st.restartNeeded) out.push({ "title": "Restart to finish", "text": "Some changes to apps are not finished yet: they show after the next restart of the unit.", "done": "" })
        if (upd.pending) out.push({ "title": "Homebrew is partly updated", "text": "The rest of the update follows by itself when its files are no longer in use.", "done": "" })
        if (back !== null && back.off !== "") out.push({ "title": "Updates in the background are off", "text": back.off, "done": "/api/background/seen" })
        if (back !== null && back.state === "second" && back.note !== "" && free)     // while the test goes well nothing is said about it
            out.push({ "title": "The background test did not get through", "text": "It is tried again when the car starts. " + back.note, "done": "" })
        return out
    }
    function showWarnings(sign) { warningsSeen = warningKey; warningPanel.open(sign) }

    // the switch in the settings for updates without the screen
    function backText() {
        var b = back
        if (!b) return ""
        if (b.state === "first" || b.state === "second") return b.note !== "" ? "The test did not get through. " + b.note : "On. Updates begin after the car has been off and starts again."
        if (b.state === "on") return b.step !== "" ? "On. " + b.step : b.note !== "" ? "On. " + b.note : b.last !== "" ? "On. " + b.last + "." : "On. Looks for updates at every start of the car."
        return "Updates apps and Homebrew when the car starts, without opening Homebrew. A test run comes first."
    }
    function backAsk() {
        ask("Update in the background?", "When the car starts and has internet, Homebrew updates your apps and then itself. You do not have to open it. An app that is open is closed while it is updated.\n\n"
            + "First comes a test run that installs nothing. Part 1 runs now, part 2 when the unit has been off and starts again. Updates begin only when both went through.\n\n"
            + "If anything crashes on the way, or the car is switched off in the middle of a step, this is switched off at once. A USB stick with a file named homebrew_recovery on it switches it off too.",
            "/api/background?on=1", "", "Start test")
    }

    // the same in pieces, for JobBanner; part: how much is done, 0 to 1, or -1 if that is not known
    function jobSays() {
        var says = { "title": "", "detail": "", "count": "", "part": -1 }
        if (!st) return says
        var j = st.job
        if (j.kind === "update") {
            var at = 0, list = st.queue.filter(function (q) { return q.state !== "cancelled" })
            for (var k = 0; k < list.length; k++) if (list[k].state === "running") at = k
            var q = list[at], waiting = 0
            for (k = 0; k < list.length; k++) if (list[k].state === "waiting") waiting++
            says.title = (q && !q.update ? "Installing " : "Updating ") + (j.app !== "" ? j.app : q ? q.name : "")
            says.detail = Phases.text(j.phase, j.done, j.total)
            if (j.total > 0) says.part = Math.min(1, j.done / j.total)
            if (list.length > 1) says.count = (at + 1) + " of " + list.length
            says.waiting = waiting
            says.line = says.title + "  |  " + says.detail
            return says
        }
        if (j.kind === "uninstall") {
            says.title = says.line = jobTitle(j)
            says.detail = "The app and its saved data are being deleted"
            return says
        }
        if (j.kind !== "refresh") {
            says.title = jobTitle(j)
            says.detail = j.phase
            if (j.total > 0) { says.part = Math.min(1, j.done / j.total); says.count = Math.floor(says.part * 100) + "%" }
            return says
        }
        says.title = "Refreshing"
        says.detail = Phases.refreshing(j.phase, j.app)
        if (j.phase !== "downloading") return says
        var all = 0, at = 0
        for (var i = 0; i < repos.length; i++) {          // j.app is the address of the one that is read
            if (repos[i].on === false) continue
            all++
            if (repos[i].url === j.app) { at = all; says.detail = "Reading " + (repos[i].name !== "" ? repos[i].name : repoText(repos[i])) }
        }
        if (at > 0 && all > 1) says.count = at + " of " + all
        return says
    }

    // ---- the small tile: a summary only --------------------------------------------
    Text {
        visible: root.compact
        anchors.top: header.bottom; anchors.topMargin: 20 * u; x: 28 * u; width: parent.width - 56 * u
        wrapMode: Text.WordWrap; color: paint.text2; font.pixelSize: 26 * u
        text: !root.online ? tr("Starting the Store service...")
              : root.jobText() !== "" ? root.jobText()
              : tr(root.installed.length + " app(s) installed, " + root.offers.length + " available. Open to manage.")
    }

    // not in the place on the home screen: the unit's own banner has the name there, and every line counts
    StoreHeader { id: header; store: root; visible: !root.widget || root.compact; width: parent.width; onLanguageAsked: languages.open(button); onSettingsAsked: settings.open(button); onWarningsAsked: root.showWarnings(sign) }

    Item {
        id: page
        visible: !root.compact
        anchors.fill: parent

        StoreTabs {
            id: tabs
            objectName: "tabs"
            property real bar: header.visible ? header.height : 80 * u             // the bar it is in
            property real room: (root.warnings.length > 0 ? 248 : 174) * u         // for the icons beside it
            z: 2; store: root
            x: (header.visible ? 108 : 20) * u; y: Math.round((bar - height) / 2)
            width: Math.min(560 * u, parent.width - x - room)
            Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        }
        WarningButton {
            id: smallSign
            z: 2
            u: root.u
            count: header.visible ? 0 : root.warnings.length; key: root.warningKey; seen: root.warningsSeen
            anchors.right: smallGear.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: tabs.verticalCenter
            onClicked: root.showWarnings(smallSign)
        }
        SettingsButton {
            id: smallGear
            z: 2
            u: root.u
            visible: !header.visible
            anchors.right: smallGlobe.left; anchors.rightMargin: 10 * u; anchors.verticalCenter: tabs.verticalCenter
            onClicked: settings.open(smallGear)
        }
        LanguageButton {                          // as in the header: the "i" is at the top right of the settings
            id: smallGlobe
            z: 2
            u: root.u
            visible: !header.visible
            anchors.right: parent.right; anchors.rightMargin: 20 * u; anchors.verticalCenter: tabs.verticalCenter
            onClicked: languages.open(smallGlobe)
        }
        Item {                                    // over the first rows of the list; it goes up with the scroll, and is cut off at the bar
            id: strip
            z: 1; y: tabs.bar; width: parent.width; height: parent.height - y; clip: true
            Rectangle {
                property bool full: status.height > 0 || root.tab !== "repos" && appsTab.searching      // else the rows go up to the bar
                y: -root.folded; width: parent.width; height: root.strips; color: full ? paint.surface : "transparent"
                MouseArea { anchors.fill: parent; enabled: parent.full }        // the rows under it are not touched
                StatusLines { id: status; store: root; y: 8 * u; x: 20 * u; width: parent.width - 40 * u }
            }
            Rectangle { width: parent.width; height: 1; color: paint.line; opacity: root.fold > 0 ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 160 } } }
        }
        // below the lists: they stay where they are when it comes, so that the next tap hits what was aimed at
        JobBanner { id: jobs; z: 1; store: root; x: 20 * u; width: parent.width - 40 * u; anchors.bottom: parent.bottom; anchors.bottomMargin: bottomBar.visible ? Math.max(bottomBar.height, Math.min(12 * u, height)) : Math.min(14 * u, height) }
        Item {
            id: pager                             // the tab shown; SwipeList.qml tells when to turn to another one
            property real enter: 0                // a new page comes in from its side
            property real slip: root.tab === "repos" ? reposTab.slip : appsTab.slip
            clip: true
            NumberAnimation { id: entering; target: pager; property: "enter"; to: 0; duration: 180; easing.type: Easing.OutCubic }
            y: tabs.bar; width: parent.width; height: parent.height - y - (jobs.height > 0 ? jobs.height + (bottomBar.visible ? 0 : Math.min(14 * u, jobs.height)) + Math.min(12 * u, jobs.height) : 0)
          Item {
            x: Math.round(20 * u) + pager.slip + pager.enter; width: parent.width - 2 * Math.round(20 * u); height: parent.height
            AppsTab { id: appsTab; store: root; above: root.strips; tail: bottomBar.full; anchors.fill: parent; visible: root.tab !== "repos"; onVersionsAsked: versionChoice.open(root.versionsOf(item)); onSearchAsked: searchKeys.ask(appsTab); onSourcesAsked: sourceChoice.open(offer) }
            ReposTab { id: reposTab; store: root; above: root.strips; tail: bottomBar.full; anchors.fill: parent; visible: root.tab === "repos"; onDiscoverAsked: discoverList.open(); onUsbAsked: usbList.open(); onAddAsked: keyboard.open(); onEditAsked: keyboard.edit(index, address); onBranchAsked: branchChoice.open(repo) }
          }
        }
    }

    BottomBar {
        id: bottomBar
        store: root
        anchors.bottom: parent.bottom; width: parent.width
    }


    // ---- over everything else; the settings first: what is asked from there comes over them ----
    SettingsPage { id: settings; anchors.fill: parent; store: root; onChannelAsked: branchChoice.open(root.ownBranches()); onLogDaysAsked: logDays.open(); onLanguageAsked: languages.open(); onInfoAsked: info.open(button); onReportAsked: share.look() }
    WarningPanel { id: warningPanel; anchors.fill: parent; store: root }
    AppPage {
        id: appPage
        anchors.fill: parent; store: root
        onSourcesAsked: sourceChoice.open(offer)
        onVersionsAsked: versionChoice.open(root.versionsOf(item))
        onPictureAsked: pictures.open(all, url)
    }
    PicturePage { id: pictures; anchors.fill: parent; u: root.u; api: root.api }
    UsbDialog { id: usbList; anchors.fill: parent; store: root }
    DiscoverDialog { id: discoverList; anchors.fill: parent; store: root; onSearchAsked: searchKeys.ask(discoverList) }
    SourceDialog { id: sourceChoice; anchors.fill: parent; store: root }
    ConfirmDialog {
        id: confirm
        anchors.fill: parent
        u: root.u
        onAccepted: {
            if (action === root.trusting) root.trust(action)
            if (ticked) request("POST", never, function (r) { if (!r || !r.ok) notice = r ? r.error : "The choice could not be saved." })
            root.goingTo = /^\/api\/(selfupdate\?version=|usb\/|previous\?id=0x000000C1)/.test(action) ? root.askedFor : ""
            if (action.indexOf("/api/uninstall?") === 0) root.remove(action); else if (doing !== "") root.actShown(action, doing); else root.act(action)
        }
    }
    JobDialog { id: progress; anchors.fill: parent; u: root.u; onCancelAsked: root.request("POST", "/api/cancel", function (r) { root.poll() }) }
    BranchDialog { id: branchChoice; anchors.fill: parent; store: root }
    VersionDialog { id: versionChoice; anchors.fill: parent; store: root }
    InfoDialog { id: info; anchors.fill: parent; store: root; onLogsAsked: logs.open(); onVersionsAsked: versionChoice.open(root.ownVersions); onShareAsked: share.askAgain() }
    LogDaysDialog { id: logDays; anchors.fill: parent; store: root }
    LanguageDialog { id: languages; anchors.fill: parent; store: root }
    LanguageOffer {
        id: languageOffer; anchors.fill: parent; u: root.u
        onAnswered: request("POST", yes ? "/api/language/get?id=" + id : "/api/language/no", function (r) {
            if (yes && r && r.ok) offerGot = id
            else if (yes) languageOffer.failed(r ? r.error : "The Store service did not answer.")
        })
        onCancelled: { offerGot = ""; request("POST", "/api/language/cancel", function (r) {}) }
    }
    TelemetryDialog { id: share; anchors.fill: parent; store: root }
    Diagnostics { id: logs; anchors.fill: parent; u: root.u; store: root }
    Keyboard {
        id: keyboard
        anchors.fill: parent
        u: Math.min(root.width / 768, root.height / 830)
        onAccepted: { root.tab = "repos"; root.addRepo(text, editIndex) }
    }
    Keyboard {
        id: searchKeys
        anchors.fill: parent
        u: keyboard.u
        searching: true
        property var where: discoverList          // what is searched
        function ask(what) { where = what; edit(-1, what.query) }
        about: where.countText(text)              // what it would find, while it is typed
        onAccepted: where.search(text)
    }
}
