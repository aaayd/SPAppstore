"""The page of an app: the Markdown its author wrote, what is new, and the pictures in them. And the tool that puts them into a repository."""
import struct
import urllib.error
import zlib

from harness import *

RAW = "raw.githubusercontent.com"


def png(w, h, colour=0, filler=0):
    chunk = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + (chunk(b"tEXt", b"x" * filler) if filler else b"") +
            chunk(b"IDAT", zlib.compress((b"\0" + bytes([colour]) * w) * h)) + chunk(b"IEND", b""))


def jpeg(w, h):
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\0\1\1\0\0\1\0\1\0\0\xff\xc0\x00\x0b\x08" + struct.pack(">HH", h, w) + b"\1\1\x11\0\xff\xd9"


def run(certs):
    web = os.path.join(WORK, "web")

    def put(path, data):
        for branch in ("main", "HEAD"):
            user, repo, rest = path.split("/", 2)
            f = os.path.join(web, user, repo, branch, *rest.split("/"))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "wb").write(data if isinstance(data, bytes) else data.encode("utf-8"))

    def entry(n, **more):
        return dict({"id": "0x%08X" % n, "name": "App %d" % n, "version": "1", "versionCode": 1, "url": "p.zip", "size": 10, "sha256": "%064x" % n}, **more)
    put("ann/apps/spappstore.json", json.dumps({"format": 1, "name": "Pages", "apps": [
        entry(1, page="pages/one/README.md", changes="pages/one/CHANGELOG.md"), entry(2, page="pages/two/README.md"), entry(3), entry(4, page="../../../secret.md"), entry(5, page="https://example.com/x.md"),
        entry(6, page="pages/gone.md", changes=7), entry(7, page="pages/long.md"), entry(8, page="pages/many.md")]}))
    for r in ("bob/slow", "ann/late"):
        put(r + "/spappstore.json", json.dumps({"format": 1, "name": r, "apps": []}))
    one = ("# App 1\n\n![A start](shots/a.png) ![A start](shots/a.png)\n<img width=\"300\" src=\"/pages/top.png\"> ![up](../one/./shots/b.jpg?raw=true)\n"
           "![full](https://raw.githubusercontent.com/ann/apps/main/pages/full.png)\n![other](https://example.com/spy.png) ![out](../../../../etc/x.png) ![big](big.png) ![heavy](heavy.png) ![no](text.png) ![gone](gone.png)\n"
           "\u00dcber \U0001F600 \"quoted\" \\ end")
    put("ann/apps/pages/one/README.md", one)
    put("ann/apps/pages/one/CHANGELOG.md", "## 1\n- first\n")
    put("ann/apps/pages/one/shots/a.png", png(30, 20))
    put("ann/apps/pages/one/shots/b.jpg", jpeg(64, 48))
    put("ann/apps/pages/top.png", png(8, 9))
    put("ann/apps/pages/full.png", png(5, 6))
    put("ann/apps/pages/one/big.png", png(2561, 2))
    put("ann/apps/pages/one/heavy.png", png(10, 10, filler=1 << 20))
    put("ann/apps/pages/one/text.png", "no picture")
    put("ann/apps/pages/two/README.md", "![two](two.png)")
    put("ann/apps/pages/two/two.png", png(11, 12, 90))
    put("ann/apps/pages/long.md", "\u00e9" * 50000)
    put("ann/apps/pages/many.md", "".join("![%d](m%d.png)\n" % (i, i) for i in range(20)))
    serve_repo(web, WEB_PORT, certs)
    root, app = make_unit("unit", certs)
    pages = os.path.join(app, "..", "data", "pages")

    def page(limit=30):
        """the page once it has been read"""
        end = time.time() + limit
        while time.time() < end:
            p = api("/api/page?have=0")
            if not p["loading"]:
                return p
            time.sleep(0.05)
        raise RuntimeError("the page was not read")

    def opened(n):
        at = len(Handler.log)
        r = api("/api/page/open?repo=0&id=0x%08X" % n, post=True)
        p = page() if r["ok"] else r
        return p, [(x[2].split("/HEAD/")[-1].split("/main/")[-1], x[3]) for x in Handler.log[at:]]

    def picture(p, i):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (API_PORT, p["pictures"][i]["url"] if isinstance(i, int) else i), timeout=10) as r:
                return r.headers["Content-Type"], r.read()
        except urllib.error.HTTPError as e:
            return e.code

    def until(what, limit=15):
        end = time.time() + limit
        while not what() and time.time() < end:
            time.sleep(0.02)
        return what()
    svc = start_service(root, "--web", str(WEB_PORT))
    try:
        state()
        for r in ("ann/apps", "bob/slow", "ann/late"):
            add_repo(r)
        s = job("/api/refresh")
        check("pages: the list says which apps have one; an address outside the repository is none", [a["page"] for a in sorted(s["apps"], key=lambda a: a["id"])] == [True, True, False, False, False, True, True, True], s["apps"])
        check("pages: a refresh does not read them", not [x for x in Handler.asked if "/pages/" in x], Handler.asked)
        p, log = opened(1)
        check("pages: both texts come as they were written", p["page"] == one and p["changes"] == "## 1\n- first\n" and p["error"] == "" and p["id"] == "0x00000001", p)
        ready = {x["ref"]: (x["w"], x["h"]) for x in p["pictures"] if x["state"] == "ready"}
        check("pages: each picture is there once, with its size, however its address is written", ready == {"shots/a.png": (30, 20), "/pages/top.png": (8, 9), "../one/./shots/b.jpg?raw=true": (64, 48),
              "https://raw.githubusercontent.com/ann/apps/main/pages/full.png": (5, 6)}, p["pictures"])
        check("pages: those that cannot be shown are named as such", [x["ref"] for x in p["pictures"] if x["state"] == "none" and x["url"] == ""] ==
              ["https://example.com/spy.png", "../../../../etc/x.png", "big.png", "heavy.png", "text.png", "gone.png"], p["pictures"])
        check("pages: no other server and nothing outside the repository is asked", not [x for x in Handler.log if "spy" in x[2] or "etc" in x[2] or "example.com" in x[1]], log)
        check("pages: the screen gets the picture itself", picture(p, 0) == ("image/png", png(30, 20)) and picture(p, 2) == ("image/jpeg", jpeg(64, 48)), picture(p, 0))
        check("pages: and nothing for a number or a checksum that is not there", [picture(p, "/api/page/picture?n=%s" % x) for x in ("0&v=1", "99&v=0", "4294967295&v=0", "3", "4&v=0")] == [404] * 5)
        check("pages: a text that the screen has is not sent again", "page" not in api("/api/page?have=%d" % p["rev"]) and "page" in api("/api/page?have=%d" % (p["rev"] + 1)))
        p, log = opened(1)
        check("pages: opened again, everything is asked for, and nothing sent that is there", ("pages/one/README.md", 304) in log and ("pages/one/shots/a.png", 304) in log and p["page"] == one and
              not [x for x in log if x[1] == 200 and x[0] not in ("pages/one/big.png", "pages/one/heavy.png", "pages/one/text.png")], log)
        put("ann/apps/pages/one/README.md", "New ![A start](shots/a.png)")
        put("ann/apps/pages/one/shots/a.png", png(31, 21, 200))
        was = p
        p, log = opened(1)
        check("pages: what has changed is new", p["page"].startswith("New") and [(x["w"], x["h"]) for x in p["pictures"]] == [(31, 21)] and picture(p, 0)[1] == png(31, 21, 200) and picture(was, 0) == 404, p)
        for n in (3, 4, 5):
            p, log = opened(n)
            check("pages: app %d has none: nothing is asked for" % n, not log and p["page"] == p["changes"] == "" and p["pictures"] == [], (p, log))
        p, log = opened(6)
        check("pages: one that is not on the server says so", p["page"] == "" and "404" in p["error"] and log == [("pages/gone.md", 404)], (p, log))
        p, log = opened(7)
        check("pages: of a long one the start comes, cut between two letters", p["page"] == "\u00e9" * 32768 and p["error"] == "", (len(p["page"]), p["error"]))
        p, log = opened(8)
        check("pages: twelve pictures at most", len(p["pictures"]) == 12 and len(log) == 13, log)
        r, log = opened(99)
        check("pages: an app that is not listed", not r["ok"] and "not listed" in r["error"] and not log, r)

        # ---- in between
        Handler.hold_part = "/pages/one/"
        Handler.hold.set()
        at = len(Handler.asked)
        api("/api/page/open?repo=0&id=1", post=True)
        until(lambda: [x for x in Handler.asked[at:] if "/pages/one/" in x])
        t = time.time()
        api("/api/page/open?repo=0&id=2", post=True)
        quick = time.time() - t
        now = api("/api/page?have=0")
        Handler.hold.clear()
        p = page()
        check("pages: another app is opened while one is read: at once, and nothing of the first is shown", quick < 1 and now["id"] == p["id"] == "0x00000002" and now["page"] == "" and p["page"] == "![two](two.png)" and
              [(x["w"], x["h"]) for x in p["pictures"]] == [(11, 12)], (quick, now, p))
        Handler.hold_part = "/bob/slow/"
        Handler.hold.set()
        at = len(Handler.asked)
        api("/api/refresh", post=True)
        until(lambda: [x for x in Handler.asked[at:] if "/bob/slow/" in x])
        api("/api/page/open?repo=0&id=2", post=True)
        time.sleep(0.5)
        Handler.hold.clear()
        p = page()
        wait_job()
        asked = Handler.asked[at:]
        first = lambda what: min([i for i, x in enumerate(asked) if what in x] or [999])
        check("pages: a refresh lets a page go first", bool(p["page"]) and first("/pages/two/") < first("/ann/late/") < 999, asked)
        Handler.hold_part = ".zip"
        Handler.hold.set()
        put("ann/apps/p.zip", b"0123456789")
        at = len(Handler.asked)
        api("/api/install?repo=0&id=0x00000003", post=True)
        until(lambda: [x for x in Handler.asked[at:] if x.endswith(".zip")])
        api("/api/page/open?repo=0&id=2", post=True)
        now = until(lambda: (lambda x: x if x["waits"] and x["page"] else None)(api("/api/page?have=0")))
        check("pages: during an installation it waits, and shows what is kept", bool(now) and now["loading"] and now["pictures"][0]["state"] == "ready" and not [x for x in Handler.asked[at:] if "/pages/" in x], now)
        Handler.hold.clear()
        wait_job()
        check("pages: and is read after that", not page()["waits"] and any("/pages/two/" in x for x in Handler.asked[at:]), Handler.asked[at:])

        # ---- what is kept
        svc.terminate(); svc.wait()
        svc = start_service(root, "--web", str(SILENT_PORT))
        state()
        p, log = opened(2)
        check("pages: without a connection the kept one is shown, with its pictures", p["page"] == "![two](two.png)" and p["error"] != "" and p["pictures"][0]["state"] == "ready" and picture(p, 0)[1] == png(11, 12, 90), p)
        for f in os.listdir(pages):
            data = open(os.path.join(pages, f), "rb").read()
            open(os.path.join(pages, f), "wb").write(data[:len(data) // 3])
        p, log = opened(2)
        check("pages: damaged files do no harm", p["id"] == "0x00000002" and state()["version"] != "", p)
        svc.terminate(); svc.wait()
        open(os.path.join(pages, "filler"), "wb").write(b"x" * (17 << 20))
        svc = start_service(root, "--web", str(WEB_PORT))
        state()
        p, log = opened(2)
        check("pages: more than 16 MB is not kept", not os.path.exists(os.path.join(pages, "filler")) and p["pictures"][0]["state"] == "ready", os.listdir(pages))
        s = job("/api/cache/clear")
        check("pages: Clear cache takes them away", not os.path.isdir(pages) or not os.listdir(pages), s["job"])
    finally:
        Handler.hold.clear()
        svc.terminate()
        svc.wait()
    tool(certs)


def tool(certs):
    """repo-tool.py page"""
    repo, own = os.path.join(WORK, "repo"), os.path.join(WORK, "project")
    run = lambda *a: subprocess.run(REPO_TOOL + list(a), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    listed = lambda: json.load(open(os.path.join(repo, "spappstore.json"), encoding="utf-8"))["apps"][0]
    run("init", repo, "--name", "Tool")
    run("add", repo, make_pkg(os.path.join(WORK, "app"), 0x71, "Paged", 100))
    os.makedirs(os.path.join(own, "docs", "my shots"))
    os.makedirs(os.path.join(own, "img"))
    for n, w in (("docs/my shots/a.png", 5), ("img/a.png", 6), ("img/huge.png", 3000)):
        open(os.path.join(own, n), "wb").write(png(w, 3))
    open(os.path.join(own, "README.md"), "w", encoding="utf-8").write("# Paged\n![one](docs/my%20shots/a.png) ![two](img/a.png)\n<img src=\"img/huge.png\"> ![web](https://example.com/x.png)\n")
    open(os.path.join(own, "CHANGELOG.md"), "w", encoding="utf-8").write("## 100\n- new\n")
    out = run("page", repo, "paged", "--page", os.path.join(own, "README.md"), "--changes", os.path.join(own, "CHANGELOG.md")).stdout
    text = open(os.path.join(repo, "pages", "0x00000071", "README.md"), encoding="utf-8").read()
    check("tool: page copies the texts and their pictures, two of the same name too", (listed().get("page"), listed().get("changes")) == ("pages/0x00000071/README.md", "pages/0x00000071/CHANGELOG.md") and
          "![one](images/a.png) ![two](images/a-2.png)" in text and open(os.path.join(repo, "pages", "0x00000071", "images", "a-2.png"), "rb").read() == png(6, 3), (out, text))
    open(os.path.join(own, "docs", "CHANGELOG.md"), "w", encoding="utf-8").write("## 100\n![new](my%20shots/a.png)\n")
    at = lambda *a: open(os.path.join(repo, "pages", "0x00000071", *a), "rb").read()
    for _ in range(2):                                      # in one go, and one after the other
        run("page", repo, "paged", "--changes", os.path.join(own, "docs", "CHANGELOG.md"))
        open(os.path.join(own, "img", "a.png"), "rb").close()
        open(os.path.join(own, "ONE.md"), "w", encoding="utf-8").write("![two](img/a.png)\n")
        run("page", repo, "paged", "--page", os.path.join(own, "ONE.md"), "--changes", os.path.join(own, "docs", "CHANGELOG.md"))
    pictures = [at(*re.search(r"\]\(([^)]+)", at(f).decode()).group(1).split("/")) for f in ("README.md", "CHANGELOG.md")]
    check("tool: a picture of the changes does not take the place of one of the page with the same name", pictures == [png(6, 3), png(5, 3)], [p[16:24] for p in pictures])
    run("page", repo, "paged", "--page", os.path.join(own, "README.md"), "--changes", os.path.join(own, "CHANGELOG.md"))
    check("tool: and says which will not be shown", "3000 x 3 pixels" in out and "https://example.com/x.png" in out, out)
    was = listed()
    run("add", repo, make_pkg(os.path.join(WORK, "app2"), 0x71, "Paged", 200))
    now = listed()
    check("tool: a new version keeps the page", now["versionCode"] == 200 and [now.get(k) for k in ("page", "changes")] == [was["page"], was["changes"]] and not [v for v in now["versions"] if "page" in v], now)
    run("add", repo, make_pkg(os.path.join(WORK, "app3"), 0x71, "Paged", 50), "--older")
    check("tool: an older one too", listed().get("page") == was["page"], listed())
    out = run("check", repo)
    check("tool: check looks at the page, and it is no reason to refuse the app", out.returncode == 0 and "3000 x 3 pixels" in out.stdout, out.stdout)
    run("page", repo, "0x71", "--remove")
    check("tool: a page can be taken away", "page" not in listed() and "changes" not in listed(), listed())
