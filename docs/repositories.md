# Making a repository

A repository is a folder on any HTTPS web host. It holds one index file and the
apps it lists:

```
spappstore.json              the index the Store downloads
packages/<id>-<ver>.zip      one package per app: a zip, or a .vbf
images/<image>.png           pictures of apps, if you want to give any
```

There is no account, no sign-up and no approval. Anyone can publish one, and a
user can add any of them. `tools/repo-tool.py` makes and maintains the folder.
It needs only Python 3.9 or later.

## From nothing to published

```sh
python tools/repo-tool.py init  myrepo --name "My apps"
python tools/repo-tool.py add   myrepo path/to/app-folder --version 1.0.0 --summary "What it does" --author "Me"
python tools/repo-tool.py check myrepo      # index and every package, as the Store judges them
python tools/repo-tool.py test  myrepo      # the real Store service installs every app, on this PC
```

Then put the folder online. On GitHub:

```sh
cd myrepo
git init -b main && git add . && git commit -m "First app"
git remote add origin https://github.com/<user>/<repo>.git && git push -u origin main
```

The repository must be public: the Store has no way to log in. After the push,
check what users will get:

```sh
python tools/repo-tool.py check <user>/<repo>
```

That downloads the published index and every package and runs the same checks,
so it catches a file that did not upload or changed on the way.

## The order on the Apps tab

Updates come first, then what can be installed, then what is not for this IHU (if **Supported** is off), and what is installed
last. In each of these the apps are in the order of the repositories, and of the index in each.

## The same app in several repositories

What makes two entries the same app is the ID **and** the name (capitals do not matter). The Apps tab lists such an app once, with a small
button for its repositories:

* **Install** asks which repository it should come from. Those that are not for this IHU cannot be chosen.
* An installed app follows the repository it came from. A higher number in another one is **not** offered as an update, so nobody
  can take over your app by copying its ID and name.
* The small button moves it to another repository. That always asks first, and the app's saved data stays.
* If its own repository is no longer in the list, an update from another one can be offered, and that asks too.

Entries with the same ID and **different** names are different apps. Each has its own place in the list, the unit can only have
one of them, and Homebrew says so before it installs either. Choose an ID of your own to stay clear of that.

## Being found, or not

On the unit, **Repositories**, **Discover** lists public GitHub repositories with a `spappstore.json` at the top level. Yours
is among them by itself, some time after it is published. To keep it off that page, say so at the top of `spappstore.json`:

```json
{ "format": 1, "name": "My apps", "discoverable": false, "apps": [ ] }
```

* `true`, or no such line, means shown. Anything else than `true` means not shown.
* The file on the default branch counts. A change shows within minutes: Homebrew asks for the file itself each time the page is
  opened. Until it has, or without a connection, the page shows what it knew the last time.
* This only hides it from that page. **It is not private**: anyone who knows the address can still add it, and see it on GitHub.
  Homebrew cannot read a repository that is private on GitHub.
* Users can switch on **Add repositories automatically**. Then each one that page would show goes into their list by itself. A later
  `false` keeps it from being added to more lists, but does not take it out of those it is in.
* One without apps is not shown either, nor one whose file cannot be read at that moment.

At first the page leaves out what is in the user's list already; **All** shows those too. **Search** there looks for words in the name, the
address and the names of the apps, so give your apps names that say what they are. A touch on a repository lists its apps, up to 64 of them, each with its `summary`.

