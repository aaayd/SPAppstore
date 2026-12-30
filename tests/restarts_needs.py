"""The second half of part_restarts.py: services that end before their first line, as a library or a function that they are linked to
is not there (core/store/needs.c). What is missing for certain is refused; everything else has to go in, and store.log says why.
The emulated unit refuses to start such a program too, which is what "missing" is compared with here.

  ALSO=<folder>;<folder> ...    programs in these folders, of real apps, are given to it as services too: none may be refused.
                                What they use of the unit counts as there, so this looks at how they are read, not at what a unit has"""
import contextlib
import io
from harness import *

CODE = (0x2000, 0x4770)                                 # movs r0, #0; bx lr
LONG = "?" + "aVeryLongName" * 9 + "@@YAXXZ"            # longer than what is asked of a unit


def image(imports=(), names=(), numbers=(), base=0x10000, delay=None, change=None):
    """a program, or with a base of its own a library. imports: (library, functions, a number instead of a name goes too); names, numbers:
    what it has itself. delay: linked to this library, but only once it is needed. change: is given the import section, to damage it"""
    def tables(at, libraries):
        """descriptors, both lists of each library, names"""
        head, body, start = b"", b"", at + 20 * (len(libraries) + 1)
        for dll, functions in libraries:
            lists = len(body)
            body += bytes(8 * (len(functions) + 1))
            spots = []
            for f in functions:
                spots.append(0x80000000 | f if isinstance(f, int) else start + len(body))
                body += b"" if isinstance(f, int) else (b"\0\0" + f.encode() + b"\0").ljust((len(f) + 4) & ~1, b"\0")
            both = struct.pack("<%dI" % (len(spots) + 1), *spots, 0)
            body = body[:lists] + both * 2 + body[lists + 2 * len(both):]
            head += struct.pack("<5I", start + lists, 0, 0, start + len(body), start + lists + len(both))
            body += (dll.encode() + b"\0").ljust((len(dll) + 4) & ~3, b"\0")
        return head + bytes(20) + body
    idata = tables(0x3000, list(imports)) if imports else b""
    if change:
        idata = change(bytearray(idata))
    late = 0x3000 + len(idata)
    idata += tables(late, [(delay, ["Anything"])]) if delay else b""
    out = 0x3000 + (len(idata) + 0xFFF & ~0xFFF or 0x1000)
    names, first = sorted(names), min(numbers, default=1)
    many = max(list(numbers) + [first - 1]) - first + 1
    functions = [0x1001 if first + i in numbers else 0 for i in range(many)] + [0x1001] * len(names)
    at = out + 40 + 4 * len(functions)
    text, spots = b"", []
    for n in names:
        spots.append(at + 6 * len(names) + len(text))
        text += n.encode() + b"\0"
    edata = struct.pack("<10I", 0, 0, 0, 0, first, len(functions), len(names), out + 40, at, at + 4 * len(names)) + struct.pack("<%dI" % len(functions), *functions)
    edata += struct.pack("<%dI" % len(names), *spots) + struct.pack("<%dH" % len(names), *[many + i for i in range(len(names))]) + text
    b = bytearray(program(*CODE).ljust(1536, b"\0"))
    struct.pack_into("<H", b, 64 + 6, 4)
    opt = 64 + 24
    struct.pack_into("<I", b, opt + 28, base)
    struct.pack_into("<I", b, opt + 56, out + (len(edata) + 0xFFF & ~0xFFF))
    struct.pack_into("<I", b, opt + 72, 0x10000)
    struct.pack_into("<I", b, opt + 92, 16)
    struct.pack_into("<4I", b, opt + 96, out if names or numbers else 0, len(edata), 0x3000 if imports else 0, len(idata))
    if delay:
        struct.pack_into("<2I", b, opt + 96 + 13 * 8, late, 40)
    for i, (name, va, data) in enumerate(((b".idata", 0x3000, idata), (b".edata", out, edata))):
        raw = data.ljust(len(data) + 511 & ~511, b"\0")
        struct.pack_into("<8s6I", b, opt + 224 + 80 + 40 * i, name, len(raw), va, len(raw), len(b), 0, 0)
        b += raw
    return bytes(b)


