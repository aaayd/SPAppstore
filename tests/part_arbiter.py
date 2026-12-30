"""Installing through the unit's app manager, QtArbiter."""
import zipfile

from harness import *


class Arbiter(threading.Thread):
    """plays the unit's app manager: takes the request the PC service writes to the file "arbiter" and does, or
    does not do, what QtArbiter does: unpack to HDD7, swap the app folder, write the icons, use up the zip"""
    def __init__(self, root):
        super().__init__(daemon=True)
        self.root, self.act, self.asked, self.on_self = root, "install", [], None
        os.makedirs(os.path.join(root, "HDD7", "Qt"))
        self.file = os.path.join(root, "arbiter")
        open(self.file, "w").close()
        self.start()

    def run(self):
        while True:
            time.sleep(0.05)
            try:
                line = open(self.file).read()
            except OSError:
                continue
            if not line.strip():
                continue
            kind, pid, path = line.split(" ", 2)
            open(self.file, "w").close()
            there = os.path.isdir(os.path.join(self.root, "HDD3", "Qt", pid, "app"))
            self.asked.append((int(kind), pid, there))
            zpath = self.root + path.replace("\\", os.sep)
            if kind == "2" and self.act != "refuse":       # an uninstall: no path, the whole folder goes
                folder = os.path.dirname(os.path.join(self.root, "HDD3", "Qt", pid, "app"))
                if self.on_self and pid == "0x000000C1":
                    self.on_self()
                os.rename(folder, folder + "_del")
                time.sleep(0.4)
                if self.act == "roll back":
                    os.rename(folder + "_del", folder)
                else:
                    shutil.rmtree(folder + "_del")
                continue
            if self.act == "refuse":
                continue
            unpack, app = os.path.join(self.root, "HDD7", "Qt", pid), os.path.join(self.root, "HDD3", "Qt", pid, "app")
            with zipfile.ZipFile(zpath) as zf:
                assert zf.testzip() is None
                zf.extractall(unpack)
            if self.on_self and pid == "0x000000C1":
                self.on_self()                             # closes the Store's programs, those it can close
            time.sleep(0.5)
            if self.act == "roll back":
                shutil.rmtree(unpack)
                continue
            shutil.rmtree(app, ignore_errors=True)
            shutil.copytree(unpack, app)
            if self.act == "lose data":
                shutil.rmtree(os.path.join(os.path.dirname(app), "data"))
            shutil.rmtree(unpack)
            os.remove(zpath)
            if self.on_self and pid == "0x000000C1":
                self.done_self()


