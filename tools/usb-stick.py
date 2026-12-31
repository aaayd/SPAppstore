#!/usr/bin/env python3
"""SPAppstore - is a USB stick ready for the car?

  python tools/usb-stick.py --first-install <stick> [file.vbf]         full Homebrew, in the root
  python tools/usb-stick.py --in-app <stick> [file.vbf]                update inside Homebrew, in a folder
  python tools/usb-stick.py --interrupted-install <stick> [file.vbf]   update file in the root, only if installation was cut short
  python tools/usb-stick.py <stick> [file.vbf]                         other software downloads, in the root

With a file, copies it and reads it back. Without one, only checks the stick.

<stick> is where the computer shows it: E:\\ on Windows, /Volumes/NAME on a Mac. It says in plain words what the car would
stumble over, and what kind of file it is. From the stick it deletes only the hidden "._*.vbf" files that a Mac makes and that the
car takes for a broken VBF, and only when it copies into the root. Needs Python and nothing else.

It cannot know which version letters the car has had: the car refuses the ones it was given last."""
import argparse
import importlib.util
import os
import re
import subprocess
import sys

spec = importlib.util.spec_from_file_location("deploy_vbf", os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy-vbf.py"))
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


def kind(path, mode=None, data=None):
    """what a VBF is: (version letters, words for people); ValueError if unsuitable"""
    if data is None:
        with open(path, "rb") as f:
            data = f.read()
    try:
        head, _, modules, _ = deploy.check(data)
        letters = re.search(r'sw_version\s*=\s*"([^"]*)"', head).group(1)
        names = {(m["P"] + name).lower(): size for m in modules for name, _, size in m["files"]}
    except Exception:                                       # cut off anywhere, or something else altogether
        raise ValueError("%s is not complete, or not a VBF. Download it again." % os.path.basename(path)) from None
    base = "hdd3\\deploytemp\\..\\qt\\0x000000c1\\"
    staged = base + "data\\update\\"
    required = ("manifestfile.ini", "spappstore.exe", "spappstoreservice.exe", "qml\\main.qml")
    name = os.path.basename(path)
    if not any("\\0x000000c1\\" in n for n in names):
        what = "not Homebrew, but another app"
        if not mode:
            return letters, what
    elif any("\\data\\update\\" in n for n in names):
        if names.get(staged + "ready") and all(names.get(staged + "app\\" + f) for f in required):
            if mode in ("in-app", "interrupted-install"):
                return letters, "a Homebrew update"
            raise ValueError("%s is the update file. The car can record its version letters without installing Homebrew. "
                             "For a first install use Homebrew_v<version>.vbf. If Homebrew opens, use --in-app. "
                             "Only if installation was cut short and Homebrew cannot open, use --interrupted-install." % name)
        what = "an incomplete Homebrew update"
    elif names.keys() == {base + "app\\manifestfile.ini"}:
        what = "the rescue file. It is only for a unit that keeps restarting, and does not install Homebrew"
        if not mode:
            return letters, what
    elif all(names.get(base + "app\\" + f) for f in required):
        if mode == "in-app":
            return letters, "the full Homebrew, also usable as an in-app update"
        if mode != "interrupted-install":
            return letters, "the full Homebrew, for a car that does not have it"
        what = "the full Homebrew"
    else:
        what = "not a full Homebrew release"
    if mode == "first-install":
        raise ValueError("%s is %s. For a first install use Homebrew_v<version>.vbf." % (name, what))
    if mode == "interrupted-install":
        raise ValueError("%s is %s. For an interrupted install use Homebrew_v<version>_update.vbf." % (name, what))
    if mode == "in-app":
        raise ValueError("%s cannot update Homebrew. Choose a full or update VBF from the release." % name)
    raise ValueError("%s is %s. Check the release file." % (name, what))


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


def update_folder(stick):
    """Keep the unit's own software download out of an in-app update."""
    for n in os.listdir(stick):
        if n.lower().endswith(".vbf"):
            raise ValueError("Move %s out of the root of the stick first. The car can take it for a Gracenote update." % n)
    folder = os.path.join(stick, "Homebrew")
    if os.path.normcase(os.path.realpath(folder)) != os.path.normcase(os.path.join(os.path.realpath(stick), "Homebrew")):
        raise ValueError("Use a Homebrew folder on the stick itself.")
    return folder


def look(stick, format_="", mode=None):
    """-> (what the car would stumble over, what is good to know)"""
    bad, good = [], []
    if format_ and format_ not in ("fat32", "msdos", "vfat"):
        bad.append("The stick is formatted as %s. The car needs FAT32: format it again, which deletes what is on it." % format_)
    in_app = mode == "in-app"
    folder = update_folder(stick) if in_app else stick
    if not os.path.isdir(folder):
        return bad + ["The Homebrew folder is missing from the stick."], good
    names = sorted(os.listdir(folder))
    vbfs = [n for n in names if n.lower().endswith(".vbf") and not n.startswith("._")]
    for n in names:
        if not in_app and n.startswith("._") and n.lower().endswith(".vbf"):
            bad.append("There is a hidden file %s, made by a Mac. The car takes it for a broken VBF: delete it." % n)
    where = "in the Homebrew folder" if in_app else "at the top of the stick"
    if not vbfs:
        bad.append("There is no .vbf file %s." % where)
    if len(vbfs) > 1:
        bad.append("There are %d .vbf files %s: %s. Leave only the one to be installed." % (len(vbfs), where, ", ".join(vbfs)))
    for n in vbfs:
        try:
            letters, what = kind(os.path.join(folder, n), mode)
            good.append("%s is %s. Its version letters are %s." % (n, what, letters))
        except ValueError as e:
            bad.append(str(e))
    if any("homebrew_recovery" in n.lower() for n in os.listdir(stick)):
        good.append("There is a file named homebrew_recovery: while the stick is in, Homebrew starts nothing by itself.")
    return bad, good


def put(stick, vbf, mode=None):
    """the file onto the stick, whole, and without what a Mac adds"""
    name = os.path.basename(vbf)
    if not name.lower().endswith(".vbf") or name.startswith("._"):
        raise ValueError("Choose the .vbf file you downloaded.")
    with open(vbf, "rb") as f:
        data = f.read()
    kind(vbf, mode, data)                                  # check these very bytes before touching the stick
    in_app = mode == "in-app"
    folder = update_folder(stick) if in_app else stick
    if in_app:
        os.makedirs(folder, exist_ok=True)
    to = os.path.join(folder, name)
    for n in os.listdir(folder):
        if n.lower().endswith(".vbf") and not n.startswith("._") and not os.path.samefile(vbf, os.path.join(folder, n)):
            raise ValueError("Move %s out of %s before copying." % (n, folder))
    if not (os.path.exists(to) and os.path.samefile(vbf, to)):
        with open(to, "xb") as f:                           # no overwrite or copy of attributes
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    with open(to, "rb") as f:
        if f.read() != data:
            raise ValueError("What is on the stick is not what was copied. Is it full or worn out? Try another one.")
    if in_app:
        return                                              # Homebrew ignores AppleDouble files in the folder
    for n in os.listdir(stick):
        path = os.path.join(stick, n)
        if n.startswith("._") and n.lower().endswith(".vbf") and os.path.isfile(path):
            with open(path, "rb") as f:
                mac = f.read(4) == b"\0\5\x16\7"             # AppleDouble
            if mac:
                os.remove(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--first-install", dest="mode", action="store_const", const="first-install", help="require the full Homebrew file, even if renamed")
    mode.add_argument("--in-app", dest="mode", action="store_const", const="in-app", help="update a working Homebrew from a folder on the stick")
    mode.add_argument("--interrupted-install", dest="mode", action="store_const", const="interrupted-install",
                      help="only after an interrupted installation, when Homebrew cannot open")
    parser.add_argument("stick")
    parser.add_argument("vbf", nargs="?")
    args = parser.parse_intermixed_args()
    stick = args.stick
    if not os.path.isdir(stick):
        sys.exit("NOT READY: there is no stick at %s" % stick)
    try:
        format_ = file_system(stick)
        if args.vbf and format_ in ("", "fat32", "msdos", "vfat"):
            put(stick, args.vbf, args.mode)
        bad, good = look(stick, format_, args.mode)
    except (OSError, ValueError) as e:
        sys.exit("NOT READY: %s" % e)
    print("\n".join(good + bad))
    if bad:
        sys.exit("NOT READY")
    if not format_:
        print("Could not check the format. Make sure the stick is FAT32.")
    if args.mode == "in-app":
        print("In Homebrew: Repositories > Install from USB > Homebrew. Decline any Gracenote prompt.")
    elif args.mode == "interrupted-install":
        print("Only for an interrupted installation. The car handles this as a Gracenote update.")
    elif not args.mode:
        print("For Homebrew, use --first-install for a new installation or --in-app to update a working one.")
    print("READY. Eject the stick before you pull it out.")


if __name__ == "__main__":
    main()
