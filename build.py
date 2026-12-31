#!/usr/bin/env python3
"""Build the SPAppstore.

  python build.py host      the service as a Windows program, for testing on a PC
                            (and build/host-next: the same with a higher version, for the self-update test)
  python build.py ihu       SPAppstoreService.exe and SPAppstore.exe for the head unit
  python build.py package   build/pkg: the app folder as it sits on the unit
  python build.py car <XX>  build/car: the one VBF for a USB stick; XX = new version
                            letters every time, higher than the last ones used. With "update" after it:
                            for a unit that has Homebrew already (docs/car-install.md); letters after that are the
                            file's own, earlier than XX, which the full file has. With "usb-pack" after it:
                            in the container of madboydwg's vbf-usb-pack
  python build.py rescue <XX>  build/rescue: a VBF for a unit that restarts again and again (docs/car-install.md)
  python build.py release <XX> <folder>...  the files a GitHub release needs to be an update (docs/releasing.md)
  python build.py all       host + package

Needs only Python and `pip install ziglang` (zig is used as the C/C++ compiler,
linker and archiver, so no clang, make or Visual Studio is needed). BearSSL is
fetched into third_party/ on the first run."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = os.path.join(HERE, "ihu", "openihu")     # start-up code, CE declarations and post-link tools (see its README.md)
OUT = os.path.join(HERE, "build")
BUILD = "dev"                       # the car set's version letters, set by car()
BEARSSL_GIT = "https://www.bearssl.org/git/BearSSL"
CONF = os.path.join(HERE, "app.conf")
CORE = sorted(glob.glob(os.path.join(HERE, "core", "**", "*.c"), recursive=True))
APPLOG = os.path.join(HERE, "ihu", "applog.h")              # the log folder all apps share, in both programs
CORE_H = glob.glob(os.path.join(HERE, "core", "**", "*.h"), recursive=True) + [APPLOG]
CORE_INC = ["-I", os.path.join(HERE, "core")]
VIEW = [os.path.join(HERE, "view", f) for f in ("main.cpp", "shell.cpp", "network.cpp", "notices.cpp", "mood.cpp", "self_install.cpp", "stick_logs.cpp")]

sys.path.insert(0, os.path.join(HERE, "ihu"))
import manifest  # noqa: E402
import toolchain  # noqa: E402


def bearssl():
    cand = os.path.join(HERE, "third_party", "bearssl")
    if not os.path.isdir(os.path.join(cand, "src")):
        subprocess.check_call(["git", "clone", "--depth", "1", BEARSSL_GIT, cand])
    return cand


def version():
    """(name, number) from app.conf: the one place the Store's version is set"""
    conf = manifest.read_conf(CONF)
    code = int(conf.get("Version", "0"))
    if code <= 0 or not conf.get("VersionName"):
        sys.exit("app.conf needs Version (a number above 0) and VersionName")
    return conf["VersionName"], code


def version_flags(name, code):
    return ['-DST_VERSION="%s"' % name, "-DST_VERSION_CODE=%d" % code]


def compile_all(cc, flags, srcs, objdir, label, also=()):
    """compiles each source that is newer than its object (or older than a file in "also"); returns the objects"""
    os.makedirs(objdir, exist_ok=True)
    todo, objs = [], []
    for src in srcs:
        obj = os.path.join(objdir, os.path.splitext(os.path.basename(src))[0] + ".o")
        objs.append(obj)
        deps = [src] + glob.glob(os.path.join(os.path.dirname(src), "*.h")) + list(also)
        if not os.path.isfile(obj) or any(os.path.getmtime(d) > os.path.getmtime(obj) for d in deps):
            todo.append((src, obj))
    if todo:
        print("compiling %d file(s) for %s" % (len(todo), label))
    failed = []

    def one(job):
        src, obj = job
        r = subprocess.run(cc + flags + ["-c", "-o", obj, src], capture_output=True, text=True)
        if r.returncode != 0:
            failed.append(os.path.basename(src) + "\n" + r.stderr.strip())
        elif r.stderr.strip():
            print(r.stderr.strip())
    with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        list(pool.map(one, todo))
    if failed:
        sys.exit("FAILED:\n" + "\n".join(failed))
    return objs


