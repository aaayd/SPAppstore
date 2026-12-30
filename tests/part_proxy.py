"""An HTTP CONNECT proxy in front of the same HTTPS servers as the other tests."""
import select
import socket
import socketserver

from harness import *


class ConnectProxy(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port, targets):
        super().__init__(("127.0.0.1", port), ConnectHandler)
        self.targets = targets
        self.requests = []
        threading.Thread(target=self.serve_forever, daemon=True).start()


class ConnectHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(15)
        request = self.rfile.readline(1024).decode("ascii").strip()
        headers = []
        while len(headers) < 16:
            line = self.rfile.readline(1024)
            if line == b"\r\n":
                break
            if not line:
                return
            headers.append(line.strip().decode("ascii"))
        else:
            return
        parts = request.split()
        if len(parts) != 3 or parts[0] != "CONNECT" or parts[2] != "HTTP/1.1" or "Host: " + parts[1] not in headers:
            self.wfile.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
            return
        target = parts[1]
        self.server.requests.append(target)
        port = self.server.targets.get(target)
        if not port:
            self.wfile.write(b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n")
            return
        with socket.create_connection(("127.0.0.1", port), timeout=15) as upstream:
            self.wfile.write(b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: local-test\r\n\r\n")
            try:
                while True:
                    readable, _, _ = select.select([self.connection, upstream], [], [], 15)
                    if not readable:
                        return
                    for source in readable:
                        data = source.recv(16384)
                        if not data:
                            return
                        (upstream if source is self.connection else self.connection).sendall(data)
            except (ConnectionResetError, BrokenPipeError):
                pass


def run(certs):
    repo = os.path.join(WORK, "repo")
    pkg = make_pkg(os.path.join(WORK, "hello"), 0x10, "Hello Test", 100)
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Proxy test"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", repo, pkg], **QUIET)
    index = os.path.join(repo, "spappstore.json")
    with open(index, encoding="utf-8") as f:
        data = json.load(f)
    app = data["apps"][0]
    name = os.path.basename(app["url"])
    shutil.copyfile(os.path.join(repo, app["url"]), os.path.join(repo, name))
    local = "localhost:%d" % WEB_PORT
    app["url"] = "https://%s/redirect/test/repo/releases/download/1/%s" % (local, name)
    checksum = app["sha256"]

    def write_index(sha):
        app["sha256"] = sha
        with open(index, "w", encoding="utf-8") as f:
            json.dump(data, f)

    write_index("0" * 64)
    origin = serve_repo(repo, WEB_PORT, certs)
    serve_repo(repo, BAD_PORT, certs, "other")
    sni = []
    origin.socket.context.set_servername_callback(lambda sock, host, ctx: sni.append(host))
    root, installed_app = make_unit("unit-proxy", certs)
    for filename in ("default-repos.txt", "update-repo.txt"):
        open(os.path.join(installed_app, filename), "w").close()
    targets = {local: WEB_PORT, "release-assets.githubusercontent.com:443": WEB_PORT,
               "localhost:%d" % BAD_PORT: BAD_PORT, "wrong.test:443": WEB_PORT}
    proxy = ConnectProxy(FIRST + 6, targets)
    rejecting = ConnectProxy(FIRST + 7, {})
    proc = start_service(root)

    def set_proxy(on, port=FIRST + 6, host="127.0.0.1"):
        return api("/api/proxy?" + urllib.parse.urlencode(dict(on=on, host=host, port=port)), post=True)

    def refresh():
        return job("/api/refresh")["repos"][0]

    def picture_known(sha):
        """After the list the service looks into each package for a picture, in the background and through the same proxy. What it found
        is kept in a file, also if there is none, and it does not ask again: from then on the tunnels are those of the next job."""
        icons, end = os.path.join(os.path.dirname(installed_app), "data", "icons"), time.time() + 30
        while time.time() < end:
            if os.path.isdir(icons) and any(f.startswith(sha[:16]) and f.endswith(".png") for f in os.listdir(icons)):
                return True
            time.sleep(0.05)
        return False

    def install():
        return job("/api/install?repo=0&id=0x10")["job"]["error"]

    try:
        s = state()
        check("proxy is off by default", s["proxy"] == {"on": False, "host": "", "port": 0}, s["proxy"])
        add_repo("https://%s/spappstore.json" % local)
        check("proxy off: the HTTPS repository loads directly", refresh()["loaded"] and not proxy.requests)
        for field, val in (("host", "http://localhost"), ("host", "256.1.2.3"), ("port", "65536"), ("port", "0x50")):
            r = set_proxy(1, **{field: val})
            check("proxy rejects invalid %s %s" % (field, val), not r["ok"] and ("Invalid HTTP proxy " + field) in r["error"], r)
        check("proxy settings save", set_proxy(1)["ok"])
        proc.terminate(); proc.wait()
        proc = start_service(root)
        s = state()
        check("proxy settings survive a service restart", s["proxy"] == {"on": True, "host": "127.0.0.1", "port": FIRST + 6}, s["proxy"])
        r = refresh()
        check("HTTP CONNECT retrieves the HTTPS index", r["loaded"] and local in proxy.requests, (r, proxy.requests))
        check("the package was looked into for a picture, through the proxy", picture_known("0" * 64))
        at = len(proxy.requests)
        err = install()
        check("a same-host redirect reuses the tunnel and the next host opens its own", proxy.requests[at:][:2] ==
              [local, "release-assets.githubusercontent.com:443"], proxy.requests[at:])
        check("TLS uses the redirected destination name as SNI", "release-assets.githubusercontent.com" in sni, sni)
        check("SHA-256 mismatch still fails through the tunnel", "SHA-256" in err or "checksum" in err, err)
        write_index(checksum)
        refresh()
        err = install()
        check("the verified package installs through the proxy", err == "" and any(a["id"] == "0x00000010" for a in state()["installed"]), err)

        at = len(Handler.asked)
        set_proxy(1, FIRST + 7, "localhost")
        r = refresh()
        check("changed proxy: CONNECT refusal is explicit and never falls back", "refused CONNECT (HTTP 407)" in r["error"]
              and local in rejecting.requests and "/spappstore.json" not in Handler.asked[at:], (r, rejecting.requests))
        set_proxy(1, FIRST + 8)
        r = refresh()
        check("unreachable proxy has its own error", "Cannot reach the HTTP proxy" in r["error"], r)
        set_proxy(1)
        for host, error in (("localhost:%d" % BAD_PORT, "not from a trusted authority"), ("wrong.test", "different host")):
            add_repo("https://%s/spappstore.json" % host)
            r = job("/api/refresh")["repos"][1]
            check("proxy TLS still rejects certificates for " + host, "TLS through the HTTP proxy failed" in r["error"] and error in r["error"], r)
            api("/api/repo/remove?index=1", post=True)
        check("the installed version was looked into for a picture, too", picture_known(checksum))
        set_proxy(0)
        at = len(proxy.requests)
        r = refresh()
        check("disabled proxy returns to the direct path", r["loaded"] and not r["error"] and local not in proxy.requests[at:], r)
    finally:
        proc.terminate(); proc.wait()
        proxy.shutdown(); proxy.server_close()
        rejecting.shutdown(); rejecting.server_close()
