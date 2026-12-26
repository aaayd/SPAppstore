#!/usr/bin/env python3
"""SPAppstore - test of the screen on a PC: the real QML against a stand-in for the service.

  python tests/screen.py [folder [part]]      the folder gets pictures of the screen; part: one of PARTS below

When it looks for updates by itself, what works while a refresh hangs, and the bar along the
bottom. All of it takes about four minutes; the parts can run at the same time. Needs PySide6, and without
a part the port 47110, so close the preview."""
import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.parse

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from PySide6.QtCore import Q_ARG, QMetaObject, QEventLoop, QPoint, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "main.qml")
svc = {"looks": 0, "offline": False, "until": 0, "version": "1", "posts": [], "installed": True, "kind": "refresh", "can": "3.2", "any": False, "branch": "main", "repos": True,
       "discover": {"looking": False, "checked": 0, "total": 0, "skipped": 0, "error": "", "found": []}}
results = []
PARTS = ("usb", "retry", "discover", "info", "versions", "lists", "apps", "queue")
part = sys.argv[2] if len(sys.argv) > 2 else ""
PORT = 47110 + (PARTS.index(part) + 1 if part else 0)     # 47110 is where the screen looks by itself


class Service(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, o):
        b = json.dumps(o).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        svc["posts"].append(self.path)
        if self.path.startswith("/api/ihu-any"):
            svc["any"] = self.path.endswith("1")
        if self.path.startswith("/api/ask?"):
            svc["ask-install" if "what=install" in self.path else "ask"] = self.path.endswith("1")
        if self.path.startswith("/api/logs/keep?days="):
            svc["log-days"] = int(self.path.split("=")[1])
        if self.path == "/api/cache/clear":
            svc["cleared"] = True
        if self.path.startswith("/api/queue?") and "queue-kind" in svc:
            svc.update(kind="update", until=time.time() + 60)
        if self.path.startswith("/api/refresh"):
            svc["looks"] += 1
            svc.update(kind="refresh", until=time.time() + svc.get("long", 0.4))
        if self.path.startswith("/api/uninstall"):
            svc.update(kind="uninstall", until=time.time() + 0.4, installed=False)
        if self.path.startswith("/api/discover"):
            svc.update(discover=svc.get("finds", svc["discover"]))
        if self.path.startswith("/api/repo/add"):
            if svc.get("full"):
                self.answer({"ok": False, "error": "The repository list is full."})
                return
            for f in svc["discover"]["found"]:
                f["added"] = f["added"] or f["full"] == urllib.parse.unquote(self.path.split("url=")[1])
        if self.path.startswith("/api/repo/switch"):
            svc["on"] = self.path.endswith("1")
        if self.path.startswith("/api/repo/branch"):
            svc["branch"] = self.path.split("name=")[1]
        if self.path.startswith("/api/channel"):
            svc["channel"] = self.path.split("name=")[1]
        if self.path.startswith("/api/autostart"):
            svc["auto"] = self.path.split("id=")[1]
        if self.path.startswith("/api/usb/look"):
            if "open=" in self.path or "up=" in self.path:
                svc.update(dir="My apps\\Games" if "open=" in self.path else "")
            svc["look"] = svc.get("look", 0) + 1
        if self.path == "/api/logs/save":
            self.answer({"ok": True, "said": "2 logs saved"} if svc.get("stick") else {"ok": False, "error": "No USB stick found."})
            return
        self.answer({"ok": True})

    def do_GET(self):
        if self.path.startswith("/api/icon"):
            data = open(os.path.join(os.path.dirname(os.path.dirname(QML)), "assets", "icon.png"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/api/discover/apps"):
            svc["gets"] = svc.get("gets", []) + [self.path]
            self.answer({"apps": [{"id": "0x%08X" % (0x70 + i), "name": n, "supported": not i, "summary": s} for i, (n, s) in enumerate((("Weather", "The weather where you are, told in a sentence that needs more than one line on this screen."), ("Radio", "Plays <b>radio</b>."), ("Bare", "")))]})
            return
        bad = svc["offline"]
        self.answer({
            "version": svc["version"], "ihu": "3.2", "ihuCan": svc["can"], "board": "revision 5, structure 0x00010000", "ihuAny": svc["any"], "addAsk": svc.get("ask", True), "installAsk": svc.get("ask-install", True), "logDays": svc.get("log-days", 30), "freeMb": 1, "autostart": svc.get("auto", "0x00000000"), "restartNeeded": False, "allowed": True,
            "job": {"running": time.time() < svc["until"], "live": False, "done": svc.get("job-done", 0), "total": svc.get("job-total", 0), "kind": svc["kind"], "phase": svc.get("phase", "x"), "app": svc.get("job-app", "A"), "error": ""},
            "update": {"source": True, "available": not bad and not svc.get("newest"), "pending": False, "size": 1, "version": "9", "error": "Cannot reach x" if bad else "", "older": svc.get("older", []), "previous": svc.get("before"),
                       "canBeta": True, "channel": svc.get("channel", ""), "channels": svc.get("channels", []), "newestCode": svc.get("newestCode", 0)},
            "storeId": "0x000000C1", "queue": svc.get("queue", []), "usb": {"stick": svc.get("plugged", False), "looking": False, "look": svc.get("look", 0), "more": 0, "dir": svc.get("dir", ""), "folders": svc.get("folders", []), "files": svc.get("files", [])}, "discover": svc["discover"],
            "repos": [{"index": 0, "on": svc.get("on", True), "apps": 1, "loaded": not bad, "url": "u", "label": "a/b", "name": "n", "branch": svc["branch"], "defaultBranch": "main", "noBranches": False, "branches": svc.get("branches", ["main"]), "error": "Cannot reach x" if bad else ""}] if svc["repos"] is True else svc["repos"] or [],
            "apps": svc["apps"] if svc.get("apps") is not None else [{"repo": 0, "id": "0x%x" % (i + 1), "size": 1, "versionCode": 1, "state": svc.get("state", "available"), "name": "A", "version": "1", "summary": "", "author": "",
                      "installedVersion": "", "conflict": "B" if svc.get("state") == "conflict" else "", "supported": True, "madeFor": not svc["any"], "ihu": "", "icon": svc.get("icon", ""), "versions": svc.get("versions", [])} for i in range(svc.get("many", 1))],
            "installed": [{"id": "0x1", "name": "A", "version": "1", "versionCode": 1, "icon": svc.get("icon", ""), "repo": "u", "repoLabel": "a/b", "previous": svc.get("kept")}] if svc["installed"] is True else svc["installed"] or []})


def wait(s):
    loop = QEventLoop()
    QTimer.singleShot(int(s * 1000), loop.quit)
    loop.exec()


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -> %s" % (detail,)))


def main():
    try:
        http.server.ThreadingHTTPServer.allow_reuse_address = False      # Windows would let two runs share the port
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Service)
    except OSError:
        sys.exit("port %d is in use: close the preview first" % PORT)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    app = QGuiApplication([])
    app.setFont(QFont("Segoe UI"))                  # about as wide as the unit's own
    # The unit's Qt 5.1 was built without drag and drop: naming any of it stops the whole screen from loading (0.1.12, 0.1.13)
    lacking = re.compile(r"\bdrag\s*[.{]|\bDrag\b|\bDropArea\b|import QtQuick 2\.[1-9]|import Qt(?!Quick 2\.0)")
    bad = ["%s:%d" % (f, n) for f in sorted(os.listdir(os.path.dirname(QML))) if f.endswith(".qml")
           for n, line in enumerate(open(os.path.join(os.path.dirname(QML), f), encoding="utf-8"), 1) if lacking.search(line.split("//")[0])]
    check("the screen uses nothing that the unit's Qt lacks", not bad, bad)
    warnings = []
    view = QQuickView()
    view.engine().warnings.connect(lambda w: warnings.extend(x.toString() for x in w))
    view.setSource(QUrl.fromLocalFile(QML))
    if view.errors():
        sys.exit("\n".join(e.toString() for e in view.errors()))
    view.show()
    plane = view.rootObject()
    store = [c for c in plane.childItems() if c.property("lookTries") is not None][0]
    store.setProperty("api", "http://127.0.0.1:%d" % PORT)

    def button(label):
        """where the visible button with this text is: (left edge, the point to tap)"""
        todo = [plane]
        while todo:
            i = todo.pop()
            if i.isVisible():
                if i.property("label") == label:
                    p = i.mapToScene(QPointF(0, 0))
                    return p.x(), QPoint(int(p.x() + i.width() / 2), int(p.y() + i.height() / 2))
                todo += i.childItems()
        raise LookupError(label)

    def tap(label):
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, button(label)[1])
        wait(0.3)

    def picture(name):
        if len(sys.argv) > 1:
            view.grabWindow().save(os.path.join(sys.argv[1], name + ".png"))

    # ---- when it looks by itself
    looks = lambda: svc["looks"]
    plane.setProperty("layoutState", 3)
    wait(4)
    check("opening with a list already filled looks once", looks() == 1, looks())
    check("the screen has told the service that it came up", svc["posts"].count("/api/shown") == 1, svc["posts"])
    def there(label):
        try:
            return bool(button(label))
        except LookupError:
            return False
    check("the bar along the bottom has Full screen, and nothing else", button("Full screen")[1].y() > 900 and not there("Logs") and not there("Restart"))
    picture("apps")
    plane.setProperty("layoutState", 4)
    wait(2)
    check("full screen does not look again", looks() == 1, looks())
    check("in full screen there is no bar", not there("Full screen") and not there("Logs") and not there("Restart"))
    plane.setProperty("layoutState", 2)
    wait(1)
    plane.setProperty("layoutState", 3)
    wait(2.5)
    check("shown again within a minute: no look", looks() == 1, looks())
    plane.setProperty("layoutState", 2)
    store.setProperty("lookedAt", time.time() * 1000 - 61000)
    wait(2.5)
    check("hidden: no look", looks() == 1, looks())
    plane.setProperty("layoutState", 3)
    wait(3)
    check("shown again later: looks", looks() == 2, looks())

    # ---- the info icon
    def named(name):
        todo = [plane]
        while todo:
            i = todo.pop()
            if i.objectName() == name and i.isVisible():
                return i
            todo += i.childItems()

    def texts(item):
        out = [item.property("text")] if item.isVisible() and item.property("text") else []
        for c in item.childItems():
            out += texts(c) if c.isVisible() else []
        return out

    def tap_item(name):
        i = named(name)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint())
        wait(0.3)

    def labels(item):
        out = [item.property("label")] if item.property("label") else []
        for c in item.childItems():
            out += labels(c) if c.isVisible() else []
        return out

    def all_of(label):
        """where the visible buttons with this text are, from the top down"""
        todo, out = [plane], []
        while todo:
            i = todo.pop()
            if i.isVisible():
                todo += i.childItems()
                if i.property("label") == label:
                    out.append(i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint())
        return sorted(out, key=lambda p: p.y())

    def lowest(label):                                  # the keyboard's, and not what lies behind it
        return all_of(label)[-1]

    # ---- VBFs on a USB stick, and the version that was kept
    def usb_checks():
        def said():
            return named("usbSaid").property("text") if named("usbSaid") else ""

        def usb_file(n, state, **more):
            f = {"n": n, "id": "0x%08X" % (0x60 + n), "size": 2000000, "versionCode": 2, "self": False, "supported": True, "state": state, "file": "file%d.vbf" % n, "name": "App %d" % n,
                 "version": "2.%d" % n, "problem": "", "conflict": "", "installedVersion": "", "icon": ""}
            return dict(f, **more)

        tap("Repositories")
        tap("Install from USB")
        wait(2)
        check("USB: without a stick it says so", "No USB stick" in said(), said())
        svc["plugged"] = True
        wait(6)
        check("USB: it looks again by itself; a stick without VBFs is something else", "no .vbf files" in said(), said())
        svc["folders"] = ["Games", "Music"]
        wait(6)
        check("USB: folders are listed", said() == "" and "Games" in texts(plane) and not there("Back"), texts(plane))
        tap("Open")
        wait(2)
        check("USB: the folder that was tapped is opened, its place is shown, and there is a way back", [p for p in svc["posts"] if "&open=1" in p] and there("Back") and
              named("usbDir").property("text") == "My apps / Games", (svc["posts"][-3:], texts(plane)))
        svc["folders"] = ["Games"]
        svc["files"] = [usb_file(0, "available", icon="/api/icon?usb=0&look=1")]
        wait(2)
        picture("usb-folder")
        tap("Back")
        wait(2)
        check("USB: and back", "/api/usb/look?up=1" in svc["posts"] and not there("Back"), svc["posts"][-3:])
        svc["folders"] = []
        svc["files"] = [usb_file(0, "available", icon="/api/icon?usb=0&look=1"), usb_file(1, "update", installedVersion="1.9"), usb_file(2, "older", installedVersion="3.0"),
                        usb_file(3, "installed", installedVersion="2.3"), usb_file(4, "bad", name="file4.vbf", version="", problem="The VBF is damaged: it ends too early. Was it copied completely?"),
                        usb_file(5, "conflict", conflict="Radio"), usb_file(6, "update", id="0x000000C1", self=True, name="Homebrew", version="9.9", installedVersion="1")]
        wait(6)
        seen = texts(plane)
        check("USB: the files are listed by name, with what can be done", said() == "" and all(t in seen for t in ("App 0", "Install", "Update", "Go back", "Reinstall", "Not usable")) and
              any("ends too early" in t for t in seen), seen)
        picture("usb")
        tap("Reinstall")
        check("USB: it asks first, and says that the version before is kept", "Install App 3 2.3?" in texts(plane) and any("Version 2.3 is kept" in t for t in texts(plane)), texts(plane))
        picture("usb-ask")
        n = len(svc["posts"])
        tap("Cancel")
        check("USB: Cancel does nothing", not [p for p in svc["posts"][n:] if "install" in p])
        tap("Go back")
        tap("Yes")
        wait(1)
        check("USB: a yes installs that file of that list", "/api/usb/install?look=%d&n=2" % svc["look"] in svc["posts"], svc["posts"][-4:])
        for d in store.childItems():
            if d.property("result") is not None:
                d.setProperty("visible", False)
        svc["files"] = svc["files"][5:6]
        wait(2)
        tap("Install")
        check("USB: another app with the same ID gets a warning and a red button", "This conflicts with an installed app" in texts(plane) and there("Replace"), texts(plane))
        tap("Cancel")
        [c for c in store.childItems() if c.property("filesKey") is not None][0].setProperty("visible", False)

        # ---- the version that was kept
        svc["kept"] = {"versionCode": 1, "version": "0.9"}
        wait(2)
        tap("Installed")
        tap("Versions")
        check("a kept version can be gone back to, also where the numbers are the same", there("0.9  (the one before, kept here)") and there("1  (installed)"), texts(plane))
        picture("kept")
        tap("0.9  (the one before, kept here)")
        tap("Yes")
        wait(1)
        check("and that asks the service for it", "/api/previous?id=0x1" in svc["posts"], svc["posts"][-4:])
        for d in store.childItems():
            if d.property("result") is not None:
                d.setProperty("visible", False)
        svc["kept"] = None
        wait(2)
        tap("Repositories")

    # ---- without a connection it tries again by itself
    def retry_checks():
        svc["offline"] = True
        n = looks()
        plane.setProperty("layoutState", 2)
        store.setProperty("lookedAt", 0)
        wait(0.3)
        plane.setProperty("layoutState", 3)
        wait(4)
        check("offline: looked", looks() == n + 1, looks())
        wait(20)
        check("offline: tried again by itself", looks() == n + 2, looks())
        svc["offline"] = False
        wait(22)
        check("connection back: found", looks() == n + 3 and store.property("lookTries") == 0, looks())
        svc["version"] = "2"
        wait(3)
        check("a new service version is asked to look", looks() == n + 4, looks())

    # ---- repositories that others have published
    def discover_checks():
        def found(n, **more):
            return dict({"full": "user%d/sensus-apps" % n, "name": "Apps of user %d" % n, "apps": 2, "names": "Weather, Radio", "added": False}, **more)

        def first_add():
            """where the first Add button that is wholly inside the list is: others are there too, cut off at its edges"""
            box = named("discoverList")
            edge, todo, ys = box.mapToScene(QPointF(0, 0)).y(), [box], []
            while todo:
                i = todo.pop()
                todo += i.childItems()
                y = i.mapToScene(QPointF(0, 0)).y()
                if i.property("label") == "Add" and i.isVisible() and y >= edge and y + i.height() <= edge + box.height():
                    ys.append(QPoint(int(i.mapToScene(QPointF(i.width() / 2, 0)).x()), int(y + i.height() / 2)))
            return min(ys, key=lambda p: p.y())

        page = [c for c in store.childItems() if c.property("finding") is not None][0]

        def shown():
            v = page.property("shown")
            return v.toVariant() if hasattr(v, "toVariant") else v

        def accents():
            many[4].update(names="Gr\u00fc\u00dfe \u00c9t\u00e9")
            wait(2)
            QMetaObject.invokeMethod(page, "search", Q_ARG("QVariant", "grusse ete"))
            out = shown()
            QMetaObject.invokeMethod(page, "search", Q_ARG("QVariant", ""))
            return out

        def add_first():
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, first_add())
            wait(0.3)

        def said():
            return [named(x).property("text") if named(x) else "" for x in ("discoverSaid", "discoverError")]

        quiet = {"looking": False, "checked": 0, "total": 0, "skipped": 0, "error": "", "found": []}
        svc["repos"] = False
        wait(2)
        tap("Repositories")
        check("without repositories the page says what to do", any(t.startswith("None yet. Discover") for t in texts(plane)), texts(plane))
        picture("repos-none")
        svc["repos"] = True
        wait(2)
        xs = [button(b) for b in ("Discover", "Add repository", "Install from USB", "Refresh", "Edit", "Remove", "Switch off a/b")]
        check("the page has every way to get apps, and the list below them", max(p.y() for _, p in xs[:3]) < xs[3][1].y() < xs[4][1].y() == xs[5][1].y() == xs[6][1].y() and
              all(0 < p.x() < 768 for _, p in xs), xs)
        picture("repos-new")
        check("nothing is searched before Discover is opened", not [p for p in svc["posts"] if "discover" in p], svc["posts"])
        svc["finds"] = dict(quiet, looking=True)
        tap("Discover")
        wait(1)
        check("Discover searches, and says so", "/api/discover" in svc["posts"] and said() == ["Searching GitHub...", ""], (svc["posts"], said()))
        picture("discover-search")
        svc["discover"] = dict(quiet, looking=True, checked=3, total=8, found=[found(1), found(3)])
        wait(1.5)
        check("what was read is there while it goes on", "Reading repository 4 of 8..." in said() and "user3/sensus-apps" in texts(plane), said())
        picture("discover-reading")
        many = [found(i) for i in range(1, 13)]
        many[0].update(name="<b>Bold</b> <img src='http://127.0.0.1:9/x.png'>")
        many[1].update(added=True)
        many[2].update(full="a-user-with-a-long-name-0123456789/a-repository-with-quite-a-long-name", name="A repository whose maker had very much to say about it", apps=40,
                       names=", ".join("Application %d" % i for i in range(14)))
        many[3].update(apps=1, names="Weather")
        svc["discover"] = dict(quiet, checked=12, total=14, skipped=2, found=many)
        wait(2)
        t = texts(plane)
        check("the text of strangers is shown as it is", many[0]["name"] in t, t)
        check("those that are in the list are left out at first", not there("Added") and "user2/sensus-apps" not in t and "user4/sensus-apps" in t, t)
        tap("All")
        t = texts(plane)
        check("All shows them too, and they cannot be added again", there("Added") and "user2/sensus-apps" in t and "1 app: Weather" in t and "2 apps: Weather, Radio" in t, t)
        check("a list that is there needs no words above it", said() == ["", ""], said())
        picture("discover")
        picture("discover-all")
        n = len(svc["posts"])
        tap("Apps of user1/sensus-apps")
        wait(0.8)
        t = texts(plane)
        check("a touch on a repository lists its apps, and adds nothing", {"Weather", "Radio", "Bare", "2 apps", "Plays <b>radio</b>."} <= set(t) and any(x.startswith("The weather where") for x in t) and "" not in t and t.count("not for your IHU") == 2 and
              [p for p in svc["posts"][n:] if "repo" in p] == [] and svc["gets"][-1] == "/api/discover/apps?full=user1%2Fsensus-apps", (t, svc.get("gets")))
        picture("discover-open")
        tap("Apps of user1/sensus-apps")
        wait(0.5)
        check("another touch closes it again", "Radio" not in texts(plane), texts(plane))
        tap("Not added")
        check("and they can be left out again", not there("Added"))
        rows = named("discoverList")

        # ---- searching
        def search(words):
            tap("Search")
            check("Search opens the keyboard with what is searched for", there("Space") and not there("SHIFT"))
            tap("CLEAR")
            for c in words:
                tap("Space" if c == " " else c)

        search("4 weather")
        check("while typing it says how many fit", "1 repository matches." in texts(plane), texts(plane))
        picture("discover-keyboard")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lowest("Search"))
        wait(0.3)
        check("the search looks for every word, in names, addresses and apps", [x["full"] for x in shown()] == ["user4/sensus-apps"] and "4 weather" in texts(plane), shown())
        picture("discover-found")
        search("2 user2")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lowest("Search"))
        wait(0.3)
        check("one that fits, but is added, is told of", "only matches repositories that you have added" in said()[0] and there("Show added"), said())
        tap("Show added")
        check("and can be shown", [x["full"] for x in shown()] == ["user2/sensus-apps"], shown())
        search("zzz")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lowest("Search"))
        wait(0.3)
        check("nothing that fits is said in words", said()[0].startswith('Nothing matches "zzz"') and not there("Show added"), said())
        picture("discover-nothing")
        search("abc")
        tap("Cancel")
        check("Cancel leaves the search as it was", "zzz" in texts(plane))
        tap("Clear search")
        check("the cross empties the search", len(shown()) == 12, shown())
        tap("Not added")
        check("letters with accents are found without them", [x["full"] for x in accents()] == ["user5/sensus-apps"])
        rows.setProperty("contentY", 300)
        kept = rows.property("contentY")
        n = len(svc["posts"])
        add_first()
        t = texts(plane)
        check("Add asks first, with the warning", "Add this repository?" in t and any("full access to the head unit" in x for x in t) and svc["posts"][n:] == [], (t, svc["posts"][n:]))
        picture("discover-ask")
        tap("Yes")
        wait(2)
        new = [p for p in svc["posts"][n:] if "repo" in p or "refresh" in p]
        check("a yes adds it, reads it once, and stays on the page", len(new) == 2 and new[0].startswith("/api/repo/add?url=") and "%2F" in new[0] and new[1] == "/api/refresh" and named("discoverList"), new)
        check("what was just added stays, and says so", there("Added"))
        check("and the list stays where it was", rows.property("contentY") == kept, (rows.property("contentY"), kept))
        check("without the tick it keeps asking", not [p for p in svc["posts"] if "/api/ask" in p])
        add_first()
        tap("Don't show again")
        tap("Cancel")
        add_first()
        check("Cancel does not count, and the box starts empty", not named("neverBox").property("on") and not [p for p in svc["posts"] if "/api/ask" in p])
        tap("Don't show again")
        check("the box can be ticked", named("neverBox").property("on"))
        picture("discover-never")
        tap("Yes")
        wait(2)
        n = len(svc["posts"])
        check("a yes with the tick adds it and keeps the choice", "/api/ask?what=add&on=0" in svc["posts"], svc["posts"])
        add_first()
        wait(0.5)
        check("after that Add adds at once", not there("Yes") and [p for p in svc["posts"][n:] if "repo/add" in p], svc["posts"][n:])
        svc["full"] = True
        add_first()
        wait(1)
        check("why one could not be added is said on this page", said()[1] == "The repository list is full.", said())
        svc["full"] = False
        svc["finds"] = dict(quiet, error="The search is busy right now. Try again in a few minutes.")
        tap("Search again")
        wait(1)
        check("a search that failed says why, and can be tried again", "/api/discover?again=1" in svc["posts"] and "busy" in said()[1] and there("Try again"), (said(), svc["posts"][-3:]))
        picture("discover-error")
        tap("Close")
        tap_item("settingsIcon")
        tap("Ask before adding repositories")
        wait(0.5)
        check("the settings have a switch to be asked again", svc["ask"] and there("Ask before adding repositories"))
        tap("Close")
        tap("Discover")
        wait(0.5)
        svc["finds"] = quiet
        tap("Try again")
        wait(1)
        check("nothing found is something else", said() == ["No repositories were found.", ""], said())
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        svc["finds"] = dict(quiet, checked=12, total=12, found=many)
        tap("Search again")
        wait(1)
        check("home screen: the page fits", 499 < button("Close")[1].y() < first_add().y() < 880, first_add())
        check("home screen: the search is beside the title", abs(button("Search")[1].y() - button("Close")[1].y()) < 3 and button("All")[1].x() < button("Search again")[0], (button("Search"), button("All")))
        picture("small-discover")
        tap("Close")
        ys = [button(b)[1] for b in ("Discover", "Add repository", "Install from USB", "Refresh")]
        check("home screen: the ways to get apps are one row", len({p.y() for p in ys}) == 1 and ys[0].x() < ys[1].x() < ys[2].x() < ys[3].x() < 756 and
              button("Edit")[1].y() < button("Full screen")[1].y() - 40, ys)
        picture("small-repos-new")
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
            plane.setProperty(k, 0)
        wait(0.5)

    # ---- searching the apps, and the same app in several repositories
    def app_checks():
        def app(repo, n, name, code, state="available", **more):
            return dict({"repo": repo, "id": "0x%08X" % n, "size": 5000, "versionCode": code, "state": state, "name": name, "version": "%d.0" % code, "summary": "What it does", "author": "",
                         "installedVersion": "", "conflict": "", "supported": True, "madeFor": True, "ihu": "", "icon": "", "versions": []}, **more)

        def repo(i, label, name):
            return {"index": i, "on": True, "apps": 2, "loaded": True, "url": "https://%s" % label, "label": label, "name": name, "branch": "main", "defaultBranch": "main",
                    "noBranches": False, "branches": ["main"], "error": ""}

        def have(n, name, code, label):
            return {"id": "0x%08X" % n, "name": name, "version": "%d.0" % code, "versionCode": code, "icon": "", "repo": "https://%s" % label, "repoLabel": label, "previous": None}

        def rows():
            """the names of the apps on the screen, from the top down"""
            todo, out = [store], []
            while todo:
                i = todo.pop()
                todo += [c for c in i.childItems() if c.isVisible()]
                if i.property("app") is not None and i.property("conflict") is not None:
                    v = i.property("app")
                    v = v.toVariant() if hasattr(v, "toVariant") else v
                    out.append((i.mapToScene(QPointF(0, 0)).y(), v["name"], v["repo"], v["state"]))
            return [x[1:] for x in sorted(out)]

        def installs():
            return [p for p in svc["posts"] if p.startswith(("/api/install?", "/api/queue?"))]

        def done():
            wait(2)
            [c for c in store.childItems() if c.property("selfUpdate") is not None][0].setProperty("visible", False)

        svc["repos"] = [repo(0, "ann/apps", "Ann's apps"), repo(1, "bob/apps", "Bob's apps"), repo(2, "eve/apps", "Eve's apps")]
        svc.update(installed=[], newest=True)             # and no update of Homebrew: it has an Update button too
        svc["apps"] = [app(0, 1, "Weather", 2), app(0, 2, "Compass", 1), app(1, 1, "weather", 5, author="Zoe Zimmer"), app(1, 0xABC3, "Radio", 1, author="J\u00fcrgen"), app(2, 2, "Speedometer", 1), app(2, 1, "Weather", 9, supported=False)]
        wait(2)
        tap("Apps")
        check("an app that several repositories have is listed once, other apps with the same ID apart", [r[0] for r in rows()] == ["weather", "Compass", "Radio", "Speedometer"], rows())
        check("the newest that this unit can use stands for it", rows()[0][1] == 1, rows())
        check("it says how many repositories have it", "3 repositories" in texts(plane) and len([t for t in labels(plane) if t.startswith("Repositories of")]) == 1, texts(plane))
        picture("apps-several")

        # ---- searching
        def search(words):
            tap("Search")
            tap("CLEAR")
            for c in words:
                tap("Space" if c == " " else c)
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lowest("Search"))
            wait(0.3)

        tap("Search")
        tap("r")
        check("while typing it says how many match", any(t.endswith("apps match.") or t.endswith("app matches.") for t in texts(plane)), texts(plane))
        tap("Cancel")
        search("radio")
        check("apps can be searched for", [r[0] for r in rows()] == ["Radio"], rows())
        picture("apps-search")
        tap("Clear search")
        for words, what, want in (("eve", "the owner of a repository", ["weather", "Speedometer"]), ("bob s apps", "the name of a repository", ["weather", "Radio"]),
                                  ("jurgen", "the author", ["Radio"]), ("zimmer", "the author in any of its repositories", ["weather"]), ("0x0000abc3", "the package ID", ["Radio"]),
                                  ("0xabc3", "the package ID without its zeros", ["Radio"]), ("abc3", "the package ID without 0x", ["Radio"]), ("radio x", "nothing by a letter that is in every ID", [])):
            search(words)
            check("apps can be searched by " + what if want else "it finds " + what, [r[0] for r in rows()] == want, (words, rows()))
            tap("Clear search")
        search("zzz")
        check("nothing that matches is said in words", rows() == [] and any(t.startswith('Nothing matches "zzz"') for t in texts(plane)), texts(plane))
        picture("apps-nothing")
        tap("Clear search")
        check("the cross brings all of them back", len(rows()) == 4, rows())

        # ---- which repository
        tap("Repositories of weather")
        check("the chip lists the repositories, with the version each has", there("ann/apps  (2.0)") and there("bob/apps  (5.0)") and there("eve/apps  (not for this IHU)"), labels(plane))
        tap("eve/apps  (not for this IHU)")
        check("one that is not for this IHU cannot be chosen", there("ann/apps  (2.0)") and not there("Yes"))
        tap("Cancel")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Install")[0])
        wait(0.3)
        check("Install asks which repository, and installs nothing yet", named("sourcePage") is not None and "weather is in 3 of your repositories. It gets its updates from the one you choose." in texts(plane) and not installs(), texts(plane))
        picture("source")
        tap("ann/apps  (2.0)")
        check("then comes the usual question", "Install Weather 2.0?" in texts(plane) and any("From: ann/apps" in t for t in texts(plane)), texts(plane))
        tap("Yes")
        check("and it comes from the chosen one", installs() == ["/api/install?repo=0&id=0x00000001"], installs())
        done()

        # ---- different apps with one ID
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Install")[1])
        wait(0.3)
        check("different apps with one ID: it says that only one of them can be there", any("different apps with the same ID" in t for t in texts(plane)) and there("Compass  (1.0)") and
              there("Speedometer  (1.0)") and "Which app?" in texts(plane), texts(plane))
        picture("source-mixed")
        tap("Cancel")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Install")[2])
        wait(0.3)
        check("an app that only one repository has is not asked about", named("sourcePage") is None and "Install Radio 1.0?" in texts(plane), texts(plane))
        tap("Cancel")

        # ---- installed: it stays with its repository
        svc["installed"] = [have(1, "Weather", 2, "ann/apps")]
        svc["apps"] = [app(0, 1, "Weather", 2, "installed"), app(1, 1, "Weather", 5, "update"), app(1, 3, "Radio", 1)]
        svc["ask-install"] = False
        wait(2)
        check("a higher number in another repository is no update", rows()[0] == ("Weather", 0, "installed") and not there("Update") and there("Installed") and "From ann/apps" in texts(plane), (rows(), texts(plane)))
        picture("apps-from")
        n = len(installs())
        tap("Repositories of Weather")
        check("the list shows where it came from", "Weather 2.0 is installed from ann/apps, and gets its updates from there." in texts(plane), texts(plane))
        picture("source-installed")
        tap("bob/apps  (5.0)")
        check("going to another repository always asks, also with that switched off", "Get Weather from another repository?" in texts(plane) and named("neverBox") is None and len(installs()) == n, texts(plane))
        picture("source-move")
        tap("Yes")
        check("and is done after a yes", installs()[n:] == ["/api/queue?apps=1:0x00000001"], installs())
        done()
        svc["apps"] = [app(0, 1, "Weather", 3, "update"), app(1, 1, "Weather", 5, "update")]
        wait(2)
        n = len(installs())
        tap("Update")
        check("an update from its own repository needs no choice", installs()[n:] == ["/api/queue?apps=0:0x00000001"], (installs(), texts(plane)))
        done()
        svc["repos"] = svc["repos"][1:]
        for i, r in enumerate(svc["repos"]):
            r["index"] = i
        svc["apps"] = [app(0, 1, "Weather", 5, "update")]
        wait(2)
        n = len(installs())
        tap("Update")
        check("where its own repository is gone, another one still has to be agreed to", "Get Weather from another repository?" in texts(plane) and len(installs()) == n, texts(plane))
        tap("Cancel")

        # ---- the place on the home screen
        svc["repos"] = [repo(0, "ann/apps", "Ann's apps"), repo(1, "bob/apps", "Bob's apps"), repo(2, "eve/apps", "Eve's apps")]
        svc["installed"], svc["ask-install"] = [], True
        svc["apps"] = [app(r, 1, "Weather", r + 1) for r in range(3)] + [app(0, 10 + i, "App %d" % i, 1) for i in range(4)]
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        wait(2)
        p = all_of("Install")[0]
        p = all_of("Install")[0]
        check("home screen: the search and an app fit", 499 < button("Search")[1].y() < p.y() < button("Full screen")[1].y() - 40, p)
        picture("small-apps-several")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, p)
        wait(0.3)
        check("home screen: the choice fits", 499 < button("ann/apps  (1.0)")[1].y() < button("Cancel")[1].y() < 880, button("Cancel"))
        picture("small-source")
        tap("Cancel")
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
            plane.setProperty(k, 0)
        svc.update(apps=None, repos=True, installed=True, newest=False)
        wait(2)

    # ---- several apps updated one after the other, in the banner
    def queue_checks():
        def app(repo, n, name, code, state="update", **more):
            return dict({"repo": repo, "id": "0x%08X" % n, "size": 5000, "versionCode": code, "state": state, "name": name, "version": "%d.0" % code, "summary": "What it does", "author": "",
                         "installedVersion": "", "conflict": "", "supported": True, "madeFor": True, "ihu": "", "icon": "", "versions": []}, **more)

        def have(n, name, label):
            return {"id": "0x%08X" % n, "name": name, "version": "1.0", "versionCode": 1, "icon": "", "repo": "https://%s" % label, "repoLabel": label, "previous": None}

        def entry(n, name, state, **more):
            return dict({"id": "0x%08X" % n, "repo": 0, "state": state, "live": True, "update": True, "name": name, "error": ""}, **more)
        at = lambda y: [t for t in texts(plane) if t.startswith(y)]
        dialog = [c for c in store.childItems() if c.property("selfUpdate") is not None][0]
        queued = lambda: [p for p in svc["posts"] if p.startswith("/api/queue")]
        svc["queue-kind"] = True
        svc.update(newest=True)
        svc["repos"] = [{"index": i, "on": True, "apps": 9, "loaded": True, "url": "https://%s" % l, "label": l, "name": l, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}
                        for i, l in enumerate(("ann/apps", "bob/apps"))]
        svc["installed"] = [have(1, "Weather", "ann/apps")]
        others = [app(0, 20 + i, "App %02d" % i, 1, "available") for i in range(14)]
        svc["apps"] = [app(0, 1, "Weather", 2)] + others
        tap("Apps")
        wait(2)
        check("one update: only its own button", there("Update") and not there("Update all"), labels(plane))
        svc["installed"] = [have(1, "Weather", "ann/apps"), have(2, "Radio <b>", "ann/apps"), have(3, "Foreign", "ann/apps"), have(4, "Moved", "gone/apps"), have(5, "Trip", "ann/apps")]
        svc["apps"] = [app(0, 1, "Weather", 2), app(0, 2, "Radio <b>", 2), app(0, 3, "Foreign", 2, madeFor=False), app(0, 4, "Moved", 2), app(0, 5, "Trip", 2)] + others
        wait(2)
        check("several: a card with their names, but not those that have a question of their own", there("Update all") and {"3 of 5 updates can go in together", "Weather, Radio <b>, Trip"} <= set(texts(plane)), texts(plane))
        save = svc["apps"]
        svc["apps"] = [a for a in save if a["name"] not in ("Foreign", "Moved")]
        wait(2)
        check("and otherwise simply how many there are", "3 apps have an update" in texts(plane), texts(plane))
        picture("updates")
        svc["apps"] = save
        wait(2)
        tap("Repositories")
        check("not on the Repositories tab", not there("Update all"))
        tap("Installed")
        check("but on the Installed tab", there("Update all"))
        tap("Apps")
        tap("Update all")
        check("it asks first, and names them", "Update 3 apps?" in texts(plane) and at("Weather, Radio <b>, Trip") and not queued(), texts(plane))
        picture("updates-ask")
        svc["queue"] = [entry(1, "Weather", "running"), entry(2, "Radio <b>", "waiting"), entry(5, "Trip", "waiting")]
        svc.update({"phase": "downloading", "job-app": "Weather", "job-done": 3000000, "job-total": 4000000})
        tap("Yes")
        wait(1.5)
        check("then all of them are asked for at once", queued() == ["/api/queue?apps=0:0x00000001,0:0x00000002,0:0x00000005"], queued())
        t = texts(plane)
        check("the banner says which one it is at", {"Updating Weather", "Downloading  2.9 MB of 3.8 MB", "1 of 3"} <= set(t) and not dialog.isVisible() and not there("Update all"), t)
        check("the list says which are on their way", there("Updating") and there("Waiting"), labels(plane))
        picture("updating")

        # ---- the app can be used meanwhile
        tap("Settings") if there("Settings") else tap_item("settingsIcon")
        check("the settings open while it goes on", named("settingsList") is not None)
        tap("Close")
        lists = []

        def find(i):
            if i.property("rowX") is not None and i.property("rows") is not None and i.isVisible():
                lists.append(i)
            for c in i.childItems():
                find(c)
        find(plane)
        rows = lists[0]
        rows.setProperty("contentY", rows.property("originY") + 900)
        wait(0.4)
        y = rows.property("contentY")
        svc["queue"][0]["state"], svc["queue"][1]["state"] = "done", "running"
        svc["job-app"] = "Radio <b>"
        svc["apps"] = [app(0, 1, "Weather", 2, "installed")] + svc["apps"][1:]
        wait(1.5)
        check("the list stays where it is when an app is done", abs(rows.property("contentY") - y) < 2 and y > 800 and "2 of 3" in texts(plane), (y, rows.property("contentY"), texts(plane)))
        n = len(queued())
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Install")[1])
        wait(0.3)
        tap("Yes")
        wait(1)
        check("another app can be added", len(queued()) == n + 1 and queued()[-1].startswith("/api/queue?apps=0:0x000000") and not dialog.isVisible(), queued())
        store.setProperty("tab", "installed")             # an app's button, which may be out of sight, says "Installed" too
        wait(0.3)
        n = len(svc["posts"])
        tap("Uninstall")
        check("but nothing is removed meanwhile", not there("Yes") and len(svc["posts"]) == n, texts(plane))
        tap("Apps")
        tap("Leave the rest")
        check("the cross leaves those that still wait", svc["posts"][-1] == "/api/queue/stop", svc["posts"][-2:])
        svc["queue"][2]["state"] = "skipped"
        svc["queue"][1].update(state="failed", error="Cannot reach ann (timeout).")
        svc["until"] = 0
        wait(1.5)
        t = texts(plane)
        check("at the end it says what went wrong", {"1 of 3 apps updated", "Radio <b>: Cannot reach ann (timeout).\n1 app was not started."} <= set(t) and not dialog.isVisible(), t)
        picture("updates-failed")
        wait(9)
        check("and that stays until it is closed", "1 of 3 apps updated" in texts(plane))
        tap("Close")
        wait(0.5)
        check("then it is gone", named("jobBanner") is None, texts(plane))

        # ---- one app, and all well
        svc["queue"] = [entry(2, "Radio <b>", "running")]
        svc.update({"phase": "handing over", "job-app": "Radio <b>", "job-done": 0, "job-total": 0})
        store.setProperty("tab", "installed")
        store.setProperty("tab", "apps")
        wait(0.5)
        rows.setProperty("contentY", rows.property("originY"))
        wait(0.3)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Update")[0])
        wait(0.3)
        tap("Yes")
        wait(1.2)
        t = texts(plane)
        check("one update goes in the banner too, without a count", {"Updating Radio <b>", "The unit is installing it"} <= set(t) and not [x for x in t if " of " in x] and not there("Leave the rest"), t)
        svc["queue"][0].update(state="done")
        svc["until"] = 0
        wait(1.5)
        check("then it says that it is ready", {"Radio <b> is updated", "Ready to use."} <= set(texts(plane)), texts(plane))
        picture("updates-done")
        wait(8)
        check("which goes by itself", named("jobBanner") is None, texts(plane))

        # ---- the place on the home screen
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        wait(2)
        check("home screen: the card and an app fit", 499 < button("Update all")[1].y() < all_of("Installed")[1].y() < button("Full screen")[1].y() - 40, (all_of("Installed"), button("Update all")))
        picture("small-updates")
        svc["queue"] = [entry(2, "Radio <b>", "running"), entry(5, "Trip", "waiting")]
        svc.update({"phase": "unpacking", "job-app": "Radio <b>"})
        tap("Update all")
        check("home screen: the question fits", 340 < button("Yes")[1].y() < 880 and button("Yes")[1].y() > 499, button("Yes"))
        tap("Yes")
        wait(1.2)
        check("home screen: it is one line", any(x.startswith("Updating Radio <b>  |  Unpacking") for x in texts(plane)) and there("Leave the rest") and 499 < button("Leave the rest")[1].y(), texts(plane))
        picture("small-updating")
        svc.update(until=0)
        for q in svc["queue"]:
            q["state"] = "done"
        wait(1.5)
        check("home screen: and so is the end", "2 apps updated. Ready to use." in texts(plane), texts(plane))
        picture("small-updated")
        store.setProperty("outcome", None)
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
            plane.setProperty(k, 0)
        for k in ("queue-kind", "job-app", "phase", "job-done", "job-total", "queue"):
            svc.pop(k, None)
        svc.update(apps=None, repos=True, installed=True, newest=False, kind="refresh", until=0)
        wait(2)

    # ---- the info page, the logs, the keyboard, swiping, pictures
    def info_checks():
        check("the header shows no details by itself", not [t for t in texts(plane) if "3.2" in t or "MB" in t], texts(plane))
        icon = named("infoIcon")
        p = icon.mapToScene(QPointF(icon.width() / 2, icon.height() / 2))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
        wait(0.3)
        seen = texts(plane)
        check("the info icon shows the IHU, the board, the version and the free storage", {"3.2", "revision 5, structure 0x00010000", "1", "1 MB"} <= set(seen) and
              not any("Override" in x or "Updates from" in x for x in seen), seen)
        picture("info")
        tap("Close")
        tap_item("settingsIcon")
        seen = texts(plane)
        check("the gear beside it opens the settings", "Settings" in seen and "Updates from: Releases" in seen and there("Override IHU checks") and there("Ask before adding repositories") and
              "Change IHU" not in seen and "About this unit" not in seen, seen)
        picture("settings")
        svc["can"] = "3.1, 3.2"
        wait(2)
        check("the IHU can only be changed where the hardware leaves it open", "Change IHU" in texts(plane))
        picture("settings-ihu")
        svc["can"] = "3.2"

        def flip():
            tap("Override IHU checks")
            wait(0.3)
            return svc["any"]

        check("the switch for the IHU checks goes on and off", flip() is True and flip() is False, svc["posts"])
        flip()
        picture("override")
        tap("Close")
        tap("Install")
        seen = texts(plane)
        check("with it on, an app for another IHU can be chosen, with a warning", any("not made for your IHU 3.2" in t for t in seen), seen)
        check("a warning about the IHU cannot be switched off", named("neverBox") is None)
        picture("warning")
        tap("Cancel")

        # ---- asking before an app is installed
        svc["any"] = False
        wait(2)
        box = [c for c in store.childItems() if c.property("selfUpdate") is not None][0]
        tap("Install")
        tap("Don't show again")
        picture("install-never")
        n = len(svc["posts"])
        tap("Yes")
        wait(2)
        check("Don't show again counts for installing too", "/api/ask?what=install&on=0" in svc["posts"][n:] and not svc["ask-install"] and svc.get("ask", True), svc["posts"][n:])
        box.setProperty("visible", False)
        n = len(svc["posts"])
        tap("Install")
        check("after that Install installs at once, and shows how far it is", not there("Yes") and [p for p in svc["posts"][n:] if p.startswith("/api/install?")] and box.isVisible(), svc["posts"][n:])
        wait(2)
        box.setProperty("visible", False)
        for state, more, why in (("conflict", False, "replaces another app"), ("available", True, "is not made for the IHU")):
            svc.update(state=state, any=more)
            wait(2)
            n = len(svc["posts"])
            tap("Install")
            check("one that %s asks all the same" % why, there("Cancel") and named("neverBox") is None and not [p for p in svc["posts"][n:] if "install" in p], svc["posts"][n:])
            tap("Cancel")
        svc.update(any=False)
        tap_item("settingsIcon")
        tap("Ask before installing apps")
        wait(0.5)
        check("the settings have a switch for it", svc["ask-install"] and svc.get("ask", True))
        n = len(svc["posts"])
        tap("Clear")
        check("clearing the cache asks first, and says what stays", "Clear cache and logs?" in texts(plane) and any("logs of homebrew apps on the unit are deleted for good" in t for t in texts(plane)) and any("Your repositories, installed apps and settings stay." in t for t in texts(plane)) and svc["posts"][n:] == [], texts(plane))
        picture("clear-cache")
        tap("Clear")
        wait(0.5)
        check("then it clears it, and reads everything again", [p for p in svc["posts"][n:] if "cache" in p or "refresh" in p] == ["/api/cache/clear", "/api/refresh"], svc["posts"][n:])
        wait(2)
        tap_item("settingsIcon")
        picture("settings-cache")
        tap("30 days")
        check("how long logs are kept is chosen from a list, with the choice marked", named("logDaysPage") is not None and there("After 1 day") and there("After 30 days") and there("Never"), texts(plane))
        picture("log-days")
        n = len(svc["posts"])
        tap("After 7 days")
        wait(2)
        check("and the choice is kept", svc["posts"][n:] == ["/api/logs/keep?days=7"] and named("logDaysPage") is None, svc["posts"][n:])
        tap_item("settingsIcon")
        check("the settings show it", there("7 days"), texts(plane))
        tap("7 days")
        tap("Never")
        wait(2)
        tap_item("settingsIcon")
        check("never is a choice too", there("Never") and svc["log-days"] == 0, texts(plane))
        tap("Close")
        tap("Install")
        check("and then it asks again", there("Yes"))
        tap("Cancel")

        # ---- the buttons
        def info():
            i = named("infoIcon")
            p = i.mapToScene(QPointF(i.width() / 2, i.height() / 2))
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
            wait(0.3)

        diag = [c for c in store.childItems() if c.property("found") is not None and c.property("finding") is None][0]
        info()
        tap("Logs")
        check("the info page opens the log files", diag.isVisible() and not there("Override IHU checks"))
        tap("Save to USB")
        wait(0.3)
        check("without a USB stick it says so", named("logsSaid").property("text") == "No USB stick found.", named("logsSaid").property("text"))
        svc["stick"] = True
        tap("Save to USB")
        wait(0.3)
        check("with one the logs are saved", named("logsSaid").property("text") == "2 logs saved" and svc["posts"].count("/api/logs/save") == 2)
        picture("logs")
        diag.setProperty("visible", False)
        tap("Repositories")
        picture("repos")
        tap("Add repository")
        kb = [c for c in store.childItems() if c.property("editIndex") is not None][0]
        check("Add repository opens the keyboard", kb.isVisible() and kb.property("editIndex") == -1)
        kb.setProperty("visible", False)
        tap("Edit")
        check("Edit opens it with the address", kb.isVisible() and kb.property("editIndex") == 0 and kb.property("text") == "a/b")
        picture("keyboard")
        kb.setProperty("visible", False)

        # ---- swiping between the tabs
        def swipe(start, *moves, steps=20):
            """touches at a point, moves by each (dx, dy) in small steps, lets go"""
            p = QPointF(start)
            QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, p.toPoint())
            for dx, dy in moves:
                for _ in range(steps):
                    p += QPointF(dx / steps, dy / steps)
                    QTest.mouseMove(view, p.toPoint())
                    wait(0.01)
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, p.toPoint())
            wait(0.35)
            return store.property("tab")

        svc["many"] = 14
        tap("Apps")
        wait(2)
        confirm = [c for c in store.childItems() if c.property("doing") is not None][0]
        mid = QPoint(300, 600)
        seen = [swipe(mid, (-250, 10)), swipe(mid, (-250, -10)), swipe(mid, (-250, 0)), swipe(mid, (250, 0)), swipe(mid, (250, 0)), swipe(mid, (250, 0))]
        check("swiping left and right goes through the tabs and stops at the ends", seen == ["installed", "repos", "repos", "installed", "apps", "apps"], seen)
        lists = [c for c in plane.findChildren(QQuickItem) if c.isVisible() and c.property("contentY") is not None and c.property("store") is not None]
        at = lists[0].property("contentY")
        seen = [swipe(mid, (60, -250)), swipe(mid, (-120, -200)), swipe(mid, (0, -60), (-300, 0))]
        check("scrolling, also at a slant or going sideways later, scrolls and keeps the tab", seen == ["apps"] * 3 and lists[0].property("contentY") > at + 200, (seen, at, lists[0].property("contentY")))
        at = lists[0].property("contentY")
        wait(3)                                       # until it has stopped gliding
        lists[0].setProperty("contentY", 0)
        seen = [swipe(mid, (-70, -300), steps=3), swipe(mid, (-250, -20), steps=3), swipe(mid, (250, 20), steps=3)]
        check("a fast scroll stays a scroll, and a fast swipe a swipe", seen == ["apps", "installed", "apps"], seen)
        seen = [swipe(mid, (-60, 0)), swipe(mid, (-250, 0), (220, 0))]
        check("a short swipe, or one taken back, changes nothing", seen == ["apps"] * 2, seen)
        svc["many"] = 1
        wait(2)
        p = button("Install")[1]
        seen = swipe(p, (-60, 0)), confirm.isVisible(), swipe(p, (-250, 0)), confirm.isVisible()
        check("a swipe that begins on a button does not press it", seen == ("apps", False, "installed", False), seen)
        tap("Apps")
        swipe(p, (6, 4))
        check("a tap that slips a little still presses it", confirm.isVisible())
        tap("Cancel")
        tap("Repositories")
        wait(2)

        # ---- pictures, and the app that starts with the car
        def pictures():
            found, todo = [], [store]
            while todo:
                c = todo.pop()
                todo += c.childItems()
                if c.property("picture") is not None and c.isVisible() and c.width() > 0:
                    found.append(c.property("shown"))
            return found
        tap("Apps")
        wait(1)
        check("an app without a picture gets its letter", pictures() == [False], pictures())
        svc["icon"] = "/api/icon?id=0x1&v=1"
        wait(2.5)
        check("one with a picture shows it", pictures() == [True], pictures())
        picture("app-picture")
        tap("Installed")
        wait(1)
        check("in the Installed list too", pictures() == [True], pictures())
        before = len(svc["posts"])
        tap("Start with car")
        wait(2)
        check("one app can be chosen to start with the car", "/api/autostart?id=0x1" in svc["posts"][before:] and there("Starts with car"), svc["posts"][before:])
        picture("autostart")
        tap("Starts with car")
        wait(2)
        check("and the choice taken back", "/api/autostart?id=0" in svc["posts"][before:] and there("Start with car"), svc["posts"][before:])
        svc["icon"] = ""
        wait(2)
        tap("Repositories")

    def version_checks():
        # ---- older versions
        tap("Installed")
        check("without older versions there is nothing to choose", there("Uninstall") and not there("Versions"))
        svc["versions"] = [{"version": "0.%d" % i, "versionCode": i, "size": 1, "supported": i != 7} for i in (9, 8, 7)]
        svc["older"] = [{"version": "0.0.%d" % i, "versionCode": i, "size": 1, "supported": True} for i in (3, 2)]
        wait(2)
        tap("Versions")
        check("an installed app lists its versions", there("1  (installed)") and there("0.9") and there("0.8") and there("0.7  (not for this IHU)"))
        picture("versions")
        tap("0.7  (not for this IHU)")
        check("one that is not for this IHU cannot be chosen", there("0.8") and not there("Yes"))
        before = len(svc["posts"])
        tap("0.8")
        check("choosing one asks first", there("Yes") and svc["posts"][before:] == [])
        picture("version-ask")
        tap("Yes")
        check("and then asks the service for that version", "/api/install?repo=0&id=0x1&version=8" in svc["posts"][before:], svc["posts"][before:])
        wait(1.5)
        for c in store.childItems():
            if c.property("selfUpdate") is not None:
                c.setProperty("visible", False)
        named_info = [c for c in store.childItems() if c.property("lines") is not None][0]
        named_info.setProperty("visible", True)
        wait(0.3)                                       # the dialog places its buttons first
        picture("info-versions")
        tap("Versions")
        tap("0.0.2")
        before = len(svc["posts"])
        tap("Yes")
        check("Homebrew itself can go back too", "/api/selfupdate?version=2" in svc["posts"][before:], svc["posts"][before:])
        wait(1.5)
        for c in store.childItems():
            if c.property("selfUpdate") is not None:
                c.setProperty("visible", False)

        # ---- where Homebrew's own updates come from
        def open_settings():
            [c for c in store.childItems() if c.objectName() == "settingsPage"][0].setProperty("visible", True)
            wait(0.5)
        svc.update(newest=True, older=[])
        wait(2)
        open_settings()
        check("the settings say where updates come from", "Updates from: Releases" in texts(plane), texts(plane))
        picture("settings-channel")
        tap("Change")
        check("without betas there are only the releases", there("Releases") and "There are no betas right now." in texts(plane), texts(plane))
        tap("Cancel")
        svc["channels"] = ["carplay", "main"]
        wait(2)
        open_settings()
        tap("Change")
        check("the betas can be chosen", there("Releases") and there("carplay  (beta)") and there("main  (beta)"))
        picture("channel-list")
        svc.update(older=[{"version": "0.9-carplay", "versionCode": 9, "size": 1, "supported": True}], newestCode=9)
        before = len(svc["posts"])
        tap("carplay  (beta)")
        wait(2.5)
        check("choosing one reads it, and offers its newest build, also with a lower number", svc["posts"][before:before + 2] == ["/api/channel?name=carplay", "/api/refresh"] and
              "Install Homebrew 0.9-carplay?" in texts(plane) and there("Yes"), (svc["posts"][before:], texts(plane)))
        picture("channel-offer")
        tap("Yes")
        check("a yes puts it in", "/api/selfupdate?version=9" in svc["posts"][before:], svc["posts"][before:])
        wait(1.5)
        for c in store.childItems():
            if c.property("selfUpdate") is not None:
                c.setProperty("visible", False)
        open_settings()
        check("the settings name the beta", "Updates from: carplay (beta)" in texts(plane), texts(plane))
        tap("Change")
        svc.update(newest=False, older=[])
        tap("main  (beta)")
        wait(2.5)
        check("a newer build is offered the same way", "Install Homebrew 9?" in texts(plane), texts(plane))
        tap("Cancel")
        svc.update(newest=True, newestCode=1)
        open_settings()
        tap("Change")
        tap("Releases")
        wait(2.5)
        check("with nothing else to install it says so", any("You have its newest build already" in t for t in texts(plane)), texts(plane))
        picture("channel-newest")
        confirm_box = [c for c in store.childItems() if c.property("doing") is not None][0]
        confirm_box.setProperty("visible", False)
        svc.update(newest=False, channels=[], newestCode=0)
        svc["versions"], svc["older"] = [], []
        wait(2)
        tap("Repositories")

    def list_checks():
        # ---- branches
        tap("Repositories")
        diag = [c for c in store.childItems() if c.property("found") is not None and c.property("finding") is None][0]

        check("one branch: nothing to choose", not [t for t in labels(plane) if t.startswith("Branch")], labels(plane))
        svc["branches"] = ["main"] + ["try/%d" % i for i in range(30)]
        wait(2)
        bar = [t for t in labels(plane) if t.startswith("Branch")]
        check("several branches: the repository shows which one is looked at", bar == ["Branch: main"], bar)
        x, p = button("Branch: main")
        check("in the line below its address, clear of the buttons", x < 60 and abs(p.y() - button("Edit")[1].y()) < 60 and 2 * p.x() - x < button("Edit")[0], (x, p))
        picture("branch-bar")
        tap(bar[0])
        check("the branches can be chosen from, and many of them leave room for Cancel", "main  (default)" in labels(plane) and "try/1" in labels(plane) and
              button("Cancel")[1].y() < 1000, labels(plane))
        picture("branch-list")
        n = looks()
        tap("try/1")
        wait(2.5)
        check("choosing one asks for it and reads the repository again", "/api/repo/branch?index=0&name=try%2F1" in svc["posts"] and looks() == n + 1, (svc["posts"][-3:], looks()))
        wait(2)
        picture("branch-other")
        long = "somebody/a-branch-with-quite-a-long-name-that-goes-on-and-on"
        svc.update(branch=long, branches=["main", long])
        wait(2)
        x, p = button("Branch: " + long)
        check("a long name is cut, and leaves room for the buttons", 2 * p.x() - x < button("Edit")[0] - 60, (x, p))
        picture("branch-long")
        svc["offline"] = True
        wait(2)
        x, p = button("Branch: " + long)
        todo, ys = [store], []
        while todo:
            i = todo.pop()
            todo += [c for c in i.childItems() if c.isVisible()]
            if i.property("text") == "Cannot reach x":
                ys.append(i.mapToScene(QPointF(0, 0)).y())
        check("what went wrong stands below the branch, on a line of its own", len(ys) == 1 and ys[0] > p.y() + 15, (ys, p))
        picture("branch-error")
        svc["offline"] = False
        wait(2)
        svc.update(branch="main", branches=["main", "dev"])
        wait(2)

        # ---- an app whose repository has a newer version
        def buttons(item, label):
            out = [item] if item.property("label") == label and item.property("active") is not None else []
            for c in item.childItems():
                out += buttons(c, label) if c.isVisible() else []
            return out
        svc.update(state="installed", newest=True)
        tap("Apps")
        wait(2)
        b = buttons(plane, "Installed")
        check("an app that is up to date has a grey button that does nothing", any(x.property("active") is False for x in b) and not buttons(plane, "Update"), len(b))
        svc["state"] = "update"
        wait(2)
        b = buttons(plane, "Update")
        check("one with a newer version has a green Update button", len(b) == 1 and b[0].property("active") and b[0].property("kind") == "good", len(b))
        picture("app-update")
        tap("Update")
        check("it asks first", "Update A 1?" in texts(plane), texts(plane))
        tap("Yes")
        check("and then updates the app, without the dialog", "/api/queue?apps=0:0x1" in svc["posts"] and not [c for c in store.childItems() if c.property("selfUpdate") is not None][0].isVisible(), svc["posts"][-3:])
        wait(2)
        [c for c in store.childItems() if c.property("selfUpdate") is not None][0].setProperty("visible", False)
        svc["state"] = "conflict"                               # another app with its ID is installed
        wait(2)
        b = buttons(plane, "Install")
        check("one with the ID of another app offers no update, and says what it conflicts with", len(b) == 1 and b[0].property("active") and not buttons(plane, "Update") and
              any(t.startswith("Conflicts with B") for t in texts(plane)), texts(plane))
        tap("Install")
        t = texts(plane)
        check("it warns before it replaces that app", "This conflicts with an installed app" in t and any("B and its saved data are deleted" in x for x in t) and
              "Replace" in t and "Yes" not in t, t)
        picture("app-conflict")
        n = len(svc["posts"])
        tap("Cancel")
        check("and Cancel leaves all as it is", not any("install" in p for p in svc["posts"][n:]), svc["posts"][n:])
        tap("Install")
        tap("Replace")
        check("Replace says so to the service", "/api/install?repo=0&id=0x1&replace=1" in svc["posts"][n:], svc["posts"][n:])
        wait(2)
        [c for c in store.childItems() if c.property("selfUpdate") is not None][0].setProperty("visible", False)
        svc.update(state="available", newest=False)
        tap("Repositories")
        wait(2)

        # ---- a repository that is switched off
        n = looks()
        tap("Switch off a/b")
        wait(2)
        check("a repository can be switched off: it says so, and nothing is read", "/api/repo/switch?index=0&on=0" in svc["posts"] and looks() == n and
              "Off: its apps are not shown" in texts(plane) and not [t for t in labels(plane) if t.startswith("Branch")], (labels(plane), texts(plane)))
        picture("repo-off")
        tap("Switch on a/b")
        wait(2.5)
        check("and on again: it is read", "/api/repo/switch?index=0&on=1" in svc["posts"] and looks() == n + 1 and "Switch off a/b" in labels(plane), labels(plane))

        # ---- the banner while the repositories are read
        def repo(i, name, on=True):
            return {"index": i, "on": on, "apps": 1, "loaded": True, "url": "u%d" % i, "label": "a/r%d" % i, "name": name, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}
        def hidden(name, item):
            """the item with this name, also when it is not shown"""
            found = [item] if item.objectName() == name else []
            for c in item.childItems():
                found = found or hidden(name, c)
            return found
        banner = hidden("jobBanner", plane)[0]
        svc["repos"] = [repo(0, "First"), repo(1, "Off", False), repo(2, "Volvo <b>apps</b> of somebody with a rather long name for them"), repo(3, "")]
        wait(2)
        check("no banner while nothing is read", banner.height() == 0 and not banner.isVisible(), banner.height())
        svc.update(phase="checking for updates", long=60)
        tap("Refresh")
        wait(2)
        check("a refresh says that Homebrew itself comes first", {"Refreshing", "Looking for a newer Homebrew"} <= set(texts(plane)) and banner.height() > 0, texts(plane))
        svc.update({"phase": "downloading", "job-app": "u2"})
        wait(1.2)
        t = texts(plane)
        check("then which repository is read, and how many there are without those that are off", any(x.startswith("Reading Volvo <b>apps</b>") for x in t) and "2 of 3" in t, t)
        picture("refreshing")
        svc["job-app"] = "u3"
        wait(1.2)
        check("one without a name goes by its address", {"Reading a/r3", "3 of 3"} <= set(texts(plane)), texts(plane))
        svc["until"] = 0
        wait(2.2)
        check("and the banner goes when it is done", banner.height() == 0 and not banner.isVisible() and "Refreshing" not in texts(plane), banner.height())
        svc.update(repos=True, phase="x", long=0.4)
        svc["job-app"] = "A"
        wait(2)

        # ---- without a connection: a refresh that hangs is not in the way of removing an app
        svc.update(offline=True, kind="refresh", until=time.time() + 60)
        tap("Installed")
        wait(2)
        check("offline: a refresh in the background keeps nothing waiting", store.property("looking") and not store.property("busy") and not banner.isVisible() and "Refreshing" not in texts(plane), texts(plane))
        picture("installed")
        tap("Uninstall")
        picture("confirm")
        tap("Yes")
        wait(2.5)
        dlg = [c for c in store.childItems() if c.property("selfUpdate") is not None][0]
        check("offline: an app can be removed while a refresh hangs", "/api/uninstall?id=0x1" in svc["posts"] and dlg.property("result").startswith("A was removed"),
              (svc["posts"], dlg.property("result")))
        picture("removed")
        dlg.setProperty("visible", False)

        # ---- the place on the home screen, as the test car gives it: a banner of the unit covers the top 179 of 576 pixels
        svc.update(offline=False, kind="refresh", until=0, installed=True)
        store.setProperty("notice", "")
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        wait(2)
        places = {}
        for b in ("Apps", "Installed", "Repositories", "Full screen"):
            places[b] = button(b)[1].y()
        i = named("infoIcon")
        places["info"] = i.mapToScene(QPointF(0, 0)).y()
        places["settings"] = named("settingsIcon").mapToScene(QPointF(0, 0)).y()
        check("home screen: everything to tap is below the unit's banner", all(499 < y < 896 for y in places.values()), places)
        t = named("bannerTitle")
        check("home screen: Homebrew's own banner fills the part above", t is not None and 320 < t.mapToScene(QPointF(0, 0)).y() < 499 and
              "1 installed, 1 available" in texts(plane), texts(plane))
        pic = named("bannerLogo")
        check("home screen: with the logo to the left of the name", pic.implicitWidth() == 240 and pic.x() + pic.width() < t.mapToScene(QPointF(0, 0)).x(), pic.implicitWidth())
        svc.update({"phase": "downloading", "job-app": "u", "long": 60})
        tap("Repositories")
        tap("Refresh")
        wait(2)
        check("home screen: the refresh is one line", "Reading n" in texts(plane) and "Refreshing" not in texts(plane) and 0 < banner.height() < 60, (texts(plane), banner.height()))
        picture("small-refreshing")
        svc.update({"phase": "x", "job-app": "A", "until": 0, "long": 0.4})
        wait(2.2)
        for name in ("Repositories", "Installed", "Apps"):
            tap(name)
            picture("small-" + name.lower())
            if name == "Repositories":
                p = button("Edit")[1].y()
                tap([t for t in labels(plane) if t.startswith("Branch")][0])
                picture("small-branches")
                check("home screen: the branches fit", 499 < button("dev")[1].y() < button("Cancel")[1].y() < 880)
                [c for c in store.childItems() if c.property("repo") is not None][0].setProperty("visible", False)
                check("home screen: a repository's buttons can be reached", store.property("tab") == "repos" and 499 < p < button("Full screen")[1].y() - 40, p)
        p = button("Install")[1].y()
        check("home screen: an app's button can be reached", store.property("tab") == "apps" and 499 < p < button("Full screen")[1].y() - 40, p)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(i.mapToScene(QPointF(i.width() / 2, 0)).x()), int(i.mapToScene(QPointF(0, i.height() / 2)).y())))
        wait(0.3)
        p = button("Close")[1].y()
        check("home screen: the info page fits", 499 < p < 880 and "About this unit" in texts(plane), p)
        picture("small-info")
        tap("Close")
        svc["can"] = "3.1, 3.2"
        wait(2)
        tap_item("settingsIcon")
        ys = [button(b)[1].y() for b in ("Close", "Change", "Change IHU", "Override IHU checks", "Ask before adding repositories", "Ask before installing apps")]
        check("home screen: the settings fit, with every line there can be", ys == sorted(ys) and 499 < ys[0] and ys[-1] < 866 and
              named("settingsPage") and [x for x in texts(plane) if x == "Settings"], ys)
        picture("small-settings")
        flick = named("settingsList")
        flick.setProperty("contentY", flick.property("contentHeight") - flick.height())
        wait(0.3)
        days = "Never" if svc.get("log-days") == 0 else "30 days"
        ys = [button(b)[1].y() for b in ("Close", days, "Clear")]
        check("home screen: the last settings can be scrolled to", flick.property("contentHeight") > flick.height() and 499 < ys[0] < ys[1] < ys[2] < 866, ys)
        picture("small-settings-end")
        tap(days)
        ys = [button(b)[1].y() for b in ("After 1 day", "Cancel")]
        check("home screen: the days fit", 499 < ys[0] < ys[1] < 880, ys)
        picture("small-log-days")
        tap("Cancel")
        tap_item("settingsIcon")
        tap("Close")
        svc["can"] = "3.2"
        wait(2)
        tap_item("infoIcon")
        tap("Logs")
        picture("small-logs")
        p = button("Save to USB")[1].y()
        check("home screen: the logs can be saved", 499 < p < 880, p)
        diag.setProperty("visible", False)
        tap("Install")
        picture("small-confirm")
        check("home screen: a question fits", 499 < button("Yes")[1].y() < 880)
        tap("Cancel")
        for k in ("safeY", "touchY"):
            plane.setProperty(k, 56)
        plane.setProperty("safeHeight", 856)
        plane.setProperty("layoutState", 4)
        wait(0.5)
        check("full screen: the app has its whole place again", named("bannerTitle") is None and store.y() == 56 and store.height() == 856, (store.y(), store.height()))
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
            plane.setProperty(k, 0)
        plane.setProperty("layoutState", 3)
        wait(1)
        svc["offline"] = True


    checks = dict(zip(PARTS, (usb_checks, retry_checks, discover_checks, info_checks, version_checks, list_checks, app_checks, queue_checks)))
    for i, name in enumerate([part] if part else ("info", "usb", "discover", "apps", "versions", "lists", "queue", "retry")):
        if i:
            svc["posts"].clear()                     # each part counts what it asked for itself
        checks[name]()
    check("the QML gives no warnings", not warnings, warnings)
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