def host():
    any_pc = "-mcpu=baseline"                                # not only for the processor it is built on: GitHub tests it on another machine
    br = bearssl()
    out = os.path.join(OUT, "host")
    cc = toolchain.zig("cc")
    inc = ["-I", os.path.join(br, "inc"), "-I", os.path.join(br, "src")]
    br_objs = compile_all(cc, [any_pc, "-O2", "-w"] + inc, sorted(glob.glob(os.path.join(br, "src", "**", "*.c"), recursive=True)),
                          os.path.join(out, "bearssl"), "the PC (BearSSL)")
    name, code = version()
    name = name.split("-")[0]                               # the tests count on a release, also in a build of a beta
    # "next" is this very service calling itself a later version: what the self-update test updates to
    for sub, ver in (("host", (name, code)), ("host-next", (name + "-next", code + 1000))):
        d = os.path.join(OUT, sub)
        objs = compile_all(cc, [any_pc, "-O2", "-Wall", "-Wextra"] + CORE_INC + inc + version_flags(*ver), CORE,
                           os.path.join(d, "core"), "the PC (%s)" % ver[0], CORE_H + [CONF])
        exe = os.path.join(d, "storesvc.exe")
        toolchain.run_rsp(cc, [any_pc, "-o", exe] + objs + br_objs + ["-lws2_32"], d)
        print("built", exe)
    pt = os.path.join(out, "permit-test.exe")
    toolchain.run_rsp(toolchain.zig("c++"), [any_pc, "-O1", "-Wall", "-o", pt, os.path.join(HERE, "tests", "permit-test.cpp")], out)
    print("built", pt)
    return os.path.join(out, "storesvc.exe")


def build_tag(out):
    """a header with the car set's version letters, which both programs write to their logs; only touched when they change"""
    path, text = os.path.join(out, "build_tag.h"), '#define ST_BUILD "%s"\n#define ST_BUILD_W L"%s"\n' % (BUILD, BUILD)
    os.makedirs(out, exist_ok=True)
    if not os.path.isfile(path) or open(path).read() != text:
        open(path, "w").write(text)
    return path


def unfinished_text():
    """view/unfinished.qml, the page that is shown when files of the screen are missing, with the version and with its texts in each
    language: view/unfinished-words.json, which tools/translations.py --bundle writes from the language files of the data provider"""
    with open(os.path.join(HERE, "view", "unfinished.qml"), encoding="ascii") as f:
        page = f.read()
    with open(os.path.join(HERE, "view", "unfinished-words.json"), encoding="utf-8") as f:
        words = json.load(f)
    return page.replace("$VERSION", version()[0]).replace("property var words: ({})", "property var words: (%s)" % json.dumps(words))


def package_images():
    """Destination and source. On a beta, the logo replaces the one in qml/."""
    beta = "-" in version()[0]
    for src in glob.glob(os.path.join(HERE, "assets", "beta" if beta else "", "*.png")):
        name = os.path.basename(src)
        yield os.path.join("qml", name) if name == "logo.png" else name, src


def unfinished_page(out):
    """the same as a header; only touched when it changes"""
    path = os.path.join(out, "unfinished.h")
    files = {os.path.relpath(os.path.join(r, f), HERE): os.path.join(r, f)
             for r, _, fs in os.walk(os.path.join(HERE, "qml")) for f in fs if not f.startswith(".")}
    files.update((name, src) for name, src in package_images() if os.path.dirname(name) == "qml")
    sizes = sorted((name.replace("/", "\\"), os.path.getsize(src)) for name, src in files.items())
    text = "/* the files of the screen, from the app's folder on, and their sizes */\nstatic const struct { const wchar_t *name; unsigned size; } SCREEN_FILES[] = {\n%s\n};\n" % ",\n".join(
        '  {L"%s", %d}' % (f.replace("\\", "\\\\"), size) for f, size in sizes)
    text += "static const char UNFINISHED[] =\n%s;\n" % "\n".join('  "%s\\n"' % l.replace("\\", "\\\\").replace('"', '\\"') for l in unfinished_text().splitlines())
    os.makedirs(out, exist_ok=True)
    if not os.path.isfile(path) or open(path).read() != text:
        open(path, "w").write(text)
    return path


def telemetry_url(out):
    """a header with where the hardware report goes (core/store/telemetry.c), from the environment: TELEMETRY_URL. It is in every
    copy of the program, so it is no secret, but it is not in the source: other people's builds send nothing. Empty: no telemetry;
    "preview": the question and the report are shown, and nothing is sent. Only touched when it changes"""
    url = os.environ.get("TELEMETRY_URL", "").strip()
    if url not in ("", "preview") and not re.fullmatch(r"https://[a-z0-9.-]+/[a-z0-9/._-]*", url):
        sys.exit("TELEMETRY_URL has to be an https:// address, preview, or nothing")        # without showing it
    path, text = os.path.join(out, "telemetry_url.h"), '#define ST_TELEMETRY "%s"\n' % url
    os.makedirs(out, exist_ok=True)
    if not os.path.isfile(path) or open(path).read() != text:
        open(path, "w").write(text)
    print("hardware report: " + ("to the server" if url.startswith("https") else url or "none"))
    return path


