# Updating the Store itself

The Store updates itself from one repository, its **update source**. It is an
ordinary repository (see [repositories.md](repositories.md)) that lists the
Store under its own PackageID, `0x000000C1`.

The update source is fixed when the Store is built, in `update-repo.txt`. It is
not one of the repositories a user adds: a Store entry in any other repository
is shown as "This is the Store itself" and cannot be installed. So only whoever
controls the update source can replace the Store on a unit.

## Setting it up, once

1. Make the repository and put it online, for example as a GitHub repository:

   ```sh
   python tools/repo-tool.py init ../spappstore-updates --name "SPAppstore updates"
   ```

2. Write its address in `update-repo.txt`, as it would be typed in the Store:
   `user/repo`, or a web address.

3. Build and install the Store from USB (`python build.py car <XX>`, [car-install.md](car-install.md)). A unit takes
   its update source from the build it runs, and an update can carry a new
   `update-repo.txt`. A unit installed from a build with no address there
   never looks for updates; it needs one more USB install to start.

## Releasing a version

GitHub builds and numbers every commit: [releasing.md](releasing.md) has the usual way. By hand:

1. In `app.conf`, raise `Version` (the number units compare) and set
   `VersionName` (what people see). These two lines are the only place the
   version is set.
2. Build, test, and add the version to the update repository:

   ```sh
   python build.py host && python tests/selftest.py
   python build.py release ../spappstore-updates
   python tools/repo-tool.py check ../spappstore-updates
   ```

3. Publish the folder (commit and push), then check what units will get:
   `python tools/repo-tool.py check user/repo`.

`release` publishes the app folder as the car install lays it out (`qml\` included, where the
view looks first), without the pictures: a unit keeps the icons it has.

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
carries on. After three failed attempts to replace the service program the
download is discarded and the Store keeps running as it was.

## Going back to an older version

The update source can list older versions of the Store ([repositories.md](repositories.md#older-versions)). They are on
the info page (the "i"), under **Versions**. The steps are those of an update, with two differences: the package must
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
