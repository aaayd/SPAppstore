# Automatic builds and releases

Every commit pushed to `main`, or to a branch named `beta/<name>`, is built by GitHub (`.github/workflows/build.yml`): the
VBF is made, both test suites run, and if all is well it goes on the Releases page as a **pre-release**. Pull
requests are built and tested, no more.

## Versions

Each build gets the next version by itself. `app.conf` holds the version the builds count on from, and GitHub's build number
is added to it (`tools/ci-version.py`). All branches share the one count:

| | in `app.conf` | build 12, of `main` | build 13, of `beta/carplay` |
|---|---|---|---|
| What people see | `VersionName = 1.0.5` | 1.0.17 | 1.0.18-carplay |
| What cars compare | `Version = 1005` | 1017 | 1018 |
| USB version letters | after `BM` | `BY` | `BZ` |

Nothing is committed back, so there is nothing to pull. A failed build leaves a gap, which is fine.

For a bigger step, change both lines in `app.conf`, and never lower `Version`: `1.1.0` with `1100`, for example.

**Use these builds in the car, not ones made by hand.** A VBF made on a PC takes letters that an automatic build may get
as well, and a car refuses letters it already has. The letters last for 640 builds.

## Beta branches

In the car: the **i**, **Updates from**, **Change**. The list has the full releases and every beta there is. Choosing one
offers its newest build at once, also when that has a lower number than the one installed, and later builds of it come as
updates. **Versions** on the same page goes back to its earlier builds. Nobody is offered a beta without choosing it.

* `main` is a beta by itself. Its builds are the ones to release, so they look like any release.
* Builds of `beta/<name>` have a violet icon that says BETA (`assets/beta`), in the car's menu and in the app. They are for
  trying only: do not make one the latest release. Merge the branch into `main` and release that build.
* All of them are the same app to the car (`0x000000C1`), so each one goes in over the other, icon included.
* To make another: push a branch named `beta/<name>`, up to 14 of a-z, 0-9 and -. It is on the list after its first build.
* To end it: delete the branch. It leaves the list (`beta-gone.yml`); its numbered builds stay. Cars that had chosen it are
  told to choose another.

Each beta has a release with the tag `beta-<name>` that holds only its index, always at the same address. Do not delete or
rename those by hand, and never make one the latest release.

A build that does not open cannot be changed from the car: that takes the VBF of another build on a USB stick, with later
version letters than the one that is in.

## Releasing one

The README's download link and the cars both look at the latest full release and pass over pre-releases. So a build reaches
nobody until you say so:

1. Try the pre-release's VBF in a car.
2. On its page on GitHub: **Edit**, untick **Set as a pre-release**, tick **Set as the latest release**, **Update release**.

That is all: cars are offered it when Homebrew next refreshes. To take it back, make an older release the latest. Cars that
have it keep it, the others are not offered it any more.

Each release carries, next to the VBF, `spappstore.json` and a zip: these are what cars read, so leave them there. The
index also lists the release that was the latest when it was built, and those before it, as versions to go back to.

The `.sha256` files hold the checksums of the VBF and the zip. To check a download: `sha256sum -c <file>.sha256`.

## Cars that have 1.0.0

1.0.0 cannot read releases and looks in `aaayd/SPAppstore-Updates` instead ([updating.md](updating.md)). Once, when the first
later version is a full release, put it there too, and leave that repository as it is from then on:

```sh
python tools/repo-tool.py add ../SPAppstore-Updates Homebrew_v1.0.12.vbf --zip --version 1.0.12 --name Homebrew
python tools/repo-tool.py check ../SPAppstore-Updates
```

Then commit and push that repository.
