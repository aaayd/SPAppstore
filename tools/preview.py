#!/usr/bin/env python3
"""SPAppstore - see and use the Store on a PC.

Opens the Store's real screen (qml/main.qml) in a window and runs the real
service (the PC build) behind it, against a folder that stands in for the
unit's drives. Everything works as on the unit: add repositories, install,
update and remove apps, update the Store. Apps are only unpacked, not run:
they are programs for the head unit.

    python build.py host           once, and after changing the service
    python tools/preview.py        [--fresh] [--slow] [--widget] [--screenshot FILE]

  --fresh            start with an empty stand-in unit (forget repositories and installed apps)
  --widget           the size of the app's place on the unit's home screen (748 x 397)
  --slow             take a few seconds over every download and step, as a slow connection would,
                     so the progress dialog can be watched
  --screenshot FILE  save a picture of the window after a few seconds and leave

Needs PySide6 (pip install PySide6). The stand-in unit is build/preview/unit;
the Store's log is in HDD3/Qt/0x000000C1/data/store.log there."""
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


def prepare(fresh):
    if not os.path.isfile(SVC):
        sys.exit("build the PC service first: python build.py host")
    if fresh:
        shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(STORE, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "SD"), exist_ok=True)
    sys.path.insert(0, APP)
    import build
    shutil.copy(build.cacert(), os.path.join(STORE, "cacert.pem"))
    for name in ("default-repos.txt", "update-repo.txt"):
        shutil.copy(os.path.join(APP, name), STORE)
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
    prepare("--fresh" in args)
    subprocess.Popen([os.path.join(STORE, EXE), "--root", ROOT] + (["--slow"] if "--slow" in args else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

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
