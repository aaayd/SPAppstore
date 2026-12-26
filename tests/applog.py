#!/usr/bin/env python3
"""The log folder all apps share (ihu/applog.h), tested on a PC: python tests/applog.py. Needs only ziglang."""
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), "build", "applog")
EXE, DRIVE = os.path.join(WORK, "applog-test.exe"), os.path.join(WORK, "HDD3")
LOGS = os.path.join(DRIVE, "homebrew", "logs")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
subprocess.check_call([sys.executable, "-m", "ziglang", "cc", "-O1", "-Wall", "-Wextra", "-Werror", "-municode", "-o", EXE, os.path.join(HERE, "applog-test.c")])
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -> %s" % (detail,)))


def run(app, program, *more):
    return subprocess.call([EXE, DRIVE, app, program] + [str(m) for m in more])


def files(app):
    return sorted(os.listdir(os.path.join(LOGS, app)))


def read(app, name):
    return open(os.path.join(LOGS, app, name), newline="").read()


check("without the drive nothing is made, and the program goes on", run("Doom", "view") == 1 and not os.path.exists(DRIVE))
os.makedirs(DRIVE)
check("the first run", run("Doom", "view", 3) == 0 and files("Doom") == ["view.log"], os.listdir(WORK))
text = read("Doom", "view.log")
check("its first line says who and when", re.match(r"==== Doom view, 20\d\d-\d\d-\d\d \d\d:\d\d:\d\d UTC by the unit's clock, \d+ s after the unit started\r\n", text) and text.count("\r\n") == 4, text[:120])
for i in range(2, 13):                                  # run i writes i lines
    run("Doom", "view", 100 + i)
check("ten runs are kept", files("Doom") == ["view.%d.log" % i for i in range(1, 10)] + ["view.log"], files("Doom"))
check("newest first", [read("Doom", "view.log" if not i else "view.%d.log" % i).count("xx\r\n") for i in range(10)] == list(range(112, 102, -1)))
run("Doom", "service")
run("Weather", "view")
check("each program and each app has its own", "service.log" in files("Doom") and files("Weather") == ["view.log"] and read("Doom", "view.log").count("xx\r\n") == 112)

p = subprocess.Popen([EXE, DRIVE, "Auto", "view", "5", "3000"])
time.sleep(1)
seen = read("Auto", "view.log")
check("another program can read it while it is written", seen.count("xx\r\n") == 5)
check("the same program a second time leaves it alone", run("Auto", "view", 7) == 1 and files("Auto") == ["view.log"] and read("Auto", "view.log") == seen)
p.wait()

with open(os.path.join(LOGS, "Auto", "view.log")) as f:  # Python opens it as a reader that does not let it be moved
    check("while somebody reads it, a new run goes on at its end", run("Auto", "view", 7) == 0 and files("Auto") == ["view.log"] and
          read("Auto", "view.log").startswith(seen) and read("Auto", "view.log").count("==== ") == 2, files("Auto"))

run("Long", "view", 12000)                              # 1.2 MB
sizes = [os.path.getsize(os.path.join(LOGS, "Long", f)) for f in files("Long")]
check("a long run goes on in a new file, nothing lost", len(sizes) == 3 and max(sizes) <= 512 * 1024 + 100 and
      sum(read("Long", f).count("xx\r\n") for f in files("Long")) == 12000, sizes)
print("%d of %d checks passed" % (sum(map(bool, results)), len(results)))
sys.exit(0 if all(results) else 1)
