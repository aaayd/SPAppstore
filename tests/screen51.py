#!/usr/bin/env python3
"""The screen on the Qt that a unit has, 5.1, with the PC's service and made-up repositories behind it.

  python tests/screen51.py [full] [home] [full-moves] [home-moves] [full-tiles] [home-tiles] [moods]      after python build.py host; four minutes. Needs openssl and 7-Zip.

tests/screen.py tests much more, but on Qt 6, and that is not the same: with 1.1.6 the list of the repositories stayed
empty in a car, as Qt 5.1 calls onXChanged for a first value where Qt 6 does not. Here every list has to have as many
rows as there is data for, and Qt may not complain about anything.

Qt 5.1.1 is taken out of the installer of PyQt 5.1 (34 MB, downloaded once into build/qt51; nothing is installed)."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = "PyQt5-5.1-gpl-Py3.3-Qt5.1.1-x64.exe"
FROM = "https://downloads.sourceforge.net/project/pyqt/PyQt5/PyQt-5.1/" + FILE
SHA256 = "5b7bd4b366952bd5c6789a61b6eeef608011b54f3556ea6fb2f8e18f3da14a60"
SIZES = {"full": (748, 856), "home": (748, 397)}           # full screen, and the place on the home screen
QUIET = ("Problem creating accessible interface", "Make sure to deploy Qt with accessibility", "Unsupported image format")       # of this Qt itself, and of the demo's "pictures"

DRIVER = """import QtQuick 2.0
import "@QML@" as Q
Item {
    id: w; width: @W@; height: @H@
    Q.Paint { id: paint }
    Q.Store { id: s; anchors.fill: parent }
    property int clicks: 0
    MouseArea { anchors.fill: parent; onPressed: w.clicks++; onWheel: {} }         // this window is on somebody's desktop: what they click is not for the Store
    function each(item, f) { for (var i = 0; i < item.children.length; i++) { f(item.children[i]); each(item.children[i], f) } }
    function having(name) { var r = null; each(s, function (c) { if (!r && c[name] !== undefined) r = c }); return r }
    function seen(c) { for (; c && c !== w; c = c.parent) if (!c.visible) return false; return true }
    function button(label) { var r = null; each(s, function (c) { if (c.label === label && c.clicked && seen(c)) r = c }); return r }
    function tap(label) { var b = button(label); check("there is a button " + label, !!b); if (b) { if (b.pressedButtons !== undefined) b.clicked(null); else b.clicked() } }
    function text(part) { var r = null; each(s, function (c) { if (typeof c.text === "string" && c.text.indexOf(part) >= 0 && c.wrapMode !== undefined && seen(c)) r = c }); return r }
    function called(name) { var r = null; each(s, function (c) { if (c.objectName === name && seen(c)) r = c }); return r }
    function shown() { var n = 0; each(called("appPage") || s, function (c) { if (c.sourceSize !== undefined && c.status === Image.Ready && String(c.source).indexOf("/api/page/picture") > 0) n++ }); return n }       // pictures of the page
    property var page: null
    function list() { var r = null; each(s, function (c) { if (c.rowX !== undefined && c.sideways !== undefined && seen(c)) r = c }); return r }
    function check(what, ok, more) { console.log((ok ? "ok    " : "FAIL  ") + what + (ok ? "" : "  -> " + more)) }
    function rows(what, n) {
        var l = list(), up = 0
        if (l) for (var i = 0; i < l.contentItem.children.length; i++) { var c = l.contentItem.children[i]; if (c.visible && c.height > 20 && c.width > 100 && c.y < l.contentY + l.height) up++ }
        check(what + ": as many rows as there is data for (" + n + "), and they are drawn", l && n > 0 && l.count === n && up > 0 && l.height > 60, l ? l.count + " rows, " + up + " drawn, height " + l.height : "no list")
    }
    property var discover: having("finding")
    property var last: null
    function idle() { return s.online && s.offers.length > 0 && !s.busy && !s.looking }
    function read(n) { if (!idle() || s.repos.length !== n) return false; for (var i = 0; i < n; i++) if (s.repos[i].on && !s.repos[i].loaded) return false; return true }
    function old() { var n = 0; for (var i = 0; i < s.installed.length; i++) if (s.installed[i].versionCode < 100) n++; return n }
    // [what to wait for, what to do then]
    property var steps: [
        [function () { return read(2) && having("asking").visible }, function () { last = having("asking"); check("the question about the hardware report comes", last.visible && !!text("Never your VIN"), ""); tap("See what is sent") }],
        [function () { return idle() && s.telemetry.report !== "" }, function () { check("it shows the report", !!text('"model_code"'), ""); tap("Back"); tap("No thanks") }],
        [function () { return s.telemetry.asked && idle() }, function () { check("a no is kept", !last.visible && !s.telemetry.on, JSON.stringify(s.telemetry)) }],
        [function () { return read(2) }, function () { check("reading the state does not copy it", s.st === s.st && s.apps === s.apps && s.offers === s.offers, "is a var read through an alias?"); rows("apps", s.offers.length); s.tab = "installed" }],
        [idle, function () { rows("installed", s.installed.length); s.tab = "repos" }],
        [idle, function () { rows("repositories", 2); s.addRepo("benno/ihu-games", -1) }],
        [function () { return read(3) }, function () { rows("a repository was added", 3); tap("Discover") }],
        [function () { return discover.shown.length > 3 && !discover.finding.looking }, function () { check("Discover shows what it found", discover.visible && discover.shown.length > 3, discover.shown.length); tap("Add") }],
        [idle, function () { tap("Yes") }],
        [function () { return s.repos.length === 4 && idle() }, function () { tap("Close") }],
        [function () { return s.repos.length === 4 && idle() }, function () { rows("one was added from Discover", 4); s.request("POST", "/api/repo/remove?index=2", function () { s.poll() }) }],
        [function () { return s.repos.length === 3 && idle() }, function () { rows("one was removed", 3); sets = list().made.n; s.switchRepo(2, false) }],
        [function () { return s.repos[2].on === false && idle() }, function () { rows("one was switched off", 3); check("it is off", s.repos[2].on === false, ""); check("its card says so, and no card was made anew for it", !!button("Switch on " + s.repoText(s.repos[2])) && list().made.n === sets, [sets, list().made.n]); s.switchRepo(2, true) }],
        [function () { return read(3) }, function () {
            var r = null; for (var i = 0; i < s.repos.length; i++) if (s.repos[i].branches && s.repos[i].branches.length > 1) r = s.repos[i]
            check("there are branches to choose from", !!r, JSON.stringify(s.repos)); last = having("repo"); if (r) last.open(r) }],
        [idle, function () { check("the choice of a branch opens", last.visible, last + ", " + clicks + " clicks in the window, " + JSON.stringify(last.repo)); last.visible = false; s.tab = "apps" }],
        [idle, function () { each(s, function (c) { if (c.sourcesAsked && c.search) last = c }); last.search("compass") }],
        [idle, function () { rows("a search in the apps", 1); last.search("") }],
        [idle, function () { rows("the search is over", s.offers.length); last.filter(false) }],
        [idle, function () { rows("the filter is off", s.offers.length); last.filter(true) }],
        [idle, function () { rows("the filter is on again", s.offers.length); last = having("channelAsked"); last.open() }],
        [idle, function () { check("the settings open, in groups", last.visible && !!text("Storage") && !!text("Show notifications") && s.notify.all, JSON.stringify(s.notify)); tap("Show notifications") }],
        [function () { return !s.notify.all && idle() }, function () { check("a switch there works, and what depends on it goes", !s.notify.all && !button("New apps"), JSON.stringify(s.notify)); tap("Show notifications") }],
        [function () { return s.notify.all && idle() }, function () { check("and comes back", !!button("New apps"), ""); last.visible = false; last = having("logsAsked") }],
        [idle, function () { s.act("/api/details?on=1") }],
        [function () { return s.details && idle() && !!button("Details of Hello Sensus") }, function () { tap("Details of Hello Sensus") }],
        [function () { page = called("appPage"); return page && !page.reading && page.words.length > 0 }, function () {
            check("a tap on a card opens the app's page, with what there is to know", !!text("App ID") && !!text("SHA-256 of the package"), "")
            check("what is new in the newest version is above", !!text("What's new") && !!text("Says</b> hello") && !text("The first one"), JSON.stringify(page.news))
            check("the author's text is there, with all its kinds", !!text("first app, and a page") && !!text("Says hello") && !!text("Then that") && !!text("Look at the road") && !!text("hello = 1") && !!text("The end."), JSON.stringify(page.words))
            var l = called("appPageList"), m = called("authorsPage"); l.contentY = Math.min(l.contentHeight - l.height, m.y) }],
        [function () { return shown() >= 3 }, function () { check("the pictures are drawn", shown() >= 3, shown()); page.pictureAsked([page.pictures["images/one.png"], page.pictures["images/two.png"]], page.pictures["images/two.png"].url) }],
        [function () { var v = called("picturePage"); return v && v.at === 1 }, function () { check("one of them is shown large", !!text("2 of 2"), ""); tap("Close the picture") }],
        [idle, function () { check("and the page is there again", !called("picturePage") && !!called("appPage"), ""); tap("Close") }],
        [idle, function () { check("and closes", !called("appPage") && !text("App ID"), ""); s.act("/api/details?on=0"); s.act("/api/allow?on=1") }],
        [function () { return !s.details && s.st.allowed && idle() }, function () { s.act("/api/background?on=1") }],
        [function () { return s.back && s.back.state === "second" && idle() }, function () { check("the test run of updates in the background gets through its first part", s.back.state === "second" && !text("did not get through"), JSON.stringify(s.back)); s.act("/api/background?on=0") }],
        [function () { return s.back.state === "off" && idle() }, function () { check("and can be switched off", s.back.state === "off", ""); last.open() }],
        [idle, function () { check("the info page opens", last.visible, ""); last.visible = false; last = having("files"); last.open() }],
        [idle, function () { check("the USB page opens", last.visible, ""); last.visible = false; check("there are updates", old() > 1, old()); tap("Update all") }],
        [function () { return s.busy || button("Yes") }, function () { if (button("Yes")) tap("Yes") }],
        [function () { return s.busy }, function () { rows("while apps are updated", s.offers.length) }],
        [function () { return idle() && old() === 0 }, function () { check("all are up to date", old() === 0, old()); s.tab = "installed" }],
        [idle, function () { rows("installed, after the updates", s.installed.length); s.tab = "repos" }],
        [idle, function () { rows("the repositories are still there", 3); check("none is added automatically so far", !s.autoAdd, ""); s.act("/api/auto-add?on=1") }],
        [function () { return s.autoAdd && read(8) }, function () { rows("those that Discover found were added automatically, but for the one that was removed", 8); check("they say so", s.repos.filter(function (r) { return r.auto }).length === 5, JSON.stringify(s.repos)); s.act("/api/auto-add?on=0") }],
        [function () { return !s.autoAdd && idle() }, function () { rows("they stay when that is switched off", 8); var l = list(); l.contentY = 150; w.place = top(); s.switchRepo(3, false) }],
        [function () { return s.repos[3].on === false && idle() }, function () { rows("one far down was switched off", 8) }],
        [idle, function () { stays("the list stays where it is"); s.switchRepo(3, true) }],       // a step later: this Qt lets the timer in while it makes the rows anew
        [function () { return s.repos[3].on !== false && read(8) }, function () { rows("and on again", 8) }],
        [idle, function () { stays("the list still stays where it is"); s.tab = "installed"; last = s.installed.length }],
        [idle, function () { check("starting with the car is not offered", !button("Start with car") && !button("Starts with car"), ""); tap("Uninstall") }],
        [idle, function () { tap("Yes") }],
        [function () { return s.installed.length === last - 1 && idle() && list().count === last - 1 }, function () {        // its card takes a moment to close
            check("an app is uninstalled, and the banner says so without a dialog", s.outcome && /removed$/.test(s.outcome.title) && !!text(s.outcome.title) && !having("selfUpdate").visible && s.removing === "", JSON.stringify(s.outcome))
            if (last > 1) rows("installed, without the one that is gone", last - 1); console.log("THE END"); Qt.quit() }]]
    property var place: null
    property int sets: 0
    function top() { var l = list(), y = l.contentY + 12, r = l.itemAt(l.width / 2, y); return { row: l.indexAt(l.width / 2, y), y: r ? r.y - l.contentY : 999, from: l.contentY + " of " + l.originY } }       // what one sees: this Qt moves originY about
    function stays(what) { var t = top(); check(what, w.place.row > 0 && t.row === w.place.row && Math.abs(t.y - w.place.y) < 2, JSON.stringify([w.place, t])) }
    function words() { var r = []; each(s, function (c) { if (typeof c.text === "string" && c.text !== "" && c.wrapMode !== undefined && seen(c)) r.push(c.text.substr(0, 40)) }); return JSON.stringify([s.notice, r.slice(-12)]) }       // what is on the screen, the topmost last
    property int at: 0
    property int waited: 0
    Timer { interval: 100; running: true; repeat: true
            onTriggered: { var f = steps[at]; if (!f || ++waited < 4) return; if (!f[0]() && waited < 100) return; if (waited >= 100) check("step " + at + " came to its end in 10 seconds", false, words()); waited = 0; at++; f[1]() } }
}
"""

# What moves, and what can be called off: with downloads that take a while
MOVES = """    property string which: ""
    function how() { for (var i = 0; i < s.offers.length; i++) if (s.offers[i].app.id === which) return s.offers[i].app.state; return "" }
    function count(name) { var n = 0; each(s, function (c) { if (c.objectName === name && seen(c)) n++ }); return n }
    function pick() { for (var i = 0; i < s.offers.length; i++) { var o = s.offers[i]; if (!s.hasToChoose(o) && o.app.state === "available" && o.app.supported !== false) { which = o.app.id; return o.app } } return null }       // only one repository has it: no question
    function show() { var l = list(); for (var i = 0; i < l.count; i++) if (l.model[i].app.id === which) l.positionViewAtIndex(i, 1) }
    function mine(label) { var r = null; each(s, function (c) { if (c.label === label && c.clicked && seen(c)) for (var p = c; p && p !== w; p = p.parent) if (p.app && p.app.id === which) r = c }); return r }       // on its card
    function press(label) { var b = mine(label); check("its card has a button " + label, !!b, which); if (b) b.clicked() }
    property int ticks: 0
    property var steps: [
        [function () { return read(2) && having("asking").visible }, function () { last = having("asking"); tap("No thanks") }],
        [function () { return s.telemetry.asked && read(2) }, function () { last = having("channelAsked"); last.open(called("settingsIcon")) }],
        [function () { return !!text("Show notifications") }, function () { check("the settings open out of their button", last.visible && called("settingsGear").x < 130, called("settingsGear").x); last.close() }],
        [function () { return !last.visible }, function () { check("and go back into it", !last.visible, ""); last = having("logsAsked"); last.open(called("infoIcon")) }],
        [idle, function () { check("the page about the unit too", last.visible && !!text("About this unit"), ""); last.close(); s.switchRepo(1, false) }],        // both have an app with that ID: it would ask from where
        [function () { return !last.visible && s.repos[1].on === false && idle() && !!pick() }, function () { check("an update that is no longer offered is not taken for one that was installed", !called("landingTick"), ""); show() }],
        [idle, function () { ticks = count("hereBadge"); press("Install") }],
        [function () { return s.updating || button("Yes") }, function () { if (button("Yes")) tap("Yes") }],
        [function () { return s.updating && s.loaded > 0 && !!mine("Cancel") }, function () { check("an app is on its way, with a cross to call it off", how() === "available" && s.st.queue[0].id === which, how()); press("Cancel") }],
        [function () { return idle() && !mine("Cancel") }, function () { check("called off: it is not installed, and nobody complains", how() === "available" && !s.outcome && s.notice === "" && s.st.job.error === "", JSON.stringify([how(), s.outcome, s.notice, s.st.job])); s.openPage(which, "x") }],
        [function () { page = called("appPage"); return page && page.grown === 1 && !!button("Install") }, function () { page.close() }],
        [function () { return !called("appPage") }, function () { press("Install") }],
        [function () { return s.updating && s.loaded > 0 }, function () { }],
        [function () { return s.updating && s.loaded < 0 && s.st.job.phase !== "starting" && !button("Cancel") }, function () { check("downloaded: there is no cross any more", !button("Cancel"), "") }],
        [function () { return !!called("landingTick") }, function () { check("installed: a tick is in the place of the ring", how() === "installed", how()) }],
        [function () { return !called("landingTick") }, function () { check("and stays at its picture", count("hereBadge") === ticks + 1, count("hereBadge") + " of " + (ticks + 1)); press("Options") }],
        [function () { return !!mine("Uninstall") }, function () { check("the dots bring out what can be done with it", !!mine("Fewer options"), ""); press("Uninstall") }],
        [function () { return s.removing !== "" || button("Yes") }, function () { if (button("Yes")) tap("Yes") }],
        [function () { return !!called("bin") }, function () { check("removed: it goes into the bin", how() === "available", how()) }],
        [function () { return !called("bin") && idle() }, function () { check("and can be installed again, in the same place", !!mine("Install") && count("hereBadge") === ticks, count("hereBadge")); last = s.installed.length; s.tab = "installed" }],
        [function () { return !!button("Uninstall") }, function () { rows("those that can be managed", last); tap("Uninstall") }],
        [function () { return s.removing !== "" || button("Yes") }, function () { if (button("Yes")) tap("Yes") }],
        [function () { return !!called("bin") }, function () { check("one that goes keeps its card until it is in the bin", list().count === last, list().count) }],
        [function () { return list().count === last - 1 }, function () { check("then the list is one shorter", list().count === last - 1 && !called("bin"), list().count); console.log("THE END"); Qt.quit() }]]
