/* main.c - entry point of the Store service (SPAppstoreService.exe).
 *
 * On the IHU it is started by the Store's view process (and listed as the
 * package's service process). On a PC it runs against a folder that stands in
 * for the unit's drives:
 *   storesvc --root <folder> [--port N] [--allow-http]
 * It also puts a downloaded update of the Store into place (store/update.c). */
#include "util/util.h"
#include "util/zip.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#ifndef ST_BUILD
#define ST_BUILD "dev"
#endif

static int g_slow, g_quick, g_any_cpu;
#ifndef ST_IHU
static int g_permit;
#endif

static volatile int g_first;                          /* the look at how the last start ended is done */
static int g_unit_started;                            /* by the unit, not by the Store itself */
static int g_back;                                    /* this is the kept service of the version before (store/previous.c) */

static void say_start(int installer)
{
  pl_log("SPAppstore service " ST_VERSION " build " ST_BUILD " starting%s; app folder %s", installer ? " as the update installer" : g_back ? " to put this version back" : g_unit_started ? " (by the unit)" : " (by the Store)", g_st.app_dir);
}

/* 1: open. Another service that has the file has the shared log too, so this one leaves both alone */
static int open_logs(void)
{
  char path[300];
  st_fmt(path, sizeof path, "%s\\store.log", g_st.data_dir);
  if (pl_log_open(path)) return 0;
  pl_log_share("Homebrew", "service");
  return 1;
}

/* 1: the process must end now (another one takes over); 0: there is nothing to do here */
static int start(const char *root, const char *app_dir, u16 port, int installer)
{
  char path[300];
  u32 i, last = 0;
  int handover, logs;
  pl_init(root);
  st_crc32(0, 0, 0);                                  /* makes its tables, while there is one thread */
  memset(&g_st, 0, sizeof g_st);
  g_st.slow = g_slow;
  g_st.quick = g_quick;
  g_st.any_cpu = g_any_cpu;
  g_st.unit_started = g_unit_started;
  g_st.back = g_back;
  st_copy(g_st.app_dir, sizeof g_st.app_dir, app_dir);
  for (i = 0; app_dir[i]; i++) if (app_dir[i] == '\\') last = i;     /* ...\0x000000C1\app -> ...\0x000000C1\data */
  st_copy(g_st.data_dir, last + 1 < sizeof g_st.data_dir ? last + 1 : sizeof g_st.data_dir, app_dir);
  st_cat(g_st.data_dir, sizeof g_st.data_dir, "\\data");
  st_copy(g_st.qt_root, sizeof g_st.qt_root, "\\HDD3\\Qt");
  st_copy(g_st.icon_root, sizeof g_st.icon_root, "\\SD\\Qt");
  pl_mkdirs(g_st.data_dir);
  logs = open_logs();
  say_start(installer);

  /* One service at a time. A process started to take over from another (an
   * update) finds the handover file and waits for that one to end. */
  st_fmt(path, sizeof path, "%s\\handover", g_st.data_dir);
  handover = installer || pl_exists(path);
  for (i = 0; !pl_single_instance(); i++) {
    if (!handover || i >= 100) { pl_log("already running, leaving"); g_first = 1; return 0; }
    pl_sleep(200);
  }
  pl_delete(path);
  if (!logs) {                                        /* the one before had the log until it ended, which takes a moment */
    for (i = 0; i < 10 && !open_logs(); i++) pl_sleep(100);
    say_start(installer);
  }
  if (installer) { update_installer(); return 1; }
  background_first();                                 /* before anything that could go wrong again */
  g_first = 1;
  arbiter_restore();
  if (!g_st.back && update_on_start()) return 1;

  st_fmt(path, sizeof path, "%s\\cacert.pem", g_st.app_dir);
  g_st.roots = http_load_roots(path);
  if (g_st.roots <= 0) { g_st.roots = 0; pl_log("WARNING: no trusted roots loaded from %s", path); }
  else pl_log("%u trusted certificate roots", (u32)g_st.roots);
  {
    u32 days, secs;
    pl_now(&days, &secs);
    pl_log("the unit's clock: year %u, %u:%u UTC", days / 1461u * 4u + days % 1461u / 366u, secs / 3600u, secs / 60u % 60u);
  }
#ifdef ST_IHU
  permit_enable(1);
#else
  permit_enable(g_permit);
#endif
  allow_init();
  store_init();
  store_finish_update();
  if (g_st.back && previous_start(ST_STORE_ID)) pl_log("there is nothing to go back to");
  api_serve(port);
  background_end();
  if (g_st.relaunch) update_relaunch();
  return 1;
}

#ifdef ST_IHU
#include <ihu/ihu.h>
#include "../view/args.h"

#define THIS_PROCESS ((HANDLE)66)                    /* CE's pseudo handle, what GetCurrentProcess() gives */

int svc_qt_run(int *argc, char **argv);              /* view/svc_qt.cpp */

static struct { char dir[300]; int installer; } g_run;

