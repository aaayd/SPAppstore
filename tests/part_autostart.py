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

    subprocess.Popen(cmd, **QUIET)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        check("autostart: an app that is not installed cannot be chosen", api("/api/autostart?id=0x71", post=True)["ok"] is False)
        job("/api/install?repo=0&id=0x71")
        open(boot, "w").close()
        check("autostart: nothing is opened without a choice", start(8) == "" and state()["autostart"] == "0x00000000")
        ok = api("/api/autostart?id=0x71", post=True)["ok"]
        check("autostart: an installed app can be chosen, for the next start", ok and state()["autostart"] == "0x00000071" and open(asked).read() == "")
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
    finally:
        stop_services()
        time.sleep(0.5)