"""

# The apps as tiles, and as pictures alone
TILES = """    property string which: ""
    function how() { for (var i = 0; i < s.offers.length; i++) if (s.offers[i].app.id === which) return s.offers[i].app.state; return "" }
    function count(name) { var n = 0; each(s, function (c) { if (c.objectName === name && seen(c)) n++ }); return n }
    function pick() { for (var i = 0; i < s.offers.length; i++) { var o = s.offers[i]; if (!s.hasToChoose(o) && o.app.state === "available" && o.app.supported !== false) { which = o.app.id; return o.app } } return null }       // only one repository has it: no question
    function show() { var l = list(); for (var i = 0; i < l.count; i++) if (l.model[i].app.id === which) l.positionViewAtIndex(i, 1) }
    function mine(label) { var r = null; each(s, function (c) { if (c.label === label && c.clicked && seen(c)) for (var p = c; p && p !== w; p = p.parent) if (p.app && p.app.id === which) r = c }); return r }       // on its card
    function press(label) { var b = mine(label); check("its card has a button " + label, !!b, which); if (b) b.clicked() }
    function tile() { var r = null; each(s, function (c) { if (c.callOff && c.app && c.app.id === which && seen(c)) r = c }); return r }
    function drawn() { var n = 0; each(s, function (c) { if (c.callOff && c.app && seen(c) && c.opacity === 1 && c.width > 60) n++ }); return n }
    function all(what) { var l = list(); check(what, l && l.across >= 3 && l.count === Math.ceil(s.offers.length / l.across) && drawn() >= Math.min(l.across, s.offers.length) && Math.abs(l.contentY - l.originY) < 1, l ? l.count + " rows of " + l.across + ", " + drawn() + " drawn" : "no list") }
    property var steps: [
        [function () { return read(2) && having("asking").visible }, function () { last = having("asking"); tap("No thanks") }],
        [function () { return s.telemetry.asked && read(2) }, function () { check("a list as shipped", s.view === "list" && !drawn(), s.view); tap("Change view") }],
        [function () { return !!button("Pictures and names") }, function () { tap("Pictures and names") }],
        [function () { return s.view === "names" && !!button("Change view") && list().arrive === 1 }, function () { all("the apps are there as tiles"); check("with their names", !!text(s.offers[0].app.name), ""); tap("Change view") }],
        [function () { return !!button("Pictures only") }, function () { tap("Pictures only") }],
        [function () { return s.view === "pictures" && !!button("Change view") && list().arrive === 1 }, function () { all("and as pictures alone"); check("without their names", !text(s.offers[0].app.name), ""); s.switchRepo(1, false) }],
        [function () { return s.repos[1].on === false && idle() && !!pick() && !!tile() }, function () { check("the service keeps that", s.st.view === "pictures", s.st.view); tile().open() }],
        [function () { page = called("appPage"); return page && page.grown === 1 }, function () { check("a tile opens its page", page.appId === which && how() === "available", page.appId); page.close() }],
        [function () { return !called("appPage") }, function () { tile().fired = false; tile().charge = 0.9 }],
        [function () { return !!called("holdDisc") }, function () { check("the disc of a long touch", tile().full > 0.5, tile().full); tile().charge = 0; tile().act() }],
        [function () { return s.updating || button("Yes") }, function () { if (button("Yes")) tap("Yes") }],
        [function () { return s.updating && s.loaded > 0 && tile().stops }, function () { check("it is on its way, and shows how far that is", how() === "available" && !!called("crossBadge") && !called("holdDisc"), how()); tile().callOff() }],
        [function () { return idle() && !tile().coming }, function () { check("the cross calls it off", how() === "available" && s.notice === "" && !s.outcome, s.notice); tile().act() }],
        [function () { return !!called("landingTick") }, function () { check("installed: a tick is in the place of the ring", how() === "installed", how()) }],
        [function () { return !called("landingTick") && idle() }, function () { check("and stays on its picture", tile().here && !tile().canInstall, ""); tile().open() }],
        [function () { page = called("appPage"); return page && page.grown === 1 }, function () { check("one that is here opens its page", page.appId === which, page.appId); page.close() }],
        [function () { return !called("appPage") }, function () { s.tab = "installed" }],
        [function () { return !!button("Uninstall") }, function () { check("what is installed stays a list", !button("Change view") && list().count === s.installed.length, list().count); s.tab = "apps" }],
        [function () { return !!button("Change view") }, function () { tap("Change view") }],
        [function () { return !!button("List") }, function () { tap("List") }],
        [function () { return s.view === "list" && !!button("Change view") }, function () { rows("and the cards again", s.offers.length); console.log("THE END"); Qt.quit() }]]
