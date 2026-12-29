"""Nothing that is on the disk or that a stranger publishes may end the service: a unit that opens it at every start
would restart again and again. Files as they are after the power went, and repositories that are wrong on purpose."""
import random
import zipfile
import zlib

from harness import *


class Pieces:
    """a compressor that ends a block, at a whole byte, after every few thousand bytes"""
    def __init__(self):
        self.z = zlib.compressobj(6, zlib.DEFLATED, -15)

    def compress(self, data):
        return b"".join(self.z.compress(data[i:i + 4999]) + self.z.flush(zlib.Z_FULL_FLUSH if i % 2 else zlib.Z_SYNC_FLUSH) for i in range(0, len(data), 4999))

    def flush(self):
        return self.z.flush()


# every kind of block that there is, and every way through the unpacking
HOW = {"stored": lambda: zlib.compressobj(0, zlib.DEFLATED, -15), "fast": lambda: zlib.compressobj(1, zlib.DEFLATED, -15), "best": lambda: zlib.compressobj(9, zlib.DEFLATED, -15),
       "fixed": lambda: zlib.compressobj(6, zlib.DEFLATED, -15, 8, zlib.Z_FIXED), "huffman": lambda: zlib.compressobj(6, zlib.DEFLATED, -15, 8, zlib.Z_HUFFMAN_ONLY),
       "runs": lambda: zlib.compressobj(6, zlib.DEFLATED, -15, 8, zlib.Z_RLE), "pieces": Pieces}


def unpacking(certs, dice):
    """packages are unpacked byte for byte, however they were packed, and a damaged one is refused"""
    repo = os.path.join(WORK, "packed")
    os.makedirs(repo)
    noise = dice.randbytes(32768)
    what = {"none": b"", "one": b"x", "window": noise, "far": (noise[:32500] + b"-") * 3, "zeros": b"\0" * 100001, "text": b"".join(b"line %d of %d\n" % (i, i * i) for i in range(9000)),
            "rare": bytes(min(255, int(dice.expovariate(0.09))) for _ in range(120000))}              # codes of all lengths
    app = make_pkg(os.path.join(WORK, "packed-app"), 0x71, "Packed", 1)
    path = os.path.join(repo, "p.zip")
    ordinary = zipfile._get_compressor
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for folder, _, files in os.walk(app):
                for f in files:
                    z.write(os.path.join(folder, f), os.path.relpath(os.path.join(folder, f), app))
            for how, make in HOW.items():
                zipfile._get_compressor = lambda *a, make=make, **k: make()
                for name, data in what.items():
                    z.writestr("%s/%s" % (how, name), data, zipfile.ZIP_DEFLATED)
                    os.makedirs(os.path.join(app, how), exist_ok=True)
                    open(os.path.join(app, how, name), "wb").write(data)
    finally:
        zipfile._get_compressor = ordinary
    whole = open(path, "rb").read()
    with zipfile.ZipFile(path) as z:
        at = {how: (z.getinfo(how + "/rare").header_offset + 30 + len(how + "/rare"), z.getinfo(how + "/rare").compress_size) for how in HOW}

    def publish(data):
        open(path, "wb").write(data)
        json.dump({"format": 1, "name": "Packed", "apps": [{"id": "0x00000071", "name": "Packed", "version": "1", "versionCode": 1, "url": "p.zip", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}]},
                  open(os.path.join(repo, "spappstore.json"), "w"))
        job("/api/refresh")
        return job("/api/install?repo=0&id=0x71")
    serve_repo(repo, CLEAN_PORT, certs)
    root, _ = make_unit("packed-unit", certs)
    home = os.path.join(root, "HDD3", "Qt", "0x00000071")
    svc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % CLEAN_PORT)
        wrong = []
        for how, (start, size) in at.items():
            for part in (0, 1) if UNIT else (0, 1, 2, 3):
                b = bytearray(whole)
                b[start + (size * part // 4 if part else 2) + dice.randrange(size // 8)] ^= 1 << dice.randrange(8)
                s = publish(bytes(b))
                if "damaged" not in s["job"]["error"] or os.path.exists(home) or svc.poll() is not None:
                    wrong.append((how, part, s["job"]))
        check("damaged: a package with one wrong bit is refused, however it is packed", not wrong, wrong)
        s = publish(whole)
        got, want = (tree_hash(os.path.join(home, "app")), tree_hash(app)) if s["job"]["error"] == "" else ({}, {0: 0})
        check("unpacking: every kind of block, byte for byte (%d files)" % len(want), got == want, s["job"]["error"] or [k for k in want if got.get(k) != want[k]])
    finally:
        svc.terminate(); svc.wait()


def run(certs):
    unpacking(certs, random.Random(7))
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
        for name in ["good"] + [n for n in bad if n != "good"] + ["nothing%d" % i for i in range(64)]:      # more than there is room for (ST_MAX_REPOS)
            add_repo("ann/" + name)
        s = job("/api/refresh")
        check("damaged: adding them all and a refresh", alive() and s["job"]["error"] == "" and len(s["repos"]) == 64 and any(a["name"] == "App 106" for a in s["apps"]), (s["job"], len(s["repos"])))
        while len(api("/api/state")["repos"]):
            api("/api/repo/remove?index=0", post=True)
        add_repo("ann/good"); add_repo("ann/many")
        s = job("/api/refresh")
        check("damaged: a repository with 700 apps fills the list and no more", alive() and len(s["apps"]) == 256, len(s["apps"]))
        api("/api/logs/keep?days=9", post=True)
        add_repo("ann/deep")
        api("/api/repo/remove?index=2", post=True)
        api("/api/auto-add?on=1", post=True)
        time.sleep(1)
        api("/api/auto-add?on=0", post=True)                # each start below has the list of these damaged, too
        time.sleep(1)
        svc.terminate(); svc.wait()
        good = {}
        for n in sorted(os.listdir(data)):
            if os.path.isfile(os.path.join(data, n)) and not n.endswith(".log"):
                good[n] = open(os.path.join(data, n), "rb").read()
        good.setdefault("installed.json", b'{"apps":[{"id":"0x0000006A","name":"App 106","version":"1","versionCode":1,"repo":"ann/good"}]}')
        check("damaged: the files that this is about are there", {"listed.bin", "discover.bin", "repos.txt", "auto-repos.txt", "log-days.txt"} <= set(good), sorted(good))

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
                b[dice.randrange(32, len(b))] = 0xFF
            if turn % 2:
                struct.pack_into("<I", b, 16 + 4 * dice.randrange(2), dice.choice((0, 1, 0xFFFFFFFF, 0x7FFFFFFF, 5000)))
            struct.pack_into("<I", b, 24, zlib.crc32(bytes(b[32:])))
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
