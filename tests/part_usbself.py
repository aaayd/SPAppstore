"""The Store itself from a VBF on a USB stick, going back to the version before, and doing so by itself."""
from harness import *
from part_usb import entry, install, look, program, vbf


def run(certs):
    """Homebrew's own VBF, in both its shapes"""
    code = store_version()
    root, app = make_unit("unit-self", certs)
    store_package(app, SVC, code, b"OLD", certs)
    stick = os.path.join(root, "UH1")
    os.makedirs(stick)
    arm = lambda d: open(os.path.join(d, "SPAppstore.exe"), "wb").write(program() + b"NEW") and d
    newer = arm(store_package(os.path.join(WORK, "store-next"), SVC_NEXT, code + 1000, b"NEW", certs))
    vbf(newer, os.path.join(stick, "whole.vbf"))
    vbf(newer, os.path.join(stick, "update.vbf"), "--update")
    vbf(arm(store_package(os.path.join(WORK, "store-same"), SVC, code, b"SAME", certs)), os.path.join(stick, "same.vbf"))
    broken = arm(store_package(os.path.join(WORK, "store-broken"), SVC_NEXT, code + 1000, b"NEW", certs))
    os.remove(os.path.join(broken, "qml", "main.qml"))
    vbf(broken, os.path.join(stick, "broken.vbf"))
    data = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data")
    original = tree_hash(app)
    subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)], **QUIET)

    def until(what, limit=40):
        end = time.time() + limit
        s = None
        while time.time() < end:
            try:
                s = api("/api/state")
                if what(s):
                    return s
            except OSError:
                pass
            time.sleep(0.2)
        return s
    try:
        old = state()["version"]
        u = look()
        check("usb, the Store: its VBFs are listed, both shapes, as an update", [(entry(u, f)["state"], entry(u, f)["self"], entry(u, f)["name"]) for f in ("whole.vbf", "update.vbf")] ==
              [("update", True, "Homebrew")] * 2 and entry(u, "same.vbf")["state"] == "installed", u)
        check("usb, the Store: one without its screen is refused", "screen" in install("broken.vbf")["job"]["error"] and tree_hash(app) == original)
        check("usb, the Store: the version it has is not installed again", "installed already" in install("same.vbf")["job"]["error"] and tree_hash(app) == original)
        for file in ("whole.vbf", "update.vbf"):
            tag = "usb, the Store, %s: " % file[:-4]
            u = look()
            api("/api/usb/install?look=%d&n=%d" % (u["look"], entry(u, file)["n"]), post=True)
            s = until(lambda s: s["version"] != old and not s["job"]["running"])
            check(tag + "installed, by the same way as a download", s["version"] == old + "-next" and tree_hash(app).items() >= tree_hash(newer).items(), s)
            check(tag + "the version before is kept", s["update"]["previous"] == {"versionCode": code, "version": old}, s["update"])
            check(tag + "it is on trial until the screen shows", os.path.isfile(os.path.join(data, "trial")))
            if file == "whole.vbf":
                api("/api/previous?id=0x000000C1", post=True)
                s = until(lambda s: s["version"] == old and not s["job"]["running"])
                check(tag + "and gone back to", s["version"] == old and tree_hash(app) == original and s["update"]["previous"] is None and not os.path.exists(os.path.join(data, "trial")), (s["version"], s["update"]))
        # its screen never comes up: opened three times (view/main.cpp counts)
        opens = os.path.join(data, "trial-opens")
        open(opens, "w").write("11")
        api("/api/shown", post=True)
        check("trial: a screen that does come up ends the counting", not os.path.exists(opens))
        open(os.path.join(data, "trial"), "w").write(str(code + 1000))
        stop_services()
        time.sleep(1)
        subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)], **QUIET)
        state()
        open(opens, "w").write("111")
        s = until(lambda s: s["version"] == old and not s["job"]["running"], 90)
        check("trial: a screen that never comes up brings the version before back by itself", s["version"] == old and tree_hash(app) == original, s["version"])
    finally:
        stop_services()
