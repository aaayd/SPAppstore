# Translating Homebrew

Homebrew is written in English, and comes with English only. Each other language is one file in another repository,
[SPAppstore_DataProvider](https://github.com/aaayd/SPAppstore_DataProvider): `languages/<code>.json`, such as `de-DE.json`. A new
language is a new file there. A text that a file does not have is shown in English, so a file that is not complete works too.

A unit downloads the file of a language when that is chosen, and keeps it: from then on it needs no connection. So a
translation can be corrected without a new version of Homebrew, and the app is some megabytes smaller.

Most translations are AI-generated drafts that no native speaker has reviewed yet: Albanian, Belarusian, Bosnian, Bulgarian,
Croatian, Czech, Danish, Dutch, Estonian, Finnish, French, Greek, Hungarian, Icelandic, Irish, Italian, Latvian, Macedonian,
Maltese, Norwegian, Portuguese, Romanian, Serbian, Slovak, Slovenian, Spanish, Swedish, Turkish and Ukrainian. Corrections are
welcome, especially for short button labels and warnings.

## Which language is shown

*Settings > Language* lists English, the languages that are on the unit, and below them those that can be downloaded, with
their size. One of those is downloaded when it is tapped (60 to 100 kB), and is the language of the screen as soon as it is there.

**Automatic** takes the language that the unit reports, if its file is on the unit, and English if not. If it is not, and
Homebrew knows the language, it asks once whether to download it, in that language. The page shows what the unit reports. Whether
that follows the language in the car's own menu is not known yet: if it does not, choose one by hand.

On the unit, in `HDD3\Qt\0x000000C1\data`: `language` is the choice, `languages` holds the files that were downloaded, and
`languages.json` the list as it was read last. When the list is read again (the page is opened) and a file that is on the
unit has changed in the repository, the new one is downloaded with it.

Where the list and the files come from is one line in `data-provider.txt`, next to `default-repos.txt`: a GitHub repository
as `user/repo` or `user/repo@branch`, or the web address of a folder. The list, `languages/index.json`, names each file with
its SHA-256, and Homebrew does not keep a file that is not the one listed.

A language that is chosen is kept in `data\language` and is there after every start, with or without a connection: its
file is on the unit. One that is chosen and cannot be downloaded, because the connection went or the car was switched
off, is noted in `data\language-wanted`. Homebrew tries again by itself, a few seconds later and then less and less often
(at most every five minutes), also after a new start, until it is there and becomes the language. Choosing something else
or calling the download off ends that. A chosen language whose file is gone or damaged is downloaded again the same way.

Through 1.7.66-test Homebrew included language files in `app\qml\lang`, and an update leaves those files there.
Homebrew keeps the language you chose. With **Automatic** it waits for the screen to tell it which one the unit uses,
even if the service restarts before you open Homebrew. If the unit reports a language and none of the files match,
the screen reports English. If the unit reports no language or the old files could not all be read, Homebrew
keeps them and tries again at a later start. At the next start it checks that the language named in
`data\languages-old` is available without the old folder before removing that folder. The choice stays **Automatic**.
On a direct update from 1.7, Homebrew can keep `zh-CN.json` as `zh-Hans.json` if the newer file is missing.

## The file

```json
{
 "id": "pl",
 "code": "pl-PL",
 "title": "Polski",
 "english": "Polish",
 "offer": "Wykryliśmy Twój język, ale pakiet językowy nie jest zainstalowany. Czy chcesz go zainstalować?",
 "plural": "pl",
 "words": {
  "Installed": "Zainstalowane",
  "Update %1?": "Zaktualizować %1?",
  "#1 apps": ["#1 aplikacja", "#1 aplikacje", "#1 aplikacji"],
  "Cannot reach %1 ($1).": "Brak połączenia z %1 ($1)."
 }
}
```

* `id`: what Homebrew calls the language, and what a unit keeps as the choice. `code`: language and country, which is the
  name of the file. `title`: what the language calls itself. `english`: its name in English.
* `offer`: the question whether the language is to be downloaded. It is asked before the file is there, so it is in
  Homebrew itself, for every language (`qml/Offers.js`).
* `words`: the English text, exactly as it is in the program, and its translation. A text of several sentences is looked for
  as a whole first and then sentence by sentence: one line for each sentence is enough.
* `#1` is a number. `%1` is something that stays as it is, like the name of an app. `$1` is a text that is translated itself.
  Each has to be in the translation too; the order is free.
* `plural`: the rule for words that change with the number, whose translation is then a list. Without it there are two forms: for 1,
  and for all others. A language that needs more says which number goes with which form: a regular expression for each form but the
  last, which is for all numbers that fit none. Lithuanian has `["(^|[^1])1$", "(^|[^1])[2-9]$"]`: 1 and 21 but not 11, then 2-9 and
  22-29, then 10-20 and 30. `"pl"` and `"ru"` are two such rules that Homebrew knows by name.
* `join`: what goes between two sentences, `""` for Chinese. Without it: a space.

## What is missing

```sh
python tools/translations.py
```

lists the texts that a language lacks, with the place in the source, and says if a file is broken: other placeholders than in the
English text, or the wrong number of forms. It reads the files from a checkout of the data provider next to this repository
(or the folder that `SPAPPSTORE_DATA` names). Each build runs it, and fails only for a broken file. For missing
texts a pull request gets a warning, with the list in the summary of the run. After a push to main the
[Translations](../.github/workflows/translations.yml) workflow writes what is missing into an issue, **Texts without a
translation**, and closes it when all is there.

It finds texts by what stands in quotes in the source, which is a good guess. One that is never drawn goes into
`tools/not-translated.txt`.

In the data provider, `python tools/check.py` checks the files too and writes the list anew: run it after every change there,
and commit the list with it.

## What is in Homebrew itself

Two things have to be there without a download, in every language: the question above, and the texts of the page for an
installation that was interrupted. `python tools/translations.py --bundle` writes both from the files of the data provider,
into `qml/Offers.js` and `view/unfinished-words.json`. Run it after a new language or a change to those texts, and commit them.

## Whether it has room

```sh
python tests/screen.py pictures room
```

goes through the pages with little room in each language, and lists the texts that are cut off or run into the next one, with a
picture of each such page in the folder `pictures`. It needs PySide6 and takes 70 to 90 seconds. The fonts are those of the PC, so a
text that just fits may still be too long on the unit.

## Trying it, or a language of your own

A file `<id>.json` in `HDD3\Qt\0x000000C1\data\lang` on the unit is found at the next start, such as `de.json`. It takes the
place of the one with the same id, and neither updates of Homebrew nor downloads touch it. `title` (or `name`, as before)
and `words` are all it needs.

On a PC, `python tools/preview.py` downloads from the repository as a unit does; with `--demo` the PC plays the repository
with the files of the checkout, so a change can be seen before it is published. `--speaks pl_PL` makes the preview a unit
that reports this language.

## For those who change the program

Write texts in English, and put `tr()` around them where they are drawn: `text: tr("Installed")`. It is in `qml/Store.qml`. Do not
give it names of apps or what their authors wrote.

What stays English: notifications, logs, the Logs page and the page for recovery.

The page for an installation that was interrupted (`view/unfinished.qml`) is inside the program. The build puts the translations of
its texts there, from `view/unfinished-words.json` (see above). It is shown in the unit's language: the choice in the settings is
not known to it.
