# Automatic builds and releases

GitHub builds every push (`.github/workflows/build.yml`) and publishes it. `main` only if all tests pass; a beta as soon as it is
built, so that it can be tried in a car at once. The tests run meanwhile, and after about 25 minutes the page of the beta says
how they went:

| Push to | becomes | offered to |
|---|---|---|
| `main` | a full release, the latest one | every car, and it is the README's download |
| `beta/<name>` | a pre-release | cars that take their updates from this beta |

Pull requests are built and tested, no more. A push of several commits is one build; `[skip ci]` in the message of the last
one makes none, for a change to the docs only.

**A push to `main` reaches everybody's car.** The tests run on a PC. Try a change as a beta in a car first, look at
how its tests went, then merge it.

## Versions

Each build gets the next version by itself (`tools/ci-version.py`). `app.conf` holds the version of one build, whose number
is `BASE_BUILD` in that file; each later one is one higher. All branches share the one count:

| | build 3, of `main` | build 4, of `beta/carplay` | build 5, of `main` |
|---|---|---|---|
| What people see | 1.1.0 | 1.1.1-carplay | 1.1.2 |
| What cars compare | 1100 | 1101 | 1102 |
| USB version letters | `BP` | `BQ` | `BR` |

From build 32 on each build takes two, one for Homebrew and the next for its rescue file: `DH` and `DI`, then `DJ` and `DM`.
The update file has the letters of the rescue file of the build before, which are earlier than those of the full file: a car that was given
the update file by mistake then still takes the full one of the same version. Before, as in 1.7.0, both had the same letters, and it does not.
Only right after that very rescue file is the update file refused, and there it would do nothing anyway, as no service runs.

Builds skip the letters in `RESERVED` in `tools/ci-version.py`, which other files with the part number `31667039` have: `BT` is
the `Homebrew_rescue.vbf` of the builds up to 31 ([car-install.md](car-install.md#a-unit-that-keeps-restarting)), `CC` a test build made by hand, `CD` FileExport PRO.
The unit's installer refuses a file whose part number and letters are those it was given last, whichever app they came with. So
when another app is packed for a USB stick, give it letters no build has had yet and add them there.

Nothing is committed back, so there is nothing to pull. A failed build leaves a gap, which is fine.

For a bigger step, change both lines in `app.conf`, `1.2.0` with `1200` for example, and set `BASE_BUILD` to the number the
next build will have (one more than the last on the Actions page). Never lower `Version`, and leave `FIRST` alone.

**Use these builds in the car, not ones made by hand.** A VBF made on a PC takes letters that an automatic build may get
as well, and a car refuses letters it already has. The letters last up to build 324.

## Beta branches

* A build of `beta/<name>` takes its updates from that beta, a release from the releases. Putting in a build of the other
  kind changes that with it, also from a USB stick.
* In the car it can be changed: the gear, **Updates from**, **Change**. The list has the releases and every beta there is.
  Choosing one offers its newest build at once, also when that has a lower number than the one installed. **Versions** on
  the same page goes back to earlier builds.
* Builds of a beta have a violet icon that says BETA (`assets/beta`), in the car's menu and in the app.
* All of them are the same app to the car (`0x000000C1`), so each one goes in over the other, icon included.
* To make one: push a branch named `beta/<name>`, up to 14 of a-z, 0-9 and -. It is on the list after its first build.
* To release what is in it: merge it into `main`. Do not make its pre-release the latest release: it would keep the beta's
  icon and updates.
* Merge `main` into a beta branch from before build 32 before its next build: its old `tools/ci-version.py` can give letters that
  another build has already.
* To end it: delete the branch. It leaves the list (`beta-gone.yml`); its numbered builds stay. Cars that had chosen it are
  told to choose another.

Each beta has a release with the tag `beta-<name>` that holds only its index, always at the same address. Do not delete or
rename those by hand, and never make one the latest release.

A build that does not open cannot be changed from the car: that takes the VBF of another build on a USB stick, with later
version letters than the one that is in.

## What a release holds

* `Homebrew_v<version>.vbf`: the full file for a first install, alone in the root of a FAT32 stick.
* `Homebrew_v<version>_update.vbf`: for a car with Homebrew.
  If Homebrew opens, put either file in a `Homebrew` folder, keep VBFs out of the root and
  [update inside Homebrew](car-install.md#once-homebrew-is-on-the-unit-installing-from-a-stick-without-the-software-download).
* `spappstore.json` and a zip: what cars read, so leave them there. The index also lists the releases before it, as versions
  to go back to.
* `.sha256`: the checksums. To check a download: `sha256sum -c <file>.sha256`.

To take a release back, make an older one the latest: on its page on GitHub **Edit**, **Set as the latest release**. Cars
that have the newer one keep it, the others are not offered it any more.

## Cars that have 1.0.0

1.0.0 cannot read releases and looks in `aaayd/SPAppstore-Updates` instead ([updating.md](updating.md)). Once, when the first
later version is a full release, put it there too, and leave that repository as it is from then on:

```sh
python tools/repo-tool.py add ../SPAppstore-Updates Homebrew_v1.1.0.vbf --zip --version 1.1.0 --name Homebrew
python tools/repo-tool.py check ../SPAppstore-Updates
```

Then commit and push that repository.
