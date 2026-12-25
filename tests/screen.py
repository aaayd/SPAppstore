#!/usr/bin/env python3
"""SPAppstore - test of the screen on a PC: the real QML against a stand-in for the service.

  python tests/screen.py [folder [part]]      the folder gets pictures of the screen; part: "usb" for installing from
                                              a USB stick, "retry" for no connection, "rest" for all others

When it looks for updates by itself, what works while a refresh hangs, and the bar along the
bottom. Takes about three minutes. Needs PySide6; the port 47110 must be free (close the preview)."""
import http.server
import json
import os
import re
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "main.qml")
svc = {"looks": 0, "offline": False, "until": 0, "version": "1", "posts": [], "installed": True, "kind": "refresh", "can": "3.2", "any": False, "branch": "main"}
results = []
part = sys.argv[2] if len(sys.argv) > 2 else ""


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
        if self.path == "/api/refresh":
            svc["looks"] += 1
            svc.update(kind="refresh", until=time.time() + 0.4)
        if self.path.startswith("/api/uninstall"):
            svc.update(kind="uninstall", until=time.time() + 0.4, installed=False)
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
        bad = svc["offline"]
        self.answer({
            "version": svc["version"], "ihu": "3.2", "ihuCan": svc["can"], "board": "revision 5, structure 0x00010000", "ihuAny": svc["any"], "freeMb": 1, "autostart": svc.get("auto", "0x00000000"), "restartNeeded": False, "allowed": True,
            "job": {"running": time.time() < svc["until"], "live": False, "done": 0, "total": 0, "kind": svc["kind"], "phase": "x", "app": "A", "error": ""},
            "update": {"source": True, "available": not bad and not svc.get("newest"), "pending": False, "size": 1, "version": "9", "error": "Cannot reach x" if bad else "", "older": svc.get("older", []), "previous": svc.get("before"),
                       "canBeta": True, "channel": svc.get("channel", ""), "channels": svc.get("channels", []), "newestCode": svc.get("newestCode", 0)},
            "storeId": "0x000000C1", "usb": {"stick": svc.get("plugged", False), "looking": False, "look": svc.get("look", 0), "more": 0, "dir": svc.get("dir", ""), "folders": svc.get("folders", []), "files": svc.get("files", [])},
            "repos": [{"index": 0, "on": svc.get("on", True), "apps": 1, "loaded": not bad, "url": "u", "label": "a/b", "name": "n", "branch": svc["branch"], "defaultBranch": "main", "noBranches": False, "branches": svc.get("branches", ["main"]), "error": "Cannot reach x" if bad else ""}],
            "apps": [{"repo": 0, "id": "0x%x" % (i + 1), "size": 1, "versionCode": 1, "state": svc.get("state", "available"), "name": "A", "version": "1", "summary": "", "author": "",
                      "installedVersion": "", "conflict": "B" if svc.get("state") == "conflict" else "", "supported": True, "madeFor": not svc["any"], "ihu": "", "icon": svc.get("icon", ""), "versions": svc.get("versions", [])} for i in range(svc.get("many", 1))],
            "installed": [{"id": "0x1", "name": "A", "version": "1", "versionCode": 1, "icon": svc.get("icon", ""), "repo": "u", "repoLabel": "a/b", "previous": svc.get("kept")}] if svc["installed"] else []})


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
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 47110), Service)
    except OSError:
        sys.exit("port 47110 is in use: close the preview first")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    app = QGuiApplication([])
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

    # ---- VBFs on a USB stick, and the version that was kept
    def usb_checks():
        def said():
            return named("usbSaid").property("text") if named("usbSaid") else ""

        def usb_file(n, state, **more):
            f = {"n": n, "id": "0x%08X" % (0x60 + n), "size": 2000000, "versionCode": 2, "self": False, "supported": True, "state": state, "file": "file%d.vbf" % n, "name": "App %d" % n,
                 "version": "2.%d" % n, "problem": "", "conflict": "", "installedVersion": "", "icon": ""}
            return dict(f, **more)

        check("the screen has told the service that it came up", svc["posts"].count("/api/shown") == 1, svc["posts"])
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

    if part in ("usb", "retry"):
        usb_checks() if part == "usb" else retry_checks()
        check("the QML gives no warnings", not warnings, warnings)
        print("%d of %d checks passed" % (sum(results), len(results)))
        return 0 if all(results) else 1

    check("the header shows no details by itself", not [t for t in texts(plane) if "3.2" in t or "MB" in t], texts(plane))
    icon = named("infoIcon")
    p = icon.mapToScene(QPointF(icon.width() / 2, icon.height() / 2))
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
    wait(0.3)
    seen = texts(plane)
    check("the info icon shows the IHU, the board, the version and the free storage", {"3.2", "revision 5, structure 0x00010000", "1", "1 MB"} <= set(seen) and
          "Change IHU" not in seen, seen)
    picture("info")
    svc["can"] = "3.1, 3.2"
    wait(2)
    check("the IHU can only be changed where the hardware leaves it open", "Change IHU" in texts(plane))
    svc["can"] = "3.2"

    def flip():
        i = named("ihuAnySwitch")
        p = i.mapToScene(QPointF(i.width() / 2, i.height() / 2))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
        wait(0.5)
        return i.property("on")

    check("the switch for the IHU checks goes on and off", flip() is True and svc["any"] and flip() is False and not svc["any"], svc["posts"])
    flip()
    picture("override")
    tap("Close")
    tap("Install")
    seen = texts(plane)
    check("with it on, an app for another IHU can be chosen, with a warning", any("not made for your IHU 3.2" in t for t in seen), seen)
    picture("warning")
    tap("Cancel")

    # ---- the buttons
    def info():
        i = named("infoIcon")
        p = i.mapToScene(QPointF(i.width() / 2, i.height() / 2))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
        wait(0.3)

    diag = [c for c in store.childItems() if c.property("found") is not None][0]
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
    if part != "rest":
        usb_checks()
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

    # ---- older versions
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
    def open_info():
        named_info.setProperty("visible", True)
        wait(0.5)
    svc.update(newest=True, older=[])
    wait(2)
    open_info()
    check("the info page says where updates come from", "Updates from: Releases" in texts(plane), texts(plane))
    picture("info-channel")
    tap("Change")
    check("without betas there are only the releases", there("Releases") and "There are no betas right now." in texts(plane), texts(plane))
    tap("Cancel")
    svc["channels"] = ["carplay", "main"]
    wait(2)
    open_info()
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
    open_info()
    check("the info page names the beta", "Updates from: carplay (beta)" in texts(plane), texts(plane))
    tap("Change")
    svc.update(newest=False, older=[])
    tap("main  (beta)")
    wait(2.5)
    check("a newer build is offered the same way", "Install Homebrew 9?" in texts(plane), texts(plane))
    tap("Cancel")
    svc.update(newest=True, newestCode=1)
    open_info()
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

    # ---- branches
    def labels(item):
        out = [item.property("label")] if item.property("label") else []
        for c in item.childItems():
            out += labels(c) if c.isVisible() else []
        return out

    check("one branch: nothing to choose", not [t for t in labels(plane) if t.startswith("Branch")], labels(plane))
    svc["branches"] = ["main"] + ["try/%d" % i for i in range(30)]
    wait(2)
    bar = [t for t in labels(plane) if t.startswith("Branch")]
    check("several branches: the repository shows which one is looked at", len(bar) == 1 and bar[0].startswith("Branch: main ") and "31" in bar[0], bar)
    picture("branch-bar")
    tap(bar[0])
    check("the branches can be chosen from, and many of them leave room for Cancel", "main  (default)" in labels(plane) and "try/1" in labels(plane) and
          button("Cancel")[1].y() < 1000, labels(plane))
    picture("branch-list")
    n = looks()
    tap("try/1")
    wait(2.5)
    check("choosing one asks for it and reads the repository again", "/api/repo/branch?index=0&name=try%2F1" in svc["posts"] and looks() == n + 1, (svc["posts"][-3:], looks()))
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
    check("and then updates the app", "/api/install?repo=0&id=0x1" in svc["posts"], svc["posts"][-3:])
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

    # ---- without a connection: a refresh that hangs is not in the way of removing an app
    svc.update(offline=True, kind="refresh", until=time.time() + 60)
    tap("Installed")
    wait(2)
    check("offline: a refresh in the background keeps nothing waiting", store.property("looking") and not store.property("busy") and not [t for t in texts(plane) if "Reading repositories" in t], texts(plane))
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
    check("home screen: everything to tap is below the unit's banner", all(499 < y < 896 for y in places.values()), places)
    t = named("bannerTitle")
    check("home screen: Homebrew's own banner fills the part above", t is not None and 320 < t.mapToScene(QPointF(0, 0)).y() < 499 and
          "1 installed, 1 available" in texts(plane), texts(plane))
    pic = named("bannerLogo")
    check("home screen: with the logo to the left of the name", pic.implicitWidth() == 240 and pic.x() + pic.width() < t.mapToScene(QPointF(0, 0)).x(), pic.implicitWidth())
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

    if part != "rest":
        retry_checks()
    check("the QML gives no warnings", not warnings, warnings)
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
