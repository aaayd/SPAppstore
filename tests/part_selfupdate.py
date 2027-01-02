"""The Store updating itself, without the unit's app manager."""
from harness import *


def run(certs):
    """the Store updates itself from its update repository: once where a program in use can be
    renamed aside (a PC), once where it cannot (what a unit may do), and with a file in use"""
    code = store_version()
    upd = os.path.join(WORK, "update-repo")
    subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
    serve_repo(upd, UPDATE_PORT, certs)
    same = store_package(os.path.join(WORK, "store-same"), SVC, code, b"same version", certs)
    newer = store_package(os.path.join(WORK, "store-next"), SVC_NEXT, code + 1000, b"NEW", certs)
    index_path = os.path.join(upd, "spappstore.json")

    # a download left behind, older than the Store that came from a USB stick since
    root = os.path.join(WORK, "unit-leftover")
    app, update = os.path.join(root, STORE_APP), os.path.join(root, os.path.dirname(STORE_APP), "data", "update")
    shutil.copytree(same, app)
    shutil.copytree(store_package(os.path.join(WORK, "store-older"), SVC_NEXT, code - 1, b"OLDER", certs), os.path.join(update, "app"))
    open(os.path.join(update, "ready"), "w").write("0")
    before = {f: file_hash(os.path.join(app, f)) for f in ("SPAppstoreService.exe", "SPAppstore.exe", os.path.join("qml", "main.qml"))}
    subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)], **QUIET)
    try:
        s = state()
        check("self-update: an older download left behind does not replace a newer Store", not s["restartNeeded"] and not os.path.exists(update) and
              before == {f: file_hash(os.path.join(app, f)) for f in before}, s["version"])
    finally:
        stop_services()
        time.sleep(0.5)

    # the update source as it is shipped: the latest release on GitHub, behind two redirects, a very long address and very long headers
    rel = os.path.join(WORK, "release")
    subprocess.check_call(REPO_TOOL + ["init", rel, "--name", "SPAppstore updates"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", rel, newer, "--version", "9", "--url",
                                       "https://github.com/someuser/store/releases/download/9/0x000000C1-9.zip"], **QUIET)
    shutil.move(os.path.join(rel, "upload", "0x000000C1-9.zip"), rel)
    serve_repo(rel, WEB_PORT, certs)
    root = os.path.join(WORK, "unit-release")
    app = os.path.join(root, STORE_APP)
    shutil.copytree(same, app)
    os.makedirs(os.path.join(root, "SD"))
    shipped = [l.strip() for l in open(os.path.join(APP, "update-repo.txt")) if l.strip() and l[0] != "#"]
    check("self-update: the shipped address is that of the latest release",
          len(shipped) == 1 and bool(re.fullmatch(r"https://github\.com/[^/]+/[^/]+/releases/latest/download/spappstore\.json", shipped[0])), shipped)
    open(os.path.join(app, "update-repo.txt"), "w").write("https://github.com/someuser/store/releases/latest/download/spappstore.json\n")
    subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT), "--web", str(WEB_PORT)], **QUIET)
    try:
        state()
        add_repo("https://localhost:%d/toolong/spappstore.json" % WEB_PORT)
        s = job("/api/refresh")
        check("self-update: a newer version in the latest release is offered", s["update"]["available"] and s["update"]["version"] == "9", s["update"])
        check("self-update: a redirect that is too long is refused", "too long" in s["repos"][0]["error"], s["repos"][0]["error"])
        api("/api/selfupdate", post=True)
        end = time.time() + 60
        while time.time() < end and not soon(lambda: file_hash(os.path.join(app, "SPAppstoreService.exe")) == file_hash(SVC_NEXT)):
            time.sleep(0.2)
        check("self-update: and installed from there", file_hash(os.path.join(app, "SPAppstoreService.exe")) == file_hash(SVC_NEXT) and
              open(os.path.join(app, "qml", "main.qml"), "rb").read().endswith(b"NEW"))
        time.sleep(1)
    finally:
        stop_services()
        time.sleep(0.5)

    for mode in ("renamed aside", "installer"):
        root = os.path.join(WORK, "unit-" + mode.split()[0])
        app = os.path.join(root, STORE_APP)
        shutil.copytree(store_package(os.path.join(WORK, "store-old"), SVC, code, b"old", certs), app)
        os.makedirs(os.path.join(root, "SD"))
        os.makedirs(os.path.join(root, "SD", "Qt", "APPICON"))         # an icon of an earlier version is replaced
        open(os.path.join(root, "SD", "Qt", "APPICON", "0x000000C1001.png"), "wb").write(b"old icon")
        exe, view, data = os.path.join(app, "SPAppstoreService.exe"), os.path.join(app, "SPAppstore.exe"), os.path.join(os.path.dirname(app), "data")
        cmd = [exe, "--root", root, "--port", str(API_PORT)] + (["--no-rename"] if mode == "installer" else [])
        tag = "self-update (%s): " % mode
        subprocess.Popen(cmd, **QUIET)
        try:
            s = state()
            old_version = s["version"]
            check(tag + "the Store puts its own launcher icons into place", all(
                file_hash(os.path.join(root, "SD", "Qt", k, "0x000000C1001.png")) == file_hash(os.path.join(app, f))
                for k, f in (("APPICON", "app_pane.png"), ("OTAICON", "icon.png"))))
            check(tag + "the update source comes from update-repo.txt", s["update"]["source"] and not s["update"]["available"], s["update"])
            add_repo("someuser/kept")

            # the same version, and a package that only claims to be newer
            subprocess.check_call(REPO_TOOL + ["add", upd, same, "--version", old_version], **QUIET)
            s = job("/api/refresh")
            check(tag + "the version already installed is not offered", not s["update"]["available"] and s["update"]["error"] == "", s["update"])
            index = json.load(open(index_path, encoding="utf-8"))
            index["apps"][0]["versionCode"] = code + 5
            json.dump(index, open(index_path, "w", encoding="utf-8"))
            s = job("/api/refresh")
            api("/api/selfupdate", post=True)
            err = wait_job()["job"]["error"]
            check(tag + "a package that is not newer than its index says is refused", s["update"]["available"] and "not a newer version" in err, err)
            check(tag + "a refused update changes nothing", file_hash(exe) == file_hash(SVC) and open(view, "rb").read().endswith(b"old") and
                  not os.path.exists(os.path.join(data, "update", "ready")) and api("/api/state")["version"] == old_version)

            # the real update, while the view program is in use
            api("/api/allow?on=1", post=True)
            subprocess.check_call(REPO_TOOL + ["add", upd, newer, "--version", old_version + "-next"], **QUIET)
            s = job("/api/refresh")
            check(tag + "a newer Store is offered", s["update"]["available"] and s["update"]["version"] == old_version + "-next", s["update"])
            held = open(view, "rb")                      # as the view program is while the Store is on screen
            check(tag + "update starts", api("/api/selfupdate", post=True)["ok"])
            end = time.time() + 60
            while time.time() < end:
                try:
                    s = api("/api/state")
                    if s["version"] != old_version:
                        break
                except OSError:
                    pass
                time.sleep(0.2)
            check(tag + "the service runs the new version by itself", s["version"] == old_version + "-next" and file_hash(exe) == file_hash(SVC_NEXT), s["version"])
            log = open(os.path.join(data, "store.log"), errors="replace").read()
            check(tag + "the service program was replaced the way this mode allows", ("as the update installer" in log) == (mode == "installer"))
            check(tag + "every file not in use is the new one", open(os.path.join(app, "qml", "main.qml"), "rb").read().endswith(b"NEW"))
            check(tag + "a file in use is left alone and reported as waiting",
                  held.read().endswith(b"old") and s["update"]["pending"] and s["restartNeeded"], s["update"])
            check(tag + "repositories survive the update", [r["url"] for r in s["repos"]] ==
                  ["https://raw.githubusercontent.com/someuser/kept/main/spappstore.json"], s["repos"])
            # the new version asks the unit's app manager once more, which there is none of: nothing of that may stay
            kept = os.path.join(root, "HDD3", "homebrew", "Store", "keep")
            end = time.time() + 40
            while time.time() < end and not (os.path.exists(os.path.join(data, "finish-tried")) and api("/api/state")["job"]["kind"] == "selfupdate" and not api("/api/state")["job"]["running"]):
                time.sleep(0.2)
            s = api("/api/state")
            check(tag + "the copy of the settings is gone once the unit did not take the update", s["job"]["kind"] == "selfupdate" and not s["job"]["running"] and not os.path.exists(kept), (s["job"], os.path.exists(kept)))
            # another update that comes to nothing: what still waits of this one has to stay
            whole = open(index_path, encoding="utf-8").read()
            index = json.loads(whole)
            index["apps"][0]["versionCode"] = code + 2000
            json.dump(index, open(index_path, "w", encoding="utf-8"))
            job("/api/refresh")
            err = job("/api/selfupdate")["job"]["error"]
            open(index_path, "w", encoding="utf-8").write(whole)
            check(tag + "an update that is refused leaves the file that still waits", "not a newer version" in err and os.path.exists(os.path.join(data, "update", "ready")), (err, os.path.exists(os.path.join(data, "update"))))
            held.close()
            api("/api/allow?on=0", post=True)
            stop_services()
            time.sleep(0.5)
            subprocess.Popen(cmd, **QUIET)                # the next start, with the file free
            s = state()
            check(tag + "the waiting file follows at the next start", open(view, "rb").read().endswith(b"NEW") and not s["update"]["pending"] and
                  not os.path.exists(os.path.join(data, "update", "ready")), s["update"])
            check(tag + "what was switched off after the update stays off", not s["allowed"] and not os.path.exists(os.path.join(data, "allow-internet")), s["allowed"])
            s = job("/api/refresh")
            check(tag + "the updated Store is offered nothing further", not s["update"]["available"] and s["version"] == old_version + "-next", s["update"])
        finally:
            stop_services()
            time.sleep(0.5)
        index = json.load(open(index_path, encoding="utf-8"))   # an empty update repository for the next mode
        index["apps"] = []
        json.dump(index, open(index_path, "w", encoding="utf-8"))
