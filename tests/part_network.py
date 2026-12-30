"""The unit's network permit: the service asks the view, the view registers the host with the unit's framework.
And what works while there is no connection."""
import socket

from harness import *


def permit(certs, repo):
    serve_repo(repo, WEB_PORT, certs)
    root, app = make_unit("unit-permit", certs)

    def refresh():
        return job("/api/refresh")["repos"][0]
    proc = start_service(root, "--permit")
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        svc_log = lambda: open(os.path.join(app, "..", "data", "store.log"), encoding="utf-8", errors="replace").read()
        for mode in ("ok", "silent", "reject"):
            at = len(svc_log())
            view = subprocess.Popen([PERMIT, mode, "6"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(0.5)
            r0 = refresh()
            out = view.communicate(timeout=30)[0]
            calls = [l for l in out.splitlines() if not l.startswith("#")]
            one = calls.index("off") + 1 if "off" in calls else len(calls)
            if calls == calls[:one] * (len(calls) // max(one, 1)):      # further connections, as for the app's picture: the same calls again, each time all of them
                calls = calls[:one]
            check("network permit (%s): the framework gets the expected calls, in order, and the host is given back" % mode,
                  calls == ["on 1 100", "connect https://localhost:443/ 1 0 0", "control 0", "control 1", "off"], calls)
            said = svc_log()[at:]
            check("network permit (%s): the service learns the answer before it connects" % mode,
                  ("permit: refused for localhost: the unit's network framework rejected the registration (7)" if mode == "reject"
                   else "permit: granted for localhost") in said and r0["loaded"], said)
        at = len(svc_log())
        time.sleep(1)
        refresh()
        check("network permit: without a screen the service says so and does not hang", "permit: no screen is running" in svc_log()[at:], svc_log()[at:])
    finally:
        proc.terminate(); proc.wait()


def offline(certs, repo):
    """a refresh that gets no answer, as on a unit without a connection, is in the way of nothing"""
    root, app = make_unit("unit-offline", certs)
    silent = socket.create_server(("127.0.0.1", SILENT_PORT))        # takes connections and never says a word
    target = os.path.join(root, "HDD3", "Qt", "0x00000010")
    listed = os.path.join(app, "..", "data", "listed.bin")
    good, dead = "https://localhost:%d/spappstore.json" % WEB_PORT, "https://localhost:%d/spappstore.json" % SILENT_PORT
    proc = start_service(root)

    def hang():
        api("/api/refresh", post=True)
        time.sleep(1)
        j = api("/api/state")["job"]
        return j["running"] and j["kind"] == "refresh"

    def quick(path):
        """asked for while a refresh hangs: the answer, the state when the job is over, and was it soon"""
        hung, t0 = hang(), time.time()
        r = api(path, post=True)
        return r, wait_job(), hung and time.time() - t0 < 6
    try:
        state()
        add_repo(good)
        job("/api/refresh")
        add_repo(dead)
        r, s, soon = quick("/api/install?repo=0&id=0x10")
        check("offline: an app can be installed while a refresh hangs", r["ok"] and soon and s["job"]["kind"] == "install" and s["job"]["error"] == "" and os.path.isdir(target), (r, soon, s["job"]))
        r, s, soon = quick("/api/uninstall?id=0x10")
        check("offline: and removed", r["ok"] and soon and s["job"]["kind"] == "uninstall" and s["job"]["error"] == "" and
              s["job"]["app"] == "Hello Test" and not s["installed"] and not os.path.exists(target), (r, soon, s["job"]))
        time.sleep(1)
        s = api("/api/state")
        check("offline: the refresh that was stopped does not disturb the outcome", not s["job"]["running"] and s["job"]["kind"] == "uninstall" and s["job"]["phase"] == "done" and len(s["apps"]) == 1, s["job"])
        t0 = time.time()
        s = job("/api/refresh")
        took = time.time() - t0
        check("offline: a refresh gives up after seconds, and keeps what the others list", took < 16 and s["repos"][0]["loaded"] and not s["repos"][1]["loaded"] and s["repos"][1]["error"] and len(s["apps"]) == 1, (took, s["repos"]))
        r, s, soon = quick("/api/repo/remove?index=1")
        check("offline: the list of repositories can be changed while a refresh hangs", r["ok"] and soon and len(s["repos"]) == 1 and s["repos"][0]["loaded"] and len(s["apps"]) == 1, (r, soon, s["repos"]))
        job("/api/refresh")

        def again():
            proc.terminate(); proc.wait()
            return start_service(root)
        add_repo(dead)
        proc = again()
        s = state()
        check("the apps are listed at once when the service starts", [a["name"] for a in s["apps"]] == ["Hello Test"] and s["repos"][0]["loaded"] and s["repos"][0]["name"] == "Network test" and
              not s["repos"][1]["loaded"] and s["repos"][1]["error"] == "" and not s["job"]["running"], (s["apps"], s["repos"]))
        s = job("/api/install?repo=0&id=0x10")
        check("and one of them can be installed without a refresh", s["job"]["error"] == "" and os.path.isdir(target), s["job"])
        api("/api/repo/switch?index=0&on=0", post=True)
        proc = again()
        s = state()
        check("a repository that is off lists nothing at the start either", s["apps"] == [], s["apps"])
        api("/api/repo/switch?index=0&on=1", post=True)
        whole = open(listed, "rb").read()
        for what, data in (("damaged", whole[:-1] + bytes([whole[-1] ^ 1])), ("cut off", whole[:len(whole) // 2]), ("empty", b"")):
            proc.terminate(); proc.wait()
            open(listed, "wb").write(data)
            proc = start_service(root)
            check("a list that is %s is not used" % what, state()["apps"] == [], "")
        api("/api/repo/remove?index=1", post=True)
        s = job("/api/refresh")
        check("and a refresh writes a good one", len(s["apps"]) == 1 and len(open(listed, "rb").read()) > 100, len(s["apps"]))
    finally:
        silent.close()
        proc.terminate(); proc.wait()


def run(certs):
    repo = os.path.join(WORK, "repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Network test"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", repo, make_pkg(os.path.join(WORK, "hello"), 0x10, "Hello Test", 100)], **QUIET)
    permit(certs, repo)
    offline(certs, repo)
