#!/usr/bin/env python3
"""SPAppstore - the version of an automatic build (.github/workflows/build.yml).

  python tools/ci-version.py <build number> [branch]

app.conf holds a version, say 1.1.0 (Version 1100), and BASE_BUILD below the number of the build that gets exactly
that. Every later build is one higher: 1.1.1 (1101), 1.1.2 ... on main, 1.1.1-<name> on the branch beta/<name>. The USB
version letters are as many after FIRST as the build number says, not counting those in RESERVED; from build TWO on each build
takes two, one for Homebrew and the next for its rescue file. The update file has those of the rescue file of the build before:
earlier than Homebrew's own, as a car that was given the update file by mistake would refuse the full one with the same letters. This writes the version into app.conf (not committed)
and prints it with the letters and the beta it belongs to (none: a release), also to $GITHUB_OUTPUT. GitHub's build
number only ever goes up, so no version and no letters come twice."""
import os
import re
import sys

CONF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.conf")
FIRST = "BM"                        # the last letters used by hand: never change this
# Letters after FIRST that other files with the same part number (31667039) have. A unit refuses the letters it was given last,
# whichever app they came with. Builds skip these. Only ever add letters that no build has had yet: the later ones move up.
RESERVED = {"BT": "Homebrew_rescue.vbf", "CC": "a test build made by hand", "CD": "FileExport PRO 1.0.13", "CF": "SensusMirror 0.1.1-beta",
            "CG": "1.1.6-test-early", "CH": "1.1.7-test-early", "CJ": "RemoteLogger 0.1.2-beta", "CL": "Memory Check 0.1.0", "CM": "Android Auto+ 1.0.1-beta",
            "CR": "Lichess 0.1.4-beta", "CT": "Lichess 0.1.5", "CU": "Lichess 1.0.0", "DA": "Android Auto+ 1.12.0", "DB": "Android Auto+ 1.13.0-beta",
            "DC": "Android Auto+ 2.0.0", "DK": "Android Auto+ 3.0.0", "DL": "Android Auto+ 3.1.0", "DP": "Android Auto+ 3.5.0-beta",
            "DT": "Android Auto+ 3.8.0-beta", "EC": "Android Auto+ 3.11.0-beta"}
BASE_BUILD = 59                     # the build that gets the version in app.conf as it is
TWO = 32                            # the first build whose rescue file has letters of its own, before it was always BT: never change this


def letters(n, rescue=0):
    if rescue and n < TWO:
        return "BT"
    n += max(0, n - TWO) + rescue
    first = (ord(FIRST[0]) - 65) * 26 + ord(FIRST[1]) - 65
    free = [x for x in (chr(65 + i // 26) + chr(65 + i % 26) for i in range(first + 1, 26 * 26)) if x not in RESERVED]
    if n > len(free):
        sys.exit("the version letters are used up (ZZ): tools/ci-version.py needs another scheme")
    return free[n - 1]


def main():
    if len(sys.argv) not in (2, 3) or not sys.argv[1].isdigit() or int(sys.argv[1]) < 1:
        sys.exit(__doc__)
    n = int(sys.argv[1])
    branch = sys.argv[2] if len(sys.argv) > 2 else "main"
    beta = branch[5:] if branch.startswith("beta/") else ""
    if branch.startswith("beta/") and (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,13}", beta) or beta == "main"):
        sys.exit("a beta branch is beta/<name>, where the name is up to 14 of a-z, 0-9 and -, and not main")
    with open(CONF, encoding="utf-8", newline="") as f:
        text = f.read()
    code = re.search(r"(?m)^Version\s*=\s*(\d+)", text)
    name = re.search(r"(?m)^VersionName\s*=\s*(\d+)\.(\d+)\.(\d+)", text)
    if not code or not name:
        sys.exit("app.conf needs Version = <number> and VersionName = <a.b.c>")
    step = n - BASE_BUILD
    if step < 0:
        sys.exit("build %d comes before BASE_BUILD (%d) in tools/ci-version.py" % (n, BASE_BUILD))
    out = {"name": "%s.%s.%d" % (name.group(1), name.group(2), int(name.group(3)) + step) + ("-" + beta if beta else ""),
           "code": str(int(code.group(1)) + step), "letters": letters(n), "rescue": letters(n, 1), "update": letters(n - 1, 1), "beta": beta}
    # the later one first, so that the other's place stays right
    for m, start, value in sorted(((code, code.start(1), out["code"]), (name, name.start(1), out["name"])), key=lambda x: -x[1]):
        text = text[:start] + value + text[m.end():]
    with open(CONF, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    lines = "".join("%s=%s\n" % kv for kv in out.items())
    print(lines, end="")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(lines)


if __name__ == "__main__":
    main()
