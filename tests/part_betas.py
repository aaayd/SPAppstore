"""Where Homebrew's own updates come from: the full releases, or a beta branch, and going from one to the other."""
from harness import *

SOURCE = "https://github.com/someuser/store/releases/latest/download/spappstore.json"


def run(certs):
    code = store_version()
    web = os.path.join(WORK, "web")                      # github.com and where it sends downloads
    here = store_package(os.path.join(WORK, "store-here"), SVC, code, b"HERE", certs)
    high = store_package(os.path.join(WORK, "store-high"), SVC_NEXT, code + 1000, b"HIGH", certs)
    low = store_package(os.path.join(WORK, "store-low"), SVC, code - 1, b"LOW", certs)
    for d in (here, high, low):
        open(os.path.join(d, "update-repo.txt"), "w").write(SOURCE + "\n")
    os.makedirs(web)

    def feed(folder, *builds):
        """the index of a beta ("" = of the latest full release) with these builds, the oldest first"""
        d = os.path.join(web, folder)
        subprocess.check_call(REPO_TOOL + ["init", d, "--name", "SPAppstore updates"], **QUIET)
        for package, version in builds:
            subprocess.check_call(REPO_TOOL + ["add", d, package, "--version", version, "--url",
                                               "https://github.com/someuser/store/releases/download/%s/0x000000C1-%s.zip" % (version, version)], **QUIET)
            shutil.move(os.path.join(d, "upload", "0x000000C1-%s.zip" % version), os.path.join(web, "0x000000C1-%s.zip" % version))

    def refs(*names):
        lines = [b"# service=git-upload-pack\n", None, b"1" * 40 + b" HEAD\0symref=HEAD:refs/heads/main agent=x\n"]
        lines += [b"1" * 40 + b" " + n.encode() + b"\n" for n in ("refs/heads/beta/fast", "refs/heads/main", "refs/pull/1/head", "refs/tags/1.0.0") + names + ("refs/tags/v2",)]
        d = os.path.join(web, "someuser", "store.git", "info")
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "refs"), "wb").write(b"".join(b"0000" if l is None else b"%04x" % (len(l) + 4) + l for l in lines) + b"0000")
    feed("", (here, "7.0"))
    feed("beta-next", (low, "6.9"), (high, "8.0"))
    feed("beta-fast", (low, "6.9-fast"))
    refs("refs/tags/beta-fast", "refs/tags/beta-next")
    serve(web, WEB_PORT, os.path.join(certs, "good-srv.pem"), os.path.join(certs, "good-srv.key"))

    root = os.path.join(WORK, "unit")
    app = os.path.join(root, STORE_APP)
    shutil.copytree(here, app)
    os.makedirs(os.path.join(root, "SD"))
    exe, view = os.path.join(app, "SPAppstoreService.exe"), os.path.join(app, "SPAppstore.exe")
    cmd = [exe, "--root", root, "--port", str(API_PORT), "--web", str(WEB_PORT)]

    def restart():
        stop_services()
        time.sleep(0.5)
        subprocess.Popen(cmd, **QUIET)
        return state()

    def becomes(mark, path):
        end = time.time() + 60
        r = api(path, post=True)
        while not r["ok"] and "Another job" in r["error"] and time.time() < end:          # as in choose()
            time.sleep(0.5)
            r = api(path, post=True)
        while time.time() < end and not soon(lambda: open(view, "rb").read().endswith(mark) and file_hash(exe) == file_hash(os.path.join({b"HIGH": high, b"LOW": low}[mark], "SPAppstoreService.exe"))):
            time.sleep(0.2)
        time.sleep(1)
        return open(view, "rb").read().endswith(mark)

    busy = []

    def choose(name):
        for _ in range(100):                              # after an update the new service is busy finishing it for a while
            r = api("/api/channel?name=" + name, post=True)
            if r["ok"] or "Another job" not in r["error"]:
                break
            busy.append(name)
            time.sleep(0.5)
        return r, job("/api/refresh")["update"]
    subprocess.Popen(cmd, **QUIET)
    try:
        s = state()
        check("betas: at first updates come from the releases", s["update"]["canBeta"] and s["update"]["channel"] == "" and s["update"]["channels"] == [], s["update"])
        check("betas: one that is not known cannot be chosen", not api("/api/channel?name=main", post=True)["ok"])
        u = job("/api/refresh")["update"]
        check("betas: the ones there are get listed, and nothing else", u["channels"] == ["fast", "next"] and u["error"] == "", u)
        check("betas: they are not offered to those who did not choose one", not u["available"] and u["newestCode"] == code and u["older"] == [], u)
        check("betas: a name from outside the list is refused", not api("/api/channel?name=" + urllib.parse.quote("../x"), post=True)["ok"])

        r, u = choose("fast")
        check("betas: a build with a lower number is no update, but can be put in", r["ok"] and u["channel"] == "fast" and not u["available"] and u["newestCode"] == code - 1 and
              [(o["version"], o["versionCode"]) for o in u["older"]] == [("6.9-fast", code - 1)], u)
        s = restart()
        check("betas: the choice is kept", s["update"]["channel"] == "fast", s["update"])
        job("/api/refresh")
        check("betas: and the build is put in", becomes(b"LOW", "/api/selfupdate?version=%d" % (code - 1)))
        restart()
        job("/api/refresh")                              # as the screen does when it is opened: the betas are known from then on

        r, u = choose("next")
        check("betas: from one to another", r["ok"] and u["available"] and u["version"] == "8.0" and u["channel"] == "next", (r, u, busy))
        check("betas: the newer build goes in as an update", becomes(b"HIGH", "/api/selfupdate"))
        u = restart()["update"]
        u = job("/api/refresh")["update"]
        check("betas: its earlier builds can be gone back to", u["channel"] == "next" and not u["available"] and [o["version"] for o in u["older"]] == ["6.9"], u)

        r, u = choose("")
        check("betas: and back to the releases", r["ok"] and u["channel"] == "" and not u["available"] and [o["version"] for o in u["older"]] == ["7.0"], u)
        choose("fast")
        shutil.rmtree(os.path.join(web, "beta-fast"))
        refs("refs/tags/beta-next")
        u = job("/api/refresh")["update"]
        check("betas: one that is gone says so", "not there any more" in u["error"] and u["channels"] == ["next"] and u["channel"] == "fast", u)
        r, u = choose("")
        check("betas: and can be left", r["ok"] and u["error"] == "" and u["channel"] == "", u)

        # which one a build starts with: the service here is that of the beta "next"
        def put(package, *gone):
            """another build, as from a USB stick, which leaves the data alone"""
            stop_services()
            time.sleep(0.5)
            shutil.rmtree(app)
            shutil.copytree(package, app)
            for f in gone:
                if os.path.exists(os.path.join(app, "..", "data", f)):
                    os.remove(os.path.join(app, "..", "data", f))
            subprocess.Popen(cmd, **QUIET)
            return state()["update"]["channel"]
        check("own channel: leaving the beta is kept, also in a build of that beta", restart()["update"]["channel"] == "")
        check("own channel: a release over it takes its updates from the releases", put(here) == "")
        check("own channel: a build of a beta over a release takes them from that beta", put(high) == "next")
        check("own channel: also after another start", restart()["update"]["channel"] == "next")
        check("own channel: a release over that goes back to the releases", put(here) == "" and restart()["update"]["channel"] == "")
        check("own channel: a beta in a car that had no Homebrew", put(high, "channel.txt", "build.txt") == "next")
        check("own channel: a release over a beta from before 1.1.0", put(here, "build.txt") == "")
        check("own channel: a release in a car that had no Homebrew", put(here, "channel.txt", "build.txt") == "")
    finally:
        stop_services()
        time.sleep(0.5)
