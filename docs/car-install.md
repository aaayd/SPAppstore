# Installing onto a real head unit

This is the hard part, and most of what is here was worked out against one car.
Read it before changing anything in `tools/deploy-vbf.py` or `build.py car`.

A Volvo SPA Sensus head unit (IHU) runs Windows CE 7 on ARM with Qt 5.1. It has
no app store of its own that we can reach; the only supported way to put files
on it is the **software download**, which reads `.vbf` files from a USB stick.
So an install is: build the app, wrap its files in VBFs of a shape the unit
accepts, copy them to a stick, and let the unit's download install them.

## The two VBF shapes, and which one works

A `.vbf` is a Volvo firmware container: a text header, then CRC-checked blocks.
There are two ways to use one here, and they are **not** interchangeable:

| Shape | Built by | What the unit does |
|---|---|---|
| **USB pack** (`DATA`, part `32218469`) | madboydwg's [vbf-usb-pack](https://github.com/madboydwg/vbf-usb-pack) | Refused on the test car: *"File could not be read: a newer version is installed."* |
| **Deployment** (`SPA_PPLICATION`, part `31667039`) | `build.py car`, `tools/deploy-vbf.py` | **Accepted.** This is the one that installs. |

The deployment shape is the one the unit accepts, so that is what we build for
the car.

## What a deployment VBF actually is

`tools/deploy-vbf.py` builds it and its docstring is the reference; the shape:

