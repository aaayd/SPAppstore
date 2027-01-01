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

/* Counts the files of the screen while that page is shown, so that one sees whether the car is still at it. When all are there, as
 * long as they have to be, it opens the screen itself */
#define SCREEN_FILE_COUNT ((int)(sizeof SCREEN_FILES / sizeof SCREEN_FILES[0]))
static void show_screen(StoreShell *shell, QQuickView *view, const wchar_t *dir);

class Progress : public QObject {
public:
  Progress(StoreShell *s, QQuickView *v, const wchar_t *d, bool opens) : QObject(0), shell(s), view(v), dir(d), there(0), full(0), timer(0), opens(opens) { for (int i = 0; i < SCREEN_FILE_COUNT; i++) had[i] = false; }
  const QMetaObject *metaObject() const override { return qobject_meta_import; }
  void start() { look(); timer = startTimer(2000, Qt::CoarseTimer); }
protected:
  void timerEvent(QTimerEvent *) override
  {
    look();
    if (there < SCREEN_FILE_COUNT || ++full < 2) return;                   /* and a moment later still */
    killTimer(timer);
    ihu_log(L"[store] all %d files of the screen are there now", there);
    if (opens) show_screen(shell, view, dir);
  }
private:
  void look()
  {
    int before = there;
    for (int i = 0; i < SCREEN_FILE_COUNT; i++) {
      wchar_t path[400];
      if (had[i]) continue;
      wsprintfW(path, L"%s%s", dir, SCREEN_FILES[i].name);
      HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
      if (h == INVALID_HANDLE_VALUE) continue;
      had[i] = GetFileSize(h, 0) == SCREEN_FILES[i].size;
      CloseHandle(h);
      if (had[i]) there++;
    }
    if (there != before) ihu_log(L"[store] %d of %d files of the screen are there", there, SCREEN_FILE_COUNT);
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    if (!root) return;
    root->setProperty("total", QVariant(SCREEN_FILE_COUNT));
    root->setProperty("there", QVariant(there));
  }
  StoreShell *shell;
  QQuickView *view;
  const wchar_t *dir;
  int there, full, timer;
  bool opens, had[SCREEN_FILE_COUNT];
};

/* main.qml; if this unit's Qt lacks something it uses, the plain screen: never just a black tile. And if that is missing, the page above */
static void show_screen(StoreShell *shell, QQuickView *view, const wchar_t *dir)
{
  wchar_t path[320];
  bool page = false, tried = false;
  wsprintfW(path, L"%sqml\\main.qml", dir);
  if (!ihu_file_exists(path)) {                            /* the unit writes it as one of the last: the installation did not get to its end */
    ihu_log(L"[store] %s is missing", path);
    page = unfinished(path);
  }
  ihu_log(L"[store] QML: %s", path);
  view->setSource(QUrl::fromLocalFile(qs(path)));
  if (!view->rootObject()) {
    ihu_log(L"[store] main.qml cannot be loaded (see above): the plain screen instead");
    tried = true;
    wsprintfW(path, L"%sqml\\Rescue.qml", dir);
    if (!ihu_file_exists(path)) page = unfinished(path);
    view->setSource(QUrl::fromLocalFile(qs(path)));
  }
  shell_qml_loaded(shell);
  /* Qt remembers what it could not load: then it takes a new start of the program */
  if (page) (new (ihu_alloc(sizeof(Progress) + 64)) Progress(shell, view, dir, !tried))->start();
}

/* Qt's own warnings, QML errors among them, go to the log too */
static void on_qt_message(QtMsgType type, const QMessageLogContext &, const QString &text)
{
  ihu_log(L"[qt %d] %s", (int)type, (const wchar_t *)text.utf16());
}

/* An update of Homebrew is on trial until its screen has come up (core/store/previous.c). Until then this counts how
 * often it was opened: one byte each. The service goes back to the version before when that never helps. */
static int g_opens;
static void count_opening()
{
  wchar_t path[320];
  DWORD put;
  wsprintfW(path, L"%sdata\\trial", g_base);
  if (!ihu_file_exists(path)) return;
  wsprintfW(path, L"%sdata\\trial-opens", g_base);
  HANDLE h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return;
  g_opens = (int)SetFilePointer(h, 0, 0, FILE_END) + 1;
  WriteFile(h, "1", 1, &put, 0);
  CloseHandle(h);
  ihu_log(L"[store] this version is on trial; opened once more");
}

void service_start()
{
  wchar_t path[320];
  wsprintfW(path, L"%sapp\\SPAppstoreService.exe", g_base);
  bool started = ihu_spawn(path, 0);
  ihu_log(L"[store] service start: %d", (int)started);
  if (started) return;
  /* the power may have gone while an update put it into place: the staged one does that when it is started */
  wsprintfW(path, L"%sdata\\update\\ready", g_base);
  if (!ihu_file_exists(path)) return;
  wsprintfW(path, L"%sdata\\update\\app\\SPAppstoreService.exe", g_base);
  ihu_log(L"[store] the staged service puts itself into place: %d", (int)ihu_spawn(path, 0));
}

/* A new version whose service does not run cannot be told to go back, nor do so by itself. The service of the version before is
 * kept for that (core/store/previous.c): started from its folder, it puts its own version back. That is done at the third
 * opening, when four looks in a row have found no service; one that runs has the mutex of pl_single_instance (core/platform/system.c). */
void trial_look()
{
  static const wchar_t KEPT[] = L"\\HDD3\\homebrew\\Store\\previous\\";
  static int gone;
  wchar_t path[320];
  if (g_opens < 3) return;                                 /* OPENS_MAX there */
  HANDLE h = CreateMutexW(0, FALSE, L"SPAppstoreService");
  bool runs = h && GetLastError() == 183;                  /* ERROR_ALREADY_EXISTS */
  if (h) CloseHandle(h);
  gone = runs ? 0 : gone + 1;
  if (gone < 4) return;
  g_opens = 0;                                             /* once for each opening */
  wsprintfW(path, L"%sdata\\trial", g_base);
  if (!ihu_file_exists(path)) return;                      /* its screen has come up in the meantime */
  wsprintfW(path, L"%s0x000000C1.json", KEPT);              /* without it what is there is not whole */
  if (!ihu_file_exists(path)) { ihu_log(L"[store] the service does not run, and no version before is kept"); return; }
  wsprintfW(path, L"%sSPAppstoreService.exe", KEPT);
  ihu_log(L"[store] the service does not run: going back to the version before: %d", (int)ihu_spawn(path, 0));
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
  stick_anew();                                            /* what is wrong with this run is to be read on the stick */
  logs_to_stick(false);                                    /* before anything that can go wrong */
  if (view_self_install()) { logs_to_stick(false); return 0; }
  count_opening();
  mood_ask();
  DWORD tid;
  HANDLE th = CreateThread(0, 0, helper, 0, 0, &tid);
  if (th) CloseHandle(th);

  wchar_t qdir[300];
  wsprintfW(qdir, L"%sqml", dir);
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
  mood_tell();
  show_screen(shell, view, dir);
  ihu_log(L"[store] entering the event loop");
  int rc = QGuiApplication::exec();
  if (permits) permit_stop();
  ihu_log(L"[store] exit %d", rc);
  return rc;
}