TOOLS = [os.path.join(HERE, "ihu", "toolchain.py")]         # other compiler flags: everything is compiled again


def ihu_tools(out):
    tc = toolchain.Ihu(SDK, out)
    tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec"), os.path.join(HERE, "ihu", "coredll_store.spec")])
    tc.imports("ws2", [os.path.join(HERE, "ihu", "ws2.spec")], prelude='#include "ihu_ws2_types.h"')
    tc.cxx_imports("qt", os.path.join(HERE, "view", "qt.imports"))
    tc.cxx_imports("qtcore", os.path.join(HERE, "view", "qtcore.imports"))
    return tc


def ihu():
    br = bearssl()
    out = os.path.join(OUT, "ihu")
    tag, report, page = build_tag(out), telemetry_url(out), unfinished_page(out)
    tc = ihu_tools(out)

    # service: C core + BearSSL, no C library
    br_flags = ["-w", "-DBR_USE_WIN32_RAND=0", "-DBR_USE_WIN32_TIME=0", "-DBR_USE_UNIX_TIME=0", "-DBR_USE_URANDOM=0",
                "-DBR_USE_GETENTROPY=0", "-DBR_LE_UNALIGNED=0", "-DBR_BE_UNALIGNED=0",
                "-I", os.path.join(HERE, "ihu", "libc"), "-I", os.path.join(br, "inc"), "-I", os.path.join(br, "src")]
    br_objs = compile_all(tc.cc, tc.cflags + br_flags,
                          sorted(glob.glob(os.path.join(br, "src", "**", "*.c"), recursive=True)),
                          os.path.join(out, "bearssl"), "the IHU (BearSSL)", TOOLS)
    objs = compile_all(tc.cc, tc.cflags + CORE_INC + br_flags[1:] + ["-Wall", "-DST_IHU", "-include", tag, "-include", report, "-I", os.path.join(HERE, "ihu")] + version_flags(*version()),
                       CORE, os.path.join(out, "core"), "the IHU",
                       CORE_H + [CONF, tag, report] + TOOLS)
    objs += compile_all(tc.cxx, tc.cflags + tc.cxxflags + ["-Wall", "-I", os.path.join(HERE, "view")],
                        [os.path.join(HERE, "view", "svc_qt.cpp")], os.path.join(out, "view"), "the IHU (service registration)", TOOLS)
    svc = tc.link("SPAppstoreService.exe", objs + br_objs, ["coredll", "ws2", "qtcore"])

    # view: the QML host, C++ against the unit's own Qt
    vobjs = compile_all(tc.cxx, tc.cflags + tc.cxxflags + ["-Wall", "-include", tag, "-I", os.path.join(HERE, "view"), "-I", out] + version_flags(*version()),
                        VIEW, os.path.join(out, "view"), "the IHU (view)", [tag, page, CONF, APPLOG] + TOOLS)
    view = tc.link("SPAppstore.exe", vobjs, ["coredll", "qt"])
    return svc, view


def cacert():
    """a public root list: the one that ships with Git for Windows, or with certifi"""
    cands = []
    git = shutil.which("git")
    if git:
        base = os.path.dirname(os.path.dirname(git))
        cands += [os.path.join(base, "mingw64", "etc", "ssl", "certs", "ca-bundle.crt"),
                  os.path.join(base, "mingw64", "ssl", "certs", "ca-bundle.crt"),
                  os.path.join(os.path.dirname(base), "mingw64", "etc", "ssl", "certs", "ca-bundle.crt")]
    try:
        import certifi
        cands.insert(0, certifi.where())
    except ImportError:
        pass
    cands += ["/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/cert.pem"]
    for c in cands:
        if os.path.isfile(c):
            return c
    sys.exit("no CA bundle found: pip install certifi")


