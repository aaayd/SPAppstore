# Automatic builds and releases

GitHub builds every push (`.github/workflows/build.yml`), runs both test suites, and publishes it if all is well:

| Push to | becomes | offered to |
|---|---|---|
| `main` | a full release, the latest one | every car, and it is the README's download |
| `beta/<name>` | a pre-release | cars that take their updates from this beta |

Pull requests are built and tested, no more. A push of several commits is one build; `[skip ci]` in the message of the last
one makes none, for a change to the docs only.

**A push to `main` reaches everybody's car.** The tests run on a PC. Try a change as a beta in a car first, then merge it.

## Versions

Each build gets the next version by itself (`tools/ci-version.py`). `app.conf` holds the version of one build, whose number
is `BASE_BUILD` in that file; each later one is one higher. All branches share the one count:

| | build 3, of `main` | build 4, of `beta/carplay` | build 5, of `main` |
|---|---|---|---|
| What people see | 1.1.0 | 1.1.1-carplay | 1.1.2 |
| What cars compare | 1100 | 1101 | 1102 |
| USB version letters | `BP` | `BQ` | `BR` |

From build 7 on the letters are one further (`BU`): `BT` is that of `Homebrew_rescue.vbf` ([car-install.md](car-install.md#a-unit-that-keeps-restarting)).

Nothing is committed back, so there is nothing to pull. A failed build leaves a gap, which is fine.

For a bigger step, change both lines in `app.conf`, `1.2.0` with `1200` for example, and set `BASE_BUILD` to the number the
next build will have (one more than the last on the Actions page). Never lower `Version`, and leave `FIRST` alone.

**Use these builds in the car, not ones made by hand.** A VBF made on a PC takes letters that an automatic build may get
as well, and a car refuses letters it already has. The letters last for 636 builds.

## Beta branches

* A build of `beta/<name>` takes its updates from that beta, a release from the releases. Putting in a build of the other
  kind changes that with it, also from a USB stick.
* In the car it can be changed: the **i**, **Updates from**, **Change**. The list has the releases and every beta there is.
  Choosing one offers its newest build at once, also when that has a lower number than the one installed. **Versions** on
  the same page goes back to earlier builds.
* Builds of a beta have a violet icon that says BETA (`assets/beta`), in the car's menu and in the app.
* All of them are the same app to the car (`0x000000C1`), so each one goes in over the other, icon included.
* To make one: push a branch named `beta/<name>`, up to 14 of a-z, 0-9 and -. It is on the list after its first build.
* To release what is in it: merge it into `main`. Do not make its pre-release the latest release: it would keep the beta's
  icon and updates.
* To end it: delete the branch. It leaves the list (`beta-gone.yml`); its numbered builds stay. Cars that had chosen it are
  told to choose another.

Each beta has a release with the tag `beta-<name>` that holds only its index, always at the same address. Do not delete or
rename those by hand, and never make one the latest release.

A build that does not open cannot be changed from the car: that takes the VBF of another build on a USB stick, with later
version letters than the one that is in.

## What a release holds

* `Homebrew_v<version>.vbf`: for a USB stick and a car without Homebrew.
* `Homebrew_v<version>_update.vbf`: the same for a car whose Homebrew is running ([car-install.md](car-install.md)).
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
