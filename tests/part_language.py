"""The languages: the list of the data provider, what is downloaded, chosen and kept, a file that is not the one listed, one that changes
there, the user's own files, and those that Homebrew came with up to 1.7."""
from harness import *

PROVIDER = "aaayd/SPAppstore_DataProvider"


def run(certs):
    root, app = make_unit("unit", certs)
    data = os.path.join(app, "..", "data")
    loaded, own, kept, old = os.path.join(data, "languages"), os.path.join(data, "lang"), os.path.join(data, "language"), os.path.join(app, "qml", "lang")
    web = os.path.join(WORK, "web")
    there = os.path.join(web, *PROVIDER.split("/"), "HEAD", "languages")
    os.makedirs(there)
    open(os.path.join(app, "data-provider.txt"), "w").write("# where the languages come from\n%s\n" % PROVIDER)
    files = {"pl": ("pl-PL", "Polski", "Polish", {"Apps": "Aplikacje", "#1 apps": ["#1 aplikacja", "#1 aplikacje", "#1 aplikacji"]}),
             "de": ("de-DE", "Deutsch", "German", {"Apps": "Apps", "Installed": "Installiert"}),
             "zh-Hans": ("zh-CN", "简体中文", "Chinese (Simplified)", {"Apps": "应用"})}

    def publish(broken=()):
        """the files and their list; broken: the list names another file than the one that is there"""
        entries = [{"id": "en", "code": "en-GB", "title": "English", "english": "English", "file": "en-GB.json", "size": 2, "sha256": "0" * 64, "bundled": True},
                   {"id": "../x", "code": "xx-XX", "title": "No id", "english": "None", "file": "x.json", "size": 2, "sha256": "0" * 64},
                   {"id": "yy", "code": "yy-YY", "title": "Elsewhere", "english": "None", "file": "../../x.json", "size": 2, "sha256": "0" * 64}]
        for name, (code, title, english, words) in files.items():
            raw = json.dumps({"id": name, "code": code, "title": title, "english": english, "offer": "?", "words": words}, ensure_ascii=False).encode("utf-8")
            open(os.path.join(there, code + ".json"), "wb").write(raw)
            entries.append({"id": name, "code": code, "title": title, "english": english, "file": code + ".json", "size": len(raw), "sha256": hashlib.sha256(raw + (b"x" if name in broken else b"")).hexdigest()})
        json.dump({"format": 1, "languages": entries}, open(os.path.join(there, "index.json"), "w", encoding="utf-8"), ensure_ascii=False)

    def on_web(name):
        return json.load(open(os.path.join(there, files[name][0] + ".json"), encoding="utf-8"))

    publish()
    serve_repo(web, WEB_PORT, certs)
    running = []

    def begin():
        running.append(start_service(root, "--web", str(WEB_PORT)))
        s = state()
        return s["language"], {l["id"]: l["name"] for l in s["languages"]}

    def end():
        svc = running.pop()
        svc.terminate(); svc.wait()

    def packs():
        return asked("/api/state")["languagePacks"]

    def offered():
        return {l["id"]: l["here"] for l in packs()["list"]}

    def until(what, limit=30):
        end_at = time.time() + limit
        while time.time() < end_at:
            if what():
                return True
            time.sleep(0.1)
        return False

    def words(name):
        try:
            return api("/api/language?id=" + name)
        except urllib.error.HTTPError as e:
            return e.code

    def post(path):
        return api(path, post=True)

    def choose(name):
        return post("/api/language?id=" + name)["ok"]

    def look(again=False):
        post("/api/languages/look" + ("?again=1" if again else ""))
        return until(lambda: not packs()["loading"])
    try:
        now, here = begin()
        p = packs()
        check("language: nothing chosen, that is the unit's own, and only English is there", now == "" and not os.path.exists(kept) and here == {}, (now, here))
        check("language: others can be downloaded, and the list is not read before somebody asks", p["can"] and not p["read"] and p["list"] == [] and p["ask"], p)
        os.rename(os.path.join(there, "index.json"), os.path.join(there, "gone.json"))
        check("language: one is asked for, and the list cannot be read: that is said, and it is not tried for ever", post("/api/language/get?id=pl")["ok"] and until(lambda: packs()["failed"] == "pl") and
              packs()["error"] != "" and packs()["getting"] == "" and not packs()["loading"] and not packs()["read"], packs())
        os.rename(os.path.join(there, "gone.json"), os.path.join(there, "index.json"))
        check("language: one that is not known", words("pl") == 404 and words("..%5C..%5Cdata") == 404 and not choose("xx") and not choose("..%5Cx"))
        check("language: the list is read", look() and packs()["read"] and offered() == {"pl": False, "de": False, "zh-Hans": False} and packs()["listError"] == "", packs())
        p = {l["id"]: l for l in packs()["list"]}["zh-Hans"]
        check("language: with what each one is called, and how large it is", p["name"] == "简体中文" and p["code"] == "zh-CN" and p["english"] == "Chinese (Simplified)" and p["size"] == os.path.getsize(os.path.join(there, "zh-CN.json")), p)
        check("language: it is not here until it is chosen", words("pl") == 404 and state()["languages"] == [] and not os.path.exists(loaded))
        check("language: one is chosen, and downloaded for that", choose("pl") and until(lambda: state()["language"] == "pl") and open(kept).read() == "pl" and
              json.load(open(os.path.join(loaded, "pl.json"), encoding="utf-8")) == on_web("pl") and offered()["pl"] and packs()["getting"] == "" and packs()["failed"] == "", packs())
        check("language: its words come as they are in the file", words("pl") == on_web("pl") and [l["name"] for l in state()["languages"]] == ["Polski"])
        r = post("/api/language/get?id=a%22b")
        check("language: a name that is none is refused, and the state can still be read", not r["ok"] and state()["languagePacks"]["getting"] == "", r)
        check("language: one is downloaded, and the choice stays", post("/api/language/get?id=zh-Hans")["ok"] and until(lambda: offered()["zh-Hans"]) and state()["language"] == "pl" and words("zh-Hans") == on_web("zh-Hans"))
        before = len(Handler.asked)
        check("language: one that is here is chosen at once, and not downloaded again", choose("zh-Hans") and state()["language"] == "zh-Hans" and len(Handler.asked) == before, Handler.asked[before:])
        end()
        now, here = begin()
        check("language: the choice is kept, and the list is there without reading it", now == "zh-Hans" and here == {"pl": "Polski", "zh-Hans": "简体中文"} and offered() == {"pl": True, "de": False, "zh-Hans": True} and not packs()["read"], (now, here, packs()))
        check("language: English can be chosen, whatever the unit speaks", choose("en") and state()["language"] == "en")
        end()
        check("language: that is kept too", begin()[0] == "en")
        check("language: back to the unit's", choose("") and state()["language"] == "" and not os.path.exists(kept))

        publish(broken=["de"])                           # the list names another file than the one that is there
        look(True)
        check("language: a file that is not the one listed is not kept, and the choice stays", choose("de") and until(lambda: packs()["failed"] == "de") and packs()["error"] != "" and state()["language"] == "" and
              not os.path.exists(os.path.join(loaded, "de.json")) and words("de") == 404, packs())
        publish()
        look(True)
        check("language: and it comes when it is tried again", choose("de") and until(lambda: state()["language"] == "de") and packs()["failed"] == "" and words("de") == on_web("de"), packs())

        # a language that is chosen while the connection is gone, or just before the car is switched off, is not forgotten
        choose("")
        os.remove(os.path.join(loaded, "de.json"))
        wanted = os.path.join(data, "language-wanted")
        end()
        begin()
        look()
        os.rename(os.path.join(there, "de-DE.json"), os.path.join(there, "away.json"))
        check("language: one is chosen and cannot be downloaded: that is said, the choice is as it was, and it stays wanted", choose("de") and until(lambda: packs()["failed"] == "de") and state()["language"] == "" and
              packs()["wanted"] == "de" and open(wanted).read() == "de", packs())
        os.rename(os.path.join(there, "away.json"), os.path.join(there, "de-DE.json"))
        check("language: it comes by itself when that works again, and is the language then", until(lambda: state()["language"] == "de", 40) and open(kept).read() == "de" and words("de") == on_web("de") and
              packs()["wanted"] == "" and packs()["failed"] == "" and not os.path.exists(wanted), packs())
        choose("")
        os.remove(os.path.join(loaded, "de.json"))
        end()
        begin()
        look()
        os.rename(os.path.join(there, "de-DE.json"), os.path.join(there, "away.json"))
        check("language: chosen again without a connection", choose("de") and until(lambda: packs()["failed"] == "de") and packs()["wanted"] == "de", packs())
        end()                                            # the car is switched off
        os.rename(os.path.join(there, "away.json"), os.path.join(there, "de-DE.json"))
        now, here = begin()
        check("language: after a new start it is still wanted, and not yet the language", now == "" and packs()["wanted"] == "de" and "de" not in here, (now, here))
        post("/api/shown")
        check("language: and it comes once the screen is there", until(lambda: state()["language"] == "de", 40) and not os.path.exists(wanted) and words("de") == on_web("de"), packs())
        os.rename(os.path.join(there, "de-DE.json"), os.path.join(there, "away.json"))
        choose(""); os.remove(os.path.join(loaded, "de.json"))
        end()
        begin()
        check("language: something else is chosen in the meantime: it is not wanted any more", choose("de") and until(lambda: packs()["failed"] == "de") and packs()["wanted"] == "de" and choose("en") and
              packs()["wanted"] == "" and not os.path.exists(wanted) and state()["language"] == "en", packs())
        check("language: and calling it off ends it too", choose("de") and until(lambda: packs()["failed"] == "de") and packs()["wanted"] == "de" and post("/api/language/cancel")["ok"] and
              packs()["wanted"] == "" and not os.path.exists(wanted), packs())
        os.rename(os.path.join(there, "away.json"), os.path.join(there, "de-DE.json"))
        time.sleep(4)
        check("language: nothing comes after that", state()["language"] == "en" and not os.path.exists(os.path.join(loaded, "de.json")))
        choose("de")
        check("language: the chosen one whose file is damaged, as after a power cut, is downloaded again", until(lambda: state()["language"] == "de"))
        end()
        open(os.path.join(loaded, "de.json"), "w").write('{"name": "Deu')
        now, here = begin()
        check("language: it is not there at the start", now == "" and "de" not in here and packs()["wanted"] == "de", (now, here))
        post("/api/shown")
        check("language: and is the language again by itself", until(lambda: state()["language"] == "de", 40) and words("de") == on_web("de") and open(kept).read() == "de", packs())

        choose("")
        os.remove(os.path.join(loaded, "de.json"))       # once more, with a server that takes its time
        end()
        begin()
        look()
        Handler.hold_part = "de-DE.json"
        Handler.hold.set()
        check("language: while one is downloaded the state says so", choose("de") and until(lambda: packs()["getting"] == "de" and not packs()["waiting"]) and packs()["total"] == os.path.getsize(os.path.join(there, "de-DE.json")) and packs()["done"] == 0, packs())
        check("language: it can be called off: nothing is kept, nothing is chosen, and that is no failure", post("/api/language/cancel")["ok"] and until(lambda: packs()["getting"] == "") and packs()["failed"] == "" and state()["language"] == "" and
              not os.path.exists(os.path.join(loaded, "de.json")), packs())
        Handler.hold.clear()
        Handler.hold_part = ".zip"
        check("language: and downloaded after all", choose("de") and until(lambda: state()["language"] == "de") and packs()["done"] == 0 and packs()["total"] == 0 and words("de") == on_web("de"), packs())
        rev = {l["id"]: l["rev"] for l in state()["languages"]}
        files["de"][3]["Installed"] = "Vorhanden"        # a translation is changed: the unit takes the new file when it reads the list
        publish()
        look(True)
        check("language: one that has changed is downloaded anew with the list", until(lambda: words("de") == on_web("de")) and on_web("de")["words"]["Installed"] == "Vorhanden" and
              {l["id"]: l["rev"] for l in state()["languages"]}["de"] != rev["de"] and {l["id"]: l["rev"] for l in state()["languages"]}["pl"] == rev["pl"], state()["languages"])
        check("language: the unit's language is offered once", packs()["ask"] and post("/api/language/no")["ok"] and not packs()["ask"])
        choose("pl")
        end()

        os.makedirs(own)
        for name, text in (("pl", '{"name": "Mine", "words": {"Apps": "Moje"}}'), ("eo", '{"title": "Esperanto", "words": {}}'), ("en", '{"name": "Other", "words": {}}'), ("xx", '{"name": "Fran'), ("it", '{"name": "Italiano"}'), ("zz", ""), ("much-too-long-a-name", '{"name": "Long", "words": {}}'), ("n0", '{"name": "Digit", "words": {}}')):
            open(os.path.join(own, name + ".json"), "w").write(text)
        now, here = begin()
        check("language: the user's own file goes before ours, and files that are none are left out", here == {"pl": "Mine", "eo": "Esperanto", "de": "Deutsch", "zh-Hans": "简体中文"}, here)
        check("language: with the user's words, and the no is kept", now == "pl" and words("pl")["words"] == {"Apps": "Moje"} and not packs()["ask"], now)
        check("language: the user's own language can be chosen", choose("eo") and state()["language"] == "eo")
        end()
        os.remove(os.path.join(own, "eo.json"))
        check("language: a chosen one that is gone is not chosen any more", begin()[0] == "")
        end()

        # an update from 1.7, which had all languages in its own folder, and Simplified Chinese as zh-CN: the update leaves the files there
        shutil.rmtree(own); shutil.rmtree(loaded)
        os.remove(os.path.join(data, "languages.json"))
        os.makedirs(old)
        for name, title in (("zh-Hans", "简体中文"), ("zh-CN", "简体中文"), ("fr", "Français"), ("sv", "Svenska")):
            json.dump({"name": title, "words": {"Apps": name}}, open(os.path.join(old, name + ".json"), "w", encoding="utf-8"))
        open(kept, "w").write("zh-CN")
        now, here = begin()
        check("language: the choice of 1.7 goes on under the new name, and its file is taken over", now == "zh-Hans" and here == {"zh-Hans": "简体中文", "fr": "Français", "sv": "Svenska"} and
              os.path.isfile(os.path.join(loaded, "zh-Hans.json")) and words("zh-Hans")["words"] == {"Apps": "zh-Hans"}, (now, here))
        check("language: another one of them is taken over when the screen uses it", not os.path.exists(os.path.join(loaded, "fr.json")) and words("fr")["words"] == {"Apps": "fr"} and os.path.isfile(os.path.join(loaded, "fr.json")))
        end()
        now, here = begin()
        check("language: at the next start the files of 1.7 are gone, and those that were used are not", not os.path.exists(old) and now == "zh-Hans" and here == {"zh-Hans": "简体中文", "fr": "Français"} and words("sv") == 404, (now, here))
        check("language: the rest can be downloaded", look() and offered() == {"pl": False, "de": False, "zh-Hans": True}, packs())
        end()

        os.remove(os.path.join(app, "data-provider.txt"))
        now, here = begin()
        p = packs()
        check("language: without a provider there are those that are here, and no more", not p["can"] and now == "zh-Hans" and "fr" in here and not post("/api/languages/look")["ok"] and not choose("nl"), p)
        end()

        # A USB update can start the service several times before the screen first tells it the unit's language.
        os.remove(kept)
        shutil.rmtree(loaded)
        os.makedirs(old)
        for name in ("zh-Hant", "sv"):
            json.dump({"name": name, "words": {"Apps": name}}, open(os.path.join(old, name + ".json"), "w"))
        both = {"zh-Hant": "zh-Hant", "sv": "sv"}
        begin()
        end()
        now, here = begin()
        check("language: Automatic still has the old files after a start without the screen", now == "" and here == both, here)
        post("/api/shown")                             # an older screen cannot say which one it uses
        post("/api/shown?language=unknown")
        marker = os.path.join(data, "languages-old")
        check("language: no cleanup until the screen identifies a language that is here", not os.path.exists(marker))
        end()
        # An earlier beta wrote this even when the screen had never come up.
        open(marker, "w").write("1")
        now, here = begin()
        check("language: the old start marker alone does not mean a file was saved", now == "" and here == both, here)
        end()
        open(kept, "w").write("x" * 20)              # an unreadable manual choice is not Automatic
        open(marker, "w").write("en")
        now, here = begin()
        check("language: an unreadable choice cannot confirm the previous marker", here == both and not os.path.exists(marker), here)
        end()
        os.remove(kept)
        begin()
        open(loaded, "w").close()                      # the folder for the copy cannot be made
        post("/api/shown?language=zh-Hant")
        check("language: a failed copy leaves the originals alone", not os.path.exists(marker) and words("zh-Hant")["name"] == "zh-Hant")
        end()
        os.remove(loaded)
        now, here = begin()
        check("language: the next start can try again", now == "" and here == both, here)
        post("/api/shown?language=zh-Hant")
        check("language: the marker records the file that was saved", os.path.isfile(marker) and open(marker).read() == "zh-Hant")
        end()
        if os.path.isfile(os.path.join(loaded, "zh-Hant.json")):
            open(os.path.join(loaded, "zh-Hant.json"), "w").write("{")
        now, here = begin()
        check("language: check the copy again before deleting the originals", here == both and not os.path.exists(marker), here)
        post("/api/shown?language=zh-Hant")            # the service can stop before the screen asks for the words
        end()
        now, here = begin()
        check("language: the automatic choice survives offline without becoming a manual choice",
              now == "" and here == {"zh-Hant": "zh-Hant"} and not os.path.exists(old) and not os.path.exists(kept) and
              words("zh-Hant") == {"name": "zh-Hant", "words": {"Apps": "zh-Hant"}}, (now, here))
        end()
        os.makedirs(old, exist_ok=True)
        json.dump({"name": "sv", "words": {}}, open(os.path.join(old, "sv.json"), "w"))
        open(kept, "w").write("en")
        begin()
        check("language: switching back to Automatic cancels cleanup for the manual choice", choose("") and not os.path.exists(marker))
        end()
        now, here = begin()
        check("language: Automatic can still find the unit's language", now == "" and here == both, here)
        end()
        # English is also the fallback when an old file temporarily cannot be read.
        swedish = os.path.join(old, "sv.json")
        open(swedish, "w").write("{")
        now, here = begin()
        post("/api/shown?language=en")
        check("language: an incomplete list cannot confirm the English fallback",
              now == "" and "sv" not in here and not os.path.exists(marker), here)
        end()
        json.dump({"name": "sv", "words": {}}, open(swedish, "w"))
        now, here = begin()
        check("language: a later start can read the missing language again", now == "" and here == both, here)
        post("/api/shown?language=en")
        end()
        now, here = begin()
        check("language: automatic English also releases the old folder", now == "" and not os.path.exists(old) and "sv" not in here, here)
        end()

        # A direct update from 1.7 has neither a download nor a newer file under the new name.
        os.makedirs(old)
        json.dump({"name": "Chinese", "words": {"Apps": "old"}}, open(os.path.join(old, "zh-CN.json"), "w"))
        open(kept, "w").write("zh-CN")
        now, here = begin()
        check("language: a direct update from 1.7 keeps the only Simplified Chinese file as zh-Hans",
              now == "zh-Hans" and "zh-CN" not in here and words("zh-Hans")["words"]["Apps"] == "old", (now, here))
        end()
        now, here = begin()
        check("language: that file also survives cleanup offline", now == "zh-Hans" and not os.path.exists(old) and
              words("zh-Hans")["words"]["Apps"] == "old", (now, here))
    finally:
        while running:
            end()
