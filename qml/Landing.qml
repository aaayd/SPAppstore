// SPAppstore - an app has just been installed or updated: how far the little show of that is. On its card a green tick takes the
// place of the ring, and flies to the app's picture, where it stays (AppsTab.qml, AppPage.qml, LetterIcon.qml).
// One clock for all of them: a list that is made anew in the meantime goes on where it was.
//
// And the other way round: one that has just been removed goes into the bin (Bin.qml). The list of installed apps keeps it until that is over: "stock".
import QtQuick 2.0

Item {
    id: landing
    objectName: "landing"
    property var offers
    property var were: ({})                       // what each app was when the list was last read, and in which version it was offered
    property var began: ({})                      // the clock when each of them was done, by its ID
    property real beat: 0                         // the clock, in milliseconds; it only runs while something is shown
    // (the unit's Qt also calls these two while this is being made, when nothing here has its value yet)
    onOffersChanged: {
        if (!were || !began) return
        var now = {}, all = {}, any = false
        for (var i = 0; offers && i < offers.length; i++) { var a = offers[i].app; if (!now[a.id] || now[a.id].state !== "installed") now[a.id] = { "state": a.state, "code": a.versionCode } }
        for (var k in began) all[k] = began[k]
        for (var id in now) {                     // an older one offered than before: only the repository with the update is gone, nothing was installed
            var old = were[id]
            if (now[id].state === "installed" && old && old.state !== "installed" && !(now[id].code < old.code)) { all[id] = start(); any = true }
        }
        if (offers && offers.length > 0) were = now
        if (any) began = all
    }
    function start() { if (!over.running) beat = 0; over.restart(); return beat }

    property var installed                        // what is installed now
    property bool quiet: false                    // nothing is shown of what goes: an update may take an app away for a moment
    property bool watched: true                   // the list of installed apps is on the screen: only then does one that goes keep its place there
    property var stock: []                        // the same, with those that are just on their way out in their old places
    property var lost: ({})                       // the clock when each of these was gone, by its ID
    onInstalledChanged: {
        if (!stock || !lost) return
        var here = {}, all = {}, list = [], any = false
        for (var i = 0; installed && i < installed.length; i++) { here[installed[i].id] = true; list.push(installed[i]) }
        for (var k in lost) if (!here[k]) all[k] = lost[k]
        for (i = 0; !quiet && i < stock.length; i++) {
            var id = stock[i].id
            if (here[id]) continue
            if (all[id] === undefined) { all[id] = start(); any = true }
            if (!watched) continue
            var at = 0                            // behind the one that it was behind
            for (var j = 0; i > 0 && j < list.length; j++) if (list[j].id === stock[i - 1].id) at = j + 1
            list.splice(at, 0, stock[i])
        }
        lost = all; stock = list
        if (any) sweep.restart()
    }
    Timer { id: sweep; interval: 1400; onTriggered: landing.stock = landing.installed }
    function gone(id) { return lost[id] === undefined ? -1 : beat - lost[id] }
    function toss(t) { var x = part(t, 40, 460); return x * x * (1.6 - 0.6 * x) }           // into the bin, faster and faster
    function shut(t) { var x = part(t, 880, 320); return x * x * (3 - 2 * x) }              // its place closes
    function since(id) { return began[id] === undefined ? -1 : beat - began[id] }       // -1: nothing to show
    function part(t, from, time) { return Math.max(0, Math.min(1, (t - from) / time)) }
    function pop(t) { var x = part(t, 0, 400) - 1; return 1 + 2.7 * x * x * x + 1.7 * x * x }        // a little too large, and back
    function fly(t) { var x = part(t, 950, 480); return x < 0.5 ? 4 * x * x * x : 1 - 4 * (1 - x) * (1 - x) * (1 - x) }
    function land(t) { var x = 1 - part(t, 1430, 260); return t < 1430 ? 0 : 1 + 0.4 * x * x }
    NumberAnimation { target: landing; property: "beat"; from: 0; to: 600000; duration: 600000; running: over.running }
    Component.onCompleted: if (stock.length === 0 && installed) stock = installed
    Timer { id: over; interval: 2000; onTriggered: { landing.began = {}; landing.lost = {} } }
}
