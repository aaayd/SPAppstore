"""Two different apps with the same PackageID, from two repositories: the one is not an update of the other."""
from harness import *
from part_arbiter import Arbiter

ID = 0x51


def run(certs):
    urls, pkgs = [], {}
    for name, port, version in (("Radio", WEB_PORT, 100), ("Compass", CLEAN_PORT, 200)):
        repo = os.path.join(WORK, "repo-" + name)
        pkgs[name] = make_pkg(os.path.join(WORK, "app-" + name), ID, name, version)
        subprocess.check_call(REPO_TOOL + ["init", repo, "--name", name + " repo"], **QUIET)
        subprocess.check_call(REPO_TOOL + ["add", repo, pkgs[name], "--version", "1.0"], **QUIET)
        serve_repo(repo, port, certs)
        urls.append("https://localhost:%d/spappstore.json" % port)
    index = [os.path.join(WORK, "repo-" + n, "spappstore.json") for n in ("Radio", "Compass")]

    def rename(which, name):
        i = json.load(open(index[which], encoding="utf-8"))
        i["apps"][0]["name"] = name
        json.dump(i, open(index[which], "w", encoding="utf-8"))

    def app(s, repo):
        return [a for a in s["apps"] if a["repo"] == repo][0]

    for live in (False, True):
        tag = "conflicts, live: " if live else "conflicts: "
        root, _ = make_unit("unit-live" if live else "unit", certs)
        arb = Arbiter(root) if live else None
        svc = start_service(root)
        folder = os.path.join(root, "HDD3", "Qt", "0x%08X" % ID)
        same = lambda name: tree_hash(os.path.join(folder, "app")) == tree_hash(pkgs[name])
        mine = os.path.join(folder, "data", "mine")
        icon = os.path.join(root, "SD", "Qt", "APPICON", "0x%08X001.png" % ID)
        install = lambda repo, more="": job("/api/install?repo=%d&id=0x%08X%s" % (repo, ID, more))
        try:
            state()
            for u in urls:
                add_repo(u)
            s = job("/api/refresh")
            check(tag + "with neither installed both can be", [a["state"] for a in s["apps"]] == ["available"] * 2, s["apps"])
            s = install(0)
            open(mine, "w").write("of the radio")
            api("/api/autostart?id=0x%08X" % ID, post=True)
            a = app(s, 1)
            check(tag + "the other app is no update, though its number is higher", s["job"]["error"] == "" and app(s, 0)["state"] == "installed" and
                  (a["state"], a["conflict"]) == ("conflict", "Radio"), (s["job"], s["apps"]))
            s = install(1)
            check(tag + "without the user's word it is refused, and says why", "Radio has the same ID" in s["job"]["error"] and same("Radio") and os.path.isfile(mine), s["job"])

            if not live:
                rename(1, "radio")
                s = job("/api/refresh")
                check(tag + "the same app in another repository is an update", app(s, 1)["state"] == "update" and app(s, 1)["conflict"] == "", s["apps"])
                rename(1, "Compass")
                rename(0, "Radio Plus")
                s = job("/api/refresh")
                check(tag + "an app that is renamed in its repository stays the same app", app(s, 0)["state"] == "installed" and app(s, 1)["state"] == "conflict", s["apps"])
                rename(0, "Radio")
                pkg = os.path.join(WORK, "repo-Compass", "packages", "0x%08X-1.0.zip" % ID)
                good = open(pkg, "rb").read()
                open(pkg, "wb").write(good[:-1] + b"x")
                job("/api/refresh")
                s = install(1, "&replace=1")
                check(tag + "a bad download costs nothing: the installed app is still there", s["job"]["error"] != "" and same("Radio") and os.path.isfile(mine) and
                      [i["name"] for i in s["installed"]] == ["Radio"], (s["job"], s["installed"]))
                open(pkg, "wb").write(good)

            s = install(1, "&replace=1")
            check(tag + "with it, the new app takes the place", s["job"]["error"] == "" and same("Compass") and s["job"]["live"] == live and
                  [(i["name"], i["version"], i["versionCode"]) for i in s["installed"]] == [("Compass", "1.0", 200)], (s["job"], s["installed"]))
            check(tag + "nothing of the old one stays: its data, its icon, that it starts with the car", os.path.isdir(os.path.dirname(mine)) and not os.path.exists(mine) and
                  file_hash(icon) == file_hash(os.path.join(pkgs["Compass"], "app_pane.png")) and int(s["autostart"], 16) == 0, s["autostart"])
            check(tag + "and now it is the other way round", app(s, 1)["state"] == "installed" and (app(s, 0)["state"], app(s, 0)["conflict"]) == ("conflict", "Compass"), s["apps"])
            if live:
                check(tag + "the unit removed the one and installed the other", [k[0] for k in arb.asked] == [1, 2, 1], arb.asked)
                arb.act = "refuse"
                open(mine, "w").write("of the compass")
                s = install(0, "&replace=1")
                check(tag + "where the unit does neither, it is done the old way", s["job"]["error"] == "" and same("Radio") and not s["job"]["live"] and s["restartNeeded"] and
                      not os.path.exists(mine) and [i["name"] for i in s["installed"]] == ["Radio"], (s["job"], s["installed"]))
        finally:
            svc.terminate(); svc.wait()