def known():
    """{library: names} of what both units have"""
    out = {}
    for line in open(os.path.join(APP, "ihu", "on-both-units.txt"), encoding="utf-8"):
        if line.startswith("@dll"):
            cur = out.setdefault(line.split()[1].lower(), [])
        elif line[0] not in "@#\n":
            cur.append(line.strip())
    return out


def spoil(offset, value):
    def change(b):
        struct.pack_into("<I", b, offset, value)
        return bytes(b)
    return change


def endless(b):
    """a list of functions that has no end within the file"""
    at = struct.unpack_from("<I", b, 0)[0] - 0x3000
    b[at:] = struct.pack("<I", 0x80000001) * ((511 + len(b) - at) // 4 + 200)
    return bytes(b)


def run(certs, repo):
    root, app = make_unit("needs", certs)
    if UNIT:
        import arm_unit
    windows, qt = os.path.join(root, "Windows"), os.path.join(root, "SD2", "APL") if UNIT else os.path.join(root, "Windows")
    for d in (windows, qt):
        os.makedirs(d, exist_ok=True)
    every = known()
    for dll, names in every.items():                    # as on a 3.0: the system in the ROM, the package with Qt in files. That Qt is just there is made up
        apart = dll.startswith(("qt", "ivi"))
        open(os.path.join(qt if apart else windows, dll), "wb").write(image(names=names) if apart else b"")
    open(os.path.join(windows, "readable.dll"), "wb").write(image(names=["Here"], numbers=[5, 7]))
    open(os.path.join(windows, "romonly.dll"), "wb").close()
    real = {}                                           # programs of real apps
    for folder in [os.path.join(APP, "build", "pkg")] * bool(UNIT) + [f for f in os.environ.get("ALSO", "").split(";") if f]:
        for f in sorted(os.listdir(folder)):
            if f.endswith(".exe"):
                real[len(real)] = folder, f
    sys.path.insert(0, os.path.join(APP, "ihu"))
    import toolchain
    used = "".join("@dll %s\n%s\n" % (d, "\n".join(n)) for folder, _ in real.values() for f in os.listdir(folder) if f.endswith((".exe", ".dll"))
                   for d, n in toolchain.pe_info(os.path.join(folder, f))[1].items())
    open(os.path.join(root, "exports"), "w").write(used + "@dll readable.dll\nHere\n#5\n#7\n@dll romonly.dll\nHere\n@dll elsewhere.dll\nHere\n@dll coredll.dll\n#496\n")
    if used:                                            # also in the files of its Qt
        for dll in every:
            path = os.path.join(qt, dll)
            if os.path.exists(path) and os.path.getsize(path):
                more = {n for part in used.split("@dll ")[1:] if part.split()[0].lower() == dll for n in part.split("\n")[1:] if n}
                open(path, "wb").write(image(names=set(every[dll]) | more))
    borrowed = os.path.join(root, "HDD3", "Qt", "0x000000EE", "app", "lib")
    os.makedirs(borrowed)
    open(os.path.join(borrowed, "borrowed.dll"), "wb").write(image(names=["Here"], base=0x18000000))

    core, qtcore = ("COREDLL.dll", ["Sleep", "CreateFileW"]), ("Qt5Core.dll", ["?exec@QCoreApplication@@SAHXZ"])
    library = lambda base=0x11000000, **k: image(base=base, **k)
    good = [core, qtcore]
    # (what it is, the service, its libraries, what is said to be missing: 0 nothing, what store.log says)
    cases = [
        ("all is there, also in its own library and in one that this needs", image(good + [("Helper.dll", ["Do", 3]), ("readable.dll", ["Here", 5])]),
         {"helper.dll": library(names=["Do", "Else"], numbers=[3], imports=[core, ("second", ["Two"])]), "second.dll": library(0x12000000, names=["Two"], imports=[("helper.dll", ["Else"])])}, 0, "nothing is known to be missing; 0 thing(s)"),
        ("a library that is nowhere", image(good + [("nothere.dll", ["Go"])]), {}, "the library nothere.dll", ""),
        ("a library that is nowhere, of which it uses nothing", image([("nothere.dll", [])] + good), {}, "the library nothere.dll", ""),
        ("a function that the unit's Qt does not have", image([("Qt5Core.dll", ["?exec@QCoreApplication@@SAHXZ", LONG])]), {}, LONG[:36], ""),
        ("a number that a library of the unit does not have", image([("readable.dll", [5, 6])]), {}, "number 6 of readable.dll", ""),
        ("a function that its own library does not have", image([core, ("helper.dll", ["Do", "Gone"])]), {"helper.dll": library(names=["Do"])}, "Gone of helper.dll", ""),
        ("a number that its own library does not have", image([core, ("helper.dll", [3, 9])]), {"helper.dll": library(numbers=[3, 4])}, "number 9 of helper.dll", ""),
        ("a library that its own library needs", image([("helper.dll", ["Do"])]), {"helper.dll": library(names=["Do"], imports=[("nothere.dll", ["Go"])])}, "the library nothere.dll", ""),
        ("its own library in a folder where the unit does not look", image([("apart.dll", ["Do"])]), {"lib\\apart.dll": library(names=["Do"])}, "the library apart.dll", ""),
        ("a library that is only loaded once it is needed", image(good, delay="nothere.dll"), {}, 0, "0 thing(s)"),
        ("no imports at all", image(), {}, 0, "0 thing(s)"),
        ("a number of a library in the ROM", image([("coredll.dll", ["Sleep", 496, 4000])]), {}, 0, "whether 2 of its functions are there"),
        ("a function of a library in the ROM that Homebrew does not use", image([("romonly.dll", ["Gone"])]), {}, 0, "whether 1 of its functions are there"),
        ("a name that is too long to ask for", image([("coredll.dll", [LONG])]), {}, 0, "whether 1 of its functions are there"),
        ("a library that both the app and the unit have, with the function only in the unit's", image([("readable.dll", ["Here"])]), {"readable.dll": library(names=["Other"])}, 0, "nothing is known to be missing"),
        ("a library that is nowhere but in another app", image([("borrowed.dll", ["Here"])]), {}, 0, "the unit is not asked for it"),
        ("a library of its own that is no library", image([("helper.dll", ["Do"])]), {"helper.dll": b"MZ" + bytes(700)}, 0, "whether 1 of its functions are there"),
        ("a library with a path for a name", image([("\\Windows\\nothere.dll", ["Go"])]), {}, 0, "its list of imports cannot be read"),
        ("a program that is none", b"MZ" + os.urandom(3000), {}, 0, "cannot be read as a program"),
        *(("damaged imports: " + what, image(good + [("nothere.dll", ["Go"])], change=change), {}, 0, "its list of imports cannot be read") for what, change in (
            ("the name of a library is outside", spoil(12, 0x7FFFFFF0)), ("a list is outside", spoil(0, 0xFFFFFFFC)), ("a list is missing", spoil(20, 0)),
            ("the name of a function is outside", spoil(80, 0x70000000)), ("a list without an end", endless))),
    ]
    if not UNIT:                                        # a PC cannot be asked for what the unit's system has, so more cannot be told there
        cases = [c[:4] + (c[4].split("; 0 thing")[0].split(" 2 of")[0],) if c[4] != "0 thing(s)" else c[:4] + ("known to be missing",) for c in cases]
    if UNIT:
        cases += [("a function that the unit's system does not have", image([("coredll.dll", ["Sleep", "NoSuchFunction"])]), {}, "NoSuchFunction of coredll.dll", ""),
                  ("a library that is there after all, as the unit's loader finds it", image([("elsewhere.dll", ["Here"])]), {}, 0, "its loader does not say that it is missing")]
    cases += [("%s of %s" % (f, os.path.relpath(folder, os.path.dirname(APP))), open(os.path.join(folder, f), "rb").read(),
               {x: open(os.path.join(folder, x), "rb").read() for x in os.listdir(folder) if x.endswith(".dll")}, 0, "nothing is known to be missing; 0 thing(s)") for folder, f in real.values()]

    def package(i, service, libraries, named=True):
        folder = make_pkg(os.path.join(WORK, "needs-%x" % i), i, "Needs %x" % i, 100, {"HelloService.exe": service})
        for name, data in libraries.items():
            path = os.path.join(folder, *name.split("\\"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").write(data)
        path = os.path.join(folder, "ManifestFile.ini")
        text = open(path, "rb").read().decode("utf-16")
        if named:
            open(path, "wb").write(text.replace("[Common]\r\r\n", '[Common]\r\r\nServiceProcessName1\t\t= "HelloService.exe"\r\r\n', 1).encode("utf-16"))
        subprocess.check_call(REPO_TOOL + ["add", repo, folder, "--version", "1.0"], **QUIET)
        return folder

    def refuses(folder):
        """why the emulated unit does not start it, or 0"""
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                arm_unit.Unit(UNIT, root, quiet=True).start("\\HelloService.exe", os.path.join(folder, "HelloService.exe"), "")
        except arm_unit.NotStarted as e:
            return str(e)
        return 0
    first = 0x200
    folders = [package(first + i, c[1], c[2]) for i, c in enumerate(cases)]
    screen = first + len(cases)
    package(screen, cases[1][1], {}, False)

    log = os.path.join(os.path.dirname(app), "data", "store.log")
    svc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        s = job("/api/refresh")

        def install(i):
            """(what the refusal says or "", the new lines of needs.c in the log)"""
            at = os.path.getsize(log)
            s = job("/api/install?repo=0&id=0x%x" % i)
            lines = open(log, "rb").read()[at:].decode("utf-8", "replace").split("\n")
            there = os.path.exists(os.path.join(root, "HDD3", "Qt", "0x%08X" % i))
            said = s["job"]["error"] or ""
            return said if not there else "" if not said else "it is there, and: " + said, "\n".join(l for l in lines if "needs:" in l)
        for i, (what, _, _, missing, note) in enumerate(cases):
            said, lines = install(first + i)
            if missing:
                check("refused: " + what, "HelloService.exe starts with the unit" in said and missing in said and said.endswith("Nothing was changed."), (said, lines))
                if UNIT:
                    check("   and the unit would not start it", bool(refuses(folders[i])), said)
            else:
                check("goes in: " + what, not said and note in lines, (said, lines))
                if UNIT and "0 thing(s)" in note:
                    check("   and the unit starts it", not refuses(folders[i]), refuses(folders[i]))
        said, lines = install(screen)
        check("goes in: a library that is nowhere, when the unit does not start the program by itself", not said and not lines, (said, lines))
        gone = os.path.join(qt, "qt5gui.dll")
        os.remove(gone)
        said, lines = install(first + 1)
        check("goes in: a library that is nowhere, on a unit whose libraries are not all seen", not said and "Not seen: qt5gui.dll" in lines and "cannot be told whether the unit has it" in lines, (said, lines))
    finally:
        svc.terminate(); svc.wait()
    if UNIT:
        out = open(os.path.join(WORK, "service.out"), "rb").read().decode("utf-8", "replace")
        ran, asked = re.findall(r"THE LOADER RAN (\S+)", out), set(re.findall(r"asked for (\S+):", out))
        check("no library was loaded to look at it, but for the one that only the loader finds", ran == ["elsewhere.dll"] and asked == {"nothere.dll", "apart.dll"}, (ran, asked))
