"""The languages: what is found, what is chosen and kept, the user's own files, and files that are none."""
from harness import *


def run(certs):
    root, app = make_unit("unit", certs)
    data = os.path.join(app, "..", "data")
    ours, own, kept = os.path.join(app, "qml", "lang"), os.path.join(data, "lang"), os.path.join(data, "language")
    shutil.copytree(os.path.join(APP, "qml", "lang"), ours)
    real = json.load(open(os.path.join(ours, "pl.json"), encoding="utf-8"))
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
        now, there = begin()
        check("language: nothing chosen, that is the unit's own", now == "" and not os.path.exists(kept), now)
        check("language: those that come with Homebrew are found", there == {"de": "Deutsch", "ja": "日本語", "pl": "Polski", "ru": "Русский", "zh-Hans": "\u7b80\u4f53\u4e2d\u6587", "zh-Hant": "\u7e41\u9ad4\u4e2d\u6587"}, there)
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
        check("language: the choice of 1.7 goes on under the new name, and the old file is not listed", now == "zh-Hans" and sorted(there) == ["de", "ja", "pl", "ru", "zh-Hans", "zh-Hant"], (now, there))
        choose("pl")
        end()

        os.makedirs(own)
        for name, text in (("pl", '{"name": "Mine", "words": {"Apps": "Moje"}}'), ("nl", '{"name": "Nederlands", "words": {}}'), ("en", '{"name": "Other", "words": {}}'), ("fr", '{"name": "Fran'), ("it", '{"name": "Italiano"}'), ("es", ""), ("much-too-long-a-name", '{"name": "Long", "words": {}}'), ("n0", '{"name": "Digit", "words": {}}')):
            open(os.path.join(own, name + ".json"), "w").write(text)
        now, there = begin()
        check("language: the user's own file goes before ours, and files that are none are left out", there == {"de": "Deutsch", "ja": "日本語", "nl": "Nederlands", "pl": "Mine", "ru": "Русский", "zh-Hans": "\u7b80\u4f53\u4e2d\u6587", "zh-Hant": "\u7e41\u9ad4\u4e2d\u6587"}, there)
        check("language: with the user's words", now == "pl" and words("pl")["words"] == {"Apps": "Moje"}, now)
        choose("nl")
        end()
        os.remove(os.path.join(own, "nl.json"))
        check("language: a chosen one that is gone is not chosen any more", begin()[0] == "")
    finally:
        while running:
            end()
