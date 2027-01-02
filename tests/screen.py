#!/usr/bin/env python3
"""SPAppstore - test of the screen on a PC: the real QML against a stand-in for the service.

  python tests/screen.py [folder [part]]      the folder gets pictures of the screen; part: one of PARTS below

When it looks for updates by itself, what works while a refresh hangs, and the bar along the
bottom. All of it takes about four minutes; the parts can run at the same time. Needs PySide6, and without
a part the port 47110, so close the preview.

The part "room" only runs when it is asked for: it lists the words of each language that are cut off or run into others.
The languages are those of the data provider, checked out on this PC (tools/dataprovider.py)."""
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import zlib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject, QEventLoop, QObject, QPoint, QPointF, QRectF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QWheelEvent  # noqa: E402
from PySide6.QtQml import QQmlExpression, QQmlProperty  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import shiboken6  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import dataprovider  # noqa: E402  (the language files)
import part_pages  # noqa: E402  (its pictures)

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "main.qml")
svc = {"looks": 0, "states": [], "offline": False, "until": 0, "version": "1", "posts": [], "installed": True, "kind": "refresh", "can": "3.2", "any": False, "branch": "main", "repos": True,
       "discover": {"looking": False, "checked": 0, "total": 0, "skipped": 0, "error": "", "found": []}}
results = []
PARTS = ("usb", "retry", "discover", "info", "versions", "lists", "apps", "queue", "share", "page", "fold", "short", "tiles", "language", "room", "dialogs")
part = sys.argv[2] if len(sys.argv) > 2 else ""
PORT = 47110 + (PARTS.index(part) + 1 if part else 0)     # 47110 is where the screen looks by itself


TELLS = {"all": True, "updating": True, "ready": True, "apps": True, "repos": True, "duration": 2, "why": ""}
REPORT = json.dumps({"format": 1, "homebrew": {"version": "1.4.7", "channel": "beta"}, "unit": {"ihu": "3.2", "ihu_from": "detected", "board_revision": 5, "board_structure": "0x00010000", "windows_ce": "7.0.2864"},
                     "hardware": {"cpu": "ARM level 15 revision 1", "cores": 4, "cpu_features": "0x0C00001B", "gpu": "RGX", "ram_mb": 2048, "ram_free_mb": 900, "storage_gb": 29, "storage_free_gb": 12},
                     "car": {"model_code": 4, "engine_code": 12, "propulsion_code": 1, "gearbox_code": 2, "ihu_level_code": 3, "amplifier_code": 2, "steering_code": 1, "driver_display_code": 2, "head_up_display_code": 1,
                             "connectivity_code": 1, "year": 2019}}, separators=(",", ":"))


