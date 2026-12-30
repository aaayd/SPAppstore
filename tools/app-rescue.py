#!/usr/bin/env python3
"""SPAppstore - a USB file for a unit that restarts again and again because of an app's service.

  python tools/app-rescue.py <the app: its folder, its .zip or its ManifestFile.ini> <XX> <output folder>

Homebrew_rescue.vbf (build.py rescue) does this for Homebrew itself. This does it for any app that has a service: the VBF holds
the app's own manifest without the service, and nothing else, so the unit does not start it any more. It deletes nothing.
<XX>: version letters later than the last ones the unit took (docs/car-install.md).

Only for an app that is on the unit: of any other one it would leave a folder with a manifest and no programs. Not tried in a car."""
import os
import subprocess
import sys
import tempfile
import zipfile

NAME = "ManifestFile.ini"


def without_service(raw):
    """the manifest, but for the lines that have the unit start something; None: there are none"""
    code = "utf-16-le" if raw[:2] == b"\xff\xfe" else "latin-1"
    lines = raw.decode(code).splitlines(keepends=True)
    kept = [l for l in lines if not l.strip().lower().startswith(("serviceprocessname", "serviceprioritylevel"))]
    return "".join(kept).encode(code) if len(kept) < len(lines) else None


def manifest_of(app):
    if os.path.isdir(app):
        app = os.path.join(app, NAME)
    if zipfile.is_zipfile(app):
        with zipfile.ZipFile(app) as z:
            for n in z.namelist():
                if n.lower() == NAME.lower():
                    return z.read(n)
        sys.exit("there is no %s at the top of %s" % (NAME, app))
    with open(app, "rb") as f:
        return f.read()


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    app, letters, out = sys.argv[1:]
    text = without_service(manifest_of(app))
    if text is None:
        sys.exit("The unit starts nothing of this app by itself, so this cannot be what makes it restart.")
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, NAME), "wb") as f:
            f.write(text)
        sys.exit(subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy-vbf.py"),
                                  "pack", folder, out, "--sw-version", letters, "--rescue"]))


if __name__ == "__main__":
    main()
