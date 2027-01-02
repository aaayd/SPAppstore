"""Several apps updated or installed one after the other, while the rest of the Store can be used."""
from harness import *
from part_arbiter import Arbiter

IDS = (0x61, 0x62, 0x63, 0x64)


def run(certs, live=False):
    repo = os.path.join(WORK, "repo")
    pkgs = {(i, v): make_pkg(os.path.join(WORK, "app-%x-%d" % (i, v)), i, "App %x" % i, v) for i in IDS for v in (100, 200)}
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Queue test"], **QUIET)
    index = os.path.join(repo, "spappstore.json")

    def publish(v):
        for i in IDS:
            subprocess.check_call(REPO_TOOL + ["add", repo, pkgs[i, v], "--version", "%d.0" % (v // 100)], **QUIET)
    publish(100)
    old = open(index, encoding="utf-8").read()
    publish(200)
    new = open(index, encoding="utf-8").read()
    serve_repo(repo, WEB_PORT, certs)

    def path(*ids):
        return "/api/queue?apps=" + ",".join("0:0x%08X" % i for i in ids)

    tag = "queue, live: " if live else "queue: "
    root, app = make_unit("unit-live" if live else "unit", certs)
    arb = Arbiter(root) if live else None
    open(index, "w", encoding="utf-8").write(old)
    svc = start_service(root)

    def has(i, v):
        folder = os.path.join(root, "HDD3", "Qt", "0x%08X" % i, "app")
        return os.path.isdir(folder) and tree_hash(folder) == tree_hash(pkgs[i, v])

    def states(s):
        return [(int(q["id"], 16), q["state"]) for q in s["queue"]]

    def until(what):
        end = time.time() + 40
        while time.time() < end:
            s = api("/api/state")
            if what(s):
                return s
            time.sleep(0.05)
        raise RuntimeError("it did not come to that")
    try:
        check(tag + "empty at first", state()["queue"] == [])
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        r = api(path(0x61, 0x62), post=True)
        s = wait_job()
        check(tag + "apps that are not there yet are installed", r["ok"] and states(s) == [(0x61, "done"), (0x62, "done")] and not any(q["update"] for q in s["queue"]) and
              has(0x61, 100) and has(0x62, 100), s["queue"])
        if live:
            check(tag + "without a restart", all(q["live"] for q in s["queue"]) and not s["restartNeeded"] and [k[0] for k in arb.asked] == [1, 1], (s["queue"], arb.asked))
        else:
            check(tag + "they need a restart where the unit does not take them", not any(q["live"] for q in s["queue"]) and s["restartNeeded"], s["queue"])
        keep = os.path.join(root, "HDD3", "Qt", "0x00000061", "data", "mine")
        open(keep, "w").write("mine")
        open(index, "w", encoding="utf-8").write(new)
        s = job("/api/refresh")
        check(tag + "both have an update", [a["state"] for a in s["apps"] if int(a["id"], 16) in (0x61, 0x62)] == ["update"] * 2, s["apps"])

        svc.terminate(); svc.wait()
        svc = start_service(root, "--slow")                  # so that there is time to look, and to add one
        state()
        api(path(0x61, 0x62), post=True)
        s = until(lambda s: states(s)[0][1] == "running")
        check(tag + "one after the other: the second waits", states(s)[1][1] == "waiting" and s["job"]["kind"] == "update" and s["job"]["app"] in ("", "App 61") and all(q["update"] for q in s["queue"]), (s["job"], s["queue"]))
        again = api(path(0x62), post=True)["ok"]
        more = api(path(0x63), post=True)["ok"]
        s = api("/api/state")
        check(tag + "another one can be added on the way, and none is there twice", again and more and [i for i, _ in states(s)] == [0x61, 0x62, 0x63], states(s))
        no = [api(p, post=True) for p in ("/api/uninstall?id=0x00000061", "/api/install?repo=0&id=0x00000064", "/api/refresh", "/api/repo/remove?index=0")]
        check(tag + "nothing else gets in between", not any(r["ok"] for r in no) and len(api("/api/state")["repos"]) == 1, no)
        s = until(lambda s: states(s)[0][1] != "running")
        check(tag + "one that is done is there while the next is on its way", states(s)[0][1] == "done" and s["job"]["running"] and soon(lambda: has(0x61, 200)) and
              [i["version"] for i in s["installed"] if int(i["id"], 16) == 0x61] == ["2.0"], (states(s), s["installed"]))
        if live:
            api("/api/queue/stop", post=True)
            s = wait_job()
            check(tag + "stopped, it finishes the one it is at and leaves the rest", states(s) == [(0x61, "done"), (0x62, "done"), (0x63, "skipped")] and has(0x62, 200) and
                  not os.path.exists(os.path.join(root, "HDD3", "Qt", "0x00000063")) and s["job"]["error"] == "" and open(keep).read() == "mine", s["queue"])
            return
        s = wait_job()
        check(tag + "then all are done, and their data is kept", states(s) == [(0x61, "done"), (0x62, "done"), (0x63, "done")] and s["job"]["error"] == "" and
              all(has(i, 200) for i in (0x61, 0x62, 0x63)) and open(keep).read() == "mine", s["queue"])
        svc.terminate(); svc.wait()
        svc = start_service(root)
        state()
        bad = [api("/api/queue" + q, post=True)["ok"] for q in ("", "?apps=", "?apps=0", "?apps=0:", "?apps=x:0x61", "?apps=0:0x61,", "?apps=0:0x99", "?apps=3:0x61", "?apps=0:0x61,0:0x99",
                                                                "?apps=" + "0:0x00000061," * 100)]
        s = api("/api/state")
        check(tag + "a list with something wrong in it is refused as a whole", not any(bad) and not s["job"]["running"] and s["queue"] == [], (bad, s["job"]))

        # ---- called off
        cancel = lambda i: api("/api/queue/cancel?id=0x%08X" % i, post=True)["ok"]
        for i in (0x61, 0x62, 0x63):
            job("/api/uninstall?id=0x%08X" % i)
        svc.terminate(); svc.wait()
        svc = start_service(root, "--slow")
        state()
        api(path(0x61, 0x62, 0x63), post=True)
        s = until(lambda s: s["job"]["phase"] == "downloading" and s["job"]["done"] > 0)
        t = time.time()
        said = [s["job"]["cancel"], cancel(0x63), cancel(0x61), cancel(0x64)]
        s = until(lambda s: states(s)[0][1] != "running" and states(s)[1][1] != "waiting")      # the next one begins a moment after this one has ended
        t = time.time() - t
        check(tag + "one that is being downloaded can be called off, and one that still waits", said == [True, True, True, False] and t < 1.5 and [x for _, x in states(s)] == ["cancelled", "running", "cancelled"],
              (said, t, states(s)))
        s = until(lambda s: s["job"]["phase"] in ("verifying", "unpacking", "keeping", "installing"))
        late = (s["job"]["cancel"], cancel(0x62), api("/api/cancel", post=True)["ok"])
        s = wait_job()
        check(tag + "one that is downloaded cannot any more, and is installed whole", late == (False, False, False) and states(s) == [(0x61, "cancelled"), (0x62, "done"), (0x63, "cancelled")] and
              has(0x62, 200) and s["job"]["error"] == "" and not any(q["error"] for q in s["queue"]), (late, s["queue"]))
        check(tag + "nothing is left of the others", [int(i["id"], 16) for i in s["installed"]] == [0x62] and not any(os.path.exists(os.path.join(root, "HDD3", "Qt", "0x%08X" % i)) for i in (0x61, 0x63)), s["installed"])
        api("/api/install?repo=0&id=0x00000061", post=True)
        until(lambda s: s["job"]["phase"] == "downloading" and s["job"]["done"] > 0)
        ok = api("/api/cancel", post=True)["ok"]
        s = wait_job()
        check(tag + "nor one that is installed on its own", ok and s["job"]["error"].startswith("Cancelled") and not has(0x61, 200), s["job"])
        svc.terminate(); svc.wait()
        svc = start_service(root)
        state()
        api(path(0x61), post=True)
        s = wait_job()
        check(tag + "it can be installed after that", states(s) == [(0x61, "done")] and has(0x61, 200), s["queue"])
        job("/api/uninstall?id=0x00000061"); job("/api/uninstall?id=0x00000062")

        # a server that takes the connection and says nothing
        import socket
        dumb = socket.socket(); dumb.bind(("127.0.0.1", 0)); dumb.listen(8)
        i = json.loads(new)
        for a in i["apps"]:
            a["url"] = "https://localhost:%d/nothing.zip" % dumb.getsockname()[1]
            a.pop("package", None)
        json.dump(i, open(index, "w", encoding="utf-8"))
        job("/api/refresh")
        api(path(0x61, 0x62), post=True)
        until(lambda s: s["job"]["phase"] == "downloading")
        time.sleep(1)
        t = time.time()
        both = cancel(0x62), cancel(0x61)
        s = wait_job()
        t = time.time() - t
        check(tag + "also while the server says nothing: at once", both == (True, True) and t < 2 and [x for _, x in states(s)] == ["cancelled"] * 2 and s["job"]["error"] == "", (both, t, s["queue"]))
        dumb.close()

        # ---- one that is broken, and one more that is not
        open(index, "w", encoding="utf-8").write(old)
        job("/api/refresh")
        for i in (0x61, 0x62):
            job("/api/uninstall?id=0x%08X" % i)
        pkg = os.path.join(repo, "packages", "0x00000061-1.0.zip")
        good = open(pkg, "rb").read()
        open(pkg, "wb").write(good[:-1] + b"x")
        api(path(0x61, 0x62), post=True)
        s = wait_job()
        check(tag + "one that fails says why, and the next is done all the same", states(s) == [(0x61, "failed"), (0x62, "done")] and s["queue"][0]["error"] != "" and s["queue"][1]["error"] == "" and
              not has(0x61, 100) and has(0x62, 100), s["queue"])
        open(pkg, "wb").write(good)

        # ---- no connection
        i = json.load(open(index, encoding="utf-8"))
        for a in i["apps"]:
            a["url"] = "https://localhost:%d/nothing.zip" % CLEAN_PORT
            a.pop("package", None)
        json.dump(i, open(index, "w", encoding="utf-8"))
        job("/api/refresh")
        api(path(0x61, 0x64), post=True)
        s = wait_job()
        check(tag + "without a connection the rest is not tried", states(s) == [(0x61, "failed"), (0x64, "skipped")] and s["queue"][0]["error"].startswith("Cannot reach"), s["queue"])
        s = job("/api/refresh")
        check(tag + "a refresh works again after it", s["job"]["kind"] == "refresh" and s["job"]["error"] == "", s["job"])
    finally:
        svc.terminate(); svc.wait()
