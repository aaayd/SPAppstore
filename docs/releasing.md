# Automatic builds and releases

Every commit pushed to `main` is built by GitHub (`.github/workflows/build.yml`): the VBF is made, both test suites run on
it, and if all is well it goes on the Releases page as a **pre-release**. Pull requests are built and tested, no more.

## Versions

Each build gets the next version by itself. `app.conf` holds the version the builds count on from, and GitHub's build number
is added to it (`tools/ci-version.py`):

| | in `app.conf` | build number 12 |
|---|---|---|
| What people see | `VersionName = 1.0.0` | 1.0.12 |
| What cars compare | `Version = 1000` | 1012 |
| USB version letters | after `BH` | `BT` |

Nothing is committed back, so there is nothing to pull. A failed build leaves a gap, which is fine.

For a bigger step, change both lines in `app.conf`, and never lower `Version`: `1.1.0` with `1100`, for example.

**Use these builds in the car, not ones made by hand.** A VBF made on a PC takes letters that an automatic build may get
as well, and a car refuses letters it already has. The letters last for 642 builds.

## Releasing one

The README's download link leads to the latest full release and skips pre-releases, so a build that nobody has tried is not
offered to people.

1. Try the pre-release's VBF in a car.
2. On its page on GitHub: **Edit**, untick **Set as a pre-release**, tick **Set as the latest release**, **Update release**.
3. To offer it to cars that have Homebrew, add the same VBF to the update repository:

   ```sh
   python tools/repo-tool.py add ../SPAppstore-Updates Homebrew_v1.0.12.vbf --zip --version 1.0.12 --name Homebrew
   python tools/repo-tool.py check ../SPAppstore-Updates
   ```

   Then commit and push that repository.