"""


# The colours after the car's mood light: what the screen makes of each, when it changes while everything is there
MOODS = """import QtQuick 2.0
Item {
    id: w; width: 748; height: 856
    property string dir: "@QML@/"
    function tr(s) { return s }
    Loader { id: made; source: w.dir + "Paint.qml" }
    property var paint: made.item
    function check(what, ok, more) { console.log((ok ? "ok    " : "FAIL  ") + what + (ok ? "" : "  -> " + more)) }
    function each(item, f) { for (var i = 0; i < item.children.length; i++) { f(item.children[i]); each(item.children[i], f) } }
    function part(name, more) { var c = Qt.createComponent(dir + name + ".qml"); if (c.status !== Component.Ready) console.log(c.errorString()); return c.createObject(w, more) }
    Component.onCompleted: {
        paint.mood = 8                         // another one first: everything has to follow
        var s = part("Store", { "width": 748, "height": 856 }), b = part("StoreButton", { "width": 90, "height": 60, "icon": "icon-install.png" }), r = part("ProgressRing", { "width": 80, "height": 80, "part": 0.5 })
        paint.mood = @SAID@
        var seen = [], wrong = []
        function look(i) { each(i, function (c) { if (c.source !== undefined && c.sourceSize !== undefined && String(c.source).indexOf("icon-") > 0) { var n = String(c.source).split("/").pop(); seen.push(n); if (c.status !== Image.Ready) wrong.push(n) } }) }
        look(s); look(b); look(r)
        check("'@SAID@': the whole screen has the background @SURFACE@", String(s.color) === "@SURFACE@", s.color)
        check("'@SAID@': the button has the colour @PRIMARY@", String(b.color) === "@PRIMARY@", b.color)
        check("'@SAID@': the icons go with it, and are there", seen.length > 5 && !wrong.length && seen.indexOf("@RING@") >= 0 && seen.indexOf("@INSTALL@") >= 0, JSON.stringify([wrong, seen]))
        console.log("THE END"); over.start()
    }
    Timer { id: over; interval: 50; onTriggered: Qt.quit() }         // not at once: nobody listens before the window is there
}
"""


def moods(q, env):
    """-> what it printed, and how many of its checks were good"""
    text = open(os.path.join(HERE, "qml", "Material.js"), encoding="utf-8").read()
    rows = {n: re.findall(r'"(#\w+)"', row) for n, row in re.findall(r'^    "(\d)": \[(.*?)\]', text, re.S | re.M)}
    colours = open(os.path.join(HERE, "qml", "Paint.qml"), encoding="utf-8").read()
    usual = [re.search(r'property string %s: "(#\w+)"' % n, colours).group(1) for n in ("surface", "primary")]
    runs = [(s, usual, "icon-ring.png", "icon-install.png") for s in ("0", "1", "9")] + [(n, (r[0], r[10]), "icon-ring-%s.png" % n, "icon-install-mood.png") for n, r in sorted(rows.items())]
    jobs = []
    for i, (said, (surface, primary), ring, install) in enumerate(runs):
        path = os.path.join(HERE, "build", "qt51", "driver-mood-%d.qml" % i)
        text = MOODS
        for k, v in (("@QML@", "file:///" + os.path.join(HERE, "qml").replace("\\", "/")), ("@SAID@", said), ("@SURFACE@", surface), ("@PRIMARY@", primary), ("@RING@", ring), ("@INSTALL@", install)):
            text = text.replace(k, v)
        open(path, "w").write(text)
        jobs.append(subprocess.Popen([os.path.join(q, "qmlscene.exe"), path], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    good = total = 0
    print("---- moods")
    for (said, _, _, _), p in zip(runs, jobs):
        try:
            lines = [x.strip() for x in p.communicate(timeout=20)[0].decode("utf-8", "replace").splitlines() if x.strip()]
        except subprocess.TimeoutExpired:
            p.kill()
            lines = ["it did not end"]
        bad = [x for x in lines if not x.startswith("ok  ") and "THE END" not in x and not any(s in x for s in QUIET)]
        ok = [x for x in lines if x.startswith("ok  ")]
        total += 3
        good += len(ok) if not bad else 0
        print("%s  %r: %d of 3%s" % ("ok  " if len(ok) == 3 and not bad else "FAIL", said, len(ok), "".join("\n        " + b for b in bad[:12])))
    return good, total


def qt():
    d = os.path.join(HERE, "build", "qt51")
    q = os.path.join(d, "Lib", "site-packages", "PyQt5")
    if not os.path.isfile(os.path.join(q, "qmlscene.exe")):
        os.makedirs(d, exist_ok=True)
        exe = os.path.join(d, FILE)
        if not os.path.isfile(exe):
            print("downloading", FROM)
            with urllib.request.urlopen(urllib.request.Request(FROM, headers={"User-Agent": "curl/8"}), timeout=120) as r, open(exe + ".part", "wb") as f:
                shutil.copyfileobj(r, f)
            os.replace(exe + ".part", exe)
        if hashlib.sha256(open(exe, "rb").read()).hexdigest() != SHA256:
            sys.exit("%s is not the file that it should be: delete it" % exe)
        z = shutil.which("7z") or r"C:\Program Files\7-Zip\7z.exe"
        subprocess.check_call([z, "x", "-y", "-bd", "-o" + d, exe, r"Lib\site-packages\PyQt5\*.dll", r"Lib\site-packages\PyQt5\qmlscene.exe", r"Lib\site-packages\PyQt5\qml", r"Lib\site-packages\PyQt5\plugins"], stdout=subprocess.DEVNULL)
    return q


def main():
    q = qt()
    sys.path[:0] = [os.path.join(HERE, "tools"), os.path.join(HERE, "tests")]
    import preview
    good = total = 0
    if len(sys.argv) < 2 or "moods" in sys.argv:
        good, total = moods(q, dict(os.environ, PATH=q + os.pathsep + os.environ["PATH"], QML2_IMPORT_PATH=os.path.join(q, "qml"), QT_QPA_PLATFORM_PLUGIN_PATH=os.path.join(q, "plugins", "platforms")))
    for run in [a for a in sys.argv[1:] if a.split("-")[0] in SIZES] or ([] if len(sys.argv) > 1 else [n + m for m in ("", "-moves", "-tiles") for n in SIZES]):
        name, moves = run.split("-")[0], "-" in run
        preview.stop_service()
        time.sleep(0.3)
        if preview.answers():
            sys.exit("something else already answers on 127.0.0.1:47110: close it first")
        options, ca = main.demo = getattr(main, "demo", None) or preview.demo()
        preview.prepare(True, ca)
        preview.demo_installed()
        subprocess.Popen([os.path.join(preview.STORE, preview.EXE), "--root", preview.ROOT, "--quick", "--telemetry", "preview"] + (["--slow"] if moves else []) + options, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        text = DRIVER.replace("@QML@", "file:///" + os.path.join(HERE, "qml").replace("\\", "/")).replace("@W@", str(SIZES[name][0])).replace("@H@", str(SIZES[name][1]))
        if moves:
            i, j = text.index("    property var steps: ["), text.index("    property var place: null")
            text = text[:i] + (TILES if run.endswith("-tiles") else MOVES) + text[j:]
            text = text.replace("waited < 100", "waited < 200").replace("waited >= 100", "waited >= 200").replace("in 10 seconds", "in 20 seconds")
        path = os.path.join(HERE, "build", "qt51", "driver-%s.qml" % run)
        open(path, "w").write(text)
        env = dict(os.environ, PATH=q + os.pathsep + os.environ["PATH"], QML2_IMPORT_PATH=os.path.join(q, "qml"), QT_QPA_PLATFORM_PLUGIN_PATH=os.path.join(q, "plugins", "platforms"))
        p = subprocess.Popen([os.path.join(q, "qmlscene.exe"), path], env=env, stdout=open(path[:-4] + ".out", "wb"), stderr=subprocess.STDOUT)      # to be read on the way
        ended = True
        try:
            p.wait(timeout=120)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            ended = False
        preview.stop_service()
        out = open(path[:-4] + ".out", "rb").read()
        lines = [x.strip() for x in out.decode("utf-8", "replace").splitlines() if x.strip()]
        said = [x for x in lines if x.startswith(("ok  ", "FAIL"))]
        bad = [x for x in lines if x not in said and "THE END" not in x and not any(s in x for s in QUIET)]
        print("---- %s, %d x %d" % ((run,) + SIZES[name]))
        for x in said + ["%s  every step was reached" % ("ok  " if ended and p.returncode == 0 and any("THE END" in x for x in lines) else "FAIL"), "%s  Qt 5.1 has nothing to complain about%s" % ("FAIL" if bad else "ok  ", "".join("\n        " + b for b in sorted(set(bad))[:12]))]:
            print(x)
            total += 1
            good += x.startswith("ok")
    print("%d of %d checks passed" % (good, total))
    return 0 if good == total else 1


if __name__ == "__main__":
    sys.exit(main())
