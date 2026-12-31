"""Homebrew_rescue.vbf, for a unit that restarts again and again: its version letters and what is in it. And the USB stick: does
tools/usb-stick.py find what the car would stumble over."""
import contextlib
import glob
import importlib.util
import io

from harness import *

sys.path.insert(0, APP)
import build


def stick(certs):
    tool = os.path.join(APP, "tools", "usb-stick.py")
    spec = importlib.util.spec_from_file_location("usb_stick", tool)
    usb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(usb)
    place, made = os.path.join(WORK, "stick"), os.path.join(WORK, "made")
    os.makedirs(place)
    pkg = store_package(os.path.join(WORK, "store"), __file__, store_version(), b"x", certs)
    for kind in ([], ["--update"]):
        subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", pkg, made, "--sw-version", "ZX", "--app-version", "9"] + kind, **QUIET)
    whole, update = (os.path.join(made, n) for n in sorted(os.listdir(made)))
    rescue = os.path.join(WORK, "rescue", "Homebrew_rescue.vbf")

    def tell(*args, filesystem="fat32"):
        """what it says, and how it ends. The folder here is on this PC's disk, which is no FAT32, so it is told that it is"""
        was, said, code = (sys.argv, usb.file_system), io.StringIO(), 0
        sys.argv, usb.file_system = [tool, place] + list(args), lambda _: filesystem
        try:
            with contextlib.redirect_stdout(said):
                usb.main()
        except SystemExit as e:
            code = 1 if e.code else 0
            said.write(str(e.code))
        finally:
            sys.argv, usb.file_system = was
        return code, said.getvalue()
    there = lambda n: os.path.join(place, n)
    code, text = tell()
    check("stick: an empty one is not ready", code == 1 and "no .vbf file" in text and "NOT READY" in text, text)
    mac = b"\0\5\x16\7\0\2\0\0" + bytes(100)
    name = os.path.basename(whole)
    open(there("._" + name), "wb").write(mac)
    open(there("._mine"), "wb").write(b"not made by a Mac")
    open(there("holiday.jpg"), "wb").write(b"x")
    open(there("._holiday.jpg"), "wb").write(mac)
    code, text = tell(whole)
    check("stick: the file is copied, byte for byte, and what a Mac left behind is gone", code == 0 and "READY. Eject" in text and file_hash(there(name)) == file_hash(whole) and
          not os.path.exists(there("._" + name)), text)
    check("stick: nothing else is deleted", sorted(os.listdir(place)) == sorted(["._mine", "holiday.jpg", "._holiday.jpg", name]), os.listdir(place))
    check("stick: it says what the file is, and its letters", "for a car that does not have it" in text and "letters are ZX" in text, text)
    open(there("._" + name), "wb").write(mac)
    code, text = tell()
    check("stick: only looked at, the Mac's file is named and left there", code == 1 and "made by a Mac" in text and os.path.exists(there("._" + name)), text)
    os.remove(there("._" + name))
    repair = "--interrupted-install"
    other = there(os.path.basename(update))
    code, text = tell(update)
    check("stick: an update file needs an explicit purpose before copying", code == 1 and "--in-app" in text and
          repair in text and not os.path.exists(other) and file_hash(there(name)) == file_hash(whole), text)
    shutil.copy(update, place)
    code, text = tell()
    check("stick: two VBFs are one too many, and none is deleted", code == 1 and "2 .vbf files" in text and
          os.path.exists(there(name)) and os.path.exists(other), text)
    os.remove(there(name))
    code, text = tell()
    check("stick: a root update is not ready for a new install even without options", code == 1 and "update file" in text and
          "READY. Eject" not in text and file_hash(other) == file_hash(update), text)
    os.remove(other)
    for src in (whole, rescue):
        code, text = tell(repair, src)
        check("stick: interrupted install refuses " + os.path.basename(src), code == 1 and "_update.vbf" in text and
              not os.path.exists(there(os.path.basename(src))), text)
    code, text = tell(repair, update)
    check("stick: only an explicit interrupted install puts the update in the root", code == 0 and "Gracenote" in text and
          file_hash(other) == file_hash(update) and tell(repair)[0] == 0, text)
    os.remove(other)
    check("stick: and so is the rescue file", "only for a unit that keeps restarting" in tell(rescue)[1], tell()[1])
    os.remove(there("Homebrew_rescue.vbf"))
    # Both fixtures have the same letters, as in 1.7.0. Renaming one must not fool the first-install check.
    first = "--first-install"
    disguised = os.path.join(WORK, name)
    shutil.copy(update, disguised)
    open(there("._" + name), "wb").write(mac)
    code, text = tell(first, disguised)
    check("stick: a renamed update is refused before copying or cleaning the stick", code == 1 and "update file" in text and
          "Homebrew_v<version>.vbf" in text and not os.path.exists(there(name)) and os.path.exists(there("._" + name)), text)
    os.remove(there("._" + name))
    code, text = tell(disguised)
    check("stick: no implicit first install from a renamed update", code == 1 and "update file" in text and not os.path.exists(there(name)), text)
    shutil.copy(disguised, place)
    code, text = tell(first)
    check("stick: a first install also rules out an update already on the stick", code == 1 and "update file" in text and
          "READY. Eject" not in text and file_hash(there(name)) == file_hash(update), text)
    code, text = tell(first, whole)
    check("stick: a first install does not overwrite an existing VBF of the same name", code == 1 and
          file_hash(there(name)) == file_hash(update), text)
    check("stick: the default command protects an existing VBF too", tell(whole)[0] == 1 and
          file_hash(there(name)) == file_hash(update))
    os.remove(there(name))
    shutil.copy(update, there("old.VBF"))
    code, text = tell(first, whole)
    check("stick: a leftover VBF stops a first install before it writes anything", code == 1 and "old.VBF" in text and
          not os.path.exists(there(name)) and file_hash(there("old.VBF")) == file_hash(update), text)
    os.remove(there("old.VBF"))
    if os.path.exists(there(name)):
        os.remove(there(name))
    code, text = tell(first, rescue)
    check("stick: a rescue file is not a first install", code == 1 and "rescue file" in text and not os.path.exists(there(os.path.basename(rescue))), text)
    for label, pid in (("a different app", "0x000000CA"), ("a Homebrew file without its screen", "0x000000C1")):
        files = [("..\\Qt\\%s\\app\\%s" % (pid, n), b"test") for n in ("ManifestFile.ini", "SPAppstore.exe", "SPAppstoreService.exe")]
        open(disguised, "wb").write(usb.deploy.build([("HDD3\\deploytemp\\", files)], "31667039", "ZX"))
        code, text = tell(first, disguised)
        check("stick: " + label + " is not a first install", code == 1 and "For a first install" in text and not os.path.exists(there(name)), text)
    code, text = tell(first, whole)
    check("stick: the full file passes both first-install checks", code == 0 and "READY. Eject" in text and
          file_hash(there(name)) == file_hash(whole) and tell(first)[0] == 0, text)
    if os.path.exists(there(name)):
        os.remove(there(name))
    # Homebrew can read a subfolder; the car's Gracenote installer looks at the root.
    inside, folder = "--in-app", there("Homebrew")
    code, text = tell(inside)
    check("stick: checking for an in-app update creates nothing", code == 1 and "folder" in text and not os.path.exists(folder), text)
    for mode in (first, inside, repair):
        before = tree_hash(place)
        code, text = tell(mode, whole, filesystem="exfat")
        check("stick: %s stops before writing to exFAT" % mode, code == 1 and "needs FAT32" in text and
              not os.path.exists(folder) and tree_hash(place) == before, text)
    for leftover in ("old.VBF", "._old.vbf"):
        open(there(leftover), "wb").write(mac)
        code, text = tell(inside, update)
        check("stick: even %s in the root stops an in-app update before copying" % leftover, code == 1 and
              leftover in text and not os.path.exists(folder) and open(there(leftover), "rb").read() == mac, text)
        os.remove(there(leftover))
    for wrong_file in (rescue, disguised):
        code, text = tell(inside, wrong_file)
        check("stick: cannot use " + os.path.basename(wrong_file) + " as an in-app update",
              code == 1 and "cannot update" in text and not os.path.exists(folder), text)
    files = [("..\\Qt\\0x000000C1\\data\\update\\app\\" + n, b"test")
             for n in ("ManifestFile.ini", "SPAppstore.exe", "SPAppstoreService.exe", "qml\\main.qml")]
    open(disguised, "wb").write(usb.deploy.build([("HDD3\\deploytemp\\", files)], "31667039", "ZX"))
    check("stick: an update without the ready marker cannot be used", all(tell(*args)[0] == 1 for args in
          ((disguised,), (inside, disguised), (repair, disguised))) and not os.path.exists(folder) and not os.path.exists(there(name)))
    for src in (whole, update):
        dst = os.path.join(folder, os.path.basename(src))
        code, text = tell(inside, src)
        check("stick: in-app copy of " + os.path.basename(src), code == 0 and "Install from USB > Homebrew" in text and
              not any(n.lower().endswith(".vbf") for n in os.listdir(place)) and file_hash(dst) == file_hash(src), text)
        code, text = tell(inside, update if src == whole else whole)
        check("stick: one file in the folder, no overwrite", code == 1 and os.listdir(folder) == [os.path.basename(src)] and
              file_hash(dst) == file_hash(src), text)
        open(there("._left.vbf"), "wb").write(mac)
        code, text = tell(inside)
        check("stick: the read-only check finds a new root VBF too", code == 1 and "._left.vbf" in text and os.path.exists(there("._left.vbf")), text)
        os.remove(there("._left.vbf"))
        check("stick: only Homebrew should see the update", tell(inside)[0] == 0 and tell(first)[0] == 1 and tell()[0] == 1)
        companion = os.path.join(folder, "._" + os.path.basename(src))
        open(companion, "wb").write(mac)
        check("stick: Homebrew ignores a Mac file in its own folder and the tool leaves it alone",
              tell(inside)[0] == 0 and tell(inside, dst)[0] == 0 and os.path.exists(companion))
        os.remove(companion)
        os.remove(dst)
    os.rmdir(folder)
    data, wrong = open(whole, "rb").read(), []
    for what, b in (("empty", b""), ("half", data[:len(data) // 2]), ("a byte short", data[:-1]), ("one bit", data[:-100] + bytes([data[-100] ^ 1]) + data[-99:]), ("a web page", b"<html>Not Found {}")):
        path = os.path.join(WORK, "damaged.vbf")
        open(path, "wb").write(b)
        code, text = tell(path)
        if code != 1 or "Download it again" not in text or os.path.exists(there("damaged.vbf")):
            wrong.append((what, text))
        open(there("damaged.vbf"), "wb").write(b)
        code, text = tell()
        if code != 1 or "Download it again" not in text:
            wrong.append((what, "on the stick", text))
        os.remove(there("damaged.vbf"))
    check("stick: a damaged file is not copied, and found if it is there", not wrong, wrong)
    shutil.copy(whole, place)
    check("stick: one that is not FAT32 is named, one that is passes", "needs FAT32" in " ".join(usb.look(place, "exfat")[0]) and not usb.look(place, "msdos")[0] and not usb.look(place, "vfat")[0], usb.look(place, "exfat"))
    check("stick: how a disk is formatted is a word, or nothing", isinstance(usb.file_system(place), str), usb.file_system(place))
    check("stick: no stick there", subprocess.run([sys.executable, tool, place + "x"], capture_output=True).returncode == 1)


def run(certs):
    folder = os.path.join(WORK, "ci")                       # a copy: it writes the version into app.conf
    os.makedirs(os.path.join(folder, "tools"))
    script = shutil.copy(os.path.join(APP, "tools", "ci-version.py"), os.path.join(folder, "tools"))
    shutil.copy(os.path.join(APP, "app.conf"), folder)
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
    spec = importlib.util.spec_from_file_location("ci_version", script)
    ci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci)

    def printed(n):
        text = subprocess.check_output([sys.executable, script, str(n)], env=env, text=True)
        return dict(l.split("=") for l in text.split())
    n = max(ci.TWO, ci.BASE_BUILD)
    out = printed(n)
    check("rescue: a build gives letters for Homebrew and for its rescue file", len(out.get("rescue", "")) == 2, out)
    given = [ci.letters(b, r) for b in range(ci.TWO, 240) for r in (0, 1)]
    check("rescue: from build TWO on each takes two, that of the rescue file later than Homebrew's, and the next build's later still",
          given == sorted(set(given)) and [out["letters"], out["rescue"]] == given[2 * (n - ci.TWO):][:2], (out, given[:6]))
    check("rescue: none of them is reserved for another file", not set(given) & set(ci.RESERVED), sorted(set(given) & set(ci.RESERVED)))
    check("rescue: the update file has letters before Homebrew's own, so that the car still takes the full file after it", out["update"] < out["letters"] < out["rescue"], out)
    after = printed(n + 1)
    check("rescue: and later ones than Homebrew had in the build before, without using up any: those of that build's rescue file",
          out["letters"] < after["update"] == out["rescue"] < after["letters"], (out, after))
    check("rescue: the builds before keep what they had", [ci.letters(b) for b in (1, 6, 7, 28, 30, 31)] == ["BN", "BS", "BU", "DD", "DF", "DG"] and ci.letters(31, 1) == "BT")
    try:
        said = ci.letters(1000, 1)
    except SystemExit as e:
        said = str(e)
    check("rescue: when no letters are left it stops and says so", "used up" in said, said)

    build.OUT, real = WORK, build.package
    build.package = lambda: store_package(os.path.join(WORK, "store"), __file__, store_version(), b"x", certs)
    build.car(out["letters"], "update", out["update"])
    build.package = real
    made = glob.glob(os.path.join(WORK, "car", "*.vbf"))
    told = subprocess.check_output([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "info", made[0]], text=True)
    check("rescue: the update file is built with its letters, and its programs name Homebrew's", len(made) == 1 and made[0].endswith("_update.vbf")
          and re.search(r'sw_version\W+%s\b' % out["update"], told) is not None and build.BUILD == out["letters"], (made, told[:600], build.BUILD))
    with open(os.path.join(APP, ".github", "workflows", "build.yml"), encoding="utf-8") as f:
        check("rescue: the automatic build does so", 'python build.py car "$LETTERS" update "$UPDATE"' in f.read())
    build.rescue(out["rescue"])
    unit = os.path.join(WORK, "unit")
    told = subprocess.check_output([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "unpack", os.path.join(WORK, "rescue", "Homebrew_rescue.vbf"), unit], text=True)
    check("rescue: the file has the letters it was built with", re.search(r'^sw_version +"%s"$' % out["rescue"], told, re.M) is not None, told)
    check("rescue: it holds the manifest and nothing else", re.findall(r"^ +\d+  (.+)$", told, re.M) == ["..\\Qt\\0x000000C1\\app\\ManifestFile.ini"], told)
    text = open(os.path.join(unit, STORE_APP, "ManifestFile.ini"), "rb").read().decode("utf-16")
    check("rescue: which names no service", "0x000000C1" in text and "ServiceProcessName" not in text, text[:300])
    stick(certs)
