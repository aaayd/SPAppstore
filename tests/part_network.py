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
            half = len(calls) // 2
            if half and calls[:half] == calls[half:]:       # a second connection, for the app's picture: the same calls again
                calls = calls[:half]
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
    """a refresh that gets no answer, as on a unit without a connection, must not be in the way of a removal"""
    root, app = make_unit("unit-offline", certs)
    silent = socket.create_server(("127.0.0.1", SILENT_PORT))        # takes connections and never says a word
    target = os.path.join(root, "HDD3", "Qt", "0x00000010")
    proc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        job("/api/refresh")
        err = job("/api/install?repo=0&id=0x10")["job"]["error"]
        check("offline: an app is there to be removed", err == "" and os.path.isdir(target), err)
        add_repo("https://localhost:%d/spappstore.json" % SILENT_PORT)
        api("/api/refresh", post=True)
        time.sleep(1)
        s = api("/api/state")
        check("offline: the refresh hangs", s["job"]["running"] and s["job"]["kind"] == "refresh", s["job"])
        t0 = time.time()
        r = api("/api/uninstall?id=0x10", post=True)
        s = wait_job()
        check("offline: an app can be removed while a refresh hangs", r["ok"] and s["job"]["kind"] == "uninstall" and s["job"]["error"] == "" and
              s["job"]["app"] == "Hello Test" and not s["installed"] and not os.path.exists(target) and time.time() - t0 < 5, (r, s["job"]))
        time.sleep(1)
        s = api("/api/state")
        check("offline: the refresh behind it does not disturb the outcome", not s["job"]["running"] and s["job"]["kind"] == "uninstall" and s["job"]["phase"] == "done", s["job"])
        api("/api/repo/remove?index=1", post=True)
        api("/api/install?repo=0&id=0x10", post=True)
        time.sleep(1)
        check("offline: a job that needs the network waits for the refresh", api("/api/state")["job"]["phase"] == "starting", api("/api/state")["job"])
        r = api("/api/uninstall?id=0x10", post=True)
        check("offline: an install is not pushed aside by a removal", not r["ok"], r)
        silent.close()                                               # the hanging connection ends when the service gives up on it
        s = wait_job(90)
        check("offline: and then runs", s["job"]["error"] == "" and os.path.isdir(target), s["job"])
        check("offline: a list changed meanwhile is not overwritten by the refresh", len(s["repos"]) == 1 and s["repos"][0]["loaded"] and len(s["apps"]) == 1, s["repos"])
    finally:
        proc.terminate(); proc.wait()


def run(certs):
    repo = os.path.join(WORK, "repo")
    subprocess.check_call(REPO_TOOL + ["init", repo, "--name", "Network test"], **QUIET)
    subprocess.check_call(REPO_TOOL + ["add", repo, make_pkg(os.path.join(WORK, "hello"), 0x10, "Hello Test", 100)], **QUIET)
    permit(certs, repo)
    offline(certs, repo)
