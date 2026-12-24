/* svc_qt.cpp - makes the Store's service known to the unit.
 *
 * The unit's Qt registers a process with QtArbiter when its application object is made and reports
 * it as started when the event loop runs. The service is a Qt program
 * for that reason. The service's own work stays free of Qt and runs on another thread. */
#include <ihu/ihu.h>
#include "qt_min.h"

inline void *operator new(unsigned int, void *p) { return p; }

extern "C" int svc_qt_run(int *argc, char **argv)
{
  new (ihu_alloc(1024)) QCoreApplication(*argc, argv, 0x050100);
  return QCoreApplication::exec();
}
