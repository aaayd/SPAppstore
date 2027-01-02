"""Going back to an older version: what the repository tool writes, an app, and the Store itself."""
from harness import *
from part_arbiter import Arbiter


def read(repo):
    return json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))["apps"]


def tool(repo, pkgs):
    """the history that `add` keeps"""
    def add(code, *more):
        return subprocess.call(REPO_TOOL + ["add", repo, pkgs[code], "--version", "%d.0" % (code // 100)] + list(more), **QUIET)
    zips = lambda: sorted(os.listdir(os.path.join(repo, "packages")))
    listed = lambda: [v["versionCode"] for v in read(repo)[0].get("versions", [])]
    add(200)
    check("versions: --older is refused for one that is not older", add(300, "--older") != 0 and add(200, "--older") != 0 and len(zips()) == 1, zips())
    add(300)
    check("versions: `add` keeps the one it replaces, package and all", read(repo)[0]["versionCode"] == 300 and listed() == [200] and len(zips()) == 2, read(repo))
    add(100, "--older")
    check("versions: --older adds one from before", read(repo)[0]["versionCode"] == 300 and listed() == [200, 100] and len(zips()) == 3, read(repo))
    check("versions: the repository passes its check", subprocess.call(REPO_TOOL + ["check", repo], **QUIET) == 0)
    before = tree_hash(repo)
    small = make_pkg(os.path.join(WORK, "app-50"), 0x51, "Many", 50)
    check("versions: --older does not write over the package of another older one", subprocess.call(REPO_TOOL + ["add", repo, small, "--version", "1.0", "--older"], **QUIET) != 0 and tree_hash(repo) == before, zips())
    full = os.path.join(WORK, "full")
    shutil.copytree(repo, full)
    index = json.load(open(os.path.join(full, "spappstore.json"), encoding="utf-8"))
    index["apps"][0]["versions"] = [dict(index["apps"][0]["versions"][0], versionCode=299 - i, url="https://example.com/%d.zip" % i) for i in range(12)]
    json.dump(index, open(os.path.join(full, "spappstore.json"), "w", encoding="utf-8"))
    before = tree_hash(full)
    check("versions: nor does it say that one was added for which there is no room", subprocess.call(REPO_TOOL + ["add", full, small, "--version", "0.5", "--older"], **QUIET) != 0 and tree_hash(full) == before)
    subprocess.call(REPO_TOOL + ["remove", repo, "Many", "--version", "2.0"], **QUIET)
    check("versions: one of them can be taken out, with its package", listed() == [100] and len(zips()) == 2, (listed(), zips()))
    add(400, "--forget")
    check("versions: --forget does not keep the one replaced", listed() == [100] and len(zips()) == 2, (listed(), zips()))
    path = os.path.join(repo, "packages", "0x00000051-1.0.zip")
    good = open(path, "rb").read()
    open(path, "ab").write(b"x")
    check("versions: `check` looks at the older packages too", subprocess.call(REPO_TOOL + ["check", repo], **QUIET) != 0)
    open(path, "wb").write(good)
    add(300, "--older")
    add(200, "--older", "--ihu", "3.0")


def run(certs):
    code = store_version()
    pkgs = {c: make_pkg(os.path.join(WORK, "many-%d" % c), 0x51, "Many", c) for c in (100, 200, 300, 400)}
    repo, upd = os.path.join(WORK, "repo"), os.path.join(WORK, "update-repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Versions test"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
    tool(repo, pkgs)
    now = store_package(os.path.join(WORK, "store-now"), SVC_NEXT, code + 1000, b"NOW", certs)
    then = store_package(os.path.join(WORK, "store-then"), SVC, code, b"THEN", certs)
    subprocess.check_call(REPO_TOOL + ["add", upd, now, "--version", "9.9"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", upd, then, "--version", "1.1", "--older"], **QUIET)
    serve_repo(repo, WEB_PORT, certs)
    serve_repo(upd, UPDATE_PORT, certs)

    for way in ("through the app manager", "the old way"):
        live = way.startswith("through")
        root = os.path.join(WORK, "unit-live" if live else "unit-old")
        app = os.path.join(root, STORE_APP)
        folder = os.path.join(root, "HDD3", "Qt", "0x00000051")
        shutil.copytree(now, app)
        os.makedirs(os.path.join(root, "SD"))
        cmd = [os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)]
        if live:
            arb = Arbiter(root)
            arb.on_self, arb.done_self = stop_services, lambda: subprocess.Popen(cmd, **QUIET)
        subprocess.Popen(cmd, **QUIET)
        try:
            old = state()["version"]
            add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
            s = job("/api/refresh")
            check("versions, %s: the older ones are listed, the newest first" % way, [(v["version"], v["supported"]) for v in s["apps"][0]["versions"]] ==
                  [("3.0", True), ("2.0", False if s["ihu"] != "3.0" else True), ("1.0", True)] and [v["versionCode"] for v in s["update"]["older"]] == [code] and
                  not s["update"]["available"], (s["apps"], s["update"]))
            job("/api/install?repo=0&id=0x51")
            open(os.path.join(folder, "data", "mine"), "w").write("keep")
            s = job("/api/install?repo=0&id=0x51&version=100")
            check("versions, %s: an app goes back, and keeps its data" % way, s["job"]["error"] == "" and s["job"]["live"] == live and s["installed"][0]["versionCode"] == 100 and
                  tree_hash(os.path.join(folder, "app")) == tree_hash(pkgs[100]) and os.path.isfile(os.path.join(folder, "data", "mine")), (s["job"], s["installed"]))
            check("versions, %s: the newest is offered as an update again" % way, s["apps"][0]["state"] == "update", s["apps"][0]["state"])
            err = job("/api/install?repo=0&id=0x51&version=123")["job"]["error"]
            check("versions, %s: a version that is not listed is refused" % way, err != "" and api("/api/state")["installed"][0]["versionCode"] == 100, err)
            err = job("/api/selfupdate?version=%d" % (code - 7))["job"]["error"]
            check("versions, %s: the same for the Store" % way, "not listed any more" in err and state()["version"] == old, err)

            api("/api/selfupdate?version=%d" % code, post=True)
            end = time.time() + 60
            while time.time() < end:
                try:
                    s = api("/api/state")
                    if s["version"] != old:
                        break
                except OSError:
                    pass
                time.sleep(0.2)
            time.sleep(1)
            s = state()
            check("versions, %s: the Store goes back, screen and all" % way, s["version"] != old and file_hash(cmd[0]) == file_hash(SVC) and
                  open(os.path.join(app, "qml", "main.qml"), "rb").read().endswith(b"THEN") and open(os.path.join(app, "SPAppstore.exe"), "rb").read().endswith(b"THEN"), s["version"])
            check("versions, %s: with its repositories and apps, and nothing left over" % way, len(s["repos"]) == 1 and len(s["installed"]) == 1 and
                  not os.path.exists(os.path.join(os.path.dirname(app), "data", "update")), (s["repos"], s["installed"]))
            s = job("/api/refresh")
            check("versions, %s: and is offered the newest again" % way, s["update"]["available"] and s["update"]["version"] == "9.9" and s["update"]["older"] == [], s["update"])
        finally:
            stop_services()
            time.sleep(0.5)
