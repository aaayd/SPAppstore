"""The branches of a GitHub repository: found, shown, changed. GitHub itself is played by the local server, under
its own names (--web)."""
from harness import *

RAW = "https://raw.githubusercontent.com/someuser/"


def pkt(text):
    return b"%04x" % (len(text) + 4) + text


def refs(default, heads, more=0):
    """what github.com/<repo>.git/info/refs answers"""
    sha = b"c2034f334853b4c896067667d20b62591c644d03 "
    caps = b"\0multi_ack thin-pack side-band " + (b"symref=HEAD:refs/heads/%s " % default.encode() if default else b"") + b"object-format=sha1 agent=git/x\n"
    lines = [sha + b"HEAD" + caps] + [sha + b"refs/heads/" + h.encode() + b"\n" for h in sorted(heads)]
    lines += [sha + b"refs/pull/%d/head\n" % i for i in range(more)]
    return pkt(b"# service=git-upload-pack\n") + b"0000" + b"".join(map(pkt, lines)) + b"0000"


def run(certs):
    web = os.path.join(WORK, "web")

    def github(name, default, branches, more=0, folder=""):
        """branches: {name: version of the app on it, or None for a branch without an index}"""
        for b, version in branches.items():
            if version:
                d = os.path.join(web, "someuser", name, *b.split("/"), *folder.split())
                os.makedirs(d)
                subprocess.check_call(REPO_TOOL + ["init", d, "--name", "%s on %s" % (name, b)], **QUIET)
                subprocess.check_call(REPO_TOOL + ["add", d, make_pkg(os.path.join(WORK, "pkg"), 0x10, "Hello Test", version)], **QUIET)
        d = os.path.join(web, "someuser", name + ".git", "info")
        os.makedirs(d)
        open(os.path.join(d, "refs"), "wb").write(refs(default, branches, more))
    many = {"b%03d-%s" % (i, "x" * 40): None for i in range(200)}
    github("several", "main", {"main": 100, "dev": 200, "feature/new": 300, "empty": None, "odd#name": None}, more=60000)     # over 3 MB behind the branches
    github("one", "main", {"main": 100})
    github("outage", "main", {"main": 300, "master": 100, "dev": 200})
    github("trunk-only", "trunk", {"trunk": 100, "other": None})
    github("lots", "zz", dict(many, zz=100, main=200))
    github("infolder", "main", {"main": 100, "dev": 200}, folder="car")
    os.makedirs(os.path.join(web, "someuser", "nolist"))
    shutil.copytree(os.path.join(web, "someuser", "one", "main"), os.path.join(web, "someuser", "nolist", "main"))
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)

    def read(address):
        while api("/api/state")["repos"]:
            api("/api/repo/remove?index=0", post=True)
        r = add_repo(address)
        s = job("/api/refresh")
        return s["repos"][0] if r["ok"] else r

    def pick(name):
        r = api("/api/repo/branch?index=0&name=" + urllib.parse.quote(name, safe=""), post=True)
        return r, (job("/api/refresh") if r["ok"] else api("/api/state"))
    svc = start_service(root, "--web", str(WEB_PORT))
    try:
        state()
        t0 = time.time()
        r = read("someuser/several")
        check("branches: found, the default one first, and the rest of a long answer is not waited for",
              r["loaded"] and r["branches"] == ["main", "dev", "empty", "feature/new"] and r["branch"] == r["defaultBranch"] == "main" and time.time() - t0 < 15, r)
        # a refresh that waits for the network, which the pictures have, and is stopped there by an installation
        Handler.hold.set()
        at = len(Handler.asked)
        pick("dev")
        for _ in range(100):
            if [x for x in Handler.asked[at:] if x.endswith(".zip")]:
                break
            time.sleep(0.05)
        api("/api/refresh", post=True)
        took = api("/api/install?repo=0&id=0x00000010", post=True)
        Handler.hold.clear()
        x = wait_job()["repos"][0]
        check("branches: a refresh that is stopped before it began leaves them as they were", took["ok"] and x["branches"] == r["branches"] and x["defaultBranch"] == "main", (took, x))
        r, s = pick("dev")
        x = s["repos"][0]
        check("branches: another one can be looked at", r["ok"] and x["loaded"] and x["branch"] == "dev" and x["label"] == "someuser/several@dev" and
              x["name"] == "several on dev" and [a["versionCode"] for a in s["apps"]] == [200], (r, s["repos"], s["apps"]))
        s = job("/api/install?repo=0&id=0x10")
        check("branches: its apps are installed from it", s["job"]["error"] == "" and s["installed"][0]["repoLabel"] == "someuser/several@dev", s["job"])
        r, s = pick("feature/new")
        x = s["repos"][0]
        check("branches: a name with a slash", r["ok"] and x["loaded"] and x["branch"] == "feature/new" and x["url"] == RAW + "several/feature/new/spappstore.json" and
              s["apps"][0]["state"] == "update", x)
        r, s = pick("empty")
        x = s["repos"][0]
        check("branches: one without an app list says so, stays chosen, and lists nothing", x["branch"] == "empty" and not x["loaded"] and
              "on this branch" in x["error"] and not s["apps"] and len(x["branches"]) == 4, x)
        r, s = pick("nonsense")
        check("branches: one that does not exist is refused", not r["ok"] and s["repos"][0]["branch"] == "empty", r)
        pick("feature/new")
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(WEB_PORT))
        state()
        x = job("/api/refresh")["repos"][0]
        check("branches: the choice is kept after a restart", x["loaded"] and x["branch"] == "feature/new", x)
        add_repo("someuser/one")
        job("/api/refresh")
        r = api("/api/repo/switch?index=0&on=0", post=True)
        s = api("/api/state")
        check("switch: a repository that is off stays in the list, and its apps go", r["ok"] and [x["on"] for x in s["repos"]] == [False, True] and
              s["repos"][0]["apps"] == 0 and [a["repo"] for a in s["apps"]] == [1], (r, s["repos"], s["apps"]))
        r = api("/api/install?repo=0&id=0x10", post=True)
        time.sleep(1)
        s = job("/api/refresh")
        check("switch: a refresh does not read it, and it is no error", not s["repos"][0]["loaded"] and s["repos"][0]["error"] == "" and s["repos"][1]["loaded"]
              and [a["repo"] for a in s["apps"]] == [1], (s["repos"], s["apps"]))
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(WEB_PORT))
        s = state()
        check("switch: kept after a restart, with the branch", [(x["url"], x["on"]) for x in s["repos"]] ==
              [(RAW + "several/feature/new/spappstore.json", False), (RAW + "one/main/spappstore.json", True)], s["repos"])
        r = api("/api/repo/switch?index=0&on=1", post=True)
        s = job("/api/refresh")
        check("switch: on again, it is read again", r["ok"] and s["repos"][0]["on"] and s["repos"][0]["loaded"] and sorted(a["repo"] for a in s["apps"]) == [0, 1], s["repos"])
        check("switch: one that is not there is refused", not api("/api/repo/switch?index=9&on=1", post=True)["ok"])
        api("/api/repo/remove?index=1", post=True)
        add_repo("someuser/several")
        r, s = pick("main")
        check("branches: not the same one twice in the list", not r["ok"] and "already" in r["error"], r)
        x = read("someuser/one")
        check("branches: a repository with a single one", x["loaded"] and x["branches"] == ["main"], x)
        x = read("someuser/trunk-only")
        check("branches: without main or master the default branch is found", x["loaded"] and x["branch"] == "trunk" and x["label"] == "someuser/trunk-only@trunk", x)
        r = add_repo("someuser/trunk-only")
        check("branches: such a one is not added a second time", not r["ok"] and "already" in r["error"] and len(api("/api/state")["repos"]) == 1, r)
        api("/api/repo/switch?index=0&on=0", post=True)
        r = api("/api/repo/add?instead=0&url=someuser/one", post=True)
        x = api("/api/state")["repos"]
        check("one that is corrected stays in its place, and off", r["ok"] and [(y["label"], y["on"]) for y in x] == [("someuser/one", False)], (r, x))
        r = api("/api/repo/add?instead=7&url=someuser/lots", post=True)
        check("and one that is gone cannot be corrected", not r["ok"] and len(api("/api/state")["repos"]) == 1, r)
        x = read("someuser/lots")
        check("branches: more than fit: the default one is among them", x["loaded"] and x["branches"][0] == "zz" and 20 < len(x["branches"]) < 200 and x["branch"] == "main", x)
        x = read("github.com/someuser/infolder/tree/main/car")
        r, s = pick("dev")
        check("branches: a folder of the repository is kept", x["loaded"] and s["repos"][0]["loaded"] and s["repos"][0]["label"] == "github.com/someuser/infolder/tree/dev/car", s["repos"])
        x = read("someuser/nolist")
        check("branches: when they cannot be read the apps are there all the same", x["loaded"] and x["apps"] == 1 and x["noBranches"] and x["error"] == "" and x["branches"] == [], x)
        x = read("localhost:%d/someuser/one/main" % WEB_PORT)
        check("branches: another host has none", x["loaded"] and x["branches"] == [] and x["branch"] == "" and not x["noBranches"], x)
        # GitHub is out of order for a moment: that says nothing about what is there
        saved = os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "repos.txt")
        read("someuser/outage")
        for code in (408, 429, 503):
            Handler.answers["/someuser/outage/main/spappstore.json"] = code
            x = job("/api/refresh")["repos"][0]
            Handler.answers.clear()
            s = job("/api/refresh")
            check("outage: after a %d on main the repository does not move to its old master" % code, x["branch"] == "main" and str(code) in x["error"] and s["repos"][0]["loaded"] and
                  [a["versionCode"] for a in s["apps"]] == [300] and RAW + "outage/main/" in open(saved).read(), (x, s["repos"], s["apps"]))
        pick("dev")
        Handler.answers["/someuser/outage/dev/spappstore.json"] = 429
        s = job("/api/refresh")
        x = s["repos"][0]
        Handler.answers.clear()
        check("outage: a branch that was chosen is not said to have no app list", x["branch"] == "dev" and "429" in x["error"] and "on this branch" not in x["error"] and
              [a["versionCode"] for a in s["apps"]] == [200], (x, s["apps"]))
        Handler.answers["/someuser/outage/main/spappstore.json"] = 404
        x = read("someuser/outage")
        Handler.answers.clear()
        check("outage: one that really has no app list on main is still found on master", x["loaded"] and x["branch"] == "master", x)
        # a list from before 1.0.0
        svc.terminate(); svc.wait()
        open(os.path.join(root, STORE_APP, "default-repos.txt"), "w").write("someuser/real\n#off someuser/sample\n")
        open(saved, "w").write(RAW + "sample/main/spappstore.json\n" + RAW + "mine/main/spappstore.json\n")
        lists = []
        for i in range(2):
            svc = start_service(root, "--web", str(WEB_PORT))
            lists.append([(x["label"], x["on"]) for x in state()["repos"]])
            if not i:
                api("/api/repo/switch?index=0&on=1", post=True)
                api("/api/repo/remove?index=2", post=True)
            svc.terminate(); svc.wait()
        check("switch: a list from before 1.0.0 gets the shipped repositories, and the user's own stays",
              lists[0] == [("someuser/sample", False), ("someuser/mine", True), ("someuser/real", True)], lists)
        check("switch: only once: what the user changes after that is kept", lists[1] == [("someuser/sample", True), ("someuser/mine", True)], lists)
    finally:
        svc.terminate(); svc.wait()
