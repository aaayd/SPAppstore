"""Updating the Store without a restart from a service the unit did not start (one that an earlier
update started), which the unit's app manager cannot close."""
from harness import *
from part_arbiter import Arbiter


def run(certs):
    code = store_version()
    upd = os.path.join(WORK, "update-repo")
    subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", upd, store_package(os.path.join(WORK, "store-next"), SVC_NEXT, code + 1000, b"NEW", certs), "--version", "9.9"], **QUIET)
    serve_repo(upd, UPDATE_PORT, certs)
    old_pkg = store_package(os.path.join(WORK, "store-old"), SVC, code, b"old", certs)

    for tag, refusals in (("taken at once", 0), ("refused, then taken from the new service", 1), ("always refused", 9)):
        root = os.path.join(WORK, "unit-%d" % refusals)
        app = os.path.join(root, STORE_APP)
        exe, view = os.path.join(app, "SPAppstoreService.exe"), os.path.join(app, "SPAppstore.exe")
        shutil.copytree(old_pkg, app)
        os.makedirs(os.path.join(root, "SD"))
        cmd = [exe, "--root", root, "--port", str(API_PORT)]
        arb = Arbiter(root)
        gone = []

        def closing():
            """the app manager cannot close this service: it has to be gone by itself"""
            end = time.time() + 5
            while time.time() < end:
                try:
                    os.rename(exe, exe + ".x")             # fails or not, a running program still answers
                    os.rename(exe + ".x", exe)
                    api("/api/state")
                except OSError:
                    gone.append(True)
                    return
                time.sleep(0.05)
            gone.append(False)
            arb.act = "roll back"
        arb.on_self, arb.done_self = closing, lambda: subprocess.Popen(cmd, **QUIET)
        arb.act = "refuse" if refusals else "install"
        subprocess.Popen(cmd + ["--by-store"], **QUIET)
        try:
            old = state()["version"]
            add_repo("someuser/kept")
            job("/api/refresh")
            api("/api/selfupdate", post=True)
            end, versions = time.time() + 75, []
            while time.time() < end:
                if refusals == 1 and len(arb.asked) == 1:
                    arb.act = "install" if versions and versions[-1] != old else "refuse"
                try:
                    s = api("/api/state")
                    if not versions or versions[-1] != s["version"]:
                        versions.append(s["version"])
                    if s["version"] != old and not s["job"]["running"] and (len(gone) == 1 or (refusals == 9 and len(arb.asked) == 2)):
                        break
                except OSError:
                    pass
                time.sleep(0.05)
            log = open(os.path.join(os.path.dirname(app), "data", "store.log"), errors="replace").read()
            new = s["version"] == old + "-next" and open(view, "rb").read().endswith(b"NEW") and [r["label"] for r in s["repos"]] == ["someuser/kept"]
            if refusals < 9:
                check("hand-over, %s: the service is out of the way in time, by itself" % tag, gone == [True] and "ends now so that its files are free" in log, (gone, arb.asked))
                check("hand-over, %s: the new Store runs and no restart is asked for" % tag, new and not s["restartNeeded"] and not s["update"]["pending"] and
                      arb.asked == [(0, "0x000000C1", True)] * (refusals + 1), (s["version"], s["restartNeeded"], s["update"], arb.asked))
            else:
                check("hand-over, %s: the new Store runs, and a restart is asked for" % tag, new and s["restartNeeded"] and s["job"]["error"] == "", (s["version"], s["job"]))
                time.sleep(6)
                check("hand-over, %s: the new service asks once and no more" % tag, len(arb.asked) == 2, arb.asked)
        finally:
            stop_services()
            time.sleep(0.5)
