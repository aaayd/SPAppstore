/* network.cpp - the network permit: answers the service's requests to register a host with the unit's
 * network framework, QtVictoriaIF.dll (permit_view.h has the sequence). And it keeps Qt's own network access
 * switched on, which the screen needs to talk to the service. */
#include "view.h"
#include "permit_view.h"

static stream_calls g_stream;
static PermitView g_permit;

static void permit_logger(const char *text, const char *host, int value)
{
  wchar_t w[420];                                          /* ihu_log takes wide text only */
  int n = 0;
  while (*text && n < 100) w[n++] = (wchar_t)*text++;
  w[n++] = L' ';
  while (*host && n < 419) w[n++] = (wchar_t)*host++;
  w[n] = 0;
  ihu_log(L"[permit] %s: %d", w, value);
}

/* 0 when all of it is there, else what is wrong */
static const char *load_stream()
{
  HANDLE m = LoadLibraryW(L"QtVictoriaIF.dll");
  if (!m) { ihu_log(L"[permit] QtVictoriaIF.dll cannot be loaded, error %u", GetLastError()); return "QtVictoriaIF.dll is unavailable"; }
  *(void **)&g_stream.instance = GetProcAddressW(m, L"?GetInstance@QVICIFStreamCore@@SAPAV1@XZ");
  *(void **)&g_stream.set_on = GetProcAddressW(m, L"?SetOnEventCallback@QVICIFStreamCore@@QAA_NPAVAbstractQVICIFStreamCoreCallback@@G@Z");
  *(void **)&g_stream.set_off = GetProcAddressW(m, L"?SetOffEventCallback@QVICIFStreamCore@@QAA_NXZ");
  *(void **)&g_stream.connect = GetProcAddressW(m, L"?RequestStreamConnection@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@UQVICIF_Common_String@@GW4QVICIF_STREAM_TYPE@1@0@Z");
  *(void **)&g_stream.control = GetProcAddressW(m, L"?RequestStreamControl@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@W4QVICIF_CONTROL_TYPE@1@@Z");
  ihu_log(L"[permit] StreamCore: %d %d %d %d %d", g_stream.instance != 0, g_stream.set_on != 0, g_stream.set_off != 0, g_stream.connect != 0, g_stream.control != 0);
  /* the framework knows an app by its run ID: the one it has must be the one on our command line */
  void *(*ids)() = 0;
  unsigned (*id)(void *) = 0;
  *(void **)&ids = GetProcAddressW(m, L"?GetInstance@QVICIFQexecIdManager@@SAPAV1@XZ");
  *(void **)&id = GetProcAddressW(m, L"?GetQexecId@QVICIFQexecIdManager@@QBAIXZ");
  void *o = ids ? ids() : 0;
  ihu_log(L"[permit] the framework has run ID 0x%x (ours is the first argument)", o && id ? id(o) : 0);
  if (!g_stream.instance || !g_stream.set_on || !g_stream.set_off || !g_stream.connect || !g_stream.control)
    return "the unit's QtVictoriaIF.dll has no StreamCore";
  return 0;
}

/* ---- Qt's network access ------------------------------------------------------------------------
 * Qt 5.1 can take the network for not accessible. Its QNetworkAccessManager then refuses every address but a file's, that of
 * our service on 127.0.0.1 too: "Network access is disabled." The service runs, and the screen says that it does not answer
 * (issue #9, on a 3.0). So it is switched on again whenever it is found off. The three functions are looked up while
 * running: on a unit without them all is as before. */
typedef void *(*manager_fn)(const QQmlEngine *);
typedef int (*accessible_fn)(const void *);
typedef void (*set_accessible_fn)(void *, int);
enum { NotAccessible = 0, Accessible = 1 };                /* QNetworkAccessManager::NetworkAccessibility; unknown is -1 */
static void *g_manager;                                    /* what the screen's requests go through; the engine keeps it */
static accessible_fn g_accessible;
static set_accessible_fn g_set_accessible;

static void access_start(QQmlEngine *engine)
{
  HANDLE qml = LoadLibraryW(L"Qt5Qml.dll"), net = LoadLibraryW(L"Qt5Network.dll");
  manager_fn manager = 0;
  if (qml) *(void **)&manager = GetProcAddressW(qml, L"?networkAccessManager@QQmlEngine@@QBAPAVQNetworkAccessManager@@XZ");
  if (net) {
    *(void **)&g_accessible = GetProcAddressW(net, L"?networkAccessible@QNetworkAccessManager@@QBA?AW4NetworkAccessibility@1@XZ");
    *(void **)&g_set_accessible = GetProcAddressW(net, L"?setNetworkAccessible@QNetworkAccessManager@@QAAXW4NetworkAccessibility@1@@Z");
  }
  ihu_log(L"[access] Qt's network access: %d %d %d", manager != 0, g_accessible != 0, g_set_accessible != 0);
  if (manager && g_accessible && g_set_accessible) g_manager = manager(engine);
}

static void access_tick()
{
  static int refused;                                      /* said once, not ten times a second */
  if (!g_manager || g_accessible(g_manager) != NotAccessible) { refused = 0; return; }
  g_set_accessible(g_manager, Accessible);
  int now = g_accessible(g_manager);
  if (now != NotAccessible || !refused) ihu_log(L"[access] Qt had switched its network access off; switched on: %d", now);
  refused = now == NotAccessible;
}

/* This timer runs on the thread that draws. When it comes late the screen stood still for that long: the log says so, at most
 * every ten seconds, as nothing else tells from outside why an owner found it slow */
static void held_up(unsigned now)
{
  static unsigned last, since, times, all, longest;
  unsigned late = last ? now - last : 0;
  last = now;
  late = late > PERMIT_BEAT_MS ? late - PERMIT_BEAT_MS : 0;
  if (!g_shown) { times = all = longest = 0; since = now; return; }
  if (late >= 100) { times++; all += late; if (late > longest) longest = late; }
  if (now - since < 10000) return;
  if (times) ihu_log(L"[store] the screen was held up %d times in %d s: %d ms, the longest %d ms", times, (now - since) / 1000, all, longest);
  times = all = longest = 0; since = now;
}

class PermitPump : public QObject {
public:
  PermitPump() : QObject(0) {}
  const QMetaObject *metaObject() const override { return qobject_meta_import; }   /* no signals or slots of its own */
  void start() { ihu_log(L"[permit] waiting for the service, timer %d", startTimer(PERMIT_BEAT_MS, Qt::CoarseTimer)); }
protected:
  void timerEvent(QTimerEvent *) override { held_up(GetTickCount()); access_tick(); g_permit.tick(GetTickCount(), !g_shown); notices_tick(); }
};

bool permit_start(QQmlEngine *engine)
{
  access_start(engine);
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, sizeof(permit_block), PERMIT_MAP);
  permit_block *b = h ? (permit_block *)MapViewOfFile(h, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(permit_block)) : 0;
  if (!b) { ihu_log(L"[permit] no shared memory, error %u", GetLastError()); return false; }
  const char *problem = load_stream();
  g_permit.init(b, problem ? 0 : &g_stream, problem, permit_logger);
  (new (ihu_alloc(sizeof(PermitPump) + 64)) PermitPump())->start();
  return true;
}

void permit_stop() { g_permit.close(); notices_stop(); }
