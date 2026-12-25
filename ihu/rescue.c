/* rescue.c - a program that does nothing, for a unit that restarts again and again with Homebrew on it.
 *
 * build.py rescue puts it in the place of both of Homebrew's programs, with a manifest that names no service, so
 * that the unit starts nothing of Homebrew by itself. Should the unit start one all the same, it registers and idles:
 * a program that ended at once might look like a crash. It opens no file and no connection. */
#include <ihu/ihu.h>
#include "../view/args.h"

int svc_qt_run(int *argc, char **argv);              /* view/svc_qt.cpp */

int ihu_main(void)
{
  static prog_args a;
  args_get(&a);
  return a.argc >= 3 ? svc_qt_run(&a.argc, a.argv) : 0;
}
