#!/usr/bin/env python3
"""Build apps/hello-gl/hello-tile.exe and its manifest from src/hello-gl.

The sources are the OpenIHU SDK's native "hello-tile" sample with the SDK's EGL
and OpenGL ES headers and import lists (MIT, see src/hello-gl/LICENSE),
unchanged. They are compiled with the toolchain of the project this folder is in
(SPAppstore); it needs `pip install ziglang`.

    python tools/build-hello-gl.py [path-to-SPAppstore]
"""
import os
import re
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
SRC = os.path.join(HERE, "src", "hello-gl")
APP = os.path.join(HERE, "apps", "hello-gl")
OUT = os.path.join(HERE, "build", "hello-gl")
FLOATS = ("float", "GLfloat", "GLclampf", "EGLfloat")


def arg_name(a, i):
    m = re.search(r"(\w+)\s*$", a)
    return m.group(1) if m and len(a.replace("*", " * ").split()) > 1 else "a%d" % i


def float_imports(tc, name):
    """The unit's graphics DLLs take float arguments in the integer registers, and this
    compiler cannot produce that call. As in the OpenIHU SDK, each such import is declared
    with raw 32-bit arguments and wrapped in an inline function that passes the float's bits."""
    spec = os.path.join(SRC, name + ".spec")
    funcs = toolchain.parse_spec([spec])
    raw_spec = os.path.join(OUT, name + "_raw.spec")
    with open(raw_spec, "w") as f:
        for ln in open(spec):
            for t in FLOATS:
                ln = re.sub(r"(?<=[(,])\s*%s\s+(?=\w+\s*[,)])" % t, " ihu_f32bits ", ln)
            f.write(ln)
    tc.imports(name, [raw_spec])                       # thunks and import library
    H = ["/* generated from %s.spec - do not edit */" % name, "#pragma once"]
    for dll, ret, fn, alist in funcs:
        if not any(toolchain.is_float(a) for a in alist):
            H += ["%s ihu_x_%s(%s);" % (ret, fn, ", ".join(alist) or "void"), "#define %s ihu_x_%s" % (fn, fn)]
            continue
        names = [arg_name(a, i) for i, a in enumerate(alist)]
        raw = ["ihu_f32bits" if toolchain.is_float(a) else a for a in alist]
        call = ["ihu_fbits(%s)" % n if toolchain.is_float(a) else n for a, n in zip(alist, names)]
        H += ["%s ihu_x_%s(%s);" % (ret, fn, ", ".join(raw)),
              "static inline %s ihu_w_%s(%s) { %sihu_x_%s(%s); }" % (ret, fn, ", ".join(alist),
                                                                   "" if ret == "void" else "return ", fn, ", ".join(call)),
              "#define %s ihu_w_%s" % (fn, fn)]
    open(os.path.join(tc.inc, "imports_%s.h" % name), "w").write("\n".join(H) + "\n")


tc = toolchain.Ihu(SDK, OUT)
tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec")])
os.makedirs(os.path.join(tc.inc, "ihu"), exist_ok=True)
for h in ("egl.h", "gles2.h"):
    shutil.copy(os.path.join(SRC, h), os.path.join(tc.inc, "ihu", h))
float_imports(tc, "egl")
float_imports(tc, "gles2")
objs = store_build.compile_all(tc.cc, tc.cflags + ["-Wall", "-I", os.path.join(SDK, "include", "ihu"), "-I", SRC],
                               [os.path.join(SRC, "main.c")], os.path.join(OUT, "obj"), "the IHU (Hello GL)")
exe = tc.link("hello-tile.exe", objs, ["coredll", "gles2", "egl"])
shutil.copy(exe, os.path.join(APP, "hello-tile.exe"))
subprocess.check_call([sys.executable, os.path.join(SDK, "tools", "ihu-manifest.py"),
                       os.path.join(SRC, "app.conf"), os.path.join(APP, "ManifestFile.ini")])
mf = os.path.join(APP, "ManifestFile.ini")            # the manifest tool writes CR CR LF on Windows
text = open(mf, "rb").read().decode("utf-16").replace("\r\r\n", "\r\n")
open(mf, "wb").write(text.encode("utf-16"))
print("built", os.path.join(APP, "hello-tile.exe"))
