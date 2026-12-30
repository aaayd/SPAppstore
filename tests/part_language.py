"""The languages: what is found, what is chosen and kept, the user's own files, and files that are none."""
from harness import *


def run(certs):
    root, app = make_unit("unit", certs)
    data = os.path.join(app, "..", "data")
    ours, own, kept = os.path.join(app, "qml", "lang"), os.path.join(data, "lang"), os.path.join(data, "language")
    shutil.copytree(os.path.join(APP, "qml", "lang"), ours)
    real = json.load(open(os.path.join(ours, "pl.json"), encoding="utf-8"))
    bundled = {"de": "Deutsch", "es": "Español", "fr": "Français", "ja": "日本語", "nl": "Nederlands", "pl": "Polski",
               "ru": "Русский", "sv": "Svenska", "tr": "Türkçe", "zh-Hans": "简体中文", "zh-Hant": "繁體中文"}
    running = []

    def begin():
        running.append(start_service(root))
        s = state()
        return s["language"], {l["id"]: l["name"] for l in s["languages"]}

    def end():
        svc = running.pop()
        svc.terminate(); svc.wait()

    def words(name):
        try:
            return api("/api/language?id=" + name)
        except urllib.error.HTTPError as e:
            return e.code

    def choose(name):
        return api("/api/language?id=" + name, post=True)["ok"]
    try:
        folder = os.path.join(APP, "qml", "lang")              # a new language is a new file, and no change here
        bundled = {f[:-5]: json.load(open(os.path.join(folder, f), encoding="utf-8"))["name"] for f in os.listdir(folder)}
        now, there = begin()
        check("language: nothing chosen, that is the unit's own", now == "" and not os.path.exists(kept), now)
        check("language: those that come with Homebrew are found", there == bundled, there)
        check("language: its words come as they are in the file", words("pl") == real)
        check("language: one that is not there", words("xx") == 404 and words("..%5C..%5Cdata") == 404 and not choose("xx") and state()["language"] == "")
        check("language: one is chosen", choose("zh-Hans") and state()["language"] == "zh-Hans" and open(kept).read() == "zh-Hans")
        end()
        check("language: and it is kept", begin()[0] == "zh-Hans")
        check("language: English can be chosen, whatever the unit speaks", choose("en") and state()["language"] == "en")
        end()
        check("language: that is kept too", begin()[0] == "en")
        check("language: back to the unit's", choose("") and state()["language"] == "" and not os.path.exists(kept))
        choose("pl")
        end()

        # from 1.7, where Simplified Chinese was zh-CN: an update does not delete the file
        shutil.copy(os.path.join(ours, "zh-Hans.json"), os.path.join(ours, "zh-CN.json"))
        open(kept, "w").write("zh-CN")
        now, there = begin()
        check("language: the choice of 1.7 goes on under the new name, and the old file is not listed", now == "zh-Hans" and there == bundled, (now, there))
        choose("pl")
        end()

        os.makedirs(own)
        for name, text in (("pl", '{"name": "Mine", "words": {"Apps": "Moje"}}'), ("eo", '{"name": "Esperanto", "words": {}}'), ("en", '{"name": "Other", "words": {}}'), ("xx", '{"name": "Fran'), ("it", '{"name": "Italiano"}'), ("zz", ""), ("much-too-long-a-name", '{"name": "Long", "words": {}}'), ("n0", '{"name": "Digit", "words": {}}')):
            open(os.path.join(own, name + ".json"), "w").write(text)
        now, there = begin()
        check("language: the user's own file goes before ours, and files that are none are left out", there == dict(bundled, pl="Mine", eo="Esperanto"), there)
        check("language: with the user's words", now == "pl" and words("pl")["words"] == {"Apps": "Moje"}, now)
        check("language: the user's own language can be chosen", choose("eo") and state()["language"] == "eo")
        end()
        os.remove(os.path.join(own, "eo.json"))
        check("language: a chosen one that is gone is not chosen any more", begin()[0] == "")
    finally:
        while running:
            end()
