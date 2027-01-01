#!/usr/bin/env python3
"""SPAppstore - are the language files sound, and which texts have no translation yet? See docs/translating.md.
The files are in the data provider, which has to be checked out on this PC (tools/dataprovider.py).

  python tools/translations.py            what is missing; ends with an error only if a file is broken
  python tools/translations.py --issue F  also writes it to F, as the text of an issue; F is empty if nothing is missing
  python tools/translations.py --bundle   writes the few texts that are in Homebrew itself for every language, from those files:
                                          qml/Offers.js (the question whether the unit's language is to be downloaded) and
                                          view/unfinished-words.json (the page for an installation that was interrupted)

On GitHub what is missing is also a warning on the pull request, with the list on the page of the run. It does not stop anything.

The texts are looked for in the source: all that is in quotes and reads like words. So this is a good guess and no proof.
What is never drawn, or stays English, is in tools/not-translated.txt."""
import glob
import json
import os
import re
import sys

import dataprovider

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = re.compile(r"[#%$]\d")
FORMS = {"pl": 3, "ru": 3}                            # how many forms of a word there are for a number: form() in Words.js. A file can also have a rule of its own
SKIP = ("Rescue.qml", "Diagnostics.qml", "notify.c")  # these stay English
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def languages():
    return dataprovider.languages()


