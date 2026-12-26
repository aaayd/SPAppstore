#!/usr/bin/env python3
"""SPAppstore - the version of an automatic build (.github/workflows/build.yml).

  python tools/ci-version.py <build number> [branch]

app.conf holds a version, say 1.1.0 (Version 1100), and BASE_BUILD below the number of the build that gets exactly
that. Every later build is one higher: 1.1.1 (1101), 1.1.2 ... on main, 1.1.1-<name> on the branch beta/<name>. The USB
version letters are as many after FIRST as the build number says. This writes the version into app.conf (not committed)
and prints it with the letters and the beta it belongs to (none: a release), also to $GITHUB_OUTPUT. GitHub's build
number only ever goes up, so no version and no letters come twice."""
import os
import re
import sys

CONF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.conf")
FIRST = "BM"                        # the last letters used by hand: never change this
RESCUE_BUILD = 7                    # it would have got BT, which Homebrew_rescue.vbf has: one letter further from here on
BASE_BUILD = 12                     # the build that gets the version in app.conf as it is


def letters(n):
    i = (ord(FIRST[0]) - 65) * 26 + ord(FIRST[1]) - 65 + n + (n >= RESCUE_BUILD)
    if i >= 26 * 26:
        sys.exit("the version letters are used up (ZZ): tools/ci-version.py needs another scheme")
    return chr(65 + i // 26) + chr(65 + i % 26)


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
           "code": str(int(code.group(1)) + step), "letters": letters(n), "beta": beta}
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
