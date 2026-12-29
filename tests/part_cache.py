"""A refresh that asks for little: Homebrew's own update first, one connection for all that is on one server, nothing
that is here already. And what is kept on the disk, until the user clears it."""
from harness import *

SOURCE = "https://github.com/someuser/store/releases/latest/download/spappstore.json"
RAW, GIT = "raw.githubusercontent.com", "github.com"


def run(certs):
    web = os.path.join(WORK, "web")

    def entry(n, name, version, **more):
        return dict({"id": "0x%08X" % n, "name": name, "version": str(version), "versionCode": version, "url": "p.zip", "size": 10, "sha256": "%064x" % (n * 1000 + version)}, **more)

    def publish(repo, *apps):
        for branch in ("main", "HEAD"):
            d = os.path.join(web, "ann", repo, branch)
            os.makedirs(d, exist_ok=True)
            json.dump({"format": 1, "name": "About " + repo, "apps": list(apps)}, open(os.path.join(d, "spappstore.json"), "w"))
        d = os.path.join(web, "ann", repo + ".git", "info")
        os.makedirs(d, exist_ok=True)
        pkt = lambda t: b"%04x" % (len(t) + 4) + t
        open(os.path.join(d, "refs"), "wb").write(pkt(b"1" * 40 + b" HEAD\0symref=HEAD:refs/heads/main x\n") + pkt(b"1" * 40 + b" refs/heads/dev\n") + pkt(b"1" * 40 + b" refs/heads/main\n") +
                                                  pkt(b"1" * 40 + b" refs/tags/v1\n") + b"0000")
    names = ["r%d" % i for i in range(6)]
    for i, r in enumerate(names):
        publish(r, entry(0x100 + i, "App %d" % i, 3, versions=[{"version": "2", "versionCode": 2, "url": "o.zip", "size": 9, "sha256": "%064x" % i}]))
    beta = "beta-" + re.search(r"(?m)^VersionName\s*=\s*[\d.]+-?([a-z0-9-]*)", open(os.path.join(APP, "app.conf"), encoding="utf-8").read()).group(1)
    for d in ("", beta):                                  # a build of a beta looks there
        os.makedirs(os.path.join(web, d), exist_ok=True)
        json.dump({"format": 1, "name": "Updates", "apps": [entry(0xC1, "Homebrew", 99999)]}, open(os.path.join(web, d, "spappstore.json"), "w"))
    os.makedirs(os.path.join(web, "api"))
    json.dump({"items": [{"path": "spappstore.json", "repository_info": {"full_name": "ann/" + r}} for r in names]}, open(os.path.join(web, "api", "search"), "w"))
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    open(os.path.join(app, "update-repo.txt"), "w").write(SOURCE + "\n")
    data = os.path.join(app, "..", "data")

    def logged(what):
        """what was asked for while that was done: [(connection, host, path, status)]"""
        at = len(Handler.log)
        s = what()
        return s, [x for x in Handler.log[at:] if "p.zip" not in x[2] and "o.zip" not in x[2]]

    def discover():
        api("/api/discover", post=True)
        end = time.time() + 40
        while api("/api/state")["discover"]["looking"] and time.time() < end:
            time.sleep(0.05)
        return api("/api/state")

    def restart():
        nonlocal svc
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(WEB_PORT))
        return state()

    def tagged():
        """the state, and what one who has it is told"""
        for _ in range(20):                               # the free space is in it, which other parts change just then
            s = api("/api/state")
            again = api("/api/state?have=" + s["tag"])
            if again == {"same": True}:
                break
        return s, again
    of = lambda log, host: [x for x in log if x[1] == host and "/releases/" not in x[2]]
    listed = lambda s: [(a["name"], a["versionCode"], [v["versionCode"] for v in a["versions"]]) for a in s["apps"]]
    svc = start_service(root, "--web", str(WEB_PORT))
    try:
        state()
        s, again = tagged()
        check("state: one who has it already is told so, and nothing else", again == {"same": True}, again)
        check("state: with another tag it comes whole", api("/api/state?have=" + s["tag"][:-1])["version"] == s["version"] and any(api("/api/state?have=")["tag"] == api("/api/state")["tag"] for _ in range(20)))
        api("/api/details?on=1", post=True)
        now = api("/api/state?have=" + s["tag"])
        check("state: once something has changed it comes whole, with a new tag", now.get("details") is True and now["tag"] != s["tag"], now)
        api("/api/details?on=0", post=True)
        state()
        for r in names:
            add_repo("ann/" + r)
        s, log = logged(lambda: job("/api/refresh"))
        first = listed(s)
        check("refresh: the look for a newer Homebrew is the first thing", ("/releases/download/beta-" if "-" in s["version"] else "/releases/latest/") in log[0][2] and s["update"]["available"] and max(i for i, x in enumerate(log) if "/releases/" in x[2]) <
              min(i for i, x in enumerate(log) if x[1] == RAW), log)
        check("refresh: six repositories are read over one connection", len(of(log, RAW)) == 6 and len({x[0] for x in of(log, RAW)}) == 1 and len(first) == 6 and first[0] == ("App 0", 3, [2]), (log, first))
        check("refresh: and so are their branches", len([x for x in of(log, GIT) if "/ann/" in x[2]]) == 6 and len({x[0] for x in of(log, GIT)}) == 1 and s["repos"][5]["branches"] == ["main", "dev"], (log, s["repos"][5]))

        s, log = logged(lambda: job("/api/refresh"))
        check("refresh: what has not changed is not sent again, and stays", [x[3] for x in of(log, RAW)] == [304] * 6 and listed(s) == first and all(r["loaded"] and r["apps"] == 1 and not r["error"] for r in s["repos"]), (log, s["repos"]))
        publish("r2", entry(0x102, "App 2", 7), entry(0x202, "Another", 1))
        s, log = logged(lambda: job("/api/refresh?auto=1"))
        check("refresh: what has changed is read, the others stay", sorted(x[3] for x in of(log, RAW)) == [200] + [304] * 5 and ("App 2", 7, []) in listed(s) and ("Another", 1, []) in listed(s) and len(s["apps"]) == 7, (log, listed(s)))
        check("refresh: one that nobody asked for leaves out the branches that were read today", not [x for x in of(log, GIT) if "/ann/" in x[2]] and s["repos"][5]["branches"] == ["main", "dev"], log)
        now = listed(s)

        # ---- after a restart
        s = restart()
        check("cache: the apps are there after a restart", listed(s) == now, listed(s))
        s, log = logged(lambda: job("/api/refresh?auto=1"))
        check("cache: and are not sent again after it either", [x[3] for x in of(log, RAW)] == [304] * 6 and listed(s) == now and not [x for x in of(log, GIT) if "/ann/" in x[2]], log)
        api("/api/repo/switch?index=0&on=0", post=True)
        api("/api/repo/switch?index=0&on=1", post=True)
        s, log = logged(lambda: job("/api/refresh"))
        check("cache: a repository that was off is read whole", sorted(x[3] for x in of(log, RAW)) == [200] + [304] * 5 and sorted(listed(s)) == sorted(now), (log, listed(s)))
        api("/api/repo/remove?index=0", post=True)
        s, log = logged(lambda: job("/api/refresh"))
        check("cache: with one removed the others keep their own apps", [x[3] for x in of(log, RAW)] == [304] * 5 and [(a["name"], a["repo"]) for a in s["apps"]] == [("App 1", 0), ("App 2", 1), ("Another", 1), ("App 3", 2), ("App 4", 3), ("App 5", 4)], (log, s["apps"]))

        # ---- Discover
        s, log = logged(discover)
        found = s["discover"]["found"]
        check("discover: all are read over one connection", len(found) == 6 and [x[3] for x in of(log, RAW)] == [200] * 6 and len({x[0] for x in of(log, RAW)}) == 1, (log, found))
        s = restart()
        inside = api("/api/discover/apps?full=ann/r2")["apps"]
        check("discover: what was found is there after a restart, with its apps", s["discover"]["found"] == found and not s["discover"]["looking"] and [a["name"] for a in inside] == ["App 2", "Another"], (s["discover"], inside))
        publish("r3", entry(0x103, "Renamed", 4))
        s, log = logged(discover)
        check("discover: looking again only reads what has changed", sorted(x[3] for x in of(log, RAW)) == [200] + [304] * 5 and [f["names"] for f in s["discover"]["found"]] == ["App 0", "App 1", "App 2, Another", "Renamed", "App 4", "App 5"] and
              [a["name"] for a in api("/api/discover/apps?full=ann/r2")["apps"]] == ["App 2", "Another"], (log, s["discover"]))
        svc.terminate(); svc.wait()
        path = os.path.join(data, "discover.bin")
        whole = open(path, "rb").read()
        for what, d in (("damaged", whole[:-1] + bytes([whole[-1] ^ 1])), ("cut off", whole[:len(whole) // 2]), ("empty", b"")):
            open(path, "wb").write(d)
            check("discover: a file that is %s is not used" % what, restart()["discover"]["found"] == [])
            svc.terminate(); svc.wait()
        open(path, "wb").write(whole)
        svc = start_service(root, "--web", str(SILENT_PORT))           # nothing is there: no connection
        state()
        s = discover()
        check("discover: without a connection it still shows what it knows, and says why it is not new", len(s["discover"]["found"]) == 6 and s["discover"]["error"].startswith("Cannot reach"), s["discover"])

        # ---- clearing it
        restart()
        api("/api/ask?what=add&on=0", post=True)
        icons = os.path.join(data, "icons")
        os.makedirs(icons, exist_ok=True)
        open(os.path.join(icons, "old.png"), "wb").write(b"x")
        before = [r["url"] for r in api("/api/state")["repos"]]
        r = api("/api/cache/clear", post=True)
        s = api("/api/state")
        check("clearing the cache: lists, pictures and what was found are gone", r["ok"] and s["apps"] == [] and s["discover"]["found"] == [] and
              not [f for f in ("listed.bin", "discover.bin", os.path.join("icons", "old.png")) if os.path.exists(os.path.join(data, f))], (r, s["apps"], os.listdir(data)))
        check("clearing the cache: the repositories and the choices stay", [r["url"] for r in s["repos"]] == before and not s["addAsk"], s["repos"])
        s, log = logged(lambda: job("/api/refresh"))
        check("clearing the cache: then everything is read whole again", [x[3] for x in of(log, RAW)] == [200] * 5 and len(s["apps"]) == 6 and os.path.exists(os.path.join(data, "listed.bin")), log)
        s = discover()
        check("clearing the cache: and Discover finds them again", len(s["discover"]["found"]) == 6, s["discover"])
    finally:
        svc.terminate(); svc.wait()
