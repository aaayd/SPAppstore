# How the app runs on the unit

Notes on the unit's own software — QtArbiter, the manifest, the window system —
and what the app has to do to live inside it. This is the environment
[car-install.md](car-install.md) delivers the app into.

## The players

| Thing | What it is |
|---|---|
| **QtArbiter** (`QtArbiter.exe`) | the unit's native app manager: reads manifests, launches view and service processes, owns installation. |
| **IVIExtension.dll** | the HMI widget-state handshake; wraps `QtVictoriaIF`. The screen talks to it to learn its layout and to ask for fullscreen. |
| **QtVictoriaIF.dll** | the lower-level HMI interface. |
| **IPILib.dll** | a ROM module for IPI inter-process calls (phone link, and QtArbiter install notifications). |

The app is two programs, both named by the manifest: the **view**
(`SPAppstore.exe`, the QML screen) and the **service**
(`SPAppstoreService.exe`, the C core that does the network and installs). The
unit starts the view when the tile is opened, and the view starts the service. Only while an app is set to start with the car, or [updates in the background](background.md) are on
does the unit start the service by itself ([qtarbiter.md](qtarbiter.md#opening-an-app)).

## The manifest (`ManifestFile.ini`)

QtArbiter reads this to register the app. The exact layout matters — an earlier,
"cleaner" layout produced a tile that would not open. `ihu/manifest.py`
writes the one that works; the rules learned:

* **UTF-16 with a byte-order mark**, plain line feeds. Not UTF-8.
* **`AppStatus = "Debug"`** in `[Framework]`. Release status behaved differently.
* **`IhuGenerations = "ALL"`**.
* A **`LegacyName`**, and the full per-language `[ApplicationName<LANG>]` and
  `[TTSName<LANG>]` blocks — the long lists in `ihu/manifest.py` (`NAME_LANGS`,
  `TTS_LANGS`), spelled exactly as the unit's own packages spell them (including
  their typos, e.g. `CHINESE_SIMPLIED`, `FLEMMISH`).
* `QtVersionRequirement = 511`, `FormatVersion = 4`.
* `ViewProcessName`, `IconPath`, `IconPathOTA`, `IconPathMinimized`, `AppIcon`
  must all name files that are actually in the package.

### PackageID — pick small, never change

`PackageID` is the app's identity and its install folder (`\HDD3\Qt\0x<ID>\`).

* Use a **small** ID, `0x00000050`–`0x000000FF`. This app uses `0x000000C1`.
  Large / high IDs behaved differently in testing; the working examples all use
  small ones.
* Volvo's own apps have IDs below `0x50`, as far as is known. Nine are, from [one unit's image](https://github.com/sls13n/sensus-sdk/blob/master/docs/Reconstructed_SDK_Documentation.md):
  `0x02` Glympse, `0x05` Weather, `0x06` TuneIn, `0x11` Local Search, `0x14` WikiLocation, `0x17` Volvo ID, `0x26` Yelp, `0x30` Spotify,
  `0x42` voice notes. Other units may have more. Homebrew never takes over an app below `0x50` that it has no record of.
* It must not collide with anything already on the unit, and once units have it,
  never change it (it is also the Store's self-update identity — see
  [updating.md](updating.md)).
* Keep this project's range clear of OpenIHU's — SPAppstore stays independent.

## Launch, and the launch-ID argument

QtArbiter launches the view with a command line like:

```
0x00000004 0x000000c1 "" "" 0:3:1:0:0x0a:2
```

The first token is a **launch ID** (argument index 1 on the unit's Qt), the
second is the PackageID. The unit's `Qt5Core` reads the launch ID from
`argv[2]` to tie the process to the right app slot. Both the view **and** the
service must build a Qt application object from the *real* command line so they
register correctly — that is what `view/args.h` / `svc_qt.cpp` are for. Get the
arguments wrong and the process runs but never attaches to its tile.

`view.log` records the arguments it actually received — always the first thing
to check if a launch misbehaves.

## Loading IVIExtension.dll at runtime, not at link time

`IVIExtension.dll` depends on `Qt5Cored.dll` and `msvcr90d.dll` (debug CRT),
which are **not present** in the firmware. If the view imports IVIExtension
normally, the loader tries to resolve those and the process won't start. So:

* The view **does not** import IVIExtension in its import table. It calls
  `LoadLibrary("IVIExtension.dll")` at runtime (the `@late` mechanism in
  `view/qt.imports`) and resolves the functions with `GetProcAddress`.
* `view.log` shows `IVIExtension.dll loaded` and each `connect ...: ok` when
  this works.

## The window: a full-screen transparent plane and a granted "safe area"

The unit composites a full-screen transparent plane (768×1024) and tells the app
which rectangle it may actually draw in — the **safe area**. From `view.log`:

```
layout x=8  y=320 w=748 h=576  state=3   # home-screen widget area
layout x=10 y=56  w=748 h=856  state=4   # fullscreen area
```

Lessons baked into `view/main.cpp`, `view/shell.cpp` and `qml/main.qml`:

* **Draw a full-screen transparent window** (resize to 768×1024, transparent
  clear colour, `setClearBeforeRendering`). If the app paints an opaque window
  the app-bar region shows as a white band — that was the "white bar" bug. The
  real UI (`Store.qml`) is placed *inside* the granted safe rectangle by
  `main.qml`; everything outside it stays transparent.
* **On the home screen the unit's banner covers the top of the area.** The layout's second
  point tells where the free part begins: `touch=8,499` for the area at `y=320`, so 179
  pixels are under the banner, which takes the taps there, and 748×397 are left. `main.qml` starts the
  app below it, and `Banner.qml` fills the part above with a title. In full screen that point is the area's own corner.
* **Full screen is only asked for by the user**, with the button. Until 0.1.9 the app asked by itself while
  it was in the small place, because taps there did nothing; the banner above was the reason. It
  also asked right after the user had made it small, so it took several taps to stay small.
* **Stay visible between `notifyWillSetWidgetState` and `notifyDidSetWidgetState`.** The first also comes
  when a swipe to another pane begins, the second when it ends. Until 0.1.9 the window was hidden in
  between and the pane was black. Volvo's own apps answer the first with "no capture" and
  keep drawing (sensus-sdk). The window is hidden only when the second says the app has no place any more.

* **The collapsed tile** (layout state 2) shows the name and the picture that the app registers with
  `QIVIBuiltInSystemUI::registerAppDescriptions` (`IVIExtension.dll`): name, spoken name, path of a PNG, slider type 0,
  three zeros, false. The manifest is not used for it. The unit draws the last description over the open app as well, so
  the app registers empty texts when it is open, and gives everything anew after each `notifyWillSetWidgetState`. The strings
  go by address and the function destroys them; each has room for 63 bytes. `view/shell.cpp`, `describe()`; taken from
  sensus-capture (sls13n, MIT), where it works on a car.
* **Who gets a swipe is not known.** Sensus slides its panes when the user swipes over the app, and the pane may be black
  meanwhile. The app changes its tabs with a sideways swipe (`SwipeList.qml`), but whether Sensus then
  leaves the gesture alone has to be seen in a car. `view.log` says `gesture on the tile: N` if the unit passes gestures on.

## Logs

Both programs log. The screen copies these files automatically only to an existing `SPAppstore-auto-logs`
folder on a USB stick (see [car-install.md](car-install.md#reading-back-what-happened) for manual and automatic copies):

* `SPAppstore-store.log` — the service.
* `SPAppstore-view.log` — the screen; also mirrors Qt's own messages via
  `qInstallMessageHandler`.

## Reboot — not working yet

The unit refuses it, so the app has no button for it (removed in 0.1.12). What the test car said:

```
restart: the power manager answered 259
restart: refused, error 1114
```

Tried so far (in `core/platform/unit_ihu.c` `pl_reboot`): `SetSystemPowerState("reset", …)`
returns `259`; `KernelIoControl(IOCTL_HAL_REBOOT = 0x0101003C)` fails with
`1114`. Neither reboots the unit. This is **deferred** — the unit likely wants a
different, privileged path (possibly via IPILib / a ROM service) that hasn't
been reconstructed.
