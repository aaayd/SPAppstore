#!/usr/bin/env python3
"""SPAppstore - end-to-end test of the service on a PC.

Runs the PC build of the service (python build.py host) against a folder that
stands in for the unit's drives and a local HTTPS server with its own test
certificate authority, then drives it through the same API the QML view uses:
add a repository, refresh, install, update, refuse bad packages, uninstall.

  python tests/selftest.py          every part, side by side (about a minute)
  python tests/selftest.py <part>   one of them: store, network, selfupdate, ihu, arbiter, handover, branches, versions, pictures, autostart, updates, betas, conflicts, usb, usbself, discover, cache, oldlogs, queue, queuelive, damaged, autoadd, rescue, pages, unpacking, lost

  UNIT=3.0 python tests/selftest.py [part]    the same with the car's own programs, on an emulated IHU 3.0 (or 3.2): see tests/arm_unit.py

The screen has a test of its own, tests/screen.py. Needs the `openssl` command (Git for Windows ships one). Nothing leaves the PC."""
import importlib
import re

from harness import *


def run_part():
    shutil.rmtree(WORK, ignore_errors=True)
    certs = os.path.join(WORK, "certs")
    make_certs(certs)
    try:
        importlib.import_module("part_" + PART).run(certs)
    except BaseException:                                   # the unit may be what ended: what it said last tells why
        out = os.path.join(WORK, "service.out")
        if os.path.isfile(out):
            print("---- the end of service.out\n" + open(out, encoding="ascii", errors="backslashreplace").read()[-6000:] + "\n----")
        raise
    if UNIT:                                                # it can also end where no check looks
        ran = os.path.join(WORK, "service.out")
        check("it was the car's program that ran, on the IHU " + UNIT, os.path.isfile(ran) and b"SPAppstoreService.exe: [" in open(ran, "rb").read() and b"listening on" in open(ran, "rb").read())
        crashes = [os.path.join(d, "crash.txt") for d, _, files in os.walk(WORK) if "crash.txt" in files]
        check("no program crashed on the IHU " + UNIT, not crashes, "".join(open(c).read() for c in crashes))
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if results and all(results) else 1


def main():
    """`selftest.py` runs every part, side by side; `selftest.py <part>` one of them"""
    if not UNIT and not (os.path.isfile(SVC) and os.path.isfile(SVC_NEXT)):
        sys.exit("build the PC services first: python build.py host")
    if PART:
        return run_part()
    os.makedirs(WORK, exist_ok=True)
    parts = UNIT_PARTS if UNIT else PARTS
    outs = {p: os.path.join(WORK, p + ".out") for p in parts}
    procs = {p: subprocess.Popen([sys.executable, os.path.abspath(__file__), p], stdout=open(outs[p], "wb"), stderr=subprocess.STDOUT) for p in parts}
    good = total = 0
    for p in parts:
        procs[p].wait()
        text = open(outs[p], "rb").read().decode("utf-8", "replace")
        print("---- %s\n%s" % (p, text.rstrip()))
        m = re.search(r"(\d+) of (\d+) checks passed", text)
        if m:
            good, total = good + int(m.group(1)), total + int(m.group(2))
        else:
            print("FAIL: %s did not finish" % p)
    ok = not any(q.returncode for q in procs.values())
    print("\n%s%d of %d checks passed; each part's units and logs are in %s" % ("" if ok else "NOT GOOD: ", good, total, WORK))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
