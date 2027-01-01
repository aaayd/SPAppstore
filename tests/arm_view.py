#!/usr/bin/env python3
"""The screen's program and the emulated unit itself (tests/arm_unit.py), on an IHU 3.0 and an IHU 3.2.

  python tests/arm_view.py [3.0] [3.2] [faults]    after python build.py package; about a minute. Needs: pip install unicorn==2.1.4

What the unit's HMI does to the program is played here: it is opened, moved, collapsed and opened again. The QML itself is
not run: for that there are tests/screen.py and the list in ihu/on-both-units.txt (tests/names.py).
The last checks plant faults into small programs, to see that the emulator does find them."""
import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import re
import threading
import time
import urllib.request

import arm_unit
from arm_unit import HERE, Crash, Unit, Wait

results, ports = [], [48900 + os.getpid() % 40 * 20]


def check(what, ok, more=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok   " if ok else "FAIL ", what, "" if ok else "\n      " + str(more)), flush=True)


def unit(ihu, folder, **more):
    root = tempfile.mkdtemp(dir=folder)
    for d in (os.path.join("HDD3", "Qt", "0x000000C1", "app"), "SD", "Windows"):
        os.makedirs(os.path.join(root, d))
    open(os.path.join(root, "Windows", arm_unit.DRIVERS[ihu]), "w").close()
    if ihu == "3.2":
        open(os.path.join(root, "board"), "w").write("5 0x00010000")           # what a 3.2 says of itself
    ports[0] += 1                                                          # those before it still have theirs
    return Unit(ihu, root, port=ports[0], quiet=True, **more)


def log_sticks(ihu, folder):
    """An ordinary USB stick must stay as it was, even when the screen does not come up."""
    was, Wait.fast = Wait.fast, 10
    u = unit(ihu, folder)
    try:
        music, old, other, stick = [u.file(d) for d in ("\\UH10", "\\UH2", "\\UHU", "\\UH1")]
        auto = "SPAppstore-auto-logs"
        os.makedirs(music)
        original = os.path.join(music, "SPAppstore-view.log")
        open(original, "w").write("keep")
        os.makedirs(os.path.join(old, "SPAppstore-logs", "0001"))
        open(os.path.join(old, auto), "w").close()              # a file is not a folder
        os.makedirs(os.path.join(other, auto))                  # not a stick
        view = u.open_store()
        u.run(20, until=lambda: any("listening on" in line for line in u.log))
        u.run(14)                                             # the first two minutes are over
        untouched = lambda: os.listdir(music) == ["SPAppstore-view.log"] and open(original).read() == "keep"
        check("IHU %s: opening Homebrew leaves the music stick alone" % ihu, untouched(), os.listdir(music))
        check("IHU %s: neither a previous save nor a file with the right name enables automatic copies" % ihu,
              set(os.listdir(old)) == {auto, "SPAppstore-logs"} and os.listdir(other) == [auto] and not os.listdir(os.path.join(other, auto)))
        target = os.path.join(stick, auto)
        os.makedirs(target)
        u.run(4)
        logs = lambda: all(os.path.isfile(os.path.join(target, name)) and os.path.getsize(os.path.join(target, name)) > 0
                           for name in ("SPAppstore-view.log", "SPAppstore-store.log"))
        check("IHU %s: a second stick gets both logs in its prepared folder only" % ihu, logs() and os.listdir(stick) == [auto] and untouched(), os.listdir(stick))
        idle = lambda: u.named["SPAppstoreStick"].owner is None
        u.run(2, until=idle)
        os.rename(target, target + "-off")
        u.run(2)
        check("IHU %s: Homebrew does not recreate the folder or write to the root" % ihu, os.listdir(stick) == [auto + "-off"] and untouched(), os.listdir(stick))
        os.rename(stick, stick + ".off")
        u.run(14)
        os.makedirs(target)
        u.run(4)
        check("IHU %s: automatic copies resume on a newly prepared stick with the music stick still in" % ihu, logs() and untouched(), os.listdir(target))

        # The service has paused copies. A failed lookup must not look like a missing mark or the last stick going away.
        u.run(2, until=idle)
        saved = u.file("\\HDD3\\Qt\\0x000000C1\\data\\stick-saved")
        open(saved, "w").write("1")
        os.remove(os.path.join(target, "SPAppstore-view.log"))
        for call in ("GetFileAttributesW", "FindFirstFileW", "FindNextFileW"):
            if call == "FindNextFileW":                      # even with no sticks, require a complete listing
                for d in (music, old, stick):
                    os.rename(d, d + "-removed")
            real, denied = arm_unit.CALLS[call], []
            def interrupt(p, t):
                if p is view and (call == "FindNextFileW" or p.wstr(p.arg(0)) in ("\\*", "\\UH*") or p.wstr(p.arg(0)).endswith("\\stick-saved")):
                    denied.append(True)
                    return arm_unit.fail(t, 5, 0 if call == "FindNextFileW" else arm_unit.INVALID)
                return real(p, t)
            arm_unit.CALLS[call] = interrupt
            try:
                u.run(3)
            finally:
                arm_unit.CALLS[call] = real
            check("IHU %s: a failed %s keeps automatic copies paused" % (ihu, call),
                  denied and os.path.isfile(saved) and not os.path.exists(os.path.join(target, "SPAppstore-view.log")), u.log[-3:])
        u.run(3, until=lambda: not os.path.exists(saved))
        check("IHU %s: a complete scan with no sticks ends the pause" % ihu, not os.path.exists(saved))
    finally:
        for p in list(u.processes):
            u.end(p)
        Wait.fast = was


def screen(ihu, folder):
    says = lambda u, t: any(t in line for line in u.log)
    u = unit(ihu, folder)
    v = u.open_store()
    main = v.threads[0]
    u.run(20, until=lambda: main.inside == "exec")
    order = [o.split()[0] for o in v.qt["order"]]
    check("IHU %s: it starts: Qt, the HMI, the screen, the event loop" % ihu, order == ["app", "hmi", "source", "exec"], (order, u.log[-5:]))
    check("IHU %s: main.qml is loaded and the window is shown" % ihu, v.qt["sources"][-1].endswith("\\qml\\main.qml") and "show" in v.qt["told"], (v.qt["sources"], v.qt["told"]))
    check("IHU %s: the place that the unit gave the app is passed on" % ihu, [v.qt["props"].get(k) for k in ("safeX", "safeY", "safeWidth", "safeHeight", "layoutState")] == [8, 320, 748, 576, 3], v.qt["props"])
    u.run(20, until=lambda: says(u, "listening on"))
    check("IHU %s: the service is started and listens" % ihu, says(u, "listening on") and len(u.processes) == 2, u.log[-5:])
    check("IHU %s: the unit is recognised" % ihu, says(u, "this unit: IHU %s" % ihu), [x for x in u.log if "this unit" in x])
    u.emit(v, "frameSwapped()")
    check("IHU %s: the first frame is noticed" % ihu, says(u, "first frame drawn"), u.log[-3:])

    check("IHU %s: Qt's network access is left alone while it is not off" % ihu, says(u, "Qt's network access: 1 1 1") and v.qt["access"] == -1 and not says(u, "switched its network access off"), [x for x in u.log if "[access]" in x])
    v.qt["access"] = 0
    u.run(5, until=lambda: v.qt["access"] == 1 and says(u, "network access off"))
    check("IHU %s: switched off by Qt, it is on again a moment later, and the log says so" % ihu, v.qt["access"] == 1 and says(u, "switched its network access off; switched on: 1"), (v.qt["access"], u.log[-3:]))

    def change(state, y=320, h=576):
        v.qt["told"] = []
        u.emit(v, "notifyWillSetWidgetState()")
        u.layout = (8, y, 748, h, 8, 499, state)
        u.emit(v, "notifyDidSetWidgetState()")
        return v.qt["told"]
    told = change(2, 0, 0)
    answers = [t.split()[0] for t in told if t.startswith("report")]
    check("IHU %s: collapsed: both changes are answered, the window goes, the tile has a name" % ihu,
          answers == ["reportWillSetWidgetStateCompleted", "reportDidSetWidgetStateCompleted"] and "hide" in told and v.qt["tile"][0] == "Homebrew" and v.qt["tile"][1].endswith("tile_icon.png"), (told, v.qt["tile"]))
    told = change(3)
    check("IHU %s: opened again: the window is back, the tile's name is gone" % ihu, "show" in told and v.qt["tile"] == ("", ""), (told, v.qt["tile"]))
    told = change(4, 0, 1024)
    check("IHU %s: full screen: the new place is passed on" % ihu, v.qt["props"]["safeHeight"] == 1024 and v.qt["props"]["layoutState"] == 4, v.qt["props"])
    v.qt["told"] = []
    u.emit(v, "fullScreenAsked()")
    u.emit(v, "notifyImageOperationOnTile(GestureOperation)")
    u.emit(v, "notifySwitchImageOperationOnTile(bool)")
    check("IHU %s: the button for full screen asks the unit for it" % ihu, any(t.startswith("requestFullScreenView") for t in v.qt["told"]), v.qt["told"])
    # the service's notifications, through both programs to the unit
    def post(path, method="POST"):
        got = []
        def go():
            try:
                got.append(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (ports[0], path), data=b"" if method == "POST" else None, method=method), timeout=20).read().decode())
            except OSError as e:
                got.append(str(e))
        threading.Thread(target=go, daemon=True).start()
        u.run(20, until=lambda: got)
        return got[0] if got else ""
    told = v.qt["notices"]
    post("/api/notify?what=all&on=1")
    u.run(10, until=lambda: told)
    n = told[-1] if told else {}
    check("IHU %s: a notification reaches the unit, with Homebrew's icon and the numbers that worked in a car" % ihu, len(told) == 1 and n["title"] == "Notifications are on" and n["text"].startswith("Homebrew tells you") and
          n["picture"].endswith("\\icon.png") and n["rest"] == "" and n["id"] == 1 and n["numbers"] == (8, 0, 0, 2, 0, 0, 0, 1, 15, 255), (told, u.log[-4:]))
    post("/api/notify/duration?step=3")
    u.run(10, until=lambda: len(told) > 1)
    check("IHU %s: the duration that is chosen goes to the unit with the next one, under a new number" % ihu, len(told) == 2 and told[1]["numbers"][3] == 3 and told[1]["id"] == 2, told)
    mark = u.file("\\HDD3\\Qt\\0x000000C1\\data\\notify-step")
    u.run(5, until=lambda: not os.path.exists(mark))
    check("IHU %s: the safety mark is gone a moment later" % ihu, not os.path.exists(mark))
    v.qt["told"] = []
    post("/api/notify?what=all&on=0")
    u.run(5, until=lambda: v.qt["told"])
    check("IHU %s: switched off, it is taken away again" % ihu, "requestDiscardNotification 2" in v.qt["told"], v.qt["told"])
    os.makedirs(u.file("\\UH1"))
    open(u.file("\\UH1\\homebrew_recovery"), "w").close()
    r = post("/api/notify?what=all&on=1")
    u.run(3)
    check("IHU %s: with the recovery stick in they cannot be switched on, and the unit is given nothing" % ihu, "recovery stick" in r and len(told) == 2, (r, told))
    os.remove(u.file("\\UH1\\homebrew_recovery"))
    check("IHU %s: no automatic logs on the recovery stick" % ihu, not os.listdir(u.file("\\UH1")), os.listdir(u.file("\\UH1")))
    os.rmdir(u.file("\\UH1"))

    # A manual save pauses automatic copies on both sticks, even if only one is removed.
    stick, saved = u.file("\\UH1"), u.file("\\HDD3\\Qt\\0x000000C1\\data\\stick-saved")
    second = u.file("\\UH2")
    def log(d):
        return os.path.join(d, "SPAppstore-auto-logs", "SPAppstore-view.log")
    for d in (stick, second):
        os.makedirs(os.path.dirname(log(d)))
    copied = lambda: os.path.isfile(log(stick))
    u.run(25, until=lambda: copied() and os.path.isfile(log(second)))
    check("IHU %s: both prepared sticks get automatic logs" % ihu, copied() and os.path.isfile(log(second)), u.log[-3:])
    u.run(5, until=lambda: u.named["SPAppstoreStick"].owner is None)
    u.named["SPAppstoreStick"].owner = type("copying", (), {"done": False})      # as if the screen was in the middle of a copy
    got = []
    ask = urllib.request.Request("http://127.0.0.1:%d/api/logs/save" % ports[0], data=b"", method="POST")
    threading.Thread(target=lambda: got.append(urllib.request.urlopen(ask, timeout=20).read().decode()), daemon=True).start()
    u.run(2)
    early = bool(got) or os.path.exists(os.path.join(stick, "SPAppstore-logs"))
    u.named["SPAppstoreStick"].owner = None
    u.run(10, until=lambda: got)
    check("IHU %s: saving waits for a copy that is going on, and then says that the stick can be taken out" % ihu, not early and got and "You can take it out now" in got[0] and os.path.exists(saved), (early, got))
    os.remove(log(stick))
    os.remove(log(second))
    u.run(12)
    check("IHU %s: after that neither stick gets automatic copies" % ihu, not copied() and not os.path.exists(log(second)), u.log[-3:])
    os.rename(second, u.file("\\removed"))
    u.run(12)
    check("IHU %s: removing just one stick does not resume copies" % ihu, os.path.isfile(saved) and not copied(), u.log[-3:])
    os.rename(stick, u.file("\\taken out"))
    u.run(12, until=lambda: not os.path.exists(saved))
    os.rename(u.file("\\taken out"), stick)
    u.run(25, until=copied)
    check("IHU %s: plugged in anew they are" % ihu, copied() and not os.path.exists(saved), u.log[-3:])
    u.run(5, until=lambda: u.named["SPAppstoreStick"].owner is None)          # it still has the file open, and Windows then does not delete it
    os.mkdir(saved + ".tmp")
    r = json.loads(post("/api/logs/save"))
    os.rmdir(saved + ".tmp")
    check("IHU %s: no permission to unplug if automatic copies cannot be paused" % ihu,
          not r["ok"] and "Leave USB in until shutdown" in r["error"] and "take it out now" not in r["error"] and not os.path.exists(saved), r)
    os.remove(log(stick))
    u.run(15, until=copied)
    check("IHU %s: the warning matters: automatic copies can still run" % ihu, copied(), u.log[-3:])
    u.run(5, until=lambda: u.named["SPAppstoreStick"].owner is None)

    # The logs made it to the stick, but the unit could not flush the pause marker (#94).
    folders = os.path.join(stick, "SPAppstore-logs")
    before_save = set(os.listdir(folders))                  # the first save could have gone to the other stick
    calls = arm_unit.CALLS
    create, flush = calls["CreateFileW"], calls["FlushFileBuffers"]
    pending, failed = set(), []
    def opened(p, t):
        marker = p.wstr(p.arg(0)).endswith("\\data\\stick-saved.tmp")
        handle = create(p, t)
        if marker and handle != arm_unit.INVALID:
            pending.add((p, handle))
        return handle
    def flush_marker(p, t):
        key = (p, p.arg(0))
        if key in pending:
            pending.remove(key)
            failed.append(key)
            return arm_unit.fail(t, 112)                       # ERROR_DISK_FULL
        return flush(p, t)
    calls["CreateFileW"], calls["FlushFileBuffers"] = opened, flush_marker
    try:
        r = json.loads(post("/api/logs/save"))
    finally:
        calls["CreateFileW"], calls["FlushFileBuffers"] = create, flush
    added = set(os.listdir(folders)) - before_save
    check("IHU %s: a failed flush of the pause marker leaves the save intact and warns against unplugging" % ihu,
          len(failed) == 1 and not r["ok"] and "Leave USB in until shutdown" in r["error"] and "take it out" not in r["error"]
          and not os.path.exists(saved) and not os.path.exists(saved + ".tmp")
          and len(added) == 1 and all(os.path.isfile(os.path.join(folders, d, name))
                                      for d in added for name in ("view.log", "store.log")), (r, added))
    u.run(5, until=lambda: u.named["SPAppstoreStick"].owner is None)
    shutil.rmtree(stick)
    for i in range(40):
        change(2 + i % 3)
    u.run(1)
    for p in u.processes:
        p.check_all()
        m = u.measure(p)
        check("IHU %s: %s uses little of its stack (%d of %d kB) and memory (%d kB)" % (ihu, p.name, max(m["stacks"].values()) >> 10, m["stack"] >> 10, m["memory"] >> 10),
              max(m["stacks"].values()) < m["stack"] // 4 and m["memory"] < 12 << 20, m)

    # a new version hands itself over to the unit, which ends it: a notification that is given then would leave the safety mark behind
    u = unit(ihu, folder)
    staged = u.file("\\HDD3\\Qt\\0x000000C1\\data\\update\\app")
    os.makedirs(staged)
    shutil.copy(os.path.join(HERE, "build", "pkg", "ManifestFile.ini"), staged)
    open(os.path.join(staged, "new.txt"), "w").write("a file that the unit has not put into place")
    open(os.path.join(os.path.dirname(staged), "ready"), "w").close()
    v = u.open_store()
    told, mark = v.qt["notices"], u.file("\\HDD3\\Qt\\0x000000C1\\data\\notify-step")
    phase = lambda: '"phase":"handing over"' in post("/api/state", "GET")
    u.run(20, until=lambda: told and not os.path.exists(mark))
    end = time.monotonic() + 20
    seen = phase()
    while time.monotonic() < end and not seen:
        u.run(0.2)
        seen = phase()
    n = len(told)
    post("/api/notify?what=all&on=1")
    u.run(1.5)
    check("IHU %s: while Homebrew is handed over the unit is given no notification, and there is no safety mark" % ihu, seen and len(told) == n == 1 and not os.path.exists(mark) and not says(u, "arbiter: NotifyInstall"), (seen, told, u.log[-6:]))
    u.run(20, until=lambda: len(told) > n)
    check("IHU %s: the unit did not take it, and the notification comes after all" % ihu, len(told) == n + 1 and told[-1]["title"] == "Notifications are on" and says(u, "arbiter: NotifyInstall"), (told, u.log[-6:]))

    # what can be missing
    u = unit(ihu, folder, no_qml=True)
    v = u.open_store()
    main = v.threads[0]
    u.run(20, until=lambda: main.inside == "exec")
    check("IHU %s: a main.qml that Qt refuses: the plain screen instead" % ihu, main.inside == "exec" and v.qt["sources"][-1].endswith("Rescue.qml"), v.qt["sources"])
    u.run(1)
    real, gone = arm_unit.real_path, []
    arm_unit.real_path = lambda p, a: "nowhere" if p.wstr(a).endswith(tuple(gone)) else real(p, a)
    try:
        for gone[:], no_qml, what in ((["\\qml\\main.qml"], False, "its main.qml"), (["\\qml\\Rescue.qml"], True, "other files of the screen, and the plain one")):
            u = unit(ihu, folder, no_qml=no_qml)
            v = u.open_store()
            main = v.threads[0]
            u.run(20, until=lambda: main.inside == "exec" and says(u, "listening on"))
            page = u.file("\\HDD3\\Qt\\0x000000C1\\data\\unfinished.qml")
            text = open(page).read() if os.path.isfile(page) else ""
            check("IHU %s: without %s it says how to finish the installation, and the service runs" % (ihu, what), main.inside == "exec" and "show" in v.qt["told"] and
                  v.qt["sources"][-1].endswith("\\data\\unfinished.qml") and "_update.vbf" in text and "$" not in text and text.endswith("}\n") and says(u, "listening on"), (v.qt["sources"], u.log[-4:]))
            u.run(1)
            counted = [l for l in map(str, u.log) if "files of the screen are there" in l]
            said = re.search(r"(\d+) of (\d+) files", counted[-1]) if counted else None
            check("IHU %s: and how many of them are there" % ihu, said and int(said.group(1)) == int(said.group(2)) - 1 and {"there", "total"} <= set(v.qt["props"]), (counted, sorted(v.qt["props"])))
            before = len(v.qt["sources"])
            u.run(5)
            check("IHU %s: it stays as long as one is missing" % ihu, len(v.qt["sources"]) == before, v.qt["sources"])
            was, gone[:] = list(gone), []                                  # the unit writes it now
            u.run(9, until=lambda: says(u, "are there now"))
            u.run(1)
            opened = v.qt["sources"][-1].endswith("\\main.qml")
            check("IHU %s: when the last is there %s" % (ihu, "it waits for a new start, as Qt knows that main.qml failed" if no_qml else "Homebrew opens by itself, and is told its place"),
                  says(u, "are there now") and opened != no_qml and (no_qml or "safeWidth" in v.qt["props"]), (v.qt["sources"], u.log[-4:]))
    finally:
        arm_unit.real_path = real
    # the colour of the car's mood light
    def mood(said, opens=1, lacks=None):
        u = unit(ihu, folder)
        if said is not None:
            open(u.file("\\mood"), "w").write(said)
        for name in (lacks,) if lacks else ():
            assert name in u.dlls | u.known, name
            u.dlls.discard(name)
            u.known.discard(name)
        for _ in range(opens):
            v, ended = u.open_store(), False
            main = v.threads[0]
            try:
                u.run(20, until=lambda: main.inside == "exec")
            except Crash:
                ended = True
                u.processes.clear()
        data = u.file("\\HDD3\\Qt\\0x000000C1\\data")
        marks = [os.path.getsize(os.path.join(data, f)) for f in os.listdir(data) if f.startswith("mood-")]
        return v.qt.get("version"), not ended and main.inside == "exec" and v.qt["sources"][-1].endswith("\\main.qml"), marks, [str(x) for x in u.log if "mood light" in str(x)]
    got = [mood("1 %d" % n) for n in range(2, 9)]
    check("IHU %s: the screen is told the colour of the mood light before it is loaded" % ihu, [g[0] and g[0][0] for g in got] == ["mood %d" % n for n in range(2, 9)] and all("source" not in g[0][1] and g[1] and not g[2] for g in got), got)
    got = [mood(x) for x in (None, "0 8", "1 0", "1 1", "1 9", "1 4294967295", "2 5", "1 8 gone", "1 8 closed", "1 8 other", "1 8 unlike", "1 8 early", "1 8 unread")]
    got += [mood("1 5", lacks=x) for x in ("toolhelp.dll", "OpenProcess", "ReadProcessMemory", "Process32Next")]
    check("IHU %s: by temperature, numbers that nobody knows, a settings program that is another one, not there or not to be read: the usual colours" % ihu, all(g[0] is None and g[1] and not g[2] and g[3] for g in got), got)
    got = mood("1 8 hang")
    check("IHU %s: no answer: the screen comes all the same, in its usual colours" % ihu, got[0] is None and got[1] and got[2] == [1] and "no answer" in got[3][-1], got)
    got = mood("1 8 hang", opens=3)
    check("IHU %s: after two of those it is not asked any more" % ihu, got[0] is None and got[1] and got[2] == [2] and any("left out" in x for x in got[3]), got)
    got = mood("1 8 crash", opens=2), mood("1 8 crash", opens=3)
    check("IHU %s: a unit that ends the program there does it twice, then the screen comes" % ihu, not got[0][1] and got[1][1] and got[1][2] == [2], got)
    for missing in ("iviextension.dll", "qtvictoriaif.dll", "qt5network.dll", "?networkAccessManager@QQmlEngine@@QBAPAVQNetworkAccessManager@@XZ"):
        u = unit(ihu, folder)
        had = missing in u.dlls | u.known
        u.dlls.discard(missing)
        u.known.discard(missing)
        v = u.open_store()
        main = v.threads[0]
        u.run(20, until=lambda: main.inside == "exec")
        u.run(1)
        u.run(5, until=lambda: main.inside == "exec")                       # it can be in the middle of a timer just now
        check("IHU %s: without %s it still opens" % (ihu, missing), had and main.inside == "exec" and "show" in v.qt["told"], (had, v.qt["told"], u.log[-4:]))
    u = unit(ihu, folder)
    open(u.file("\\HDD3\\homebrew"), "w").close()                          # in the way of the folder for the logs
    os.makedirs(u.file("\\HDD3\\Qt\\0x000000C1\\data\\view.log"))
    v = u.open_store()
    main = v.threads[0]
    u.run(20, until=lambda: main.inside == "exec" and says(u, "listening on"))
    check("IHU %s: where no log can be written it still opens" % ihu, main.inside == "exec" and says(u, "listening on"), u.log[-4:])



def small_program(folder, name, body):
    """a program for the unit, made like the real ones"""
    sys.path.insert(0, os.path.join(HERE, "ihu"))
    import toolchain
    src = os.path.join(folder, name + ".c")
    open(src, "w").write(body)
    sdk = os.path.join(HERE, "ihu", "openihu")
    tc = toolchain.Ihu(sdk, os.path.join(folder, "out"))
    tc.imports("coredll", [os.path.join(sdk, "spec", "coredll.spec"), os.path.join(HERE, "ihu", "coredll_store.spec")])
    subprocess.check_call(tc.cc + tc.cflags + ["-w", "-c", src, "-o", src + ".o"])
    return tc.link(name + ".exe", [src + ".o"], ["coredll"])


def ends_at_once(exe):
    """the same program, but it is over with its first instruction. Made without the compiler, which not every check on GitHub has"""
    b = bytearray(exe)
    pe = struct.unpack_from("<I", b, 60)[0]
    entry = struct.unpack_from("<I", b, pe + 24 + 16)[0]
    for i in range(struct.unpack_from("<H", b, pe + 6)[0]):
        size, va, _, off = struct.unpack_from("<4I", b, pe + 24 + struct.unpack_from("<H", b, pe + 20)[0] + 40 * i + 8)
        if va <= entry < va + size:
            at = off + (entry & ~1) - va
            b[at:at + 8] = struct.pack("<2H", 0x2001, 0x4770) + b[at + 4:at + 8] if entry & 1 else struct.pack("<2I", 0xE3A00001, 0xE12FFF1E)      # return 1
            return bytes(b)
    raise ValueError("no entry point")


def way_back(ihu, folder):
    """a new version of Homebrew whose service does not run: the version before comes back"""
    says = lambda u, t: any(t in line for line in u.log)
    read = lambda p: open(p, "rb").read() if os.path.isfile(p) else b""
    pkg = os.path.join(HERE, "build", "pkg")
    mine, service = read(os.path.join(pkg, "ManifestFile.ini")), read(os.path.join(pkg, "SPAppstoreService.exe"))
    ends = ends_at_once(service)
    now = int(mine.decode("utf-16").split("ApplicationVersion")[1].split("=")[1].split()[0])
    later = mine.decode("utf-16").replace("= %d\n" % now, "= %d\n" % (now + 1000)).rstrip("\n").encode("utf-16")      # one character shorter, too

    def newer(u, program):
        """as Homebrew_v<version>_update.vbf leaves it"""
        app = u.file("\\HDD3\\Qt\\0x000000C1\\app")
        shutil.copytree(pkg, app, dirs_exist_ok=True)
        stage = u.file("\\HDD3\\Qt\\0x000000C1\\data\\update")
        shutil.copytree(pkg, os.path.join(stage, "app"))
        for name, data in (("ManifestFile.ini", later), ("SPAppstoreService.exe", program), ("qml/main.qml", b"// the new screen")):
            open(os.path.join(stage, "app", *name.split("/")), "wb").write(data)
        open(os.path.join(stage, "ready"), "w").write("9.9")
        return app

    def opened(u, seconds, until):
        for p in list(u.processes):
            u.end(p)
        v = u.open_store()
        u.run(seconds, until=until)
        return v
    was, Wait.fast = Wait.fast, 10
    try:
        u = unit(ihu, folder)
        app = newer(u, ends)
        data, kept = os.path.join(os.path.dirname(app), "data"), u.file("\\HDD3\\homebrew\\Store\\previous")
        program, manifest, screen_ = (os.path.join(app, *n.split("/")) for n in ("SPAppstoreService.exe", "ManifestFile.ini", "qml/main.qml"))
        away = []                                       # every time that the unit would find no manifest
        def watch(name):
            real = getattr(arm_unit.k32, name)
            def f(*a):
                r = real(*a)
                if os.path.isfile(os.path.join(u.root, "HDD3", "Qt", "0x000000C1", "app", "cacert.pem")) and not os.path.isfile(manifest):
                    away.append((name, a[0]))
                return r
            setattr(arm_unit.k32, name, f)
            return lambda: setattr(arm_unit.k32, name, real)
        back = [watch(n) for n in ("DeleteFileW", "MoveFileW")]
        try:
            opened(u, 60, lambda: read(program) == ends and len(u.processes) == 1)
        finally:
            for f in back:
                f()
        check("IHU %s: an update that came by the unit's own download goes in" % ihu, read(program) == ends and read(screen_) == b"// the new screen", u.log[-6:])
        check("IHU %s: the manifest is never away meanwhile, not even for a moment" % ihu, read(manifest).startswith(later) and away == [], away)
        there = os.path.isfile(os.path.join(kept, "0x000000C1.json")) and json.load(open(os.path.join(kept, "0x000000C1.json")))["versionCode"]
        check("IHU %s: the version before is kept first, with its service" % ihu, there == now and read(os.path.join(kept, "SPAppstoreService.exe")) == service, there)
        for i in (1, 2):
            opened(u, 6, lambda: False)
        check("IHU %s: its service does not run. Opened twice, nothing happens yet" % ihu, not says(u, "going back") and read(program) == ends, u.log[-6:])
        opened(u, 60, lambda: read(program) == service and says(u, "listening on") and not os.path.exists(os.path.join(data, "trial")))
        check("IHU %s: the third time the version before comes back, and runs" % ihu, says(u, "does not run: going back to the version before: 1") and read(program) == service and
              read(screen_) == read(os.path.join(pkg, "qml", "main.qml")) and read(manifest).startswith(mine.rstrip(b"\n\0")), u.log[-12:])
        u.run(20, until=lambda: not os.path.exists(os.path.join(data, "update")))
        check("IHU %s: nothing of it is left to do" % ihu, not os.path.exists(os.path.join(data, "trial")) and not os.path.exists(os.path.join(data, "update")), os.listdir(data))

        u = unit(ihu, folder)                           # a new version that runs, but whose screen has not come up yet
        app = newer(u, service)
        opened(u, 60, lambda: says(u, "listening on"))
        for n in ("trial", "trial-opens"):
            open(os.path.join(os.path.dirname(app), "data", n), "w").write("11" if "-" in n else "%d" % now)
        at = len(u.log)
        opened(u, 60, lambda: any("going back" in x for x in u.log[at:]))      # on a busy PC it takes longer
        check("IHU %s: where the service runs it goes back by itself, and the kept one is not started" % ihu,
              any("never came up: going back" in x for x in u.log[at:]) and not says(u, "the service does not run"), u.log[at:][-6:])

        u = unit(ihu, folder)                           # the power went after the old service was deleted, before the new one had its name
        app = newer(u, service)
        program = os.path.join(app, "SPAppstoreService.exe")
        open(program, "w").close()
        real = arm_unit.CALLS["CreateProcessW"]
        arm_unit.CALLS["CreateProcessW"] = lambda p, t: arm_unit.fail(t, 193) if p.wstr(p.arg(0)).lower().endswith("\\app\\spappstoreservice.exe") and os.path.getsize(p.unit.file(p.wstr(p.arg(0)))) == 0 else real(p, t)
        try:
            opened(u, 60, lambda: says(u, "listening on"))
        finally:
            arm_unit.CALLS["CreateProcessW"] = real
        check("IHU %s: a service that cannot be started while an update waits: the staged one puts itself into place" % ihu, read(program) == service and says(u, "listening on"), u.log[-6:])
    finally:
        Wait.fast = was


FAULTS = (                                       # what is done, what the report has to say
    ("a write past the end of its memory", "past the end of", "p = LocalAlloc(0x40, 10); p[10 + zero] = 1; LocalFree(p);"),
    ("a write into memory given back", "after it was given back", "p = LocalAlloc(0x40, 10); LocalFree(p); p[3 + zero] = 1;"),
    ("memory given back twice", "a second time", "p = LocalAlloc(0x40, 10); LocalFree(p); LocalFree(p);"),
    ("a read through 0", "UNMAPPED", "return *(volatile int *)(unsigned long)zero;"),
    ("a stack that is used up", "UNMAPPED", "return deep(1 << 20);"),
    ("a handle closed twice", "not open", "h = CreateMutexW(0, 0, 0); CloseHandle(h); CloseHandle(h);"),
    ("a division instruction, which only the IHU 3.0 lacks", "INSN", '__asm__ volatile(".short 0x23A5, 0x235A, 0xF3AF, 0x8000" ::: "r3");'),
    ("nothing wrong", "", "p = LocalAlloc(0x40, 10); p[9] = 1; LocalFree(p); Sleep(20);"))


def faults(folder):
    """a program made like the real ones, which does what its command line says"""
    exe = small_program(folder, "faults", """#include <ihu/ihu.h>
volatile int zero;
__attribute__((noinline)) int deep(int n) { volatile char a[512]; a[n & 511] = 1; return n ? deep(n - 1) + a[1] : 0; }
int ihu_main(void)
{
  volatile char *q; char *p; HANDLE h; (void)q; (void)p; (void)h;
  switch (ihu_cmdline[0] - '0') {
""" + "".join("  case %d: { %s } break;\n" % (i, code) for i, (_, _, code) in enumerate(FAULTS)) + "  }\n  return 0;\n}\n")
    b = open(exe, "rb").read()                                              # the toolchain would refuse the instruction, so it comes in afterwards
    mark = struct.pack("<4H", 0x23A5, 0x235A, 0xF3AF, 0x8000)
    assert b.count(mark) == 1
    open(exe, "wb").write(b.replace(mark, struct.pack("<4H", 0x23A5, 0x235A, 0xFBB3, 0xF3F3)))       # udiv r3, r3, r3
    for ihu in ("3.0", "3.2"):
        for i, (what, word, _) in enumerate(FAULTS):
            u = unit(ihu, folder)
            u.start("\\faults.exe", exe, str(i))
            said = ""
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    u.run(10)
                said = "it is still running" if u.processes else ""
            except Crash as e:
                said = str(e)
            fine = not word or "only the IHU 3.0" in what and ihu == "3.2"
            check("the emulated IHU %s %s %s" % (ihu, "lets pass" if fine else "stops at", what), said == "" if fine else word in said, said or "nothing was noticed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(**({"ignore_cleanup_errors": True} if sys.version_info >= (3, 10) else {})) as tmp:
        for ihu in sys.argv[1:] or ("3.0", "3.2", "faults"):
            if ihu == "faults":
                faults(tmp)
                continue
            try:
                log_sticks(ihu, tmp)
                screen(ihu, tmp)
                way_back(ihu, tmp)
            except Crash as e:
                check("IHU %s: no crash" % ihu, False, e)
    print("%d of %d checks passed" % (sum(results), len(results)))
    sys.stdout.flush()
    os._exit(0 if all(results) else 1)
