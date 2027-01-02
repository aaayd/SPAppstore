"""The pictures of the apps, and packages that are VBFs."""
import importlib.util
import random
import re
import struct
import zlib
import urllib.request

from harness import *


def picture(tag, size=600):
    return b"\x89PNG\r\n\x1a\n" + tag + random.Random(size).randbytes(size)


def plain_vbf(packed):
    """the same VBF with data format 0x00: its blocks not packed"""
    spec = importlib.util.spec_from_file_location("deploy_vbf", os.path.join(APP, "tools", "deploy-vbf.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    end = packed.index(b"}", packed.index(b"file_checksum")) + 1
    body, o = b"", end
    while o < len(packed):
        addr, n = struct.unpack_from(">II", packed, o)
        raw = tool.lzss_decompress(packed[o + 8:o + 8 + n])
        body += struct.pack(">II", addr, len(raw)) + raw + packed[o + 8 + n:o + 10 + n]
        o += 10 + n
    head = packed[:end].decode("latin-1").replace("data_format_identifier = 0x10", "data_format_identifier = 0x00")
    head = re.sub(r"(file_checksum\s*=\s*)0x[0-9A-Fa-f]+", lambda m: "%s0x%08X" % (m.group(1), zlib.crc32(body)), head)
    return head.encode("latin-1") + body


def make_vbf(app, name):
    out = os.path.join(WORK, name)
    subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", app, out], **QUIET)
    return [os.path.join(out, f) for f in os.listdir(out)][0]


def run(certs):
    repo, root = os.path.join(WORK, "repo"), os.path.join(WORK, "unit")
    add = lambda *a: subprocess.call(REPO_TOOL + ["add", repo] + list(a), **QUIET)
    index = lambda: {a["name"]: a for a in json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))["apps"]}
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Pictures test"], **QUIET)
    P = {n: picture(n.encode()) for n in ("icon", "tile", "pane", "named", "large", "vbf")}
    ico, tile, pane = "icon.png", "tile_icon.png", "app_pane.png"
    make = lambda pid, name, extra: make_pkg(os.path.join(WORK, "app-%x" % pid), pid, name, 100, extra)
    add(make(0x61, "First", {ico: P["icon"], tile: P["tile"], pane: P["pane"]}))
    second = make(0x62, "Second", {tile: P["tile"], pane: P["pane"]})
    os.remove(os.path.join(second, ico))
    # its manifest names icon.png for the launcher: another file then
    mf = os.path.join(second, "ManifestFile.ini")
    text = open(mf, "rb").read()
    text = text.replace("icon.png".encode("utf-16-le"), "mini.png".encode("utf-16-le")).replace(b"icon.png", b"mini.png")
    text = text.replace("tile_mini.png".encode("utf-16-le"), "tile_icon.png".encode("utf-16-le")).replace(b"tile_mini.png", b"tile_icon.png")
    open(mf, "wb").write(text)
    ok2 = add(second) == 0
    add(make(0x63, "None", {n: b"no picture" for n in (ico, tile, pane)}))
    named = os.path.join(WORK, "named.png")
    open(named, "wb").write(P["named"])
    check("pictures: --icon puts it into images/ and names it", ok2 and add(make(0x64, "Named", {ico: P["icon"]}), "--icon", named) == 0 and
          index()["Named"]["icon"] == "images/0x00000064.png" and open(os.path.join(repo, "images", "0x00000064.png"), "rb").read() == P["named"], index().get("Named"))
    check("pictures: --icon takes only a PNG", add(os.path.join(WORK, "app-64"), "--icon", os.path.join(WORK, "app-64", "Hello.exe")) != 0)
    add(make(0x65, "Large", {ico: P["large"], "a.bin": os.urandom(3000000), "z.bin": os.urandom(3000000)}))
    app66 = make(0x66, "From VBF", {ico: P["vbf"]})
    vbf = make_vbf(app66, "vbf-66")
    app67 = make(0x67, "Plain VBF", {ico: P["vbf"]})
    open(os.path.join(app67, "Hello.exe"), "wb").write((b"a program that repeats itself " * 900) + os.urandom(2000))
    plain = os.path.join(WORK, "plain.vbf")
    open(plain, "wb").write(plain_vbf(open(make_vbf(app67, "vbf-67"), "rb").read()))
    check("VBF: `add` keeps it as it is", add(vbf, "--version", "1.0") == 0 and index()["From VBF"]["url"] == "packages/0x00000066-1.0.vbf" and
          file_hash(os.path.join(repo, "packages", "0x00000066-1.0.vbf")) == file_hash(vbf), index().get("From VBF"))
    check("VBF: one whose data is not packed too", add(plain, "--version", "1.0") == 0 and "Plain VBF" in index())
    check("pictures and VBFs: the repository passes its check", subprocess.call(REPO_TOOL + ["check", repo], **QUIET) == 0)
    # one that is damaged inside, though the index says the same: the Store has to see it
    broken = bytearray(open(vbf, "rb").read())
    broken[-2000] ^= 1
    path = os.path.join(repo, "packages", "broken.vbf")
    open(path, "wb").write(broken)
    raw = json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))
    raw["apps"].append(dict(index()["From VBF"], id="0x00000068", name="Broken", url="packages/broken.vbf", size=len(broken), sha256=hashlib.sha256(broken).hexdigest()))
    raw["apps"].append(dict(index()["Named"], id="0x00000069", name="Lost picture", icon="images/gone.png"))
    # before all others: packages that are gone from the server
    raw["apps"] = [dict(index()["First"], id="0x%08X" % (0x6a + i), name="Gone %d" % i, url="packages/gone-%d.zip" % i, sha256="%064x" % (i + 1)) for i in range(4)] + raw["apps"]
    json.dump(raw, open(os.path.join(repo, "spappstore.json"), "w", encoding="utf-8"))
    serve_repo(repo, WEB_PORT, certs)

    os.makedirs(os.path.join(root, "SD"))
    app = os.path.join(root, STORE_APP)
    shutil.copytree(store_package(os.path.join(WORK, "store"), os.path.join(APP, "build", "pkg", "SPAppstoreService.exe") if UNIT else SVC, store_version(), b"x", certs), app)
    if UNIT:                                                # the car's own programs, not the PC's
        for f in ("SPAppstoreService.exe", "SPAppstore.exe", "ManifestFile.ini"):
            os.remove(os.path.join(app, f))
        shutil.rmtree(os.path.join(app, "qml"))
        os.makedirs(os.path.join(root, "Windows"))
        open(os.path.join(root, "Windows", {"3.0": "DDI_SGX.dll", "3.2": "DDI_RGX.dll"}[UNIT]), "w").close()
    svc = start_service(root) if UNIT else subprocess.Popen([os.path.join(app, "SPAppstoreService.exe"), "--root", root, "--port", str(API_PORT)], **QUIET)

    def get(where):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (API_PORT, where), timeout=5) as r:
                return r.headers["Content-Type"], r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
    log = lambda: open(os.path.join(os.path.dirname(app), "data", "store.log"), errors="replace").read()

    fetched = lambda: log().count("picture of ") - log().count("picture of Gone")       # those are looked for again and again

    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        end = time.time() + 30
        while time.time() < end and fetched() < 9:
            time.sleep(0.2)
        time.sleep(0.5)
        apps = {a["name"]: a for a in state()["apps"]}
        got = {n: get(a["icon"])[1] if a["icon"] else None for n, a in apps.items()}
        for name, want, what in (("First", "icon", "icon.png comes first"), ("Second", "tile", "then tile_icon.png"), ("Named", "named", "one named in the index wins"),
                                 ("Large", "large", "found in a large package"), ("From VBF", "vbf", "found in a VBF"), ("Plain VBF", "vbf", "found in one that is not packed"),
                                 ("Lost picture", "icon", "a named one that is missing: the package's own")):
            check("pictures: " + what, got[name] == P[want], (name, got[name] and got[name][:16], log()[-600:]))
        check("pictures: packages that are gone do not keep the others from getting theirs", all(got["Gone %d" % i] is None for i in range(4)) and got["First"] == P["icon"], log()[-600:])
        check("pictures: without one the screen shows the letter", got["None"] is None)
        check("pictures: they are sent as PNG, and what is not there as 404", get(apps["First"]["icon"])[0] == "image/png" and get("/api/icon?repo=0&id=0x63")[0] == 404 and
              get("/api/icon?id=0x61")[0] == 404)
        n = fetched()
        job("/api/refresh")
        time.sleep(1.5)
        check("pictures: each is fetched once", fetched() == n)

        for pid, name, folder in ((0x66, "From VBF", app66), (0x67, "Plain VBF", app67)):
            s = job("/api/install?repo=0&id=0x%x" % pid)
            check("VBF: %s installs, byte for byte" % name, s["job"]["error"] == "" and tree_hash(os.path.join(root, "HDD3", "Qt", "0x%08X" % pid, "app")) == tree_hash(folder), s["job"])
        s = job("/api/install?repo=0&id=0x68")
        check("VBF: a damaged one is refused", "damaged" in s["job"]["error"] and not os.path.exists(os.path.join(root, "HDD3", "Qt", "0x00000068")), s["job"])
        inst = {i["name"]: i for i in state()["installed"]}
        check("pictures: an installed app has its own as well", get(inst["From VBF"]["icon"])[1] == P["vbf"], inst)
        api("/api/repo/remove?index=0", post=True)
        inst = {i["name"]: i for i in state()["installed"]}
        check("pictures: and keeps it without its repository", get(inst["From VBF"]["icon"])[1] == P["vbf"] and "repo=" not in inst["From VBF"]["icon"], inst)
    finally:
        svc.terminate(); stop_services()
        time.sleep(0.5)

    subprocess.call(REPO_TOOL + ["remove", repo, "Lost picture"], **QUIET)
    subprocess.call(REPO_TOOL + ["remove", repo, "Named"], **QUIET)
    check("pictures: `remove` takes the picture out too", os.listdir(os.path.join(repo, "images")) == [])
