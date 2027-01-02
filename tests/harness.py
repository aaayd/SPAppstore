"""What the parts of the self-test share: the stand-in unit, its web server and certificates, test
packages, and the service's API. Each part has its own work folder and ports, taken from sys.argv."""
import ctypes
import hashlib
import http.server
import json
import os
import re
import shutil
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
SDK = os.path.join(APP, "ihu", "openihu")
REPO_TOOL = [sys.executable, os.path.join(APP, "tools", "repo-tool.py")]
QUIET = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
STRICT = bool(os.environ.get("STRICT"))                 # the service that ends where the C code is not well defined (strict_build.py)
SVC = os.path.join(APP, "build", "strict" if STRICT else "host", "storesvc.exe")
PARTS = ("store", "network", "selfupdate", "ihu", "arbiter", "handover", "branches", "versions", "pictures", "autostart", "updates", "betas", "conflicts", "usb", "usbself", "discover", "cache", "oldlogs", "queue", "queuelive", "damaged", "background", "backguard", "backself", "autoadd", "telemetry", "notify", "powercut", "rescue", "pages", "language", "unpacking", "lost", "restarts", "proxy")          # independent of each other: each has its own folder and ports, all run at once
PART = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in PARTS else ""
UNIT = os.environ.get("UNIT", "")                       # 3.0 or 3.2: the car's own programs, on an emulated unit (arm_unit.py)
UNIT_PARTS = ("store", "discover", "autoadd", "cache", "oldlogs", "queue", "queuelive", "branches", "conflicts", "pictures", "usb", "damaged", "background", "backguard", "backself", "telemetry", "powercut", "pages", "language", "unpacking", "lost", "restarts", "proxy")        # those that can run there: the others need the PC's service
WORK = os.path.join(APP, "build", "selftest" + ("-" + UNIT if UNIT else "-strict" if STRICT else ""), PART)
FIRST = 47211 + 15 * (PARTS.index(PART) if PART else 0) + 15 * len(PARTS) * (["", "3.0", "3.2"].index(UNIT) or 3 * STRICT)
API_PORT, WEB_PORT, BAD_PORT, CLEAN_PORT, UPDATE_PORT = range(FIRST, FIRST + 5)
SILENT_PORT = FIRST + 5
PERMIT = os.path.join(APP, "build", "host", "permit-test.exe")
SVC_NEXT = os.path.join(APP, "build", "host-next", "storesvc.exe")
STORE_APP = os.path.join("HDD3", "Qt", "0x000000C1", "app")
results = []
clock = [time.time()]


def check(name, ok, detail=""):
    results.append(ok)
    now = time.time()
    if now - clock[0] > 3:
        print("      (%.0f s for the next one)" % (now - clock[0]))
    clock[0] = now
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, ("  -> " + str(detail)) if (detail and not ok) else ""))


def openssl():
    exe = shutil.which("openssl")
    if not exe and shutil.which("git"):
        base = os.path.dirname(os.path.dirname(shutil.which("git")))
        for c in (os.path.join(base, "usr", "bin", "openssl.exe"), os.path.join(base, "mingw64", "bin", "openssl.exe")):
            if os.path.isfile(c):
                exe = c
    if not exe:
        sys.exit("the openssl command is needed for the test certificates")
    return exe


