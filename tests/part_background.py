"""Updates without anybody opening the Store: the test run, the updates, and everything that switches them off."""
import mmap
import struct
import threading
from harness import *

A, B, C, D = 0x91, 0x92, 0x93, 0x94


class View(threading.Thread):
    """the screen's side of core/net/permit.h: grants all, and says whether it can be seen"""
    def __init__(self, name):
        threading.Thread.__init__(self, daemon=True)
        self.name, self.hidden, self.asked = name, 0, 0
        self.block = mmap.mmap(-1, 436, tagname=name)
        self.start()

    def put(self, at, value):
        self.block[at:at + 4] = struct.pack("<I", value & 0xFFFFFFFF)

    def run(self):
        while True:
            self.put(432, self.hidden)
            self.put(0, ticks() or 1)
            want = self.block[4:8]
            if want != self.block[264:268]:
                self.asked += 1
                self.put(268, 1)
                self.block[264:268] = want
            time.sleep(0.05)


def run(certs, part="background"):
    """three parts that run side by side: the way it goes ("background"), what switches it off ("backguard"), the stick and Homebrew itself ("backself")"""
    root, app = make_unit("unit", certs)
    data = os.path.join(os.path.dirname(app), "data")
    repo = os.path.join(WORK, "repo")
    if not UNIT:
        shutil.copytree(store_package(os.path.join(WORK, "store"), SVC, store_version(), b"x", certs), app, dirs_exist_ok=True)
    else:
        shutil.copy(os.path.join(APP, "build", "pkg", "ManifestFile.ini"), app)
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Background test"], **QUIET)
    names = {A: "Runs", B: "Divides", C: "Other", D: "Breaks"}

    def publish(i, v, code, broken=False):
        folder = make_pkg(os.path.join(WORK, "app-%x-%d" % (i, v)), i, names[i], v, {"Hello.exe": code})
        with open(os.path.join(folder, "ManifestFile.ini"), "rb") as f:
            text = f.read().decode("utf-16")
        text = text.replace("[Common]\r\r\n", '[Common]\r\r\nServiceProcessName1\t\t= "HelloService.exe"\r\r\n', 1)
        open(os.path.join(folder, "ManifestFile.ini"), "wb").write(text.encode("utf-16"))
        subprocess.check_call(REPO_TOOL + ["add", repo, folder, "--version", "%d.0" % (v // 100)], **QUIET)
        if broken:                                          # what the index says is not what comes
            index = json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))
            for a in index["apps"]:
                if int(str(a["id"]), 0) == i:
                    a["sha256"] = "0" * 64
            json.dump(index, open(os.path.join(repo, "spappstore.json"), "w", encoding="utf-8"))
    for i in names:
        publish(i, 100, RUNS)
    serve_repo(repo, WEB_PORT, certs)
    boot, step, status, record = (os.path.join(root, "boot"), os.path.join(data, "background-step"), os.path.join(data, "background"), os.path.join(data, "background-test.txt"))
    manifest = os.path.join(app, "ManifestFile.ini")

    def boots(path=manifest):
        """does the unit start the service of this app?"""
        for _ in range(40):                                 # it is replaced as a whole, and then not there for a moment
            text = soon(lambda: open(path, "rb").read())
            if text:
                break
            time.sleep(0.05)
        return "ServiceProcessName" in text.decode("utf-16")
    of = lambda i: os.path.join(root, "HDD3", "Qt", "0x%08X" % i, "app", "ManifestFile.ini")
    log = lambda: open(os.path.join(data, "store.log"), errors="replace").read()
    svc = [None]

    def stop():
        if svc[0]:
            svc[0].terminate(); svc[0].wait()
        if not UNIT:
            stop_services()
        time.sleep(0.4)

    def start(with_unit=True, *more):
        """the car is started: with the unit, or later by the Store"""
        stop()
        if with_unit:
            open(boot, "w").write(str((ticks() - 70000) & 0xFFFFFFFF))
        elif os.path.exists(boot):
            os.remove(boot)
        svc[0] = subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT), "--quick"] + list(more), **QUIET) if not UNIT else start_service(root, *(["--boot"] if with_unit else []))
        return state()["background"]

    def until(what, limit=60 if UNIT else 20):
        end = time.time() + limit
        while time.time() < end:
            try:
                s = api("/api/state")
                if what(s):
                    return s
            except OSError:
                pass
            time.sleep(0.05)
        return api("/api/state")
    bg = lambda **want: (lambda s: all(s["background"][k] == v for k, v in want.items()))
    version = lambda s, i: [a["version"] for a in s["installed"] if int(a["id"], 16) == i][0]

    def enable():
        r = api("/api/background?on=1", post=True)
        return r, until(lambda s: s["background"]["state"] != "first" and not s["background"]["running"])["background"]

    try:
        b = start(False)
        if UNIT == "3.2":                                   # there is no board to read here, and without one it could be a 3.1: the strict way
            open(os.path.join(data, "ihu"), "w").write("3.2")
            b = start(False)
        check("off as shipped, and the unit does not start the service", b["state"] == "off" and not boots(), b)
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        for i in names:
            job("/api/install?repo=0&id=0x%x" % i)
        r = api("/api/background?on=1", post=True)
        check("it needs the internet permission first", not r["ok"] and "internet access" in r["error"], r)
        api("/api/allow?on=1", post=True)

        def ready():
            enable()
            start()
            until(bg(state="on", running=False))
        if part != "background":
            (guards if part == "backguard" else stick)(locals())
            return

        # ---- the test run, first part
        index = open(os.path.join(repo, "spappstore.json"), encoding="utf-8").read()
        os.rename(os.path.join(repo, "spappstore.json"), os.path.join(repo, "away"))
        r, b = enable()
        check("a test that does not get through leaves it off, and says at which step", r["ok"] and b["state"] == "off" and "Reading the repositories" in b["off"] and not boots() and not os.path.exists(step), b)
        check("the record has the step", "begin Reading the repositories" in open(record).read() and "FAILED Reading the repositories" in open(record).read(), open(record).read())
        os.rename(os.path.join(repo, "away"), os.path.join(repo, "spappstore.json"))
        r, b = enable()
        text = open(record).read()
        check("the first part gets through: files, repositories, a download", r["ok"] and b["state"] == "second" and b["off"] == "" and all("done  " + s in text for s in ("Writing files", "Reading the repositories", "Downloading and checking an app")), (b, text))
        check("then the unit is told to start the service, and nothing was installed", boots() and "complete" not in text and state()["job"]["kind"] == "test", text)

        # ---- the second part: only when the unit starts it
        publish(A, 200, TABLE)
        publish(B, 200, DIVIDES)
        publish(D, 200, RUNS, broken=True)
        start(False)
        time.sleep(4)
        s = api("/api/state")
        check("the second part does not run in a service the unit did not start with", s["background"]["state"] == "second" and version(s, A) == "1.0", s["background"])
        b = start()
        check("at the start of the car there is a mark at once", os.path.exists(step) and " start" in open(step).read(), b)
        s = until(bg(state="on", running=False))
        text = open(record).read()
        check("the second part gets through, and the record ends with complete", s["background"]["state"] == "on" and text.endswith("complete %d\n" % store_version()) and not os.path.exists(step), (s["background"], text))
        check("no update at that start", version(s, A) == "1.0" and version(s, B) == "1.0", s["installed"])

        # ---- the updates
        start()
        s = until(lambda s: len(s["queue"]) == 3 and s["background"]["last"] != "" and not s["background"]["running"])
        q = {int(e["id"], 16): e for e in s["queue"]}
        check("at the next start apps are updated without anybody asking", version(s, A) == "2.0" and q.get(A, {}).get("state") == "done" and s["background"]["state"] == "on", (s["background"], s["queue"]))
        strict = not (UNIT == "3.2")
        check("a program with an instruction the processor lacks is not installed" if strict else "a Cortex-A15 divides", (version(s, B) == "1.0" and "udiv" in q.get(B, {}).get("error", "")) if strict else version(s, B) == "2.0", q.get(B))
        check("nor a download with another checksum; the others go on", version(s, D) == "1.0" and "checksum" in q.get(D, {}).get("error", "") and version(s, C) == "1.0", q.get(D))
        check("the version before is kept", [a["previous"] for a in s["installed"] if int(a["id"], 16) == A][0]["version"] == "1.0", s["installed"])
        check("no mark is left", not os.path.exists(step))
        start()
        time.sleep(1)
        s = until(lambda s: not s["background"]["running"] and s["background"]["step"] == "" and "0 app(s) to update" in log())
        check("what failed is not tried again", s["queue"] == [] and s["background"]["state"] == "on", (s["queue"], s["background"]))
        # ---- another repository has the same app with a higher number: what is tried once is the version that was to go in
        index = json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))
        for a in index["apps"]:
            a["versionCode"] = 900
        os.makedirs(os.path.join(repo, "others"), exist_ok=True)
        json.dump(index, open(os.path.join(repo, "others", "spappstore.json"), "w", encoding="utf-8"))
        add_repo("https://localhost:%d/others/spappstore.json" % WEB_PORT)
        publish(D, 300, RUNS, broken=True)
        rounds = lambda: log().count("app(s) to update")
        over = lambda n: until(lambda s: rounds() > n and not s["background"]["running"])
        n = rounds()
        start()
        s = over(n)
        first = [(int(e["id"], 16), e["state"]) for e in s["queue"]]
        n = rounds()
        start()
        s = over(n)
        check("an update that fails is tried once, whatever another repository has", first == [(D, "failed")] and s["queue"] == [], (first, s["queue"]))
        api("/api/repo/remove?index=1", post=True)
        if not UNIT:                                        # there, a service without --boot is one that the Store started
            publish(A, 250, RUNS)
            start(False)
            s = until(lambda s: version(s, A) != "2.0" and not s["background"]["running"])
            check("a service that the unit starts long after itself updates too", s["background"]["state"] == "on" and [a["versionCode"] for a in s["installed"] if int(a["id"], 16) == A] == [250] and not os.path.exists(step), (s["background"], s["installed"]))

        # ---- waking up
        publish(C, 200, RUNS)
        if not UNIT:
            open(os.path.join(root, "slept"), "w").close()
            s = until(lambda s: version(s, C) == "2.0" and not s["background"]["running"])
            check("a unit that wakes up updates too", version(s, C) == "2.0", s["background"])
            os.remove(os.path.join(root, "slept"))
            # ---- the report about the hardware never goes out in a round, also when the screen's refresh before it could not begin
            posts = []
            def do_post(self):
                posts.append(self.path)
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")
            Handler.do_POST = do_post
            stop()
            open(os.path.join(data, "telemetry"), "w").write("1")
            start(True, "--telemetry", "https://localhost:%d/v1/report" % WEB_PORT)
            until(bg(running=False))
            job("/api/uninstall?id=0x%x" % C)
            Handler.hold.set()
            api("/api/install?repo=0&id=0x%x" % C, post=True)
            asked = api("/api/refresh", post=True)
            Handler.hold.clear()
            wait_job()
            none = list(posts)
            open(os.path.join(root, "slept"), "w").close()
            n = len([x for x in Handler.asked if x.endswith("spappstore.json")])
            until(lambda s: len([x for x in Handler.asked if x.endswith("spappstore.json")]) > n and not s["job"]["running"] and not s["background"]["running"])      # the round has read the repositories
            time.sleep(2)
            os.remove(os.path.join(root, "slept"))
            in_round = list(posts)
            job("/api/refresh")
            time.sleep(1.5)
            check("the hardware report waits for the screen's next refresh", not asked["ok"] and none == [] and in_round == [] and posts == ["/v1/report"], (asked, none, in_round, posts))
        else:
            start()
            s = until(lambda s: version(s, C) == "2.0" and not s["background"]["running"])
            check("a later update comes at a later start", version(s, C) == "2.0", s["background"])
    finally:
        stop()


