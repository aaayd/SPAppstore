#!/usr/bin/env python3
"""SPAppstore - is a USB stick ready for the car?

  python tools/usb-stick.py <stick> <file.vbf>   copies the file to the stick, reads it back, and looks at the stick
  python tools/usb-stick.py <stick>              only looks at it

<stick> is where the computer shows it: E:\\ on Windows, /Volumes/NAME on a Mac. It says in plain words what the car would
stumble over, and what kind of file it is. From the stick it deletes only the hidden "._" files that a Mac makes and that the
car takes for a broken VBF, and only when it copies. Needs Python and nothing else.

It cannot know which version letters the car has had: the car refuses the ones it was given last."""
import importlib.util
import os
import re
import subprocess
import sys

spec = importlib.util.spec_from_file_location("deploy_vbf", os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy-vbf.py"))
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


def kind(path):
    """what a VBF is: (version letters, words for people); ValueError: the car would refuse it"""
    with open(path, "rb") as f:
        data = f.read()
    try:
        head, _, modules, _ = deploy.check(data)
        letters = re.search(r'sw_version\s*=\s*"([^"]*)"', head).group(1)
    except Exception:                                       # cut off anywhere, or something else altogether
        raise ValueError("%s is not complete, or not a VBF. Download it again." % os.path.basename(path)) from None
    names = [(m["P"] + f[0]).lower() for m in modules for f in m["files"]]
    if not any("\\0x000000c1\\" in n for n in names):
        return letters, "not Homebrew, but another app"
    if any("\\data\\update\\" in n for n in names):
        return letters, "the update file. It is only for a car that has Homebrew already, and does nothing in one that has not"
    if len(names) == 1:
        return letters, "the rescue file. It is only for a unit that keeps restarting, and does not install Homebrew"
    return letters, "the full Homebrew, for a car that does not have it"


def file_system(stick):
    """how the stick is formatted, in small letters, or "" if that cannot be told"""
    stick = os.path.realpath(stick)
    try:
        if os.name == "nt":
            import ctypes
            name = ctypes.create_unicode_buffer(64)
            ok = ctypes.windll.kernel32.GetVolumeInformationW(os.path.splitdrive(stick)[0] + "\\", None, 0, None, None, None, name, 64)
            return name.value.lower() if ok else ""
        for line in subprocess.run(["mount"], capture_output=True, text=True).stdout.splitlines():
            m = re.match(r".+? on (.+?) (?:type (\S+) )?\((\w+)", line)         # Linux says "type vfat", a Mac "(msdos, ..."
            if m and os.path.realpath(m.group(1)) == stick:
                return (m.group(2) or m.group(3)).lower()
    except OSError:
        pass
    return ""


def look(stick, format_=""):
    """-> (what the car would stumble over, what is good to know)"""
    bad, good = [], []
    if format_ and format_ not in ("fat32", "msdos", "vfat"):
        bad.append("The stick is formatted as %s. The car needs FAT32: format it again, which deletes what is on it." % format_)
    names = sorted(os.listdir(stick))
    vbfs = [n for n in names if n.lower().endswith(".vbf") and not n.startswith("._")]
    for n in names:
        if n.startswith("._") and n.lower().endswith(".vbf"):
            bad.append("There is a hidden file %s, made by a Mac. The car takes it for a broken VBF: delete it." % n)
    if not vbfs:
        bad.append("There is no .vbf file at the top of the stick. The car does not look into folders.")
    if len(vbfs) > 1:
        bad.append("There are %d .vbf files at the top of the stick: %s. Leave only the one to be installed." % (len(vbfs), ", ".join(vbfs)))
    for n in vbfs:
        try:
            letters, what = kind(os.path.join(stick, n))
            good.append("%s is %s. Its version letters are %s." % (n, what, letters))
        except ValueError as e:
            bad.append(str(e))
    if any("homebrew_recovery" in n.lower() for n in names):
        good.append("There is a file named homebrew_recovery: while the stick is in, Homebrew starts nothing by itself.")
    return bad, good


def put(stick, vbf):
    """the file onto the stick, whole, and without what a Mac adds"""
    kind(vbf)                                               # a damaged one is not copied at all
    with open(vbf, "rb") as f:
        data = f.read()
    to = os.path.join(stick, os.path.basename(vbf))
    if not (os.path.exists(to) and os.path.samefile(vbf, to)):
        with open(to, "wb") as f:                           # only what is in it: no copy of its attributes, which is what "._" files hold
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    with open(to, "rb") as f:
        if f.read() != data:
            raise ValueError("What is on the stick is not what was copied. Is it full or worn out? Try another one.")
    for n in os.listdir(stick):
        path = os.path.join(stick, n)
        if n.startswith("._") and os.path.isfile(path):
            with open(path, "rb") as f:
                mac = f.read(4) == b"\0\5\x16\7"             # AppleDouble
            if mac:
                os.remove(path)


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    stick = sys.argv[1]
    if not os.path.isdir(stick):
        sys.exit("NOT READY: there is no stick at %s" % stick)
    try:
        if len(sys.argv) == 3:
            put(stick, sys.argv[2])
        bad, good = look(stick, file_system(stick))
    except (OSError, ValueError) as e:
        sys.exit("NOT READY: %s" % e)
    print("\n".join(good + bad))
    if bad:
        sys.exit("NOT READY")
    print("READY. Eject the stick before you pull it out.")


if __name__ == "__main__":
    main()