def make_certs(d):
    """two authorities; the server certificate of each is for 'localhost'"""
    ssl_exe = openssl()
    os.makedirs(d, exist_ok=True)
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    ext = os.path.join(d, "san.cnf")
    open(ext, "w").write("subjectAltName=DNS:localhost,DNS:github.com,DNS:raw.githubusercontent.com,DNS:release-assets.githubusercontent.com,DNS:www.gitgrep.com,DNS:api.github.com\nbasicConstraints=CA:FALSE\n")
    for ca in ("good", "other"):
        def run(*a):
            subprocess.check_call([ssl_exe] + list(a), cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", ca + "-ca.key", "-out", ca + "-ca.pem",
            "-subj", "/CN=SPAppstore test authority " + ca, "-days", "3",
            "-addext", "basicConstraints=critical,CA:TRUE")
        run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", ca + "-srv.key", "-out", ca + "-srv.csr", "-subj", "/CN=localhost")
        run("x509", "-req", "-in", ca + "-srv.csr", "-CA", ca + "-ca.pem", "-CAkey", ca + "-ca.key", "-CAcreateserial",
            "-out", ca + "-srv.pem", "-days", "3", "-extfile", "san.cnf")


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    asked = []                                          # every path that was asked for
    log = []                                            # and of those: (number of the connection, host, path, status)
    conns = 0
    answers = {}                                        # {path: status}: what it answers there instead
    hold = threading.Event()                            # while it is set, packages do not come: an update stays where it is
    hold_part = ".zip"                                  # or what has this in its address

    def setup(self):
        Handler.conns += 1
        self.conn = Handler.conns
        super().setup()

    def send_response(self, code, message=None):
        Handler.log.append((self.conn, self.headers.get("Host", ""), self.path, code))
        super().send_response(code, message)

    def log_message(self, *a):
        pass

    def do_GET(self):
        Handler.asked.append(self.path)
        while Handler.hold.is_set() and Handler.hold_part in self.path:
            time.sleep(0.02)
        if self.path in Handler.answers:
            self.send_response(Handler.answers[self.path])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status = os.path.join(self.directory, "api", "status")       # the search, out of order: "429 120" = with Retry-After
        if "/flaky/" in self.path or (self.path.startswith("/api/search") and os.path.isfile(status)):
            code, *after = open(status).read().split() if "/flaky/" not in self.path else ["500"]
            self.send_response(int(code))
            if after:
                self.send_header("Retry-After", after[0])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/search/repositories?"):            # GitHub's search: the file has the first word that is searched for as its name
            word = urllib.parse.parse_qs(self.path.split("?")[1])["q"][0].split()[0]
            status = os.path.join(self.directory, "search", "status")
            if os.path.isfile(status):
                self.send_response(int(open(status).read()))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.path = "/search/" + word
            if not os.path.isfile(os.path.join(self.directory, "search", word)):
                self.path = "/search/none"
                os.makedirs(os.path.join(self.directory, "search"), exist_ok=True)
                open(os.path.join(self.directory, "search", "none"), "w").write('{"total_count": 0, "items": []}')
        cut = os.path.join(self.directory, "api", "cut")             # of a path with this in it only half comes, once; not to who looks for the picture in it, and asks for parts
        if not self.headers.get("Range") and os.path.isfile(cut) and open(cut).read() in self.path:
            os.remove(cut)
            data = open(self.translate_path(self.path), "rb").read()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data[:len(data) // 2])
            self.close_connection = True
            return
        m = re.fullmatch(r"/([^/]+/[^/]+)/releases/(latest/download|download/[^/]+)/([^/]+)", self.path)
        if m:                                           # as github.com sends people to the files of a release
            latest = m.group(2).startswith("latest")
            self.send_response(302)
            self.send_header("Content-Security-Policy", "default-src 'none'; " + "x" * 4200)
            self.send_header("Location", "https://github.com/%s/releases/download/9/%s" % m.group(1, 3) if latest else
                             "https://release-assets.githubusercontent.com/%s?sig=%s" % (m.group(3) if not m.group(2).startswith("download/beta-") else m.group(2)[9:] + "/" + m.group(3), "s" * 900))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/toolong/"):
            self.send_response(302)
            self.send_header("Location", "https://localhost/" + "y" * 5000)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/redirect/"):          # exercises the redirect path
            self.send_response(302)
            self.send_header("Location", "/" + self.path[len("/redirect/"):])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/chunked/"):           # exercises chunked bodies
            path = os.path.join(self.directory, self.path[len("/chunked/"):].replace("/", os.sep))
            data = open(path, "rb").read()
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(data), 7001):
                part = data[i:i + 7001]
                self.wfile.write(b"%x\r\n" % len(part) + part + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            return
        part = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
        path = self.translate_path(self.path)
        if part and os.path.isfile(path) and os.path.getsize(path) > 1000000:        # parts of large files, as GitHub sends them; of others all comes
            data = open(path, "rb").read()[int(part.group(1)):int(part.group(2)) + 1]
            self.send_response(206)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.headers.get("Host", "") in ("raw.githubusercontent.com", "github.com"):       # it keeps the connection, and knows what one has already
            data = open(path, "rb").read() if os.path.isfile(path) else None
            tag = '"%s"' % hashlib.sha256(data or b"").hexdigest()
            same = data is not None and self.headers.get("If-None-Match") == tag
            self.send_response(404 if data is None else 304 if same else 200)
            if data is not None:
                self.send_header("ETag", tag)
            if not same:
                data = b"404: Not Found" if data is None else data
                self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(b"" if same else data)
            return
        self.close_connection = True                    # without saying so: the Store finds out when it asks again
        super().do_GET()


def serve(folder, port, cert, key):
    handler = lambda *a, **k: Handler(*a, directory=folder, **k)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.handle_error = lambda *a: None                      # the Store hangs up when it has what it needs
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def api(path, post=False):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (API_PORT, path), method="POST" if post else "GET",
                                 data=b"" if post else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def state(limit=40):
    """the service's state; waits for a service that is still starting"""
    end = time.time() + limit
    while True:
        try:
            return api("/api/state")
        except OSError:
            if time.time() > end:
                raise
            time.sleep(0.1)


def asked(path, limit=5):
    """like api, but a busy unit may refuse a connection for a moment; if it goes on, what the service said last is shown"""
    end = time.time() + limit
    while True:
        try:
            return api(path)
        except OSError as e:
            if not isinstance(getattr(e, "reason", e), ConnectionRefusedError):
                raise
            if time.time() > end:
                print("the service does not answer any more:\n" + open(os.path.join(WORK, "service.out"), errors="replace").read()[-3000:])
                raise
            time.sleep(0.2)


def wait_job(limit=60):
    end = time.time() + limit
    while time.time() < end:
        s = asked("/api/state")
        if not s["job"]["running"]:
            return s
        time.sleep(0.1)
    raise RuntimeError("the job did not finish")


def job(path):
    """starts a job, and gives the state when it is over"""
    api(path, post=True)
    return wait_job()


def add_repo(address):
    return api("/api/repo/add?url=" + urllib.parse.quote(address), post=True)


def start_service(root, *options):
    """the PC service on a stand-in unit; its output goes to service.out"""
    log = open(os.path.join(WORK, "service.out"), "ab")
    if UNIT:
        return subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "arm_unit.py"), UNIT, "--root", root, "--port", str(API_PORT)] + list(options), stdout=log, stderr=log)
    return subprocess.Popen([SVC, "--root", root, "--port", str(API_PORT)] + list(options), stdout=log, stderr=log)


