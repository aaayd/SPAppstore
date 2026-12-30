# Installing without a restart

An app folder that is merely put into `\HDD3\Qt` is noticed at the next start of
the unit. QtArbiter, the unit's app manager, is what installs apps that come over
the air, and it can be asked to do the same with a package of ours. Then the app
is there at once. Read from
`IPILib.dll` of the 3.0 and 3.2 firmware. `core/store/arbiter.c` does it.

## The request

`IPILib.dll`:

```
IPI_RESULT IPI_QtArbiter::NotifyInstall(IPI_QTARBITER_INSTALL_TYPE type, IPI_QTARBITER_INSTALL_INFO info)
```

| | |
|---|---|
| `type` | 0 = update of an installed app, 1 = a new app, 2 = remove |
| `info` | two `NString` (8 bytes each): the app's ID as `"0x0000008C"` (capital digits), the full path of the zip |
| result | 0 = taken. It says nothing about how the installation goes |

* `info` goes by reference (it has a copy constructor) and the function called
  destroys it: the caller must not.
* `NString(const wchar_t *)` is in `NStandardLib.dll`.
* The process needs an `IPI_ExternalInterface`: `GetInstance()`, and if there is
  none, the default constructor on 0x600 bytes that stay.
* The call can hang. It gets its own thread and 15 s.

## The package

The zip as repositories hold it: the contents of the app folder,
`ManifestFile.ini` at the top level. It is put at
`\HDD3\homebrew\Store\qta\<id>.zip`. For an update, `\HDD3\Qt\<id>\data` must
exist.

## What happens, and how it is seen

The order for an update, from the 3.2's `QtArbiter.exe`: unpack, check the free space, read the
manifest, stop the service process, make the folder, copy `data`, copy the files, swap the folders,
delete the old one and the zip. A program that still runs from the folder makes it roll back.

QtArbiter closes the app, unpacks to `\HDD7\Qt\<id>`, swaps `app`, writes the
icons, has OTAManager register the app, and deletes the zip. It never answers:

| Seen | Meaning |
|---|---|
| `\HDD7\Qt\<id>` appears | started |
| it is gone, the zip too, the manifest has the new version | installed |
| it is gone, the zip still there after 8 s | failed and rolled back |
| nothing within 20 s | refused: busy, an app starting, a package it does not like, too many apps |
| no end after 180 s | unknown; the unit is to be restarted |

After a refusal or a roll-back the Store installs the old way, and the app
appears after a restart.

## Removing

The same request with `type` 2 and an empty path. Read in the 3.2's `QtArbiter.exe`, and in its
`OTAManager.exe`, whose own uninstall sends exactly that. QtArbiter stops the app, moves
`\HDD3\Qt\<id>` aside, deletes it with the app's `data`, and takes the app out of its list.

| Seen | Meaning |
|---|---|
| `\HDD3\Qt\<id>` is gone, and still is after 1.5 s | removed |
| it comes back | rolled back |
| it is still there after 20 s | refused |

### An app that is open is not removed

The home screen has four tiles: navigation, media, telephone, other. While one of them holds an app, the unit does not remove that app.
For an app that plays this lasts until another source is chosen. Read in the 3.2's programs; the 3.0's have the same names, and were not
followed further:

* `HMIManager.exe` tells `OTAManager.exe` of each app that comes into a tile or leaves it (`NotifyQtAplStatus`). OTAManager keeps a list of them,
  and its uninstall ends at once for an app in it. The button in the Download Centre is grey meanwhile.
* `QtArbiter.exe` looks at the four tiles itself (`IsFourTileData`) and drops the request without an answer.

No function gives that list to others. But the unit runs an app's screen program (`ViewProcessName`) for as long as it has a tile, and ends it
when it loses the tile. In a car's logs of 26 to 29 December 2026, the removal was refused both times that the app's own screen program was in
the log as running, and no removal went through while it was. Two more refusals have no log of the app from that time.
So Homebrew looks at the list of running programs (`toolhelp.dll`, `core/store/inuse.c`): such an app's button waits, `/api/uninstall` says why,
and a request that the unit has refused does not end in the files being deleted if the app is open by then. The service of an app does not count.

After any other refusal or a roll-back the Store deletes the files itself, and the app leaves the menu at the next restart.

Homebrew removes itself with the same request (`core/store/leave.c`). QtArbiter can only stop a service that it started, so one that
the Store started ends as soon as the request is taken. Nothing can be deleted "the old way" then: the programs would be deleting themselves.
**Not tried on a car yet.**

## Opening an app

```
IPI_RESULT IPI_QtArbiter::RequestActivateQtApplication(NString id, int)
```

Same library and same rules: `id` goes by reference and the function destroys it. QtArbiter refuses while it installs.
It keeps the number with the request; what it is for was not found, and 0 is sent.

Starting an app with the car uses it (`core/store/autostart.c`, `POST /api/autostart?id=0x...`). The Installed list does not offer that any more; an app
that was chosen earlier has a **Starts with car** button there, to switch it off. Only while an app is chosen there, or [updates in the background](background.md) are on, does Homebrew's
own manifest name its service (`ServiceProcessName1`), which is what has the unit start it by itself; as shipped it does not, so a
Homebrew that crashes cannot take the unit down at every start. The line is put in and taken out in the installed manifest, and
in that of an update that waits. It is not known yet whether a unit reads a manifest changed like that at its next start. It is changed in place, so that it is never missing ([background.md](background.md)).

With the line, the unit starts the Store's service about
60 s after it was switched on; 75 s after, the service asks once for the chosen app. The choice is `data\autostart`. If the
unit goes down within a minute of the request, the next start goes without it, so that an app that takes the unit
down can be deselected. A service that starts later than 180 s does nothing.

**Not tried on a car yet.** `store.log` has the lines, starting with `autostart:`.

## State

**Works on the car** (an IHU 3.2, version 0.1.5, 2026-12-24): an app installed this way is there without
a restart, and the Store was updated from 0.1.5 to 0.1.6 this way.
Up to 0.1.9 the wait for a roll-back could end at once (a clock value one millisecond ahead); fixed in 0.1.10.
Removing (since 0.1.8) works on the car too, without a restart (3.2, 2026-12-24). On a PC it is tested with a stand-in for QtArbiter.
