#!/usr/bin/env python3
"""ihu/start_guard.h in a small service, on an emulated IHU 3.0 and 3.2 that is switched on again and again.

  python tests/start_guard.py        a few seconds. Needs: pip install ziglang==0.17.1 unicorn==2.1.4

That the unit goes down when a service that it started ends in a fault is taken from what owners report; here it is simply so."""
import contextlib
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import arm_unit
from arm_unit import HERE, Crash, Unit

APP = "\\HDD3\\Qt\\0x00000099\\app\\"
results = []

# what it does is the first letter of the file "how" beside it
SERVICE = """#include <ihu/ihu.h>
#ifdef GUARDED
#include "%s"
#else
#define start_guard_begin() 1
#define start_guard_ok()
#endif
int zero;
int ihu_main(void)
{
  char how = 0;
  DWORD n;
  HANDLE h;
  if (!start_guard_begin()) return 0;
  h = CreateFileW(L"\\\\HDD3\\\\Qt\\\\0x00000099\\\\app\\\\how", GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  ReadFile(h, &how, 1, &n, 0);
  CloseHandle(h);
#ifdef GUARDED
  if (how == 's') { how = start_guard_on(L"SERVICE.exe") == 0 && start_guard_switch(L"Service.exe", 1) && start_guard_on(L"Service.exe") == 1 ? 'g' : 'n'; }
  if (how == 'o') { start_guard_switch(L"Service.exe", 0); how = 'g'; }
#endif
  if (how == 'd') __asm__ volatile(".short 0x23A5, 0x235A, 0xF3AF, 0x8000" ::: "r0", "r3");
  if (how == 'n') *(volatile int *)(unsigned long)zero = 1;
  Sleep(how == 'e' ? 0xFFFFFFFFu : 150);
  start_guard_ok();
  if (how == 'l') *(volatile int *)(unsigned long)zero = 1;
  ihu_log(L"runs");
  Sleep(0xFFFFFFFFu);
  return 0;
}
"""


