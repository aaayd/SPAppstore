#!/usr/bin/env python3
"""SPAppstore - see and use the Store on a PC.

Opens the Store's real screen (qml/main.qml) in a window and runs the real
service (the PC build) behind it, against a folder that stands in for the
unit's drives. Everything works as on the unit: add repositories, install,
update and remove apps, update the Store. Apps are only unpacked, not run:
they are programs for the head unit.

    python build.py host           once, and after changing the service
    python tools/preview.py        [--demo] [--fresh] [--slow] [--widget] [--screenshot FILE]

  --demo             GitHub and its search are played by this PC, with made-up repositories: to try Discover with more
                     of them than there are, and with some that must not show up. Always starts empty; needs openssl

  --fresh            start with an empty stand-in unit (forget repositories and installed apps)
  --widget           the size of the app's place on the unit's home screen (748 x 397)
  --slow             take a few seconds over every download and step, as a slow connection would,
                     so the progress dialog can be watched
  --screenshot FILE  save a picture of the window after a few seconds and leave

Needs PySide6 (pip install PySide6). The stand-in unit is build/preview/unit;
the Store's log is in HDD3/Qt/0x000000C1/data/store.log there."""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
ROOT = os.path.join(APP, "build", "preview", "unit")
STORE = os.path.join(ROOT, "HDD3", "Qt", "0x000000C1", "app")
SVC = os.path.join(APP, "build", "host", "storesvc.exe")
EXE = "SPAppstoreService.exe"
API = "http://127.0.0.1:47110/api/state"          # the port the screen talks to (ST_PORT)


