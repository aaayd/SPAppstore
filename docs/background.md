# Updates in the background

A switch in the settings, **off as shipped**: when the car starts and there is internet, Homebrew updates the installed apps and
then itself, without being opened. Code: `core/store/background.c`, `core/store/cpu.c`.

**Tried in one car so far, with an IHU 3.2** (December 2026). There the unit started the service from the manifest that was changed on it, the
service got online with no screen running, and Homebrew replaced itself. The next start then took that for a crash, and switched all of it off: the
safety mark came back with the settings that are kept during an update (`arbiter_restore`). That is mended since 1.4, but the mended version has not
been seen to update itself in a car. An IHU 3.0 or 3.1 has not run any of this. If a unit refuses the service the network
([network-requirements.md](network-requirements.md)), the test does not get through and updates stay off.

The rest is tested on a PC and on the emulated 3.0 and 3.2 (`tests/part_background.py`), which run the car's own program.

## Switching it on begins with a test run

It installs nothing. Each step is written to `data\background-test.txt` before it begins and after it is done:

| Part | When | Steps |
|---|---|---|
| 1 | at once | write files, and change a copy of the manifest; read the repositories; download an app, unpack it, check its programs, and throw it away |
| 2 | when the unit has started the service by itself, and Homebrew is closed | read the repositories and download an app without the screen; run for another minute |

Only then does the file end with `complete <version>`. **Updates run only at a start that finds that line**, so never at the start of the test
itself. Homebrew's screen says nothing about the test unless it does not get through. No connection is no crash: part 2 is tried again at the next start. After an update of Homebrew the new version does part 2 again.

The unit mostly sleeps when the car is off. Waking up counts as a start for the updates, but not for part 2: that needs a real start of the unit.
Homebrew cannot restart it ([the-unit.md](the-unit.md)).

## When something crashes

Before every step a mark goes to the disk (`data\background-step`), and away after it. Looking for one is the first thing the service does,
before it touches the unit's Qt. If there is one, the last step did not end, and at once:

* the unit is no longer told to start the service: the `ServiceProcessName1` line leaves the manifest, and *Start with car* goes with it;
* the services of the apps that were updated the last time no longer start either;
* nothing is updated, and Homebrew's page says which step it was until that is read.

A car that is switched off in the middle of a step looks the same as a crash, and switches it off too. Only the user can switch it on again, with a new test.

The line goes in and out with **one write into the manifest that is there**, which keeps its length (blank lines at the end make up for it). Until December
2026 a new file was put in its place with two renames. A service that ended between the two left the unit without Homebrew's manifest, and the next
start swept away both copies: 9 times in 1619 when it was ended at that moment on purpose, 0 in 1548 since (`tests/part_autostart.py` checks it).
A power cut in the middle of that one write is what remains.

What is left: a service that ends before its first lines run cannot switch anything off. So a new version of Homebrew is entered in the manifest
only after it has run for a minute. If it still happens, use the VBF for [a unit that keeps restarting](car-install.md#a-unit-that-keeps-restarting).

## The recovery stick

A USB stick with a **file named `homebrew_recovery`**, at the top or one folder down. What is in the file does not matter, nor does an ending
(`homebrew_recovery.txt`), nor capitals: an empty text file will do. The service looks when it starts, before every step, and when a stick is plugged in. It then switches off updates in the background,
[notifications](technical.md#repositories), *Start with car*, and the services of **all apps that Homebrew installed**. None of these can be switched on while the stick is in. Installing an app again brings its service
back. Apps that came to the unit another way are left alone, and so are services that already run, until the unit starts again.

## What is updated, and how

* Only from the repository an app came from, only what is made for this IHU (whatever *Override IHU checks* says), and never in another app's place.
* One after the other in the usual list, so Homebrew shows them when it is opened. The unit closes an app that is open while it is updated.
* The version before is kept: *Installed* can go back to it.
* Each version is tried once. One that failed is left to the user; a lost connection does not count, nor does a server that cannot answer just then.
* Homebrew comes last, at the earliest four minutes after the start, and not while its screen is open: nobody has to have seen it for 30 seconds.
  The unit keeps the screen's program running unseen, at times for a whole drive. That does not count as open: the screen says in
  `core/net/permit.h` whether the unit shows it.
* The unit at times starts its services anew, long after itself. That is a start for the updates, too.

**The processor.** Next to the size and SHA-256 that every download is checked for, each program and library in the package is read instruction by
instruction, and refused if this unit's processor lacks one: `sdiv`, `udiv`, `vfma` and NEON unless the unit is known to be a 3.2, ARMv8 floating point always. The
rules are those of `tests/names.py`. A 3.0 has a Cortex-A9; the 3.1's processor is not known and gets the same strict check. Whether a 3.0 could run NEON is not known either. A
refused app can still be updated by hand, unless it is its service, which starts with the unit, that lacks one for certain (all of these but NEON).

To pass: `-mcpu=cortex_a9-neon-d32` in `ihu/toolchain.py`. Next to a plain `-mcpu=cortex_a9` the compiler does not listen to `-mfpu=vfpv3-d16`, and uses NEON.

## Files in `data`

| File | |
|---|---|
| `background` | part 1, part 2 or on, for which version. Not there: off |
| `background-step` | the step that runs now |
| `background-test.txt` | the record of the test |
| `background-off` | why it was switched off, until it is read |
| `background-tried`, `background-last` | the versions that were tried, the apps updated the last time |

`store.log` has it all, in lines that start with `background:`, `cpu:` and `needs:`.
