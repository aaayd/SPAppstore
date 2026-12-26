# SPAppstore

> [!NOTE]
> Yes, this is almost entirely written by an LLM. Do with that what you will.

An app store for Volvo SPA Sensus head units. It shows up in the car as **Homebrew**. Add community
repositories, then install, update and remove apps from the centre display.

> [!CAUTION]
> **Installing unofficial software can permanently damage your car's head unit.** This software is provided as is, with no warranty. You use it entirely at your own risk, and the authors accept no responsibility for any damage. It is only known to work on an **IHU 3.2**.
>
> **IHU 3.0 and 3.1: never install 1.1.3 or anything older.** Owners report that the unit then restarts again and again. Later versions are made to prevent that, but **have not been tried on a 3.0 or 3.1 yet**.
>
> **Does your unit keep restarting?** See [A unit that keeps restarting](docs/car-install.md#a-unit-that-keeps-restarting).
>
> Apps have full access to the head unit. Only add repositories from people you trust.

> [!IMPORTANT]
> **This project is not affiliated with Volvo in any way**, and **no Volvo VBF files or firmware are included or will be provided.** The VBF on the Releases page contains only this app.

## Install

You need a USB stick formatted as **FAT32**.

1. Download `Homebrew_v<version>.vbf` from the [latest release](../../releases/latest). The one that ends in `_update.vbf` is
   for cars that have Homebrew already.
2. Copy it to the **root** of the USB stick, not into a folder. Remove any other `.vbf` files from the stick.
3. Plug the stick into the car.
4. The car offers a **Gracenote** update. That is this app: install it.
5. When it has finished installing, leave the USB stick in, lock the car and leave it for **4-5 minutes**.
6. Unlock the car and turn it back on. Check that **Homebrew** is among your apps.
7. Once you see it there, you can take out the USB stick.

After that, Homebrew can install `.vbf` files from a USB stick by itself, its own updates included, in seconds and without
the steps above: open **Repositories** and press **Install from USB**. The version it replaces is kept, so you can go back.

To find apps, open **Repositories** and press **Discover**: it lists public repositories on GitHub, each with an **Add** button. Touch a repository to see which apps are in it.
[How to keep yours off that list](docs/repositories.md#being-found-or-not).

When two or more apps have a newer version, **Update all** on the **Apps** and **Installed** tabs updates them one after the other. You can
go on using Homebrew meanwhile.

If the car says *"a newer version is installed"*, see [Installing onto a real head unit](docs/car-install.md).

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
* [Automatic builds and releases](docs/releasing.md)
* [Technical notes](docs/technical.md): how it works, what is tested and what is still open

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE.md): use it, change it and pass it on for any noncommercial purpose. Selling it, or
copies or changed versions of it, is not allowed. The source can be read by anyone, but this is not an "open source" licence.

It does not cover the apps in anyone's repository: those are separate programs under their authors' own terms. The code
by others keeps its own licences ([THIRD-PARTY.md](THIRD-PARTY.md)).

## Credits

**Thank you** for your work and for sharing it:

* [OpenIHU](https://github.com/x119/OpenIHU)
* **Saki** ([sensus-capture](https://github.com/sls13n/sensus-capture))
* **madboydwg** ([vbf-usb-pack](https://github.com/madboydwg/vbf-usb-pack))

Licences of the code by others: [THIRD-PARTY.md](THIRD-PARTY.md).

SPAppstore is an independent project. It is not part of, affiliated with or endorsed by OpenIHU or Volvo Cars.
