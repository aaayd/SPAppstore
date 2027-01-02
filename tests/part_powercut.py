"""The power goes while one of the Store's own files is written (pl_write_all): the old one is deleted, and the new one still has its
name for the time being. It is complete then, so the next start has to use it. The same for an app that is being replaced: the version before is in the work
folder then. And the connection goes in the middle of a download, which goes on from there.
And a new version of Homebrew itself, which goes in only if there is a way back."""
from harness import *

ID = 0x51


def run(certs):
    repo = os.path.join(WORK, "repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "A repo"], **QUIET)
    for n in (1, 2):
        pkg = make_pkg(os.path.join(WORK, "app-%d" % n), ID, "Radio", n)
        subprocess.check_call(REPO_TOOL + ["add", repo, pkg, "--version", "%d.0" % n], **QUIET)
        if n == 1:
            first = open(os.path.join(repo, "spappstore.json"), "rb").read()
        else:
            second = open(os.path.join(repo, "spappstore.json"), "rb").read()
    index = os.path.join(repo, "spappstore.json")
    open(index, "wb").write(first)
    serve_repo(repo, WEB_PORT, certs)
    url = "https://localhost:%d/spappstore.json" % WEB_PORT
    root, app = make_unit("unit", certs)
    data = os.path.normpath(os.path.join(app, "..", "data"))
    f = lambda name: os.path.join(data, name)
    installed = lambda s: [(i["name"], i["versionCode"]) for i in s["installed"]]
    svc = start_service(root)

    def stop():
        svc.terminate()
        svc.wait()
    try:
        state()
        add_repo(url)
        job("/api/refresh")
        s = job("/api/install?repo=0&id=0x%08X" % ID)
        check("powercut: an app is installed", installed(s) == [("Radio", 1)] and [r["url"] for r in s["repos"]] == [url], (s["job"], s["installed"], s["repos"]))
        stop()
        open(f("telemetry"), "w").write("0")
        names = ("installed.json", "repos.txt", "telemetry", "notify-off")
        was = {n: open(f(n), "rb").read() for n in names}
        for n in names:
            os.rename(f(n), f(n) + ".tmp")
        svc = start_service(root)
        s = state()
        check("powercut: it goes before the new files have their names: the list of apps and the repositories are there", installed(s) == [("Radio", 1)] and [r["url"] for r in s["repos"]] == [url], (s["installed"], s["repos"]))
        check("powercut: and so are the user's choices", all(os.path.isfile(f(n)) and open(f(n), "rb").read() == was[n] and not os.path.exists(f(n) + ".tmp") for n in names), sorted(os.listdir(data)))

        stop()
        more = {"proxy.txt": b"1\nproxy.example\n8080", "ihu-any": b"1", "log-days.txt": b"7", "details": b"1", "mood-off": b"1", "notify-duration": b"9"}
        for n, b in more.items():
            open(f(n) + ".tmp", "wb").write(b)
        open(f("autostart.tmp"), "wb").write(b"0x%08X" % ID)
        svc = start_service(root)
        s = state()
        check("powercut: and the settings", s["proxy"] == {"on": True, "host": "proxy.example", "port": 8080} and s["ihuAny"] and s["logDays"] == 7 and s["details"] and not s["mood"] and
              all(os.path.isfile(f(n)) and open(f(n), "rb").read() == b for n, b in more.items()), (s["proxy"], s["ihuAny"], s["logDays"], s["details"], s["mood"], sorted(os.listdir(data))))
        check("powercut: but nothing starts with the unit because of it", not os.path.exists(f("autostart")), sorted(os.listdir(data)))
        stop()
        for n in more:
            os.remove(f(n))
        open(f("ihu-any"), "w").write("1")
        open(f("ihu-any.tmp"), "w").write("1")                       # it went before the old one was deleted, and then the user switches it off
        for _ in range(2):
            svc = start_service(root)
            s = state()
            api("/api/ihu-any?on=0", post=True)
            stop()
        check("powercut: a choice that was taken back does not return", not s["ihuAny"] and not os.path.exists(f("ihu-any")), sorted(os.listdir(data)))

        # --- the list of apps has its name, but not all of its contents
        stop()
        good = open(f("installed.json"), "rb").read()
        check("powercut: the list of apps has a copy", os.path.isfile(f("installed-copy.json")) and open(f("installed-copy.json"), "rb").read() == good, sorted(os.listdir(data)))
        for what, b in (("half of it", good[:len(good) // 2]), ("only zeros", b"\0" * len(good)), ("nothing", b"")):
            open(f("installed.json"), "wb").write(b)
            svc = start_service(root)
            s = state()
            stop()
            check("powercut: there is %s in the list of apps: its copy is used, and the damaged one is kept" % what, installed(s) == [("Radio", 1)] and
                  open(f("installed.json"), "rb").read() == good and os.path.isfile(f("installed-damaged.json")) and open(f("installed-damaged.json"), "rb").read() == b, (s["installed"], sorted(os.listdir(data))))
        if os.path.exists(f("installed-copy.json")):
            os.remove(f("installed-copy.json"))
        svc = start_service(root)
        state()
        check("powercut: a unit whose list has no copy yet gets one at the start", os.path.isfile(f("installed-copy.json")) and open(f("installed-copy.json"), "rb").read() == good, sorted(os.listdir(data)))

        open(index, "wb").write(second)
        job("/api/refresh")
        s = job("/api/install?repo=0&id=0x%08X" % ID)
        check("powercut: the app can still be updated", s["job"]["error"] == "" and installed(s) == [("Radio", 2)], (s["job"], s["installed"]))
        s = job("/api/uninstall?id=0x%08X" % ID)
        check("powercut: and removed", s["job"]["error"] == "" and s["installed"] == [], (s["job"], s["installed"]))
        stop()
        open(f("installed.json"), "wb").write(b"[")
        svc = start_service(root)
        s = state()
        check("powercut: a removed app does not come back from the copy of the list", s["installed"] == [], s["installed"])
        stop()

        now = open(f("repos.txt"), "rb").read()
        open(f("repos.txt.tmp"), "wb").write(b"#list 2\r\n")         # it went before the old one was deleted: that one counts
        svc = start_service(root)
        s = state()
        check("powercut: a file that is there is not replaced by a half one", [r["url"] for r in s["repos"]] == [url] and open(f("repos.txt"), "rb").read() == now, s["repos"])
        stop()
        os.remove(f("repos.txt"))
        for b in (b"", b"\0" * 60):                                  # the very first one, and the power went while it was written
            open(f("repos.txt.tmp"), "wb").write(b)
            svc = start_service(root)
            state()
            check("powercut: an empty one is not used (%d bytes)" % len(b), not os.path.exists(f("repos.txt")) or open(f("repos.txt"), "rb").read().startswith(b"#list 2"), os.listdir(data))
            stop()
            if os.path.exists(f("repos.txt")):
                os.remove(f("repos.txt"))

        # --- while an app is put into place without the unit's app manager: data/tmp has the version before
        open(f("repos.txt"), "wb").write(now)
        svc = start_service(root)
        state()
        job("/api/refresh")
        s = job("/api/install?repo=0&id=0x%08X" % ID)
        home, aside = os.path.join(root, "HDD3", "Qt", "0x%08X" % ID), os.path.join(data, "tmp", "old-0x%08X" % ID)
        check("powercut: the app is there again", s["job"]["error"] == "" and installed(s) == [("Radio", 2)], s["job"])
        open(os.path.join(home, "data", "mine.txt"), "w").write("the user's")
        whole = tree_hash(home)
        left = lambda: os.listdir(os.path.join(data, "tmp"))
        for what in ("nothing", "an empty folder"):
            stop()
            os.makedirs(os.path.join(data, "tmp"), exist_ok=True)
            os.rename(home, aside)
            if what != "nothing":
                os.makedirs(home)
            svc = start_service(root)
            s = state()
            check("powercut: it goes when there is %s in the app's place: the version before is back, with its data" % what,
                  installed(s) == [("Radio", 2)] and tree_hash(home) == whole and not left(), (s["installed"], left()))
        for other in (False, True):
            stop()
            os.makedirs(aside + ("-other" if other else ""))
            os.rename(os.path.join(home, "data"), os.path.join(aside + ("-other" if other else ""), "data"))
            svc = start_service(root)
            s = state()
            mine = os.path.isfile(os.path.join(home, "data", "mine.txt"))
            check("powercut: it goes when the new version has no data yet: %s" % ("that of another app is not given to it" if other else "the app's data is back"),
                  installed(s) == [("Radio", 2)] and mine is not other and not left(), (s["installed"], left()))

        # --- and as it is done now: only the app itself is moved, its data stays
        stop()
        os.makedirs(aside)
        os.rename(os.path.join(home, "app"), os.path.join(aside, "app"))
        os.makedirs(os.path.join(home, "data"), exist_ok=True)
        open(os.path.join(home, "data", "mine.txt"), "w").write("the user's")
        svc = start_service(root)
        s = state()
        check("powercut: it goes while only the app is moved aside: the version before is back, and its data never left",
              installed(s) == [("Radio", 2)] and tree_hash(home) == whole and not left(), (s["installed"], left()))

        # --- the connection goes during a download
        third = make_pkg(os.path.join(WORK, "app-3"), ID, "Radio", 3, {"large.bin": os.urandom(1500000)})       # the server sends parts of files this large, of others all
        small = make_pkg(os.path.join(WORK, "small"), ID + 1, "Small", 1)
        subprocess.check_call(REPO_TOOL + ["add", repo, third, "--version", "3.0"], **QUIET)
        subprocess.check_call(REPO_TOOL + ["add", repo, small, "--version", "1.0"], **QUIET)
        os.makedirs(os.path.join(repo, "api"), exist_ok=True)
        s = job("/api/refresh")
        for pid, name, folder, status in ((ID, "0x%08X-3.0.zip" % ID, third, 206), (ID + 1, "0x%08X-1.0.zip" % (ID + 1), small, 200)):
            open(os.path.join(repo, "api", "cut"), "w").write(name)
            at, broke = len(Handler.log), lambda: open(f("store.log"), "rb").read().count(b"the download broke off at ")
            before = broke()
            s = job("/api/install?repo=0&id=0x%08X" % pid)
            asked = [x[3] for x in Handler.log[at:] if x[2].endswith(name)]        # also by who looks for the app's picture, at the same time
            check("download: it breaks off and goes on, with a server that sends %s" % ("the rest only" if status == 206 else "everything again"), s["job"]["error"] == "" and broke() == before + 1 and
                  status in asked[asked.index(200) + 1:] and tree_hash(os.path.join(root, "HDD3", "Qt", "0x%08X" % pid, "app")) == tree_hash(folder), (s["job"], asked, before, broke()))

        # --- an update failed, and the version before could not be moved back: it is still aside when the next job starts
        there, whole = os.path.join(home, "app"), tree_hash(home)
        only = tree_hash(there)
        os.makedirs(aside)
        os.rename(there, os.path.join(aside, "app"))
        open(there, "w").close()                                     # in the way
        s = job("/api/install?repo=0&id=0x%08X" % (ID + 1))
        check("only copy: while it cannot be put back, nothing else is installed, and it stays", "could not be put back" in s["job"]["error"] and
              os.path.isdir(os.path.join(aside, "app")) and tree_hash(os.path.join(aside, "app")) == only, (s["job"], left()))
        os.remove(there)
        s = job("/api/install?repo=0&id=0x%08X" % (ID + 1))
        check("only copy: when it can, it is back before the other app is installed", s["job"]["error"] == "" and tree_hash(home) == whole and not left(), (s["job"], left()))
        if not os.path.isdir(there):
            shutil.copytree(third, there)
        os.makedirs(aside, exist_ok=True)
        os.rename(there, os.path.join(aside, "app"))
        s = job("/api/uninstall?id=0x%08X" % ID)
        stop()
        svc = start_service(root)
        check("only copy: an app that is removed meanwhile does not come back", s["job"]["error"] == "" and [i["name"] for i in state()["installed"]] == ["Small"] and
              not os.path.exists(home) and not left(), (s["job"], left()))

        # --- a new Homebrew that could not be gone back from
        stop()
        upd, own = os.path.join(WORK, "update-repo"), os.path.join(APP, "build", "pkg", "SPAppstoreService.exe") if UNIT else SVC
        subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
        subprocess.check_call(REPO_TOOL + ["add", upd, store_package(os.path.join(WORK, "store-next"), own, store_version() + 1000, b"NEW", certs), "--version", "9"], **QUIET)
        serve_repo(upd, UPDATE_PORT, certs)
        shutil.copytree(store_package(os.path.join(WORK, "store-now"), own, store_version(), b"now", certs), app, dirs_exist_ok=True)
        kept = os.path.join(root, "HDD3", "homebrew", "Store", "previous")
        shutil.rmtree(kept, ignore_errors=True)
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        open(kept, "w").close()                                      # in the way, as a full disk would be
        svc = start_service(root)
        state()
        whole = tree_hash(app)
        s = job("/api/refresh")
        there = s["update"]["available"]
        api("/api/selfupdate", post=True)
        for _ in range(300):                                         # if it did go in, the service ends or is another one
            time.sleep(0.1)
            try:
                s = api("/api/state")
            except OSError:
                break
            if not s["job"]["running"]:
                break
        check("no way back: an update of Homebrew does not go in when the version before cannot be kept", there and "could not be kept" in s["job"]["error"] and tree_hash(app) == whole and
              not os.path.exists(f("update")), (s["update"], s["job"]))
    finally:
        stop()