def run(certs):
    """installing through the unit's app manager: no restart, and the old way when it will not"""
    root, repo = os.path.join(WORK, "unit"), os.path.join(WORK, "repo")
    app = os.path.join(root, STORE_APP)
    code = store_version()
    shutil.copytree(store_package(os.path.join(WORK, "store-old"), SVC, code, b"old", certs), app)
    os.makedirs(os.path.join(root, "SD"))
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Arbiter test"], **QUIET)
    pkgs = {n: make_pkg(os.path.join(WORK, "app-%x-%d" % n), n[0], "App %x" % n[0], n[1]) for n in ((0x41, 100), (0x41, 200), (0x42, 100), (0x43, 100), (0x44, 100))}
    for n in ((0x41, 100), (0x42, 100), (0x43, 100), (0x44, 100)):
        subprocess.check_call(REPO_TOOL + ["add", repo, pkgs[n]], **QUIET)
    serve_repo(repo, WEB_PORT, certs)
    arb = Arbiter(root)
    data, qt = os.path.join(os.path.dirname(app), "data"), os.path.join(root, "HDD3", "Qt")
    handoff = os.path.join(root, "HDD3", "homebrew", "Store", "qta")
    cmd = [os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)]

    def install(pid):
        return job("/api/install?repo=0&id=0x%08X" % pid)

    subprocess.Popen(cmd, **QUIET)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        folder = os.path.join(qt, "0x00000041")
        s = install(0x41)
        check("app manager: a new app is handed over as an install", arb.asked == [(1, "0x00000041", False)] and s["job"]["error"] == "", (arb.asked, s["job"]))
        check("app manager: the app is there at once, and no restart is asked for", s["job"]["live"] and not s["restartNeeded"] and
              tree_hash(os.path.join(folder, "app")) == tree_hash(pkgs[(0x41, 100)]) and [i["name"] for i in s["installed"]] == ["App 41"], s["job"])
        check("app manager: nothing is left in the hand-off folder", os.listdir(handoff) == [])
        open(os.path.join(folder, "data", "mine"), "w").write("keep")
        subprocess.check_call(REPO_TOOL + ["add", repo, pkgs[(0x41, 200)]], **QUIET)
        job("/api/refresh")
        s = install(0x41)
        check("app manager: a newer version is handed over as an update", arb.asked[-1] == (0, "0x00000041", True) and s["job"]["live"] and not s["restartNeeded"] and
              tree_hash(os.path.join(folder, "app")) == tree_hash(pkgs[(0x41, 200)]) and os.path.isfile(os.path.join(folder, "data", "mine")), (arb.asked, s["job"]))
        arb.act = "roll back"
        s = install(0x42)
        check("app manager: rolled back: the Store installs it the old way and asks for a restart", s["job"]["error"] == "" and not s["job"]["live"] and s["restartNeeded"] and
              tree_hash(os.path.join(qt, "0x00000042", "app")) == tree_hash(pkgs[(0x42, 100)]) and os.listdir(handoff) == [], s["job"])
        arb.act = "refuse"
        t0 = time.time()
        s = install(0x43)
        check("app manager: refused without a word: the old way after 20 s", 19 < time.time() - t0 < 30 and s["job"]["error"] == "" and not s["job"]["live"] and
              tree_hash(os.path.join(qt, "0x00000043", "app")) == tree_hash(pkgs[(0x43, 100)]) and os.listdir(handoff) == [], s["job"])

        # --- removing: 0x44 live, 0x42 rolled back, 0x43 refused, 0x41 stays ---
        def gone(pid, asked=True):
            s = job("/api/uninstall?id=0x%08X" % pid)
            left = [k for k in ("APPICON", "OTAICON") if os.path.exists(os.path.join(root, "SD", "Qt", k, "0x%08X001.png" % pid))]
            return s, s["job"]["error"] == "" and not left and not os.path.exists(os.path.join(qt, "0x%08X" % pid)) and "0x%08X" % pid not in [i["id"] for i in s["installed"]]
        arb.act = "install"
        install(0x44)
        before = len(arb.asked)
        s, ok = gone(0x44)
        check("app manager: removing is handed over too, and the app is gone at once", ok and s["job"]["live"] and arb.asked[before:] == [(2, "0x00000044", True)], (s["job"], arb.asked[before:]))

        # --- an app that is open: the unit would refuse, as the Download Centre does ---
        def running(*names):
            open(os.path.join(root, "running"), "w").write("\n".join(names))

        def used():
            return [i["id"] for i in state()["installed"] if i.get("inUse")]

        def until(want):
            end = time.time() + 8
            while used() != want and time.time() < end:
                time.sleep(0.2)
            return used() == want
        install(0x44)
        everyone = [i["id"] for i in state()["installed"]]
        check("in use: none is, at first", used() == [])
        running("NK.EXE", "HelloService.exe", "Hello.ex")
        time.sleep(3.5)
        check("in use: other programs do not count", used() == [], used())
        running("NK.EXE", "hello.EXE")
        check("in use: the state says so by itself when an app's screen runs", until(everyone), used())
        before, was = len(arb.asked), tree_hash(os.path.join(qt, "0x00000044"))
        r = api("/api/uninstall?id=0x00000044", post=True)
        check("in use: it is not removed, the unit is not asked, and it says why", not r["ok"] and "app that is open" in r["error"] and len(arb.asked) == before and
              tree_hash(os.path.join(qt, "0x00000044")) == was and "0x00000044" in [i["id"] for i in state()["installed"]], r)
        running("NK.EXE")
        check("in use: that ends by itself, too", until([]), used())
        running("Hello.exe")
        r = api("/api/uninstall?id=0x00000044", post=True)
        check("in use: a removal looks anew, whatever the state said last", not r["ok"] and "app that is open" in r["error"], r)
        running()
        arb.act = "refuse"
        r = api("/api/uninstall?id=0x00000044", post=True)
        time.sleep(1)
        running("Hello.exe")
        s = wait_job()
        check("in use: opened while the unit was asked: nothing is deleted under it", r["ok"] and "app that is open" in s["job"]["error"] and
              tree_hash(os.path.join(qt, "0x00000044")) == was and "0x00000044" in [i["id"] for i in s["installed"]], s["job"])
        running()
        arb.act = "install"
        s, ok = gone(0x44)
        check("in use: closed again, it can be removed", ok and s["job"]["live"], s["job"])
        arb.act = "roll back"
        s, ok = gone(0x42)
        check("app manager: a removal that is rolled back is done the old way", ok and not s["job"]["live"] and s["restartNeeded"], s["job"])
        arb.act = "refuse"
        t0 = time.time()
        s, ok = gone(0x43)
        check("app manager: a removal that is refused is done the old way after 20 s", ok and not s["job"]["live"] and 19 < time.time() - t0 < 30, s["job"])

        # --- the Store itself: closed, swapped and started again by the unit, its data folder lost on the way ---
        upd = os.path.join(WORK, "update-repo")
        subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
        newer = store_package(os.path.join(WORK, "store-next"), SVC_NEXT, code + 1000, b"NEW", certs)
        for f in ("app_pane.png", "icon.png", "mini.png", "tile_icon.png"):
            os.remove(os.path.join(newer, f))               # as published: without the pictures
        subprocess.check_call(REPO_TOOL + ["add", upd, newer, "--version", "9.9"], **QUIET)
        serve_repo(upd, UPDATE_PORT, certs)
        api("/api/refresh", post=True)
        s = wait_job()
        old = s["version"]
        arb.act, arb.on_self, arb.done_self = "lose data", stop_services, lambda: subprocess.Popen(cmd, **QUIET)
        icons = {f: file_hash(os.path.join(app, f)) for f in ("app_pane.png", "icon.png", "mini.png", "tile_icon.png")}
        api("/api/selfupdate", post=True)
        end = time.time() + 40
        while time.time() < end:
            try:
                s = api("/api/state")
                if s["version"] != old:
                    break
            except OSError:
                pass
            time.sleep(0.2)
        check("app manager: the Store is updated by the unit, and no restart is asked for", arb.asked[-1] == (0, "0x000000C1", True) and s["version"] == old + "-next" and
              not s["restartNeeded"] and not s["update"]["pending"] and file_hash(cmd[0]) == file_hash(SVC_NEXT), (arb.asked[-1], s["version"], s["update"]))
        check("app manager: the screen's files are the new ones, and the unit's own pictures are kept",
              all(open(os.path.join(app, f), "rb").read().endswith(b"NEW") for f in ("SPAppstore.exe", os.path.join("qml", "main.qml"))) and
              icons == {f: file_hash(os.path.join(app, f)) for f in icons})
        check("app manager: repositories and installed apps survive even a lost data folder", len(s["repos"]) == 1 and len(s["installed"]) == 1 and
              not os.path.exists(os.path.join(root, "HDD3", "homebrew", "Store", "keep")), (s["repos"], s["installed"]))

        # --- the Store removes itself: not while there are apps, and only when the unit does it ---
        own = os.path.dirname(app)
        launcher = [os.path.join(root, "SD", "Qt", k, "0x000000C1001.png") for k in ("APPICON", "OTAICON")]
        before = len(arb.asked)
        r = api("/api/leave", post=True)
        check("leaving: not while an app is left that the Store installed", not r["ok"] and "Uninstall the apps" in r["error"] and len(arb.asked) == before, r)
        arb.act = "install"
        job("/api/uninstall?id=0x00000041")
        arb.act = "refuse"
        s = job("/api/leave")
        check("leaving: when the unit does not do it, the Store says so and is still whole", "did not remove Homebrew" in s["job"]["error"] and arb.asked[-1] == (2, "0x000000C1", True) and
              all(os.path.isfile(f) for f in launcher + [cmd[0]]) and not os.path.exists(os.path.join(own, "data", "leaving")), (s["job"], arb.asked[-1]))
        kept = shutil.copytree(app, os.path.join(WORK, "store-kept"))

        def left():
            return [f for f in launcher + [own, os.path.join(root, "HDD3", "homebrew", "Store")] if os.path.exists(f)]

        def ended(limit=15):
            """has the service ended by itself"""
            end = time.time() + limit
            while time.time() < end:
                try:
                    api("/api/state")
                except OSError:
                    return True
                time.sleep(0.1)
            return False

        def until_gone():
            end = time.time() + 15
            while time.time() < end and left():
                time.sleep(0.1)
            return left() == []
        arb.act = "install"                                 # the unit started the service, so it can stop it
        api("/api/leave", post=True)
        check("leaving: the unit removes the Store, and its icons and work folder are gone too", until_gone() and ended(), left())

        shutil.copytree(kept, app)                          # and now one that the unit did not start
        subprocess.Popen(cmd + ["--by-store"], **QUIET)
        state()
        arb.act, arb.on_self = "refuse", None
        api("/api/leave", post=True)
        check("leaving: a service that the unit cannot stop ends by itself", ended())
        subprocess.Popen(cmd + ["--by-store"], **QUIET)
        s = state()
        check("leaving: if the unit then does nothing, the next service knows, and the icons are back", s["stayed"] and all(os.path.isfile(f) for f in launcher), (s["stayed"], left()))
        arb.act, arb.on_self = "install", lambda: (ended(), time.sleep(1))
        api("/api/leave", post=True)
        check("leaving: and then the unit can remove it", until_gone(), left())
    finally:
        stop_services()
