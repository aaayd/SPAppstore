# SPAppstore

> [!NOTE]
> Yes, this is almost entirely written by an LLM. Do with that what you will.

An app store for Volvo SPA Sensus head units. It shows up in the car as **Homebrew**. Add community
repositories, then install, update and remove apps from the centre display.

> [!CAUTION]
> **Installing unofficial software can permanently damage your car's head unit.** This software is provided as is, with no warranty. You use it entirely at your own risk, and the authors accept no responsibility for any damage. **IHU 3.0, 3.1 and 3.2 are all fully supported.**
>
> **IHU 3.0 and 3.1: never install 1.1.3 or anything older.** Those old versions can make the unit restart again and again. Use the [latest release](../../releases/latest).
>
> **Does your unit keep restarting?** See [A unit that keeps restarting](docs/car-install.md#a-unit-that-keeps-restarting).
>
> Apps have full access to the head unit. Only add repositories from people you trust.

> [!IMPORTANT]
> **This project is not affiliated with Volvo in any way**, and **no Volvo VBF files or firmware are included or will be provided.** The VBF on the Releases page contains only this app.

## Install

**Homebrew already opens?** Update inside the app. For an offline update, put the newer full or `_update.vbf` file
in a **Homebrew** folder on a FAT32 stick. Leave the root free of VBFs. `python tools/usb-stick.py --in-app <stick> <file>`
prepares the folder and checks the stick. Give it the root of the stick, for example `E:\` on Windows.
Decline any Gracenote prompt. In Homebrew open **Repositories → Install from USB → Homebrew**.
Check the version and press **Update**.

**First install:** the car handles this as a Gracenote update. Some owners have since seen a
[Gracenote database error](docs/car-install.md#usb-updates-and-gracenote) when changing tracks.

> [!IMPORTANT]
> **Do not hurry: the message at the top goes away before the installation is finished.** Pull the screen down to see whether something is still
> installing. Until nothing is, leave the stick in and the car on. If installation stops early, you may see the icon but only a circle when you open it.

You need a spare USB stick formatted as **FAT32**, with no personal files on it, and about 20 minutes.

1. Use `Homebrew_v<version>.vbf` from the release you chose ([latest stable release](../../releases/latest)). Not the one that ends in `_update.vbf`, which is
   for cars that have Homebrew already, and not `Homebrew_rescue.vbf`.
2. Copy it to the **root** of the USB stick, not into a folder. Remove any other `.vbf` files from the stick.

   **On a Mac**, do this after copying, every time. The Mac puts a hidden file that starts with `._` beside it, which the car takes for a broken one:
   - Open the Terminal app and type `dot_clean -m` and a space.
   - Drag the stick's icon into the Terminal window and press Enter.
   - Eject the stick before you pull it out.

   [More about it](docs/car-install.md#hidden-_-file-that-fails-the-install-with-newer-version-has-been-installed-error)
3. Plug the stick into the car.
4. The car offers a **Gracenote** update. That is this app: install it.
5. **Pull the screen down and wait until nothing is installing any more**, also if the message at the top is gone.
6. Leave the USB stick in, lock the car and leave it for **10 minutes**.
7. Unlock the car and turn it back on. Check that **Homebrew** is among your apps.
8. Connect the car to the internet over Wi-Fi or a phone's hotspot, then open Homebrew to get the list of apps.
   **Wait for the unit to shut down before removing the stick.** Some releases, including 1.7.61-test,
   can still [copy logs to the stick](docs/car-install.md#reading-back-what-happened) after the screen appears.

With Python and a copy of this project, `python tools/usb-stick.py --first-install <stick> <file>` does step 2.
It checks the contents even if the file was renamed, and stops if another VBF is in the root.
Leave out `<file>` to check a stick you have already made.

**A tip:** put `Homebrew_rescue.vbf` of the same release on a second stick and keep it. If the unit ever keeps restarting, there is little time.

### If something goes wrong

If you see **Already installed**, note whether this was the first attempt and whether you ever saw installation progress.
Once nothing is installing, check both **System** and the whole **Apps** list for Homebrew. The icon can appear later.
If you need help, include what you saw in each list, the exact message, the file name and its size in bytes.
You can check all of this without trying another file.

| | |
|---|---|
| Homebrew shows only a circle, or the car goes back to another page | If installation was interrupted and Homebrew cannot open, put only `Homebrew_v<version>_update.vbf` of the [latest release](../../releases/latest) in the root (`python tools/usb-stick.py --interrupted-install <stick> <file>`) and repeat steps 3 to 8. **Do not uninstall Homebrew.** This has helped two owners |
| The icon is not there | Look through the whole list of apps, wait ten minutes, and move one of the icons. For one owner it came after installing one of Volvo's own apps. **Do not uninstall Homebrew because of it** |
| *"Cannot reach raw.githubusercontent.com"*, or there are no apps to install | Most likely the car has no internet. Connect it to Wi-Fi or a phone's hotspot and open Homebrew again |
| *"Already installed"* or *"a newer version is installed"* | A hidden `._` file on the stick, which a Mac makes (step 2 above), or it is the version the car was given last: it does not take that a second time, also after Homebrew was uninstalled. Up to 1.7.0 this is also so when the `_update.vbf` of that version was put in by mistake: take the full file of a newer version |
| *"Gracenote database error"* while music plays | The car takes Homebrew's file for a new music database. Volvo's own [Gracenote file](https://www.volvocars.com/uk/support/downloads/gracenote/) (2 GB) puts it right. [More about it](docs/car-install.md#gracenote-database-error) |
| Homebrew was uninstalled, or does not open any more | [Getting Homebrew back](docs/car-install.md#getting-homebrew-back) |
| An update does not work | Open Homebrew three times and leave it open for two minutes each time: it goes back to the version before by itself |
| The unit keeps restarting | [A unit that keeps restarting](docs/car-install.md#a-unit-that-keeps-restarting) |

Homebrew can also install other apps from a stick. It keeps the version it replaces when you
[update inside the app](docs/updating.md), so you can go back.

To find apps, open **Repositories** and press **Discover**: it lists public repositories on GitHub, each with an **Add** button. Touch a repository to see which apps are in it.
[How to keep yours off that list](docs/repositories.md#being-found-or-not).

**Add repositories automatically**, on the same tab and in the settings, adds everything Discover finds, whenever Homebrew is opened. It is off
as shipped, and installs nothing. A repository you remove is not added again.

On the **Apps** tab, tap the button of every app you want: they are downloaded and installed one after the other, and each shows how far it is. A tap on the app itself opens its page: what is new, and what its author
wrote and shows about it.
When two or more apps have a newer version, **Update all** in the **Apps** section updates them one after the other. You can
go on using Homebrew meanwhile.

**Update in the background** in the settings does that by itself when the car starts, for Homebrew too. It is off as shipped, begins with a
test run, and switches itself off if anything crashes. [How it works](docs/background.md)

**Notifications** in the settings has the car tell you about updates, new apps and new repositories, and about each app that is installed or updated. They
are on as shipped, and each kind has its own switch. For new repositories Discover searches once a day; switch *New repositories* off to
stop that. [How it works](docs/technical.md#repositories)

If the car says *"a newer version is installed"*, see [Installing onto a real head unit](docs/car-install.md).

For logs, tap the **i**, **Logs**, **Save to USB**. If the screen will not open, [prepare a stick for automatic logs](docs/car-install.md#reading-back-what-happened).

## Build it yourself

You need Python 3.9 or newer, Git and an internet connection for the first build.

```sh
pip install ziglang
python build.py car <XX>
```

Replace `<XX>` with two capital letters, such as `BC`. They must be higher than any you have installed
before, or the car refuses the file.

The finished VBF is in `build/car/`. Install it with the steps above.

## Logs: one place for all apps

Homebrew, Doom and Weather write their logs to one shared place on the unit, each in a folder of its own:

```
\HDD3\homebrew\logs\<App>\<program>.log
```

**If you make an app, please write its logs there too**, so that they can all be found together. [Where apps write their logs](docs/logging.md)
has the rules and a C file that does it for you.

## More information

* [Making and adding repositories](docs/repositories.md)
* [Get your app listed by default](https://github.com/aaayd/SPAppstore-Repo#add-your-app): make a pull request to SPAppstore-Repo
* [Where apps write their logs](docs/logging.md): for everyone who makes an app
* [Updating the app](docs/updating.md)
* [Updates in the background](docs/background.md)
* [What Homebrew shares, if you say yes](docs/telemetry.md): the full list, and what is never sent
* [Translating Homebrew](docs/translating.md), or adding a language of your own
* [Automatic builds and releases](docs/releasing.md)
* [Technical notes](docs/technical.md): how it works, what is tested and what is still open

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE.md): use it, change it and pass it on for any noncommercial purpose. Selling it, or
copies or changed versions of it, is not allowed. The source can be read by anyone, but this is not an "open source" licence.

> [!IMPORTANT]
> **It is strictly against the licence of this software to charge people for installing it.** The same goes for charging for, or for
> installing, any application that implements the repository solution of this software, in whole or in part, changed or not.

It does not cover the apps in anyone's repository: those are separate programs under their authors' own terms. The code
by others keeps its own licences ([THIRD-PARTY.md](THIRD-PARTY.md)).

## Credits

**Thank you** for your work and for sharing it:

* [OpenIHU](https://github.com/x119/OpenIHU)
* **Saki** ([sensus-capture](https://github.com/sls13n/sensus-capture))
* **madboydwg** ([vbf-usb-pack](https://github.com/madboydwg/vbf-usb-pack))

Licences of the code by others: [THIRD-PARTY.md](THIRD-PARTY.md).

SPAppstore is an independent project. It is not part of, affiliated with or endorsed by OpenIHU or Volvo Cars.
