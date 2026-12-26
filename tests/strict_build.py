#!/usr/bin/env python3
"""Makes build/strict/storesvc.exe: the PC's service, which ends at once where the C code does something that has no defined
result: a number read from an address that does not fit it (which ends a program on some ARM instructions), a shift too
far, an index past an array, a signed number that overflows.

  python tests/strict_build.py                      after python build.py host
  STRICT=1 python tests/selftest.py [part]          the end-to-end test with it"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import build  # noqa: E402

out = os.path.join(HERE, "build", "strict")
br = build.bearssl()
name, code = build.version()
inc = ["-I", os.path.join(br, "inc"), "-I", os.path.join(br, "src")]
flags = ["-mcpu=baseline", "-O1", "-Wall", "-Wextra", "-fsanitize=undefined,alignment,bounds", "-fsanitize-trap=undefined,alignment,bounds"]
objs = build.compile_all(build.toolchain.zig("cc"), flags + build.CORE_INC + inc + build.version_flags(name.split("-")[0], code), build.CORE, os.path.join(out, "core"), "the strict service",
                         build.CORE_H + [build.CONF, os.path.abspath(__file__)])
objs += [os.path.join(HERE, "build", "host", "bearssl", f) for f in sorted(os.listdir(os.path.join(HERE, "build", "host", "bearssl"))) if f.endswith(".o")]
exe = os.path.join(out, "storesvc.exe")
build.toolchain.run_rsp(build.toolchain.zig("cc"), ["-mcpu=baseline", "-o", exe] + objs + ["-lws2_32"], out)
print("built", exe)
