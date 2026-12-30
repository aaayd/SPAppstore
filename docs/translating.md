# Translating Homebrew

Homebrew is written in English. Each other language is one file, `qml/lang/<id>.json`: `de.json`, `ja.json`, `pl.json`, `ru.json`,
`zh-Hans.json`, `zh-Hant.json`. A text that a file does not have is shown in English, so a file that is not complete works too.

## Which language is shown

*Settings > Language*. **Automatic** takes the language that the unit reports, if there is a file for it, and English if not.
The page shows what the unit reports. Whether that follows the language in the car's own menu is not known yet: if it does not,
choose one by hand. The choice is one small file on the unit, `data\language`.

## The file

```json
{
 "name": "Polski",
 "plural": "pl",
 "words": {
  "Installed": "Zainstalowane",
  "Update %1?": "Zaktualizować %1?",
  "#1 apps": ["#1 aplikacja", "#1 aplikacje", "#1 aplikacji"],
  "Cannot reach %1 ($1).": "Brak połączenia z %1 ($1)."
 }
}
```

* `name`: what the language calls itself.
* `words`: the English text, exactly as it is in the program, and its translation. A text of several sentences is looked for
  as a whole first and then sentence by sentence: one line for each sentence is enough.
* `#1` is a number. `%1` is something that stays as it is, like the name of an app. `$1` is a text that is translated itself.
  Each has to be in the translation too; the order is free.
* `plural`: the rule for words that change with the number. The translation is then a list: `pl` has three forms (1, 2-4, 5 and
  more), and so has `ru`, where 21 goes with 1. Without a rule there are two, for 1 and for all others. Another rule is a line
  in `form()` in `qml/Words.js`, and one in `FORMS` in `tools/translations.py`.
* `join`: what goes between two sentences, `""` for Chinese. Without it: a space.

## What is missing

```sh
python tools/translations.py
```

lists the texts that a language lacks, with the place in the source, and says if a file is broken: other placeholders than in the
English text, or the wrong number of forms. Each build runs it, and fails only for a broken file. After a push to main the
[Translations](../.github/workflows/translations.yml) workflow writes what is missing into an issue, **Texts without a
translation**, and closes it when all is there.

It finds texts by what stands in quotes in the source, which is a good guess. One that is never drawn goes into
`tools/not-translated.txt`.

## Whether it has room

```sh
python tests/screen.py pictures room
```

goes through the pages with little room in each language, and lists the texts that are cut off or run into the next one, with a
picture of each such page in the folder `pictures`. It needs PySide6 and takes 70 to 90 seconds. The fonts are those of the PC, so a
text that just fits may still be too long on the unit.

## Trying it, or a language of your own

A file in `HDD3\Qt\0x000000C1\data\lang` on the unit is found at the next start. It takes the place of the one with the same
name, and updates of Homebrew leave it alone.

## For those who change the program

Write texts in English, and put `tr()` around them where they are drawn: `text: tr("Installed")`. It is in `qml/Store.qml`. Do not
give it names of apps or what their authors wrote.

What stays English: notifications, logs, the Logs page and the page for recovery.

The page for an installation that was interrupted (`view/unfinished.qml`) is inside the program. The build puts the translations of its texts there, from the same
files, so a new language needs nothing more. It is shown in the unit's language: the choice in the settings is not known to it.
