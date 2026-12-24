/* network.cpp - the network permit: answers the service's requests to register a host with the unit's
 * network framework, QtVictoriaIF.dll (permit_view.h has the sequence). */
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

class PermitPump : public QObject {
public:
  PermitPump() : QObject(0) {}
  const QMetaObject *metaObject() const override { return qobject_meta_import; }   /* no signals or slots of its own */
  void start() { ihu_log(L"[permit] waiting for the service, timer %d", startTimer(PERMIT_BEAT_MS, Qt::CoarseTimer)); }
protected:
  void timerEvent(QTimerEvent *) override { g_permit.tick(GetTickCount()); }
};

bool permit_start()
{
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, sizeof(permit_block), PERMIT_MAP);
  permit_block *b = h ? (permit_block *)MapViewOfFile(h, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(permit_block)) : 0;
  if (!b) { ihu_log(L"[permit] no shared memory, error %u", GetLastError()); return false; }
  const char *problem = load_stream();
  g_permit.init(b, problem ? 0 : &g_stream, problem, permit_logger);
  (new (ihu_alloc(sizeof(PermitPump) + 64)) PermitPump())->start();
  return true;
}

void permit_stop() { g_permit.close(); }