def bundled(langs):
    """(the text of qml/Offers.js, the text of view/unfinished-words.json): what is in Homebrew itself of each language"""
    page = read(os.path.join(HERE, "view", "unfinished.qml"))
    offers = [{"id": name, "name": lang["title"], "text": lang["offer"], "yes": lang["words"].get("Install", "Install"), "no": lang["words"].get("No", "No")}
              for name, lang in sorted(langs.items()) if lang.get("offer")]
    js = ("// SPAppstore - the one question that Homebrew can ask in every language without having its words: the unit speaks it, and\n"
          "// its file is not on the unit. Written by tools/translations.py --bundle from the files of the data provider: change it there.\n"
          ".pragma library\n\nvar list = [\n%s\n]\n" % ",\n".join("    " + json.dumps(o, ensure_ascii=False) for o in offers))
    words = {name: {k: v for k, v in lang["words"].items() if '"%s"' % k in page} for name, lang in sorted(langs.items())}
    return js, json.dumps(words, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


BUNDLE = (os.path.join(HERE, "qml", "Offers.js"), os.path.join(HERE, "view", "unfinished-words.json"))


def faults(name, lang):
    """what would be wrong on the screen"""
    bad = [] if lang.get("title") and isinstance(lang.get("words"), dict) else ["it needs a title and words"]
    rule = lang.get("plural", "")
    forms = len(rule) + 1 if isinstance(rule, list) else FORMS.get(rule, 2)
    if isinstance(rule, list):
        for r in rule:
            try:
                re.compile(r)
            except (re.error, TypeError):
                bad.append("%r in plural is no regular expression" % (r,))
    elif rule and rule not in FORMS:
        bad.append('there is no rule "%s" for plurals in Words.js' % rule)
    for key, to in lang.get("words", {}).items():
        marks = sorted(MARK.findall(key))
        if len(marks) != len(set(marks)):
            bad.append("%r: a placeholder is there twice" % key)
        if isinstance(to, list):
            if len(to) != forms or "#1" not in marks:
                bad.append("%r: needs a number and %d forms" % (key, forms))
        for text in to if isinstance(to, list) else [to]:
            if not isinstance(text, str) or not text.strip():
                bad.append("%r: is empty" % key)
            elif sorted(set(MARK.findall(text))) != marks:
                bad.append("%r: has other placeholders than %r" % (text, key))
    return ["%s: %s" % (name, b) for b in bad]


def sentences(text):
    return [p.strip() for line in text.split("\n") for p in re.split(r'(?<=[.!?]) +(?=["A-Z0-9])', line) if p.strip()]


def unquoted(text):
    return text.replace("\\n", "\n").replace('\\"', '"').replace("\\r", "").replace("\\t", " ")


def without_notes(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    return re.sub(r"(^|\s)//[^\n]*", r"\1", text)


def drawn():
    """(file, line, text, piece): the texts of the source; piece: it is put together with others there"""
    for path in sorted(glob.glob(os.path.join(HERE, "qml", "*.qml")) + [os.path.join(HERE, "qml", "Phases.js"), os.path.join(HERE, "qml", "States.js"), os.path.join(HERE, "view", "unfinished.qml")] + glob.glob(os.path.join(HERE, "core", "store", "*.c")) + glob.glob(os.path.join(HERE, "core", "net", "*.c")) + glob.glob(os.path.join(HERE, "core", "util", "*.c"))):
        name = os.path.basename(path)
        if name in SKIP:
            continue
        for number, line in enumerate(without_notes(read(path)).split("\n"), 1):
            if re.match(r"\s*(import|#include)\b", line) or "pl_log(" in line or "record(" in line:
                continue
            for m in STRING.finditer(line):
                for text in sentences(unquoted(m.group(1))):
                    if name.endswith(".c"):
                        if re.match(r"(%s |[A-Z]).* .*[a-z.)?]$", text):
                            yield name, number, re.sub(r"(?<=[.!?]) ?%s$", "", text), False
                    elif re.match(r"[A-Z][a-z]+", text) or re.search(r"[a-z]{2,} [a-z]{2,}", text):
                        yield name, number, text, True


class Words:
    def __init__(self, keys):
        self.keys = keys
        self.all = "\n".join(keys)
        self.patterns = [re.compile("".join(r"\d+" if p[0] == "#" else ".+" if MARK.fullmatch(p) else re.escape(p) for p in re.split(r"([#%$]\d)", k) if p)) for k in keys if MARK.search(k) and len(MARK.sub("", k).strip(" :|()")) > 2]

    def has(self, text, piece):
        if text in self.keys or piece and text in self.all:
            return True
        filled = text.replace("%u", "7").replace("%d", "7").replace("%s", "x")
        return filled in self.keys or any(p.fullmatch(filled) for p in self.patterns)


def missing(lang, texts, others):
    """the texts of the source that this language lacks, and what other languages have and it does not"""
    words = Words(lang["words"])
    out = [(t, "%s:%d" % (f, n)) for f, n, t, piece in texts if not words.has(t, piece)]
    out += [(k, "in another language's file") for k in others if k not in lang["words"]]
    seen = {}
    for text, where in out:
        seen.setdefault(text, where)
    return sorted(seen.items(), key=lambda x: x[1])


def warn(lacking, every):
    """for GitHub: one warning, and each text once with the languages that lack it. lacking: {(text, where): [language]}"""
    if not lacking or not os.environ.get("GITHUB_STEP_SUMMARY"):
        return
    print("::warning title=Texts without a translation::%d texts are shown in English in some of the %d languages. The list is in the summary of this run, how to add them in docs/translating.md." % (len(lacking), len(every)))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8", newline="\n") as f:
        f.write("### Texts without a translation: %d\n\nThey are shown in English. How to add them: docs/translating.md.\n\n| Text | Where | Missing in |\n|---|---|---|\n" % len(lacking))
        for (text, where), names in sorted(lacking.items(), key=lambda x: (-len(x[1]), x[0][1]))[:200]:
            have = [n for n in every if n not in names]
            missing_in = "all" if not have else "all but " + ", ".join(have) if len(have) < len(names) else ", ".join(names)
            f.write("| `%s` | %s | %s |\n" % (text.replace("`", "'").replace("|", "\\|"), where, missing_in))
        if len(lacking) > 200:
            f.write("\n... and %d more\n" % (len(lacking) - 200))


def main():
    sys.stdout.reconfigure(encoding="utf-8")             # Windows would stop at the Chinese name of a language
    langs = languages()
    bad = [b for name, lang in langs.items() for b in faults(name, lang)]
    for b in bad:
        print("BROKEN  " + b)
    if bad:
        return 1
    if "--bundle" in sys.argv:
        for path, text in zip(BUNDLE, bundled(langs)):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("written: " + os.path.relpath(path, HERE))
        return 0
    for path, text in zip(BUNDLE, bundled(langs)):
        if not os.path.isfile(path) or read(path) != text:
            print("NOTE    %s is not what the data provider has now: python tools/translations.py --bundle" % os.path.relpath(path, HERE))
    not_these = {l for l in read(os.path.join(HERE, "tools", "not-translated.txt")).split("\n") if l and not l.startswith("# ")}
    texts = [t for t in drawn() if t[2] not in not_these]
    every = [k for lang in langs.values() for k in lang["words"]]
    parts, lacking = [], {}
    for name, lang in langs.items():
        lacks = missing(lang, texts, every)
        print("%s (%s): %d texts, %d missing" % (lang["title"], name, len(lang["words"]), len(lacks)))
        for text, where in lacks:
            print("  %s   [%s]" % (text, where))
            lacking.setdefault((text, where), []).append(name)
        if lacks:
            parts.append("### %s (`languages/%s.json`): %d\n\n" % (lang["title"], lang["code"], len(lacks)) +
                         "\n".join("- [ ] `%s` (%s)" % (text.replace("`", "'"), where) for text, where in lacks[:200]) + ("\n- ... and more" if len(lacks) > 200 else ""))
    warn(lacking, list(langs))
    if "--issue" in sys.argv:
        with open(sys.argv[sys.argv.index("--issue") + 1], "w", encoding="utf-8", newline="\n") as f:
            if parts:
                f.write("These texts are shown in English, because the language files in [SPAppstore_DataProvider](https://github.com/aaayd/SPAppstore_DataProvider) have no translation of them. How to add one: docs/translating.md.\n\n" + "\n\n".join(parts) +
                        "\n\nThis list is written by `.github/workflows/translations.yml` at each push to main, and the issue is closed when nothing is missing. "
                        "A text that is never shown belongs in `tools/not-translated.txt`.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
