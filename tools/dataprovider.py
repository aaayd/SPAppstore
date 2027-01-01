"""SPAppstore - where the tools and tests find the languages: they are not in this repository, but in the data provider that
Homebrew downloads them from (data-provider.txt), checked out on this PC.

The folder is the one that SPAPPSTORE_DATA names, or SPAppstore_DataProvider next to this repository:

  git clone https://github.com/aaayd/SPAppstore_DataProvider ../SPAppstore_DataProvider"""
import json
import os
import sys

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def folder():
    path = os.environ.get("SPAPPSTORE_DATA") or os.path.join(os.path.dirname(APP), "SPAppstore_DataProvider")
    if not os.path.isfile(os.path.join(path, "languages", "index.json")):
        sys.exit("the languages are not here: check out the data provider next to this repository, or set SPAPPSTORE_DATA\n"
                 "  git clone https://github.com/aaayd/SPAppstore_DataProvider " + os.path.join(os.path.dirname(APP), "SPAppstore_DataProvider"))
    return os.path.abspath(path)


def files():
    """{id: the path of its file}, without English, which is in the program"""
    with open(os.path.join(folder(), "languages", "index.json"), encoding="utf-8") as f:
        return {e["id"]: os.path.join(folder(), "languages", e["file"]) for e in json.load(f)["languages"] if not e.get("bundled")}


def languages():
    """{id: what its file holds}"""
    out = {}
    for name, path in sorted(files().items()):
        with open(path, encoding="utf-8") as f:
            out[name] = json.load(f)
    return out


def english():
    """the file of English: it has no words, but the question that is asked of each language"""
    with open(os.path.join(folder(), "languages", "en-GB.json"), encoding="utf-8") as f:
        return json.load(f)
