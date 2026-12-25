"""Apps made for some IHU versions only: what each kind of unit lists, offers and refuses.
And packages that say themselves what they are."""
import zipfile

from harness import *


def own_words():
    """packages with a store.json, and VBFs"""
    own = os.path.join(WORK, "own-repo")
    subprocess.check_call(REPO_TOOL + ["init", own, "--name", "Own words"], **QUIET)
    listed = lambda: {a["id"]: a for a in json.load(open(os.path.join(own, "spappstore.json"), encoding="utf-8"))["apps"]}
    pkg = make_pkg(os.path.join(WORK, "own-36"), 0x36, "Own", 100, {"store.json": json.dumps(
        {"version": "1.2.3", "summary": "Says it itself", "author": "Someone", "ihu": ["3.2", "3.0"]}).encode()})
    ok = subprocess.call(REPO_TOOL + ["add", own, pkg], **QUIET) == 0
    a = listed().get("0x00000036", {})
    check("store.json: a package that says what it is needs no options", ok and [a.get(k) for k in ("version", "summary", "author", "ihu")] ==
          ["1.2.3", "Says it itself", "Someone", ["3.0", "3.2"]], a)
    subprocess.call(REPO_TOOL + ["add", own, pkg, "--summary", "Mine", "--ihu", "all"], **QUIET)
    a = listed().get("0x00000036", {})
    check("store.json: an option on the command line wins", a.get("summary") == "Mine" and "ihu" not in a and a.get("author") == "Someone", a)
    open(os.path.join(pkg, "store.json"), "w").write('{"ihu": ["3,0"]}')
    check("store.json: a mistake in it is refused", subprocess.call(REPO_TOOL + ["add", own, pkg], **QUIET) != 0)
    app37, made = make_pkg(os.path.join(WORK, "own-37"), 0x37, "From VBF", 100), os.path.join(WORK, "own-vbf")
    subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", app37, made], **QUIET)
    files = os.listdir(made)
    vbf = os.path.join(made, files[0])
    seen = subprocess.run([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "info", vbf], capture_output=True, text=True).stdout
    check("VBF for a USB stick: one file, with the app for HDD3 and its icons for SD", len(files) == 1 and "M=02" in seen and
          0 < seen.find("P=HDD3\\deploytemp\\") < seen.find("app\\ManifestFile.ini") < seen.find("P=SD\\deploytemp\\")
          < seen.find("APPICON\\0x00000037001.png") < seen.find("OTAICON\\0x00000037001.png"), seen[-900:])
    packed = os.path.join(WORK, "own-usb-pack")
    subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", app37, packed, "--usb-pack"], **QUIET)
    other = os.path.join(packed, os.listdir(packed)[0])
    seen = subprocess.run([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "info", other], capture_output=True, text=True).stdout
    rows = [l for l in seen.splitlines() if l.startswith("module")]
    check("VBF in vbf-usb-pack's container: DATA, not packed, one module for each file, the manifest first, only the app's folder",
          "32218469" in seen and "DATA" in seen and "0x00\n" in seen and rows and all("B=CDDB " in r and "N=00000001" in r and
          "P=HDD4\\z\\..\\..\\HDD3\\Qt\\0x00000037\\app\\" in r for r in rows)
          and seen.splitlines()[seen.splitlines().index(rows[0]) + 1].endswith("  ManifestFile.ini"), seen[-900:])
    usb_repo = os.path.join(WORK, "own-usb-repo")
    subprocess.check_call(REPO_TOOL + ["init", usb_repo, "--name", "USB pack"], **QUIET)
    check("VBF in vbf-usb-pack's container: `add` reads it", subprocess.call(REPO_TOOL + ["add", usb_repo, other, "--version", "1.0"], **QUIET) == 0)
    ok = subprocess.call(REPO_TOOL + ["add", own, vbf, "--version", "2.0", "--summary", "Was a VBF", "--ihu", "3.0", "--zip"], **QUIET) == 0
    a = listed().get("0x00000037", {})
    with zipfile.ZipFile(os.path.join(own, a.get("url", "x"))) as zf:
        inside = {n: zf.read(n) for n in zf.namelist()}
    about = json.loads(inside.pop("store.json", b"{}"))
    same = {os.path.relpath(os.path.join(d, f), app37).replace(os.sep, "/"): open(os.path.join(d, f), "rb").read() for d, _, fs in os.walk(app37) for f in fs}
    check("VBF: `add` takes the app out of it unchanged and writes down what was said about it", ok and inside == same and
          about == {"version": "2.0", "summary": "Was a VBF", "ihu": ["3.0"]} and a["ihu"] == ["3.0"], (sorted(inside), about))
    broken = bytearray(open(vbf, "rb").read()); broken[-20] ^= 1
    open(vbf, "wb").write(broken)
    check("VBF: a damaged one is refused", subprocess.call(REPO_TOOL + ["add", own, vbf], **QUIET) != 0)