static DWORD serve(void *arg)
{
  (void)arg;
  /* when another service already runs this one stays, idle: the unit started it and expects it to live */
  if (start(0, g_run.dir, ST_PORT, g_run.installer)) TerminateProcess(THIS_PROCESS, 0);
  return 0;
}

int ihu_main(void)
{
  static const char STAGED[] = "\\data\\update\\app";    /* started from there, this is the update installer */
  static const char KEPT[] = "\\Store\\previous";         /* and from there, the service of the version before */
  wchar_t w[260];
  char dir[300];
  int n = (int)GetModuleFileNameW(0, w, 260), i, installer = 0;
  u32 len;
  while (n > 0 && w[n - 1] != L'\\') n--;
  if (n > 0) n--;                                    /* drop the trailing backslash */
  for (i = 0; i < n && i < (int)sizeof dir - 1; i++) dir[i] = w[i] < 128 ? (char)w[i] : '?';
  dir[i] = 0;
  len = st_len(dir);
  if (len > sizeof STAGED - 1 && st_ieq(dir + len - (sizeof STAGED - 1), STAGED)) {
    installer = 1;
    dir[len - (sizeof STAGED - 1)] = 0;
    st_cat(dir, sizeof dir, "\\app");
  }
  if (len > sizeof KEPT - 1 && st_ieq(dir + len - (sizeof KEPT - 1), KEPT)) { g_back = 1; dir[0] = 0; }
  st_copy(g_run.dir, sizeof g_run.dir, dir[0] ? dir : "\\HDD3\\Qt\\0x000000C1\\app");
  g_run.installer = installer;
  {
    static prog_args a;
    DWORD tid;
    HANDLE h;
    args_get(&a);
    g_unit_started = a.argc >= 3 && !installer;
    if (a.argc >= 3 && !installer && (h = CreateThread(0, 0, serve, 0, 0, &tid)) != 0) {
      CloseHandle(h);
      for (i = 0; i < 500 && !g_first; i++) pl_sleep(10);       /* the unit's own code comes in only after that */
      return svc_qt_run(&a.argc, a.argv);            /* started by the unit: register with it */
    }
  }
  serve(0);                                          /* started by the Store itself */
  return 0;
}

#else

int main(int argc, char **argv)
{
  const char *root = 0, *cpu = 0;
  char args[500];
  u32 port = ST_PORT, web = 0;
  int i, installer = 0, plain = 0, no_rename = 0;
  g_unit_started = 1;
  for (i = 1; i < argc; i++) {
    if (st_eq(argv[i], "--root") && i + 1 < argc) root = argv[++i];
    else if (st_eq(argv[i], "--port") && i + 1 < argc) st_parse_u32(argv[++i], &port);
    else if (st_eq(argv[i], "--allow-http")) plain = 1;
    else if (st_eq(argv[i], "--web") && i + 1 < argc) st_parse_u32(argv[++i], &web);     /* test: GitHub is this port of the PC */
    else if (st_eq(argv[i], "--no-rename")) no_rename = 1;      /* test: act like a system that locks files in use fully */
    else if (st_eq(argv[i], "--installer")) installer = 1;
    else if (st_eq(argv[i], "--by-store")) g_unit_started = 0;  /* given to a service that the Store starts itself */
    else if (st_eq(argv[i], "--permit")) g_permit = 1;          /* test: ask a view for the network, as on the unit */
    else if (st_eq(argv[i], "--permit-map") && i + 1 < argc) { g_permit = 1; permit_map(argv[++i]); }
    else if (st_eq(argv[i], "--cpu") && i + 1 < argc) cpu = argv[++i];      /* test: only looks at the programs in <root>\\app, for this IHU */
    else if (st_eq(argv[i], "--any-cpu")) g_any_cpu = 1;        /* test: the PC's own service is no program for the unit */
    else if (st_eq(argv[i], "--telemetry") && i + 1 < argc) telemetry_url(argv[++i]);      /* test: where the report goes */
    else if (st_eq(argv[i], "--quick")) g_quick = 1;            /* test: see background.c */
    else if (st_eq(argv[i], "--slow")) g_slow = 1;              /* preview: slow enough to watch the progress */
  }
  if (!root) return 2;
  if (cpu) {
    char err[256];
    const char *why;
    pl_init(root);
    g_st.ihu = st_eq(cpu, "3.2") ? IHU_32 : IHU_30;
    why = cpu_check("\\app", "Hello.exe", err, sizeof err);
    if (why) pl_write_all("\\cpu.txt", why, st_len(why));
    return why != 0;
  }
  http_allow_plain(plain);
  http_test_web((u16)web);
  update_no_rename(no_rename);
  st_fmt(args, sizeof args, "--root \"%s\" --port %u --by-store%s%s%s", root, port, plain ? " --allow-http" : "", no_rename ? " --no-rename" : "", g_quick ? " --quick" : "");
  pl_spawn_args(args);
  start(root, "\\HDD3\\Qt\\0x000000C1\\app", (u16)port, installer);
  return 0;
}
#endif
