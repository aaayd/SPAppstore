#!/usr/bin/env python3
"""SPAppstore - see and use the Store on a PC.

Opens the Store's real screen (qml/main.qml) in a window and runs the real
service (the PC build) behind it, against a folder that stands in for the
unit's drives. Everything works as on the unit: add repositories, install,
update and remove apps, update the Store. Apps are only unpacked, not run:
they are programs for the head unit.

    python build.py host           once, and after changing the service
    python tools/preview.py        [--demo] [--fresh] [--ihu 3.0] [--slow] [--widget] [--mood 5] [--screenshot FILE]
                                   [--repo FOLDER] [--open "App name" [--had 1.0.0]] [--speaks pl_PL] [--unit NAME]

  --unit NAME        another stand-in unit than the usual one, build/preview/NAME: to try something from the start without
                     losing what the usual one has
  --real-languages   download the languages from the repository on GitHub, as a car does. Without it this PC plays that
                     repository, with the files of its checkout here (tools/dataprovider.py): a changed translation is there
                     at once, nothing has to be published, and each download takes a few seconds so that it can be watched
  --speaks pl_PL     the unit says that this is its language. With "Automatic" Homebrew then asks, in that language, whether it
                     is to be downloaded

  --demo             GitHub and its search are played by this PC, with made-up repositories: to try Discover with more
                     of them than there are, and with some that must not show up. Always starts empty; needs openssl

  --repo FOLDER      with a repository that is a folder on this PC, and nothing else: to see your own before it is published.
                     Always starts empty; needs openssl. --open: with the page of this app, or this ID.
                     --had: after this older version of it was installed, so that the page offers the update
  --fresh            start with an empty stand-in unit (forget repositories and installed apps)
  --ihu 3.0|3.2      the unit it stands in for (without it a 3.2): apps for others are not supported there
  --widget           the size of the app's place on the unit's home screen (748 x 397)
  --mood 2 to 8      the colour of the car's mood light: 2 Frosty White, 3 Toscana White, 4 Ember Gold, 5 Sunset,
                     6 Rainforest, 7 Glacier Blue, 8 Grape Yard. The screen takes its colours from it
  --slow             take a few seconds over every download and step, as a slow connection would,
                     so the progress dialog can be watched
  --screenshot FILE  save a picture of the window after a few seconds and leave

Opening the preview counts as starting the car. So to try "Update in the background": switch it on, wait for part 1 of the
test, close the window, open it again for part 2, and a third time for the updates. The minutes it waits in a car are seconds here.

Needs PySide6 (pip install PySide6). The stand-in unit is build/preview/unit;
the Store's log is in HDD3/Qt/0x000000C1/data/store.log there."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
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
        if full == "demo/starter":
            app_page(os.path.join(work, "project"), d, "Hello Sensus")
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
    provider(web)
    harness.serve_repo(web, port, certs)
    return ["--web", str(port)], os.path.join(certs, "good-ca.pem")


def provider(web):
    """the data provider, played by this PC too: the languages as they are in its folder here (tools/dataprovider.py)"""
    import dataprovider
    with open(os.path.join(APP, "data-provider.txt"), encoding="utf-8") as f:
        name = [l.strip() for l in f if l.strip() and not l.startswith("#")][0].split("@")[0]
    shutil.copytree(os.path.join(dataprovider.folder(), "languages"), os.path.join(web, *name.split("/"), "HEAD", "languages"))


PAGE = """# Hello Sensus