Three searches find them, none of which needs an account: [gitgrep.com](https://www.gitgrep.com) for the file itself, and GitHub's own for
`spappstore` and for `sensus ihu` in the name, description, topics and README. **To be found, have the word `spappstore` in one of those**: the README that
`repo-tool.py init` writes has it. Forks are left out, as they are mostly copies. One that is missing can be added by its address as ever.

## What users type

On the unit: **Repositories**, **Add repository**, then one of these. The Store
reads the repository at once and lists its apps.

| Typed | Read as |
|---|---|
| `user/repo` | that GitHub repository: the index on `main`, else on `master`, else on its default branch |
| `user/repo@branch` | another branch |
| `github.com/user/repo/tree/branch/folder` | a folder of a repository, as copied from a browser |
| `example.org/apps` | `https://example.org/apps/spappstore.json` |
| `https://example.org/apps/spappstore.json` | used as given |

`https://` can be left out, and so can `spappstore.json`: the Store looks for
the index in the folder an address names, and remembers where it found it.
Plain `http://` is refused. A mistyped address is shown with the reason it
failed and an edit button (a pencil), so it can be corrected without typing it again.

Typing on the centre display is slow, so a short address is worth having: a
repository of your own with the index at its top level is just `user/repo`.

Any host that serves files over HTTPS with a certificate from a public
authority works: GitHub, GitHub Pages (`user.github.io/repo`), GitLab,
Codeberg, your own server. `repo-tool.py add` and `check` print the shortest
address for a folder that is a checkout of a GitHub repository.

To ship your own build of the Store with repositories already in the list, put
their addresses in `default-repos.txt` before building. One written after `#off ` is in the list but switched off.

The switch to the left of a repository turns it off: it stays in the list, greyed out, but is not read and its apps are
not offered. Apps installed from it stay, without updates until it is on again.

## Branches

After reading the repositories the Store asks GitHub which branches each one has. One with several gets
a small button with the branch's name on the Repositories tab: choose another, and its index is read at once. The choice is kept
as `user/repo@branch`, and stays even if that branch has no index, which is then said. So a `dev`
branch can hold what is not ready for everyone.

* The list comes from `github.com/<user>/<repo>.git/info/refs`, as `git` itself reads it: no account and no hourly
  limit. Only GitHub addresses have it.
* If it cannot be read the apps are listed all the same, and the repository says "branches could not be read".
  `user/repo@branch` can still be typed there.
* Names with characters other than letters, digits and `- _ . /` are left out, and about 1500 bytes of names fit.
* An installed app stays when the branch changes. It is offered an update only if the other branch has a
  higher `ApplicationVersion`.

## The app package

A package is the app folder as it sits on the unit, zipped, or a `.vbf` made for
installing from USB. The Store looks at how the file starts to tell which it is, and
installs either. `add` takes a zip (of the folder's contents, not the folder itself),
the folder, which it zips, or a `.vbf`, which it keeps as it is. No source code is needed; [the sample repository](https://github.com/aaayd/SPAppstore-SampleRepo)
shows a whole one.

```
ManifestFile.ini      at the top level
store.json            what the manifest has no place for (optional)
MyApp.exe             the program the manifest's ViewProcessName names
qml/...
app_pane.png, icon.png, mini.png, tile_icon.png
```

`ihu/openihu/tools/ihu-manifest.py app.conf ManifestFile.ini` writes the manifest from
a short settings file; this project's own `app.conf` is an example.

`store.json` lets the package describe itself, so that `add` needs no options:

```json
{ "version": "1.0.0", "summary": "What it does", "author": "Me", "ihu": ["3.0"] }
```

`name` may be there too. `ihu` left out means every IHU version. An option given
to `add` wins over the file. The tool reads it, not the unit.

### What a package needs

| | |
|---|---|
| `ManifestFile.ini` | at the top level, with a `PackageID` that no other app uses and an `ApplicationVersion` |
| the program | Windows CE 7, ARM; the file the manifest's `ViewProcessName` names |
| the icons | the files the manifest's `IconPath` and `IconPathOTA` name, for the car's menu |
| a picture | optional, for the lists in Homebrew: see below |
| everything else | whatever the program loads from its own folder |

### A VBF

* Only the files it puts into `\HDD3\Qt\0x<PackageID>\app\` are used. Icons and data it puts elsewhere are left out:
  the Store writes the launcher icons itself.
* The files in it must fulfil the same table. It needs no other name or part number than it has.
* It has no place for a version text, a summary or an author: give them to `add` on the command line.
* Data formats 0x00 (plain) and 0x10 (packed) can be read. Firmware VBFs are refused.
* Stores older than 0.1.16 cannot install one. `add --zip` stores the app of a VBF as a zip instead.

## Pictures

Homebrew shows a picture for each app, or its first letter on a colour. It takes the first of these that is there:

1. the image the index names: `"icon": "images/weather.png"`, relative to the index, or a full `https://` address;
2. `icon.png` at the top of the package;
3. `tile_icon.png`;
4. `app_pane.png`.

So most apps need nothing. `add --icon picture.png` copies a picture to `images/` and writes the line. It must be a PNG
of 1 MB at most; a square one looks best, and it is shown about 70 pixels wide. An installed app shows the same picture.
To look into a zip the Store asks the server for the parts it needs, not for all of it. A VBF has to be downloaded
for it, so the Store looks only into those up to 4 MB; for a larger one `add` takes the picture out and puts it into `images/`.

## The page of an app

A tap on an app opens its page. Every app has one, with its name, its button and its facts. You can add a text of your own, with
pictures, and what is new in each version. Both are Markdown files, so the README and CHANGELOG that you have already may do:

```sh
python tools/repo-tool.py page myrepo "My app" --page path/to/README.md --changes path/to/CHANGELOG.md
python tools/preview.py --repo myrepo --open "My app"      # see it on this PC (needs PySide6 and python build.py host)
```

The tool copies both to `pages/<id>/`, the pictures they show along with them, writes the two lines into the index, and says which
pictures will not be shown. Files that are in the repository already are used where they are. Run it again after a change. A new
version of the app keeps its page; `page myrepo "My app" --remove` takes it away.

* **Pictures**: `![What it shows](images/one.png)` or `<img src="images/one.png">`. They have to be files of the repository: one of another
  server is not shown, so a page cannot tell anyone else who reads it. Their names may have letters, digits and `- _ . + @` in them, no
  spaces (the tool renames those it copies).
* PNG is the safe choice. JPEG should work too, but no car has shown one yet. Not GIF, SVG or WebP.
* At most 12 pictures, each up to 1 MB, 2560 pixels on a side and 3 million in all. A screenshot of the unit has 768 x 1024.
* Several pictures one after the other, with nothing in between, stand side by side and can be pushed along. A tap shows one as large as the screen.
* **Text**: headings, bold, italic, struck out, `code`, lists, tasks, quotes, notes such as `> [!WARNING]`, tables, code blocks and lines. Links are
  shown as text, as a car has no browser. Other HTML is left out. Up to 64 kB of each file; the rest is left out.
* **What is new**: a heading for each version, the newest first, with the version in it: `## 1.2.0`, `## v1.2.0`, `## [1.2.0] - 2026-12-29`. The page
  shows the version that is offered, and the others after a tap on **Show more**. The heading should have the same number as `version`.
* The page is read when it is opened, not before, and kept, so that it is there without a connection too.
* Stores before this one do not know the two lines, and show the app as ever.

The Store takes three things from the manifest:

* `PackageID`: the app's identity. Pick a 32-bit number nobody else uses and
  never change it. The Store installs to `\HDD3\Qt\0x<PackageID>\` and refuses
  an ID that is already on the unit unless the Store put it there, or it is the
  same app (name and `ViewProcessName` too, and an ID from `0x50` on) and the user agrees. If that is
  another app (another name, from another repository), the user is warned, and
  going on deletes that app and its data.
* `ApplicationVersion`: a plain number, the index's `versionCode`. A unit that
  has the app is offered an update only when this number is higher. **Raise it
  for every release.**
* `ViewProcessName`, `IconPath`, `IconPathOTA`: must name files in the package.

`--version` is the text shown to users (`1.2.0`); left out, the manifest's
number is shown. An update keeps the app's `data` folder, next to its `app`
folder, so keep settings there.

What the Store refuses, and `add`, `check` and `test` therefore refuse too:

* no `ManifestFile.ini` at the top level, or one for a different ID than the index lists
* a file name with `\ : * ? " < > |`, a `..` part, or a part ending in a dot or space; names over 180 bytes
* compression other than stored or deflate, encryption, zip64
* a package, or its unpacked files, over 400 MB
* a download whose size or SHA-256 differs from the index

## Releasing an update

Step by step, for app makers: [Release an update of your app](https://github.com/aaayd/SPAppstore-SampleRepo/blob/main/docs/updating-an-app.md).

Raise `Version` in the app's `app.conf` (the manifest's `ApplicationVersion`),
rebuild the app, and add it again:

```sh
python tools/repo-tool.py add myrepo path/to/app-folder --version 1.1.0
python tools/repo-tool.py test myrepo
git -C myrepo add -A && git -C myrepo commit -m "My app 1.1.0" && git -C myrepo push
```

`add` replaces the app's entry and keeps its summary, author and picture unless you give
new ones. `remove myrepo "App name"` takes an app out; units that have it installed keep it.

## Older versions

The version an `add` replaces stays in the repository, and people can go back to it: in
Homebrew, **Apps**, **Manage**, **Versions**. An app without older versions has no such button.

```sh
python tools/repo-tool.py add    myrepo old/my-app-1.0.0.zip --version 1.0.0 --older   # one from before the one listed
python tools/repo-tool.py add    myrepo path/to/app-folder --version 1.2.0 --forget    # do not keep the one replaced
python tools/repo-tool.py remove myrepo "My app" --version 1.1.0                       # take one out of the list
```

* Take a version out that should not be used any more, one with a bad fault for example.
* The app's `data` folder stays when someone goes back, so an older version may find settings of a newer one.
* They are offered the newest version as an update again.
* The Store reads 12 older versions of an app, and 160 in all. Stores older than 0.1.16 do not show them.

## Apps with a service

What the unit starts by itself can make it restart again and again. [start-guard.md](start-guard.md) has a small file that prevents that, for any app.

## Apps for some IHU versions only

```sh
python tools/repo-tool.py add myrepo path/to/app-folder --version 1.0.0 --ihu 3.0
```

`--ihu` takes any of `3.0`, `3.1` and `3.2`, separated by commas. An update keeps
them; `--ihu all` removes the limit. On another unit the Apps tab leaves the app out at
first; a tap on **Supported**, beside the search, shows it greyed out, with "Your IHU is
not supported for this application". One that is installed already is always listed. The
service refuses to install or update it whatever the screen asks. Stores older
than 0.1.2 do not know the field and still offer the app.

How a unit is recognised: the 3.0 has a Renesas R-Car H1 (SGX graphics), the 3.2 an
R-Car H2 (RGX). The Store looks which display driver is in the unit's Windows,
`DDI_SGX.dll` or `DDI_RGX.dll`; each was found in only that version's firmware.

* **3.1 or 3.2 is told by the board**, which the unit's system driver reports. Known so far:
  revision 5, structure 0x00010000 is a 3.2 (read on one car). The list is `BOARDS` in
  `core/store/ihu_version.c`. No 3.1 has been seen, so it is not proven that none has this board.
* On a board not in the list the app asks which it is and keeps the answer in `data\ihu`. Until then
  an app for either is offered. The answer has no effect where the hardware settles it.
* **Override IHU checks**, in the settings (the gear in the header), lets apps for other
  versions be installed, after a warning. Updates of the Store itself are still checked.
* If neither driver is found, or both, only apps without `ihu` can be installed.

## Large apps

GitHub refuses files over 100 MB in a repository. Host the zip elsewhere, such
as a release page, and list its address:

```sh
python tools/repo-tool.py add myrepo path/to/app-folder --version 2.0.0 \
    --url https://github.com/<user>/<repo>/releases/download/v2.0.0/0x0000ABCD-2.0.0.zip
```

The tool writes the zip to `myrepo/upload/` for you to upload unchanged. The
index holds its size and SHA-256, so the Store refuses anything else found at
that address. `check` downloads it to make sure.

## The index

`repo-tool.py` writes it; this is what it means if you make it another way.

```json
{
  "format": 1,
  "name": "My apps",
  "discoverable": true,
  "apps": [
    { "id": "0x0000ABCD", "name": "Weather", "version": "1.0.0", "versionCode": 100,
      "summary": "Forecast for where you are.", "author": "Me",
      "url": "packages/0x0000ABCD-1.0.0.zip", "size": 912345, "sha256": "…64 hex digits…" }
  ]
}
```

| Field | |
|---|---|
| `format` | `1` |
| `name` | the repository's name on the Repositories tab |
| `discoverable` | optional: `false` keeps it off the Discover page; left out, `true` |
| `id` | the package's `PackageID`, as `"0x…"` or a number |
| `name`, `version`, `summary`, `author` | shown to the user; cut at 63, 23, 199 and 47 bytes |
| `versionCode` | the manifest's `ApplicationVersion` |
| `url` | relative to the index, or a full `https://` address |
| `size`, `sha256` | of the package, exactly |
| `icon` | optional: the app's picture, a PNG, relative to the index or a full `https://` address |
| `page`, `changes` | optional: Markdown files for the app's page, below the index, such as `pages/0x0000ABCD/README.md`; see [above](#the-page-of-an-app) |
| `versions` | optional: older versions, a list of `{ "version", "versionCode", "url", "size", "sha256" }`, each with an `ihu` if it has one, and a `versionCode` below that of the app |
| `ihu` | the IHU versions the app is made for, such as `["3.0"]` or `["3.1", "3.2"]`; left out, every one |

An entry that lacks `id`, `name`, `url`, `size` or `sha256`, or whose package
is not on HTTPS, is skipped, and the Repositories tab says how many were. The
index may be 512 kB at most, and the Store lists 256 apps across all
repositories.

## What `test` does and does not show

`test` starts the PC build of the Store service (`python build.py host` makes
it) against an empty folder that stands in for the unit's drives, serves your
repository to it from this PC, and has it add the repository, read the index,
install every app and remove it again. It is the same code that runs on the
unit, so a package that passes will be accepted by the Store. `--keep` leaves
the installed files to look at.

It does not run your app. Whether the app works on a unit is for a unit to say.
