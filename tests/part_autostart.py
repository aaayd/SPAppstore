"""The app that is opened after the unit has started."""
from harness import *


def run(certs):
    root, repo = os.path.join(WORK, "unit"), os.path.join(WORK, "repo")
    app = os.path.join(root, STORE_APP)
    data = os.path.join(os.path.dirname(app), "data")
    shutil.copytree(store_package(os.path.join(WORK, "store"), SVC, store_version(), b"x", certs), app)
    os.makedirs(os.path.join(root, "SD"))
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Autostart test"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", repo, make_pkg(os.path.join(WORK, "app"), 0x71, "Starter", 100)], **QUIET)
    serve_repo(repo, WEB_PORT, certs)
    cmd = [os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)]
    asked, boot, mark = (os.path.join(root, "arbiter"), os.path.join(root, "boot"), os.path.join(data, "autostart-try"))
    log = lambda: open(os.path.join(data, "store.log"), errors="replace").read()

    def start(seconds, *more):
        """starts the service and gives what the app manager was asked for in that time"""
        stop_services()
        time.sleep(0.4)
        open(asked, "w").close()
        subprocess.Popen(cmd + list(more), **QUIET)
        state()
        end = time.time() + seconds
        while time.time() < end and not open(asked).read():
            time.sleep(0.2)
        return open(asked).read()

    manifest = os.path.join(app, "ManifestFile.ini")
    shipped = open(manifest, "rb").read()
    line = 'ServiceProcessName1\t\t= "SPAppstoreService.exe"'
    text = lambda: open(manifest, "rb").read().decode("utf-16")
    common = lambda: text().split("[ApplicationName")[0]

    subprocess.Popen(cmd, **QUIET)
    try:
        state()
        check("start at boot: off as shipped", "ServiceProcessName" not in text() and open(manifest, "rb").read() == shipped)
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        check("autostart: an app that is not installed cannot be chosen", api("/api/autostart?id=0x71", post=True)["ok"] is False)
        job("/api/install?repo=0&id=0x71")
        open(boot, "w").close()
        check("autostart: nothing is opened without a choice", start(8) == "" and state()["autostart"] == "0x00000000")
        ok = api("/api/autostart?id=0x71", post=True)["ok"]
        check("autostart: an installed app can be chosen, for the next start", ok and state()["autostart"] == "0x00000071" and open(asked).read() == "")
        check("start at boot: on with the choice, one line in [Common] and nothing else changed", common().count(line) == 1 and
              text().replace(line + "\r\r\n", "") == shipped.decode("utf-16"), common()[-300:])
        got = start(12)
        check("autostart: the app manager is asked to open it", got == "3 0x00000071 -" and state()["autostart"] == "0x00000071", got)
        time.sleep(0.5)
        check("autostart: a mark is there while the unit has just been asked", os.path.isfile(mark))
        check("autostart: a unit that went down right after gets one start without it", start(8) == "" and "goes without" in log() and not os.path.exists(mark))
        check("autostart: and the next one with it again", start(12) == "3 0x00000071 -")
        os.remove(mark)
        check("autostart: not by a service the Store started itself", start(8, "--by-store") == "")
        os.remove(boot)
        check("autostart: not by one that starts later", start(8) == "")
        os.remove(asked)
        job("/api/uninstall?id=0x71")
        check("autostart: removing the app ends it", state()["autostart"] == "0x00000000" and not os.path.exists(os.path.join(data, "autostart")))
        check("start at boot: off with it, and the manifest is the shipped one again", open(manifest, "rb").read() == shipped)

        job("/api/install?repo=0&id=0x71")
        with open(manifest, "rb"):                      # in use: it cannot be changed
            r = api("/api/autostart?id=0x71", post=True)
        check("start at boot: no choice without it", r["ok"] is False and state()["autostart"] == "0x00000000" and
              not os.path.exists(os.path.join(data, "autostart")) and open(manifest, "rb").read() == shipped, r)

        # an update that waits for the start of the service, with a manifest that names no service
        new = store_package(os.path.join(WORK, "next"), SVC_NEXT, store_version() + 1000, b"NEW", certs)
        for chosen in (True, False):
            api("/api/autostart?id=" + ("0x71" if chosen else "0"), post=True)
            stop_services()
            time.sleep(0.4)
            shutil.copy(SVC, os.path.join(app, "SPAppstoreService.exe"))
            shutil.copytree(new, os.path.join(data, "update", "app"))
            open(os.path.join(data, "update", "ready"), "w").write("9")
            subprocess.Popen(cmd, **QUIET)
            end = time.time() + 30
            while time.time() < end and (os.path.exists(os.path.join(data, "update")) or not state()["version"].endswith("-next")):
                time.sleep(0.2)
            s = state()
            check("start at boot: an update keeps it %s" % ("on" if chosen else "off"), s["version"].endswith("-next") and not s["update"]["pending"] and
                  common().count("ServiceProcessName") == chosen and "= %d" % (store_version() + 1000) in common(), (s["version"], s["update"], common()[-300:]))

        # from 1.1.2 or before, whose manifest always had the line
        stop_services()
        time.sleep(0.4)
        shutil.copy(os.path.join(store_package(os.path.join(WORK, "before"), SVC, store_version(), b"x", certs, boot=True), "ManifestFile.ini"), manifest)
        had = "ServiceProcessName1" in common()
        subprocess.Popen(cmd, **QUIET)
        state()
        check("start at boot: a manifest of an earlier version loses the line", had and "Service" not in common().replace("SPAppstoreService", "") and
              text().count("[TTSName") == shipped.decode("utf-16").count("[TTSName"), common()[-300:])
    finally:
        stop_services()
        time.sleep(0.5)
