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

    def tell(*args):
        """what it says, and how it ends. The folder here is on this PC's disk, which is no FAT32, so it is told that it is"""
        was, said, code = (sys.argv, usb.file_system), io.StringIO(), 0
        sys.argv, usb.file_system = [tool, place] + list(args), lambda _: "fat32"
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
    code, text = tell(whole)
    check("stick: the file is copied, byte for byte, and what a Mac left behind is gone", code == 0 and "READY. Eject" in text and file_hash(there(name)) == file_hash(whole) and
          not os.path.exists(there("._" + name)), text)
    check("stick: nothing else is deleted", sorted(os.listdir(place)) == sorted(["._mine", "holiday.jpg", name]), os.listdir(place))
    check("stick: it says what the file is, and its letters", "for a car that does not have it" in text and "letters are ZX" in text, text)
    open(there("._" + name), "wb").write(mac)
    code, text = tell()
    check("stick: only looked at, the Mac's file is named and left there", code == 1 and "made by a Mac" in text and os.path.exists(there("._" + name)), text)
    os.remove(there("._" + name))
    code, text = tell(update)
    check("stick: two VBFs are one too many, and none is deleted", code == 1 and "2 .vbf files" in text and os.path.exists(there(name)), text)
    os.remove(there(name))
    check("stick: the update file is told from the full one", "only for a car that has Homebrew already" in tell()[1], tell()[1])
    os.remove(there(os.path.basename(update)))
    check("stick: and so is the rescue file", "only for a unit that keeps restarting" in tell(rescue)[1], tell()[1])
    os.remove(there("Homebrew_rescue.vbf"))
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
