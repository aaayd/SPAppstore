"""The logs in the folder that all apps share go after some days, and nothing else does."""
from harness import *

DAY = 86400


def run(certs):
    root, app = make_unit("unit", certs)
    logs = os.path.join(root, "HDD3", "homebrew", "logs")
    data = os.path.join(app, "..", "data")

    def put(path, days):
        path = os.path.join(root, "HDD3", *path.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").write("x")
        os.utime(path, (time.time() - days * DAY,) * 2)

    def there():
        """what there is in the shared folder, but for Homebrew's own of this run"""
        out = []
        for d, _, files in os.walk(logs):
            out += [os.path.relpath(os.path.join(d, f), logs).replace(os.sep, "/") for f in files]
        return sorted(f for f in out if not f.startswith(("Homebrew/service.", "Homebrew/view.") if UNIT else "Homebrew/service."))

    def until(want):
        end = time.time() + 10
        while there() != sorted(want) and time.time() < end:
            time.sleep(0.1)
        time.sleep(0.3)
        return there()
    others = ["homebrew/Store/keep.log", "Qt/0x00000010/data/view.log", "homebrew/top.log"]      # not in the folder of an app there
    for p in others:
        put(p, 400)
    put("homebrew/logs/loose.log", 400)
    put("homebrew/logs/Weather/view.log", 0)
    put("homebrew/logs/Weather/view.1.log", 2)
    put("homebrew/logs/Weather/view.2.log", 6.9)
    put("homebrew/logs/Weather/view.3.log", 7.1)
    put("homebrew/logs/Weather/view.4.log", 29.9)
    put("homebrew/logs/Doom/VIEW.LOG", 30.1)
    put("homebrew/logs/Doom/notes.txt", 400)
    put("homebrew/logs/Doom/log", 400)
    put("homebrew/logs/Doom/more/deep.log", 400)
    put("homebrew/logs/Doom/ahead.log", -50)
    put("homebrew/logs/Doom/noclock.log", 9000)           # written before the unit knew the time
    stay = ["loose.log", "Doom/notes.txt", "Doom/log", "Doom/more/deep.log", "Doom/ahead.log", "Doom/noclock.log"]
    weather = ["Weather/view.log"] + ["Weather/view.%d.log" % i for i in (1, 2, 3, 4)]
    svc = start_service(root)
    try:
        s = state()
        check("old logs: gone after 30 days, unless something else was chosen", s["logDays"] == 30 and until(stay + weather) == sorted(stay + weather), (s["logDays"], there()))
        ok = api("/api/logs/keep?days=7", post=True)["ok"]
        check("old logs: a shorter time counts at once", ok and api("/api/state")["logDays"] == 7 and until(stay + weather[:3]) == sorted(stay + weather[:3]), there())
        bad = [api("/api/logs/keep" + q, post=True)["ok"] for q in ("", "?days=", "?days=x", "?days=366", "?days=-1")]
        check("old logs: what is no number of days is refused", not any(bad) and api("/api/state")["logDays"] == 7, bad)
        held = open(os.path.join(logs, "Weather", "view.2.log"))         # another program has it open
        ok = api("/api/logs/keep?days=1", post=True)["ok"]
        r = until(stay + ["Weather/view.log", "Weather/view.2.log"])
        held.close()
        check("old logs: one that is in use stays, the others go", ok and r == sorted(stay + ["Weather/view.log", "Weather/view.2.log"]), r)
        svc.terminate(); svc.wait()
        svc = start_service(root)
        s = state()
        check("old logs: the choice is remembered, and it is done at each start", s["logDays"] == 1 and until(stay + ["Weather/view.log"]) == sorted(stay + ["Weather/view.log"]), (s["logDays"], there()))
        api("/api/logs/keep?days=0", post=True)
        put("homebrew/logs/Weather/view.5.log", 300)
        svc.terminate(); svc.wait()
        svc = start_service(root)
        s = state()
        time.sleep(1.5)
        check("old logs: never means never", s["logDays"] == 0 and "Weather/view.5.log" in there(), (s["logDays"], there()))
        svc.terminate(); svc.wait()
        open(os.path.join(data, "log-days.txt"), "w").write("many")
        svc = start_service(root)
        check("old logs: a choice that cannot be read is the usual one", state()["logDays"] == 30 and "Weather/view.5.log" not in until(stay + ["Weather/view.log"]), there())
        check("old logs: nothing outside the folders of the apps there was touched", all(os.path.isfile(os.path.join(root, "HDD3", *p.split("/"))) for p in others) and
              os.path.isfile(os.path.join(data, "store.log")) and os.path.isfile(os.path.join(logs, "Homebrew", "service.log")))
        put("homebrew/logs/Weather/view.1.log", 0)
        held = open(os.path.join(logs, "Weather", "view.log"))
        ok = api("/api/cache/clear", post=True)["ok"]
        r = there()
        held.close()
        left = ["loose.log", "Doom/notes.txt", "Doom/log", "Doom/more/deep.log", "Weather/view.log"]
        check("clearing the cache deletes the logs there too, of any age, but for one in use", ok and r == sorted(left), r)
        check("and nothing else", all(os.path.isfile(os.path.join(root, "HDD3", *p.split("/"))) for p in others) and os.path.isfile(os.path.join(data, "store.log")) and
              os.path.isfile(os.path.join(logs, "Homebrew", "service.log")) and api("/api/state")["logDays"] == 30)
    finally:
        svc.terminate(); svc.wait()
