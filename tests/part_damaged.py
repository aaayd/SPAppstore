"""Nothing that is on the disk or that a stranger publishes may end the service: a unit that opens it at every start
would restart again and again. Files as they are after the power went, and repositories that are wrong on purpose."""
import random

from harness import *


def run(certs):
    web, dice = os.path.join(WORK, "web"), random.Random(41)

    def publish(repo, text):
        for branch in ("main", "HEAD"):
            d = os.path.join(web, "ann", repo, branch)
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, "spappstore.json"), "wb").write(text if isinstance(text, bytes) else text.encode())

    def app_(n, **more):
        return dict({"id": "0x%08X" % n, "name": "App %d" % n, "version": "1", "versionCode": 1, "url": "p.zip", "size": 10, "sha256": "%064x" % n, "summary": "What it does"}, **more)
    index = lambda *apps, **more: json.dumps(dict({"format": 1, "name": "A repository", "apps": list(apps)}, **more), ensure_ascii=False)
    many = [app_(0x1000 + i) for i in range(700)]
    large = [app_(0x2000 + i, name="N" * 300, summary="S" * 3000, author="A" * 900, version="9" * 200) for i in range(90)]
    bad = {
        "deep": "[" * 60000, "deepobject": '{"a":' * 30000, "empty": "", "zero": b"\0" * 5000, "half": index(app_(0x61))[:-40], "number": "1", "nothing": "null", "text": '"' + "x" * 200000,
        "types": index(app_(0x62, name=7, version=[], versionCode="x", size={}, url=None, sha256=5, summary=True)), "applist": '{"format":1,"name":[],"apps":{"a":1}}', "nullapps": '{"format":1,"apps":[null,1,"x",[],{}]}',
        "numbers": index(app_(0x63, versionCode=10 ** 40, size=-5), app_(0x64, versionCode=1e300)), "many": index(*many), "large": index(*large), "toolarge": index(*large * 2), "escapes": '{"format":1,"name":"\\ud800\\u0000\\uD83D","apps":[]}', "endescape": '{"format":1,"name":"\\u12',
        "utf8": b'{"format":1,"name":"\xff\xfe\xc3","apps":[{"id":"0x00000065","name":"\xf0\x9f\x98"}]}', "longname": index(app_(0x66), name="\u20ac" * 5000), "percent": index(app_(0x67, name="%s%n%d%s%s", summary="%s%s%x%n"), name="%s%s%n"),
        "versions": index(app_(0x68, versions=[app_(0x68, versionCode=i) for i in range(500)])), "url": index(app_(0x69, url="https://" + "u" * 6000, icon="https://" + "i" * 6000)), "good": index(app_(0x6A))}
    for name, text in bad.items():
        publish(name, text)
    os.makedirs(os.path.join(web, "api"))
    answer = lambda names: json.dump({"items": [{"path": "spappstore.json", "repository_info": {"full_name": "ann/" + r}} for r in names]}, open(os.path.join(web, "api", "search"), "w"))
    answer(bad)
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    data = os.path.normpath(os.path.join(app, "..", "data"))
    alive = lambda: svc.poll() is None

    def look(q=""):
        api("/api/discover" + q, post=True)
        end = time.time() + 60
        while api("/api/state")["discover"]["looking"] and time.time() < end:
            time.sleep(0.1)
        return api("/api/state")["discover"]
    svc = start_service(root, "--web", str(WEB_PORT))
    try:
        state()
        refused = [a for a in ("https://ex\u20acmple.org/x.json", "https://a b.org/x.json", "https://user@github.com/x.json", "https://a%00.org/x.json", "https:///x.json", "https://" + "h" * 200 + ".org/x.json") if not add_repo(a)["ok"]]
        check("damaged: a server name that is none is refused", len(refused) == 6 and alive(), refused)
        d = look()
        full = [x["full"] for x in d["found"]]
        check("damaged: the search shows the good one among many that are wrong", alive() and "ann/good" in full and "ann/deep" not in full and "ann/half" not in full, d["error"] or full)
        for x in full:
            api("/api/discover/apps?repo=" + urllib.parse.quote(x))
        check("damaged: the apps of each that is shown can be listed", alive())
        for name in ["good"] + [n for n in bad if n != "good"]:      # more than there is room for (ST_MAX_REPOS)
            add_repo("ann/" + name)
        s = job("/api/refresh")
        check("damaged: adding them all and a refresh", alive() and s["job"]["error"] == "" and len(s["repos"]) == 16 and any(a["name"] == "App 106" for a in s["apps"]), (s["job"], len(s["repos"])))
        while len(api("/api/state")["repos"]):
            api("/api/repo/remove?index=0", post=True)
        add_repo("ann/good"); add_repo("ann/many")
        s = job("/api/refresh")
        check("damaged: a repository with 700 apps fills the list and no more", alive() and len(s["apps"]) == 256, len(s["apps"]))
        api("/api/logs/keep?days=9", post=True)
        time.sleep(1)
        svc.terminate(); svc.wait()
        good = {}
        for n in sorted(os.listdir(data)):
            if os.path.isfile(os.path.join(data, n)) and not n.endswith(".log"):
                good[n] = open(os.path.join(data, n), "rb").read()
        good.setdefault("installed.json", b'{"apps":[{"id":"0x0000006A","name":"App 106","version":"1","versionCode":1,"repo":"ann/good"}]}')
        check("damaged: the files that this is about are there", {"listed.bin", "discover.bin", "repos.txt", "log-days.txt"} <= set(good), sorted(good))

        def damage(b, how):
            if how == 0:
                return b[:dice.randrange(len(b) + 1)]                                   # cut off
            if how == 1:
                return b"\0" * len(b)                                                   # the size was written, the contents were not
            if how == 2:
                return bytes(dice.randrange(256) for _ in range(dice.randrange(1, 9000)))
            b = bytearray(b + (b"" if how == 3 else b[:200] * 3))
            for _ in range(1 + len(b) // 400):
                if b:
                    b[dice.randrange(len(b))] = dice.randrange(256)
            return bytes(b)
        ended = []
        for turn in range(12):
            for i, (n, b) in enumerate(good.items()):
                open(os.path.join(data, n), "wb").write(damage(b, (turn + i) % 5))
            svc = start_service(root, "--web", str(WEB_PORT))
            try:
                s = state()
                look()
                job("/api/refresh")
            except Exception as e:
                ended.append((turn, repr(e)))
            if svc.poll() is not None:
                ended.append((turn, svc.returncode))
            svc.terminate(); svc.wait()
        check("damaged: 12 starts with all of its files broken in different ways", not ended, ended)

        # and what looks right but is not: a checksum that fits, with counts and texts that do not
        import struct
        import zlib
        raw, ended = good["discover.bin"], []
        for turn in range(6):
            b = bytearray(raw)
            for _ in range(6):
                b[dice.randrange(28, len(b))] = 0xFF
            if turn % 2:
                struct.pack_into("<I", b, 16 + 4 * dice.randrange(2), dice.choice((0, 1, 0xFFFFFFFF, 0x7FFFFFFF, 5000)))
            struct.pack_into("<I", b, 24, zlib.crc32(bytes(b[28:])))
            open(os.path.join(data, "discover.bin"), "wb").write(b)
            for n in ("listed.bin", "repos.txt"):
                open(os.path.join(data, n), "wb").write(good[n])
            svc = start_service(root, "--web", str(WEB_PORT))
            try:
                for x in state()["discover"]["found"]:
                    api("/api/discover/apps?repo=" + urllib.parse.quote(x["full"]))
            except Exception as e:
                ended.append((turn, repr(e)))
            if svc.poll() is not None:
                ended.append((turn, svc.returncode))
            svc.terminate(); svc.wait()
        check("damaged: 6 starts with a list whose checksum fits but whose contents do not", not ended, ended)
    finally:
        svc.terminate(); svc.wait()
