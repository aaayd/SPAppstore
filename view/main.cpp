/* main.cpp - the SPAppstore's view process (SPAppstore.exe).
 *
 * QtArbiter starts this when the Store's tile is opened. It
 *   0. opens its log and copies the logs to a USB stick, so that whatever happens next can be read,
 *   1. registers with the unit under the ID on its command line (args.h),
 *      and starts the Store service if the unit has not (stick_logs.cpp),
 *   2. shows qml\main.qml with the unit's own Qt 5.1,
 *   3. answers the HMI (shell.cpp) and the service's requests for the network (network.cpp). */
#include "view.h"
#include "args.h"
#include "../ihu/applog.h"
#include "unfinished.h"                              /* build.py makes it of unfinished.qml */

void operator delete(void *) noexcept {}                 /* nothing here is ever freed */
void operator delete(void *, unsigned int) noexcept {}

static QString qs(const wchar_t *s) { return QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s)); }

/* The page that says how to finish an installation that was interrupted. Qt wants a file, so it is written to the data folder first */
static bool unfinished(wchar_t *path)
{
  wsprintfW(path, L"%sdata\\unfinished.qml", g_base);
  DWORD put = 0;
  HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return false;
  bool ok = WriteFile(h, UNFINISHED, sizeof UNFINISHED - 1, &put, 0) && put == sizeof UNFINISHED - 1;
  CloseHandle(h);
  return ok;
}

/* Qt's own warnings, QML errors among them, go to the log too */
static void on_qt_message(QtMsgType type, const QMessageLogContext &, const QString &text)
{
  ihu_log(L"[qt %d] %s", (int)type, (const wchar_t *)text.utf16());
}

/* An update of Homebrew is on trial until its screen has come up (core/store/previous.c). Until then this counts how
 * often it was opened: one byte each. The service goes back to the version before when that never helps. */
static void count_opening()
{
  wchar_t path[320];
  DWORD put;
  wsprintfW(path, L"%sdata\\trial", g_base);
  if (!ihu_file_exists(path)) return;
  wsprintfW(path, L"%sdata\\trial-opens", g_base);
  HANDLE h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return;
  SetFilePointer(h, 0, 0, FILE_END);
  WriteFile(h, "1", 1, &put, 0);
  CloseHandle(h);
  ihu_log(L"[store] this version is on trial; opened once more");
}

extern "C" int ihu_main(void)
{
  static prog_args args;
  wchar_t dir[260], path[320];
  int n = (int)GetModuleFileNameW(0, dir, 260);
  while (n > 0 && dir[n - 1] != L'\\') n--;
  dir[n] = 0;                                              /* "\HDD3\Qt\0x000000C1\app\" */

  wchar_t base[260];                                       /* the package folder: dir without "app\" */
  int b = n - 1;
  while (b > 0 && dir[b - 1] != L'\\') b--;
  for (int i = 0; i < b; i++) base[i] = dir[i];
  base[b] = 0;
  if (view_is_staged()) {                                  /* the installer of an update: base is "...\\data\\update\\" */
    while (b > 1 && base[b - 2] != L'\\') b--;
    base[b - 1] = 0;
    wsprintfW(path, L"%sview-install.log", base);          /* CE knows no ".." */
    ihu_log_to_file(path);
    applog_start(L"\\HDD3", L"Homebrew", L"view-install");
    ihu_log_also = applog_write;
    view_self_install();
    return 0;
  }
  wsprintfW(path, L"%sdata", base);
  CreateDirectoryW(path, 0);
  wsprintfW(path, L"%sdata\\view.log", base);
  ihu_log_to_file(path);
  applog_start(L"\\HDD3", L"Homebrew", L"view");          /* and to the folder all apps share */
  ihu_log_also = applog_write;
  for (int i = 0; i <= b; i++) g_base[i] = base[i];
  args_get(&args);
  ihu_log(L"[store] view build " ST_BUILD_W L" (version %d) starting in %s with %d arguments: %s", ST_VERSION_CODE, dir, args.argc - 1, ihu_cmdline ? ihu_cmdline : L"(none)");
  logs_to_stick(false);                                    /* before anything that can go wrong */
  if (view_self_install()) { logs_to_stick(false); return 0; }
  count_opening();
  DWORD tid;
  HANDLE th = CreateThread(0, 0, helper, 0, 0, &tid);
  if (th) CloseHandle(th);

  wchar_t qdir[300];
  wsprintfW(qdir, L"%sqml", dir);
  wsprintfW(path, L"%s\\main.qml", qdir);
  if (!ihu_file_exists(path)) {                            /* the unit writes it as one of the last: the installation did not get to its end */
    ihu_log(L"[store] %s is missing", path);
    if (!unfinished(path)) return 2;
  }
  ihu_log(L"[store] QML: %s", path);

  /* Qt objects live for the whole process: allocated generously, never freed */
  qInstallMessageHandler(on_qt_message);
  new (ihu_alloc(1024)) QGuiApplication(args.argc, args.argv, 0x050100);
  QQuickView *view = new (ihu_alloc(1024)) QQuickView(0);
  ihu_log(L"[store] Qt is up");
  view->setResizeMode(QQuickView::SizeRootObjectToView);
  {                                                        /* the whole screen, see-through, as the unit composes apps */
    QSurfaceFormat f = view->window()->requestedFormat();
    f.setSamples(8);
    view->window()->setFormat(f);
    view->window()->resize(768, 1024);
    view->quickWindow()->setColor(QColor(Qt::transparent));
    view->quickWindow()->setClearBeforeRendering(true);
  }
  view->engine()->addImportPath(qs(qdir));

  StoreShell *shell = shell_start(view);
  bool permits = permit_start(view->engine());             /* before the QML asks the service for anything */
  view->setSource(QUrl::fromLocalFile(qs(path)));
  if (!view->rootObject()) {                               /* this unit's Qt lacks something it uses: never just a black tile */
    ihu_log(L"[store] main.qml cannot be loaded (see above): the plain screen instead");
    wsprintfW(path, L"%s\\Rescue.qml", qdir);
    if (!ihu_file_exists(path)) unfinished(path);
    view->setSource(QUrl::fromLocalFile(qs(path)));
  }
  shell_qml_loaded(shell);
  ihu_log(L"[store] entering the event loop");
  int rc = QGuiApplication::exec();
  if (permits) permit_stop();
  ihu_log(L"[store] exit %d", rc);
  return rc;
}