def package():
    svc, view = ihu()
    pkg = os.path.join(OUT, "pkg")
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "qml"), os.path.join(pkg, "qml"))
    for name, src in package_images():
        shutil.copy(src, os.path.join(pkg, name))
    shutil.copy(svc, os.path.join(pkg, "SPAppstoreService.exe"))
    shutil.copy(view, os.path.join(pkg, "SPAppstore.exe"))
    shutil.copy(cacert(), os.path.join(pkg, "cacert.pem"))
    shutil.copy(os.path.join(HERE, "default-repos.txt"), pkg)
    shutil.copy(os.path.join(HERE, "update-repo.txt"), pkg)
    shutil.copy(os.path.join(HERE, "data-provider.txt"), pkg)
    for f in ("LICENSE.md", "THIRD-PARTY.md"):               # both must go with every copy
        shutil.copy(os.path.join(HERE, f), pkg)
    manifest.write_manifest(manifest.read_conf(CONF), os.path.join(pkg, "ManifestFile.ini"))
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(pkg) for f in fs)
    print("package folder %s (%d kB)" % (pkg, size // 1024))
    return pkg


def car(sw_version, kind="", own=""):
    """build/car: the VBF for a USB stick, with the app and its launcher icons. "update": for a unit that has Homebrew
    already, whose running service cannot be written over. "usb-pack": the app in vbf-usb-pack's container. own: the
    file's letters, if they are not those of the build"""
    global BUILD
    BUILD = sw_version
    pkg = package()
    out = os.path.join(OUT, "car")
    shutil.rmtree(out, ignore_errors=True)
    subprocess.check_call([sys.executable, os.path.join(HERE, "tools", "deploy-vbf.py"), "pack", pkg, out,
                           "--sw-version", own or sw_version, "--app-version", version()[0]] + (["--" + kind] if kind else []))


def rescue(sw_version):
    """build/rescue: a VBF of one file for a unit that Homebrew makes restart: the manifest without a service, so that the
    unit has nothing of Homebrew to start by itself. It leaves the programs alone, which may be in use"""
    out = os.path.join(OUT, "rescue")
    shutil.rmtree(out, ignore_errors=True)
    pkg = os.path.join(out, "pkg")
    os.makedirs(pkg)
    # always this version: the programs it goes on top of are older ones, and so only its letters differ from release to release
    manifest.write_manifest(dict(manifest.read_conf(CONF), Version="1100", VersionName="1.1.0"), os.path.join(pkg, "ManifestFile.ini"))
    subprocess.check_call([sys.executable, os.path.join(HERE, "tools", "deploy-vbf.py"), "pack", pkg, out, "--sw-version", sw_version, "--rescue"])


def release(letters, *folders):
    """the files that make a GitHub release an update for units: the app folder as a zip (qml\\ and all: the view looks
    there first) and the index that names it. An index already in the folder is that of the release before; its version
    stays on the list of older ones. All folders get the very same zip. The addresses follow from the one in update-repo.txt"""
    global BUILD
    BUILD = letters
    name, code = version()
    with open(os.path.join(HERE, "update-repo.txt"), encoding="utf-8") as f:
        source = next((l.strip() for l in f if l.strip() and not l.startswith("#")), "")
    latest = "/releases/latest/download/spappstore.json"
    if not source.endswith(latest):
        sys.exit("update-repo.txt has to name the latest release of a GitHub project: https://github.com/<user>/<repo>" + latest)
    tool = [sys.executable, os.path.join(HERE, "tools", "repo-tool.py")]
    tree = os.path.join(OUT, "release-tree")
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(package(), tree)
    fname = "0x000000C1-%s.zip" % name                  # the name repo-tool.py gives it
    for folder in folders:
        if not os.path.isfile(os.path.join(folder, "spappstore.json")):
            subprocess.check_call(tool + ["init", folder, "--name", "SPAppstore updates"], stdout=subprocess.DEVNULL)
        subprocess.check_call(tool + ["add", folder, tree, "--version", name, "--name", "Homebrew", "--summary", "The app installer itself.",
                                      "--url", "%s/releases/download/%s/%s" % (source[:-len(latest)], name, fname)])
        os.replace(os.path.join(folder, "upload", fname), os.path.join(folder, fname))
        print("SPAppstore %s (number %d): attach spappstore.json and %s from %s to the release with the tag %s" % (name, code, fname, folder, name))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "host": host()
    elif cmd == "ihu": ihu()
    elif cmd == "package": package()
    elif cmd == "car" and len(sys.argv) > 2 and (sys.argv[3:] in ([], ["update"], ["usb-pack"]) or len(sys.argv) == 5 and sys.argv[3] == "update"): car(*sys.argv[2:])
    elif cmd == "rescue" and len(sys.argv) == 3: rescue(sys.argv[2])
    elif cmd == "release" and len(sys.argv) > 3: release(*sys.argv[2:])
    elif cmd == "all": host(); package()
    else: sys.exit(__doc__)
