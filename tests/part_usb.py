"""Apps from VBFs on a USB stick, and going back to the version before."""
import importlib.util
import struct
from harness import *
from part_arbiter import Arbiter

spec = importlib.util.spec_from_file_location("deploy_vbf", os.path.join(APP, "tools", "deploy-vbf.py"))
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
ID = 0x61
PNG = b"\x89PNG\r\n\x1a\n"


def program(cpu=0x1C2):
    """the start of a program for the unit"""
    return b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0" + struct.pack("<H", cpu) + os.urandom(3000)


def app_folder(name, pid, number, shown="", exe=None, title=None):
    d = make_pkg(os.path.join(WORK, "app-" + name), pid, title or name, number, {"Hello.exe": exe or program()})
    for f in ("icon.png", "tile_icon.png", "app_pane.png"):
        open(os.path.join(d, f), "wb").write(PNG + (f + name).encode())
    m = os.path.join(d, "ManifestFile.ini")
    text = re.sub(r'BuildVersion *=.*', "", open(m, "rb").read().decode("utf-16"))
    text = text.replace("[Framework]", '[Framework]\r\nBuildVersion = "v%s"' % shown) if shown else text
    if shown and "[Framework]" not in text:
        text += '\r\n[Framework]\r\nBuildVersion = "v%s"\r\n' % shown
    open(m, "wb").write(text.encode("utf-16"))
    return d


def vbf(folder, to, *more):
    out = os.path.join(WORK, "made")
    shutil.rmtree(out, ignore_errors=True)
    subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", folder, out] + list(more), **QUIET)
    shutil.copy(os.path.join(out, os.listdir(out)[0]), to)
    return to


def look(how=""):
    was = state()["usb"]["look"]
    r = api("/api/usb/look" + how, post=True)
    if not r["ok"]:
        raise RuntimeError(r["error"])
    end = time.time() + 20
    while time.time() < end:
        u = api("/api/state")["usb"]
        if not u["looking"] and u["look"] != was:
            return u
        time.sleep(0.05)
    raise RuntimeError("the look at the stick did not end")


def enter(name):
    u = look()
    return look("?look=%d&open=%d" % (u["look"], u["folders"].index(name)))


def entry(u, file):
    return [f for f in u["files"] if f["file"] == file][0]


def install(file, more=""):
    u = look()
    r = api("/api/usb/install?look=%d&n=%d%s" % (u["look"], entry(u, file)["n"], more), post=True)
    s = wait_job()
    return s if r["ok"] else dict(s, job=dict(s["job"], error=r["error"]))


def raw_vbf(files):
    """a VBF of these (path from the root of HDD3, bytes)"""
    return deploy.build([("HDD3\\", files)], "31667039", "AA")


