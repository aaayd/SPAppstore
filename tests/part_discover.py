"""Repositories that others have published: found through the search, read, and shown only if they want to be. GitHub and
the search are played by the local server, under their own names (--web)."""
from harness import *

RAW = "https://raw.githubusercontent.com/"


def app_entry(n, name):
    return {"id": "0x%08X" % n, "name": name, "version": "1", "versionCode": 1, "url": "p.zip", "size": 10, "sha256": "0" * 64}


def publish(web, full, index):
    """a repository on the stand-in for GitHub; index: a dict, or the text of the file"""
    for branch in ("HEAD", "main"):
        d = os.path.join(web, *full.split("/"), branch)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "spappstore.json"), "w", encoding="utf-8") as f:
            f.write(index if isinstance(index, str) else json.dumps(index))


def answer(web, names, path="spappstore.json"):
    """what the search says"""
    os.makedirs(os.path.join(web, "api"), exist_ok=True)
    items = [{"name": "spappstore.json", "path": n[1] if isinstance(n, tuple) else path, "text_matches": [{"fragment": "{\n \"x\": 1", "matches": []}],
              "repository_info": {"full_name": n[0] if isinstance(n, tuple) else n, "stargazers_count": 0}} for n in names]
    with open(os.path.join(web, "api", "search"), "w") as f:
        json.dump({"total_count": len(items), "items": items}, f)