def guards(x):
    """a crash, a record that is not complete, the user"""
    start, stop, until, bg, ready, enable, boots, of, svc = (x[n] for n in ("start", "stop", "until", "bg", "ready", "enable", "boots", "of", "svc"))
    root, app, data, step, status, record, manifest, log, publish, certs = (x[n] for n in ("root", "app", "data", "step", "status", "record", "manifest", "log", "publish", "certs"))
    ready()
    # ---- crashes
    api("/api/autostart?id=0x91", post=True)
    publish(A, 300, RUNS)
    Handler.hold.set()                                      # else it is over in a fifth of a second, which can be missed
    start()
    s = until(lambda s: s["background"]["step"].startswith("Updating"))
    check("an update is going on", s["background"]["step"] == "Updating Runs" and s["job"]["running"], s["background"])
    svc[0].kill(); svc[0].wait()
    if not UNIT:
        stop_services()
    Handler.hold.clear()
    there = os.path.exists(step)
    b = start()
    check("a service that ends in the middle of an update switches it off at the next start", there and b["state"] == "off" and "Updating Runs" in b["off"], (there, b))
    check("the unit does not start the service any more, not for the app that starts with the car either", not boots() and state()["autostart"] == "0x00000000" and not os.path.exists(status))
    check("nor the service of the app that was updated", not boots(of(A)) and boots(of(D)))
    time.sleep(3)
    check("and nothing is updated", state()["queue"] == [] and not os.path.exists(step), state()["queue"])
    b = start()
    check("the reason stays until it is read", "Updating Runs" in b["off"], b)
    api("/api/background/seen", post=True)
    check("and then goes", state()["background"]["off"] == "" and start(False)["off"] == "")

    ready()
    b = start()
    svc[0].kill(); svc[0].wait()
    if not UNIT:
        stop_services()
    b = start()
    check("a crash right after the start of the unit switches it off", b["state"] == "off" and "Starting with the car" in b["off"] and not boots(), b)
    ready()
    stop()
    for what, cut in (("cut off", lambda t: t[:len(t) - 12]), ("empty", lambda t: "")):
        whole, st = open(record, newline="").read(), open(status).read()
        open(record, "w", newline="").write(cut(whole))
        if os.path.exists(step):
            os.remove(step)                             # of the start that was just stopped
        b = start()
        check("a record of the test that is %s: no updates" % what, b["state"] == "off" and "not complete" in b["off"] and not boots(), b)
        stop()
        open(record, "w", newline="").write(whole); open(status, "w").write(st)
    open(step, "w").close()
    b = start()
    check("a mark with nothing in it counts, too", b["state"] == "off", b)
    r, b = enable()
    api("/api/background?on=0", post=True)
    b = until(bg(state="off", running=False))["background"]
    check("the user can switch it off", b["state"] == "off" and b["off"] == "" and not boots() and not os.path.exists(status), b)