def versions(certs):
    root, app = make_unit("unit-ihu", certs)
    repo, windows = os.path.join(WORK, "ihu-repo"), os.path.join(root, "Windows")
    os.makedirs(windows)
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "IHU test"], **QUIET)
    path = os.path.join(repo, "spappstore.json")
    read = lambda: json.load(open(path, encoding="utf-8"))
    for pid, name, ihu in ((0x31, "Every", None), (0x32, "Old", "3.0"), (0x33, "New", "3.2,3.1"), (0x34, "Both", "3.0,3.2"), (0x35, "Broken", None)):
        pkg = make_pkg(os.path.join(WORK, "ihu-%x" % pid), pid, name, 100)
        subprocess.check_call(REPO_TOOL + ["add", repo, pkg] + (["--ihu", ihu] if ihu else []), **QUIET)
    by = {a["name"]: a for a in read()["apps"]}
    check("IHU versions: `add --ihu` writes them in order, and nothing when it is left out",
          "ihu" not in by["Every"] and by["New"]["ihu"] == ["3.1", "3.2"], by)
    subprocess.check_call(REPO_TOOL + ["add", repo, os.path.join(WORK, "ihu-32")], **QUIET)
    check("IHU versions: an update keeps them", [a.get("ihu") for a in read()["apps"] if a["name"] == "Old"] == [["3.0"]])
    check("IHU versions: `add` refuses one that does not exist", subprocess.call(REPO_TOOL + ["add", repo, os.path.join(WORK, "ihu-32"), "--ihu", "4.0"], **QUIET) != 0)
    check("IHU versions: `test` tries each app on a unit it is made for", subprocess.call(REPO_TOOL + ["test", repo], **QUIET) == 0)
    index = read()
    for a in index["apps"]:
        if a["name"] == "Broken":
            a["ihu"] = ["3,0"]
    json.dump(index, open(path, "w", encoding="utf-8"))
    check("IHU versions: `check` reports a mistyped one", subprocess.call(REPO_TOOL + ["check", repo], **QUIET) != 0)
    web = serve_repo(repo, WEB_PORT, certs)

    proc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        for drivers, shown, good in ((["DDI_SGX.dll"], "3.0", {"Every", "Old", "Both"}), (["DDI_RGX.dll"], "3.1, 3.2", {"Every", "New", "Both"}),
                                     ([], "", {"Every"}), (["DDI_SGX.dll", "DDI_RGX.dll"], "", {"Every"})):
            for f in os.listdir(windows):
                os.remove(os.path.join(windows, f))
            for f in drivers:
                open(os.path.join(windows, f), "wb").close()
            s = job("/api/refresh")
            what = "IHU %s" % shown if shown else "a unit with %d known drivers" % len(drivers)
            check("%s: every app stays listed, only the right ones are supported" % what, s["ihu"] == shown and len(s["apps"]) == 5 and
                  {a["name"] for a in s["apps"] if a["supported"]} == good, (s["ihu"], s["apps"]))
            wrong = []
            for a in s["apps"]:
                err = job("/api/install?repo=0&id=" + a["id"])["job"]["error"]
                there = os.path.exists(os.path.join(root, "HDD3", "Qt", a["id"]))
                if there != (a["name"] in good) or bool(err) == there or (not there and shown and "Your IHU is not supported" not in err):
                    wrong.append((a["name"], err, there))
                if there:
                    job("/api/uninstall?id=" + a["id"])
            check("%s: the service itself installs those and refuses the rest" % what, not wrong, wrong)
        for f in os.listdir(windows):
            os.remove(os.path.join(windows, f))
        open(os.path.join(windows, "DDI_RGX.dll"), "wb").close()
        s = job("/api/refresh")
        no = api("/api/ihu?version=3.0", post=True)
        yes = api("/api/ihu?version=3.2", post=True)
        n = api("/api/state")
        check("3.1 or 3.2: the user can say which, but not one the hardware rules out", s["ihu"] == "3.1, 3.2" and not no["ok"] and yes["ok"] and
              n["ihu"] == "3.2" and n["ihuCan"] == "3.1, 3.2", (s["ihu"], no, yes, n["ihu"]))
        proc.terminate(); proc.wait()
        proc = start_service(root)
        n = state()
        check("3.1 or 3.2: the choice is remembered", n["ihu"] == "3.2", n["ihu"])
        os.remove(os.path.join(root, "HDD3", "Qt", "0x000000C1", "data", "ihu"))
        for board, shown in (("5 65536", "3.2"), ("4 65536", "3.1, 3.2"), ("5 131072", "3.1, 3.2")):
            open(os.path.join(root, "board"), "w").write(board)
            proc.terminate(); proc.wait()
            proc = start_service(root)
            n = state()
            check("3.1 or 3.2: board %s: %s" % (board, "known as a 3.2, nobody is asked" if shown == "3.2" else "not known, the user is asked"),
                  n["ihu"] == shown and n["ihuCan"] == shown and n["board"].startswith("revision " + board[0]), (n["ihu"], n["board"]))
        api("/api/ihu?version=3.1", post=True)            # wrongly chosen while the board was not known
        s = api("/api/state")
        open(os.path.join(root, "board"), "w").write("5 65536")
        proc.terminate(); proc.wait()
        proc = start_service(root)
        n = state()
        no = api("/api/ihu?version=3.1", post=True)
        check("3.1 or 3.2: a known board outranks what the user chose before", s["ihu"] == "3.1" and n["ihu"] == "3.2" and not no["ok"], (s["ihu"], n["ihu"], no))
        job("/api/refresh")
        os.rename(os.path.join(windows, "DDI_RGX.dll"), os.path.join(windows, "DDI_SGX.dll"))
        s = job("/api/refresh")
        check("3.1 or 3.2: the choice does not outrank the hardware", s["ihu"] == "3.0", s["ihu"])
        off = {a["name"] for a in s["apps"] if a["supported"]}
        api("/api/ihu-any?on=1", post=True)
        proc.terminate(); proc.wait()
        proc = start_service(root)
        n = state()
        by = {a["name"]: a for a in n["apps"]} or {a["name"]: a for a in job("/api/refresh")["apps"]}
        err = job("/api/install?repo=0&id=0x00000033")["job"]["error"]
        check("override: with the checks off every app can be installed, and is still marked; it is remembered", n["ihuAny"] and "New" not in off and
              by["New"]["supported"] and not by["New"]["madeFor"] and by["Old"]["madeFor"] and err == "" and
              os.path.exists(os.path.join(root, "HDD3", "Qt", "0x00000033")), (by.get("New"), err))
        job("/api/uninstall?id=0x00000033")
        api("/api/ihu-any?on=0", post=True)
        err = job("/api/install?repo=0&id=0x00000033")["job"]["error"]
        check("override: with the checks on again it is refused", "Your IHU is not supported" in err and not api("/api/state")["ihuAny"], err)
        web.shutdown(); web.server_close()
        s = job("/api/refresh")
        check("without a connection the apps listed before stay, with the reason", len(s["apps"]) == 5 and not s["repos"][0]["loaded"] and
              s["repos"][0]["error"].startswith("Cannot reach"), (s["repos"], len(s["apps"])))
    finally:
        proc.terminate(); proc.wait()


def run(certs):
    own_words()
    versions(certs)
