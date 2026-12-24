#!/usr/bin/env python3
"""Build apps/hello-tile/HelloTile.exe and its manifest from src/hello-tile.

The sources are the OpenIHU SDK's QML host and "Hello Tile" sample (MIT, see
src/hello-tile/LICENSE), unchanged. They are compiled with the toolchain in the
SPAppstore project this folder is in; it needs `pip install ziglang`.

    python tools/build-hello-tile.py [path-to-SPAppstore]
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, ".."))
sys.path.insert(0, STORE)
sys.path.insert(0, os.path.join(STORE, "ihu"))
import build as store_build            # noqa: E402  (compile_all)
import toolchain                       # noqa: E402

SDK = os.path.join(STORE, "sdk")
SRC = os.path.join(HERE, "src", "hello-tile")
APP = os.path.join(HERE, "apps", "hello-tile")
OUT = os.path.join(HERE, "build", "hello-tile")

tc = toolchain.Ihu(SDK, OUT)
tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec")])
tc.cxx_imports("qt", os.path.join(SRC, "qt.imports"))
objs = store_build.compile_all(tc.cxx, tc.cflags + tc.cxxflags + ["-Wall", "-I", SRC],
                               [os.path.join(SRC, "qmlhost.cpp")], os.path.join(OUT, "obj"), "the IHU (Hello Tile)")
exe = tc.link("HelloTile.exe", objs, ["coredll", "qt"])
shutil.copy(exe, os.path.join(APP, "HelloTile.exe"))
subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "ihu-manifest.py"),
                       os.path.join(SRC, "app.conf"), os.path.join(APP, "ManifestFile.ini")])
# the manifest tool writes CR CR LF on Windows; the unit wants CRLF
mf = os.path.join(APP, "ManifestFile.ini")
text = open(mf, "rb").read().decode("utf-16").replace("\r\r\n", "\r\n")
open(mf, "wb").write(text.encode("utf-16"))
print("built", os.path.join(APP, "HelloTile.exe"))
