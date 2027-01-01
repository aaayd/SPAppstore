# Updating the Store itself

The Store updates itself from one address, its **update source**: the files of this project's
[latest full release](https://github.com/aaayd/SPAppstore/releases/latest) on GitHub. One of them, `spappstore.json`, is an
ordinary index (see [repositories.md](repositories.md)) that lists the Store under its own PackageID, `0x000000C1`; another
is the package. GitHub's address for "latest" passes over pre-releases, so a unit is only offered what was made a full
release. A build of a beta branch looks at that beta instead, and either can be changed in the settings (the gear). How to make either:
[releasing.md](releasing.md).

The update source is fixed when the Store is built, in `update-repo.txt`. It is
not one of the repositories a user adds: a Store entry in any other repository
is shown as "This is the Store itself" and cannot be installed. So over the internet only whoever
controls the update source can replace the Store on a unit. The other way in is a VBF on a USB stick that somebody
chooses on the screen ([car-install.md](car-install.md)); from its check on, that takes the same steps as below.

**If you publish a changed version**, put your own project in `update-repo.txt`, or leave no address there: such a Store
never looks for updates. An update can carry a new `update-repo.txt`.

**1.0.0 is different.** It looks in the repository `aaayd/SPAppstore-Updates`, and it cannot read GitHub releases: their
addresses and headers are too long for it. It needs one later version from that repository, and from then on the unit
uses the releases. So that repository has to stay online.

## When the new version does not work

The version that is replaced, by a download or from a stick, is kept in `\HDD3\homebrew\Store\previous`
(`core/store/previous.c`):

* *Versions* on the info page goes back to it.
* When the screen cannot be loaded, the plain screen in its place (`qml/Rescue.qml`) has a button for it.
  When its files are not even there, because an installation was interrupted, a page that is inside the program says how to finish it (`view/unfinished.qml`).
  It counts every two seconds how many of the files are there, and opens the screen by itself when none is missing: the car may still be installing.
* A new version is on trial until its screen has come up once and told the service so. When the app was opened three
  times without that, the service goes back by itself, 45 seconds after the third.
* When the new *service* does not run at all, it cannot do that. So the service program of the version before is kept
  beside its package. The screen's program starts that one, about 30 seconds after the third opening, if it has seen no
  service in that time, and it puts its own version back (`view/main.cpp`).

An update goes in only if the version before could be kept: with a full storage it is refused, and nothing is changed. The
`_update.vbf` that the unit's own download puts there is an exception: it goes in anyway, and `store.log` says so.

What this cannot help with: a version that was put in by the unit's download over nothing (there is none before it), one
whose screen's program does not start at all, and a Homebrew that was uninstalled. Then a VBF has to go in through the unit's
own software download ([car-install.md](car-install.md#getting-homebrew-back)). Tested on a PC and on the emulated units only
(`tests/arm_view.py`, `way_back`).

## What happens on the unit

The Store looks at its update source whenever it reads the repositories: each
time the app is opened (at most once a minute; without a connection it tries
again every 20 seconds, six times in all), and on *Refresh*. If the version number there is
higher than its own, a green line offers the update. Nothing is downloaded
before the user presses *Update* and confirms.

1. **Download and check.** The package is downloaded into the Store's data
   folder and checked like any app: size and SHA-256 from the index, file
   names, the manifest's PackageID. It must also carry a higher
   `ApplicationVersion` than the running Store, the service program and the
   screen. If any check fails, nothing has been changed.
2. **Stage.** The unpacked files are moved to `data\update\app`, and a marker
   file is written last. Up to here the installed Store is untouched.
   Then, **through the unit's app manager**, when it takes it: the staged files are
   laid over the installed ones, packed into a whole package and handed to
   QtArbiter ([qtarbiter.md](qtarbiter.md)), after the settings were copied to
   `\HDD3\homebrew\Store\keep`. QtArbiter closes Homebrew, swaps the files and
   the next opening is the new version, screen and all, with no restart. The
   service then finds every staged file in place and tidies up.
   QtArbiter unpacks first, then stops the service, then copies `data` and swaps the
   files. It can only stop a service the unit started. One that the Store started
   itself (after an update the old way) ends by itself when it sees the unpacking,
   so that its files are free. If QtArbiter refuses or rolls back,
   the next steps do it the old way.
3. **Hand over.** The service starts itself again. The new process copies each
   staged file that differs over the installed one. The service cannot
   overwrite its own running program, so for that one file it either renames
   the old program aside and starts the new one, or, where a program in use
   cannot be renamed, starts the staged copy, which waits for the old process
   to end, copies itself into place and starts the installed program.
4. **Files in use.** A file that cannot be replaced yet stays staged; the
   service tries again every two minutes and at every start. The **view
   program** (`SPAppstore.exe`) is the hard case: while the Store is on screen
   it holds its own program, and on a unit the view and the service are started
   together, so the service may never find it free. The view therefore updates
   its own program (`view/self_install.cpp`), the same way the service
   hands its own over: when it starts and finds a newer copy of itself staged in
   `data\update\app`, it launches that staged copy as an installer and ends
   without drawing anything. The installer waits for the old view to release its
   file, copies itself into `app\`, and ends. The unit opens the new view the
   next time the tile is used. The view never relaunches itself, so there is no
   made-up command line and no reused run id — the one cost is that an update
   closes the app once.
5. **Done.** When no staged file differs any more, the update folder is
   removed. The service is the new version at once. The screen is still the old one, so
   the new service asks QtArbiter to take the whole Store over, once for each version.
   If that is refused too, the new screen comes with the next restart of the unit.

Repositories, installed apps and their records are not touched: they live in
`data`, the update replaces files in `app`.

If power is lost in the middle, the marker is still there and the next start
carries on. The installed manifest is written over in place, as the unit does not know an app without one. If the service
program is the file that is missing, the screen's program starts the staged one, which puts itself there. After three failed attempts to replace the service program the
download is discarded and the Store keeps running as it was.

## Going back to an older version

The update source can list older versions of the Store ([repositories.md](repositories.md#older-versions)). They are on
the info page (the "i" at the top right of the settings), under **Versions**. The steps are those of an update, with two differences: the package must
be exactly the version that was chosen, and a file `data\update\older` tells the service and the view that the staged
files may be older than themselves. Without that file an older leftover download is thrown away.

An older Store cannot do what came later, and offers the update again. List only versions that work: 0.1.12 and 0.1.13
do not open on the car (a black screen), and before 0.1.6 the Store could not update itself without a restart.
Tried on a PC, both through the stand-in for QtArbiter and the old way; not on a car yet.

## What is and is not known

`tests/selftest.py` runs all of this on a PC: an update is refused when it is
not newer, applied both by renaming the service program aside and by the staged
installer, with the view program held open during the update and released
afterwards.

**Through QtArbiter it works on the car**: 0.1.5 to 0.1.6 on an IHU 3.2, 2026-12-24, no restart.
The old way has brought a unit from version to version too, with a restart to see
the new screen. `store.log` tells which it was, in the lines starting with `arbiter:`.
Only tried on a PC: the hand-over from a service the unit did not start, and the new
service finishing an update that went the old way. Not known in detail:

* whether Windows CE lets a program in use be renamed (if not, the staged
  installer is the path taken);
* whether the view's own hand-over works on a unit: that the unit lets the
  running view start the staged copy and end, that the staged copy can then
  overwrite the installed view program once the old process is gone, and that
  the unit opens the new view when the tile is next used (rather than treating
  the brief exit as a failure). On a PC the view program does not run, so the
  self-test does not exercise this path — only the service's own hand-over;
* whether the unit minds the Store's service ending and starting again.

A broken service program in an update would stop the Store from starting. The
way back is a USB install of a working version, with new version letters.
