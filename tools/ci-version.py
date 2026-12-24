#!/usr/bin/env python3
"""SPAppstore - the version of an automatic build (.github/workflows/build.yml).

  python tools/ci-version.py <build number>

app.conf holds the version that the builds count on from. Build number 12 of 1.0.0 (Version 1000) is 1.0.12, with
Version 1012 and the USB version letters 12 after FIRST. It writes the first two into app.conf (not committed) and
prints all three, also to $GITHUB_OUTPUT. GitHub's build number only ever goes up, so no version comes twice."""
import os
import re
import sys

CONF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.conf")
FIRST = "BH"                        # the last letters used by hand


def letters(n):
    i = (ord(FIRST[0]) - 65) * 26 + ord(FIRST[1]) - 65 + n
    if i >= 26 * 26:
        sys.exit("the version letters are used up (ZZ): tools/ci-version.py needs another scheme")
    return chr(65 + i // 26) + chr(65 + i % 26)


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) < 1:
        sys.exit(__doc__)
    n = int(sys.argv[1])
    with open(CONF, encoding="utf-8", newline="") as f:
        text = f.read()
    code = re.search(r"(?m)^Version\s*=\s*(\d+)", text)
    name = re.search(r"(?m)^VersionName\s*=\s*(\d+)\.(\d+)\.(\d+)", text)
    if not code or not name:
        sys.exit("app.conf needs Version = <number> and VersionName = <a.b.c>")
    out = {"name": "%s.%s.%d" % (name.group(1), name.group(2), int(name.group(3)) + n),
           "code": str(int(code.group(1)) + n), "letters": letters(n)}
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