* `data_format_identifier = 0x10` — every block is LZSS-compressed (the small
  window encoder/decoder in that file; it is not zlib, it is Volvo's own).
* `ecu_address = 0x1201`, `sw_part_type = EXE`.
* **Block 0 is a text descriptor**, not a file. It is a `SPA_PPLICATION`
  descriptor listing, for each following block, the file name, where it goes
  (`P=` base plus `F=` relative path), its offset `a=` and length `l=`. The
  unit reads this and copies each later block to the named path. **Nothing in
  the firmware is patched** — this is a glorified file copy that the unit trusts
  because it is wrapped as a signed-looking software part.
* The descriptor's `B=` (`CDDB_17_13_300`) and `V=` fields are the values
  a car has accepted. Do not invent others.
* Offsets in the descriptor count block 0 at its *unpacked* size; block
  addresses are the running *unpacked* offset. `deploy-vbf.py check` re-derives
  all of this and refuses to write a file whose numbers don't agree, so if you
  change the builder and the self-check passes, the arithmetic is still right.

`deploy-vbf.py info <file>` prints the header and the file list; `unpack` writes
the tree out as it would land on the unit. Use both to eyeball any build.

## One file, two modules

`build.py car <XX>` (and `deploy-vbf.py pack`) write one file, `<NAME>_v<ver>.vbf`, with part
`31667039` and version `XX`. Its descriptor lists two modules (`M=02`), each with its own `P=`,
size and CRC-32:

| Module | Carries | Lands at |
|---|---|---|
| 1, `P=HDD3\deploytemp\` | the whole app folder | `\HDD3\Qt\0x<PackageID>\app\...` |
| 2, `P=SD\deploytemp\` | the two launcher icons | `\SD\Qt\APPICON`, `\SD\Qt\OTAICON` |

Up to 0.1.15 these were two files, plus `Z_appVersion.vbf`, which raised the installed version by one
letter. That set is proven on the car. **The single file is not car-tested yet**: its paths and fields are those
of the two files, and several modules in one VBF is how sensus-capture's nine-module package is made.
A missing icon alone cannot tell you whether the unit copied the second module. One owner found
[Homebrew under System before it appeared in Apps](https://github.com/aaayd/SPAppstore/issues/31#issuecomment-8191131122).
[Another reported that it started working later](https://github.com/aaayd/SPAppstore/issues/60#issuecomment-8250818662).
Neither report establishes how long it takes or what makes the icon appear.

## Compared with vbf-usb-pack

Both go through the unit's software download. Its handling of the [music database](#usb-updates-and-gracenote) matters even when the VBF contains only app files.

| | `build.py car <XX>` | vbf-usb-pack |
|---|---|---|
| Part, type | `31667039`, `EXE` (as Volvo's own Gracenote file) | `32218469`, `DATA` |
| Data | LZSS (`0x10`) | as it is (`0x00`) |
| Modules | one for the app, one for the icons | one for each file |
| Writes to | the app's folder, `\SD\Qt\APPICON`, `\SD\Qt\OTAICON` | the app's folder only |

`build.py car <XX> usb-pack` writes the second kind; for the same files it gives the same bytes as `vbf_pack.py`. It is not the
default, because the test car (3.2) refused that container, and because the restarts on the 3.0 and 3.1 do not come from the
container: the files had arrived, or nothing of Homebrew could have been started.

## USB updates and Gracenote

Some owners saw a database error when changing tracks after a USB installation
([#17](https://github.com/aaayd/SPAppstore/issues/17), [#64](https://github.com/aaayd/SPAppstore/issues/64)).
The full and update VBFs of 1.6.0 and 1.7.0 use the music database part number `31667039` and contain no replacement database.
On one IHU 3.0 software version the car's Gracenote installer can clear the database folder before copying files.
We do not know whether that happened in either car.

Once Homebrew opens, use its own updater or [USB reader](#once-homebrew-is-on-the-unit-installing-from-a-stick-without-the-software-download).
Both avoid the car's Gracenote installer. This does not repair an existing error. First installation and some recovery procedures
still use the car's installer.

## Processors: build for the Cortex-A9

An IHU 3.0 is an R-Car H1 with a Cortex-A9, a 3.2 an R-Car H2 with a Cortex-A15. The A9 has no instruction for dividing whole
numbers (`sdiv`, `udiv`) and no fused multiply (`vfma`). Up to 1.1.2 everything was built for the A15, and the service divides
in its first log line: on an emulated A9 it ends right there with an invalid instruction, on an A15 it runs. Up to 1.1.2 the
unit starts that service by itself after each start, which fits the restarts that owners report. Later versions are only started
that way while an app is set to start with the car. It has not been confirmed with a log from such a
unit, and the processor of the 3.1 is not known.

`ihu/toolchain.py` now builds for the A9, with the division in `ihu/divide.s`, and stops the build when a program holds one of
those instructions. The A15 runs the same programs.

## A unit that keeps restarting

**One owner of a 3.0 reports that it ended the restarts**, after several tries to be quick enough
([#36](https://github.com/aaayd/SPAppstore/issues/36)); nothing more is known from cars. [`Homebrew_rescue.vbf`](https://github.com/aaayd/SPAppstore/releases/latest/download/Homebrew_rescue.vbf)
(`build.py rescue <XX>`, 2.5 kB) goes in the same way Homebrew did. It is
one file, a manifest that names no service, so the unit has nothing of Homebrew to start by itself. The
programs stay as they are: opening Homebrew can still make the unit restart once.

1. FAT32 stick, only this file on it, in the root. Not `_update.vbf`: that kind needs the service that does not run.
2. Put it in with the car off, then start the car and accept the update as soon as it is offered.
3. Leave the stick in, lock the car, wait 5 minutes.
4. Start the car. When the unit stays on, it worked. Do not open Homebrew: it is still the version that crashes.
5. Whether a later version runs on a 3.0 or 3.1 is not known yet. To try one, put `Homebrew_v<version>.vbf` in the same way.

It takes only Homebrew's own service out of the start. If another app's service makes the unit restart, it does not help. Once the unit stays on
and Homebrew opens, [the recovery stick](background.md#the-recovery-stick) stops the services of all apps that Homebrew installed.

It can only work if the offer comes before the next restart. If it does not: **Settings, System, Factory reset**, if the unit
stays up long enough for it. That erases personal data, and it is not known whether it removes `\HDD3\Qt`. After that it is a
workshop with VIDA (an IHU software reload).

**When another app's service is the reason,** `python tools/app-rescue.py <the app's zip or folder> <XX> <output folder>` makes the same kind of
file for that app: its manifest without the service. It goes in the same way. Only for an app that is on the unit, and not tried in a car.
Its author can make it for others.

**What prevents it.** Homebrew reads the programs that the unit starts by itself before it installs an app, also with *Override IHU checks*, and
refuses the app when one of them cannot run here for certain:

* It has an instruction that this IHU's processor lacks (`service_check` in `core/store/cpu.c`).
* A library that it is linked to is neither next to it in the app nor on the unit, or a function is not in that library (`core/store/needs.c`). Windows CE does not
  start such a program at all, so nothing in the app itself can help. The libraries that the app brings are read in the same way. None of them is run for that.

What cannot be told goes in, and `store.log` says so in a line that starts with `needs:`: a library in the unit's ROM can be seen but not read, so only
three of them (`coredll.dll`, `ws2.dll`, `Qt5Core.dll`) are asked for functions, and only by name; and a library counts as missing only on a unit where Homebrew sees all those
that every unit has. **Whether it sees them in a car is not known yet.** The line *needs: the unit's libraries are in ...* tells. If it does not, no app is refused for a missing library.

A service can end for other reasons that nobody can see beforehand, and an app
that came to the unit another way is not looked at. `tests/part_restarts.py` switches an emulated unit on again and again with such an app.

**Which rescue file, and what goes in after it.** The unit may refuse one whose letters are not higher than the last ones it took (not
tried in a car with these files). Each release page names the letters of its Homebrew.

* Up to build 31 the rescue file always has `BT`, which is lower than the `DF` of 1.6.0. From build 32 (`DH`) on each build has a
  rescue file of its own, with the next letters after its Homebrew's.
* Take the rescue file from the page of the build that is in the car. If that build is older than `DH`, or you do not know its
  letters, take the one of the latest release. A beta built after that release has higher letters: for it take the beta's own.
* If the unit then refuses the normal file (`Homebrew_v<version>.vbf`) of the same build, whose letters are lower, it takes that of a later build.

## Getting Homebrew back

When it was uninstalled by mistake, or does not open any more. This goes by the reports of owners ([#31](https://github.com/aaayd/SPAppstore/issues/31)).

1. If it still opens: the "i", **Versions**, goes back to the version before. If only its screen fails, open it three times and leave it open
   for two minutes each time ([updating.md](updating.md#when-the-new-version-does-not-work)).
2. Otherwise take the full file, `Homebrew_v<version>.vbf`, of a **newer** version than the last one you put in from a stick. The car
   refuses that very one, also after Homebrew was uninstalled. Up to 1.7.0 and in some betas after it, the car also refuses the full file after the `_update.vbf` of the same version. If there is no newer release yet, take that of a newer beta from the
   [list of releases](https://github.com/aaayd/SPAppstore/releases). Updates made inside the app do not count: the car does not notice those.
3. Put it in as [the first time](../README.md#install), and do not open Homebrew before: one that runs cannot be written over.

**What comes back.** The settings and the repositories are still there if Homebrew only did not work. Uninstalling deletes both. The apps stay on
the unit either way, but after an uninstall Homebrew does not know them as its own any more, and leaves them alone.

**A stick to keep.** There is none that brings Homebrew back in every case, as it has to have later letters than what the car had last.
The rescue file of a build has later ones than its Homebrew, so that can be kept, for [restarts](#a-unit-that-keeps-restarting).

## Version letters — the thing that bites you

> The unit skips a software part whose version it already has.

`sw_version` is two capital letters (`AA`, `AB`, ... `AY`, `BA`, ...). If you
ship version `AM` and then build `AM` again, the unit looks at the part number,
sees it already has `AM`, and **refuses** — that is the *"a newer version is
installed"* message. So:

* **Every car build must use letters higher than any you have installed before.**
  `build.py car <XX>` makes you pass them so you can't forget.
* Keep climbing, never reuse. Automatic builds take the next ones by themselves ([releasing.md](releasing.md)).

The message alone does not tell you the cause. Check the stick first:
`python tools/usb-stick.py --first-install <stick>` checks the files without changing them.
It cannot read the car's history.

For 1.7.0, the full file and `_update.vbf` share a part number and letters (`31667039` and `FO`).
The update leaves files for an existing Homebrew service
to pick up. If the car accepted it before Homebrew was installed, it can remember the letters
even though no app appears. Renaming the file does not help. Use the **full** file of a newer
release. If neither file was accepted, check for [hidden files](#hidden-_-file-that-fails-the-install-with-newer-version-has-been-installed-error)
and report the exact file name, the check result, the IHU version and when the message appeared.

## Gracenote database error

Some units say *"Gracenote database error. Reinstall the database or contact a Volvo dealer"* after an installation from a USB stick, mostly when
music plays over Bluetooth. Owners of an IHU 3.0, a 3.1 and of cars from 2019 reported it (#17, #64), also with other apps that came in this way.

**Why, most likely:** the VBF has the part number of Volvo's music database, `31667039`, as the unit takes no other file from a stick so easily. The
unit then notes our version letters for a database that has not changed, and the two no longer agree. That is what
[another developer](https://github.com/x119/OpenIHU/issues/9) found. It is not proven: the installation could also harm the database itself.

**What helps:** Volvo's own file, `31667039` version `AA`, from its [support page](https://www.volvocars.com/uk/support/downloads/gracenote/). It is
2 GB, and the unit takes it although its letters are lower. It removed the message in several cars. Whether Homebrew stays in the car then has not been
reported; there is no known reason why it should not. Do not uninstall it first.

**Afterwards** update Homebrew and the apps inside Homebrew: that does not touch this part. Each installation from a stick that the car itself offers
as a *Gracenote* update can bring the message back.

## Hidden `._` file that fails the install with "Newer version has been installed" error

A **macOS** quirk, and a second cause of the *"a newer version is installed"*
message that has nothing to do with the version letters above. When you copy the
VBF onto a FAT32 stick, macOS also drops a hidden sidecar next to it —
`._Homebrew_v1.0.0.vbf`. The unit reads that junk file as a broken second VBF
and aborts, with *"File could not be read / a newer version has been installed."*

The rule: the stick's root must hold **only the real `.vbf`**, nothing else that
looks like one.

**macOS** — remove the sidecar, then eject:

```sh
dot_clean -m /Volumes/YOUR_STICK
```

Do it after the last file was copied. You can also type `dot_clean -m` and a space, and drag the stick's icon into the Terminal window instead of
typing its name. Copying in another way does not help: `cp`, `cp -X`, `cp` with `COPYFILE_DISABLE=1` and `cat` all left a `._` file on a FAT32
volume (macOS 27.2).

**Windows / Linux** — you won't create this file yourself, but if the stick ever
passed through a Mac, delete any leftover `._*` files:

```sh
del /a "X:\._*"                   # Windows (cmd)
rm -f /media/you/YOUR_STICK/._*   # Linux
```

Then confirm the root holds only the real `.vbf` (`ls -la`, `dir /a`, no `._`
twin). Confirmed on IHU 3.2 — after that the stock `build.py car <XX>` VBF
installs first try, no version bump needed.

## Over a Homebrew that is on the unit

The unit writes the files one by one over the old ones. Up to 1.1.2 Homebrew's service runs from soon after the start
of the unit, later ones from the first time Homebrew is opened, and its program cannot be written over then. The unit stops there with *"could not be read, check the USB memory"*, on
every try, and leaves a mix: the files before `SPAppstoreService.exe` are new, the rest is old. Seen on the car with 1.0.2
over 1.0.0; Homebrew went on working.

If Homebrew opens, update inside the app. If installation was interrupted and Homebrew cannot open,
`python tools/usb-stick.py --interrupted-install <stick> <file>` puts the update file in the root.
This still goes through the Gracenote installer. To build that file:

```sh
python build.py car <XX> update   # build/car/Homebrew_v1.1.0_update.vbf
```

It puts everything into `data\update`, where a downloaded update goes too, and the service puts it into place when it
starts the next time (`core/store/update.c`): with the unit up to 1.1.2 and when an app starts with the car, else when Homebrew
is opened. Homebrew may close by itself once then; open it again. It put 1.0.2 over a running 1.0.0 in a car (IHU 3.2). It does
nothing on a unit without Homebrew. When it was put into such a unit by mistake, the full file comes after it, and needs later letters: `car <XX> update <WW>`
gives the update file letters of its own, earlier than `XX`. Automatic builds do so ([releasing.md](releasing.md)).

## Building and putting it on the stick

```sh
python build.py car BH          # BH = new, higher-than-last version letters
```

That produces `build/car/Homebrew_v1.0.0.vbf`.

Copy that file to the root of a FAT32 USB stick, and take older VBFs off it.
`python tools/usb-stick.py --first-install <stick> <file>` checks for the full Homebrew file before copying it,
reads it back, removes AppleDouble `._*.vbf` files and says what else is wrong. Omit `--first-install` for a rescue stick. Nothing else
needs to be there; leftover `SPAppstore-*.log` files from a previous run are the
unit's logs (see below) — move them off and keep them, don't ship them back.
A half-written VBF fails the unit's CRC and wastes a trip to the car.

On the unit: insert the stick, open the software-download / installation screen,
and let it install. Expect one prompt. After it finishes, the app
is at `\HDD3\Qt\0x000000C1\app\` and its launcher icon is on the home screen.

## Once Homebrew is on the unit: installing from a stick without the software download

Since 1.0.4 Homebrew reads VBFs itself. Leave the root free of VBFs (including hidden `._*.vbf` files).
For a Homebrew update, put one full or update file in a folder called `Homebrew` on a FAT32 stick.
`python tools/usb-stick.py --in-app <stick> <file>` does this and reads it back. Omit `<file>` to check without writing.
If the car offers a Gracenote update, decline it. Open Homebrew, **Repositories**, **Install from USB**, then **Homebrew**.
Check the version and press **Update**. The computer cannot check which version is already on the unit.
Each file is listed with the name on its tile, its picture and version (a file that holds no app
with its file name and the reason). Other apps go in through the unit's app manager. For Homebrew itself,
the service starts again to apply the update. No part number or version letters are checked and no internet is needed.

Before anything is changed: every checksum in the file (each block's, and that of the whole), one app in it, under the
ID its manifest names, the program there and made for this kind of unit, room on the unit. A VBF says nothing about which
IHUs it is for, unless a repository lists the same app, and nothing about who made it.

**Going back.** The version that is replaced is kept in `\HDD3\homebrew\Store\previous` first; if that fails, nothing is
installed. *Versions* under **Apps**, **Manage** (for Homebrew: on the info page) goes back to it. One version is kept for each
app, without its saved data, and it goes when the app is uninstalled or gets an update from a repository. Homebrew goes
back by itself as well: see [updating.md](updating.md).

Tested on a PC only (`tests/part_usb.py`, `tests/part_usbself.py`); not tried in a car yet.

## Taking Homebrew off the unit

**Remove the apps first**, under **Apps**, **Manage**. Uninstalling an app deletes its saved data too.
Then tap the gear and **Remove Homebrew** at the end of the list (`core/store/leave.c`). This last step has not been tried in a car yet.
Removing Homebrew from Sensus first leaves the other apps on the unit and loses Homebrew's record of them.

* **Uninstall is grey.** An app can still be open on another tile. For Android Auto+, park, disconnect the phone
  (including wireless projection), switch to the radio and open another app or the car's navigation.
  Wait for the moving bars to disappear, then try again. An [IHU 3.0 owner](https://github.com/aaayd/SPAppstore/issues/31#issuecomment-8225882521)
  was able to remove Android Auto+ in Sensus after getting it out of the background.
* **Homebrew was already removed.** If you only want to remove the remaining app, look for it in Sensus first.
  If Homebrew is back, refresh the trusted repository that has the app. Since 1.7.29-test, **Install** in **Apps**
  can offer to take over a matching app. This build also lists it under **Manage**. Check the source and version:
  accepting installs that version and keeps the app's data. Cancel changes nothing. Once it is managed, you can
  uninstall it. Leave factory apps alone. Taking over an app has only been tested on emulated units.

Homebrew asks the unit's app manager for it with the request that removes any other app ([qtarbiter.md](qtarbiter.md#removing)).
Gone then: `\HDD3\Qt\0x000000C1` with the settings, the two launcher icons, and `\HDD3\homebrew\Store`. What stays:

* the logs in `\HDD3\homebrew\logs`, of Homebrew and of other apps. **Clear cache and logs** deletes all but those that are open;
* the version letters that the unit's software download noted for part `31667039`. To put Homebrew on again, use a VBF with later letters;
* apps that Homebrew has no record of, including those left by an earlier installation.

If the unit does not do it, Homebrew is still there and says so, at once or when it is opened after the next start of the unit.

## Reading back what happened

**If you use 1.7.0, 1.7.29-test, 1.7.53-test, 1.7.58-test or 1.7.61-test**, use an empty spare stick and wait for shutdown
before removing it. These versions can replace logs with the same names in the root of any stick.
In 1.7.53-test, 1.7.58-test and 1.7.61-test a manual save normally stops automatic copies. In simulation, if the pause
could not be recorded or a later scan failed, copies continued even after the screen said it was safe to unplug.

On builds with the `SPAppstore-auto-logs` feature:

**With the screen working**, plug in a single ordinary stick and tap the "i", **Logs**, **Save to USB**.
Wait for the result. Each save gets a new folder, `SPAppstore-logs\0001` and so on. This does not turn on automatic copies.
Saving waits for a copy in progress. When Homebrew says you can take the stick out, automatic copies to all sticks
stop until Homebrew sees all sticks removed or you open it again. If it asks you to leave the stick in, wait for shutdown.

**If the screen does not come up**, use a separate stick for diagnostics:

1. On a computer make an empty folder called `SPAppstore-auto-logs` at the root of the stick.
2. Plug it in before opening Homebrew. Homebrew copies `SPAppstore-view.log` and `SPAppstore-store.log`
   into that folder, and `SPAppstore-view-install.log` if present. It replaces those files on each copy.
3. Leave the stick in while the unit is running. Copies can repeat every ten seconds for about two minutes
   after opening Homebrew or detecting a prepared stick.
4. Once the unit has shut down, take the stick to a computer. Rename or remove `SPAppstore-auto-logs`
   before using that stick for anything else. Homebrew never creates that folder itself.

`store.log` is the service: clock, cert roots, repositories, downloads, the
internet attempts, update checks, reboot attempts. `view.log` is the screen:
arguments it was launched with, QML load, the layout rectangle the unit granted,
fullscreen requests, frames. Between them they tell you almost everything; get
in the habit of pulling them after every car test.

## What is proven, and what isn't

Proven on the car: the deployment VBF installs (as separate files for app and icons); the app registers and launches;
the manifest layout in `ihu/manifest.py` opens (an earlier layout gave a
tile that wouldn't open); the app draws in its granted area and holds fullscreen.

Going online works since build BA (see [internet.md](internet.md)).

Not proven / open: the reboot
button (see [the-unit.md](the-unit.md)); self-update on a unit (see
[updating.md](updating.md) — only tested on PC).
