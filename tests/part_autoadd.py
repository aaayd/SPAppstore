"""Repositories that go into the list by themselves: only if the user wants it, each once, and never one that was removed."""
from harness import *
from part_discover import answer, app_entry, publish


def run(certs):
    web = os.path.join(WORK, "web")
    index = lambda name, *apps, **more: dict({"format": 1, "name": name, "apps": [app_entry(0x100 + i, a) for i, a in enumerate(apps)]}, **more)
    for full in ("ann/one", "bob/two", "carl/three", "dora/four", "own/typed"):
        publish(web, full, index("Apps of " + full, "Weather", "Radio"))
    publish(web, "eve/hidden", index("Hidden", "Secret", discoverable=False))
    names = ["ann/one", "bob/two", "carl/three", "eve/hidden", "gone/away"]
    answer(web, names)
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    data = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data")
    asked = lambda: len([p for p in Handler.asked if "/api/search" in p])
    labels = lambda s: sorted(r["label"] for r in s["repos"])
    svc = start_service(root, "--web", str(WEB_PORT))

    def settled(n, limit=40):
        """the state when there are n repositories, all of them were tried and nothing goes on any more"""
        end = time.time() + limit
        while True:
            s = api("/api/state")
            if time.time() > end or (len(s["repos"]) == n and not s["job"]["running"] and not s["discover"]["looking"] and all(r["loaded"] or r["error"] or not r["on"] for r in s["repos"])):
                return s
            time.sleep(0.1)

    def quiet():
        """after everything that was begun has ended"""
        settled(-1, 2)                                      # some of it begins a moment later
        end = time.time() + 40
        while True:
            s = api("/api/state")
            if time.time() > end or not (s["job"]["running"] or s["discover"]["looking"]):
                return s
            time.sleep(0.1)

    def again():
        nonlocal svc
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(WEB_PORT))
        return state()

    def remove(label):
        i = [r["index"] for r in api("/api/state")["repos"] if r["label"] == label][0]
        return api("/api/repo/remove?index=%d" % i, post=True)["ok"]

    try:
        s = state()
        while s["repos"]:                                   # those that are shipped
            api("/api/repo/remove?index=0", post=True)
            s = api("/api/state")
        add_repo("own/typed")
        api("/api/refresh", post=True)
        s = quiet()
        check("autoadd: off as shipped: a refresh looks for nothing and adds nothing", s["autoAdd"] is False and labels(s) == ["own/typed"] and asked() == 0 and s["discover"]["found"] == [], (s["repos"], asked()))
        check("autoadd: on or off has to be said", not api("/api/auto-add", post=True)["ok"])

        r = api("/api/auto-add?on=1", post=True)
        s = settled(4)
        check("autoadd: switched on, it looks at once, and what it finds is in the list and read", r["ok"] and s["autoAdd"] and labels(s) == ["ann/one", "bob/two", "carl/three", "own/typed"] and
              all(x["loaded"] and x["apps"] == 2 for x in s["repos"]) and len(s["apps"]) == 8, (s["repos"], len(s["apps"])))
        check("autoadd: after what the user has added, and each says how it came in", s["repos"][0]["label"] == "own/typed" and [x["auto"] for x in s["repos"]] == [False, True, True, True], s["repos"])
        check("autoadd: not one that does not want to be found", "Secret" not in json.dumps(s))
        check("autoadd: nothing is installed by that", s["installed"] == [] and s["queue"] == [], s["installed"])

        # what the user removes stays away, whoever had added it
        ok = remove("bob/two") and remove("own/typed")
        answer(web, names + ["dora/four", "own/typed"])     # and there is a new one
        s = again()
        check("autoadd: the choice and the list are there after a restart", ok and s["autoAdd"] and labels(s) == ["ann/one", "carl/three"] and all(x["auto"] for x in s["repos"]), s["repos"])
        api("/api/refresh?auto=1", post=True)               # as when Homebrew is opened
        s = settled(3)
        check("autoadd: opening Homebrew finds the new one, and leaves those that were removed", labels(s) == ["ann/one", "carl/three", "dora/four"] and s["repos"][2]["loaded"], s["repos"])
        n = asked()
        api("/api/refresh", post=True)
        s = quiet()
        check("autoadd: the next refresh does not search again so soon, and nothing is there twice", asked() == n and labels(s) == ["ann/one", "carl/three", "dora/four"], (asked() - n, s["repos"]))

        ok = add_repo("bob/two")["ok"]
        api("/api/refresh", post=True)
        s = settled(4)
        check("autoadd: one that was removed can be added by hand, and then it is the user's", ok and [x["auto"] for x in s["repos"] if x["label"] == "bob/two"] == [False], s["repos"])

        # one that is switched off, or on another branch, is in the list too
        i = [x["index"] for x in s["repos"] if x["label"] == "ann/one"][0]
        api("/api/repo/switch?index=%d&on=0" % i, post=True)
        s = again()
        api("/api/refresh", post=True)
        s = quiet()
        check("autoadd: one that is switched off stays so, and is not added again", len(s["repos"]) == 4 and [x["on"] for x in s["repos"] if x["label"] == "ann/one"] == [False], s["repos"])

        # off again
        api("/api/auto-add?on=0", post=True)
        answer(web, names + ["dora/four", "own/typed", "late/five"])
        publish(web, "late/five", index("Late", "Clock"))
        s = again()
        n = asked()
        api("/api/refresh", post=True)
        s = quiet()
        check("autoadd: switched off, nothing new comes in and what is there stays", not s["autoAdd"] and len(s["repos"]) == 4 and asked() == n, (s["repos"], asked() - n))
        api("/api/discover", post=True)
        s = quiet()
        check("autoadd: and Discover only shows what it finds", "late/five" in [f["full"] for f in s["discover"]["found"]] and len(s["repos"]) == 4, s["discover"])

        # no more than there is room for
        many = ["many/r%02d" % i for i in range(70)]
        for m in many:
            publish(web, m, index(m, "App"))
        answer(web, many)
        again()
        api("/api/auto-add?on=1", post=True)
        s = settled(56, 90)
        check("autoadd: some places in the list are left for the user", len(s["repos"]) == 56 and add_repo("late/five")["ok"], len(s["repos"]))

        # without a connection
        api("/api/auto-add?on=0", post=True)
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(SILENT_PORT))
        state()
        api("/api/auto-add?on=1", post=True)
        end = time.time() + 60
        while not api("/api/state")["discover"]["error"] and time.time() < end:
            time.sleep(0.2)
        s = quiet()
        check("autoadd: without a connection the list stays as it is", len(s["repos"]) == 57 and s["discover"]["error"].startswith("Cannot reach"), (len(s["repos"]), s["discover"]["error"]))
        lines = open(os.path.join(data, "auto-repos.txt")).read().split()
        check("autoadd: it remembers what it added and what was removed", "+ann/one" in lines and "-own/typed" in lines and "bob/two" not in "".join(lines), lines[:8])
    finally:
        svc.terminate(); svc.wait()
