# Where apps write their logs

Apps write their logs to one shared place on the unit, so that another app can find them all, to show or send them.

```
\HDD3\homebrew\logs\<App>\<program>.log       this run
\HDD3\homebrew\logs\<App>\<program>.1.log     the run before, and so on to .9.log, the oldest
```

For example `\HDD3\homebrew\logs\Weather\view.log`. Homebrew itself writes `Homebrew\view.log` and `Homebrew\service.log`.

This is tested on a PC and in an emulator, not in a car yet.

## If your app writes logs

* Use one folder with the name of your app, in letters and digits, and never change it. Use one file for each program, such as
  `view` for the one with the screen and `service` for one without.
* Make the folders `homebrew`, `logs` and your own if they are not there. Homebrew need not be installed. If `\HDD3` is not there, do not
  make it: write no shared log then.
* Start a new file each time the program starts. Before that, move the older ones one number up and delete the tenth.
* Go on in a new file after 512 KB.
* Do not count on old runs being there. Homebrew deletes `*.log` in the folders of the apps when they were last written to more than 30 days ago;
  the user can choose another time, or never, in its settings (*Delete old logs*). *Clear cache and logs* there deletes all of them at once. A file
  that a program has open stays. So does an old one dated before 2024, from when the unit did not know the time; it goes with the tenth run after it.
* Write plain ASCII text with CR LF at the end of each line, and flush after each line: the unit may lose power at any time.
* Open the file with `FILE_SHARE_READ`, so that others can read it while you write.
* Begin each run with this line, so that it can be told from the others:

  ```
  ==== Weather view, 2026-12-26 09:05:07 UTC by the unit's clock, 71 s after the unit started
  ```
* **Write nothing private**: no position, VIN, network names or passwords. Any app can read these files and may send them on.
* Your app must work the same when the log cannot be written.

### In C or C++

[`ihu/applog.h`](../ihu/applog.h) does all of this. Copy it, include it in one source file of each program, after your declarations of the
Windows functions, and call:

```c
applog_start(L"\\HDD3", L"Weather", L"view");      /* once, at the start */
applog_write(line, length);                        /* each line, with its line end */
```

Its test runs on a PC: `python tests/applog.py`.

## If your app reads them

*Save to USB* on Homebrew's *Logs* page copies the newest of them to a stick, as an example (`core/store/logs.c`).

* List the folders in `\HDD3\homebrew\logs`, and `*.log` in each. Do not count on a fixed list of apps, and ignore other files.
* Open them with `FILE_SHARE_READ | FILE_SHARE_WRITE`, or the log of a running program cannot be opened. Close them soon: a program
  that starts meanwhile cannot move its file, and adds its run to the end of it.
* The names move on at each start, so know a run by its `====` line and not by the name of the file. A file can hold several runs. The
  rest of a long run is in a file that begins without that line.
* The unit's clock may be wrong.
* Delete nothing: the apps that write do that, and Homebrew. A file can be gone the next time you look.
* Ask before you send anything out of the car.
