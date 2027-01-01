#!/usr/bin/env python3
"""Does the Store use only what an IHU 3.0 and an IHU 3.2 have? Looks at the programs made for the unit and at the QML.

  python tests/names.py            after python build.py package (or car); takes a few seconds

One function that a unit lacks and the program does not start there, one property that its Qt lacks and the screen stays
black, one instruction that a Cortex-A9 lacks and the program ends. A PC notices none of that. What both units have is
listed in ihu/on-both-units.txt, which was read from the firmware of both; what is not in there counts as missing."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "ihu"))
import toolchain  # noqa: E402

results = []


def check(what, ok, more=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok   " if ok else "FAIL ", what, "" if ok else "\n      " + str(more)))


def known():
    """-> ({dll: names}, {QML type: names})"""
    dlls, types, cur = {}, {}, None
    for line in open(os.path.join(HERE, "ihu", "on-both-units.txt"), encoding="utf-8"):
        line = line.strip()
        if line.startswith("@dll"):
            cur = dlls.setdefault(line.split()[1].lower(), set())
        elif line.startswith("@qml"):
            types[line.split()[1]] = set(line.split()[2:])
        elif line and line[0] != "#":
            cur.add(line)
    return dlls, types


# ---- the programs ------------------------------------------------------------------

def sections(exe):
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    at = pe + 24 + struct.unpack_from("<H", exe, pe + 20)[0]
    for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
        name, vs, va, rs, ro = struct.unpack_from("<8s4I", exe, at + 40 * i)
        yield name.rstrip(b"\0").decode(), va, exe[ro:ro + min(vs, rs)]


def walk(code, start, end):
    """the instructions of one Thumb function, without the constants that lie between them: (offset, first half, second or None)"""
    data, at = set(), start
    while at < end - 1:
        if at in data:
            at += 2
            continue
        a = struct.unpack_from("<H", code, at)[0]
        b = struct.unpack_from("<H", code, at + 2)[0] if a >= 0xE800 and at + 4 <= len(code) else None
        if a & 0xF800 == 0x4800:                                            # ldr r, [pc, #n]
            to, n = (at + 4 & ~3) + (a & 0xFF) * 4, 4
        elif b is not None and a & 0xFE5F == 0xF81F:                        # ldr.w and its kind
            to, n = (at + 4 & ~3) + (b & 0xFFF) * (1 if a & 0x80 else -1), 4
        elif b is not None and a & 0xFE5F == 0xE85F and a != 0xE8DF:        # ldrd
            to, n = (at + 4 & ~3) + (b & 0xFF) * (4 if a & 0x80 else -4), 8
        elif b is not None and a & 0xFF3F == 0xED1F:                        # vldr
            to, n = (at + 4 & ~3) + (b & 0xFF) * (4 if a & 0x80 else -4), 8 if b & 0x100 else 4
        elif b is not None and a == 0xE8DF and b & 0xFFE0 == 0xF000:        # tbb, tbh: the table that follows, up to where its first jump goes
            wide, base, first, i = b >> 4 & 1, at + 4, end, 0
            while base + i < first:
                jump = struct.unpack_from("<H", code, base + i)[0] if wide else code[base + i]
                first = min(first, base + 2 * jump) if jump else first          # a 0 goes nowhere: it is the byte that fills a table of an odd length, and taken for a jump it ended the table at its start
                i += 1 + wide
            to, n = base, first - base
        else:
            n = 0
        data.update(to + i for i in range(0, n, 2)) if n else None
        yield at, a, b
        at += 4 if b is not None else 2


def too_new(a, b):
    """what a Cortex-A9 with VFPv3-D16 lacks, or None"""
    if b is None:
        return None
    if a & 0xFFD0 == 0xFB90 and b & 0xF0F0 == 0xF0F0:
        return "sdiv/udiv"
    if a & 0xEF00 == 0xEE00 and b & 0x0E10 == 0x0A00:
        if a & 0x00B0 in (0x00A0, 0x0090):
            return "vfma and its kind (VFPv4)"
        if a & 0xFFB0 == 0xFEB0 or a & 0xFF80 == 0xFE00:
            return "ARMv8 floating point"
    if a & 0xEF00 == 0xEF00 or a & 0xFF10 == 0xF900:
        return "NEON"
    return None


def programs(dlls):
    listed = re.search(r"KNOWN\[\] = \{(.*?)\}", open(os.path.join(HERE, "core", "store", "needs.c"), encoding="utf-8").read(), re.S).group(1)
    check("needs.c knows the same libraries", sorted(re.findall(r'"([^"]+)"', listed)) == sorted(dlls), listed)
    late = {"advapi32.dll"}                                                 # only in the part for the PC
    text = "".join(open(os.path.join(d, f), encoding="utf-8").read() for top in ("core", "view", "ihu") for d, _, fs in os.walk(os.path.join(HERE, top))
                   for f in fs if f.endswith((".c", ".cpp", ".h")) and "openihu" not in d)
    names = {n for ns in dlls.values() for n in ns}
    asked = set(re.findall(r'GetProcAddressW\(\w+, L"([^"]+)"', text))
    for line in open(os.path.join(HERE, "view", "qt.imports")).read().split("@late")[1:]:
        asked |= {x.split()[0] for x in line.splitlines()[1:] if x.strip() and x[0] not in "#@"}
    check("both units have the %d functions that are looked up while running" % len(asked), asked and asked <= names, sorted(asked - names))
    libs = {x.lower() for x in re.findall(r'LoadLibraryW\(L"([^"]+)"', text)} - late
    check("and the libraries they are in", libs and libs <= set(dlls), libs - set(dlls))
    for prog in ("SPAppstoreService.exe", "SPAppstore.exe"):
        path = os.path.join(HERE, "build", "pkg", prog)
        exe = open(path, "rb").read()
        imports = toolchain.pe_info(path)[1]
        lacking = [(d, n) for d, ns in imports.items() for n in ns if n not in dlls.get(d.lower(), ())]
        check("%s: both units have the %d functions it is linked to" % (prog, sum(map(len, imports.values()))), imports and not lacking, lacking)
        parts = {n: (va, data) for n, va, data in sections(exe)}
        va, code = parts[".text"]
        funcs = []
        for i in range(0, len(parts[".pdata"][1]) - 7, 8):                  # where each function starts
            begin = struct.unpack_from("<I", parts[".pdata"][1], i)[0]
            if begin & 1:                                                   # Thumb; the only ARM code is the start in entry.s
                funcs.append(begin & ~1)
        entry = struct.unpack_from("<I", exe, struct.unpack_from("<I", exe, 0x3C)[0] + 24 + 16)[0] - va
        starts = sorted({b - va for b in funcs} | {entry, entry + 24, len(code)})       # 24 bytes of ARM code there, see entry.s
        seen, bad = 0, []
        for s, e in zip(starts, starts[1:]):
            if s == entry:
                continue
            for at, a, b in walk(code, s, e):
                seen += 1
                if too_new(a, b):
                    bad.append("%s at %x" % (too_new(a, b), va + at))
        check("%s: a Cortex-A9 has all its instructions (%d functions, %d instructions)" % (prog, len(starts) - 1, seen), len(starts) > 20 and seen > 1000 and not bad, bad[:10])


# ---- the screen ----------------------------------------------------------------------

TOKEN = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*|\d[\w.]*|\n|\s+|.''', re.S)
NAME = re.compile(r"[A-Za-z_$][\w$.]*$")


class Qml:
    """one file: its root type, what it declares, and each name that is set on an object: (line, type, name)"""

    def __init__(self, path):
        self.sets, self.declared, self.root, self.types = [], set(), None, set()
        self.toks, line = [], 1
        for m in TOKEN.finditer(open(path, encoding="utf-8").read()):
            t = m.group()
            if t == "\n" or not (t.isspace() or t.startswith(("//", "/*"))):
                self.toks.append((t, line))
            line += t.count("\n")
        self.i = 0
        while self.i < len(self.toks):
            if NAME.match(self.tok()) and self.tok()[0].isupper() and self.tok(1) == "{":
                self.root = self.tok()
                self.i += 2
                self.body(self.root, True)
                return
            self.i += 1

    def tok(self, n=0):
        return self.toks[self.i + n][0] if self.i + n < len(self.toks) else ""

    def lines(self):
        while self.tok() == "\n":
            self.i += 1

    def skip(self):
        """over an expression or a block of code; objects in it, as in a list of states, are looked at too"""
        deep, start = 0, self.i
        while self.i < len(self.toks):
            t = self.tok()
            if t in "([{" and t != "\n":
                deep += 1
            elif t in ")]}" and t != "\n":
                if not deep:
                    return
                deep -= 1
            elif not deep and t in ";\n" and self.i > start and self.after() != "else" and (t == ";" or self.ends()):
                return
            self.i += 1

    def after(self):
        """what comes after this line or ;"""
        n = 1
        while self.tok(n) == "\n":
            n += 1
        return self.tok(n)

    def ends(self):
        """does the expression end with this line?"""
        before = next(t for t, _ in reversed(self.toks[:self.i]) if t != "\n")
        return before not in ("?", ":", "+", "-", "*", "/", "&", "|", "=", ",", "<", ">", "!", "(", "[") and self.after() not in ("?", ":", "+", "-", "*", "/", "&", "|", "=", ",", "<", ">", ".", "{")

    def value(self):
        self.lines()
        if NAME.match(self.tok()) and self.tok().split(".")[-1][0].isupper() and self.tok(1) == "{":
            name = self.tok()
            self.i += 2
            self.body(name)
        elif self.tok() == "[" and self.object_list():
            self.i += 1
            while self.tok() != "]":
                if self.tok() in ("\n", ","):
                    self.i += 1
                else:
                    self.value()
            self.i += 1
        else:
            self.skip()

    def object_list(self):
        n = 1
        while self.tok(n) == "\n":
            n += 1
        return self.tok(n)[:1].isupper() and self.tok(n + 1) == "{"

    def body(self, kind, root=False):
        self.types.add(kind)
        while self.i < len(self.toks):
            t, line = self.toks[self.i]
            if t in ("\n", ";"):
                self.i += 1
            elif t == "}":
                self.i += 1
                return
            elif t in ("property", "signal", "function", "readonly", "default") and NAME.match(self.tok(1)):
                while t in ("readonly", "default"):
                    self.i += 1
                    t = self.tok()
                name = self.tok(2) if t == "property" else self.tok(1)
                if self.tok(2) == "<":                                      # property list<Item> name
                    name = self.tok(5)
                if root:
                    self.declared.add(name)
                    if t == "property":
                        self.declared.add("on%sChanged" % (name[0].upper() + name[1:]))
                    if t == "signal":
                        self.declared.add("on" + name[0].upper() + name[1:])
                else:
                    self.declared.add(name) if t == "property" else None
                    self.sets.append((line, kind, "+" + name))
                while self.tok() not in (":", ";", "\n", "{", "}", "("):
                    self.i += 1
                if self.tok() == ":":
                    self.i += 1
                    self.value()
                elif self.tok() in "({" and self.tok() != "\n":             # a signal's or a function's (...) and {...}
                    self.skip()
            elif NAME.match(t) and self.tok(1) == "{":                      # an object, or a group: anchors { }
                self.i += 2
                self.body(t if t.split(".")[-1][0].isupper() else kind + "/" + t)
            elif NAME.match(t) and self.tok(1) == "on" and self.tok(3) == "{":      # Behavior on x { }
                self.sets.append((line, kind, self.tok(2)))
                self.i += 4
                self.body(t)
            elif NAME.match(t) and self.tok(1) == ":":
                self.sets.append((line, kind, t))
                self.i += 2
                self.value()
            else:
                raise SyntaxError("line %d: %r is not understood by tests/names.py" % (line, t))


NEWER_JS = re.compile(r"=>|`|\b(?:let|const|class)\s+[\w{\[]|\bfor\s*\([^;)]*\bof\b|\.\.\.|\.(?:includes|startsWith|endsWith|repeat|padStart|padEnd|find|findIndex|fill|flat|flatMap|"
                      r"finally|assign|entries|values|fromEntries|replaceAll|codePointAt|normalize)\s*\(|\b(?:Promise|Symbol|Map|Set|WeakMap|Proxy|Reflect)\b|\*\*|\?\?|\?\.[A-Za-z_(\[]")


def screen(types):
    folder = os.path.join(HERE, "qml")
    files = {f[:-4]: Qml(os.path.join(folder, f)) for f in sorted(os.listdir(folder)) if f.endswith(".qml")}
    bad, new, count = [], [], 0

    def names(kind):
        """everything an object of this type has; None: there is no such type"""
        if kind in files:
            above = names(files[kind].root)
            return None if above is None else above | files[kind].declared
        return types.get(kind)
    for f, q in files.items():
        for kind in sorted(q.types):
            if "/" not in kind and names(kind) is None:
                bad.append("%s.qml: there is no %s" % (f, kind))
        own = {}
        for line, kind, name in q.sets:
            if name.startswith("+"):
                n = name[1:]
                own.setdefault(kind, set()).update((n, "on%sChanged" % (n[0].upper() + n[1:])))
        for line, kind, name in q.sets:
            if name.startswith("+") or name == "id":
                continue
            count += 1
            kind, _, group = kind.partition("/")
            full = group + "." + name if group else name
            have = names(kind)
            if have is None or kind in ("PropertyChanges", "Connections"):  # these name what another object has
                continue
            first, _, rest = full.partition(".")
            if first[0].isupper():                                          # attached: Component.onCompleted
                ok = full in have or full in types["attached"]
            elif first in own.get(kind, ()) or first in (files[f].declared if kind == files[f].root else ()):
                ok = True
            else:
                ok = first in have and (not rest or full in have)
            if not ok:
                bad.append("%s.qml:%d: %s has no %s" % (f, line, kind, full))
    check("both units' Qt has every type and property that the screen sets (%d in %d files)" % (count, len(files)), count > 500 and not bad, "\n      ".join(bad))
    for f in sorted(os.listdir(folder)):
        if f.endswith((".qml", ".js")):
            text = open(os.path.join(folder, f), encoding="utf-8").read()
            plain = re.sub(TOKEN, lambda m: m.group() if m.group()[0] not in "\"'" and not m.group().startswith(("//", "/*")) else re.sub(r"[^\n]", " ", m.group()), text)
            new += ["%s:%d: %s" % (f, plain.count("\n", 0, m.start()) + 1, m.group()) for m in NEWER_JS.finditer(plain)]
            new += ["%s: import %s" % (f, i) for i in re.findall(r"^\s*import\s+(\S+ [\d.]+)", text, re.M) if i != "QtQuick 2.0"]
    check("no script or import that is newer than Qt 5.1", not new, "\n      ".join(new))


def screen_sizes():
    """The installation page counts a file only if its size matches the table built into the program."""
    pkg = os.path.join(HERE, "build", "pkg")
    with open(os.path.join(HERE, "build", "ihu", "unfinished.h")) as f:
        table = f.read().split("};", 1)[0]
    expected = {name.replace("\\\\", "\\"): int(size) for name, size in re.findall(r'\{L"([^"]+)", (\d+)\}', table)}
    actual = {}
    for folder, _, files in os.walk(os.path.join(pkg, "qml")):
        for name in files:
            if not name.startswith("."):
                path = os.path.join(folder, name)
                actual[os.path.relpath(path, pkg).replace("/", "\\")] = os.path.getsize(path)
    check("the installation page counts every screen file as packaged", actual and actual == expected,
          sorted(actual.items() ^ expected.items()))


def main():
    dlls, types = known()
    programs(dlls)
    screen(types)
    screen_sizes()
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
