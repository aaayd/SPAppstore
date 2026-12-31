"""Homebrew was removed and installed again: its apps are still on the unit, and the record of them is gone."""
from harness import *
from part_arbiter import Arbiter
from part_usb import entry, look, vbf

ID, STICK_ID = 0x50, 0x57           # 0x50 is the first that can be taken over
# what must stay as it is, though it lies in the folder of an app that the repository has
OTHERS = {0x4F: "an ID as the factory apps have",
          0x52: "another name", 0x53: "another program", 0x54: "no manifest", 0x55: "a manifest that cannot be read", 0x56: "the ID of another app in its manifest"}


def manifest(folder, change=None):
    path = os.path.join(folder, "ManifestFile.ini")
    text = open(path, "rb").read().decode("utf-16")
    if change:
        new = change(text)
        assert new != text
        open(path, "wb").write(new.encode("utf-16"))


def run(certs):
    repo = os.path.join(WORK, "repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Apps"], **QUIET)
    pkgs = {}
    for pid, version in [(ID, 1), (ID, 2), (STICK_ID, 1), (STICK_ID, 2)] + [(p, 2) for p in OTHERS]:
        pkgs[pid, version] = make_pkg(os.path.join(WORK, "app-%x-%d" % (pid, version)), pid, "Player %x" % pid, version, {"Hello.exe": program()})
        if version == 2 and pid != STICK_ID:
            subprocess.check_call(REPO_TOOL + ["add", repo, pkgs[pid, version], "--version", "2.0"], **QUIET)
    serve_repo(repo, WEB_PORT, certs)
    package = os.path.join(repo, "packages", "0x%08X-2.0.zip" % ID)
    good = open(package, "rb").read()

    for live in (False, True):
        tag = "lost, live: " if live else "lost: "
        root, store = make_unit("unit-live" if live else "unit", certs)
        arb = Arbiter(root) if live else None
        qt = os.path.join(root, "HDD3", "Qt")
        place = lambda pid: os.path.join(qt, "0x%08X" % pid)
        same = lambda pid, version: tree_hash(os.path.join(place(pid), "app")) == tree_hash(pkgs[pid, version])
        app = lambda s, pid: [a for a in s["apps"] if int(a["id"], 16) == pid][0]
        install = lambda pid, more="": job("/api/install?repo=0&id=0x%08X%s" % (pid, more))
        for pid in (ID, STICK_ID):                    # put there by a Homebrew that is gone
            shutil.copytree(pkgs[pid, 1], os.path.join(place(pid), "app"))
            os.makedirs(os.path.join(place(pid), "data"))
            open(os.path.join(place(pid), "data", "mine"), "w").write("mine")
        mine = lambda pid: open(os.path.join(place(pid), "data", "mine")).read() == "mine"
        for pid in OTHERS:
            shutil.copytree(pkgs[pid, 2], os.path.join(place(pid), "app"))
        there = lambda pid: os.path.join(place(pid), "app")
        manifest(there(0x52), lambda t: t.replace("Player 52", "Radio"))
        manifest(there(0x53), lambda t: t.replace("Hello.exe", "Radio.exe"))
        os.remove(os.path.join(there(0x54), "ManifestFile.ini"))
        open(os.path.join(there(0x55), "ManifestFile.ini"), "wb").write(os.urandom(3000))
        manifest(there(0x56), lambda t: t.replace("0x00000056", "0x00000099"))
        before = {pid: tree_hash(place(pid)) for pid in OTHERS}

        svc = start_service(root)
        try:
            state()
            add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
            s = job("/api/refresh")
            check(tag + "an app whose record is gone is known again, with its version", (app(s, ID)["state"], app(s, ID)["installedVersion"]) == ("lost", "1") and s["installed"] == [], app(s, ID))
            s = install(ID)
            check(tag + "without the user's word nothing is done to it", "no record of it" in s["job"]["error"] and same(ID, 1) and mine(ID) and s["installed"] == [], s["job"])
            api("/api/queue?apps=0:0x%08X" % ID, post=True)
            end = time.time() + 30
            while time.time() < end and not (state()["queue"] and state()["queue"][0]["state"] == "failed"):
                time.sleep(0.2)
            s = state()
            check(tag + "nor when several are installed one after the other", s["queue"][0]["state"] == "failed" and same(ID, 1) and s["installed"] == [], s["queue"])
            open(package, "wb").write(good[:-1] + b"x")
            s = install(ID, "&replace=1")
            check(tag + "a bad download costs nothing", s["job"]["error"] != "" and same(ID, 1) and mine(ID) and s["installed"] == [], s["job"])
            open(package, "wb").write(good)
            s = install(ID, "&replace=1")
            check(tag + "with it the app is taken over, and its data stays", s["job"]["error"] == "" and s["job"]["live"] == live and same(ID, 2) and mine(ID) and app(s, ID)["state"] == "installed" and
                  [(i["name"], i["version"], i["versionCode"], i["previous"]) for i in s["installed"]] == [("Player 50", "2.0", 2, None)], (s["job"], s["installed"]))
            if live:
                check(tag + "the unit's own app manager did it", arb.asked[-1][:2] == (1, "0x%08X" % ID) or arb.asked[-1][:2] == (0, "0x%08X" % ID), arb.asked)
            running = os.path.join(root, "running")
            open(running, "w").write("Hello.exe\n")       # still on another tile
            r = api("/api/uninstall?id=0x%08X" % ID, post=True)
            check(tag + "while its screen is open uninstall waits, and the files stay", not r["ok"] and "app that is open" in r["error"]
                  and state()["installed"][0].get("inUse") and same(ID, 2) and mine(ID), r)
            open(running, "w").write("Radio.exe\n")
            s = job("/api/uninstall?id=0x%08X" % ID)
            check(tag + "then it can be uninstalled like any other", s["job"]["error"] == "" and not os.path.exists(place(ID)) and app(s, ID)["state"] == "available", s["job"])

            for pid, what in OTHERS.items():
                was = app(s, pid)["state"]
                s = install(pid, "&replace=1")
                check(tag + "with %s it is left alone, whatever the user says" % what, was == ("lost" if pid == 0x53 else "foreign") and "left alone" in s["job"]["error"] and
                      tree_hash(place(pid)) == before[pid] and s["installed"] == [], (was, s["job"]))
                s = job("/api/uninstall?id=0x%08X" % pid)
                check(tag + "and not removed either", s["job"]["error"] != "" and tree_hash(place(pid)) == before[pid], s["job"])

            stick = os.path.join(root, "UH1")
            os.makedirs(stick)
            vbf(pkgs[STICK_ID, 2], os.path.join(stick, "player.vbf"))
            u = look()
            f = entry(u, "player.vbf")
            path = "/api/usb/install?look=%d&n=%d" % (u["look"], f["n"])
            s = job(path)
            check(tag + "from a USB stick: known again, and refused without the user's word", (f["state"], f["installedVersion"]) == ("lost", "1") and "no record of it" in s["job"]["error"] and
                  same(STICK_ID, 1) and mine(STICK_ID), (f, s["job"]))
            s = job(path + "&replace=1")
            check(tag + "from a USB stick: taken over with it", s["job"]["error"] == "" and same(STICK_ID, 2) and mine(STICK_ID) and [i["versionCode"] for i in s["installed"]] == [2], (s["job"], s["installed"]))
        finally:
            svc.terminate(); svc.wait()
        svc = start_service(root)
        try:
            check(tag + "and that is still known after a restart", [int(i["id"], 16) for i in state()["installed"]] == [STICK_ID])
        finally:
            svc.terminate(); svc.wait()
