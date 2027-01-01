# Technical notes

How SPAppstore works, what has been tested and how to work on it. To install it, see the
[README](../README.md).

> **Status: runs on one car** (an IHU 3.2). It goes online, installs apps without a
> restart and updates itself. It cannot restart the unit. See
> [What is tested](#what-is-tested) before you put it on yours, and keep your stock
> files so you can go back.

## What it does and does not touch

* It writes an app only to `\HDD3\Qt\0x<PackageID>\` and the app's two icon files
  in `\SD\Qt\APPICON` and `\SD\Qt\OTAICON`.
* It installs only to a PackageID that is free, or that the Store itself installed
  earlier (it keeps a record in its own data folder). Factory apps, and apps put
  on the unit by other tools, are never replaced or removed. When Homebrew was
  removed by the car's own means and installed again, that record is gone and the
  apps are still there: one with the ID, the name and the program of the app to be
  installed is taken over, with its data, once the user says so. Another app that
  has the ID of an installed one is not offered as its update: the user is
  warned, and only on their word it takes that app's place, without its data.
* It patches no firmware. It hands an app to the unit's own app manager,
  QtArbiter, so that it is there without a restart. If QtArbiter does not take
  it, the Store puts the files into place itself and the app appears after the
  next restart: see [qtarbiter.md](qtarbiter.md).
* It can update itself, from one update source set when it is built or from a VBF on
  a USB stick, and only when asked to (see [Updating the Store](#updating-the-store)).
* It installs apps from VBFs on a USB stick too, with the checksums inside the VBF in place
  of a repository's ([car-install.md](car-install.md)). It keeps the version that is replaced.
* Repositories are HTTPS only. Server certificates are checked against a public
  root list and the host name; every package is checked against the size and
  SHA-256 in the repository index before it is unpacked.

Apps are native programs with full access to the head unit. The Store checks that
a package is the one its repository published. It cannot check that the
repository's owner is trustworthy: that is the user's call, and the Store says
so before each install.

## How it is built

| Part | What | Where |
|---|---|---|
| `SPAppstoreService.exe` | Plain C, no C library. HTTPS client on BearSSL, zip reader, installer, and a small JSON API on `127.0.0.1:47110`. | `core/` |
| `SPAppstore.exe` | The view process QtArbiter starts. Shows `qml/main.qml` with the unit's Qt 5.1, starts the service, and answers the HMI's widget-state messages. | `view/` |
| `qml/` | The screen. QtQuick 2.0 only. Talks to the service over the loopback API. | `qml/` |

The service is the same source for the unit and for a PC, so the whole install
path is tested on a PC against a folder that stands in for the unit's drives.

```
core/util/      strings, JSON, zip, checksums
core/platform/  what differs between the unit (*_ihu.c) and a PC (*_pc.c): files, sockets, firewall, app manager
core/net/       HTTPS, the network permit, the internet switch
core/store/     the Store: repositories, packages, installing, updating itself
core/           api.c (what the screen talks to), main.c
view/           main.cpp, shell.cpp (the HMI), network.cpp (the network permit), mood.cpp (the colour of the mood light), self_install.cpp, stick_logs.cpp
qml/            Store.qml (state and requests) and one file for each part of the screen
ihu/            the unit's compiler set-up, import lists and manifest
ihu/openihu/    the few files of the OpenIHU SDK that the build needs
tools/          repo-tool.py (for repository makers), usb-stick.py (is a stick ready for the car), translations.py (what is not translated), deploy-vbf.py, preview.py (the Store in a window on a PC)
tests/          selftest.py and its parts, screen.py; arm_unit.py, arm_view.py, names.py, emulate.py for the unit's programs
```

### The colours of the screen

All are in `qml/Paint.qml`; `main.qml` has the one object that every file sees as `paint`. Its colours are properties, so the screen follows when they change.
When the program starts it looks for the place where the unit keeps the colour of the mood light (`view/mood.cpp`, read only). It tells the screen
that colour before it is shown, and again when it changes: it asks each second while the app is on the screen, and when it comes back to it. `Paint.qml` takes the colours
for it from `qml/Material.js`. Everything else, such as a light that follows the temperature or a unit that does not answer, leaves the usual ones. Green, red and
yellow mean something and never change. To see one on a PC: `python tools/preview.py --demo --mood 5`.

The switch "Match the ambient light" in the settings leaves the usual ones, too. The service keeps it as the file `mood-off` in the data folder, and the view looks for that file itself
before it shows anything. After a change of the accents, run `python tools/make-icons.py`: a few icons have them too.

## Build

Needs Python 3.9+ and `pip install ziglang` (zig is the compiler, linker and
archiver; no clang, make or Visual Studio). BearSSL is
cloned into `third_party/` on the first run.

```sh
python build.py all        # PC service, unit executables, package folder
python tests/selftest.py   # the end-to-end test (needs the openssl command)
python tests/screen.py     # the screen, against a stand-in service (needs PySide6)
node tests/markdown.js     # how the text of an app's page is read (needs Node)
python tools/preview.py --demo   # try it by hand in a window, with made-up repositories for Discover (needs PySide6)
```

`python tests/screen51.py` opens the screen on the Qt that a unit has, 5.1 (it downloads that once), with the real service:
does each list show its rows, does Qt complain. GitHub's machines cannot start that Qt, so **run it before a release**. Qt 6 is not the same: in 1.1.6-test the list of repositories was empty in a car.

`python tests/strict_build.py`, then `STRICT=1 python tests/selftest.py`: the service made so that it ends where the C code
does something undefined, such as reading a number from an address that does not fit it.

The unit's own programs, on an emulated IHU 3.0 (Cortex-A9) and 3.2 (Cortex-A15). Needs `pip install unicorn==2.1.4`:

```sh
python tests/names.py      # only functions, QML types and processor instructions that both units have
python tests/arm_view.py   # the screen's program: opened, collapsed, opened again; and that planted faults are found
UNIT=3.0 python tests/selftest.py   # the end-to-end test again, with the programs that go into the car (or 3.2)
python tests/emulate.py    # the division routines and the start of the service
```

`tests/arm_unit.py` is that unit. It stops at an instruction the processor lacks, at memory that is not the program's own, at a
write past the end of a piece of memory or into one given back, at a used-up stack and at a function without a stand-in.
Windows CE, Qt and the HMI are stand-ins in it, so a pass there does not prove that a car runs the program.

It runs on Windows and on a Mac, where `tests/pc_files.py` stands in for the file functions of Windows. On a Mac `python build.py package`
is enough for `arm_view.py` and for the self-test with `UNIT`. The rest needs the PC service, which is a
program for Windows: the self-test without `UNIT`, and `repo-tool.py test`.

Results:

* `build/host/storesvc.exe`: the service for a PC
* `build/pkg/`: the app folder as it sits on the unit

## Getting it onto a unit

The Store is installed from a USB stick by the unit's own software download:
no diagnostic tool and no flashing. **[car-install.md](car-install.md)
is the real procedure** — it records what one car actually accepted, the
version-letter rule that bites you, and how to read the unit's logs back.
[the-unit.md](the-unit.md) covers how the app runs once installed
(manifest, launch arguments, the window and touch handling); and
[internet.md](internet.md) covers how the app gets
online. Read those before changing anything here.

```sh
python build.py car <XX>   # -> build/car/, one VBF; XX = new, higher version letters each time
```

`tools/deploy-vbf.py` writes that file, and reads any such file with `info`
and `unpack`.

## Repositories

Anyone can publish a repository, and you can add any of them: there is no
central list and no approval.

**Adding one.** On the Repositories tab press *Add repository* and type either
a GitHub repository as `user/repo`, or a web address such as `example.org/apps`.
`https://` and the file name `spappstore.json` can be left out. The Store reads
the repository straight away. An address that fails is listed with the reason
and an *Edit* button. Only HTTPS is accepted.

**Finding some.** *Discover* asks gitgrep.com which public GitHub repositories have a `spappstore.json` at the top level, and GitHub's
search which ones speak of `spappstore` or `sensus ihu`, as neither knows them all. In December 2026 that gave 15 to show instead of 7. If one does
not answer, the others have to do. GitHub allows ten searches a minute for each address on the internet. Then it reads that file of each one and shows those that can be read, have apps and do not say `"discoverable": false`
(`core/store/discover.c`; [repositories.md](repositories.md#being-found-or-not)). It asks only when the page is opened, or as below, and at
most every ten minutes unless told to. It asks before it adds one, until
*Don't show again* is ticked; installing and uninstalling an app work the same way. The files `add-unasked`, `install-unasked` and
`uninstall-unasked` in the Store's data folder keep that (`core/store/asks.c`), and the settings have a switch for each. Replacing another app, and
an app that is not made for the IHU, always ask.

**Adding them automatically.** Off as shipped; the switch is on the Repositories tab and in the settings (`core/store/autoadd.c`, the file
`auto-add` in the data folder). While it is on, each refresh that the screen asks for, so also opening Homebrew, looks for repositories as
Discover does. What is new goes to the end of the list and is read. Nothing is installed by that, and an app from a USB stick is
not updated from such a repository without a question. `auto-repos.txt` keeps which ones came in this way and which ones the user removed:
those stay away until they are added by hand. The list holds 64 repositories, and the last 8 places are left for the user.

**Quickly.** A refresh first looks for a newer Homebrew, and offers it while the rest is still being read. Then come the
repositories, and last the branches and betas. The last connection is kept for the next request to the same server
(`core/net/http.c`), so all repositories on GitHub take one connection; `net_end` closes it, before the network permit goes back.
Each index is asked for with the ETag of the one that is here already: if it is still the same, GitHub answers `304` and sends
nothing. None of this needs an account, or uses GitHub's API with its hourly limit. The refresh when Homebrew opens
(`/api/refresh?auto=1`) leaves out branches that were read today, and betas it knows; the Refresh button reads them all. Tapped during
the one from opening, it does so as soon as that is over.

**The screen and the service** are a model, a view and what is between them. The service has the state and does all the work.
`qml/ServiceLink.qml` is the screen's copy of that state, read every 1.5 s, twice a second while a job runs, and every 5 s while the unit hides the app.
`qml/Store.qml` decides what follows from it, and the other files show it. Each state has a `tag`; asked for with that (`/api/state?have=`), the service
says only `same` if nothing has changed, so that the screen is not worked out again for nothing.

**A download that breaks off** goes on where it was (`download()` in `core/store/package.c`), until four tries in a row have brought nothing. The checksum is that
of the whole file, as ever.

**A power cut during an installation.** The unit's app manager looks after its own. Where the Store moves the files itself, the version before waits in
`data\tmp\old-0x<PackageID>`, and what the app lacks at the next start is moved back from there (`core/store/install.c`).
The same when an update failed and the version before could not be moved back at once: it is, at the next start or before the next download, whichever is
first. Until that works nothing else is installed, as the work folder is emptied for it.

**A damaged list of apps.** `installed.json` says which apps are the Store's. Each time it is written, `installed-copy.json` is written after it. If the
first is missing or cannot be read at the start, the copy is used, and the damaged file stays as `installed-damaged.json` (`core/store/saved.c`).

**Notifications.** On as shipped (`core/store/notify.c`), each kind with its own switch in the settings; the file `notify-off` keeps what is
off. An app that is installed or updated has its own, with its icon, its name and the version: while it downloads, and then that it is there, or that
it failed. That is so in the background, too. How long one stays is one of four steps of the unit, set with a slider (`notify-duration`); how many seconds they are is not known. Updates that are ready, new apps and new repositories come with Homebrew's icon, each only once: `notify-seen`
has checksums of what is known. The service hands them to the screen's program through shared memory (`core/net/notice.h`), and that
to the unit (`view/notices.cpp`), which draws them itself. To hear of new repositories, Discover searches once a day while that kind is on, when
Homebrew is opened or updates in the background: what it asks is [above](#repositories). With
[the recovery stick](background.md#the-recovery-stick) plugged in there is no notification and no such search, and all of them are switched off.
So they are when the unit went down while one was handed over, or when that crashed the screen's program twice. The settings then say why.

**The cache.** `data\listed.bin` has the apps, `data\discover.bin` what Discover found, `data\icons` the pictures, `data\pages` the pages of apps. All of it can be
read again: *Clear cache and logs* in the settings deletes it and does so (`core/store/cache.c`). It also
deletes the logs in the folder all apps share, which go after some days anyway (`core/store/logs.c`; [logging.md](logging.md)). A new version of Homebrew does not use the
two files of the one before it.

**Without a connection.** What the repositories listed is kept in `data\listed.bin` (`core/store/listed.c`), so the apps
are there at once when Homebrew opens. Reading the repositories goes on in the background and keeps nobody waiting:
anything the user does takes its place (`core/store/jobs.c`). A server that does not answer is given up on after about ten
seconds and is not asked again in the same refresh.

**The page of an app.** A tap on a card opens it (`qml/AppPage.qml`). If the index names Markdown files for the app, the service reads them and
their pictures then (`core/store/page.c`: `POST /api/page/open`, `GET /api/page`, `GET /api/page/picture`), and `qml/Markdown.js` makes the text into
blocks that `qml/Markdown.qml` shows; the Qt of the unit cannot read Markdown. The text decides nothing about what is asked for: a picture has to lie below the
index, the service checks its size in bytes and in pixels before the screen gets it, and of the author's text only a few tags that Markdown.js writes itself reach the
screen. Files are kept in `data\pages` (16 MB at most) with their ETag: shown at once, then asked for again. Reading a page goes before a refresh, and
waits for an installation.

**Without the screen.** Updates when the car starts, off as shipped: [background.md](background.md).

**Several apps at once.** *Update all*, and the Install and Update buttons of the apps, go to a list in the service (`core/store/queue.c`,
`POST /api/queue?apps=0:0x51,1:0x52`: repository and app). One job works it off, one app after the other, with the steps and checks of
any installation. It has no dialog: the app itself and a banner say how far it is, and the rest of the screen can be used. More apps can be added
meanwhile; removing apps, changing repositories and updating Homebrew wait until it is done. An app that fails does not keep the next one
from being tried, unless there is no connection or the unit's app manager hangs. It goes on when the screen is closed. *Update all* leaves out
apps that need a question of their own: made for another IHU, no longer in the repository they came from, or in several to choose from.

**Calling one off.** An app that waits, or is still being downloaded, can be taken back with the cross beside its ring (`POST /api/queue/cancel?id=0x51`;
`POST /api/cancel` for an install or an update of Homebrew that has the dialog). The download is broken off at once, also while the server
says nothing, and what came of it is deleted. As soon as all of it is downloaded it is too late: from then on the app is put into place,
and half an app must never be left on the unit. `cancel` of the job in the state says whether it is still possible.

The warning about sources comes at the first app from each repository after a start; after a yes a tap is enough. Apps that
are installed, updated or removed keep their place for as long as the list is looked at, so that a tap does not hit another app and
none seems to vanish; they are sorted when it is out of sight.

**Making one.** A repository is a folder on any HTTPS host: `spappstore.json`
and one zip or `.vbf` per app.

```sh
python tools/repo-tool.py init  myrepo --name "My apps"
python tools/repo-tool.py add   myrepo path/to/app-folder --version 1.0.0 --summary "What it does"
python tools/repo-tool.py check myrepo        # as the Store judges it
python tools/repo-tool.py test  myrepo        # the real Store service installs every app, on this PC
python tools/repo-tool.py check user/repo     # after publishing: what users will get
```

Push the folder to a public GitHub repository and users add it as `user/repo`.
[repositories.md](repositories.md) covers the package layout, updates,
large apps, other hosts and the index format. To ship the Store with
repositories already listed, put them in `default-repos.txt` before building.

## Updating the Store

The Store looks for a newer version of itself in the project's latest full release on GitHub, whose address is in
`update-repo.txt` at build time, and offers it with an *Update* button. The
download is checked like any app, staged, and put into place by a fresh service
process; repositories and installed apps are kept.

GitHub builds the release files for every commit ([releasing.md](releasing.md)). **Put your own project in
`update-repo.txt` if you publish a changed version**, or empty it: a Store built without an address never looks for
updates. [updating.md](updating.md) has the steps on the unit and what is still unknown there.

## What is tested

| | |
|---|---|
| Service: repositories, HTTPS with certificate and host checks, redirects, chunked replies, download, SHA-256, unzip, install, update, uninstall, every refusal | **tested on a PC**: `tests/selftest.py` |
| The page of an app: its texts and pictures, addresses that lead out of the repository, pictures that are too large, without a connection, during a refresh and an installation | tested on a PC, with Qt 5.1 too. **Not seen in a car** |
| Service HTTPS against real sites, including expired, wrong-host and self-signed certificates | tested on a PC |
| Deployment VBF writer | rebuilds VBFs that a car has installed **byte for byte**; its own output is read back by two independent readers |
| Repository tool: `add`, `remove`, `check` of a folder and of a published repository, `test` | tested on a PC, in the same self-test |
| Self-update: refusal of a version that is not newer, replacing the running service both ways, a file in use, power-cut-safe staging | tested on a PC, in the same self-test |
| The unit's programs: the same installs, updates, Discover, queue and USB as above, damaged files at the start, repositories that are wrong on purpose | run on an **emulated IHU 3.0 and 3.2** (`tests/arm_unit.py`), not in a car |
| Languages: the list of the data provider, downloading one, a file that is not the one listed, one that changes there, the choice, a file of the user's own, the files that 1.7 came with; that each file of the provider is sound | **tested on a PC**: `tests/part_language.py`, `tests/screen.py`, `tools/translations.py`. Not seen in a car yet, nor what language a unit reports |
| Screen (QML) | driven on a PC with Qt 6 (`tests/screen.py`) and, for less of it, with the unit's Qt 5.1 (`tests/screen51.py`) |
| The colours after the car's mood light | each colour, each change while the app is open, the switch, and no answer, a crash, a number nobody knows: on the emulated units (`tests/arm_view.py`), on a PC (`tests/screen.py`) and with Qt 5.1 (`tests/screen51.py moods`). In a 3.2 the settings program's memory was read in 7 ms, and 5 and 8 are the right colours. **Not seen in a car**: the other numbers, a change while Homebrew is open, the switch, and any of it in a 3.0. The line `mood light` in `view.log` has both numbers |
| `SPAppstoreService.exe`, `SPAppstore.exe` for the unit | **run on one car**: opened from the tile, went online, installed and removed apps without a restart |

## Still open

The first car run answered the big questions: the view starts, the QML reaches
the service on `127.0.0.1`, and the service gets online
([network-requirements.md](network-requirements.md) lists what that takes).
What is left:

1. **Does the PackageID clash with anything?** The Store uses `0x000000C1`.
   Check it is free on your unit; it is set in `app.conf`, `ST_STORE_ID` in
   `core/store/store.h` and `STORE_ID` in `tools/repo-tool.py`. (The version is set
   in `app.conf` only.)
2. **Rebooting from the app** fails on the unit: see [the-unit.md](the-unit.md).

## Credits

* **madboydwg** for [vbf-usb-pack](https://github.com/madboydwg/vbf-usb-pack)
* **Saki (sls13n)** for [sensus-sdk](https://github.com/sls13n/sensus-sdk)