A first app, and a page with **everything** that a page can have: *slanted*, `code`, ~~gone~~ and [a link](https://example.com).

![One](shots/one.png)
![Two](shots/two.png)
![Three](shots/three.png)

## What it does

- Says hello
  - in *another* line, too
- [x] Is ready
1. First this
2. Then that

> [!WARNING]
> Look at the road, not at this page.

![Alone](shots/two.png)

| Unit | Works |
|---|---|
| 3.0 | yes |
| 3.2 | **yes** |

```
hello = 1
```

![A picture of another server](https://example.com/x.png)

---
The end.
"""


def app_page(project, repo, name):
    """gives an app of the demo a page, with pictures"""
    import harness
    import part_pages
    os.makedirs(os.path.join(project, "shots"))
    for file, w, h, colour in (("one", 480, 550, 90), ("two", 640, 360, 150), ("three", 480, 550, 200)):
        with open(os.path.join(project, "shots", file + ".png"), "wb") as f:
            f.write(part_pages.png(w, h, colour))
    for file, text in (("README.md", PAGE), ("CHANGELOG.md", "# Changelog\n\n## 1.0.0\n- **Says** hello\n\n## 0.5.0\n- The first one\n\n## 0.4.0\n- A try\n")):
        with open(os.path.join(project, file), "w", encoding="utf-8") as f:
            f.write(text)
    subprocess.check_call(harness.REPO_TOOL + ["page", repo, name, "--page", os.path.join(project, "README.md"), "--changes", os.path.join(project, "CHANGELOG.md")], **harness.QUIET)


def languages_here():
    """this PC as the data provider, at an address of its own: the other repositories stay those of GitHub. Each language takes
    a moment to come, in pieces, as over a car's connection"""
    import ssl
    import threading
    import http.server
    sys.path.insert(0, os.path.join(APP, "tests"))
    import dataprovider
    import harness
    folder = dataprovider.folder()
    certs = os.path.join(APP, "build", "preview", "languages-certs")
    if not os.path.isfile(os.path.join(certs, "good-srv.pem")) or time.time() - os.path.getmtime(os.path.join(certs, "good-srv.pem")) > 2 * 86400:      # they last three days
        shutil.rmtree(certs, ignore_errors=True)
        harness.make_certs(certs)

    class Provider(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.translate_path(self.path)
            if not os.path.isfile(path):
                self.send_error(404)
                return
            with open(path, "rb") as f:
                data = f.read()
            if path.endswith("index.json"):         # the list as the files are now, also before tools/check.py was run
                sys.path.insert(0, os.path.join(folder, "tools"))
                import check
                index, bad = check.read()
                for b in bad:
                    print("the data provider: " + b)
                data = check.text_of(index).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            slow = 0 if path.endswith("index.json") else 3.0 / max(1, len(data) // 4096)
            for i in range(0, len(data), 4096):
                self.wfile.write(data[i:i + 4096])
                time.sleep(slow)
            self.close_connection = True

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 47152), lambda *a, **k: Provider(*a, directory=folder, **k))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(os.path.join(certs, "good-srv.pem"), os.path.join(certs, "good-srv.key"))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.handle_error = lambda *a: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with open(os.path.join(STORE, "data-provider.txt"), "w") as f:
        f.write("# the preview: this PC plays the data provider\nhttps://localhost:47152\n")
    with open(os.path.join(STORE, "cacert.pem"), "ab") as f, open(os.path.join(certs, "good-ca.pem"), "rb") as own_ca:
        f.write(b"\n" + own_ca.read())
    print("languages: from %s, played by this PC" % folder)


def own(folder):
    """a repository in a folder of this PC as the only one there is, at an address of GitHub's"""
    global ROOT, STORE
    ROOT = os.path.join(APP, "build", "preview", "own")
    STORE = os.path.join(ROOT, "HDD3", "Qt", "0x000000C1", "app")
    if not os.path.isfile(os.path.join(folder, "spappstore.json")):
        sys.exit("%s has no spappstore.json" % folder)
    sys.path.insert(0, os.path.join(APP, "tests"))
    import harness
    work = os.path.join(APP, "build", "preview", "own-web")
    shutil.rmtree(work, ignore_errors=True)
    certs = os.path.join(work, "certs")
    harness.make_certs(certs)
    shutil.copytree(folder, os.path.join(work, "web", "your", "repository", "main"), ignore=shutil.ignore_patterns(".git", "sources", "upload"))
    provider(os.path.join(work, "web"))
    harness.serve_repo(os.path.join(work, "web"), 47151, certs)
    return ["--web", "47151"], os.path.join(certs, "good-ca.pem")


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


def prepare(fresh, authority=None, repos="demo/starter\ndemo/second\n"):
    if not os.path.isfile(SVC):
        sys.exit("build the PC service first: python build.py host")
    if fresh:
        shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(STORE, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "SD"), exist_ok=True)
    sys.path.insert(0, APP)
    import build
    shutil.copy(authority or build.cacert(), os.path.join(STORE, "cacert.pem"))
    for name in ("default-repos.txt", "update-repo.txt", "data-provider.txt"):
        shutil.copy(os.path.join(APP, name), STORE)
    if authority:                                   # the demo: a list of its own, and no updates
        with open(os.path.join(STORE, "default-repos.txt"), "w") as f:
            f.write(repos)
        os.remove(os.path.join(STORE, "update-repo.txt"))
    manifest = os.path.join(STORE, "ManifestFile.ini")
    if not os.path.isfile(manifest):                # updates in the background have the unit start the service through it
        sys.path.insert(0, os.path.join(APP, "tests"))
        import harness
        conf = os.path.join(ROOT, "app.conf")
        with open(conf, "w") as f:
            f.write("PackageID = 0x000000C1\nPartNumber = 99535041AA\nApplicationName = SPAppstore\nViewProcess = SPAppstore.exe\nVersion = %d\n" % harness.store_version())
        subprocess.check_call([sys.executable, os.path.join(harness.SDK, "tools", "ihu-manifest.py"), conf, manifest], stdout=subprocess.DEVNULL)
        os.remove(conf)
    # under the name it has on the unit, so that an update of the Store can start it again
    shutil.copy(SVC, os.path.join(STORE, EXE))


def be_unit(ihu):
    """the display driver and the board tell the service what unit this is"""
    drivers = {"3.0": "DDI_SGX.dll", "3.2": "DDI_RGX.dll"}
    if ihu not in drivers:
        sys.exit("--ihu takes 3.0 or 3.2")
    windows = os.path.join(ROOT, "Windows")
    os.makedirs(windows, exist_ok=True)
    for name in drivers.values():
        if os.path.exists(os.path.join(windows, name)):
            os.remove(os.path.join(windows, name))
    open(os.path.join(windows, drivers[ihu]), "w").close()
    with open(os.path.join(ROOT, "board"), "w") as f:
        f.write("5 0x00010000")                     # that of a 3.2; with the other driver nobody asks for it


def main():
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        sys.exit(__doc__)
    shot = args[args.index("--screenshot") + 1] if "--screenshot" in args else None
    if "--unit" in args:
        global ROOT, STORE
        name = args[args.index("--unit") + 1]
        if not name.isalnum() or name in ("demo", "own"):
            sys.exit("--unit takes a name of letters and digits")
        ROOT = os.path.join(APP, "build", "preview", name)
        STORE = os.path.join(ROOT, "HDD3", "Qt", "0x000000C1", "app")
    if shot:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    try:
        from PySide6.QtCore import Q_ARG, QMetaObject, QTimer, QUrl
        from PySide6.QtGui import QFont, QGuiApplication
        from PySide6.QtQuick import QQuickView
    except ImportError:
        sys.exit("the preview needs PySide6: pip install PySide6")

    os.environ.setdefault("QML_XHR_ALLOW_FILE_READ", "1")   # Qt 6 asks for this before the Logs screen may read files
    for port in (47150, 47151, 47152):              # the made-up web servers of --demo and --repo, and of the languages
        with socket.socket() as there:
            there.settimeout(0.5)
            if there.connect_ex(("127.0.0.1", port)) == 0:
                sys.exit("The preview is open already: close its window first.")
    stop_service()                                  # one service at a time, and ours must own the port
    time.sleep(0.3)
    if answers():
        sys.exit("something else already answers on 127.0.0.1:47110 (a storesvc.exe from a test?): close it first")
    options, authority = [], None
    if "--demo" in args:
        print("making the demo repositories...")
        options, authority = demo()
    if "--repo" in args:
        options, authority = own(args[args.index("--repo") + 1])
        prepare(True, authority, "your/repository\n")
    else:
        prepare("--fresh" in args or bool(authority), authority)
    if not authority and "--real-languages" not in args:
        languages_here()
    if "--demo" in args:
        demo_installed()
    be_unit(args[args.index("--ihu") + 1] if "--ihu" in args else "3.2")
    open(os.path.join(ROOT, "boot"), "w").close()   # each time the preview is opened, the car has just been started
    subprocess.Popen([os.path.join(STORE, EXE), "--root", ROOT, "--quick"] + options + (["--slow"] if "--slow" in args else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    app = QGuiApplication(sys.argv[:1])
    if "--speaks" in args:
        from PySide6.QtCore import QLocale
        QLocale.setDefault(QLocale(args[args.index("--speaks") + 1]))
    if "--mood" in args:
        light = int(args[args.index("--mood") + 1])
    app.setFont(QFont("Segoe UI"))                  # about as wide as the unit's own
    view = QQuickView()
    view.setTitle("SPAppstore - preview on a PC (the unit's centre display is 768 x 1024)")
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(os.path.join(APP, "qml", "main.qml")))
    if view.errors():
        stop_service()
        sys.exit("\n".join(e.toString() for e in view.errors()))
    if "--mood" in args:
        view.rootObject().setProperty("light", light)       # as view/shell.cpp does
    screen = app.primaryScreen().availableGeometry()
    height = min(1024, screen.height() - 60)        # keep the unit's 3:4 shape on a smaller monitor
    view.resize(height * 768 // 1024, height)
    if "--widget" in args:
        view.resize(748, 397)
    view.show()
    if "--open" in args:
        store = [c for c in view.rootObject().childItems() if c.property("lookTries") is not None][0]
        want = args[args.index("--open") + 1].lower()
        had = args[args.index("--had") + 1] if "--had" in args else ""
        look = QTimer(view)

        def page():
            nonlocal had
            apps = store.property("apps")
            for a in apps.toVariant() if hasattr(apps, "toVariant") else apps or []:
                if want in (a["name"].lower(), a["id"].lower()):
                    if had:                         # the older one first; then the list says that there is an update
                        if had != "asked" and a["state"] == "available" and not store.property("busy"):
                            code = [v["versionCode"] for v in a["versions"] if v["version"] == had]
                            if not code:
                                print("%s has no older version %s" % (a["name"], had))
                                had = ""
                                return
                            url = "%s?repo=%d&id=%s&version=%d" % (API.replace("state", "install"), a["repo"], a["id"], code[0])
                            urllib.request.urlopen(urllib.request.Request(url, data=b"", method="POST"), timeout=5).close()
                            had = "asked"
                            return
                        if a["state"] == "available":
                            return
                    look.stop()
                    QMetaObject.invokeMethod(store, "openPage", Q_ARG("QVariant", a["id"]), Q_ARG("QVariant", a["name"]))
                    return
        look.timeout.connect(page)
        look.start(300)
    print("SPAppstore preview is open. Stand-in unit: %s" % ROOT)
    if shot:
        QTimer.singleShot(6000, lambda: (view.grabWindow().save(shot), app.quit()))
    try:
        app.exec()
    finally:
        stop_service()                              # by name: after an update of the Store it is another process


if __name__ == "__main__":
    main()
