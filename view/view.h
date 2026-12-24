/* view.h - what the files of the view process share */
#pragma once
#include <ihu/ihu.h>
#include "qt_min.h"

inline void *operator new(unsigned int, void *p) { return p; }

extern const QMetaObject *const qobject_meta_import __asm__("__imp_?staticMetaObject@QObject@@2UQMetaObject@@B");

/* shell.cpp */
class StoreShell;
StoreShell *shell_start(QQuickView *view);           /* before the QML is loaded */
void shell_qml_loaded(StoreShell *shell);            /* after it */

/* network.cpp */
bool permit_start();                                 /* false: the service cannot ask this view for the network */
void permit_stop();

/* self_install.cpp */
bool view_is_staged();                               /* this is the staged copy, started as the installer */
int view_self_install();                             /* 1: this process must end */

/* stick_logs.cpp */
bool logs_to_stick(bool list);                       /* view.log and store.log, to every stick plugged in; true if there is one */
DWORD helper(void *);                                /* thread: starts the service, copies the logs to a USB stick */
extern wchar_t g_base[260];                          /* the package folder, "\\HDD3\\Qt\\0x000000C1\\" */
