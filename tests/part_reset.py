"""The factory reset of Homebrew: all apps that it installed, their logs, and then Homebrew itself. What matters most is what happens when
it does not get to the end: Homebrew and its list of apps have to be there for as long as one app is."""
from harness import *
from part_arbiter import Arbiter

IDS = (0x61, 0x62, 0x63)
FOREIGN = "0x00000099"


def run(certs):
    repo = os.path.join(WORK, "repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "A repo"], **QUIET)
    for n in IDS:
        subprocess.check_call(REPO_TOOL + ["add", repo, make_pkg(os.path.join(WORK, "app-%x" % n), n, "App %x" % n, 1)], **QUIET)
    serve_repo(repo, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "ihu-manifest.py"), os.path.join(APP, "app.conf"), os.path.join(app, "ManifestFile.ini")], **QUIET)
    own, qt, logs = os.path.dirname(app), os.path.join(root, "HDD3", "Qt"), os.path.join(root, "HDD3", "homebrew", "logs")
    other = os.path.join(qt, FOREIGN)                       # an app that came another way
    os.makedirs(os.path.join(other, "app"))
    open(os.path.join(other, "app", "theirs.exe"), "wb").write(b"theirs")
    theirs = tree_hash(other)
    arb = Arbiter(root)
    name = lambda n: "0x%08X" % n
    folder = lambda n: os.path.join(qt, name(n))
    icons = lambda n: [p for p in (os.path.join(root, "SD", "Qt", k, name(n) + "001.png") for k in ("APPICON", "OTAICON")) if os.path.exists(p)]
    listed = lambda s: [int(i["id"], 16) for i in s["installed"]]
    there = lambda: [n for n in IDS if os.path.exists(folder(n))]
    svc = start_service(root)

    def stop():
        svc.terminate()
        svc.wait()

    def running(*names):
        open(os.path.join(root, "running"), "w").write("\n".join(names))

    def until(what, limit=40):
        end = time.time() + limit
        while not what() and time.time() < end:
            time.sleep(0.05)
        return what()
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        for n in IDS:
            s = job("/api/install?repo=0&id=" + name(n))
            open(os.path.join(folder(n), "data", "mine"), "w").write("saved")
        check("reset: three apps are installed, and the service can do it", listed(s) == list(IDS) and s["canReset"], (s["installed"], s["job"]))
        api("/api/autostart?id=" + name(0x62), post=True)
        check("reset: one of them starts with the car", state()["autostart"] == name(0x62), state()["autostart"])

        # --- one that is open: nothing is begun
        running("Hello.exe")
        before, was = len(arb.asked), [tree_hash(folder(n)) for n in IDS]
        r = api("/api/reset", post=True)
        check("reset: while an app is open nothing is removed, and it says where to see which", not r["ok"] and "still open" in r["error"] and len(arb.asked) == before and
              [tree_hash(folder(n)) for n in IDS] == was and listed(state()) == list(IDS), r)
        running()

        # --- the second one cannot be removed: the unit refuses, and one of its files is in use
        plain = arb.act
        held = hold(os.path.join(folder(0x62), "app", "Hello.exe"))
        real = arb.asked

        class Asked(list):                                  # the unit takes the first, and refuses from then on
            def append(self, one):
                list.append(self, one)
                arb.act = "refuse" if one[1] == name(0x62) else plain
        arb.asked = Asked(real)
        s = job("/api/reset")
        check("reset: one app cannot be removed: it stops there, says so, and Homebrew stays", "Not every app" in s["job"]["error"] and "Homebrew is still here" in s["job"]["error"] and
              not s["job"]["running"] and os.path.isdir(app) and (2, "0x000000C1", True) not in arb.asked, (s["job"], arb.asked[before:]))
        check("reset: the one before is gone with its data, and those that are left are still listed, and can be removed", listed(s) == [0x62, 0x63] and there() == [0x62, 0x63] and not icons(0x61), (listed(s), there()))
        check("reset: and it asked for no more than that", [a[1] for a in arb.asked[before:]] == [name(0x61), name(0x62)], arb.asked[before:])
        check("reset: the app that was to start with the car still does", s["autostart"] == name(0x62), s["autostart"])
        held.close()

        # --- the power goes after the next one
        arb.asked, arb.act = list(arb.asked), plain

        class Power(list):                                  # the second request is the last thing that happens
            def append(self, one):
                list.append(self, one)
                if one[1] == name(0x63):
                    arb.act = "refuse"
                    svc.kill()
        arb.asked = Power(arb.asked)
        api("/api/reset", post=True)
        svc.wait(60)
        arb.asked, arb.act = list(arb.asked), plain
        svc = start_service(root)
        s = state()
        check("reset: the power goes in the middle: Homebrew is back and knows the one that is left", listed(s) == [0x63] and there() == [0x63] and s["job"]["error"] == "" and not s["stayed"], (listed(s), there(), s["job"]))

        # --- and then all of it
        for path, text in (("App 63/view.log", "x"), ("gone/view.log", "y")):
            os.makedirs(os.path.dirname(os.path.join(logs, path)), exist_ok=True)
            open(os.path.join(logs, path), "w").write(text)
        before, arb.on_self = len(arb.asked), stop          # the unit ends Homebrew's service
        api("/api/reset", post=True)
        check("reset: asked for again it removes the last app, and then Homebrew", until(lambda: not os.path.exists(own) and not os.path.exists(own + "_del")) and [a[:2] for a in arb.asked[before:]] == [(2, name(0x63)), (2, "0x000000C1")] and
              there() == [], (arb.asked[before:], there(), os.path.exists(own)))
        rest = [os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs]
        check("reset: no icon, log or work folder is left, but for Homebrew's own log of this last run, which is open until the end", not any(icons(n) for n in IDS + (0xC1,)) and
              not [f for f in rest if "logs" in f.split(os.sep) and "Homebrew" not in f.split(os.sep)] and not os.path.exists(os.path.join(root, "HDD3", "homebrew", "Store")), rest)
        check("reset: an app that Homebrew did not install is left alone", tree_hash(other) == theirs, rest)
    finally:
        if svc.poll() is None:
            stop()
