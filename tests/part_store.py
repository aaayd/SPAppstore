"""The Store's main round: repositories and every way of writing their addresses, install, update,
refuse bad packages, uninstall. And the repository maker's tool."""
import importlib.util
import io
import zipfile

from harness import *


def run(certs):
    repo, root = os.path.join(WORK, "repo"), os.path.join(WORK, "root")

    # --- a repository with one good app, and hand-made bad entries -----------------
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Self-test repository"], **QUIET)
    hello1 = make_pkg(os.path.join(WORK, "hello-1"), 0x00000010, "Hello Test", 100)
    subprocess.check_call(REPO_TOOL + ["add", repo, hello1, "--version", "1.0.0", "--summary", "A \"quoted\" summary", "--author", "Tester"], **QUIET)
    check("repo tool: a clean repository passes its own check", subprocess.call(REPO_TOOL + ["check", repo], **QUIET) == 0)
    index = json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))
    good = index["apps"][0]

    # --- the repository maker's own round: try it with the real service, add and remove an app ---
    clean = os.path.join(WORK, "clean-repo")
    shutil.copytree(repo, clean)
    if os.name == "nt":                                 # it needs the PC service, which is a program for Windows
        check("repo tool: `test` installs the repository's apps with the real service", subprocess.call(REPO_TOOL + ["test", clean], **QUIET) == 0)
    second = make_pkg(os.path.join(WORK, "second"), 0x00000020, "Second App", 100)
    subprocess.check_call(REPO_TOOL + ["add", clean, second, "--summary", "x" * 300], **QUIET)
    names = sorted(os.listdir(os.path.join(clean, "packages")))
    check("repo tool: `add` without --version uses the manifest's number", names == ["0x00000010-1.0.0.zip", "0x00000020-100.zip"], names)
    bad_pkg = make_pkg(os.path.join(WORK, "bad-pkg"), 0x00000021, "Bad App", 100)
    os.remove(os.path.join(bad_pkg, "Hello.exe"))
    check("repo tool: `add` refuses a package the Store would refuse",
          subprocess.call(REPO_TOOL + ["add", clean, bad_pkg], **QUIET) != 0 and len(os.listdir(os.path.join(clean, "packages"))) == 2)
    subprocess.check_call(REPO_TOOL + ["remove", clean, "second app"], **QUIET)
    check("repo tool: `remove` takes the app and its zip out", os.listdir(os.path.join(clean, "packages")) == ["0x00000010-1.0.0.zip"] and
          len(json.load(open(os.path.join(clean, "spappstore.json"), encoding="utf-8"))["apps"]) == 1)

    # a zip as Compress-Archive of Windows PowerShell 5.1 makes it. Python turns the \\ into / when it writes one too
    parts = os.path.join(WORK, "backslash.zip")
    with zipfile.ZipFile(parts, "w") as zf:
        for folder, _, files in os.walk(second):
            for n in files:
                path = os.path.join(folder, n)
                zf.write(path, os.path.relpath(path, second).replace(os.sep, "/"))
    data = open(parts, "rb").read()
    open(parts, "wb").write(data.replace(b"qml/main.qml", b"qml\\main.qml"))
    check("repo tool: `add` refuses a zip with a \\ in its names, as the Store does", subprocess.call(REPO_TOOL + ["add", clean, parts], **QUIET) != 0 and
          len(os.listdir(os.path.join(clean, "packages"))) == 1, os.listdir(os.path.join(clean, "packages")))

    # names that the code page of Windows has no letters for, in the path and for the app, with the output going to a file
    for letters in ("gitö", "gitÁ", "git日"):
        there = os.path.join(WORK, letters)
        shutil.copytree(clean, there)
        for a in (["init", "-q", "-b", "main"], ["-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "--allow-empty", "-m", "x"], ["remote", "add", "origin", "https://github.com/someuser/letters.git"]):
            subprocess.check_call(["git", "-C", there] + a, **QUIET)
        index_path = os.path.join(there, "spappstore.json")
        named = json.load(open(index_path, encoding="utf-8"))
        named["apps"][0]["name"] = "Żółw 日本"
        json.dump(named, open(index_path, "w", encoding="utf-8"), ensure_ascii=False)
        r = [subprocess.run(REPO_TOOL + [what, there], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for what in ("check", "list")]
        for folder, _, files in os.walk(os.path.join(there, ".git")):       # git's are read-only, and the next run could not delete them
            for n in files:
                os.chmod(os.path.join(folder, n), 0o600)
        check("repo tool: a folder and an app with any letters (%s)" % ascii(letters), [x.returncode for x in r] == [0, 0] and b"someuser/letters" in r[0].stdout and b"/tree/" not in r[0].stdout, [x.stdout[-400:] for x in r])
    named["apps"][0].update(name="Hello Test", versionCode="100")
    json.dump(named, open(index_path, "w", encoding="utf-8"))
    check("repo tool: `check` refuses a versionCode that is a text: the Store reads only a number", b"without quotes" in subprocess.run(REPO_TOOL + ["check", there], stdout=subprocess.PIPE).stdout)

    def raw_entry(pid, name, data, fname):
        open(os.path.join(repo, "packages", fname), "wb").write(data)
        return {"id": "0x%08X" % pid, "name": name, "version": "1", "versionCode": 1, "url": "packages/" + fname,
                "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def zip_of(files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for n, d in files.items():
                zf.writestr(n, d)
        return buf.getvalue()
    manifest = open(os.path.join(hello1, "ManifestFile.ini"), "rb").read()
    wrong_sum = dict(good, id="0x00000011", name="Wrong checksum", sha256="0" * 64)
    escape = raw_entry(0x00000012, "Path escape", zip_of({"ManifestFile.ini": manifest.replace(
        "0x00000010".encode("utf-16-le"), "0x00000012".encode("utf-16-le")), "Hello.exe": b"x", "../../escaped.txt": b"bad"}), "escape.zip")
    wrong_id = raw_entry(0x00000013, "Wrong ID", zip_of({"ManifestFile.ini": manifest, "Hello.exe": b"x"}), "wrongid.zip")
    foreign = dict(good, id="0x00000014", name="Factory app clash")
    self_app = dict(good, id="0x000000C1", name="Store itself")
    index["apps"] += [wrong_sum, escape, wrong_id, foreign, self_app,
                      {"id": "0x00000099", "name": "Plain http", "version": "1", "url": "http://example.com/a.zip",
                       "size": 10, "sha256": "0" * 64}]
    json.dump(index, open(os.path.join(repo, "spappstore.json"), "w", encoding="utf-8"))
    check("repo tool: a repository with bad packages fails its check",
          subprocess.call(REPO_TOOL + ["check", repo], **QUIET) != 0)

    # --- the stand-in unit ------------------------------------------------------------
    os.makedirs(os.path.join(root, STORE_APP))
    shutil.copy(os.path.join(certs, "good-ca.pem"), os.path.join(root, STORE_APP, "cacert.pem"))
    open(os.path.join(root, STORE_APP, "default-repos.txt"), "w").write("# shipped with the Store\n\n  someuser/defaults  \n#off someuser/extra\nnot an address\n")
    factory = os.path.join(root, "HDD3", "Qt", "0x00000014", "app")
    os.makedirs(factory)
    open(os.path.join(factory, "Factory.exe"), "wb").write(b"factory app, must never change")
    os.makedirs(os.path.join(root, "SD"))
    before_factory = tree_hash(os.path.join(root, "HDD3", "Qt", "0x00000014"))

    serve_repo(repo, WEB_PORT, certs)
    serve_repo(repo, BAD_PORT, certs, "other")
    serve_repo(clean, CLEAN_PORT, certs)
    trust = dict(os.environ, SSL_CERT_FILE=os.path.join(certs, "good-ca.pem"))
    check("repo tool: `check` of a published repository, given as a folder address without https://",
          subprocess.call(REPO_TOOL + ["check", "localhost:%d" % CLEAN_PORT], env=trust, **QUIET) == 0)
    r = subprocess.run(REPO_TOOL + ["check", "https://localhost:%d/spappstore.json" % WEB_PORT], env=trust, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    check("repo tool: `check` of a published repository with bad packages fails", r.returncode != 0 and b"would be refused" in r.stdout, r.stdout[-400:])
    spec = importlib.util.spec_from_file_location("repo_tool", os.path.join(APP, "tools", "repo-tool.py"))
    repo_tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(repo_tool)
    svc = start_service(root)
    try:
        s = state()
        check("service starts and answers", s["version"] and s["roots"] == 1, s)
        check("a first start takes the repositories shipped in default-repos.txt, written as a user would",
              [(x["label"], x["on"]) for x in s["repos"]] == [("someuser/defaults", True), ("someuser/extra", False)], s["repos"])
        api("/api/repo/remove?index=0", post=True)
        api("/api/repo/remove?index=0", post=True)
        base = "https://localhost:%d" % WEB_PORT

        # --- repositories -------------------------------------------------------------
        r = add_repo("http://localhost:%d/spappstore.json" % WEB_PORT)
        check("plain http repository refused", not r["ok"], r)
        r = add_repo("ftp://x/y")
        check("non-web address refused", not r["ok"], r)
        r = add_repo("someuser/some-repo")
        s = api("/api/state")
        check("user/repo expands to GitHub raw address", r["ok"] and s["repos"][0]["url"] ==
              "https://raw.githubusercontent.com/someuser/some-repo/main/spappstore.json", s["repos"])
        check("repository removed", api("/api/repo/remove?index=0", post=True)["ok"] and not api("/api/state")["repos"])

        # --- every way of writing an address ----------------------------------------
        raw = "https://raw.githubusercontent.com/"
        for typed, want, shown in (
                ("someuser/some-repo/", raw + "someuser/some-repo/main/spappstore.json", "someuser/some-repo"),
                ("someuser/some-repo@dev", raw + "someuser/some-repo/dev/spappstore.json", "someuser/some-repo@dev"),
                ("github.com/someuser/some-repo", raw + "someuser/some-repo/main/spappstore.json", "someuser/some-repo"),
                ("https://github.com/someuser/some-repo", raw + "someuser/some-repo/main/spappstore.json", "someuser/some-repo"),
                ("https://github.com/someuser/some-repo.git", raw + "someuser/some-repo/main/spappstore.json", "someuser/some-repo"),
                ("https://www.github.com/someuser/some-repo/tree/dev/car/apps", raw + "someuser/some-repo/dev/car/apps/spappstore.json",
                 "github.com/someuser/some-repo/tree/dev/car/apps"),
                ("https://github.com/someuser/some-repo/blob/dev/spappstore.json", raw + "someuser/some-repo/dev/spappstore.json", "someuser/some-repo@dev"),
                ("example.org/apps", "https://example.org/apps", "example.org/apps"),
                ("someuser.github.io/apps/spappstore.json", "https://someuser.github.io/apps/spappstore.json", "someuser.github.io/apps"),
                ("HTTPS://Example.org/x.json", "HTTPS://Example.org/x.json", "Example.org/x.json")):
            r = add_repo(typed)
            got = [x["url"] for x in api("/api/state")["repos"]]
            label = [x["label"] for x in api("/api/state")["repos"]]
            check("address %s" % typed, r["ok"] and got == [want] and repo_tool.expand_address(typed) == want,
                  (got or r, repo_tool.expand_address(typed)))
            back = repo_tool.expand_address(label[0]) if label else ""
            check("  shown as %s, which leads back to it" % shown, label == [shown] and
                  want.lower() in (back.lower(), (repo_tool.alt_address(back) or "").lower()), (label, back))
            api("/api/repo/remove?index=0", post=True)
        for typed in ("justoneword", "someuser/some-repo/extra/part", "some user/repo", "someuser/repo@", "http://example.org/apps"):
            r = add_repo(typed)
            check("address %s refused" % typed, not r["ok"] and not api("/api/state")["repos"] and
                  not repo_tool.url_allowed(repo_tool.expand_address(typed)), r)

        # --- an address that is not quite the index: the Store finds it and keeps what worked ---
        for sub in ("folder", os.path.join("branchy", "master")):
            os.makedirs(os.path.join(repo, sub))
            json.dump({"format": 1, "name": "Found in " + sub.replace(os.sep, "/"), "apps": []},
                      open(os.path.join(repo, sub, "spappstore.json"), "w"))
        open(os.path.join(repo, "other.json"), "w").write('{"some": "other json"}')
        add_repo("localhost:%d/folder/" % WEB_PORT)
        add_repo(base + "/branchy/main/spappstore.json")
        add_repo(base + "/folder/spappstore.json")
        add_repo(base + "/other.json")
        api("/api/refresh", post=True)
        f0, f1, f2, f3 = wait_job()["repos"]
        check("a folder address is completed with spappstore.json... unless the list already has that address",
              f0["loaded"] and f0["name"] == "Found in folder" and f0["url"] == base + "/folder" and f2["loaded"], f0)
        check("a missing main branch falls back to master, and the address is corrected",
              f1["loaded"] and f1["name"] == "Found in branchy/master" and f1["url"] == base + "/branchy/master/spappstore.json", f1)
        check("JSON that is not an index is reported as such", not f3["loaded"] and "does not hold" in f3["error"], f3)
        for _ in range(4):
            api("/api/repo/remove?index=0", post=True)
        add_repo(base + "/folder")
        api("/api/refresh", post=True)
        f0 = wait_job()["repos"][0]
        check("a completed address is saved", f0["loaded"] and f0["url"] == base + "/folder/spappstore.json" and
              open(os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "repos.txt")).read().split("\n") == ["#list 2", f0["url"], ""], f0)
        api("/api/repo/remove?index=0", post=True)
        check("repository added", add_repo(base + "/redirect/spappstore.json")["ok"])
        check("same repository twice refused", not add_repo(base + "/redirect/spappstore.json")["ok"])
        add_repo("https://localhost:%d/spappstore.json" % BAD_PORT)
        add_repo(base + "/missing.json")
        add_repo(base + "/chunked/spappstore.json")
        check("refresh starts", api("/api/refresh", post=True)["ok"])
        s = wait_job()
        r0, r1, r2, r3 = s["repos"]
        check("index read over HTTPS through a redirect", r0["loaded"] and r0["name"] == "Self-test repository", r0)
        check("entries with plain-http packages skipped", r0["apps"] == 6 and "skipped" in r0["error"], r0)
        check("server with an untrusted certificate refused", not r1["loaded"] and "trusted" in r1["error"], r1)
        check("missing index reported", not r2["loaded"] and "404" in r2["error"], r2)
        check("index read from a chunked reply", r3["loaded"] and r3["apps"] == 6, r3)
        apps = {(a["repo"], a["name"]): a for a in s["apps"]}
        check("summary text survives JSON", apps[(0, "Hello Test")]["summary"] == 'A "quoted" summary', apps[(0, "Hello Test")])
        check("factory ID shown as not ours", apps[(0, "Factory app clash")]["state"] == "foreign")
        check("the Store's own ID shown as itself", apps[(0, "Store itself")]["state"] == "self")

        # --- install -------------------------------------------------------------------
        def install(name, repo_index=0):
            a = apps[(repo_index, name)]
            r = api("/api/install?repo=%d&id=%s" % (repo_index, a["id"]), post=True)
            if not r["ok"]:
                return r["error"]
            return wait_job()["job"]["error"]
        qt = os.path.join(root, "HDD3", "Qt")
        err = install("Hello Test")
        target = os.path.join(qt, "0x00000010")
        check("install succeeds", err == "", err)
        check("installed files are byte-identical to the package", tree_hash(os.path.join(target, "app")) == tree_hash(hello1))
        check("data folder created", os.path.isdir(os.path.join(target, "data")))
        check("launcher and OTA icons written", all(os.path.isfile(os.path.join(root, "SD", "Qt", k, "0x00000010001.png"))
                                                     for k in ("APPICON", "OTAICON")))
        s = api("/api/state")
        check("state shows it installed and asks for a restart",
              s["restartNeeded"] and [a["state"] for a in s["apps"] if a["name"] == "Hello Test"][0] == "installed", s["installed"])
        check("work folder left empty", os.listdir(os.path.join(qt, "0x000000C1", "data", "tmp")) == [])

        for name, word in (("Wrong checksum", "checksum"), ("Path escape", "not allowed"), ("Wrong ID", "different app ID"),
                           ("Factory app clash", "left alone"), ("Store itself", "cannot replace itself")):
            err = install(name)
            check("refused: " + name, word in err, err)
        check("nothing escaped the app folder", not os.path.exists(os.path.join(qt, "escaped.txt")) and
              not os.path.exists(os.path.join(root, "HDD3", "escaped.txt")) and
              not any(os.path.isdir(os.path.join(qt, "0x000000%02X" % i)) for i in (0x11, 0x12, 0x13)))
        check("factory app untouched", tree_hash(os.path.join(qt, "0x00000014")) == before_factory)

        # --- update keeps the app's data ---------------------------------------------------
        open(os.path.join(target, "data", "settings.ini"), "w").write("keep me")
        in_use = hold(os.path.join(target, "data", "settings.ini"))                # so the data cannot be moved: it has to stay where it is
        hello2 = make_pkg(os.path.join(WORK, "hello-2"), 0x00000010, "Hello Test", 200, {"new-file.bin": os.urandom(70000)})
        subprocess.check_call(REPO_TOOL + ["add", repo, hello2, "--version", "2.0.0"], **QUIET)
        s = job("/api/refresh")
        apps = {(a["repo"], a["name"]): a for a in s["apps"]}
        check("newer version offered as an update", apps[(0, "Hello Test")]["state"] == "update", apps[(0, "Hello Test")])
        err = install("Hello Test", 3)                   # this time through the chunked repository
        check("update succeeds", err == "", err)
        check("updated files are byte-identical to the new package", tree_hash(os.path.join(target, "app")) == tree_hash(hello2))
        in_use.close()
        check("the app's data survived the update, also while it is in use", open(os.path.join(target, "data", "settings.ini")).read() == "keep me")

        # --- the record survives a restart of the service ----------------------------------
        svc.terminate(); svc.wait()
        svc = start_service(root)
        s = state()
        check("repositories and installed apps remembered", len(s["repos"]) == 4 and
              [i["version"] for i in s["installed"]] == ["2.0.0"], s["installed"])

        # --- going online: the reason, and the switch -----------------------------------
        def as_page(**headers):
            """what a web page on the unit would get: the status"""
            try:
                return urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/allow?on=1" % API_PORT, method="POST", data=b"", headers=headers), timeout=10).status
            except urllib.error.HTTPError as e:
                return e.code
        got = [as_page(Origin="https://example.org"), as_page(Origin="null"), as_page(Referer="https://example.org/x"), as_page(Host="example.org:%d" % API_PORT), as_page(Host="127.0.0.1.example.org")]
        check("a web page on the unit cannot ask for anything", got == [403] * 5 and api("/api/state")["allowed"] is False, got)
        check("internet permission is off until it is asked for", api("/api/state")["allowed"] is False)
        ok = api("/api/allow?on=1", post=True)["ok"] and api("/api/state")["allowed"] is True
        mark = os.path.join(qt, "0x000000C1", "data", "allow-internet")
        ok = ok and os.path.isfile(mark) and api("/api/allow?on=0", post=True)["ok"]
        check("internet permission can be given and taken back", ok and not os.path.exists(mark) and api("/api/state")["allowed"] is False)
        n = len(api("/api/state")["repos"])
        add_repo("https://127.0.0.1:1/x.json")
        add_repo("https://no-such-host.invalid/x.json")
        api("/api/refresh", post=True)
        e = [r["error"] for r in wait_job()["repos"]][n:]
        check("a refused connection and an unknown name are told apart", "127.0.0.1: refused by the server, error 10061" in e[0] and "name lookup: name not found" in e[1], e)
        api("/api/repo/remove?index=%d" % n, post=True); api("/api/repo/remove?index=%d" % n, post=True)

        # --- restart ---------------------------------------------------------------------
        r = api("/api/reboot", post=True)
        time.sleep(1.5)
        text = open(os.path.join(qt, "0x000000C1", "data", "store.log"), errors="replace").read()
        check("restart is accepted, and on a PC only written to the log", r["ok"] and ("IOCTL_HAL_REBOOT" if UNIT else "restart: only done on a unit") in text, (r, text[-300:]))

        # --- the logs to a USB stick --------------------------------------------------------
        save = lambda: api("/api/logs/save", post=True)
        r = save()
        check("logs: without a USB stick it says so", not r["ok"] and "No USB stick" in r["error"], r)
        text = "entering the event loop" if UNIT else "the screen's log"
        view = None if UNIT else open(os.path.join(root, STORE_APP, "..", "data", "view.log"), "w")       # held open, as the screen does, which there is one of on a unit
        if view:
            view.write(text); view.flush()
        os.makedirs(os.path.join(root, "UH10"))
        os.makedirs(os.path.join(root, "UHU"))                                          # no stick
        shared = os.path.join(root, "HDD3", "homebrew", "logs")                         # the folder all apps share (ihu/applog.h)
        now = open(os.path.join(shared, "Homebrew", "service.log"), errors="replace").read()
        check("logs: the service writes to the shared folder too", now.startswith("==== Homebrew service, 20") and "listening on" in now, now[:200])
        r = save()
        d = os.path.join(root, "UH10", "SPAppstore-logs")
        read = lambda *p: open(os.path.join(d, *p), encoding="utf-8", errors="replace").read()
        check("logs: saved to the stick while they are being written", r["ok"] and "SPAppstore-logs\\0001" in r["said"] and r["said"].startswith("2 logs") and
              text in read("0001", "view.log") and "listening on" in read("0001", "store.log") and not os.listdir(os.path.join(root, "UHU")), r)
        r = save()
        check("logs: a second time gets a folder of its own", r["ok"] and sorted(os.listdir(d)) == ["0001", "0002"], r)
        if view:
            view.close()
        shutil.rmtree(d)
        open(d, "w").close()                                                            # in the way of the folder
        r = save()
        check("logs: a stick that cannot be written to is reported", not r["ok"] and "cannot be written" in r["error"], r)

        # --- the switch "Match the ambient light"
        off = os.path.join(root, os.path.dirname(STORE_APP), "data", "mood-off")
        was = state()["mood"], os.path.isfile(off)
        api("/api/mood?on=0", post=True)
        check("ambient light: on as shipped; off is kept in the file that the view looks for", was == (True, False) and state()["mood"] is False and os.path.isfile(off), was)
        api("/api/mood?on=1", post=True)
        check("ambient light: and on again", state()["mood"] is True and not os.path.isfile(off))

        # --- the switch "Show app details" -------------------------------------------------
        it = lambda s, where: [a for a in s[where] if int(a["id"], 16) == 0x10][0]
        s = state()
        check("details: off as shipped, and not told", s["details"] is False and "sha256" not in it(s, "apps") and "folder" not in it(s, "installed"), s["details"])
        api("/api/details?on=1", post=True)
        s = state()
        a, b = it(s, "apps"), it(s, "installed")
        check("details: the package's address and SHA-256, and the app's folder", s["details"] is True and a["url"].startswith("https://localhost:") and re.fullmatch("[0-9a-f]{64}", a["sha256"]) and "0x00000010" in b["folder"], (a, b))
        kept = os.path.isfile(os.path.join(root, os.path.dirname(STORE_APP), "data", "details")) or any("details" in f for _, _, f in os.walk(root))
        api("/api/details?on=0", post=True)
        check("details: kept for the next start until it is off again", kept and state()["details"] is False and not any("details" in f for _, _, f in os.walk(root)))

        # --- how the screen lists the apps ---------------------------------------------------
        check("view: a list as shipped", state()["view"] == "list", state()["view"])
        r = api("/api/view?as=pictures", post=True)
        kept = [os.path.join(d, "view") for d, _, f in os.walk(root) if "view" in f]
        check("view: the choice is told, and kept for the next start", r["ok"] and state()["view"] == "pictures" and len(kept) == 1 and open(kept[0]).read() == "pictures", (r, kept))
        r = api("/api/view?as=nonsense", post=True)
        check("view: one that there is not is refused, and changes nothing", not r["ok"] and "no such view" in r["error"] and state()["view"] == "pictures", r)
        api("/api/view?as=list", post=True)
        check("view: and back", state()["view"] == "list")

        # --- uninstall --------------------------------------------------------------------
        r = api("/api/uninstall?id=0x00000014", post=True)
        err = wait_job()["job"]["error"]
        check("removing an app the Store did not install is refused", "Only apps installed by the Store" in err, err)
        running = os.path.join(root, "running")            # what else runs in the unit; on an emulated one the service asks its toolhelp.dll
        open(running, "w").write("Radio.exe\nHELLO.exe\n")
        r = api("/api/uninstall?id=0x00000010", post=True)
        told = [i["id"] for i in state()["installed"] if i.get("inUse")]
        check("an app whose screen runs is not removed", not r["ok"] and "app that is open" in r["error"] and "0x00000010" in told and os.path.exists(target), (r, told))
        open(running, "w").write("Radio.exe\nHello.exe2\n")
        api("/api/uninstall?id=0x00000010", post=True)
        err = wait_job()["job"]["error"]
        check("uninstall succeeds", err == "" and not os.path.exists(target), err)
        check("icons removed", not any(os.path.exists(os.path.join(root, "SD", "Qt", k, "0x00000010001.png")) for k in ("APPICON", "OTAICON")))
        check("factory app still untouched", tree_hash(os.path.join(qt, "0x00000014")) == before_factory)
    finally:
        svc.terminate()
        svc.wait()