def run(certs):
    one = app_folder("Radio", ID, 100, "1.0")
    two = app_folder("Radio2", ID, 200, "2.0-beta", title="Radio")
    other = app_folder("Compass", ID, 300)
    for live in (False, True):
        tag = "usb, live: " if live else "usb: "
        root, _ = make_unit("unit-live" if live else "unit", certs)
        arb = Arbiter(root) if live else None
        svc = start_service(root)
        folder = os.path.join(root, "HDD3", "Qt", "0x%08X" % ID)
        same = lambda d: tree_hash(os.path.join(folder, "app")) == tree_hash(d)
        mine = os.path.join(folder, "data", "mine")
        kept = os.path.join(root, "HDD3", "homebrew", "Store", "previous")
        try:
            state()
            if not live:
                u = look()
                check(tag + "without a stick there is nothing", not u["stick"] and u["files"] == [], u)
            stick = os.path.join(root, "UH1")
            os.makedirs(os.path.join(stick, "folder"))
            vbf(one, os.path.join(stick, "a file.VBF"))
            vbf(two, os.path.join(stick, "two.vbf"))
            open(os.path.join(stick, "notes.txt"), "w").write("x")
            open(os.path.join(stick, "._two.vbf"), "w").write("x")
            u = look()
            f = entry(u, "a file.VBF")
            check(tag + "the stick's VBFs are listed with name, version and ID", u["stick"] and len(u["files"]) == 2 and
                  (f["name"], f["version"], f["versionCode"], f["id"], f["state"]) == ("Radio", "1.0", 100, "0x%08X" % ID, "available"), u)
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (API_PORT, f["icon"])) as r:
                check(tag + "and with their picture", r.read() == PNG + b"icon.pngRadio")
            s = install("a file.VBF")
            check(tag + "an app is installed from it", s["job"]["error"] == "" and s["job"]["live"] == live and same(one) and
                  [(i["name"], i["version"], i["versionCode"], i["repoLabel"], i["previous"]) for i in s["installed"]] == [("Radio", "1.0", 100, "USB stick", None)], (s["job"], s["installed"]))
            open(mine, "w").write("saved")
            check(tag + "a newer one is an update", entry(look(), "two.vbf")["state"] == "update")
            s = install("two.vbf")
            check(tag + "the update goes in, and the version before is kept", s["job"]["error"] == "" and same(two) and
                  s["installed"][0]["version"] == "2.0-beta" and s["installed"][0]["previous"] == {"versionCode": 100, "version": "1.0"}, (s["job"], s["installed"]))
            open(mine, "w").write("saved")
            s = job("/api/previous?id=0x%08X" % ID)
            check(tag + "it can be gone back to, once, and the data stays", s["job"]["error"] == "" and s["job"]["live"] == live and same(one) and os.path.isfile(mine) and
                  (s["installed"][0]["version"], s["installed"][0]["previous"]) == ("1.0", None) and os.listdir(kept) == [], (s["job"], s["installed"], os.listdir(kept)))
            r = api("/api/previous?id=0x%08X" % ID, post=True)
            check(tag + "with nothing kept it says so", not r["ok"] and "Nothing is kept" in r["error"], r)

            if live:
                arb.act = "roll back"
                before = tree_hash(os.path.join(folder, "app"))
                s = install("two.vbf")
                check(tag + "where the unit rolls back it is done the old way", s["job"]["error"] == "" and same(two) and not s["job"]["live"] and before != tree_hash(os.path.join(folder, "app")), s["job"])
                continue

            # --- folders
            deep = os.path.join(stick, "folder", "B\u00fccher")
            os.makedirs(deep)
            for d in ("System Volume Information", "$RECYCLE.BIN", ".hidden", "Another", "zoo"):
                os.makedirs(os.path.join(stick, d))
            shutil.copy(os.path.join(stick, "two.vbf"), os.path.join(deep, "deep.vbf"))
            u = look()
            check(tag + "the folders are listed in order, without the PC's own", (u["dir"], u["folders"]) == ("", ["Another", "folder", "zoo"]) and [f["file"] for f in u["files"]] == ["a file.VBF", "two.vbf"], u)
            enter("zoo")                                         # nothing in it: read faster than the clock ticks that the looks are numbered by
            quick = []
            for _ in range(40):
                api("/api/usb/look", post=True)
                while True:
                    u = api("/api/state")["usb"]
                    if not u["looking"]:
                        break
                quick.append(u["look"])
            check(tag + "every look has a number of its own", len(set(quick)) == len(quick), quick)
            look("?up=1")
            u = look()
            u = enter("folder")
            check(tag + "a folder is opened", (u["dir"], u["folders"], u["files"]) == ("folder", ["B\u00fccher"], []), u)
            u = enter("B\u00fccher")
            check(tag + "and one in it", (u["dir"], u["folders"], [f["file"] for f in u["files"]]) == ("folder\\B\u00fccher", [], ["deep.vbf"]), u)
            s = install("deep.vbf")
            check(tag + "an app is installed from there, and the folder stays open", s["job"]["error"] == "" and same(two) and s["usb"]["dir"] == "folder\\B\u00fccher", s["job"])
            job("/api/previous?id=0x%08X" % ID)
            open(mine, "w").write("saved")
            r = api("/api/usb/look?look=%d&open=5" % u["look"], post=True)
            check(tag + "a folder that is not listed is refused", not r["ok"], r)
            up = [look("?up=1")["dir"] for _ in range(3)]
            check(tag + "back goes up to the top, and stays there", up == ["folder", "", ""], up)
            enter("zoo")
            os.rmdir(os.path.join(stick, "zoo"))
            u = look()
            check(tag + "a folder that is gone brings the top back", u["dir"] == "" and len(u["files"]) == 2, u)

            # --- another app, damage, and what is no app
            vbf(other, os.path.join(stick, "other.vbf"))
            f = entry(look(), "other.vbf")
            check(tag + "another app with the ID is a conflict; without a version for people its number is shown", (f["state"], f["conflict"], f["version"]) == ("conflict", "Radio", "300"), f)
            s = install("other.vbf")
            check(tag + "it is refused without the user's word", "has the same ID" in s["job"]["error"] and same(one), s["job"])
            good = open(os.path.join(stick, "two.vbf"), "rb").read()

            def bad(name, data, expect, listed):
                open(os.path.join(stick, name), "wb").write(data)
                f = entry(look(), name)
                s = install(name)
                why = f["problem"] if listed else s["job"]["error"]
                check(tag + "refused: " + name[:-4], expect in why and s["job"]["error"] != "" and (f["state"] == "bad") == listed and same(one) and os.path.isfile(mine) and
                      [i["version"] for i in s["installed"]] == ["1.0"] and s["installed"][0]["previous"] is None, (f, s["job"]))
                os.remove(os.path.join(stick, name))
            flip = bytearray(good); flip[-20] ^= 1
            bad("a damaged end.vbf", bytes(flip), "damaged", False)
            at = good.index(b"file_checksum = 0x") + 18
            bad("a wrong checksum of the whole.vbf", good[:at] + (b"0" if good[at:at + 1] != b"0" else b"1") + good[at + 1:], "does not match its checksum", False)
            bad("cut off.vbf", good[:-5000], "damaged", True)
            bad("cut off at the start.vbf", good[:600], "", True)
            bad("empty.vbf", b"", "does not install an app", True)
            bad("not a vbf.vbf", os.urandom(5000), "does not install an app", True)
            bad("firmware.vbf", raw_vbf([("Windows\\nk.exe", b"x" * 99)]), "does not install an app", True)
            m = open(os.path.join(two, "ManifestFile.ini"), "rb").read()
            place = "Qt\\0x%08X\\app\\"
            bad("two apps.vbf", raw_vbf([(place % ID + "ManifestFile.ini", m), (place % 0x62 + "x", b"x")]), "more than one app", True)
            bad("another ID.vbf", raw_vbf([(place % 0x62 + "ManifestFile.ini", m)]), "does not have the ID", True)
            bad("no manifest.vbf", raw_vbf([(place % ID + "Hello.exe", program())]), "no ManifestFile.ini", True)
            bad("no program.vbf", raw_vbf([(place % ID + "ManifestFile.ini", m)]), "does not contain the program", False)
            for name, exe in (("a program for a PC.vbf", program(0x8664)), ("no real program.vbf", os.urandom(500))):
                bad(name, raw_vbf([(place % ID + "ManifestFile.ini", m), (place % ID + "Hello.exe", exe)]), "not made for this unit", False)
            u = look()
            shutil.move(os.path.join(stick, "two.vbf"), os.path.join(WORK, "two.vbf"))
            api("/api/usb/install?look=%d&n=%d" % (u["look"], entry(u, "two.vbf")["n"]), post=True)
            s = wait_job()
            check(tag + "a stick that was taken out is reported, and costs nothing", "taken out" in s["job"]["error"] and same(one), s["job"])
            look()
            r = api("/api/usb/install?look=%d&n=0" % u["look"], post=True)
            check(tag + "a choice from an old list is refused", not r["ok"] and "has changed" in r["error"], r)
            shutil.move(os.path.join(WORK, "two.vbf"), os.path.join(stick, "two.vbf"))

            foreign = os.path.join(root, "HDD3", "Qt", "0x00000063")
            os.makedirs(foreign)
            vbf(app_folder("Factory", 0x63, 1), os.path.join(stick, "factory.vbf"))
            check(tag + "an app the Store did not install is left alone", entry(look(), "factory.vbf")["state"] == "foreign" and
                  "left alone" in install("factory.vbf")["job"]["error"] and os.listdir(foreign) == [])

            handle = hold(os.path.join(folder, "app", "Hello.exe"))       # the app is open
            s = install("two.vbf")
            handle.close()
            check(tag + "an app that is in use stays as it was", s["job"]["error"] != "" and same(one) and s["installed"][0]["previous"] is None and os.listdir(kept) == [], (s["job"], s["installed"]))
            s = install("other.vbf", "&replace=1")
            check(tag + "with the user's word the other app takes the place", s["job"]["error"] == "" and same(other) and s["installed"][0]["name"] == "Compass" and not os.path.exists(mine), s)
            vbf(app_folder("Again", ID, 400, title="Compass"), os.path.join(stick, "again.vbf"))
            s = install("again.vbf")
            had = os.listdir(kept)
            s = job("/api/uninstall?id=0x%08X" % ID)
            check(tag + "uninstalling takes the kept version with it", len(had) == 2 and os.listdir(kept) == [] and s["installed"] == [], (had, s["installed"]))
            left = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "tmp", "left")      # much to clear away first: that gives the time to call it off
            os.makedirs(left)
            for i in range(3000):
                open(os.path.join(left, str(i)), "w").close()
            u = look()
            api("/api/usb/install?look=%d&n=%d" % (u["look"], entry(u, "again.vbf")["n"]), post=True)
            took = api("/api/cancel", post=True)["ok"]
            s = wait_job()
            check(tag + "one that is called off before it is read is not installed", not took or (s["job"]["error"].startswith("Cancelled") and s["installed"] == []), (took, s["job"], s["installed"]))
        finally:
            svc.terminate(); svc.wait()