def hold(path):
    """a file that another program has open. On Windows that is enough to keep it; elsewhere a lock tells the emulated unit (pc_files.py)"""
    f = open(path, "rb")
    if os.name != "nt":
        import fcntl
        fcntl.flock(f, fcntl.LOCK_SH)
    return f


def ticks():
    """GetTickCount"""
    return ctypes.windll.kernel32.GetTickCount() if os.name == "nt" else int(time.monotonic() * 1000) & 0xFFFFFFFF


def make_unit(name, certs):
    """an empty stand-in unit whose Store trusts the test authority: (root, the Store's app folder)"""
    root = os.path.join(WORK, name)
    app = os.path.join(root, STORE_APP)
    os.makedirs(app)
    os.makedirs(os.path.join(root, "SD"))
    if UNIT:
        os.makedirs(os.path.join(root, "Windows"))
        open(os.path.join(root, "Windows", {"3.0": "DDI_SGX.dll", "3.2": "DDI_RGX.dll"}[UNIT]), "w").close()
    shutil.copy(os.path.join(certs, "good-ca.pem"), os.path.join(app, "cacert.pem"))
    if PART != "notify":                                # else each refresh would search for repositories once more
        os.makedirs(os.path.join(os.path.dirname(app), "data"))
        open(os.path.join(os.path.dirname(app), "data", "notify-off"), "w").write("16")
    return root, app


def store_version():
    """the Store's version number in app.conf"""
    return int([l.split("=")[1].split(";")[0] for l in open(os.path.join(APP, "app.conf")) if l.split("=")[0].strip() == "Version"][0])


def make_pkg(folder, pid, name, version, extra=None):
    """an app folder with a manifest from ihu/openihu/tools/ihu-manifest.py"""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "qml", "parts"))
    conf = os.path.join(folder, "app.conf")
    open(conf, "w").write("PackageID = 0x%08X\nPartNumber = 49000099AA\nApplicationName = %s\nViewProcess = Hello.exe\n"
                          "Version = %d\n" % (pid, name, version))
    subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "ihu-manifest.py"), conf,
                           os.path.join(folder, "ManifestFile.ini")], stdout=subprocess.DEVNULL)
    os.remove(conf)
    open(os.path.join(folder, "Hello.exe"), "wb").write(os.urandom(300000) + b"version %d" % version)
    open(os.path.join(folder, "qml", "main.qml"), "w").write("import QtQuick 2.0\n" + "".join(
        "Rectangle { width: %d; height: %d; color: \"#%06x\" }\n" % (i, i * 3, i * 7919 % 0xFFFFFF) for i in range(9000)))
    open(os.path.join(folder, "qml", "parts", "empty.txt"), "w").close()
    for icon in ("app_pane.png", "icon.png", "mini.png", "tile_icon.png"):
        open(os.path.join(folder, icon), "wb").write(b"\x89PNG " + icon.encode() + os.urandom(500))
    for rel, data in (extra or {}).items():
        open(os.path.join(folder, rel), "wb").write(data)
    return folder