class Service(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, o):
        if self.path.startswith("/api/state"):              # as the service: a tag for each state, and nothing more to one who has it
            tag = "%08x" % zlib.crc32(json.dumps(o).encode())
            same = self.path.endswith("?have=" + tag)
            svc["states"].append(same)
            o = {"same": True} if same else dict(o, tag=tag)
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
            svc["ask-install" if "what=install" in self.path else "ask-uninstall" if "what=uninstall" in self.path else "ask"] = self.path.endswith("1")
        if self.path.startswith("/api/allow?on="):
            svc["allowed"] = self.path.endswith("1")
        if self.path.startswith("/api/background"):
            svc["background"] = dict(state="first" if self.path.endswith("on=1") else "off", running=True, step="Reading the repositories", note="", off="", last="", stick="")
        if self.path.startswith("/api/auto-add"):
            svc["auto-add"] = self.path.endswith("1")
        if self.path.startswith("/api/notify/duration?step="):
            svc["notify"] = dict(svc.get("notify", TELLS), duration=int(self.path[-1]))
        if self.path.startswith("/api/notify?what="):
            what, on = re.fullmatch(r"/api/notify\?what=(\w+)&on=([01])", self.path).groups()
            svc["notify"] = dict(svc.get("notify", TELLS), why="", **{what: on == "1"})
        if self.path.startswith("/api/language?id=") or self.path.startswith("/api/language/get?id="):
            name, choose = self.path.split("=")[1], "/get" not in self.path
            pack = [p for p in (svc.get("packs") or {}).get("list", []) if p["id"] == name and not p["here"]]
            if not pack and choose:
                svc["language"] = name
            elif pack:                              # as the service: it is downloaded first, which takes a moment or fails
                took = svc.get("pack-takes", 1.5)
                svc["packs"] = dict(svc["packs"], getting=name, failed="", error="", done=0, total=pack[0]["size"], waiting=False)
                svc["pack-off"] = False

                def half():
                    if svc["packs"]["getting"] == name:
                        svc["packs"] = dict(svc["packs"], done=pack[0]["size"] // 2)

                def over():
                    if svc["pack-off"]:
                        return
                    if svc.get("pack-fails"):
                        svc["packs"] = dict(svc["packs"], getting="", failed=name, error=svc["pack-fails"])
                        return
                    pack[0]["here"] = True
                    svc["packs"] = dict(svc["packs"], getting="")
                    svc["languages"] = svc.get("languages", []) + [{"id": name, "name": pack[0]["name"], "own": False, "rev": "abc123"}]
                    if choose:
                        svc["language"] = name
                threading.Timer(took / 2, half).start()
                threading.Timer(took, over).start()
        if self.path == "/api/language/cancel":
            svc["pack-off"] = True
            svc["packs"] = dict(svc["packs"], getting="", done=0, total=0)
        if self.path == "/api/language/no":
            svc["packs"] = dict(svc["packs"], ask=False)
        if self.path.startswith("/api/details"):
            svc["details"] = self.path.endswith("1")
        if self.path.startswith("/api/mood"):
            svc["mood"] = self.path.endswith("1")
        if self.path.startswith("/api/view?as="):
            svc["view"] = self.path.split("=")[1]
        if self.path.startswith("/api/logs/keep?days="):
            svc["log-days"] = int(self.path.split("=")[1])
        if self.path.startswith("/api/telemetry?on="):
            svc["telemetry"].update(asked=True, on=self.path.endswith("1"), state=svc.get("share-state", "sent") if self.path.endswith("1") else svc["telemetry"]["state"], before=svc["telemetry"]["before"] or self.path.endswith("1") and "share-state" not in svc)
        if self.path == "/api/telemetry/asked":
            svc["telemetry"]["asked"] = True
        if self.path == "/api/telemetry/again":
            svc["telemetry"].update(again=False, state=svc.get("share-state", "sent"))
        if self.path == "/api/telemetry/look":
            svc["telemetry"]["report"] = REPORT
        if self.path == "/api/cache/clear":
            svc["cleared"] = True
        if self.path.startswith("/api/queue?") and "queue-kind" in svc:
            svc.update(kind="update", until=time.time() + 60)
        if self.path.startswith("/api/refresh"):
            svc["looks"] += 1
            if "read" in svc:                       # as the service: that the connection is back shows only when it reads again
                svc["read"] = svc["offline"]
            svc.update(kind="refresh", until=time.time() + svc.get("long", 0.4))
        if self.path.startswith("/api/usb/install") and "install-takes" in svc:      # the answer comes late, and a refresh runs until then
            time.sleep(svc["install-takes"])
            svc.update(kind="install", until=time.time() + 60)
        if self.path == "/api/leave":
            svc.update(kind="leave", phase="removing", until=time.time() + 60)
        if self.path.startswith("/api/uninstall"):
            if "refuses" in svc:
                self.answer({"ok": False, "error": svc["refuses"]})
                return
            svc.update(kind="uninstall", until=time.time() + svc.get("removal", 0.4))
            if not svc.get("job-error"):
                threading.Timer(svc.get("removal", 0.4), svc.update, kwargs={"installed": False}).start()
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
        if self.path.startswith("/api/language?id="):
            self.answer(json.load(open(dataprovider.files()[self.path.split("=")[1]], encoding="utf-8")))
            return
        if self.path.startswith("/api/page/picture"):
            data = part_pages.png(400, 300, 40 + 50 * int(re.search(r"n=(\d+)", self.path).group(1)))
            svc["shots"] = svc.get("shots", []) + [self.path]
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/api/page?"):
            p = dict(svc["page"])
            if self.path.endswith("have=%d" % p["rev"]):
                del p["page"], p["changes"]
            self.answer(p)
            return
        if self.path.startswith("/api/discover/apps"):
            svc["gets"] = svc.get("gets", []) + [self.path]
            self.answer({"apps": [{"id": "0x%08X" % (0x70 + i), "name": n, "supported": not i, "summary": s} for i, (n, s) in enumerate((("Weather", "The weather where you are, told in a sentence that needs more than one line on this screen."), ("Radio", "Plays <b>radio</b>."), ("Bare", "")))]})
            return
        bad = svc.get("read", svc["offline"])
        self.answer({
            "version": svc["version"], "language": svc.get("language", "en"), "languages": svc.get("languages", []), "languagePacks": svc.get("packs"), "ihu": "3.2", "ihuCan": svc["can"], "board": "revision 5, structure 0x00010000", "ihuAny": svc["any"], "addAsk": svc.get("ask", True), "installAsk": svc.get("ask-install", True), "uninstallAsk": svc.get("ask-uninstall", True), "logDays": svc.get("log-days", 30), "details": svc.get("details", False), "mood": svc.get("mood", True), "view": svc.get("view", "list"), "canLeave": True, "stayed": svc.get("stayed", False), "telemetry": svc.get("telemetry"), "notify": svc.get("notify", TELLS), "autoAdd": svc.get("auto-add", False), "background": svc.get("background", {"state": "off", "running": False, "step": "", "note": "", "off": "", "last": "", "stick": ""}), "freeMb": 1, "autostart": svc.get("auto", "0x00000000"), "restartNeeded": svc.get("restart", False), "allowed": svc.get("allowed", True),
            "job": {"running": time.time() < svc["until"], "live": False, "done": svc.get("job-done", 0), "total": svc.get("job-total", 0), "kind": svc["kind"], "phase": svc.get("phase", "x"), **({"cancel": svc["cancel"]} if "cancel" in svc else {}), "app": svc.get("job-app", "A"), "error": svc.get("job-error", "") if time.time() >= svc["until"] else ""},
            "update": {"source": True, "available": not bad and not svc.get("newest"), "pending": False, "size": 1, "version": "9", "error": "Cannot reach x" if bad else "", "older": svc.get("older", []), "previous": svc.get("before"),
                       "canBeta": True, "channel": svc.get("channel", ""), "channels": svc.get("channels", []), "newestCode": svc.get("newestCode", 0)},
            "storeId": "0x000000C1", "queue": svc.get("queue", []), "usb": {"stick": svc.get("plugged", False), "looking": False, "look": svc.get("look", 0), "more": 0, "dir": svc.get("dir", ""), "folders": svc.get("folders", []), "files": svc.get("files", [])}, "discover": svc["discover"],
            "repos": [{"index": 0, "on": svc.get("on", True), "apps": 1, "loaded": not bad, "url": "u", "label": "a/b", "name": "n", "branch": svc["branch"], "defaultBranch": "main", "noBranches": False, "branches": svc.get("branches", ["main"]), "error": "Cannot reach x" if bad else ""}] if svc["repos"] is True else svc["repos"] or [],
            "apps": svc["apps"] if svc.get("apps") is not None else [{"repo": 0, "id": "0x%x" % (i + 1), "size": 1, "versionCode": 1, "state": svc.get("state", "available"), "name": "A", "version": "1", "summary": "", "author": "",
                      "installedVersion": "0.9" if svc.get("state") == "lost" else "", "conflict": "B" if svc.get("state") == "conflict" else "", "supported": True, "madeFor": not svc["any"], "ihu": "", "icon": svc.get("icon", ""), "versions": svc.get("versions", [])} for i in range(svc.get("many", 1))],
            "installed": [{"id": "0x1", "name": "A", "version": "1", "versionCode": 1, "icon": svc.get("icon", ""), "repo": "u", "repoLabel": "a/b", "previous": svc.get("kept")}] if svc["installed"] is True else svc["installed"] or []})


def wait(s):
    loop = QEventLoop()
    QTimer.singleShot(int(s * 1000), loop.quit)
    loop.exec()


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -> %s" % (detail,)))


def all_texts(item):
    """every item with a text that is drawn, from the top down"""
    return [i for c in item.childItems() for i in ([c] if c.property("text") else []) + all_texts(c)]


def mood_checks():
    """the colours after the car's mood light (qml/Paint.qml): can all be read, and is every picture there"""
    here = os.path.dirname(QML)
    text = open(os.path.join(here, "Material.js"), encoding="utf-8").read()
    names = re.findall(r'"(\w+)"', re.search(r"^var names = \[(.*?)\]", text, re.M).group(1))
    rows = {n: re.findall(r'"(#[0-9a-f]{6})"', row) for n, row in re.findall(r'^    "(\d)": \[(.*?)\]', text, re.S | re.M)}
    check("there are colours for each of the seven mood lights", sorted(rows) == list("2345678") and all(len(r) == len(names) for r in rows.values()), {n: len(r) for n, r in rows.items()})
    known = re.findall(r"property string (\w+): ", open(os.path.join(here, "Paint.qml"), encoding="utf-8").read())
    used = {n for f in os.listdir(here) if f.endswith(".qml") for n in re.findall(r"\bpaint\.(\w+)", open(os.path.join(here, f), encoding="utf-8").read())} - {"icon", "tone", "mood"}
    check("and the screen has each of these colours", len(names) == 16 and set(names) <= set(known) and used <= set(known), (names, used - set(known)))
    plain = [f for f in os.listdir(here) if f.endswith(".qml") and 'source: "icon-view-' in open(os.path.join(here, f), encoding="utf-8").read()]
    check("and the signs of the three views are asked for as they go with the light", not plain, plain)

    def light(c):
        parts = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(k * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for k, v in zip((0.2126, 0.7152, 0.0722), parts))
    bad = []
    for n, r in rows.items():
        r = dict(zip(names, r))
        for ink, under, least in (("text", "raised", 7), ("text", "card", 7), ("text2", "raised", 4.5), ("text2", "dialog", 7), ("text3", "card", 4.5), ("text3", "dialog", 4.4), ("primary", "surface", 4.5), ("primary", "card", 4.5), ("primary", "dialog", 4.5),
                                  ("overPrimary", "primary", 4.5), ("overTonal", "tonal", 4.5), ("overInfoCard", "infoCard", 4.5)):
            a, b = sorted((light(r[ink]), light(r[under])))
            if (b + 0.05) / (a + 0.05) < least:
                bad.append("%s: %s on %s %.1f" % (n, ink, under, (b + 0.05) / (a + 0.05)))
    check("what is written in them can be read", not bad, bad)
    pale = re.findall(r'"([\w-]+)"', re.search(r"^var pale = \[(.*?)\]", text, re.M).group(1))
    lacking = [f for f in ["icon-%s-mood.png" % p for p in pale] + ["icon-%s-%s.png" % (p, n) for p in ("ring", "turning") for n in rows] if not os.path.isfile(os.path.join(here, f))]
    check("and has its icons", len(pale) == 13 and not lacking, lacking)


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
    mood_checks()
    warnings = []
    plain = QQuickView()                                    # the page inside the program, for when these files are missing
    plain.engine().warnings.connect(lambda w: warnings.extend(x.toString() for x in w))
    sys.path.insert(0, os.path.dirname(os.path.dirname(QML)))
    import build
    text, page = build.unfinished_text(), os.path.join(tempfile.mkdtemp(), "unfinished.qml")
    with open(page, "w", encoding="ascii") as f:
        f.write(text)
    plain.setSource(QUrl.fromLocalFile(page))
    root, langs, bad = plain.rootObject(), sorted(json.load(open(os.path.join(os.path.dirname(os.path.dirname(QML)), "view", "unfinished-words.json"), encoding="utf-8"))), []
    if root:
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576)):
            root.setProperty(k, v)
        if any("110" in i.property("text") for i in all_texts(root)):
            bad.append("files are counted before main.cpp says so")
        root.setProperty("total", 118); root.setProperty("there", 110)
        plain.show()
        titles = []
        for lang in [""] + langs:
            root.setProperty("language", lang)
            wait(0.1)
            drawn = all_texts(root)
            titles.append(drawn[0].property("text"))
            said = " ".join(i.property("text") for i in drawn)
            page_height, area = root.findChild(QQuickItem, "page").height(), root.findChild(QQuickItem, "page").parentItem().parentItem()
            for wrong, what in (("%" in said or "Homebrew_v%s_update.vbf" % build.version()[0] not in said, "a placeholder is left"), ("110" not in said or "118" not in said, "how far it is"), (any(i.property("contentWidth") > i.width() + 1 for i in drawn), "a text is too wide"),
                                (not 300 < page_height < 3 * 576, "%d high" % page_height), (area.property("contentHeight") < page_height + 40, "its end cannot be scrolled to")):
                if wrong:
                    bad.append((lang, what))
            if len(sys.argv) > 1:
                plain.grabWindow().save(os.path.join(sys.argv[1], "unfinished-%s.png" % (lang or "en")))
        bad += [(lang, "is in English") for lang, title in zip(langs, titles[1:]) if title == titles[0]]          # two languages may say the same: Croatian and Bosnian do
        for spoken, want in ((["de_CH"], "de"), (["zh-TW"], "zh-Hant"), (["zh_CN"], "zh-Hans"), (["en_GB", "de"], ""), (["no_NO"], "nb"), (["pt_BR"], "pt"), (["xx"], ""), ([], "")):
            fresh = QQuickView()
            with open(page, "w", encoding="ascii") as f:
                f.write(re.sub(r"property var spoken: .*", "property var spoken: %s" % json.dumps(spoken), text))
            fresh.engine().clearComponentCache()
            fresh.setSource(QUrl.fromLocalFile(page))
            if fresh.rootObject().property("language") != want:
                bad.append((spoken, fresh.rootObject().property("language")))
    check("the page for an unfinished installation can be drawn, in each language, and picks that of the unit", root is not None and not plain.errors() and not warnings and
          not lacking.search(re.sub(r"property var words: .*", "", text)) and not bad, [e.toString() for e in plain.errors()] + warnings + bad)
    plain.hide()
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

    def button_item(label):
        todo = [plane]
        while todo:
            i = todo.pop()
            if i.isVisible():
                if label in (i.property("label"), i.property("text")):
                    return i
                todo += i.childItems()

    def reach(label):
        """scrolls the settings to the line that has this"""
        flick = named("settingsList")
        todo = [flick] if flick else []
        while todo:
            i = todo.pop()
            if i.property("label") == label and i.isVisible():
                y = i.mapToItem(flick, QPointF(0, 0)).y()
                if y < 8 or y + i.height() > flick.height() - 8:
                    flick.setProperty("contentY", max(0, min(flick.property("contentHeight") - flick.height(), flick.property("contentY") + y - flick.height() / 2)))
                    wait(0.2)
                return
            todo += i.childItems()

    def touch(label):
        reach(label)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, button(label)[1])
        wait(0.3)

    def tap(label, *more):
        """a button by its name; Apps is the section with all of them, Installed the same with its filter on"""
        if label == "Installed" and not more:
            if store.property("tab") == "repos":
                touch("Apps")
                wait(0.4)
            if store.property("tab") == "apps":
                touch("Manage installed apps")
            return
        touch(label, *more)
        if label == "Apps" and store.property("tab") == "installed":
            wait(0.4)
            touch(label)

    def picture(name):
        if len(sys.argv) > 1:
            view.grabWindow().save(os.path.join(sys.argv[1], name + ".png"))

    # ---- when it looks by itself
    looks = lambda: svc["looks"]
    plane.setProperty("layoutState", 3)
    wait(4)
    check("opening with a list already filled looks once", looks() == 1, looks())
    check("what the screen has already is not sent again", svc["states"].count(False) < 6 and svc["states"][-1], svc["states"])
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
    wait(0.5)
    n = len(svc["states"])
    wait(2.5)
    check("hidden: no look", looks() == 1, looks())
    check("hidden: the service is hardly asked", len(svc["states"]) - n <= 1, len(svc["states"]) - n)
    n = len(svc["states"])
    plane.setProperty("layoutState", 3)
    wait(0.4)
    check("shown again: it is asked at once", len(svc["states"]) > n)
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
        if name == "settingsIcon" and named("settingsPage") is not None:      # they are open, and a tap there would go to what they have at that place
            return
        i = named(name)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint())
        wait(0.3)

    def tap_info():
        """the "i" is at the top right of the settings: they are opened for it, and put away below the box, so that what follows begins at the lists"""
        tap_item("settingsIcon")
        tap_item("infoIcon")
        QMetaObject.invokeMethod(named("settingsPage"), "close")
        wait(0.5)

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

    def all_items(item):                                    # everything in sight
        return [x for c in item.childItems() if c.isVisible() for x in [c] + all_items(c)]

    def landed(count):                                      # an app that has just come has its tick only after a moment
        for _ in range(40):
            if len(badges(plane)) == count and named("landingTick") is None:
                return True
            wait(0.1)
        return False

    def badges(item):                                       # the green ticks of installed apps that are in sight
        return [x for c in item.childItems() if c.isVisible() for x in ([c] if c.objectName() == "hereBadge" else []) + badges(c)]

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
        svc["files"] = [usb_file(7, "lost", installedVersion="2.0")]
        wait(2)
        check("USB: an app whose record is gone says so, and can be installed", any("no record of it" in t for t in texts(plane)) and there("Install"), texts(plane))
        n = len(svc["posts"])
        tap("Install")
        check("USB: it asks whether to take it over", "Take over App 7?" in texts(plane) and any(t.startswith("file7.vbf") and "App 7 2.0 is on the unit already" in t and "came with the car" in t for t in texts(plane)) and
              not [p for p in svc["posts"][n:] if "install" in p], texts(plane))
        picture("usb-lost")
        tap("Yes")
        wait(1)
        check("USB: and a yes says so to the service", "/api/usb/install?look=%d&n=7&replace=1" % svc["look"] in svc["posts"][n:], svc["posts"][n:])
        for d in store.childItems():
            if d.property("result") is not None:
                d.setProperty("visible", False)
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
        svc.update(offline=True, read=False)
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
        # the car's connection can take more than five minutes: it must not give up before that (the timer is made faster here)
        again = [t for t in store.findChildren(QObject) if t.property("interval") == 20000][0]
        card = lambda: any("Cannot reach" in x for x in texts(plane))
        QQmlProperty(again, "interval").write(300)
        svc["offline"] = True
        store.setProperty("lookTries", 1)
        QMetaObject.invokeMethod(store, "look")
        wait(14)
        check("offline for long: it goes on trying", store.property("lookTries") > 7 and card(), store.property("lookTries"))
        svc["offline"] = False
        wait(4)
        check("connection back after long: the message goes by itself", not card() and store.property("lookTries") == 0, texts(plane))
        n = looks()
        wait(3)
        check("and then it is quiet", looks() == n, looks() - n)
        svc["offline"] = True
        QMetaObject.invokeMethod(store, "look")
        wait(2)
        check("a Refresh of the user's without a connection says so", card(), texts(plane))
        svc["offline"] = False
        wait(4)
        check("and that message goes by itself, too", not card(), texts(plane))
        QQmlProperty(again, "interval").write(20000)
        n = looks() - 3                           # what follows counts from here
        del svc["read"]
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
        both = "Add repositories automatically"
        def switches(item):
            return ([item] if item.property("label") == both else []) + [x for c in item.childItems() if c.isVisible() for x in switches(c)]
        auto = lambda: [i.property("on") for i in switches(plane)]
        check("repositories are not added automatically unless the user wants it", auto() == [False], auto())
        check("the switch for that is on the card, under Discover", xs[0][1].y() + 40 < button(both)[1].y() < xs[1][1].y() - 40 and button(both)[1].x() < 748, (xs[0], button(both), xs[1]))
        tap(both)
        wait(0.6)
        check("a tap switches it on", "/api/auto-add?on=1" in svc["posts"] and auto() == [True], (svc["posts"][-3:], auto()))
        picture("repos-auto")
        tap_item("settingsIcon")
        wait(0.3)
        check("the settings have the same switch", auto() == [True, True] and any("One you remove stays away" in t for t in texts(plane)), auto())
        picture("settings-auto")
        reach(both)
        i = switches(named("settingsPage"))[0]
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint())
        wait(0.6)
        check("which switches it off again", svc["posts"][-1] == "/api/auto-add?on=0" and auto() == [False, False], (svc["posts"][-3:], auto()))
        tap("Close")
        svc["posts"][:] = [p for p in svc["posts"] if "auto-add" not in p]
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
    def variant(v):
        return v.toVariant() if hasattr(v, "toVariant") else v

    def after_removal():
        # The bin takes the place of Install for a while after the next answer from the service.
        for _ in range(40):
            if not variant(store.property("installed")) and named("bin") is None and there("Install"):
                return
            wait(0.1)
        check("Install returns after the removal animation", False, labels(plane))

    def listed():
        """the names of all apps in the list, also of those further down, in its order"""
        todo = [plane]
        while todo:
            i = todo.pop()
            if i.property("supportedOnly") is not None:
                return [o["app"]["name"] for o in variant(i.property("shown"))]
            todo += i.childItems()

    def page_checks():
        """the page of an app, with what its author wrote"""
        ref = lambda n, st="ready": {"state": st, "w": 400 if st == "ready" else 0, "h": 300 if st == "ready" else 0, "url": "/api/page/picture?n=%d&v=1" % n if st == "ready" else "", "ref": "shots/%d.png" % n}
        page = lambda: named("appPage")
        was = {k: svc.get(k) for k in ("apps", "installed", "newest", "repos")}
        svc.update(newest=True, repos=[{"index": 0, "on": True, "apps": 1, "loaded": True, "url": "u", "label": "ann/apps", "name": "Ann's apps", "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}])
        svc["apps"] = []
        svc["apps"].append(dict(repo=0, size=1, conflict="", icon="", id="0x00000077", name="Paged", author="Ann", version="3.0", versionCode=30, state="update", installedVersion="1.0", supported=True, madeFor=True, ihu="", page=True, summary="In short.", versions=[]))
        svc["installed"] = [{"id": "0x00000077", "name": "Paged", "version": "1.0", "versionCode": 10, "icon": "", "repo": "u", "repoLabel": "ann/apps", "previous": None}]
        long = "\n\n".join("Paragraph %d of a page that is longer than the screen, and so has to be pushed up." % i for i in range(30))
        svc["page"] = {"repo": svc["apps"][-1]["repo"], "id": "0x00000077", "rev": 5, "loading": True, "waits": False, "error": "", "page": "", "changes": "", "pictures": []}
        wait(2)
        tap("Apps")
        n = len(svc["posts"])
        tap("Details of Paged")
        check("page: the service is asked for the author's page", svc["posts"][n:] == ["/api/page/open?repo=%d&id=0x00000077" % svc["apps"][-1]["repo"]], svc["posts"][n:])
        wait(0.4)
        check("page: until it is there the summary stands in for it", "In short." in texts(page()) and named("loadingPage") is not None, texts(page()))
        svc["page"].update(rev=6, page="# Paged\n\nHello <script>x</script> **there**.\n\n![One](shots/0.png)\n![Two](shots/1.png)\n\n- An item\n\n![Gone](shots/2.png)\n\n" + long + "\n\n![Last](shots/3.png)",
                           changes="## 3.0\n- Third\n\n## 2.0\n- Second\n\n## 1.0\n- First", pictures=[ref(0, "waits"), ref(1), ref(2, "none"), ref(3)])
        wait(1)
        t = texts(page())
        check("page: and the outline of a page is gone once it is there", named("loadingPage") is None)
        check("page: then the author's text, without its title, which is there already", any(x.startswith("Hello") and "<b>there</b>" in x for x in t) and "In short." not in t and t.count("Paged") <= 2 and "An item" in t, t)
        check("page: and what is new in the newest version, no older ones", {"What's new", "3.0", "Third"} <= set(t) and not {"Second", "First"} & set(t), t)
        check("page: nothing that the author wrote gets through as markup", not any("<script" in x for x in t), t)
        check("page: a picture that cannot be shown is named", "Picture not shown: Gone" in t, t)
        tap("Show more")
        check("page: all versions on request", {"Third", "Second", "First"} <= set(texts(page())), texts(page()))
        tap("Show less")
        check("page: and only the newest again", "Third" in texts(page()) and "Second" not in texts(page()), texts(page()))
        title = named("pageTitle")
        check("page: nor buttons: they are below too", named("pageActions") is None)
        check("page: at the top the bar has no title: it is below", title.opacity() == 0, title.opacity())
        flick = named("appPageList")
        flick.setProperty("contentY", named("authorsPage").y())
        wait(0.5)
        check("page: a picture is read once it is known, and one far below is not yet", {re.search(r"n=(\d)", x).group(1) for x in svc.get("shots", [])} == {"1"}, svc.get("shots"))
        svc["page"]["pictures"][0] = ref(0)
        svc["page"]["loading"] = False
        wait(1)
        todo, strips = [page()], []
        while todo:
            i = todo.pop()
            todo += i.childItems()
            strips += [i] if i.objectName() == "pictureStrip" and i.isVisible() else []
        strip = max(strips, key=lambda i: i.property("contentWidth"))
        check("page: the other one comes in beside it, and the first is not read again", [re.search(r"n=(\d)", x).group(1) for x in svc["shots"]] == ["1", "0"] and strip.property("contentWidth") > 500, svc["shots"])
        check("page: further down the bar has the app's picture and name", title.opacity() == 1 and {"P", "Paged"} <= set(texts(title)), (title.opacity(), texts(title)))
        acts = named("pageActions")
        signs = [(round(i.mapToScene(QPointF(0, 0)).x()), i.property("label")) for i in acts.childItems() if i.isVisible() and i.property("label")] if acts else []
        end = title.mapToScene(QPointF(title.width(), 0)).x()
        check("page: and what can be done with it, as signs on the right, beside the name", len(signs) >= 1 and signs == sorted(signs) and end <= signs[0][0] and "Uninstall" in [x[1] for x in signs], (signs, end))
        picture("page-text")
        states = len(svc["posts"])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, strip.mapToScene(QPointF(60, 60)).toPoint())
        wait(0.6)
        large = named("picturePage")
        check("page: a tap shows a picture as large as the screen", large is not None and "1 of 2" in texts(large), large and texts(large))
        picture("page-picture")
        tap("Close the picture")
        check("page: and back to the same place", named("picturePage") is None and page() is not None and flick.property("contentY") > 0 and len(svc["posts"]) == states)
        flick.setProperty("contentY", flick.property("contentHeight") - flick.height())
        wait(0.6)
        check("page: at the end the last picture is read, too", any("n=3" in x for x in svc["shots"]), svc["shots"])
        flick.setProperty("contentY", 0)
        wait(0.3)
        picture("page")
        svc["installed"][0]["inUse"] = True
        wait(2)
        b = button_item("Uninstall")
        bars = [i for i in all_items(plane) if i.objectName() == "playing"]
        check("page: an app that is open cannot be uninstalled just now, and its button shows it", b.property("held") and len(bars) == 1, (b.property("held"), bars))
        picture("page-open")
        del svc["installed"][0]["inUse"]
        wait(2)
        check("page: closed again it can", not button_item("Uninstall").property("held"))
        n = len(svc["posts"])
        tap("Update")
        wait(0.6)
        if there("Yes"):
            tap("Yes")
            wait(0.3)
        check("page: its button updates the app, and the page stays", [p for p in svc["posts"][n:] if p.startswith("/api/queue?apps=")] == ["/api/queue?apps=%d:0x00000077" % svc["apps"][-1]["repo"]] and page() is not None, svc["posts"][n:])
        svc["queue"] = []
        plane.setProperty("layoutState", 2)
        wait(0.3)
        plane.setProperty("layoutState", 3)
        wait(1)
        check("page: it is there again after the car's home screen", page() is not None)
        tap("Close")

        # ---- it grows out of its card, and goes back there
        card = button("Details of Paged")[1]
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, card)
        steps, end = [], time.time() + 1
        while time.time() < end and (not steps or steps[-1][0] < 1):
            wait(0.02)
            icon = named("flyingIcon")
            steps.append((page().property("grown"), icon and round(icon.width())))
        sizes = [w for _, w in steps if w]
        check("page: it opens in steps, and the picture grows with it", len([g for g, _ in steps if 0 < g < 1]) >= 3 and steps[-1] == (1, None) and sizes == sorted(sizes) and len(set(sizes)) >= 3, steps)
        page().setProperty("origin", None)
        QMetaObject.invokeMethod(page(), "close")
        QMetaObject.invokeMethod(page(), "close")
        wait(0.5)
        check("page: closing it twice does no harm, also without a card to go back to", page() is None)
        QMetaObject.invokeMethod(store, "openPage", Q_ARG("QVariant", "0x00000077"), Q_ARG("QVariant", "Paged"))
        QMetaObject.invokeMethod(page(), "close")
        wait(0.4)
        check("page: closed before it was open, it is gone", page() is None)
        tap("Details of Paged")
        QMetaObject.invokeMethod(page(), "close")
        wait(0.05)
        QMetaObject.invokeMethod(store, "openPage", Q_ARG("QVariant", "0x00000077"), Q_ARG("QVariant", "Paged"))
        wait(0.7)
        check("page: opened while it closes, it stays, with its text", page() is not None and page().property("grown") == 1 and any(x.startswith("Hello") for x in texts(page())), page() and texts(page()))
        tap("Close")
        svc["page"].update(rev=7, page="", changes="", pictures=[], error="Cannot reach x")
        tap("Details of Paged")
        wait(0.8)
        check("page: one that cannot be read says why, with the summary", "The author's page could not be read: Cannot reach x" in texts(page()) and "In short." in texts(page()), texts(page()))
        tap("Close")
        svc.update(was)
        wait(2)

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

        # ---- the filter: at first only what can be installed on this unit
        before = svc["apps"]
        svc["apps"] = [app(0, 20, "Old radar", 1, supported=False, madeFor=False, ihu="3.0", author="Ann"), app(0, 21, "Kept", 2, "update", supported=False, madeFor=False, ihu="3.0"),
                                app(1, 22, "An app with a name that is much too long for the card it is on", 1, author="Somebody with a rather long name as well", version="10.20.30-beta-with-a-long-tail", ihu="3.0, 3.1, 3.2", summary="A summary that goes on for longer than the two lines there are, so that its end has to be cut off somewhere around here, and not run into the button")] + before
        wait(2)
        names = listed()
        check("an app that is not for this IHU is left out at first", "Old radar" not in names and "Radio" in names, names)
        check("but not one that is installed", "Kept" in names, names)
        check("the card says who made the app, and its version", {"Zoe Zimmer", "5.0"} <= set(texts(plane)), texts(plane))
        picture("apps-cards")

        # ---- the card says little, unless the settings ask for more
        check("a card says neither the size nor an IHU version that is this car's", not [x for x in texts(plane) if "kB" in x or "MB" in x or "IHU 3.0, 3.1" in x], texts(plane))
        list_page = lambda: named("appPage")
        tap("Details of weather")
        check("a tap on a card opens the app's page", list_page() is not None and {"weather", "Close"} <= set(texts(list_page()) + labels(list_page())), texts(plane))
        check("without a page of its author's nothing is asked for", not [p for p in svc["posts"] if "/api/page" in p], svc["posts"][-3:])
        check("the page says nothing technical, unless the settings ask for it", "App ID" in texts(list_page()) and "SHA-256 of the package" not in texts(list_page()), texts(list_page()))
        tap("Close")
        check("and closes", list_page() is None)
        svc["details"] = True
        svc["apps"][2].update(url="https://x.example/packages/long-name-of-a-package-1.0.zip", sha256="ab" * 32, folder="", versions=[{"version": "0.9", "versionCode": 9, "size": 1, "supported": True}], summary="A summary that goes on for longer than the two lines there are, so that its end has to be cut off, and can only be read where the card is opened. This is its very end.")
        wait(2)
        name = svc["apps"][2]["name"]
        tap("Details of " + name)
        wait(0.6)
        t = texts(list_page())
        check("with details on, the page says all there is to know", {"Download size", "Made for", "App ID", "Repository", "Older versions", "0.9", "ab" * 32, "https://x.example/packages/long-name-of-a-package-1.0.zip", "No"} <= set(t) and
              any(x.endswith("This is its very end.") for x in t), t)
        check("what is not known is left out", "Folder on the unit" not in t, t)
        picture("apps-details")
        tap("Close")
        svc["installed"] = [have(0xABC3, "Radio", 1, "bob/apps")]
        svc["installed"][0]["folder"] = "\\HDD3\\Qt\\0x0000ABC3"
        wait(2)
        tap("Installed")
        tap("Details of Radio")
        wait(0.6)
        t = texts(list_page())
        check("so it is on the Installed tab, with the folder", {"Installed version", "\\HDD3\\Qt\\0x0000ABC3", "J\u00fcrgen"} <= set(t), t)
        picture("installed-details")
        svc.update(details=False, installed=[])
        wait(4)
        check("an app that is gone leaves its page as it was, without the button to uninstall it", list_page() is not None and not there("Uninstall") and "SHA-256 of the package" not in texts(list_page()), texts(list_page()))
        tap("Close")
        tap("Apps")
        tap("Search")
        for c in "radar":
            tap(c)
        check("while typing it says that one more is hidden", "Nothing matches so far. 1 app not supported on this IHU is hidden." in texts(plane), texts(plane))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lowest("Search"))
        wait(0.3)
        check("a search that finds only such an app says how to see it", rows() == [] and any(t.startswith('No supported app matches "radar". 1 app is hidden') for t in texts(plane)), texts(plane))
        picture("apps-hidden")
        tap("Supported apps only")
        check("a tap on the filter shows it, greyed out", [r[0] for r in rows()] == ["Old radar"] and there("Not for this IHU"), rows())
        tap("Clear search")
        picture("apps-all")
        check("then all of them are listed: what cannot be used here after the others, what is installed last", listed()[-2:] == ["Old radar", "Kept"] and len(listed()) == 7, listed())
        tap("Supported apps only")
        check("and another tap hides it again", "Old radar" not in listed(), listed())
        svc["installed"] = [have(30, "Has it", 1, "ann/apps"), have(31, "Newer", 1, "ann/apps")]
        svc["apps"] = [app(0, 30, "Has it", 1, "installed"), app(0, 32, "One", 1), app(1, 31, "Newer", 2, "update"), app(1, 33, "Two", 1)]
        wait(2)
        check("updates come first, installed apps last", listed() == ["Newer", "One", "Two", "Has it"] and [r[0] for r in rows()] == listed(), (listed(), rows()))
        picture("apps-order")
        svc["installed"], svc["apps"] = [], before
        wait(2)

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
        check("and it comes from the chosen one", installs() == ["/api/queue?apps=0:0x00000001"], installs())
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
        check("a higher number in another repository is no update", ("Weather", 0, "installed") in rows() and not there("Update") and landed(1) and "From ann/apps" in texts(plane), (rows(), texts(plane)))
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
        after_removal()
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

        # ---- Manage: the app the unit still has, even where another app has the same ID
        svc["apps"] = [app(0, 0x50, "Player", 2, "lost", installedVersion="1.0"), app(1, 0x50, "Player", 3, "lost", installedVersion="1.0"),
                       app(2, 0x50, "Other", 4, "foreign")]
        wait(2)
        tap("Installed")
        wait(0.6)
        n = len(installs())
        check("Manage lists the matching app once", len(all_of("Install")) == 1 and "Player" in texts(plane) and "Other" not in texts(plane), labels(plane))
        tap("Install")
        check("only repositories of that app are offered for takeover", there("ann/apps  (2.0)") and there("bob/apps  (3.0)") and "Other" not in texts(plane), labels(plane))
        if there("bob/apps  (3.0)"):
            tap("bob/apps  (3.0)")
            check("the chosen repository still needs confirmation", "Take over Player?" in texts(plane) and any("From: bob/apps" in t for t in texts(plane)), texts(plane))
        tap("Cancel")
        svc["apps"] = [app(0, 0x50, "Player", 2, "lost", installedVersion="1.0", supported=False)]
        wait(2)
        check("an unsupported takeover is disabled", there("Not supported") and not button_item("Not supported").property("active")
              and not there("Install") and not there("Uninstall") and len(installs()) == n, labels(plane))
        tap("Apps")
        svc.update(apps=None, repos=True, installed=True, newest=False)
        wait(2)

    # ---- several apps updated one after the other, in the banner
    def tile_checks():
        """the apps as tiles, with a finger: a tap opens the page, a long touch installs"""
        was = {k: svc.get(k) for k in ("apps", "installed", "view", "ask-install")}
        one = lambda n, name, state="available", **more: dict({"repo": 0, "id": "0x%08X" % n, "size": 5000, "versionCode": 2, "state": state, "name": name, "version": "2.0", "summary": "What it does", "author": "",
                                                               "installedVersion": "", "conflict": "", "supported": True, "madeFor": True, "ihu": "", "icon": "", "versions": []}, **more)
        have = lambda n, name, code: {"id": "0x%08X" % n, "name": name, "version": "%d.0" % code, "versionCode": code, "icon": "", "repo": "u", "repoLabel": "a/b", "previous": None}
        svc["apps"] = [one(0x51, "Older", "update"), one(0x52, "Compass"), one(0x53, "Radio"), one(0x54, "Here", "installed")]
        svc.update(installed=[have(0x51, "Older", 1), have(0x54, "Here", 2)], view="names")
        svc["ask-install"] = False
        wait(2.5)
        tap("Apps")
        page = lambda: named("appPage")
        asked = lambda: [p for p in svc["posts"] if p.startswith(("/api/install?", "/api/queue?"))]
        spot = lambda name: button("Details of " + name)[1]

        def hold(p, seconds):
            QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, p)
            wait(seconds)

        def let_go(p):
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, p)
            wait(0.5)

        check("tiles: the service's choice counts", store.property("view") == "names" and "Compass" in texts(plane), store.property("view"))
        picture("tiles")
        tap("Details of Compass")
        wait(0.4)
        check("tiles: a tap opens the page, and installs nothing", page() is not None and page().property("appId") == "0x00000052" and not asked(), asked())
        page().setProperty("visible", False)
        p = spot("Compass")
        hold(p, 0.45)
        check("tiles: a long touch shows what it is about to do", named("holdDisc") is not None and not asked(), asked())
        picture("tiles-hold")
        let_go(p)
        check("tiles: let go early, nothing happens", not asked() and page() is None and named("holdDisc") is None, asked())
        hold(p, 0.9)
        n = len(asked())
        let_go(p)
        check("tiles: held to its end it installs, once, and opens nothing", n == 1 and len(asked()) == 1 and "0x00000052" in asked()[0] and page() is None, asked())
        p = spot("Here")
        hold(p, 0.9)
        check("tiles: nothing to install on one that is here", len(asked()) == 1 and named("holdDisc") is None, asked())
        let_go(p)
        check("tiles: its page opens", page() is not None)
        page().setProperty("visible", False)
        queue = [{"id": "0x00000052", "repo": 0, "state": "running", "live": False, "update": False, "name": "Compass", "error": ""}]
        svc.update(kind="update", until=time.time() + 60, queue=queue, cancel=True, phase="downloading", **{"job-app": "Compass", "job-done": 300, "job-total": 1000})
        wait(3)
        check("tiles: on its way it has a cross", named("crossBadge") is not None and there("Cancel Compass"), labels(plane))
        picture("tiles-down")
        queue[0]["repo"] = 2                             # the user chose another repository than the list shows first
        wait(2.5)
        check("tiles: also when it comes from another repository", named("crossBadge") is not None and there("Cancel Compass"), labels(plane))
        off = lambda: [x for x in svc["posts"] if x.startswith("/api/queue/cancel")]
        tap("Details of Compass")
        check("tiles: beside the cross a tap opens its page then, too", page() is not None and not off(), off())
        page().setProperty("visible", False)
        tap("Cancel Compass")
        check("tiles: the cross calls it off", off() == ["/api/queue/cancel?id=0x00000052"] and page() is None, off())
        svc["until"] = 0
        for k in ("queue", "cancel", "phase", "job-app", "job-done", "job-total"):
            svc.pop(k, None)
        svc["apps"] = svc["apps"] + [one(0x60 + i, "More %d" % i) for i in range(40)]
        wait(3)
        p = spot("Radio")
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, p)
        for i in range(12):
            QTest.mouseMove(view, p - QPoint(0, 10 * i))
            wait(0.03)
        wait(0.8)
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, p - QPoint(0, 110))
        wait(0.6)
        check("tiles: a scroll that begins on one is no long touch", len(asked()) == 1 and page() is None, asked())
        svc.update(was)
        wait(2.5)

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
        def reading():
            """the first app that is seen whole, and where it is"""
            top = rows.mapToScene(QPointF(0, 0)).y()
            return min(x for x in ((c.mapToScene(QPointF(0, 0)).y(), variant(c.property("app"))["name"]) for c in rows.property("contentItem").childItems()
                                   if c.isVisible() and c.property("app") is not None) if x[0] >= top)
        y = reading()
        svc["queue"][0]["state"], svc["queue"][1]["state"] = "done", "running"
        svc["job-app"] = "Radio <b>"
        order = listed()
        svc["apps"] = [app(0, 1, "Weather", 2, "installed")] + svc["apps"][1:]
        wait(1.5)
        check("the list stays where it is when an app is done", reading()[1] == y[1] and abs(reading()[0] - y[0]) < 2 and rows.property("contentY") - rows.property("originY") > 500 and "2 of 3" in texts(plane), (y, reading()))
        check("and no app changes its place while others are on their way: a tap must not hit another one", listed() == order and order[0] == "Weather", listed())
        n = len(queued())
        spots = [p for p in all_of("Install") if 430 < p.y() < 780][:3]
        for p in spots:
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, p)
            wait(0.15)
        wait(0.8)
        check("others can be added with a tap each, without a question", len(spots) > 1 and len(set(queued()[n:])) == len(spots) and all(q.startswith("/api/queue?apps=0:0x000000") for q in queued()[n:]) and not there("Yes") and not dialog.isVisible(), queued())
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
        store.setProperty("tab", "repos")                    # out of sight they are sorted
        wait(0.6)
        store.setProperty("tab", "apps")
        wait(0.6)
        check("and the app that is done has moved to the end, below those that can be installed", listed()[-1] == "Weather" and len(listed()) == 19, listed())

        # ---- one app, and all well
        svc["queue"] = [entry(2, "Radio <b>", "running")]
        svc.update({"phase": "handing over", "job-app": "Radio <b>", "job-done": 0, "job-total": 0})
        store.setProperty("tab", "installed")
        store.setProperty("tab", "apps")
        wait(0.5)
        rows.setProperty("contentY", rows.property("originY"))
        wait(0.3)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of("Update")[0])
        wait(1.5)
        t = texts(plane)
        check("one update goes in the banner too, without a count", {"Updating Radio <b>", "The unit is installing it"} <= set(t) and not [x for x in t if " of " in x] and not there("Leave the rest"), t)
        svc["queue"][0].update(state="done")
        svc["until"] = 0
        wait(1.5)
        check("then it says that it is ready", {"Radio <b> is updated", "Ready to use."} <= set(texts(plane)), texts(plane))
        picture("updates-done")
        wait(8)
        check("which goes by itself", named("jobBanner") is None, texts(plane))

        # ---- several installed with a tap each: what is seen on the apps themselves
        def rings():
            todo, out = [plane], []
            while todo:
                i = todo.pop()
                todo += [c for c in i.childItems() if c.isVisible()]
                if i.property("turning") is not None and i.property("step") is not None:
                    out.append((i.mapToScene(QPointF(0, 0)).y(), i.property("label"), i.property("step"), [t for t in texts(i)]))
            return [x[1:] for x in sorted(out)]
        save = svc["apps"], svc["installed"], svc["queue"]
        svc["apps"], svc["installed"], svc["queue"] = others[:6], [], []
        store.setProperty("trusted", {})
        wait(7)
        order = listed()
        # a finger that misses the button a little
        middle, half = all_of("Install")[0], 38
        check("a small arrow shows that there is more behind a card", named("goSign") is not None and "Details" not in texts(plane), texts(plane))
        for name, dx, dy in (("beside", -half - 32, 0), ("above", 0, -half - 34), ("below", 0, half + 34)):
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPointF(middle.x() + dx, middle.y() + dy).toPoint())
            wait(0.3)
            check("a touch " + name + " the button, but not near it, does nothing: the card stays shut", named("appPage") is None and not there("Yes"), texts(plane)[:8])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPointF(middle.x() - half - 15, middle.y()).toPoint())
        wait(0.3)
        check("one that only just misses it is meant for it", there("Yes") and named("appPage") is None, texts(plane)[:8])
        tap("No") if there("No") else tap("Cancel")
        wait(0.3)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPointF(middle.x() - half - 90, middle.y()).toPoint())
        wait(0.6)
        check("the rest of the card opens the app's page", named("appPage") is not None, texts(plane)[:8])
        QMetaObject.invokeMethod(named("appPage"), "close")
        wait(0.6)
        spots = all_of("Install")[:3]
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, spots[0])
        wait(0.3)
        check("the first app from a repository comes with the warning", any("Install only from sources you trust" in t for t in texts(plane)) and any("a tap is enough" in t for t in texts(plane)), texts(plane))
        picture("tap-first")
        svc["queue"] = [entry(20, "App 00", "running", update=False)]
        svc.update({"phase": "starting", "job-app": "App 00", "job-done": 0, "job-total": 0})
        tap("Yes")
        wait(0.7)
        check("a start without a size only runs round", rings() == [("Installing", 0, [])], rings())
        picture("tap-start")
        now = all_of("Install")
        check("the buttons of the others have not moved", now[:2] == spots[1:], (spots, now))
        for n, p in ((21, spots[1]), (22, spots[2])):
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, p)
            svc["queue"].append(entry(n, "App %02d" % (n - 20), "waiting", update=False))
            wait(0.1)
        svc.update({"phase": "downloading", "job-done": 420000, "job-total": 1000000})
        wait(1.6)
        check("the next ones wait, without a question", queued()[-2:] == ["/api/queue?apps=0:0x00000015", "/api/queue?apps=0:0x00000016"] and not there("Yes") and [r[0] for r in rings()] == ["Installing", "Waiting", "Waiting"], (queued()[-3:], rings()))
        check("the ring shows how much is downloaded", rings()[0][1:] == (26, ["42%"]), rings())
        picture("tap-several")
        # not wanted after all
        check("an older service cannot call one off: there is no cross", not all_of("Cancel"), all_of("Cancel"))
        svc["cancel"] = True
        wait(1.2)
        check("beside each ring is a cross, as long as it is not downloaded", len(all_of("Cancel")) == 3 and [r[0] for r in rings()] == ["Installing", "Waiting", "Waiting"], (all_of("Cancel"), rings()))
        picture("tap-cancel")
        svc["queue"].append(entry(23, "App 03", "waiting", update=False))
        wait(1)
        four = all_of("Cancel")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, four[3])
        wait(0.1)
        check("a tap on it calls off that one", queued()[-1] == "/api/queue/cancel?id=0x00000017" and [r[0] for r in rings()][3:] == ["Cancelling"], (queued()[-2:], rings()))
        svc["queue"][3]["state"] = "cancelled"
        wait(1.5)
        check("and it can be installed again, in the same place", listed() == order and len(rings()) == 3 and len(all_of("Install")) >= 1 and "of 3" in " ".join(texts(plane)), (rings(), texts(plane)))
        svc["cancel"] = False
        wait(1.2)
        check("what is downloaded has none any more, those that wait do", len(all_of("Cancel")) == 2, all_of("Cancel"))
        del svc["cancel"]
        svc["queue"].pop()
        wait(1)
        svc["queue"][0]["state"], svc["queue"][1]["state"] = "done", "running"
        svc["apps"] = [app(0, 20, "App 00", 1, "installed")] + others[1:6]
        svc.update({"job-app": "App 01", "job-done": 990000})
        ticks, end = [], time.time() + 4
        while time.time() < end:
            wait(0.03)
            t = named("landingTick")
            if t is not None:
                p = t.mapToScene(QPointF(0, 0))
                ticks.append((round(p.x()), round(t.width()), len(badges(plane))))
        check("a tick takes the place of its ring, and flies to its picture, where it stays",
              len(ticks) > 15 and ticks[0][0] > 550 and ticks[-1][0] < 250 and ticks[-1][1] < ticks[0][1] and ticks[0][2] == 0 and len(badges(plane)) == 1, (len(ticks), ticks[:2], ticks[-2:], len(badges(plane))))
        check("one that is done has its tick, in its place", listed() == order and [r[0] for r in rings()] == ["Installing", "Waiting"], (listed(), rings()))
        picture("tap-next")
        svc["queue"][1]["state"] = svc["queue"][2]["state"] = "done"
        svc["apps"] = [app(0, 20 + i, "App %02d" % i, 1, "installed") for i in range(3)] + others[3:6]
        svc["until"] = 0
        wait(1.6)
        check("at the end it says so, and they are still in their place", "3 apps installed" in texts(plane) and listed() == order and not rings(), (texts(plane), listed()))
        wait(7)
        check("and stay there for as long as the list is looked at", listed() == order, listed())
        store.setProperty("tab", "repos")
        wait(0.6)
        store.setProperty("tab", "apps")
        wait(0.6)
        check("the next time they are at the end of it", listed() == order[3:] + order[:3], listed())
        svc["apps"], svc["installed"], svc["queue"] = save
        store.setProperty("outcome", None)
        wait(2)

        # ---- the place on the home screen
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        wait(2)
        check("home screen: the card and an app fit", 499 < button("Update all")[1].y() < all_of("Update")[0].y() < button("Full screen")[1].y() - 40, (all_of("Update"), button("Update all")))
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
        check("nor an i: that is in the settings", named("infoIcon") is None and named("settingsIcon") is not None)
        tap_item("settingsIcon")
        icon, gear = named("infoIcon"), named("settingsPage")
        at = icon.mapToScene(QPointF(icon.width(), 0))
        check("the settings have it at their top right", gear.width() - 40 < at.x() <= gear.width() - 8 and at.y() < 40, (at.x(), at.y(), gear.width()))
        tap_item("infoIcon")
        seen = texts(plane)
        check("it opens what is known about the unit", "About this unit" in seen, seen)
        picture("info-over-settings")
        QMetaObject.invokeMethod(named("infoPage"), "close")
        wait(0.5)
        check("and the settings are still there after it", named("infoPage") is None and named("settingsPage") is not None and "Settings" in texts(plane), texts(plane))
        QMetaObject.invokeMethod(named("settingsPage"), "close")
        wait(0.5)
        tap_info()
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

        # ---- the unit's notifications
        kinds = ["Show notifications", "Installs and updates", "Updates ready", "New apps", "New repositories"]
        shown = lambda: [k for k in kinds if there(k)]
        order = [t for t in texts(named("settingsPage")) if t in ("Updates", "Notifications", "Apps", "Repositories", "This car", "Storage")]
        check("the settings are in groups", order == ["Updates", "Notifications", "Apps", "Repositories", "This car", "Storage"], order)
        check("notifications have a switch for all, and one for each kind", shown() == kinds, shown())
        reach("New apps")
        picture("settings-notify")
        for name, what in zip(kinds[1:], ("updating", "ready", "apps", "repos")):
            tap(name)
            wait(0.4)
            tap(name)
            wait(0.4)
            check("the switch for " + name.lower() + " goes off and on", svc["posts"][-2:] == ["/api/notify?what=%s&on=%d" % (what, on) for on in (0, 1)], svc["posts"][-3:])
        flick = named("settingsList")
        flick.setProperty("contentY", 300)
        wait(0.3)
        bar = named("sliderTouch")
        spot = lambda step: bar.mapToScene(QPointF(bar.width() * (0.06 + 0.88 * step / 3), bar.height() / 2)).toPoint()
        line = bar.parentItem()
        check("the slider for the duration is there, and stands where it was left", bar.isVisible() and line.property("now") == 2 and "Long" in texts(line), texts(line))
        n = len(svc["posts"])
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, spot(2))
        for step in (1.6, 2.4, 2.7, 3):
            QTest.mouseMove(view, spot(step) + QPoint(0, 30))
            wait(0.1)
        check("it follows the finger, and says nothing to the service on the way", line.property("now") == 3 and "Extra long" in texts(line) and svc["posts"][n:] == [] and flick.property("contentY") == 300, (line.property("now"), svc["posts"][n:]))
        picture("settings-slider")
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, spot(3))
        wait(1)
        check("let go, the choice is kept", svc["posts"][n:] == ["/api/notify/duration?step=3"] and line.property("value") == 3 and line.property("now") == 3, (svc["posts"][n:], line.property("value")))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, spot(0))
        wait(1)
        check("a touch on a step goes there", svc["posts"][-1] == "/api/notify/duration?step=0" and line.property("now") == 0, svc["posts"][-2:])
        tap("Show notifications")
        wait(0.6)
        check("with all of them off the kinds are gone", svc["posts"][-1] == "/api/notify?what=all&on=0" and shown() == kinds[:1], (svc["posts"][-2:], shown()))
        svc["notify"]["why"] = "The recovery stick switched them off."
        wait(2)
        check("when it was not the user, it says why", "Switched off to be safe. The recovery stick switched them off." in texts(plane), texts(plane))
        picture("settings-notify-off")
        tap("Show notifications")
        wait(0.6)
        check("and they come back", shown() == kinds, shown())
        reach("Show app details")
        x, p = button("Show app details")
        n = len(svc["posts"])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(200, p.y()))
        wait(0.6)
        check("a touch on the words of a line counts, too", svc["posts"][n:] == ["/api/details?on=1"], svc["posts"][n:])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(200, p.y()))
        wait(0.6)
        seen = [store.property("color").name()]
        for light in (8, 6):                                    # as the unit tells it, while all of this is open
            plane.setProperty("light", light)
            wait(0.2)
            seen.append(store.property("color").name())
        check("the whole screen follows the car's light while it is open", seen == ["#131314", "#171117", "#0f150f"], seen)
        reach("Match the ambient light")
        picture("settings-light")
        tap("Match the ambient light")
        wait(0.6)
        seen = [store.property("color").name()]
        plane.setProperty("light", 8)
        wait(0.2)
        seen.append(store.property("color").name())
        check("switched off it is blue at once, and stays so", svc["posts"][-1] == "/api/mood?on=0" and seen == ["#131314"] * 2, (svc["posts"][-1:], seen))
        tap("Match the ambient light")
        wait(0.6)
        check("and on again it has the light's colour", store.property("color").name() == "#171117", store.property("color").name())
        plane.setProperty("light", 0)
        wait(0.2)
        store.setProperty("notice", "The choice could not be saved.")
        wait(0.3)
        check("a choice that was not kept is said on the page itself", "The choice could not be saved." in texts(named("settingsPage")), texts(named("settingsPage"))[:4])
        picture("settings-trouble")
        store.setProperty("notice", "")
        place = plane.property("safeHeight")
        plane.setProperty("safeHeight", 200)
        wait(0.5)
        check("the small tile is not covered by it", named("settingsPage").opacity() == 0)
        plane.setProperty("safeHeight", place)
        wait(0.5)
        check("and the page is there again after it", named("settingsPage").opacity() == 1)
        # ---- updates without the screen
        blank = {"state": "off", "running": False, "step": "", "note": "", "off": "", "last": "", "stick": ""}
        about = lambda: [x for x in texts(plane) if x.startswith(("Updates apps and Homebrew", "The test did not", "On."))]
        check("updates in the background are off at first, and say that a test comes first", len(about()) == 1 and "A test run comes first" in about()[0], texts(plane))
        tap("Update in the background")
        wait(0.3)
        check("switching them on asks first, and says what happens", "Update in the background?" in texts(plane) and any("installs nothing" in x and "homebrew_recovery" in x for x in texts(plane)) and
              not [p for p in svc["posts"] if "background" in p], texts(plane))
        picture("background-ask")
        tap("Start test")
        wait(2)
        check("then the test begins", "/api/background?on=1" in svc["posts"])
        tap_item("settingsIcon")
        wait(0.3)
        silent = lambda: not any("est run" in x or "part 1" in x or "in the background" in x for x in texts(plane))
        check("the settings say that it is on, and nothing of the test's steps", about() == ["On. Updates begin after the car has been off and starts again."], about())
        tap("Close")
        svc["background"] = dict(blank, state="second")
        wait(2)
        check("the page says nothing while the test goes well", silent(), texts(plane))
        svc["background"] = dict(blank, state="second", step="Running for another minute")
        wait(2)
        check("nor while its second part runs", silent(), texts(plane))
        svc["background"] = dict(blank, state="second", note="No connection at the last start: no answer")
        tap_item("settingsIcon")
        wait(2)
        picture("background-settings")
        tap("Close")
        sign, panel = named("warningIcon"), lambda: named("warningPanel")
        check("when the test did not get through, there is a warning sign, and nothing over the lists", sign is not None and sign.property("fresh") and not any("did not get through" in x for x in texts(plane)), texts(plane))
        for icon, page in (("settingsIcon", "settingsPage"), ("infoIcon", "infoPage")):
            if icon == "infoIcon":
                tap_item("settingsIcon")
            i = named(icon)
            at = i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint()
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, at)
            way = [c for c in named(page).childItems() if c.property("shown") is not None][0]
            seen = [way.property("shown")] + [way.property("shown") for _ in range(30) if wait(0.02) is None]
            check(page + " grows out of its button", seen[0] < 0.5 and seen == sorted(seen) and seen[-1] == 1, seen)
            QMetaObject.invokeMethod(named(page), "close")
            wait(0.05)
            half = way.property("shown")
            QMetaObject.invokeMethod(named(page), "close")
            wait(0.5)
            check(page + " goes back into it, also when closed twice", 0 < half < 1 and named(page) is None, half)
        QMetaObject.invokeMethod(named("settingsPage"), "close")
        wait(0.5)
        gear = named("settingsIcon")
        check("beside the gear, at its height", 0 < gear.mapToScene(QPointF(0, 0)).x() - sign.mapToScene(QPointF(sign.width(), 0)).x() < 40 and abs(gear.mapToScene(QPointF(0, 0)).y() - sign.mapToScene(QPointF(0, 0)).y()) < 2)
        tap_item("warningIcon")
        check("a tap on it says so and why", any("did not get through" in x for x in texts(panel())) and any("no answer" in x for x in texts(panel())) and not sign.property("fresh"), texts(panel()))
        picture("background-failed")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 900))
        wait(0.4)
        check("a touch beside it closes it, and nothing below is touched", panel() is None and named("warningIcon") is not None and named("appPage") is None)
        moved = lambda sec: max([abs(named("warningSign").rotation()) for i in range(int(sec / 0.02)) if wait(0.02) is None])
        check("looked at, it keeps still", moved(1) == 0)
        svc["restart"] = True
        far = moved(2.5)
        check("the sign shakes when there is news", far > 4, far)
        check("another warning is news, and they are counted", sign.property("count") == 2 and sign.property("fresh") and "2" in texts(sign), (sign.property("count"), texts(sign)))
        tap_item("warningIcon")
        check("both are in the box", {"Restart to finish", "The background test did not get through"} <= set(texts(panel())), texts(panel()))
        picture("warnings")
        svc["restart"] = False
        svc["background"] = dict(blank, state="on")
        wait(2.4)
        check("once nothing is left, the box and the sign go", panel() is None and named("warningIcon") is None)
        check("nothing of it is on the page while all is well", not any("Test run" in x or "in the background" in x for x in texts(plane)), texts(plane))
        svc["background"] = dict(blank, off="The unit was switched off, or something crashed, during this step: Updating Radio. To be safe nothing of Homebrew starts with the car any more.")
        wait(2)
        check("when a crash switched them off, the sign is there again", named("warningIcon") is not None and not any("Updating Radio" in x for x in texts(plane)), texts(plane))
        tap_item("warningIcon")
        check("with the reason behind the sign", "Updates in the background are off" in texts(panel()) and any("Updating Radio" in x for x in texts(panel())), texts(panel()))
        picture("background-off")
        tap("OK")
        check("until it was read", "/api/background/seen" in svc["posts"])
        svc["background"] = dict(blank)
        wait(2)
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
        check("after that Install installs at once, without a dialog", not there("Yes") and [p for p in svc["posts"][n:] if p.startswith("/api/queue?")] and not box.isVisible(), svc["posts"][n:])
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
        def below():                                    # there are more lines than fit
            f = named("settingsList")
            f.setProperty("contentY", max(0, f.property("contentHeight") - f.height()))
            wait(0.2)

        below()
        n = len(svc["posts"])
        tap("Clear")
        check("clearing the cache asks first, and says what stays", "Clear cache and logs?" in texts(plane) and any("logs of homebrew apps on the unit are deleted for good" in t for t in texts(plane)) and any("Your repositories, installed apps and settings stay." in t for t in texts(plane)) and svc["posts"][n:] == [], texts(plane))
        picture("clear-cache")
        tap("Clear")
        wait(0.5)
        check("then it clears it, and reads everything again", [p for p in svc["posts"][n:] if "cache" in p or "refresh" in p] == ["/api/cache/clear", "/api/refresh"], svc["posts"][n:])
        wait(2)
        tap_item("settingsIcon")
        below()
        picture("settings-cache")
        tap("30 days")
        check("how long logs are kept is chosen from a list, with the choice marked", named("logDaysPage") is not None and there("After 1 day") and there("After 30 days") and there("Never"), texts(plane))
        picture("log-days")
        n = len(svc["posts"])
        tap("After 7 days")
        wait(2)
        check("and the choice is kept", svc["posts"][n:] == ["/api/logs/keep?days=7"] and named("logDaysPage") is None, svc["posts"][n:])

        # ---- the permission in the firewall: given and taken back
        n = len(svc["posts"])
        below()
        tap("Allow internet access")
        wait(2)
        check("internet access is taken back with a tap", svc["posts"][n:] == ["/api/allow?on=0"] and "Allow internet access?" not in texts(plane), svc["posts"][n:])
        tap("Allow internet access")
        check("and given again after a question", "Allow internet access?" in texts(plane) and svc["posts"][n:] == ["/api/allow?on=0"], svc["posts"][n:])
        tap("Yes")
        wait(2)
        check("which gives it", svc["posts"][n:n + 2] == ["/api/allow?on=0", "/api/allow?on=1"], svc["posts"][n:])

        # ---- Homebrew removes itself
        tap_item("settingsIcon")
        below()
        n = len(svc["posts"])
        tap("Remove")
        check("Homebrew cannot be removed while an app is installed, and it says why", any("Uninstall the apps first: Apps, then Manage" in t for t in texts(plane)) and "Remove Homebrew?" not in texts(plane) and svc["posts"][n:] == [], texts(plane))
        svc.update(installed=False)
        wait(2)
        below()
        picture("settings-remove")
        tap("Remove")
        check("without any it asks first, and says what goes and what stays", "Remove Homebrew?" in texts(plane) and any("your list of repositories are deleted" in t and "Other apps stay on the unit." in t for t in texts(plane)) and svc["posts"][n:] == [], texts(plane))
        picture("remove-homebrew")
        tap("Remove")
        wait(2)
        check("then it asks the service, and says that Homebrew closes", svc["posts"][n:] == ["/api/leave"] and "Removing Homebrew" in texts(plane) and any("Homebrew closes by itself" in t for t in texts(plane)), (svc["posts"][n:], texts(plane)))
        picture("removing-homebrew")
        svc.update(until=0)
        wait(2)
        tap("OK")
        svc.update(kind="refresh", phase="x", installed=True)
        wait(1)
        tap_item("settingsIcon")
        below()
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
            tap_info()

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
        mid = QPoint(300, 720)                              # on the list of every tab
        seen = [swipe(mid, (-250, 10)), swipe(mid, (-250, -10)), swipe(mid, (-250, 0)), swipe(mid, (250, 0)), swipe(mid, (250, 0)), swipe(mid, (250, 0))]
        check("swiping left and right goes through the tabs and stops at the ends", seen == ["repos", "repos", "repos", "apps", "apps", "apps"], seen)
        lists = [c for c in plane.findChildren(QQuickItem) if c.isVisible() and c.property("contentY") is not None and c.property("store") is not None]
        at = lists[0].property("contentY")
        seen = [swipe(mid, (60, -250)), swipe(mid, (-120, -200)), swipe(mid, (0, -60), (-300, 0))]
        check("scrolling, also at a slant or going sideways later, scrolls and keeps the tab", seen == ["apps"] * 3 and lists[0].property("contentY") > at + 200, (seen, at, lists[0].property("contentY")))
        at = lists[0].property("contentY")
        wait(3)                                       # until it has stopped gliding
        lists[0].setProperty("contentY", 0)
        seen = [swipe(mid, (-70, -300), steps=3), swipe(mid, (-250, -20), steps=3), swipe(mid, (250, 20), steps=3)]
        check("a fast scroll stays a scroll, and a fast swipe a swipe", seen == ["apps", "repos", "apps"], seen)
        seen = [swipe(mid, (-60, 0)), swipe(mid, (-250, 0), (220, 0))]
        check("a short swipe, or one taken back, changes nothing", seen == ["apps"] * 2, seen)
        svc["many"] = 1
        wait(2)
        p = button("Install")[1]
        seen = swipe(p, (-60, 0)), confirm.isVisible(), swipe(p, (-250, 0)), confirm.isVisible()
        check("a swipe that begins on a button does not press it", seen == ("apps", False, "repos", False), seen)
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
        check("starting an app with the car is not offered", there("Uninstall") and not there("Start with car") and not there("Starts with car"), labels(plane))
        svc["auto"] = "0x1"
        wait(2)
        check("one that was chosen before can be seen", there("Starts with car"), labels(plane))
        picture("autostart")
        tap("Starts with car")
        wait(2)
        check("and the choice taken back", "/api/autostart?id=0" in svc["posts"][before:] and not there("Starts with car"), svc["posts"][before:])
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
        tap("Close")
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
        b = buttons(plane, "Options")
        check("an app that is up to date has a green tick on its picture, and a button to its options", len(b) == 1 and landed(1) and not buttons(plane, "Update"), (len(b), texts(plane)))
        check("they are not out yet", not buttons(plane, "Uninstall") and not buttons(plane, "Versions"), labels(plane))
        svc["kept"] = {"version": "0.9", "versionCode": 1}
        wait(2)
        tap("Options")
        wait(0.6)
        x = {n: buttons(plane, n)[0].mapToScene(QPointF(0, 0)).x() for n in ("Versions", "Uninstall", "Fewer options") if buttons(plane, n)}
        check("the dots bring out Versions and Uninstall, beside each other, without the app's page", len(x) == 3 and x["Versions"] + 76 < x["Uninstall"] + 1 and x["Uninstall"] + 76 < x["Fewer options"] + 1 and named("appPage") is None, x)
        picture("app-options")
        svc["apps"] = None
        svc["icon"] = "/api/icon?id=0x1&v=2"             # a new picture from this test's service
        wait(2)
        check("they stay out when the list is read anew", len(buttons(plane, "Uninstall")) == 1, labels(plane))
        svc["icon"] = ""
        n = len(svc["posts"])
        tap("Versions")
        check("Versions opens its list", not svc["posts"][n:] and [c for c in store.childItems() if c.isVisible() and c.property("versions") is not None or c.isVisible() and "0.9" in " ".join(texts(c))] != [], texts(plane))
        tap("Cancel")
        tap("Fewer options")
        wait(0.6)
        check("the cross puts them away again", not buttons(plane, "Uninstall") and len(buttons(plane, "Options")) == 1, labels(plane))
        svc["kept"] = None

        # ---- the app is open: the unit does not remove it, so its button waits
        def playing():
            return [i for i in all_items(plane) if i.objectName() == "playing" and i.isVisible()]
        before = svc["installed"]
        mine = [{"id": "0x1", "name": "A", "version": "1", "versionCode": 1, "icon": "", "repo": "u", "repoLabel": "a/b", "previous": None}]
        svc["installed"] = mine
        wait(2)
        tap("Options")
        wait(0.6)
        check("nothing plays on the button of an app that is closed", len(buttons(plane, "Uninstall")) == 1 and playing() == [] and not buttons(plane, "Uninstall")[0].property("held"), playing())
        svc["installed"] = [dict(mine[0], inUse=True)]
        wait(2)
        b = buttons(plane, "Uninstall")
        check("an app that is open: its button is grey, with bars that move, without anything being tapped", len(b) == 1 and b[0].property("held") and len(playing()) == 1, (len(b), playing()))
        hs = set()
        for _ in range(8):
            hs.add(tuple(round(c.height(), 1) for c in playing()[0].childItems()))
            wait(0.1)
        check("the bars do move", len(hs) > 3, hs)
        picture("open-options")
        n = len(svc["posts"])
        tap("Uninstall")
        check("a tap says why, asks nothing of the service, and offers no Yes", svc["posts"][n:] == [] and "A is open" in texts(plane) and "Yes" not in labels(plane) and "Uninstall A?" not in texts(plane), texts(plane))
        check("it explains how to close an app that is still running in the background",
              any("in the background" in t and "switch to the radio" in t and "bars disappear" in t for t in texts(plane)), texts(plane))
        picture("open-told")
        tap("OK")
        tap("Fewer options")
        wait(0.6)
        check("no bars while the options are put away", playing() == [], playing())
        tap("Installed")
        wait(1)
        check("the same under Manage", len(playing()) == 1 and buttons(plane, "Uninstall")[0].property("held"), labels(plane))
        picture("open-manage")
        svc["installed"] = mine
        wait(2)
        check("closed again: the button comes back by itself", playing() == [] and not buttons(plane, "Uninstall")[0].property("held"), playing())
        tap("Uninstall")
        check("and asks as ever", "Uninstall A?" in texts(plane), texts(plane))
        tap("Cancel")
        tap("Apps")
        svc["installed"] = before
        wait(2)
        tap("Options")
        wait(0.6)
        check("without another version there is only Uninstall", len(buttons(plane, "Uninstall")) == 1 and not buttons(plane, "Versions"), labels(plane))
        tap("Fewer options")
        wait(0.6)
        was = svc.get("installed")
        svc["apps"] = [{"repo": 0, "id": "0x%x" % i, "size": 1, "versionCode": 1, "state": "installed", "name": n, "version": "1.0", "installedVersion": "", "conflict": "", "supported": True, "madeFor": True, "ihu": "", "icon": "", "versions": [], "author": "", "summary": "", "folder": "f", "url": "u", "sha256": "x"} for i, n in ((0x501, "One"), (0x502, "Two"))]
        svc["installed"] = [{"id": "0x%x" % i, "name": n, "version": "1.0", "versionCode": 1, "icon": "", "repo": "u", "repoLabel": "a/b", "previous": None} for i, n in ((0x501, "One"), (0x502, "Two"))]
        wait(2)
        n = len(svc["posts"])
        tap("Options")
        wait(0.6)
        tap("Options")
        wait(0.6)
        check("two apps can have their options out at once", len(buttons(plane, "Uninstall")) == 2 and len(buttons(plane, "Fewer options")) == 2, labels(plane))
        check("and that alone removes nothing", svc["posts"][n:] == [], svc["posts"][n:])
        both = svc["installed"]
        for tab, name in (("apps", "the list"), ("installed", "Manage")):
            svc["apps"], svc["installed"] = [dict(a, state="installed") for a in svc["apps"]], both
            store.setProperty("tab", tab)
            wait(4)
            svc["apps"], svc["installed"] = [dict(svc["apps"][0], state="available"), svc["apps"][1]], both[1:]
            seen, end = [], time.time() + 4
            while time.time() < end:
                wait(0.03)
                two = [i for i in all_items(plane) if i.property("text") == "Two"]
                seen.append((named("bin") is not None, round(two[0].mapToScene(QPointF(0, 0)).y()) if two else -1))
            ys = [y for _, y in seen]
            steps = [a - b for a, b in zip(ys, ys[1:])]
            check(name + ": what is removed goes into the bin, and that goes too", any(b for b, _ in seen) and not seen[-1][0], seen[::12])
            if tab == "apps":
                check(name + ": it can be installed again, in the same place", len(set(ys)) == 1 and len(buttons(plane, "Install")) == 1, (sorted(set(ys)), labels(plane)))
            else:
                check(name + ": the next one glides into its place, without a jump", ys[0] - ys[-1] == 184 and min(steps) >= 0 and max(steps) < 90 and "One" not in texts(plane), (ys[0], ys[-1], [x for x in steps if x]))
        store.setProperty("tab", "apps")
        wait(0.5)
        svc["apps"], svc["installed"] = None, was
        wait(2)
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
        had, asks = svc["installed"], svc.get("ask-install", True)
        svc.update(state="lost", installed=False)               # its record went with an earlier Homebrew
        svc["ask-install"] = False
        after_removal()
        b = buttons(plane, "Install")
        check("one that is on the unit without a record can be installed, and says why", len(b) == 1 and b[0].property("active") and any("Homebrew has no record of it" in t for t in texts(plane)), texts(plane))
        picture("app-lost")
        n = len(svc["posts"])
        tap("Install")
        t = texts(plane)
        check("it asks before it takes it over, even where nothing else is asked", "Take over A?" in t and any("A 0.9 is on the unit already" in x and "version 1 takes its place and the saved data stays" in x and
              "came with the car" in x for x in t) and not any("install" in p or "queue" in p for p in svc["posts"][n:]), (t, svc["posts"][n:]))
        picture("app-lost-ask")
        tap("Cancel")
        tap("Details of A")
        wait(1)
        check("its page says so too", any("Homebrew has no record of it" in x for x in texts(plane)) and "Yes, but there is no record of it" in texts(plane), texts(plane))
        picture("app-lost-page")
        tap("Close")
        wait(1)
        check("and Cancel leaves it as it is", not any("install" in p or "queue" in p for p in svc["posts"][n:]), svc["posts"][n:])
        tap("Installed")
        wait(1)
        check("Manage shows the old version with Install, without Uninstall or Versions", "Install to manage this app again." in texts(plane)
              and "0.9" in texts(plane) and there("Install") and not there("Uninstall") and not there("Versions"), (texts(plane), labels(plane)))
        picture("manage-lost")
        tap("Install")
        check("Manage asks before taking it over too", "Take over A?" in texts(plane) and not any("install" in p or "queue" in p for p in svc["posts"][n:]), texts(plane))
        tap("Cancel")
        svc.update(state="foreign")
        wait(2)
        check("Manage leaves an unrelated app out", not there("Install") and not there("Uninstall") and any("Nothing installed by the Store" in t for t in texts(plane)), texts(plane))
        svc.update(state="lost")
        wait(2)
        tap("Install")
        tap("Yes")
        check("a yes says so to the service once", [p for p in svc["posts"][n:] if "install" in p or "queue" in p] == ["/api/install?repo=0&id=0x1&replace=1"], svc["posts"][n:])
        svc.update(state="installed", installed=mine)
        wait(2)
        [c for c in store.childItems() if c.property("selfUpdate") is not None][0].setProperty("visible", False)
        check("after taking it over the same row offers Uninstall", len(buttons(plane, "Uninstall")) == 1 and not there("Install") and "Install to manage this app again." not in texts(plane), labels(plane))
        tap("Apps")
        svc.update(installed=had)
        svc["ask-install"] = asks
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

        # ---- a long list stays where it is when one of them is switched off or on
        def repo(i, name, on=True):
            return {"index": i, "on": on, "apps": 1, "loaded": True, "url": "u%d" % i, "label": "a/r%d" % i, "name": name, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}
        svc["repos"] = [repo(i, "Repository %d" % i) for i in range(14)]
        wait(2)
        long_list = [c for c in plane.findChildren(QQuickItem) if c.isVisible() and c.property("contentY") is not None and c.property("store") is not None][0]
        check("fourteen repositories are listed", long_list.property("count") == 14, long_list.property("count"))
        for where, y in (("far down", 700), ("at the end", 99999), ("less than one row down", 60)):
            end = long_list.property("originY") + long_list.property("contentHeight") - long_list.height()
            long_list.setProperty("contentY", min(long_list.property("originY") + y, end))
            wait(0.3)
            at, i = long_list.property("contentY") - long_list.property("originY"), {700: 7, 99999: 12, 60: 1}[y]
            moved = []
            for on in (False, True):
                svc["repos"] = [dict(r, on=on) if r["index"] == i else r for r in svc["repos"]]
                for _ in range(8):
                    wait(0.25)
                    moved.append(round(long_list.property("contentY") - long_list.property("originY") - at))
                check("%s: repository %d is now %s" % (where, i, "on" if on else "off"), (("Switch off " if on else "Switch on ") + "a/r%d" % i) in labels(plane), labels(plane))
            check("%s: the list stays where it is" % where, at > 50 and all(abs(m) < 2 for m in moved), (at, moved))
        long_list.setProperty("contentY", long_list.property("originY"))

        # ---- the banner while the repositories are read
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

        # ---- opening the app: it shows that it reads the repositories
        def reopen(tries, *more):
            plane.setProperty("layoutState", 2)
            store.setProperty("lookedAt", time.time() * 1000 - 61000)
            wait(0.5)
            before = looks()
            plane.setProperty("layoutState", 3)
            store.setProperty("lookTries", tries)
            wait(2.5)
            return looks() == before + 1 and store.property("looking")
        svc.update(phase="downloading", long=5)
        check("opening the app shows that it reads the repositories", reopen(0) and "Refreshing" in texts(plane) and banner.height() > 0, texts(plane))
        picture("opening")
        wait(4.5)
        check("and that goes when it is done", banner.height() == 0 and "Refreshing" not in texts(plane), texts(plane))
        n = len(svc["posts"])
        check("opening the app once more", reopen(0))
        tap("Refresh"); tap("Refresh")
        wait(1)
        refreshes = lambda: [p for p in svc["posts"][n:] if p.startswith("/api/refresh")]
        check("Refresh during that waits for it", refreshes() == ["/api/refresh?auto=1"], refreshes())
        wait(4)
        check("then everything is read, the branches too", refreshes() == ["/api/refresh?auto=1", "/api/refresh"] and store.property("looking") and "Refreshing" in texts(plane), (refreshes(), texts(plane)))
        tap("Refresh")
        wait(6.5)
        check("once: another tap during that adds nothing", len(refreshes()) == 2 and not store.property("looking") and banner.height() == 0, refreshes())
        check("trying again without a connection does not show each time", reopen(2) and "Refreshing" not in texts(plane) and banner.height() == 0, texts(plane))
        svc["until"] = 0
        svc.update(phase="x", long=0.4)
        wait(2)

        # ---- without a connection: a refresh that hangs is not in the way of removing an app
        svc.update(offline=True, kind="refresh", until=time.time() + 60)
        tap("Installed")
        wait(2)
        check("offline: a refresh in the background keeps nothing waiting", store.property("looking") and not store.property("busy"), texts(plane))
        picture("installed")
        dlg = [c for c in store.childItems() if c.property("selfUpdate") is not None][0]
        svc["removal"] = 3
        tap("Uninstall")
        picture("confirm")
        tap("Yes")
        wait(1.5)
        check("offline: an app can be removed while a refresh hangs", "/api/uninstall?id=0x1" in svc["posts"] and "Uninstalling A" in texts(plane) and banner.height() > 0, (svc["posts"], texts(plane)))
        check("without a dialog: the app itself shows it, and the tabs can be used", not dlg.isVisible() and "Uninstalling" in labels(plane) and "Uninstall" not in labels(plane), labels(plane))
        picture("removing")
        tap("Apps")
        check("another tab can be opened meanwhile", store.property("tab") == "apps" and "Uninstalling A" in texts(plane), texts(plane))
        tap("Installed")
        wait(2.7)
        check("then the banner says that it is gone, still without a dialog", {"A removed", "It disappears after the next restart of the unit."} <= set(texts(plane)) and not dlg.isVisible() and "Uninstalling" not in labels(plane), texts(plane))
        picture("removed")
        wait(8.5)
        check("which goes by itself", banner.height() == 0, texts(plane))

        # ---- when it fails, and only then, there is the dialog
        svc.update({"offline": False, "installed": True, "removal": 0.4, "job-error": "Some files could not be removed."})
        wait(2)
        tap("Uninstall")
        tap("Yes")
        wait(2.2)
        check("a removal that fails opens the dialog, with the reason", dlg.isVisible() and dlg.property("title") == "A was not removed" and dlg.property("result") == "Some files could not be removed." and banner.height() == 0,
              (dlg.property("title"), dlg.property("result"), banner.height()))
        picture("not-removed")
        tap("OK")
        check("and the app can be uninstalled again", not dlg.isVisible() and "Uninstall" in labels(plane) and "Uninstalling" not in labels(plane), labels(plane))
        svc["job-error"], svc["refuses"] = "", "Another job is running."
        tap("Uninstall")
        tap("Don't show again")
        tap("Yes")
        wait(1)
        check("so does one that the service refuses", dlg.isVisible() and dlg.property("result") == "Another job is running." and "Uninstalling" not in labels(plane), dlg.property("result"))
        tap("OK")
        del svc["refuses"]
        check("Don't show again counts for uninstalling alone", svc["ask-uninstall"] is False and svc.get("ask-install", True) and svc.get("ask", True))
        wait(1.7)
        n = len(svc["posts"])
        tap("Uninstall")
        wait(2)
        check("after that a tap is enough", "/api/uninstall?id=0x1" in svc["posts"][n:] and "A removed" in texts(plane) and not dlg.isVisible(), (svc["posts"][n:], texts(plane)))
        svc["ask-uninstall"] = True
        store.setProperty("outcome", None)

        # ---- the place on the home screen, as the test car gives it: a banner of the unit covers the top 179 of 576 pixels
        svc.update(offline=False, kind="refresh", until=0, installed=True)
        store.setProperty("notice", "")
        for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
            plane.setProperty(k, v)
        wait(2)
        places = {}
        for b in ("Apps", "Manage installed apps", "Repositories", "Full screen"):
            places[b] = button(b)[1].y()
        i = named("languageIcon")
        places["language"] = i.mapToScene(QPointF(0, 0)).y()
        check("home screen: no i beside the gear, a globe", named("infoIcon") is None and i.mapToScene(QPointF(0, 0)).x() > named("settingsIcon").mapToScene(QPointF(0, 0)).x())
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
        svc["restart"] = True
        wait(2.4)
        sign = named("warningIcon")
        edge = lambda i, x: i.mapToScene(QPointF(x, 0))
        word = button_item("Repositories")
        tabs = edge(word, word.width()).x()
        check("home screen: the warning sign is beside the gear, below the unit's banner, and on no tab", 499 < edge(sign, 0).y() < 600 and tabs <= edge(sign, 0).x() and edge(sign, sign.width()).x() < edge(named("settingsIcon"), 0).x(), (tabs, edge(sign, 0).x()))
        tap_item("warningIcon")
        ys = [i.mapToScene(QPointF(0, i.height())).y() for i in [named("warningPanel").childItems()[-1]]]
        check("home screen: its box fits", "Restart to finish" in texts(named("warningPanel")) and ys[0] < 896, ys)
        picture("small-warnings")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 880))
        wait(0.4)
        svc["restart"] = False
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
        tap_info()
        p = button("Close")[1].y()
        check("home screen: the info page fits", 499 < p < 880 and "About this unit" in texts(plane), p)
        picture("small-info")
        tap("Close")
        tap_item("languageIcon")
        wait(0.5)
        p = button("Cancel")[1].y()
        check("home screen: the globe opens the choice of the language, and it fits", named("languagePage") is not None and 499 < p < 890 and "English" in texts(plane), p)
        picture("small-language")
        tap("Cancel")
        wait(0.5)
        check("home screen: and it goes away again", named("languagePage") is None)
        svc["can"] = "3.1, 3.2"
        wait(2)
        tap_item("settingsIcon")
        ys = [button(b)[1].y() for b in ("Close", "Change", "Update in the background")]
        check("home screen: the settings fit", ys == sorted(ys) and 499 < ys[0] and ys[-1] < 866 and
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
        tap_info()
        tap("Logs")
        picture("small-logs")
        p = button("Save to USB")[1].y()
        check("home screen: the logs can be saved", 499 < p < 880, p)
        diag.setProperty("visible", False)
        store.setProperty("trusted", {})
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


    def fold_checks(short=False):
        def every(item):
            """all there is below an item, as it is on the screen"""
            for c in item.childItems():
                yield c
                yield from every(c)

        def button_of(label):
            return [c for c in every(plane) if c.property("label") == label and c.isVisible()][0]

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
        svc["newest"] = True
        wait(3)
        # ---- the tabs, the search and what is under them make room for the list
        def shown_list():
            return [c for c in every(plane) if c.isVisible() and c.property("contentY") is not None and c.property("store") is not None][0]
        scene = lambda i, y=0: i.mapToScene(QPointF(0, y)).y()
        far = lambda l: l.property("contentY") - l.property("originY")
        def scroll(l, dy, x=300, y=None, frames=None):
            """drags by dy without letting it glide on; answers how far a row was from the finger's way at most"""
            p, row, worst = QPointF(x, y or (850 if dy < 0 else 560)), None, 0
            QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, p.toPoint())
            for n in range(40):
                p += QPointF(0, dy / 40)
                QTest.mouseMove(view, p.toPoint())
                wait(0.012)
                if n == 12:
                    row = [c for c in l.childItems()[0].childItems() if c.isVisible() and c.property("app") is not None and scene(c) > 300]
                    row.sort(key=scene)
                    row = row[-1 if dy < 0 else 0] if row else None        # the one that stays in sight longest
                    start, finger = scene(row) if row else 0, p.y()
                if n > 12 and row is not None and shiboken6.isValid(row):
                    worst = max(worst, abs((scene(row) - start) - (p.y() - finger)))
                if frames is not None and n % 5 == 4:
                    frames.append(view.grabWindow())
            for _ in range(8):                        # held still, so that it does not run on
                wait(0.03)
                QTest.mouseMove(view, p.toPoint() + QPoint(0, _ % 2))
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, p.toPoint())
            wait(0.7)
            return worst
        def strip(name, frames):
            if len(sys.argv) > 1 and frames:
                w, h = frames[0].width(), frames[0].height()
                out = QImage(4 * (w // 2 + 10), 2 * (h // 2 + 10), QImage.Format_RGB32)
                out.fill(QColor("#808890"))
                painter = QPainter(out)
                for n, x in enumerate(frames[:8]):
                    painter.drawImage(n % 4 * (w // 2 + 10), n // 4 * (h // 2 + 10), x.scaled(w // 2, h // 2, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                painter.end()
                out.save(os.path.join(sys.argv[1], name + ".png"))
        wait(2)
        l, bar, search = shown_list(), named("tabs"), named("searchBar")

        def short_lists():
            l = shown_list()
            # ---- short lists, as with a repository or two: nothing goes behind the tabs that does not have to
            def held(dx, dy, y=850):
                """the picture and the places while the finger is still down, then lets go"""
                QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, y))
                for n in range(1, 21):
                    QTest.mouseMove(view, QPoint(300 + dx * n // 20, y + dy * n // 20))
                    wait(0.012)
                seen = {round(scene(c)) for c in every(shown_list()) if c.isVisible() and c.property("text") in ("Discover", "R0", "Your repositories")}, store.property("fold")
                QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(300 + dx, y + dy))
                wait(0.7)
                return seen
            svc["installed"] = False
            svc["repos"] = [{"index": 0, "on": True, "apps": 1, "loaded": True, "url": "u0", "label": "a/r0", "name": "R0", "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}]
            tap("Installed")
            wait(4)
            none = [c for c in every(shown_list()) if (c.property("text") or "").startswith("Nothing installed")][0]
            check("with nothing installed the words for that are under the tabs", scene(none) >= 96 and none.isVisible(), scene(none))
            picture("installed-none")
            tap("Repositories")
            wait(1)
            before = held(0, 0)
            pulled = held(0, -200)
            check("a list that fits stays where it is when it is pulled", len(before[0]) == 3 and pulled == before, (before, pulled))
            held(-70, -260)
            check("and a pull at a slant is no swipe there", store.property("tab") == "repos", store.property("tab"))
            held(250, 10)
            check("but a swipe is one", store.property("tab") == "installed", store.property("tab"))
            # what the filter Installed lists can be searched, updated and left with a swipe
            have = lambda i, n: {"id": "0x%x" % i, "name": n, "version": "1", "versionCode": 1, "icon": "", "repo": "u", "repoLabel": "a/b", "previous": None}
            svc["installed"] = [have(1, "Weather"), have(2, "Radio")]
            svc["apps"] = [{"repo": 0, "id": "0x1", "size": 1, "versionCode": 2, "state": "update", "name": "Weather", "version": "2", "installedVersion": "1", "conflict": "", "supported": True, "madeFor": True,
                            "ihu": "", "icon": "", "versions": [], "author": "a", "summary": "s", "folder": "f", "url": "u", "sha256": "x"}]
            wait(2)
            here = lambda: [t for t in ("Weather", "Radio") if t in texts(plane)]
            check("the filter lists what is installed, and the one with a newer version has Update", here() == ["Weather", "Radio"] and labels(plane).count("Update") == 1 and labels(plane).count("Uninstall") == 2, (here(), labels(plane)))
            picture("installed-filter")
            section = [c for c in every(plane) if c.property("supportedOnly") is not None and c.property("query") is not None][0]
            QMetaObject.invokeMethod(section, "search", Q_ARG("QVariant", "rad"))
            wait(0.4)
            check("the search works on it", here() == ["Radio"], here())
            QMetaObject.invokeMethod(section, "search", Q_ARG("QVariant", "zzz"))
            wait(0.4)
            check("and says when nothing matches", 'Nothing installed matches "zzz".' in texts(plane), texts(plane))
            QMetaObject.invokeMethod(section, "search", Q_ARG("QVariant", ""))
            wait(0.4)
            seen = [swipe(QPoint(600, 800), (-250, 0)), swipe(QPoint(300, 800), (250, 0))]
            check("a swipe goes to the repositories, and back to the filter", seen == ["repos", "installed"], seen)
            n = len(svc["posts"])
            touch("Update")
            wait(1)
            check("Update there updates it", [p for p in svc["posts"][n:] if "0x1" in p] or "Update Weather 2?" in texts(plane), (svc["posts"][n:], texts(plane)))
            for c in [c for c in store.childItems() if c.property("doing") is not None]:
                c.setProperty("visible", False)
            svc["apps"] = None
            touch("Manage installed apps")
            wait(0.5)
            check("the filter goes off again with another tap", store.property("tab") == "apps", store.property("tab"))
            svc["repos"] = True
            svc["installed"] = True
            tap("Apps")
            wait(1)
            # let go anywhere, by finger or by wheel: the bars are open or out of the way, never half
            l, seen = shown_list(), []
            for how in (30, 60, 100, 140, 180, 230, 290, "wheel", "wheel", "wheel"):
                if how == "wheel":
                    at = QPointF(300, 700)
                    QGuiApplication.sendEvent(view, QWheelEvent(at, view.mapToGlobal(at), QPoint(0, 0), QPoint(0, -60), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
                    wait(1.2)
                else:
                    l.setProperty("contentY", l.property("originY"))
                    wait(0.3)
                    scroll(l, -how)
                seen.append((how, round(store.property("fold")), round(scene(search, search.height()))))
            check("the search is never left cut in half", all(f in (0, round(store.property("foldMost"))) for _, f, _ in seen) and {f for _, f, _ in seen} != {0}, seen)
            l.setProperty("contentY", l.property("originY"))
            wait(0.4)
            # a list that is hardly longer than its place can be read to its end
            l = shown_list()
            for many in (4, 5):
                svc["many"] = many
                wait(2)
                scroll(l, -500)
                last = max(scene(c, c.height()) for c in l.childItems()[0].childItems() if c.isVisible() and c.property("app") is not None)
                check("%d apps: the last one can be reached" % many, last <= 1024, (last, far(l), store.property("fold")))
                l.setProperty("contentY", l.property("originY"))
                wait(0.4)
            svc["many"] = 14
            for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499), ("layoutState", 3)):
                plane.setProperty(k, v)
            wait(2.2)
            l = shown_list()
            first = scene(button_of("Full screen"))
            frames = []
            scroll(l, -250, y=790, frames=frames)
            strip("small-fold", frames)
            picture("small-folded")
            check("home screen: search and the bar at the bottom make room", store.property("fold") > 60 and "Full screen" not in labels(plane) and 499 < scene(named("tabs")) < 520, (store.property("fold"), scene(named("tabs"))))
            check("home screen: the list has all below the tabs", scene(l) < 499 + 60 and scene(l, l.height()) == 896, (scene(l), scene(l, l.height())))
            scroll(l, 200, y=650)
            check("home screen: a scroll up brings the bar back", "Full screen" in labels(plane) and abs(scene(button_of("Full screen")) - first) < 1 and far(l) >= 0)
            l.setProperty("contentY", l.property("originY") + l.property("contentHeight") - l.height())
            wait(0.3)
            store.setProperty("fold", 0)
            wait(0.2)
            last = max(scene(c, c.height()) for c in l.childItems()[0].childItems() if c.isVisible() and c.property("app") is not None)
            check("home screen: the last row is never under that bar", last <= scene(button_of("Full screen")), (last, scene(button_of("Full screen"))))
            for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY", "layoutState"):
                plane.setProperty(k, 0)
            wait(1)
            shown_list().setProperty("contentY", shown_list().property("originY"))
            wait(0.4)

        if short:
            return short_lists()
        l.setProperty("contentY", l.property("originY"))
        wait(0.5)
        check("at its top the search is there, under the bar with the sections", store.property("fold") == 0 and scene(bar) == 16 and 96 <= scene(search) < 110 and far(l) == 0, (store.property("fold"), scene(bar), scene(search)))
        top_row = lambda: min(scene(c) for c in l.childItems()[0].childItems() if c.isVisible() and c.property("app") is not None)
        check("and the first row is under the search, not behind it", 0 <= top_row() - scene(search, search.height()) < 2, (top_row(), scene(search, search.height())))
        frames = []
        off = scroll(l, -420, frames=frames)
        strip("fold", frames)
        picture("folded")
        gear = named("settingsIcon")
        word = [c for c in every(bar) if c.property("text") == "Repositories"][0]
        check("scrolled down, the search is gone and the bar with the sections stays", scene(bar) == 16 and scene(search, search.height()) <= 97 and abs(scene(gear, 32) - scene(bar, 32)) < 2, (scene(bar), scene(search), scene(gear, 30)))
        check("no section is under an icon", word.mapToScene(QPointF(word.width(), 0)).x() < gear.mapToScene(QPointF(0, 0)).x() - 20, word.mapToScene(QPointF(word.width(), 0)).x())
        svc["restart"] = True
        wait(2)
        check("nor under the warning sign", word.mapToScene(QPointF(word.width(), 0)).x() < named("warningIcon").mapToScene(QPointF(0, 0)).x() - 10, word.mapToScene(QPointF(word.width(), 0)).x())
        picture("folded-warning")
        svc["restart"] = False
        wait(2)
        check("the rows stay under the finger while the bars move", off < 4, off)
        check("which gives the list more room", l.height() == 1024 - 96, l.height())
        at = far(l)
        off = scroll(l, 330)
        check("a scroll up brings them back, wherever one is", 96 <= scene(search) < 110 and far(l) > 50 and off < 4, (scene(bar), scene(search), far(l), off))
        scroll(l, -420)
        kept = far(l), store.property("fold")
        svc["many"] = 13
        wait(2)
        check("when the list changes, nothing moves", abs(far(l) - kept[0]) < 2 and store.property("fold") == kept[1] > 80, (far(l), store.property("fold"), kept))
        # ---- down to the end, to the next tab and back, and then the smallest touch. The rows have two heights: Qt then only
        # guesses where the list begins, and corrects that on the way
        svc["repos"] = [{"index": i, "on": True, "apps": 9, "loaded": True, "url": "u%d" % i, "label": "a/r%d" % i, "name": "R%d" % i, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""} for i in range(2)]
        svc["apps"] = [{"repo": k, "id": "0x%x" % (i + 0x100), "size": 1, "versionCode": 1, "state": "available", "name": "App %d" % i, "version": "1", "installedVersion": "", "conflict": "", "supported": True, "madeFor": True,
                        "ihu": "", "icon": "", "versions": [], "author": "a", "summary": "s", "folder": "f", "url": "u", "sha256": "x"} for k in range(2) for i in range(14) if k == 0 or i in (0, 1, 2, 5, 11)]
        wait(2)
        l.setProperty("contentY", l.property("originY"))
        wait(0.4)
        for _ in range(9):
            scroll(l, -600)
        rows = lambda: sorted(round(scene(c)) for c in l.childItems()[0].childItems() if c.isVisible() and c.property("app") is not None and -200 < scene(c) < 1024)
        kept = far(l), store.property("fold"), rows()
        swipe(QPoint(600, 720), (-250, 0))
        opened = store.property("tab"), store.property("fold")
        swipe(QPoint(300, 720), (250, 0))
        wait(0.6)
        back = far(l), store.property("fold"), rows()
        check("the next tab opens with everything, and the one before is as it was left", opened == ("repos", 0) and back == kept and kept[1] > 80, (opened, kept, back))
        seen = []
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 720))
        for n in list(range(1, 16)) + [15] * 5:
            QTest.mouseMove(view, QPoint(300, 720 + n))
            wait(0.03)
            seen.append((store.property("fold"), rows()[-1] - back[2][-1]))
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 735))
        jumps = [abs(b[k] - a[k]) for a, b in zip([(back[1], 0)] + seen, seen) for k in (0, 1)]
        check("and a touch that moves one pixel moves it by a pixel", max(jumps) <= 14, seen)
        wait(0.8)
        # the list is read anew while another tab is open; the touch comes after that
        for _ in range(6):
            scroll(l, -600)
        # where the rows are, by name; not how far it was scrolled: that holds Qt's guess of where the list begins
        places = lambda: {t: round(scene(c)) for c in every(l) if c.property("app") is not None and c.isVisible() and 200 < scene(c) < 900 for t in texts(c) if t.startswith("App ")}
        for way in (1, -1):
            kept = places(), store.property("fold")
            swipe(QPoint(600, 720), (-250, 0))
            svc["apps"] = [dict(a, summary="read again %d" % way) for a in svc["apps"]]
            wait(2)
            swipe(QPoint(300, 720), (250, 0))
            wait(0.6)
            check("read anew on the way, the tab is as it was left (%d)" % way, len(kept[0]) > 2 and places() == kept[0] and store.property("fold") == kept[1], (kept, places(), store.property("fold")))
            row = [c for c in every(l) if c.property("app") is not None and c.isVisible() and 300 < scene(c) < 700][0]
            seen = [(store.property("fold"), scene(row))]
            QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 600))
            for n in range(1, 20):
                QTest.mouseMove(view, QPoint(300, 600 + way * n))
                wait(0.03)
                seen.append((store.property("fold"), scene(row)))
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 600 + way * 19))
            wait(0.8)
            jump = max(abs(b[k] - a[k]) for a, b in zip(seen, seen[1:]) for k in (0, 1))
            check("and a pixel of the finger is a pixel on the screen (%d)" % way, jump <= 3, (jump, [(round(a), round(b)) for a, b in seen]))
        # the same with flings, at the sizes of the unit, and the touch in both directions
        def fling(x, y, dx, dy):
            QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
            for n in range(1, 7):
                QTest.mouseMove(view, QPoint(x + dx * n // 6, y + dy * n // 6))
                wait(0.012)
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(x + dx, y + dy))
        for size, place in (("full screen", (8, 56, 748, 856, 56, 4)), ("home screen", (8, 320, 748, 576, 499, 3))):
            for k, v in zip(("safeX", "safeY", "safeWidth", "safeHeight", "touchY", "layoutState"), place):
                plane.setProperty(k, v)
            wait(1)
            low, mid = (850, 600) if place[5] == 4 else (790, 700)
            for pause, way in ((1.2, 1), (1.2, -1), (0.25, 1), (0.25, -1)):
                for _ in range(5):
                    fling(300, low, 0, -230)
                    wait(0.25)
                wait(pause)
                fling(600, mid, -260, 0)
                wait(pause)
                there = store.property("tab"), store.property("fold"), shown_list().property("contentY") - shown_list().property("originY")
                fling(200, mid, 260, 0)
                wait(max(pause, 0.6))
                last = [c for c in every(l) if c.property("app") is not None and c.isVisible() and mid - 150 < scene(c) < 896]
                last = last[0] if last else None
                seen = [(store.property("fold"), scene(last) if last else 0)]
                QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, mid))
                for n in list(range(1, 25)):
                    QTest.mouseMove(view, QPoint(300, mid + way * n))
                    wait(0.02)
                    seen.append((store.property("fold"), scene(last) if last and shiboken6.isValid(last) else seen[-1][1]))
                QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, mid + way * 24))
                for _ in range(12):
                    wait(0.03)
                    seen.append((store.property("fold"), scene(last) if last and shiboken6.isValid(last) else seen[-1][1]))
                jump = max(abs(b[k] - a[k]) for a, b in zip(seen, seen[1:25]) for k in (0, 1))
                name = "%s: flung to the end, away and back after %.2f s, then a touch %s" % (size, pause, "down" if way > 0 else "up")
                check(name, store.property("tab") == "apps" and jump <= 12 and there[:2] == ("repos", 0), (there, jump, [(round(a), round(b)) for a, b in seen]))
                wait(0.4)
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY", "layoutState"):
            plane.setProperty(k, 0)
        wait(0.6)
        svc["apps"], svc["repos"] = None, True
        wait(2)
        l.setProperty("contentY", l.property("originY") + 600)
        wait(0.3)
        tap("Installed")
        wait(0.4)
        check("the filter Installed begins at the top, with the search", store.property("tab") == "installed" and store.property("fold") == 0 and 96 <= scene(named("searchBar")) < 110, store.property("fold"))
        tap("Repositories")
        wait(0.4)
        svc["repos"] = [{"index": i, "on": True, "apps": 1, "loaded": True, "url": "u%d" % i, "label": "a/r%d" % i, "name": "R%d" % i, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""} for i in range(12)]
        wait(2)
        l = shown_list()
        scroll(l, -600)
        picture("folded-repos")
        check("the ways to get repositories scroll away with the list", scene([c for c in every(l) if c.property("label") == "Discover"][0], 72) < 96, far(l))
        l.setProperty("contentY", l.property("originY"))
        wait(0.4)
        check("and are there again at the top", scene([c for c in every(l) if c.property("label") == "Discover"][0]) > 96 and store.property("fold") == 0)
        svc["repos"] = True
        tap("Apps")
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY", "layoutState"):
            plane.setProperty(k, 0)
        svc["repos"], svc["many"] = True, 1
        wait(1)

    def share_checks():
        page = lambda: named("telemetryPage")
        flick = lambda: [c for c in page().childItems()[1].childItems() if c.property("contentY") is not None][0]
        inside = lambda y0, y1, *names: all(y0 < button(n)[1].y() < y1 for n in names)
        check("without telemetry in the build nothing is asked", page() is None and "/api/telemetry/look" not in svc["posts"])
        tap_item("settingsIcon")
        check("and the settings do not name it", "Share car metrics" not in texts(plane) and "What is shared" not in texts(plane))
        tap("Close")
        svc["telemetry"] = {"preview": False, "asked": False, "on": False, "state": "", "before": False, "again": False, "report": ""}
        wait(2)
        seen = " ".join(texts(page())) if page() else ""
        check("the question comes, and says what is never sent", "Help Us Help You" in seen and "Never your VIN" in seen and "test version" not in seen, seen)
        check("nothing is agreed to by that", not any(p.startswith("/api/telemetry?") for p in svc["posts"]))
        check("the service knows at once that it was asked, and reads nothing for it", svc["posts"].count("/api/telemetry/asked") == 1 and "/api/telemetry/look" not in svc["posts"], svc["posts"][-3:])
        picture("share")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(4, 500))
        wait(0.3)
        check("a touch beside it is no answer", page() is not None)
        tap("See what is sent")
        wait(1)
        shown = named("telemetryText").property("text")
        check("it shows the whole report, value for value", json.loads(shown.split("\n\n")[0]) == json.loads(REPORT) and "worked out in the car from the VIN" in shown and "docs/telemetry.md" in shown, shown)
        picture("share-report")
        tap("Back")
        tap("No thanks")
        wait(1)
        check("a no is told to the service", page() is None and svc["posts"][-1] == "/api/telemetry?on=0", svc["posts"][-3:])
        wait(2)
        check("and it does not ask again", page() is None)
        def open_page():                                    # at its end, where these settings are
            tap_item("settingsIcon")
            rows = named("settingsList")
            rows.setProperty("contentY", max(0, rows.property("contentHeight") - rows.height()))
            wait(0.2)
        open_page()
        tap("Share car metrics")
        wait(2)
        check("the settings switch it on, without another question", svc["posts"][-1] == "/api/telemetry?on=1" and svc["telemetry"]["on"] and page() is None, svc["posts"][-3:])
        check("the settings say that it was sent", any("Sent. Not sent again" in t for t in texts(plane)), texts(plane))
        picture("share-settings")
        tap("Show")
        check("the report can be looked at later, without a question", there("Close") and not there("Share") and not there("No thanks") and json.loads(named("telemetryText").property("text").split("\n\n")[0]) == json.loads(REPORT))
        tap("Close")
        open_page()
        tap("Share car metrics")
        wait(0.5)
        check("one tap switches it off", svc["posts"][-1] == "/api/telemetry?on=0", svc["posts"][-3:])
        tap("Close")

        # ---- once more, with another version
        tap_info()
        check("the info page has no button for it while this version has sent it", not there("Share car metrics again"))
        tap("Close")
        svc["telemetry"].update(again=True, on=False)
        wait(2)
        check("another version does not ask by itself", page() is None)
        tap_info()
        check("but the info page has a button", there("Share car metrics again"))
        picture("share-info")
        n = len(svc["posts"])
        tap("Share car metrics again")
        check("which asks first", page() is not None and "Share car metrics again?" in texts(page()) and "/api/telemetry/again" not in svc["posts"])
        picture("share-again")
        tap("Cancel")
        check("Cancel changes nothing", page() is None and not [p for p in svc["posts"][n:] if p != "/api/telemetry/look"], svc["posts"][n:])
        tap_info()
        tap("Share car metrics again")
        tap("Share")
        wait(1)
        check("Share sends it, and says so", svc["posts"][-1] == "/api/telemetry/again" and "The car metrics were shared. Thank you." in texts(plane), (svc["posts"][-2:], store.property("notice")))
        picture("share-thanks")
        for state, said in (("failed", "The next version of Homebrew can try again"), ("waiting", "There is no internet connection")):
            svc["share-state"] = state
            svc["telemetry"].update(again=True, state="sent")
            wait(2)
            tap_info()
            tap("Share car metrics again")
            tap("Share")
            wait(6 if state == "waiting" else 2.5)
            check("it says when that did not work: " + state, said in (store.property("notice") or ""), store.property("notice"))
        svc["telemetry"].update(before=False, on=True, state="failed")
        wait(2)
        open_page()
        check("the settings say it too", any("could not be sent" in t for t in texts(plane)))
        tap("Close")
        store.setProperty("notice", "")
        del svc["share-state"]

        # the place on the home screen
        plane.setProperty("layoutState", 3)
        for k, v in dict(safeX=8, safeY=499, safeWidth=748, safeHeight=397, touchY=499).items():
            plane.setProperty(k, v)
        svc["telemetry"].update(before=True, again=True)
        wait(2)
        tap_info()
        check("home screen: the info page fits with the button", inside(499, 880, "Share car metrics again", "Logs", "Close"))
        picture("small-share-info")
        tap("Close")
        store.setProperty("shareAsked", False)
        svc["telemetry"] = {"preview": True, "asked": False, "on": False, "state": "", "before": False, "again": False, "report": ""}
        wait(2)
        check("home screen: the question fits, with its buttons", page() is not None and inside(499, 880, "See what is sent", "No thanks", "Share"))
        check("home screen: a build that sends nothing says so", any("sends nothing yet" in t for t in texts(page())))
        check("home screen: its text is there to read", flick().height() > 100, flick().height())
        picture("small-share")
        flick().setProperty("contentY", flick().property("contentHeight") - flick().height())
        wait(0.2)
        picture("small-share-end")
        tap("See what is sent")
        check("home screen: the report can be scrolled", flick().property("contentHeight") > flick().height() > 100, (flick().height(), flick().property("contentHeight")))
        picture("small-share-report")
        tap("No thanks")
        for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
            plane.setProperty(k, 0)
        svc["telemetry"] = None
        wait(2)

    def language_checks():
        page = lambda: named("languagePage")

        def change():                                       # the first line of the settings that has a button
            tap_item("settingsIcon")
            rows = named("settingsList")
            rows.setProperty("contentY", 0)
            wait(0.2)
            todo, found = [rows], []
            while todo:
                i = todo.pop()
                if i.property("label") == "Change" and i.isVisible():
                    found.append(i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint())
                todo += i.childItems()
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, min(found, key=lambda p: p.y()))
            wait(0.3)

        def is_in(*words):
            seen = texts(plane)
            return all(w in seen for w in words)
        tap_item("settingsIcon")
        check("without language files the settings do not name them", "Language" not in texts(plane))
        tap("Close")
        svc.update(languages=[{"id": "de", "name": "Deutsch"}, {"id": "ja", "name": "日本語"}, {"id": "pl", "name": "Polski"}, {"id": "ru", "name": "Русский"},
                              {"id": "zh-Hans", "name": "简体中文"}, {"id": "zh-Hant", "name": "繁體中文"}, {"id": "sv", "name": "Svenska"}, {"id": "nl", "name": "Nederlands"},
                              {"id": "fr", "name": "Français"}, {"id": "tr", "name": "Türkçe"}, {"id": "es", "name": "Español"}], language="")
        store.setProperty("spoken", ["xx_XX"])
        wait(2)
        check("automatic: English if there is no file for what the unit speaks", is_in("Apps", "Repositories", "Manage"), texts(plane))
        # A reconnect repeats the first answer, including the screen's choice for an offline update.
        for locales, query in ((["ko_KR"], "?language=en"), ([], ""), (["C"], ""), (["und"], ""),
                               (["ko_KR", "zh_TW"], "?language=zh-Hant")):
            before = len(svc["posts"])
            store.setProperty("spoken", locales)
            store.setProperty("online", False)
            wait(2)
            shown = [p for p in svc["posts"][before:] if p.startswith("/api/shown")]
            check("automatic: what the screen reports for " + str(locales), shown == ["/api/shown" + query], shown)
        for says, words in (("sv_SE", ("Appar", "Källor", "Hantera")), ("nl_NL", ("Apps", "Bronnen", "Beheren")),
                            ("fr_BE", ("Applis", "Dépôts", "Gérer")), ("tr_TR", ("Uygulamalar", "Depolar", "Yönet")), ("es_ES", ("Apps", "Repositorios", "Gestionar"))):
            store.setProperty("spoken", [says])
            wait(2)
            check("automatic: " + says, is_in(*words), texts(plane))
        store.setProperty("spoken", ["ja_JP"])
        wait(2)
        check("automatic: Japanese for ja_JP", is_in("アプリ", "リポジトリ", "管理"), texts(plane))
        store.setProperty("spoken", ["ru_RU"])
        wait(2)
        check("automatic: Russian for ru_RU", is_in("Каталог", "Репозитории", "Управление"), texts(plane))
        said = [QMetaObject.invokeMethod(store, "tr", Qt.DirectConnection, Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", "%d apps" % n)) for n in (1, 2, 5, 11, 12, 21, 22, 111)]
        check("Russian: the form of a word that goes with the number", said == ["1 приложение", "2 приложения", "5 приложений", "11 приложений", "12 приложений", "21 приложение", "22 приложения", "111 приложений"], said)
        picture("russian")
        svc["languages"] = svc["languages"] + [{"id": "lt", "name": "Lietuvi\u0173"}]
        store.setProperty("spoken", ["lt_LT"])
        wait(2)
        check("automatic: Lithuanian for lt_LT", is_in("Programos", "Saugyklos", "Tvarkyti"), texts(plane))
        said = [QMetaObject.invokeMethod(store, "tr", Qt.DirectConnection, Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", "%d apps" % n)) for n in (1, 2, 9, 10, 11, 12, 20, 21, 22, 30, 111, 112, 121)]
        check("Lithuanian: the form of a word that goes with the number", said == ["1 programa", "2 programos", "9 programos", "10 programų", "11 programų", "12 programų", "20 programų", "21 programa",
                                                                                 "22 programos", "30 programų", "111 programų", "112 programų", "121 programa"], said)
        picture("lithuanian")
        tap_item("settingsIcon")
        picture("lithuanian-settings")
        tap("Close")
        globe, gear = named("languageIcon"), named("settingsIcon")
        check("the header has a globe at its right end, beside the gear", globe is not None and 0 < globe.mapToScene(QPointF(0, 0)).x() - gear.mapToScene(QPointF(gear.width(), 0)).x() < 40 and
              abs(globe.mapToScene(QPointF(0, 0)).y() - gear.mapToScene(QPointF(0, 0)).y()) < 2)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, globe.mapToScene(QPointF(globe.width() / 2, globe.height() / 2)).toPoint())
        way = [c for c in named("languagePage").childItems() if c.property("shown") is not None][0]
        seen = [way.property("shown")] + [way.property("shown") for _ in range(30) if wait(0.02) is None]
        check("the choice of the language grows out of it, as the box of the i does out of its button", seen[0] < 0.5 and seen == sorted(seen) and seen[-1] == 1, seen)
        check("with no word to read on the way there", named("languagePage") is not None and "English" in texts(plane), texts(plane))
        picture("language-from-header")
        QMetaObject.invokeMethod(named("languagePage"), "close")
        wait(0.05)
        half = way.property("shown")
        wait(0.5)
        check("and goes back into it", 0 < half < 1 and named("languagePage") is None, half)
        QMetaObject.invokeMethod(way.parentItem(), "open", Q_ARG("QVariant", None))      # as its line in the settings does: there is no round button
        wait(0.05)
        check("without a button it is there at once", named("languagePage") is not None and way.property("shown") == 1 and "English" in texts(plane), way.property("shown"))
        QMetaObject.invokeMethod(named("languagePage"), "close")
        wait(0.05)
        check("and gone at once", named("languagePage") is None)
        svc["languages"] = svc["languages"] + [{"id": "nb", "name": "Norsk"}, {"id": "ro", "name": "Rom\u00e2n\u0103"}, {"id": "sl", "name": "Sloven\u0161\u010dina"}]
        for says in ("no_NO", "nn_NO", "nb_NO"):
            store.setProperty("spoken", [says])
            wait(2)
            check("automatic: Norwegian for " + says, is_in("Apper", "Kilder", "Administrer"), texts(plane))
        for says, numbers, forms in (("ro_RO", (1, 2, 19, 20, 101, 120), ["1 aplica\u021bie", "2 aplica\u021bii", "19 aplica\u021bii", "20 de aplica\u021bii", "101 aplica\u021bii", "120 de aplica\u021bii"]),
                                     ("sl_SI", (1, 2, 3, 5, 11, 102), ["1 aplikacija", "2 aplikaciji", "3 aplikacije", "5 aplikacij", "11 aplikacij", "102 aplikaciji"])):
            store.setProperty("spoken", [says])
            wait(2)
            said = [QMetaObject.invokeMethod(store, "tr", Qt.DirectConnection, Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", "%d apps" % n)) for n in numbers]
            check(says + ": the form of a word that goes with the number", said == forms, said)
        store.setProperty("spoken", ["de_DE"])
        wait(2)
        check("automatic: German for de_DE", is_in("Apps", "Repositorys", "Verwalten"), texts(plane))
        picture("german")
        store.setProperty("spoken", ["pl_PL"])
        wait(2)
        check("automatic: the language that the unit says", is_in("Aplikacje", "Repozytoria", "Zarządzaj"), texts(plane))
        picture("polish")
        for says, words in (("zh_TW", ("\u61c9\u7528\u7a0b\u5f0f", "\u8edf\u9ad4\u5eab")), ("zh-Hant-HK", ("\u61c9\u7528\u7a0b\u5f0f", "\u8edf\u9ad4\u5eab")), ("zh-Hans-CN", ("\u5e94\u7528", "\u8f6f\u4ef6\u6e90"))):
            store.setProperty("spoken", [says])
            wait(2)
            check("automatic: the right one of the two Chinese for " + says, is_in(*words), texts(plane))
            if says == "zh_TW":
                picture("chinese-traditional")
                tap("Search")
                check("the search keyboard is translated too", is_in("清除", "空格", "⌫"), texts(plane))
                tap("Cancel")
                tap_item("settingsIcon")
                picture("chinese-traditional-settings")
                tap("Close")
        store.setProperty("spoken", ["pl_PL"])
        wait(2)
        change()
        check("the languages, with what the unit says", page() is not None and any("pl_PL" in t for t in texts(page())) and "Polski" in texts(page()) and "English" in texts(page()), texts(page()) if page() else "")
        check("the settings say which one automatic is", "Automatycznie: Polski" in texts(plane), texts(plane))
        picture("languages")
        tap("Cancel")
        picture("polish-settings")
        svc["background"] = {"state": "on", "running": True, "step": "Looking for updates", "note": "", "off": "", "last": "", "stick": ""}
        wait(2)
        check("what is done in the background is said in that language too", is_in("W\u0142\u0105czone. Szukanie aktualizacji"), texts(plane))
        del svc["background"]
        tap("Close")
        change()
        tap("\u7b80\u4f53\u4e2d\u6587")
        wait(2)
        check("one that is tapped is told to the service, and is there without a restart", svc["posts"][-1] == "/api/language?id=zh-Hans" and page() is None and any(t.endswith(" / Language") for t in texts(plane)), (svc["posts"][-2:], texts(plane)))
        picture("chinese-settings")
        tap("Close")
        check("and on the other pages", is_in("\u5e94\u7528", "\u8f6f\u4ef6\u6e90", "\u7ba1\u7406"), texts(plane))
        picture("chinese")
        change()
        tap("English")
        wait(2)
        check("English goes over what the unit says", svc["posts"][-1] == "/api/language?id=en", svc["posts"][-2:])
        tap("Close")
        check("and all is English again", is_in("Apps", "Repositories", "Manage"), texts(plane))

        # only English comes with Homebrew: the others are downloaded when they are chosen
        def pack(name, title, english, size, here=False):
            return {"id": name, "code": name, "name": title, "english": english, "size": size, "here": here}
        offer = lambda: named("languageOffer")
        svc.update(languages=[], language="en", posts=[], packs={"can": True, "read": False, "loading": True, "ask": False, "getting": "", "failed": "", "error": "", "listError": "", "list": []})
        store.setProperty("spoken", ["en_GB"])
        wait(2)
        change()
        ring = named("choiceBusy")
        check("while the list of languages is on its way, a ring runs round below English and says so", ring is not None and ring.height() > 40 and "Looking for more languages..." in texts(page()) and
              "English" in texts(page()), texts(page()))
        turn = [c for c in ring.childItems() if c.property("rotation") is not None and c.property("source") is not None][0]
        a = turn.property("rotation"); wait(0.2)
        check("and it does run", turn.property("rotation") != a, a)
        picture("languages-looking")
        svc["packs"] = dict(svc["packs"], read=True, loading=False, list=[pack("de", "Deutsch", "German", 68014)])
        wait(2)
        check("once the list is there the ring is gone, and the languages are in its place", named("choiceBusy") is None and "Deutsch" in texts(page()) and "Looking for more languages..." not in texts(page()), texts(page()))
        rows = lambda: sorted((i.mapToScene(QPointF(0, 0)).y(), n, bool(i.property("suggested"))) for n in ("Automatic", "English", "Deutsch", "Svenska") for i in [button_item(n)] if i is not None)
        svc["packs"] = dict(svc["packs"], list=[pack("de", "Deutsch", "German", 68014), pack("sv", "Svenska", "Swedish", 64000)])
        wait(2)
        check("a unit that speaks English has no language put forward", [r[1:] for r in rows()] == [("Automatic", False), ("English", False), ("Deutsch", False), ("Svenska", False)], rows())
        store.setProperty("spoken", ["sv_SE", "en_GB"])
        wait(0.5)
        check("the unit speaks Swedish and the screen English: Swedish is right below Automatic, with a rim", [r[1:] for r in rows()] == [("Automatic", False), ("Svenska", True), ("English", False), ("Deutsch", False)], rows())
        was = plane.property("light")
        for light in (0, 5, 8):                            # with the colours of two mood lights too
            plane.setProperty("light", light)
            wait(0.4)
            picture("languages-suggested-%d" % light)
        plane.setProperty("light", was)
        store.setProperty("spoken", ["en_GB"])
        wait(0.5)
        svc["packs"] = dict(svc["packs"], read=False, list=[], listError="No connection.")
        wait(2)
        check("a list that cannot be read says why, and no ring runs for ever", named("choiceBusy") is None and "No connection." in texts(page()), texts(page()))
        QMetaObject.invokeMethod(page(), "close")
        wait(0.3)
        tap("Close")
        svc.update(languages=[{"id": "pl", "name": "Polski", "own": False, "rev": "111111"}], language="en", posts=[],
                   packs={"can": True, "read": True, "loading": False, "ask": True, "getting": "", "failed": "", "error": "", "listError": "",
                          "list": [pack("pl", "Polski", "Polish", 67000, True), pack("de", "Deutsch", "German", 68014), pack("sv", "Svenska", "Swedish", 64000), pack("nl", "Nederlands", "Dutch", 66000)]})
        store.setProperty("spoken", ["en_GB"])
        wait(2)
        change()
        seen = texts(page())
        check("the languages that can be downloaded are listed, with their English name and their size", "/api/languages/look" in svc["posts"] and all(t in seen for t in ("Polski", "Deutsch", "German", "66 kB", "Svenska", "Swedish")) and "Polish" not in seen, seen)
        picture("languages-download")
        svc["pack-takes"] = 3
        tap("Deutsch")
        wait(0.8)
        check("one of them that is tapped is downloaded, and the list says so", svc["posts"][-1] == "/api/language?id=de" and page() is not None and "Downloading" in texts(page()), (svc["posts"][-2:], texts(page()) if page() else ""))
        wait(1.4)
        check("and how far it is", page() is not None and "50 %" in texts(page()), texts(page()) if page() else "")
        picture("languages-downloading")
        wait(4)
        check("and it is there once it has come", page() is None and any(t.endswith(" / Language") for t in texts(plane)) and "Deutsch" in texts(plane), texts(plane))
        tap("Close")
        check("on the other pages too", is_in("Apps", "Repositorys", "Verwalten"), texts(plane))
        svc.update({"language": "en"})
        wait(2)
        change()
        tap("Nederlands")
        wait(1)
        tap("Nederlands")
        wait(3.5)
        check("a second tap on one that is on its way calls it off", svc["posts"][-1] == "/api/language/cancel" and page() is not None and svc["language"] == "en" and "64 kB" in texts(page()) and
              not [l for l in svc["languages"] if l["id"] == "nl"], (svc["posts"][-2:], texts(page()) if page() else ""))
        svc.update({"pack-fails": "Cannot reach raw.githubusercontent.com (no connection).", "pack-takes": 0.5})
        tap("Svenska")
        wait(2.5)
        check("one that does not come says why, and the language stays", page() is not None and any("raw.githubusercontent.com" in t for t in texts(page())) and svc["language"] == "en", texts(page()) if page() else "")
        picture("languages-failed")
        tap("Cancel")
        tap("Close")
        del svc["pack-fails"]

        # the unit speaks a language that is not on it: the question comes once, in that language
        def unit_says(name):
            svc.update(language="", posts=[])
            store.setProperty("spoken", [name])
            wait(2)
            store.setProperty("offerLooked", False)
            wait(2)
        unit_says("en_GB")
        check("an English unit is not asked anything", offer() is None)
        unit_says("pl_PL")
        check("nor one whose language is here", offer() is None and is_in("Aplikacje"), texts(plane))
        unit_says("fi_FI")
        check("a unit that speaks Finnish is asked in Finnish", offer() is not None and "Suomi" in texts(offer()), texts(offer()) if offer() else "")
        tap("Ei")
        wait(1)
        check("a no is told to the service", offer() is None and svc["posts"][-1] == "/api/language/no" and not svc["packs"]["ask"], svc["posts"][-2:])
        unit_says("sv_SE")
        check("and after it nobody is asked again", offer() is None)
        svc["packs"] = dict(svc["packs"], ask=True)
        unit_says("sv_SE")
        seen = texts(offer()) if offer() else []
        check("a unit that speaks Swedish is asked in Swedish whether it is to be downloaded", "Svenska" in seen and any(t.startswith("Vi har identifierat ditt spr") for t in seen) and "Installera" in seen and "Nej" in seen, seen)
        picture("language-offer")
        svc["pack-takes"] = 3
        tap("Installera")
        wait(2.4)
        seen = texts(offer()) if offer() else []
        check("after a yes the question stays and says how far the download is", "50 %" in seen and "Installera" not in seen and "Nej" in seen, seen)
        picture("language-offer-downloading")
        wait(4)
        check("a yes downloads it, and it is the language of the screen without a choice", offer() is None and "/api/language/get?id=sv" in svc["posts"] and svc["language"] == "" and is_in("Appar", "Hantera"), (svc["posts"], texts(plane)))
        dutch = dataprovider.languages()["nl"]["words"]
        svc.update({"pack-fails": "Cannot reach raw.githubusercontent.com (no connection).", "pack-takes": 0.5})
        unit_says("nl_NL")
        tap(dutch["Install"])
        wait(2.5)
        seen = texts(offer()) if offer() else []
        check("one that does not come says why in the question, which can be answered again", any("raw.githubusercontent.com" in t for t in seen) and dutch["Install"] in seen, seen)
        picture("language-offer-failed")
        del svc["pack-fails"]
        svc["pack-takes"] = 3
        tap(dutch["Install"])
        wait(1)
        tap(dutch["No"])
        wait(3.5)
        check("a no while it is downloaded calls it off, and is no answer for ever", offer() is None and svc["posts"][-1] == "/api/language/cancel" and svc["packs"]["ask"] and not [l for l in svc["languages"] if l["id"] == "nl"], svc["posts"][-3:])
        svc.update(languages=[], language="en", packs=None)
        wait(2)

    # ---- the words of the other languages, on the pages with little room for them
    def dialog_checks():
        """what a dialog does when something else comes in between"""
        call = lambda name, *more: QMetaObject.invokeMethod(store, name, *[Q_ARG("QVariant", x) for x in more])
        progress = [c for c in store.childItems() if c.property("selfUpdate") is not None][0]
        runs = lambda: progress.isVisible() and progress.property("running")
        keep = {k: svc.get(k) for k in ("apps", "installed", "repos", "newest")}

        # ---- the end of a job is not seen, as the service looks at the repositories again right after it
        svc.update({"kind": "refresh", "until": time.time() + 60, "install-takes": 2.5})
        wait(1)
        call("actShown", "/api/usb/install?look=1&n=0", "Installing A")
        wait(2)
        check("dialogs: one that waits for its job stays, whatever runs until then", runs())
        wait(2)
        check("dialogs: and follows it", runs() and svc["kind"] == "install")
        svc.update(kind="refresh", until=time.time() + 60)
        wait(2.5)
        check("dialogs: a job whose end was missed does not leave it there for ever", progress.isVisible() and not runs() and "was not seen" in progress.property("result") and there("OK"), progress.property("result"))
        check("dialogs: and it does not look like one that went well", {"Installing A: result not seen", "?"} <= set(texts(progress)) and not progress.property("failed"), texts(progress))
        progress.setProperty("visible", False)
        wait(1)
        check("dialogs: and it does not come back", not progress.isVisible())
        del svc["install-takes"]
        svc["until"] = 0
        wait(2)

        # ---- an app's page, when another repository's entry takes the place of the one that was being read
        repo = lambda i, url, label: {"index": i, "on": True, "apps": 1, "loaded": True, "url": url, "label": label, "name": label, "branch": "main", "defaultBranch": "main", "noBranches": False, "branches": ["main"], "error": ""}
        app = lambda i, state: dict(repo=i, size=1, conflict="", icon="", id="0x00000077", name="Paged", author="Ann", version="3.0", versionCode=30, state=state, installedVersion="", supported=True, madeFor=True, ihu="", page=True, summary="In short.", versions=[])
        svc.update(newest=True, repos=[repo(0, "u", "ann/apps"), repo(1, "v", "bob/apps")], apps=[app(0, "available"), app(1, "available")], installed=[],
                   page={"repo": 0, "id": "0x00000077", "rev": 5, "loading": True, "waits": True, "error": "", "page": "", "changes": "", "pictures": []})
        wait(2)
        tap("Apps")
        call("openPage", "0x00000077", "Paged")
        wait(1)
        n = len(svc["posts"])
        svc.update(apps=[app(0, "installed"), app(1, "installed")], installed=[{"id": "0x00000077", "name": "Paged", "version": "3.0", "versionCode": 30, "icon": "", "repo": "v", "repoLabel": "bob/apps", "previous": None}],
                   page=dict(svc["page"], repo=1, rev=6, loading=False, waits=False, page="Written by Bob."))
        wait(3)
        check("dialogs: the page of an app reads that of the repository it now comes from", [p for p in svc["posts"][n:] if "/page/open" in p] == ["/api/page/open?repo=1&id=0x00000077"] and
              "Written by Bob." in texts(named("appPage")) and not named("appPage").property("reading"), (svc["posts"][n:], texts(named("appPage"))))
        tap("Close")
        svc.update(apps=[])                              # and one that is opened before any repository lists it
        wait(2)
        call("openPage", "0x00000077", "Paged")
        wait(1)
        n = len(svc["posts"])
        svc.update(apps=[app(1, "installed")], page=dict(svc["page"], rev=7, page="Written later."))
        wait(3)
        check("dialogs: and that of an app which is listed only after its page was opened", [p for p in svc["posts"][n:] if "/page/open" in p] == ["/api/page/open?repo=1&id=0x00000077"] and
              "Written later." in texts(named("appPage")), (svc["posts"][n:], texts(named("appPage"))))
        tap("Close")
        svc.update(keep)
        wait(2)

        # ---- a beta was chosen, and the user is asked something else when it has been read
        svc.update(long=3, newest=False, channels=["carplay"])
        call("pickChannel", "carplay")
        wait(0.5)
        tap("Installed")
        tap("Uninstall")
        wait(4)
        check("dialogs: a question that is being read is not replaced by another", "Uninstall A?" in texts(plane) and "Install Homebrew 9?" not in texts(plane), texts(plane))
        tap("Cancel")
        wait(2.5)
        check("dialogs: the other one comes after it", "Install Homebrew 9?" in texts(plane), texts(plane))
        if there("Cancel"):
            tap("Cancel")
        del svc["long"]
        svc.update(channel="", channels=[], newest=keep["newest"])
        wait(2)

        # ---- the two questions of the first start
        pack = {"id": "fi", "code": "fi", "name": "Suomi", "english": "Finnish", "size": 60000, "here": False}
        svc.update(languages=[], language="", packs={"can": True, "read": True, "loading": False, "ask": True, "getting": "", "failed": "", "error": "", "listError": "", "list": [pack]})
        svc["telemetry"] = {"preview": False, "asked": False, "on": False, "state": "", "before": False, "again": False, "report": ""}
        store.setProperty("spoken", ["fi_FI"])
        store.setProperty("shareAsked", False)
        store.setProperty("offerLooked", False)
        wait(4)
        check("dialogs: the question about the car metrics waits until that about the language is answered", named("languageOffer") is not None and named("telemetryPage") is None and "/api/telemetry/asked" not in svc["posts"], svc["posts"][-3:])
        [c for c in store.childItems() if c.objectName() == "languageOffer"][0].setProperty("visible", False)
        wait(2)
        check("dialogs: and comes then", named("telemetryPage") is not None)
        tap("No thanks")
        store.setProperty("spoken", ["en_GB"])
        svc.update(language="en", packs=None, telemetry=None)
        wait(2)

        # ---- names are no markup
        name = "Radio <b>x</b>"
        plain = lambda item: [QQmlExpression(view.rootContext(), i, "textFormat + 0").evaluate()[0] for i in all_texts(item) if name in i.property("text")]
        svc.update(plugged=True, folders=[], files=[{"n": 0, "id": "0x00000060", "size": 2000000, "versionCode": 2, "self": False, "supported": True, "state": "available", "file": name + ".vbf", "name": name,
                                                     "version": "2", "problem": "", "conflict": "", "installedVersion": "", "icon": ""}])
        tap("Repositories")
        tap("Install from USB")
        wait(2)
        usb = [c for c in store.childItems() if c.property("filesKey") is not None][0]
        check("dialogs: a name from a stick is shown as it is", len(plain(usb)) >= 2 and not any(plain(usb)), plain(usb))
        usb.setProperty("visible", False)
        store.setProperty("notice", name + " has the same ID")
        wait(0.3)
        check("dialogs: and in the line that says what went wrong", plain(store) and not any(plain(store)), plain(store))
        store.setProperty("notice", "")
        QMetaObject.invokeMethod(progress, "start", Q_ARG("QVariant", "Installing " + name))
        first = plain(progress)
        QMetaObject.invokeMethod(progress, "finish", Q_ARG("QVariant", name + " is installed"), Q_ARG("QVariant", False))
        check("dialogs: and so it is while it is installed, and after that", len(first) == 1 and len(plain(progress)) == 2 and not any(plain(progress)), (first, plain(progress)))
        progress.setProperty("visible", False)
        svc.update(plugged=False, files=[])
        wait(1)

    def no_room(item):
        """the texts in this that are cut off, stick out of it, or touch the text or the button beside them"""
        out, beside = [], []
        for i in item.childItems():
            if not i.isVisible() or not i.opacity():
                continue
            drawn = isinstance(i.property("text"), str) and i.property("contentWidth") is not None
            name = i.property("text") if drawn else i.property("label")
            if drawn and name.isascii() and name and i.property("implicitWidth") >= len(name) * i.property("font").pixelSize():
                continue                                # Qt on a PC now and then has no letters of a size and draws a box for each: that says nothing of the words
            box = QRectF(i.x(), i.y(), *((i.property("contentWidth"), i.property("contentHeight")) if drawn else (i.width(), i.height())))
            if drawn and name and (i.property("truncated") or item.width() > 1 and box.right() > item.width() + 2 or item.height() > 1 and box.bottom() > item.height() + 6):
                out.append(name)
            if name:
                out += ["%s | %s" % (n, name) for b, d, n in beside if (d or drawn) and b.right() + 6 > box.x() and box.right() + 6 > b.x() and b.intersected(box.adjusted(-6, 0, 6, 0)).height() > 6]
                beside.append((box, drawn, name))
            out += no_room(i)
        return out

    def room_checks():
        ids = sorted(dataprovider.files()) + ["en"]
        found = {i: {} for i in ids}                    # the texts, with the pages they were seen on

        def app(n, state, **more):
            return dict({"repo": 0, "id": "0x%08X" % n, "size": 5000000, "versionCode": 3, "state": state, "name": "App %d" % n, "version": "3.0", "summary": "What it does", "author": "Ann", "installedVersion": "2.0", "conflict": "",
                         "supported": True, "madeFor": True, "ihu": "3.2", "icon": "", "versions": [{"version": "1.0", "versionCode": 1, "size": 1, "supported": False}]}, **more)

        def have(n):
            return {"id": "0x%08X" % n, "name": "App %d" % n, "version": "2.0", "versionCode": 2, "icon": "", "repo": "u", "repoLabel": "a/b", "previous": {"versionCode": 2, "version": "1.9"}}

        def usb_file(n, state):
            return {"n": n, "id": "0x%08X" % (0x60 + n), "size": 2000000, "versionCode": 2, "self": False, "supported": True, "state": state, "file": "%d.vbf" % n, "name": "App %d" % n, "version": "2.0", "problem": "", "conflict": "Radio",
                    "installedVersion": "1.0", "icon": ""}

        def look(page):
            """what is open now, in each language: in full, and in its place on the home screen"""
            for place in ("", "small-"):
                for k, v in (("safeX", 8), ("safeY", 320), ("safeWidth", 748), ("safeHeight", 576), ("touchY", 499)):
                    plane.setProperty(k, v if place else 0)
                for i in ids:                           # English comes last, and stays for the way to the next page
                    svc["language"] = i
                    QMetaObject.invokeMethod(store, "speak", Q_ARG("QVariant", i), Q_ARG("QVariant", ""))
                    wait(0.3)
                    bad = no_room(plane)
                    for t in dict.fromkeys(bad):
                        found[i].setdefault(t, []).append(place + page)
                    if bad:
                        os.makedirs(sys.argv[1], exist_ok=True)
                        picture("room-%s-%s%s" % (i, place, page))
            for k in ("safeX", "safeY", "safeWidth", "safeHeight", "touchY"):
                plane.setProperty(k, 0)
            wait(0.3)

        store.setProperty("spoken", ["pl_PL"])
        svc.update(languages=[{"id": i, "name": i} for i in ids[:-1]], details=True, auto="0x1", restart=True, plugged=True, installed=[have(1), have(2), have(3)],
                   apps=[app(1, "update"), app(2, "update"), app(3, "update", madeFor=False), app(4, "available")],
                   files=[usb_file(n, state) for n, state in enumerate(("conflict", "update", "older", "installed", "foreign", "lost"))],
                   telemetry={"preview": False, "asked": True, "on": False, "state": "", "before": True, "again": True, "report": ""})
        svc["finds"] = {"looking": False, "checked": 2, "total": 2, "skipped": 0, "error": "", "found": [{"full": n + "/apps", "name": n, "apps": 2, "names": "A, B", "added": n == "bob"} for n in ("ann", "bob")]}
        wait(2.5)
        look("apps")
        listed, svc["apps"] = svc["apps"], [app(5, "lost")]
        wait(2.5)
        look("apps")
        tap("Install")
        look("take over")
        tap("Cancel")
        tap("Details of App 5")
        wait(0.6)
        look("lost")
        tap("Close")
        svc["apps"] = listed
        wait(2.5)
        tap("Details of App 1")
        wait(0.6)
        look("app")
        tap("Close")
        tap_item("warningIcon")
        look("warnings")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 900))
        wait(0.4)
        tap("Installed")
        look("installed")
        tap("Versions")
        look("versions")
        tap("Cancel")
        tap("Repositories")
        look("repositories")
        tap("Discover")
        wait(1.5)
        tap("All")
        look("discover")
        tap("Close")
        tap("Install from USB")
        wait(1)
        look("usb")
        tap("Go back")
        look("question")
        tap("Cancel")
        tap("Close")
        tap_info()
        look("info")
        tap("Share car metrics again")
        look("share")
        tap("Cancel")
        tap_info()
        tap("Logs")
        look("logs")
        tap("Close")
        tap_item("settingsIcon")
        look("settings")
        for b, page in (("Change", "language"), ("30 days", "days"), ("Update in the background", "background")):
            reach(b)
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, all_of(b)[0])
            wait(0.3)
            look(page)
            tap("Cancel")
        tap("Close")
        svc.update({"kind": "update", "phase": "downloading", "job-app": "App 1", "job-done": 3000000, "job-total": 4000000, "until": time.time() + 60})
        wait(2)
        look("job")
        for i in ids[:-1]:                              # for who translates: shorter words are found by them, not by a test that fails
            print("      %s: %s" % (i, "all has room" if not found[i] else "no room for"))
            for t, pages in found[i].items():
                print("        %s  (%s)" % (t, ", ".join(pages)))
        check("English has room on each page", not found["en"], found["en"])

    checks = dict(zip(PARTS, (usb_checks, retry_checks, discover_checks, info_checks, version_checks, list_checks, app_checks, queue_checks, share_checks, page_checks, fold_checks, lambda: fold_checks(True), tile_checks, language_checks, room_checks, dialog_checks)))
    for i, name in enumerate([part] if part else ("info", "usb", "discover", "apps", "versions", "lists", "queue", "share", "page", "fold", "short", "tiles", "language", "dialogs", "retry")):
        if i:
            store.setProperty("trusted", {})         # and is asked at the first app of a repository again
            svc["posts"].clear()                     # each part counts what it asked for itself
        checks[name]()
    check("the QML gives no warnings", not warnings, warnings)
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