def stick(x):
    """the recovery stick, and Homebrew's own update"""
    start, stop, until, bg, ready, enable, boots, of, svc = (x[n] for n in ("start", "stop", "until", "bg", "ready", "enable", "boots", "of", "svc"))
    root, app, data, step, status, record, manifest, log, publish, certs = (x[n] for n in ("root", "app", "data", "step", "status", "record", "manifest", "log", "publish", "certs"))
    # ---- the recovery stick
    ready()
    api("/api/autostart?id=0x93", post=True)
    before = boots(of(C)) and boots(of(D)) and boots()
    os.makedirs(os.path.join(root, "UH1", "for the car"))
    open(os.path.join(root, "UH1", "for the car", "Homebrew_v1.2.0.vbf"), "w").write("x")
    open(os.path.join(root, "UH1", "my homebrew_recovery.txt"), "w").close()
    time.sleep(2)
    check("a stick with other files changes nothing", state()["background"]["state"] == "on")
    os.rename(os.path.join(root, "UH1"), os.path.join(root, "away"))
    time.sleep(1.5)
    open(os.path.join(root, "away", "for the car", "homebrew_recovery"), "w").close()
    os.rename(os.path.join(root, "away"), os.path.join(root, "UH1"))
    s = until(bg(state="off"))
    b = s["background"]
    check("an empty file named homebrew_recovery, without an ending, switches it off", before and b["state"] == "off" and "recovery stick" in b["off"] and b["stick"] == "homebrew_recovery", b)
    until(lambda s: not boots(of(D)))
    check("and every other homebrew service", not boots() and not boots(of(C)) and not boots(of(D)) and s["autostart"] == "0x00000000", s["autostart"])
    r = [api(p, post=True) for p in ("/api/background?on=1", "/api/autostart?id=0x93")]
    check("with it in, neither can be switched on", not any(x["ok"] for x in r) and all("stick" in x["error"] for x in r), r)
    shutil.rmtree(os.path.join(root, "UH1"))
    until(bg(stick=""))
    ready()
    os.makedirs(os.path.join(root, "UH2"))
    open(os.path.join(root, "UH2", "Homebrew_Recovery (1).txt"), "w").close()
    publish(A, 400, RUNS)
    b = start()
    time.sleep(3)
    s = api("/api/state")
    check("a stick that is in when the car is started: no update", s["background"]["state"] == "off" and s["queue"] == [] and not boots(), s["background"])
    shutil.rmtree(os.path.join(root, "UH2"))
    api("/api/background/seen", post=True)

    # ---- the mark that Homebrew's own update leaves
    ready()
    keep = os.path.join(root, "HDD3", "homebrew", "Store", "keep")
    text = "251000 %d homebrew\nUpdating Homebrew"
    api("/api/notify?what=all&on=1", post=True)            # the recovery stick has switched them off
    stop()
    os.makedirs(keep, exist_ok=True)
    for f in (step, os.path.join(keep, "background-step")):
        open(f, "w").write(text % (store_version() - 1))
    open(os.path.join(keep, "kept-setting"), "w").write("x")
    open(os.path.join(keep, "notify-step"), "w").write("1")
    start(False)
    time.sleep(1)
    check("the settings that were kept come back after an update, but not the mark", os.path.exists(os.path.join(data, "kept-setting")) and not (os.path.exists(step) and "homebrew" in open(step).read()))
    check("nor the mark of a notification: they stay on", api("/api/state")["notify"]["all"] is True and not os.path.exists(os.path.join(data, "notify-step")), api("/api/state")["notify"])
    until(lambda s: not s["background"]["running"] and not os.path.exists(step))
    b = start()
    check("so the next start of the car does not take the update for a crash", b["state"] == "on" and b["off"] == "" and boots(), b)
    until(lambda s: not s["background"]["running"] and not os.path.exists(step))
    stop()
    open(step, "w").write(text % (store_version() - 1))
    b = start()
    check("nor when the new version starts with the car for the first time", b["state"] == "on" and b["off"] == "", b)
    until(lambda s: not s["background"]["running"] and not os.path.exists(step))
    stop()
    open(step, "w").write(text % store_version())
    b = start()
    check("but it is one if the old version is still there", b["state"] == "off" and "Updating Homebrew" in b["off"], b)
    api("/api/background/seen", post=True)
    if UNIT:
        return

    # ---- Homebrew itself
    upd = os.path.join(WORK, "update-repo")
    subprocess.check_call(REPO_TOOL + ["init", upd, "--name", "SPAppstore updates"], **QUIET)
    serve_repo(upd, UPDATE_PORT, certs)
    newer = store_package(os.path.join(WORK, "store-next"), SVC_NEXT, store_version() + 1000, b"NEW", certs)
    for f in ("SPAppstoreService.exe", "SPAppstore.exe"):
        shutil.copy(os.path.join(newer, f), os.path.join(WORK, f))
    open(os.path.join(newer, "SPAppstore.exe"), "wb").write(RUNS)
    subprocess.check_call(REPO_TOOL + ["add", upd, newer, "--version", "9"], **QUIET)
    ready()
    start()
    s = until(lambda s: "Homebrew was not updated" in log() and not s["background"]["running"])
    check("a Homebrew whose service is not for the unit's processor is refused", "SPAppstoreService.exe" in s["job"]["error"] and s["background"]["state"] == "on" and not os.path.exists(step), s["job"])
    # ---- the screen: open, or kept running by the unit where nobody sees it
    view = View("SPAppstorePermit-%d" % os.getpid())
    seen = ("--permit-map", view.name)
    api("/api/background?on=0", post=True)
    enable()
    start(True, *seen)
    until(lambda s: "Homebrew is open, the test waits" in log())
    time.sleep(3)
    s = api("/api/state")
    check("the second part of the test waits while Homebrew is open", s["background"]["state"] == "second" and "without the screen" not in open(record).read(), (s["background"], open(record).read()))
    view.hidden = 1
    s = until(bg(state="on", running=False))
    check("and goes on when it is closed, also if the unit keeps its screen running", s["background"]["state"] == "on" and "running unseen" in open(record).read() and view.asked > 0, open(record).read())
    # the PC's service cannot pass that check: it is one for the PC. So this one is let through
    stop()
    if os.path.exists(os.path.join(data, "background-tried")):
        os.remove(os.path.join(data, "background-tried"))
    view.hidden = 0
    start(True, "--any-cpu", *seen)
    until(lambda s: "Homebrew is open, its own update waits" in log())
    time.sleep(3)
    s = api("/api/state")
    check("Homebrew is not updated while it is open", not s["version"].endswith("-next") and s["background"]["state"] == "on", (s["version"], s["background"]))
    view.hidden = 1
    s = until(lambda s: s["version"].endswith("-next"), 60)
    check("Homebrew updates itself, last of all", s["version"].endswith("-next"), (s["version"], s["job"], s["background"]))
    s = until(lambda s: boots(), 20)
    b = s["background"]
    check("that is not taken for a crash, and the new one does the second part again", b["state"] == "second" and b["off"] == "" and "complete" not in open(record).read(), (b, open(record).read()))
    check("the unit is told to start the new one when it has run for a while", boots() and "= %d" % (store_version() + 1000) in open(manifest, "rb").read().decode("utf-16"))
    start()
    s = until(bg(state="on", running=False))
    check("then it goes on", s["background"]["state"] == "on" and s["version"].endswith("-next"), s["background"])
