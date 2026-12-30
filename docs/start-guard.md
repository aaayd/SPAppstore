# A guard for apps with a service

For authors of apps whose manifest names a service (`ServiceProcess1` in `app.conf`). The unit starts it by itself, each time. If it ends
in a fault there, the unit can restart, start it again, and so on. The owner then cannot remove the app any more, and may end up
[at a workshop](car-install.md#a-unit-that-keeps-restarting).

No other program can catch that fault: the unit starts your service, not Homebrew. With this guard your service notices by itself that it did not
get through twice in a row, and takes itself out of the start. Your app stays on the unit and opens as before.

**Tested on the emulated 3.0 and 3.2 only, not in a car.** That the unit reads a manifest that was changed in place at its next start has been seen in cars.

## Putting it in

1. Copy [`ihu/start_guard.h`](../ihu/start_guard.h) into your app. It is one file, for C and C++, and free of conditions (0BSD).
2. Two calls in the service:

```c
#include <ihu/ihu.h>
#include "start_guard.h"

int ihu_main(void)
{
  if (!start_guard_begin()) return 0;   /* the very first line */

  start_everything();
  Sleep(60000);                         /* or a timer: a minute later */
  start_guard_ok();                     /* all of it runs */

  work_until_the_end();
  return 0;
}
```

3. If the service ends by itself, as it should, within the first minute, call `start_guard_ok()` before that too.
4. Optional, a switch in your app's settings, called by your screen's program: `start_guard_on(L"MyService.exe")` says whether the unit starts it,
   `start_guard_switch(L"MyService.exe", 1)` or `0` changes that from the next start on. Show it when it is off, or the owner wonders why nothing happens.

Try it before you publish: write to address 0 after `start_guard_begin()`, on a PC with `tests/arm_unit.py`. `tests/start_guard.py` shows how.

## What it does

| Start | |
|---|---|
| 1 and 2 | it writes one byte to `<app>\data\starting`, then your service runs. `start_guard_ok` deletes the file |
| 3, if the file has two bytes | the `S` of the service's line in `ManifestFile.ini` becomes a `;`, and your service ends at once |
| from 4 on | the unit does not start it |
| after an update of the app | the new manifest has the line again: another two tries |

Only that letter and the one of its `ServicePriorityLevel` line are written, in place, so a power cut cannot damage the manifest.

## What it cannot do

* A fault after `start_guard_ok` is not counted. Call it only once everything that touches the hardware has run.
* A fault before the first line: a library that is missing, or a C++ object that is made before `ihu_main`.
* A car that is switched off within the first minute, twice in a row, counts as two faults. The switch turns it on again.
* If the first two restarts are what the unit does not survive, nothing helps.

Even better is a service that the unit does not start at all: start it from your screen's program. And build for the Cortex-A9, which runs on every
unit. Homebrew refuses an app whose service has instructions that this unit's processor lacks.