def run(certs):
    web = os.path.join(WORK, "web")
    index = lambda name, *apps, **more: dict({"format": 1, "name": name, "apps": [app_entry(0x100 + i, a) for i, a in enumerate(apps)]}, **more)
    plain = index("Plain apps", "Weather", "Radio")
    plain["apps"][0]["summary"] = "Rain \"or\"\nsun"
    publish(web, "ann/plain", plain)
    publish(web, "Bob/yes", index("Says yes", "Clock", discoverable=True))
    publish(web, "carl/no", index("Says no", "Secret", discoverable=False))
    publish(web, "carl/typo", index("Says it wrongly", "Secret two", discoverable="flase"))
    publish(web, "dora/empty", index("No apps yet"))
    publish(web, "dora/broken", "{ not json")
    publish(web, "dora/newer", dict(index("A later format", "X"), format=2))
    publish(web, "store/updates", {"format": 1, "name": "Updates", "apps": [app_entry(0xC1, "Homebrew")]})
    publish(web, "eve/odd", index("Line\nbreak \u00e9" + "\u00e9" * 80, *["Application number %d" % i for i in range(60)]))
    names = ["eve/odd", "carl/no", "Bob/yes", "ann/plain", "ANN/plain", "carl/typo", "dora/empty", "dora/broken", "dora/newer", "store/updates", "gone/away",
             ("deep/one", "apps/spappstore.json"), "no-slash", "a/b/tree/x", "evil/../x", "x/y@z", "", "https://evil.example/x"]
    answer(web, names)
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    asked = lambda what: len([p for p in Handler.asked if what in p])

    def look(how="", limit=40):
        r = api("/api/discover" + how, post=True)
        end = time.time() + limit
        while time.time() < end:
            d = api("/api/state")["discover"]
            if not d["looking"]:
                return r, d
            time.sleep(0.1)
        raise RuntimeError("discover did not finish")

    svc = start_service(root, "--web", str(WEB_PORT))
    try:
        d = state()["discover"]
        check("discover: nothing is asked before the user wants it", d["found"] == [] and not d["looking"] and not asked("/api/search"), d)
        r, d = look()
        full = [x["full"] for x in d["found"]]
        check("discover: finds repositories, each once, in the order of the alphabet", r["ok"] and full == ["ann/plain", "Bob/yes", "eve/odd"] and d["error"] == "", d)
        check("discover: true, or nothing said, is shown; false is not", "carl/no" not in full and "Secret" not in json.dumps(d), full)
        check("discover: anything else than true counts as no", "carl/typo" not in full, full)
        check("discover: no apps, no index, a later format or only Homebrew's own updates: not shown", not [x for x in full if x.split("/")[0] in ("dora", "store", "gone")], full)
        check("discover: only an index at the top counts, and names that are none are left out", asked("deep/one") == 0 and asked("evil") == 0 and asked("tree") == 0, Handler.asked)
        x = {x["full"]: x for x in d["found"]}
        check("discover: name, number and names of the apps", x["ann/plain"]["name"] == "Plain apps" and x["ann/plain"]["apps"] == 2 and x["ann/plain"]["names"] == "Weather, Radio" and
              not x["ann/plain"]["added"], x["ann/plain"])
        odd = x["eve/odd"]
        check("discover: long names are cut whole, and stay on one line", odd["name"].startswith("Line break") and "\ufffd" not in odd["name"] and odd["apps"] == 60 and
              odd["names"].endswith(tuple("0123456789")) and 800 < len(odd["names"]) < 1000, odd)
        inside = api("/api/discover/apps?full=ann%2Fplain")["apps"]
        check("discover: the apps of one can be looked at before it is added", [(a["id"], a["name"], a["summary"], a["supported"]) for a in inside] ==
              [("0x00000100", "Weather", "Rain \"or\" sun", True), ("0x00000101", "Radio", "", True)], inside)
        many = api("/api/discover/apps?full=eve/odd")["apps"]
        check("discover: up to 64 of them, and none of one that does not want to be found", len(many) == 60 and api("/api/discover/apps?full=carl/no")["apps"] == [] and
              api("/api/discover/apps")["apps"] == [], len(many))
        n = asked("/api/search")
        look()
        look("?again=1")
        check("discover: opened again soon after, the search is not asked again", asked("/api/search") == n == 1, asked("/api/search"))

        r = add_repo("ann/plain")
        s = job("/api/refresh")
        x = {x["full"]: x["added"] for x in s["discover"]["found"]}
        check("discover: one that was added says so", r["ok"] and x == {"ann/plain": True, "Bob/yes": False, "eve/odd": False} and s["repos"][-1]["label"] == "ann/plain" and s["repos"][-1]["apps"] == 2, (x, s["repos"]))

        # "Don't show again"
        mark = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "add-unasked")
        first = api("/api/state")["addAsk"]
        ok = api("/api/ask?what=add&on=0", post=True)["ok"] and not api("/api/state")["addAsk"] and api("/api/state")["installAsk"]
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(WEB_PORT))
        kept = not state()["addAsk"]
        check("discover: asks before adding, until that is switched off, which is remembered", first and ok and kept and os.path.isfile(mark), (first, ok, kept))
        ok = api("/api/ask?what=add&on=1", post=True)["ok"] and api("/api/state")["addAsk"] and not api("/api/ask?what=add", post=True)["ok"] and not api("/api/ask?what=x&on=0", post=True)["ok"]
        check("discover: and that can be switched on again", ok and not os.path.exists(mark))
        ok = api("/api/ask?what=install&on=0", post=True)["ok"] and not api("/api/state")["installAsk"] and api("/api/state")["addAsk"] and os.path.isfile(mark.replace("add-", "install-"))
        check("asking before an app is installed is a choice of its own", ok and api("/api/ask?what=install&on=1", post=True)["ok"] and api("/api/state")["installAsk"])
        look()

        # the owner changes their mind, and one server has a problem
        publish(web, "Bob/yes", index("Says yes", "Clock", discoverable=False))
        publish(web, "carl/no", index("Says no", "Secret", discoverable=True))
        publish(web, "flaky/500", index("Flaky", "App"))
        answer(web, names + ["flaky/500"])
        time.sleep(10.5)                                    # AGAIN_MS
        r, d = look("?again=1")
        full = [x["full"] for x in d["found"]]
        check("discover: looking again follows what the owners say now", full == ["ann/plain", "carl/no", "eve/odd"], d)
        check("discover: one that could not be read is counted, not shown", d["skipped"] == 1 and "flaky/500" not in full and d["error"] == "", d)

        open(os.path.join(web, "api", "cut"), "w").write("/eve/odd/")
        answer(web, names)
        time.sleep(10.5)
        r, d = look("?again=1")
        check("discover: one whose answer breaks off in the middle stays, and is not taken for one that does not want to be found",
              not os.path.exists(os.path.join(web, "api", "cut")) and [x["full"] for x in d["found"]] == ["ann/plain", "carl/no", "eve/odd"], d)

        # a job takes the network, and it goes on after that
        kept = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "discover.bin")
        time.sleep(0.5)                                     # it is written after the last answer
        svc.terminate(); svc.wait()
        os.remove(kept)                                     # as on a unit where nobody has looked yet
        many = ["many/r%02d" % i for i in range(20)]
        for m in many:
            publish(web, m, index(m, "App of " + m))
        answer(web, many)
        svc = start_service(root, "--web", str(WEB_PORT), "--slow")
        state()
        api("/api/discover", post=True)
        end = time.time() + 20
        while len(api("/api/state")["discover"]["found"]) < 2 and time.time() < end:
            time.sleep(0.1)
        d = api("/api/state")["discover"]
        check("discover: what was read is there while it goes on", d["looking"] and 2 <= len(d["found"]) < 20 and d["total"] == 20, d)
        s = job("/api/refresh")
        check("discover: a refresh gets the network in between", s["discover"]["looking"] and s["job"]["error"] == "" and s["repos"][-1]["loaded"], (s["job"], s["repos"]))
        r, d = look()
        check("discover: and nothing is lost by that", [x["full"] for x in d["found"]] == many and d["skipped"] == 0, d)

        # the search does not answer as it should
        def restart():
            nonlocal svc
            svc.terminate(); svc.wait()
            if os.path.exists(kept):
                os.remove(kept)
            svc = start_service(root, "--web", str(WEB_PORT))
            state()
        fail = os.path.join(web, "api", "status")
        open(fail, "w").write("429 120")
        restart()
        n = asked("/api/search")
        r, d = look()
        check("discover: a search that is busy is said in words", "busy" in d["error"] and d["found"] == [], d)
        os.remove(fail)
        r, d = look("?again=1")
        check("discover: and is left alone for as long as it asked", asked("/api/search") == n + 1 and "busy" in d["error"], (asked("/api/search") - n, d))
        open(fail, "w").write("500")
        restart()
        r, d = look()
        check("discover: a search that is out of order", "500" in d["error"] and d["found"] == [], d)
        os.remove(fail)
        r, d = look("?again=1")
        check("discover: trying again works at once", len(d["found"]) == 20 and d["error"] == "", d)
        open(os.path.join(web, "api", "search"), "w").write("<html>")
        restart()
        r, d = look()
        check("discover: an answer that is no JSON", d["error"] != "" and d["found"] == [], d)
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(SILENT_PORT))        # nothing listens there
        state()
        r, d = look()
        check("discover: without a connection it says what it could not reach", d["error"].startswith("Cannot reach www.gitgrep.com"), d)
    finally:
        svc.terminate(); svc.wait()
