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
            held.close()
            stop_services()
            time.sleep(0.5)
            subprocess.Popen(cmd, **QUIET)                # the next start, with the file free
            s = state()
            check(tag + "the waiting file follows at the next start", open(view, "rb").read().endswith(b"NEW") and not s["update"]["pending"] and
                  not os.path.exists(os.path.join(data, "update", "ready")), s["update"])
            s = job("/api/refresh")
            check(tag + "the updated Store is offered nothing further", not s["update"]["available"] and s["version"] == old_version + "-next", s["update"])
        finally:
            stop_services()
            time.sleep(0.5)
        index = json.load(open(index_path, encoding="utf-8"))   # an empty update repository for the next mode
        index["apps"] = []
        json.dump(index, open(index_path, "w", encoding="utf-8"))
