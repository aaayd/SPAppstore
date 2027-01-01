/* view.h - what the files of the view process share */
#pragma once
#include <ihu/ihu.h>
#include "qt_min.h"

inline void *operator new(unsigned int, void *p) { return p; }

extern const QMetaObject *const qobject_meta_import __asm__("__imp_?staticMetaObject@QObject@@2UQMetaObject@@B");

/* main.cpp */
void service_start();
void trial_look();                                   /* every ten seconds: does a new version's service run */

/* shell.cpp */
class StoreShell;
StoreShell *shell_start(QQuickView *view);           /* before the QML is loaded */
void shell_qml_loaded(StoreShell *shell);            /* after it */
extern bool g_shown;                                 /* the window can be seen; the unit keeps the program running without */

/* network.cpp */
bool permit_start(QQmlEngine *engine);               /* false: the service cannot ask this view for the network */
void permit_stop();

/* notices.cpp */
void notices_init(QIVIBuiltInSystemUI *ui, HANDLE ivi);
void notices_tick();                                 /* with each look at what the service wants */
void notices_stop();

/* mood.cpp */
void mood_ask();                                     /* asks the unit for the colour of its mood light, beside everything else */
void mood_wait();                                   /* until that is done, but not for long */
int mood_light();                                   /* the colour as it is now, 2 to 8; 0: the usual ones */
bool mood_off();                                    /* the user does not want it */

/* self_install.cpp */
bool view_is_staged();                               /* this is the staged copy, started as the installer */
int view_self_install();                             /* 1: this process must end */

/* stick_logs.cpp */
bool logs_to_stick(bool list);                       /* view.log and store.log, to every stick plugged in; true if there is one */
void stick_anew();                                   /* forgets that the logs were saved to the stick and it may be taken out */
DWORD helper(void *);                                /* thread: starts the service, copies the logs to a USB stick */
extern wchar_t g_base[260];                          /* the package folder, "\\HDD3\\Qt\\0x000000C1\\" */
