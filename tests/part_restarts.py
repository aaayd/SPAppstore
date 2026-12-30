"""A unit that restarts again and again: apps whose service the unit starts by itself, on an emulated unit that is switched on
several times in a row. That a unit restarts when such a service ends in a fault is taken from what owners report
(docs/car-install.md); why it does is not known. Here it is simply so."""
import contextlib
import io
from harness import *
import restarts_needs

if UNIT:
    import arm_unit

GOOD, BAD, SCREEN, FAST = 0x91, 0x92, 0x93, 0x94
VECTORS = program(0xEF00, 0x0840, 0x4770)               # vadd.i8 d0, d0, d0: NEON, which the A9 of a 3.0 may have or not


def whole(code):
    """a program of harness.py with what is needed to run it: how much memory it takes, and its stack"""
    b = bytearray(code)
    struct.pack_into("<I", b, 64 + 24 + 56, 0x3000)
    struct.pack_into("<I", b, 64 + 24 + 72, 0x10000)
    return bytes(b)


def services(root):
    """what the unit starts by itself: (its path there, the file here)"""
    qt = os.path.join(root, "HDD3", "Qt")
    for d in sorted(os.listdir(qt)):
        path = os.path.join(qt, d, "app", "ManifestFile.ini")
        if d != "0x000000C1" and os.path.isfile(path):
            for name in re.findall(r'^ServiceProcessName\d\s*=\s*"([^"]+)"', open(path, "rb").read().decode("utf-16"), re.M):
                yield "\\HDD3\\Qt\\%s\\app\\%s" % (d, name), os.path.join(qt, d, "app", name)


def switched_on(root, times=5):
    """how often in a row the unit goes down again. times: it never stays on. On a PC nothing is run: a service that divides is counted"""
    if not UNIT:
        return times if any(open(real, "rb").read() == whole(DIVIDES) for _, real in services(root)) else 0
    for n in range(times):
        with contextlib.redirect_stdout(io.StringIO()):
            u = arm_unit.Unit(UNIT, root, quiet=True)
            try:
                for path, real in services(root):
                    u.start(path, real, "")
                    u.run(2)
            except arm_unit.Crash:
                continue
        return n
    return times


def run(certs):
    root, app = make_unit("unit", certs)
    repo = os.path.join(WORK, "repo")
    old = UNIT != "3.2"                                 # on a PC the version is not known: the strict way
    if not old:                                         # there is no board to read here: it says which one it is
        open(os.path.join(os.path.dirname(app), "data", "ihu"), "w").write("3.2")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Restarts"], **QUIET)

    def package(i, name, view, service=None):
        folder = make_pkg(os.path.join(WORK, "app-%x" % i), i, name, 100, dict({"Hello.exe": whole(view)}, **({"HelloService.exe": whole(service)} if service else {})))
        if service:
            path = os.path.join(folder, "ManifestFile.ini")
            text = open(path, "rb").read().decode("utf-16").replace("[Common]\r\r\n", '[Common]\r\r\nServiceProcessName1\t\t= "HelloService.exe"\r\r\n', 1)
            open(path, "wb").write(text.encode("utf-16"))
        subprocess.check_call(REPO_TOOL + ["add", repo, folder, "--version", "1.0"], **QUIET)      # nobody said which IHU it is for
        return folder
    package(GOOD, "Good", RUNS, RUNS)
    bad = package(BAD, "Bad", RUNS, DIVIDES)
    package(SCREEN, "Screen", DIVIDES)
    package(FAST, "Fast", RUNS, VECTORS)
    serve_repo(repo, WEB_PORT, certs)
    there = os.path.join(root, "HDD3", "Qt", "0x%08X" % BAD)

    # ---- the case itself: the app came to the unit without anybody looking at its programs
    shutil.copytree(bad, os.path.join(there, "app"))
    n = switched_on(root)
    check("a service built for the 3.2 takes a 3.0 down at every start" if old else "on a 3.2 the same service runs", n == (5 if old else 0), n)
    subprocess.check_output([sys.executable, os.path.join(APP, "tools", "app-rescue.py"), os.path.join(there, "app"), "ZX", os.path.join(WORK, "out")])
    files = os.listdir(os.path.join(WORK, "out"))
    subprocess.check_output([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "unpack", os.path.join(WORK, "out", files[0]), root])
    check("after the app's rescue file the unit stays on, and the app is still there", switched_on(root) == 0 and not list(services(root)) and os.path.isfile(os.path.join(there, "app", "HelloService.exe")), files)
    r = subprocess.run([sys.executable, os.path.join(APP, "tools", "app-rescue.py"), os.path.join(there, "app"), "ZY", os.path.join(WORK, "out2")], capture_output=True, text=True)
    check("an app without a service gets no rescue file", r.returncode != 0 and "starts nothing" in r.stderr and not os.path.exists(os.path.join(WORK, "out2")), r)
    shutil.rmtree(there)

    # ---- the same apps, installed with Homebrew by hand
    svc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        s = {i: job("/api/install?repo=0&id=0x%x" % i) for i in (GOOD, BAD, SCREEN, FAST)}
        have = {int(a["id"], 16) for a in api("/api/state")["installed"]}
        said = s[BAD]["job"]["error"]
        if old:
            check("by hand, an app whose service the processor cannot run is refused, with the reason", BAD not in have and not os.path.exists(there) and "HelloService.exe" in said and "udiv" in said and said.endswith("Nothing was changed."), said)
        else:
            check("a 3.2 takes it", BAD in have, said)
        check("a service that runs is no reason", GOOD in have, s[GOOD]["job"])
        check("an app whose screen the processor cannot run can still be tried by hand", SCREEN in have, s[SCREEN]["job"])
        check("nor is NEON one, as it is not known whether a 3.0 has it", FAST in have, s[FAST]["job"])
    finally:
        svc.terminate(); svc.wait()
    shutil.rmtree(os.path.join(root, "HDD3", "Qt", "0x%08X" % FAST))      # the emulated processor is not asked about that one
    n = switched_on(root)
    check("and the unit stays on", n == 0 and len(list(services(root))) == (1 if old else 2), n)

    # ---- the test run for updates in the background tries one app. That this one is not for the unit says nothing about updates
    for i in (GOOD, SCREEN, FAST):
        subprocess.check_call(REPO_TOOL + ["remove", repo, "0x%x" % i], **QUIET)
    root, app = make_unit("unit2", certs)
    if UNIT:
        shutil.copy(os.path.join(APP, "build", "pkg", "ManifestFile.ini"), app)
    else:
        shutil.copytree(store_package(os.path.join(WORK, "store"), SVC, store_version(), b"x", certs), app, dirs_exist_ok=True)
    svc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        api("/api/allow?on=1", post=True)
        api("/api/background?on=1", post=True)
        end = time.time() + 60
        while time.time() < end and (state()["background"]["state"] == "first" or state()["background"]["running"]):
            time.sleep(0.1)
        s = state()
        check("an app that the processor cannot run does not end the test run for updates in the background", [int(a["id"], 16) for a in s["apps"]] == [BAD] and s["background"]["state"] == "second" and not s["background"]["off"],
              (s["apps"], s["background"]))
    finally:
        svc.terminate(); svc.wait()

    # ---- services that end before their first line
    restarts_needs.run(certs, repo)