def stop_service():
    subprocess.call(["taskkill", "/F", "/IM", EXE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def answers():
    try:
        with urllib.request.urlopen(API, timeout=1) as r:
            return r.status == 200
    except OSError:
        return False


def demo():
    """a stand-in for GitHub with made-up repositories, on this PC only; what the service has to be started with"""
    global ROOT, STORE
    ROOT = os.path.join(APP, "build", "preview", "demo")
    STORE = os.path.join(ROOT, "HDD3", "Qt", "0x000000C1", "app")
    sys.path.insert(0, os.path.join(APP, "tests"))
    import harness
    import part_branches
    import part_discover
    work = os.path.join(APP, "build", "preview", "demo-web")
    shutil.rmtree(work, ignore_errors=True)
    certs, web, pkg = (os.path.join(work, x) for x in ("certs", "web", "pkg"))
    harness.make_certs(certs)
    # name, title, its apps (a name, or name, number and version, for one ID in two repositories), "discoverable" (None: the line is not there), other branches
    repos = (("demo/starter", "Already in your list", ["Hello Sensus", ("Trip computer", 0x301, 1), ("Compass", 0x302, 1)], True, ["beta", "dev"]),
             ("demo/second", "Also in your list", [("Trip computer", 0x301, 3), ("Speedometer", 0x302, 1), "Parking timer"], True, []),
             ("anna-k/sensus-weather", "Weather for Sensus", ["Weather", "Rain radar"], True, ["dev"]),
             ("benno/ihu-games", "Games", ["Snake", "Chess", "Four in a row", "Solitaire", "Pinball"], True, []),
             ("no-line/old-repository", "Made before there was a discoverable line", ["Clock"], None, []),
             ("somebody-with-a-long-name/a-repository-with-a-long-name-too", "A repository whose maker had a lot to say about what is in it", ["An app with a rather long name", "Another app with a long name"], True, []),
             ("tools-for-all/diagnostics", "Diagnostics", ["Trouble codes"], True, []),
             ("michel/cafe", "Café finder", ["Charging stops"], True, []),
             ("nordic-drivers/winter", "Winter driving", ["Weather warnings", "Road state"], True, []),
             ("hidden/private-apps", "THIS MUST NOT SHOW UP", ["Secret"], False, []))
    n = 0x200
    plain = {f: b"no picture" for f in ("icon.png", "tile_icon.png", "app_pane.png")}         # they get their letters
    for full, title, apps, shown, branches in repos:
        d = os.path.join(web, *full.split("/"), "main")
        os.makedirs(d)
        subprocess.check_call(harness.REPO_TOOL + ["init", d, "--name", title], **harness.QUIET)
        for name in apps:
            n += 1
            name, number, version = (name, n, 1) if isinstance(name, str) else name
            subprocess.check_call(harness.REPO_TOOL + ["add", d, harness.make_pkg(os.path.join(pkg, full.replace("/", "-")), number, name, 100 * version, plain), "--version", "%d.0.0" % version, "--summary", "" if name == "Parking timer" else "%s for your car. Made up, to try the Store with." % name,
                                                       "--author", full.split("/")[0]], **harness.QUIET)
        path = os.path.join(d, "spappstore.json")
        index = json.load(open(path, encoding="utf-8"))
        del index["discoverable"]
        if shown is not None:
            index["discoverable"] = shown
        json.dump(index, open(path, "w", encoding="utf-8"))
        for b in ["HEAD"] + branches:
            shutil.copytree(d, os.path.join(os.path.dirname(d), b))
        os.makedirs(os.path.join(web, full + ".git", "info"))
        with open(os.path.join(web, full + ".git", "info", "refs"), "wb") as f:
            f.write(part_branches.refs("main", ["main"] + branches))
    part_discover.answer(web, [r[0] for r in repos] + ["gone/was-deleted"])
    port = 47150                                    # not one of the self-test's: that may run at the same time
    harness.serve_repo(web, port, certs)
    return ["--web", str(port)], os.path.join(certs, "good-ca.pem")


def demo_installed():
    """three apps are on the demo unit already, older than those that are listed: something to update"""
    import harness
    records = []
    for number, name, repo, code, version in ((0x201, "Hello Sensus", "demo/starter", 50, "0.5.0"), (0x301, "Trip computer", "demo/second", 100, "1.0.0"), (0x206, "Parking timer", "demo/second", 50, "0.5.0")):
        folder = os.path.join(ROOT, "HDD3", "Qt", "0x%08X" % number)
        os.makedirs(os.path.join(folder, "data"))
        harness.make_pkg(os.path.join(folder, "app"), number, name, code, {f: b"no picture" for f in ("icon.png", "tile_icon.png", "app_pane.png")})
        records.append({"id": "0x%08X" % number, "versionCode": code, "name": name, "version": version, "repo": "https://raw.githubusercontent.com/%s/main/spappstore.json" % repo})
    data = os.path.join(STORE, "..", "data")
    os.makedirs(data, exist_ok=True)
    json.dump(records, open(os.path.join(data, "installed.json"), "w"))


def prepare(fresh, authority=None):
    if not os.path.isfile(SVC):
        sys.exit("build the PC service first: python build.py host")
    if fresh:
        shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(STORE, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "SD"), exist_ok=True)
    sys.path.insert(0, APP)
    import build
    shutil.copy(authority or build.cacert(), os.path.join(STORE, "cacert.pem"))
    for name in ("default-repos.txt", "update-repo.txt"):
        shutil.copy(os.path.join(APP, name), STORE)
    if authority:                                   # the demo: a list of its own, and no updates
        with open(os.path.join(STORE, "default-repos.txt"), "w") as f:
            f.write("demo/starter\ndemo/second\n")
        os.remove(os.path.join(STORE, "update-repo.txt"))
    # under the name it has on the unit, so that an update of the Store can start it again
    shutil.copy(SVC, os.path.join(STORE, EXE))


def main():
    args = sys.argv[1:]
    shot = args[args.index("--screenshot") + 1] if "--screenshot" in args else None
    if shot:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    try:
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQuick import QQuickView
    except ImportError:
        sys.exit("the preview needs PySide6: pip install PySide6")

    os.environ.setdefault("QML_XHR_ALLOW_FILE_READ", "1")   # Qt 6 asks for this before the Logs screen may read files
    stop_service()                                  # one service at a time, and ours must own the port
    time.sleep(0.3)
    if answers():
        sys.exit("something else already answers on 127.0.0.1:47110 (a storesvc.exe from a test?): close it first")
    options, authority = [], None
    if "--demo" in args:
        print("making the demo repositories...")
        options, authority = demo()
    prepare("--fresh" in args or bool(authority), authority)
    if authority:
        demo_installed()
    subprocess.Popen([os.path.join(STORE, EXE), "--root", ROOT] + options + (["--slow"] if "--slow" in args else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    app = QGuiApplication(sys.argv[:1])
    view = QQuickView()
    view.setTitle("SPAppstore - preview on a PC (the unit's centre display is 768 x 1024)")
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(os.path.join(APP, "qml", "main.qml")))
    if view.errors():
        stop_service()
        sys.exit("\n".join(e.toString() for e in view.errors()))
    screen = app.primaryScreen().availableGeometry()
    height = min(1024, screen.height() - 60)        # keep the unit's 3:4 shape on a smaller monitor
    view.resize(height * 768 // 1024, height)
    if "--widget" in args:
        view.resize(748, 397)
    view.show()
    print("SPAppstore preview is open. Stand-in unit: %s" % ROOT)
    if shot:
        QTimer.singleShot(6000, lambda: (view.grabWindow().save(shot), app.quit()))
    try:
        app.exec()
    finally:
        stop_service()                              # by name: after an update of the Store it is another process


if __name__ == "__main__":
    main()