def check(what, ok, more=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok   " if ok else "FAIL ", what, "" if ok else "\n      " + str(more)), flush=True)


def build(folder):
    sys.path.insert(0, os.path.join(HERE, "ihu"))
    import toolchain
    src = os.path.join(folder, "service.c")
    open(src, "w").write(SERVICE % os.path.join(HERE, "ihu", "start_guard.h").replace("\\", "/"))
    sdk = os.path.join(HERE, "ihu", "openihu")
    out = []
    for name, more in (("bare", []), ("guarded", ["-DGUARDED", "-Wall", "-Wextra", "-Werror"])):
        tc = toolchain.Ihu(sdk, os.path.join(folder, name))
        tc.imports("coredll", [os.path.join(sdk, "spec", "coredll.spec"), os.path.join(HERE, "ihu", "coredll_store.spec")])
        subprocess.check_call(tc.cc + tc.cflags + more + ["-c", src, "-o", src + "." + name + ".o"])
        exe = tc.link("Service.exe", [src + "." + name + ".o"], ["coredll"])
        b, mark = open(exe, "rb").read(), struct.pack("<4H", 0x23A5, 0x235A, 0xF3AF, 0x8000)
        assert b.count(mark) == 1
        open(exe, "wb").write(b.replace(mark, struct.pack("<4H", 0xBF00, 0xBF00, 0xFBB0, 0xF0F1)))       # udiv r0, r0, r1; the linker does not let it through
        out.append(exe)
    return out


class Car:
    def __init__(self, ihu, folder, exe, how, code="utf-16"):
        self.ihu, self.root, self.code = ihu, tempfile.mkdtemp(dir=folder), code
        self.app = os.path.join(self.root, *APP.strip("\\").split("\\"))
        os.makedirs(self.app)
        shutil.copy(exe, os.path.join(self.app, "Service.exe"))
        self.manifest, self.starting = os.path.join(self.app, "ManifestFile.ini"), os.path.join(os.path.dirname(self.app), "data", "starting")
        self.update()
        self.now(how)

    def update(self):
        """a manifest as an update brings it"""
        self.text = ('[Common]\r\nPackageID = 0x00000099\r\nServiceProcessName1\t\t= "Other.exe"\r\nServicePriorityLevel1\t= 1\r\n'
                     'ServiceProcessName2\t\t= "Service.exe"\r\nServicePriorityLevel2\t= 1\r\nViewProcessName = "Service.exe"\r\n').encode(self.code)
        open(self.manifest, "wb").write(self.text)

    def now(self, how):
        open(os.path.join(self.app, "how"), "w").write(how)

    def named(self):
        """does the unit start it by itself?"""
        return re.search(r'^ServiceProcessName2\s*=\s*"Service.exe"', open(self.manifest, "rb").read().decode(self.code), re.M) is not None

    def on(self, seconds=20):
        """the unit is switched on: "down", "runs", "ended" or "not started". Most are over in a moment. A slow computer needs its time:
        cut short before its fault, a start looks like one that runs, and the next ones are counted wrongly"""
        if not self.named():
            return "not started"
        with contextlib.redirect_stdout(io.StringIO()):
            u = Unit(self.ihu, self.root, quiet=True)
            u.start(APP + "Service.exe", os.path.join(self.app, "Service.exe"), "")
            try:
                u.run(seconds, until=lambda: any("runs" in l for l in u.log))
            except Crash:
                return "down"
            finally:
                for h in u.files:                       # what a program leaves open is closed when it is gone
                    arm_unit.k32.CloseHandle(h)
        return "runs" if u.processes else "ended"

    def only_ours(self):
        """nothing else in the manifest has changed: two letters at most, and none of the other service"""
        b = open(self.manifest, "rb").read()
        other = 'ServiceProcessName1\t\t= "Other.exe"\r\nServicePriorityLevel1\t= 1\r\n'
        return len(b) == len(self.text) and sum(x != y for x, y in zip(b, self.text)) in (0, 1, 2) and other in b.decode(self.code)


def main():
    folder = tempfile.mkdtemp()
    try:
        bare, guarded = build(folder)
        for ihu in ("3.0", "3.2"):
            say = "IHU %s: " % ihu
            car = Car(ihu, folder, bare, "n")
            seen = [car.on() for _ in range(6)]
            check(say + "without the guard a service with a fault takes the unit down at every start", seen == ["down"] * 6, seen)
            for code in ("utf-16", "latin-1"):
                car = Car(ihu, folder, guarded, "n", code)
                seen = [car.on() for _ in range(6)]
                check(say + "with it, twice; then the unit stays on (%s manifest)" % code, seen == ["down", "down", "ended"] + ["not started"] * 3, seen)
                check(say + "the app is still there, and so is the other service", car.only_ours() and not os.path.exists(car.starting), open(car.manifest, "rb").read())
            car.update()
            car.now("g")
            seen = [car.on() for _ in range(5)]
            check(say + "an update of the app is tried anew, and one that runs stays on", seen == ["runs"] * 5 and car.named() and not os.path.exists(car.starting), seen)

            car = Car(ihu, folder, guarded, "d")
            seen = [car.on() for _ in range(5)]
            check(say + ("an instruction the processor lacks is such a fault" if ihu == "3.0" else "the same program runs here"),
                  seen == (["down", "down", "ended", "not started", "not started"] if ihu == "3.0" else ["runs"] * 5), seen)

            car = Car(ihu, folder, guarded, "e")          # the car is switched off before a minute has passed
            seen = [car.on(0.6)]
            car.now("g")
            seen += [car.on() for _ in range(3)]
            check(say + "switched off too early once, it goes on", seen == ["runs"] * 4 and car.named(), seen)

            car = Car(ihu, folder, guarded, "n")
            for _ in range(3):
                car.on()
            car.now("s")                                  # the same program plays the app's screen, which nothing starts but the user
            real, car.named = car.named, lambda: True
            seen = car.on()
            car.named = real
            check(say + "the user can switch it on again", seen == "runs" and open(car.manifest, "rb").read() == car.text, seen)
            car.now("o")
            seen = [car.on(), car.on()]
            check(say + "and off", seen == ["runs", "not started"] and car.only_ours(), seen)

            car = Car(ihu, folder, guarded, "g")          # nothing can be written where it counts
            open(os.path.join(os.path.dirname(car.app), "data"), "w").close()
            seen = [car.on(), car.on()]
            check(say + "where it cannot count, it does not run", seen == ["ended"] * 2, seen)

            car, wrong = None, []                         # the power goes at any write
            for cut in range(5):
                car, writes, real = Car(ihu, folder, guarded, "n"), [0], arm_unit.k32.WriteFile

                def write(*a):
                    writes[0] += 1
                    if writes[0] == cut + 1:
                        raise Crash("the power is gone")
                    return real(*a)
                arm_unit.k32.WriteFile = write
                try:
                    seen = [car.on() for _ in range(7)]
                finally:
                    arm_unit.k32.WriteFile = real
                if not car.only_ours() or seen[-3:] != ["not started"] * 3 or seen.count("down") > 3:
                    wrong.append((cut, seen))
            check(say + "without power at any write, the manifest stays whole, and it still ends", not wrong, wrong)

            car = Car(ihu, folder, guarded, "l")
            seen = [car.on(1) for _ in range(4)]
            check(say + "KNOWN: a fault after start_guard_ok is not counted", seen == ["down"] * 4, seen)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("%d of %d checks passed" % (sum(results), len(results)), flush=True)
    os._exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    main()