def program(*code):
    """a small program for the unit: one Thumb function of these half words, listed in .pdata as compilers do"""
    text = struct.pack("<%dH" % len(code), *code).ljust(512, b"\0")
    head = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0" + struct.pack("<HHIIIHH", 0x1C2, 2, 0, 0, 0, 224, 0x102)
    head += struct.pack("<HHIIIIIII", 0x10B, 0, 512, 512, 0, 0x1001, 0x1000, 0x2000, 0x10000).ljust(224, b"\0")
    head += struct.pack("<8sIIIIIIHHI", b".text", len(code) * 2, 0x1000, 512, 512, 0, 0, 0, 0, 0x60000020)
    head += struct.pack("<8sIIIIIIHHI", b".pdata", 8, 0x2000, 512, 1024, 0, 0, 0, 0, 0x40000040)
    return head.ljust(512, b"\0") + text + struct.pack("<II", 0x1001, 1 | len(code) << 2).ljust(512, b"\0")


RUNS = program(0x2000, 0x4770)                          # movs r0, #0; bx lr
TABLE = program(0xBF00, 0xBF00, 0xBF00, 0xE8DF, 0xF002, 0x3E03, 0x3228, 0x581F, 0xBF00, 0xBF00, 0xBF00, 0xF001, 0xFF75, 0x4770)     # tbb, its table, and soon after it a call whose second half alone looks like NEON
DIVIDES = program(0xFBB0, 0xF0F1, 0x4770)               # udiv r0, r0, r1: a Cortex-A9 has none


def soon(what):
    """what(), for a loop that waits for an update: while a file is being replaced it is not there for a moment, which is "not yet\""""
    try:
        return what()
    except (FileNotFoundError, PermissionError):
        return False


def file_hash(path):
    for _ in range(20):                                  # a file that is being replaced cannot be read for a moment
        try:
            return hashlib.sha256(open(path, "rb").read()).hexdigest()
        except PermissionError:
            time.sleep(0.1)
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def stop_services():
    """ends the Store services started from this part's own folder: they start each other, so no handle is held"""
    if os.name != "nt":                                 # there is only the emulated unit there, which has them all in one process
        return
    subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process SPAppstoreService -ErrorAction SilentlyContinue | "
                    "Where-Object { $_.Path -and $_.Path.StartsWith($env:PART_FOLDER) } | Stop-Process -Force"],
                   env=dict(os.environ, PART_FOLDER=os.path.abspath(WORK) + os.sep), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def store_package(folder, service, code, mark, certs, boot=False):
    """the Store's own app folder, as `build.py release` publishes it, with this service program. boot: with the manifest
    of 1.1.2 and before, which had the unit start the service by itself"""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "qml"))
    conf = os.path.join(folder, "app.conf")
    open(conf, "w").write("PackageID = 0x000000C1\nPartNumber = 99535041AA\nApplicationName = SPAppstore\n"
                          "ViewProcess = SPAppstore.exe\n%sVersion = %d\n" % ("ServiceProcess1 = SPAppstoreService.exe\n" if boot else "", code))
    subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "ihu-manifest.py"), conf,
                           os.path.join(folder, "ManifestFile.ini")], stdout=subprocess.DEVNULL)
    os.remove(conf)
    shutil.copy(service, os.path.join(folder, "SPAppstoreService.exe"))
    shutil.copy(os.path.join(certs, "good-ca.pem"), os.path.join(folder, "cacert.pem"))
    open(os.path.join(folder, "SPAppstore.exe"), "wb").write(b"view program, " + mark)
    open(os.path.join(folder, "qml", "main.qml"), "wb").write(b"// screen, " + mark)
    open(os.path.join(folder, "update-repo.txt"), "w").write("# where this Store looks for its own updates\nlocalhost:%d\n" % UPDATE_PORT)
    for icon in ("app_pane.png", "icon.png", "mini.png", "tile_icon.png"):
        open(os.path.join(folder, icon), "wb").write(b"\x89PNG " + icon.encode())
    return folder


def tree_hash(folder):
    out = {}
    for root, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(root, f)
            out[os.path.relpath(p, folder).replace(os.sep, "/")] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def serve_repo(folder, port, certs, authority="good"):
    return serve(folder, port, os.path.join(certs, authority + "-srv.pem"), os.path.join(certs, authority + "-srv.key"))
