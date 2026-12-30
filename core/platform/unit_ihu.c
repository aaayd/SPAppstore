/* unit_ihu.c - what only the IHU has: its board, its app manager, its restart, starting programs. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

#ifdef ST_IHU
void pl_spawn_args(const char *args) { (void)args; }
void pl_exit(void) { TerminateProcess((HANDLE)66, 0); }   /* 66: CE's handle for the process itself */

/* asks SYS.DLL (device SYS1:) for its hardware description, SYS_GET_HW_INFO: 240 bytes, with the board
 * revision (four input pins) at 0xE8 and the board structure at 0xEC. Read from the 3.2's own sys.dll. */
int pl_board(u32 *revision, u32 *structure)
{
  typedef BOOL (*devfn)(HANDLE h, DWORD code, void *in, DWORD inlen, void *out, DWORD outlen, DWORD *got, void *ov);
  HANDLE m = LoadLibraryW(L"coredll.dll"), h;
  devfn dev = m ? (devfn)GetProcAddressW(m, L"DeviceIoControl") : 0;
  u32 info[60];
  DWORD got = 0;
  BOOL ok;
  if (!dev) return -1;
  h = CreateFileW(L"SYS1:", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
  if (h == INVALID_HANDLE_VALUE) { pl_log("board: SYS1: cannot be opened, error %u", (u32)GetLastError()); return -1; }
  memset(info, 0, sizeof info);
  ok = dev(h, 0xF6000011u, 0, 0, info, sizeof info, &got, 0);
  if (!ok || got != sizeof info) pl_log("board: no hardware description (%u bytes, error %u)", (u32)got, (u32)GetLastError());
  CloseHandle(h);
  if (!ok || got != sizeof info) return -1;
  *revision = info[58]; *structure = info[59];
  return 0;
}

/* IPI_QtArbiter::NotifyInstall(type, { NString id, NString path }), from IPILib.dll. An NString is 8 bytes;
 * the structure goes by reference and the function called destroys it. IPILib needs its one
 * IPI_ExternalInterface in the process, which is made here if nothing else has. The call can hang when
 * the other side does, so it gets a thread of its own and 15 s. */
typedef struct { int (*fn)(int type, void *info); int (*open)(void *id, int value); int type; u32 info[4]; volatile int result; } notify_call;

static DWORD ST_THREADCALL notify_tramp(void *arg)
{
  notify_call *c = arg;
  c->result = c->open ? c->open(c->info, 0) : c->fn(c->type, c->info);
  return 0;
}

u32 pl_uptime(void) { return GetTickCount(); }

/* PROCESSENTRY32 of Windows CE's tlhelp32.h: 36 bytes, the name, 8 bytes. AA+ lists the unit's programs in the same way. */
typedef struct { u32 size, usage, id, heap, module, threads, parent; int prio; u32 flags; wchar_t name[260]; u32 base, key; } ce_program;
_Static_assert(sizeof(ce_program) == 564, "tlhelp32.h");

int pl_programs(pl_program_fn fn, void *ctx)
{
  static HANDLE (*list)(u32 what, u32 id);
  static BOOL (*first)(HANDLE, ce_program *), (*next)(HANDLE, ce_program *), (*end)(HANDLE);
  ce_program *p;
  char name[780];
  HANDLE h;
  int n = 0;
  if (!list) {
    HANDLE m = LoadLibraryW(L"toolhelp.dll");
    if (!m) return -1;
    first = (BOOL (*)(HANDLE, ce_program *))GetProcAddressW(m, L"Process32First");
    next = (BOOL (*)(HANDLE, ce_program *))GetProcAddressW(m, L"Process32Next");
    end = (BOOL (*)(HANDLE))GetProcAddressW(m, L"CloseToolhelp32Snapshot");
    if (!first || !next || !end) return -1;
    list = (HANDLE (*)(u32, u32))GetProcAddressW(m, L"CreateToolhelp32Snapshot");
    if (!list) return -1;
  }
  if (!(p = pl_alloc(sizeof *p))) return -1;
  h = list(0x40000002u, 0);                           /* the programs, without their heaps */
  if (h && h != INVALID_HANDLE_VALUE) {
    p->size = sizeof *p;
    if (first(h, p)) do {
      p->name[259] = 0;
      if (WideCharToMultiByte(CP_UTF8, 0, p->name, -1, name, sizeof name, 0, 0) > 0) fn(ctx, name);
      p->size = sizeof *p;
    } while (++n < 400 && next(h, p));
    end(h);
  }
  pl_free(p);
  return n ? 0 : -1;
}

/* The service is linked to the libraries that these two ask, so they are loaded already, and LoadLibraryW only counts */
int pl_library_folder(char *out, u32 cap)
{
  wchar_t w[MAX_PATH];
  HANDLE m = LoadLibraryW(L"Qt5Core.dll");
  DWORD n = m ? GetModuleFileNameW(m, w, MAX_PATH) : 0;
  u32 i, last = 0;
  if (!n || n >= MAX_PATH) return -1;
  w[n] = 0;
  if (WideCharToMultiByte(CP_UTF8, 0, w, -1, out, (int)cap, 0, 0) <= 0) return -1;
  for (i = 0; out[i]; i++) if (out[i] == '\\') last = i;
  out[last] = 0;
  return last ? 0 : -1;
}

/* First each has to find a function that is there for certain. Longer names than have been looked up on a unit (108) are not
 * asked for: CE copies them, and may cut them off. Nor are numbers: nobody has seen a unit answer one. */
int pl_library_has(const char *library, const char *function)
{
  wchar_t w[110];
  HANDLE m;
  int works;
  if (st_len(function) > 100 || !wpath(function, w, 110)) return -1;
  if (st_ieq(library, "coredll.dll")) { m = LoadLibraryW(L"coredll.dll"); works = m && GetProcAddressW(m, L"GetTickCount"); }
  else if (st_ieq(library, "ws2.dll")) { m = LoadLibraryW(L"ws2.dll"); works = m && GetProcAddressW(m, L"socket"); }
  else if (st_ieq(library, "qt5core.dll")) { m = LoadLibraryW(L"Qt5Core.dll"); works = m && GetProcAddressW(m, L"?exec@QCoreApplication@@SAHXZ"); }
  else return -1;
  return !works ? -1 : GetProcAddressW(m, w) != 0;
}

/* Only for a library that has been looked for and not found: if it is there after all, it runs in here. AA+ asks a 3.0 for
 * one that it does not have (libomxr_core.dll) in this way. */
int pl_library_loads(const char *library)
{
  wchar_t w[80];
  DWORD error;
  if (!wpath(library, w, 80)) return -1;
  if (LoadLibraryW(w)) return 1;
  error = GetLastError();
  if (error != 126 && error != 2) pl_log("needs: the loader says %u about %s", (u32)error, library);
  return error == 126 || error == 2 ? 0 : -1;
}

/* path 0: open the app. RequestActivateQtApplication(NString id, int): QtArbiter keeps the number with the
 * request; what it is for was not found, 0 is sent. */
static int arbiter_call(int type, const char *id, const char *path)
{
  static void *(*text)(void *self, const wchar_t *s);
  static int (*notify)(int type, void *info);
  static int (*activate)(void *id, int value);
  static u32 iface[512];                              /* 0x600 bytes are enough for it */
  static int hung;
  wchar_t wid[32], wfile[MAX_PATH];
  notify_call *c;
  HANDLE h;
  DWORD tid;
  int rc;
  if (hung) { pl_log("arbiter: an earlier request never returned"); return -1; }
  if (!notify) {
    HANDLE std = LoadLibraryW(L"NStandardLib.dll"), ipi = LoadLibraryW(L"IPILib.dll");
    void *(*instance)(void);
    void (*make)(void *self);
    int (*fn)(int type, void *info);
    if (!std || !ipi) { pl_log("arbiter: %s cannot be loaded, error %u", std ? "IPILib.dll" : "NStandardLib.dll", (u32)GetLastError()); return -1; }
    text = (void *(*)(void *, const wchar_t *))GetProcAddressW(std, L"??0NString@@QAA@PB_W@Z");
    fn = (int (*)(int, void *))GetProcAddressW(ipi, L"?NotifyInstall@IPI_QtArbiter@@SA?AW4IPI_RESULT@@W4IPI_QTARBITER_INSTALL_TYPE@@UIPI_QTARBITER_INSTALL_INFO@@@Z");
    activate = (int (*)(void *, int))GetProcAddressW(ipi, L"?RequestActivateQtApplication@IPI_QtArbiter@@SA?AW4IPI_RESULT@@VNString@@H@Z");
    instance = (void *(*)(void))GetProcAddressW(ipi, L"?GetInstance@IPI_ExternalInterface@@KAPAV1@XZ");
    make = (void (*)(void *))GetProcAddressW(ipi, L"??_FIPI_ExternalInterface@@QAAXXZ");
    if (!text || !fn || !instance || !make) { pl_log("arbiter: IPILib.dll or NStandardLib.dll lacks a function"); return -1; }
    if (!instance()) {
      make(iface);
      if (!instance()) { pl_log("arbiter: no IPI_ExternalInterface"); return -1; }
    }
    notify = fn;
  }
  if (!path && !activate) { pl_log("arbiter: IPILib.dll cannot open apps"); return -1; }
  if (!wpath(id, wid, 32) || (path && !wpath(path, wfile, MAX_PATH))) return -1;
  c = pl_alloc(sizeof *c);
  if (!c) return -1;
  c->fn = notify; c->type = type; c->result = -1;
  text(&c->info[0], wid);
  if (path) text(&c->info[2], wfile);
  else c->open = activate;
  h = CreateThread(0, 0, notify_tramp, c, 0, &tid);
  if (!h) { pl_free(c); return -1; }
  if (WaitForSingleObject(h, 15000) != 0) { hung = 1; CloseHandle(h); pl_log("arbiter: the request did not return"); return -1; }
  CloseHandle(h);
  rc = c->result;
  pl_free(c);
  return rc;
}

int pl_notify_install(int type, const char *id, const char *path) { return arbiter_call(type, id, path); }
int pl_open_app(const char *id) { return arbiter_call(0, id, 0); }

/* two requests, KernelIoControl first (see the body) */
int pl_reboot(void)
{
  /* Resolve both calls from coredll
   * at run time, try KernelIoControl(IOCTL_HAL_REBOOT) first and, only if that fails or is not
   * available, fall back to SetSystemPowerState("reset", POWER_STATE_RESET, POWER_FORCE).
   * KernelIoControl's TRUE and SetSystemPowerState's 0 mean success. If both
   * fail there is nothing more an app can do; the unit must be restarted from the car's controls. */
  typedef BOOL (*ioctlfn)(DWORD code, void *in, DWORD inlen, void *out, DWORD outlen, DWORD *got);
  typedef DWORD (*powerfn)(LPCWSTR state, DWORD flags, DWORD options);
  HANDLE m = LoadLibraryW(L"coredll.dll");
  ioctlfn ioctl = m ? (ioctlfn)GetProcAddressW(m, L"KernelIoControl") : 0;
  powerfn power = m ? (powerfn)GetProcAddressW(m, L"SetSystemPowerState") : 0;
  DWORD got = 0, r;
  if (ioctl) {
    pl_log("restart: Executing KernelIoControl(IOCTL_HAL_REBOOT)...");
    if (ioctl(0x0101003Cu, 0, 0, 0, 0, &got)) return 0;         /* IOCTL_HAL_REBOOT */
  }
  if (power) {
    pl_log("restart: SetSystemPowerState(flags=0x%08X, options=0x%08X)", 0x00800000u, 0x1000u);
    r = power(L"reset", 0x00800000u, 0x1000u);                  /* POWER_STATE_RESET, POWER_FORCE */
    if (r == 0) return 0;
    pl_log("restart: the power manager answered %u", (u32)r);
  }
  pl_log("restart: both reboot calls failed (error %u); restart from the car's controls", (u32)GetLastError());
  return -1;
}

int pl_spawn(const char *path, int installer)
{
  wchar_t w[MAX_PATH * 2];
  (void)installer;                                   /* on the unit the program sees where it was started from */
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  return ihu_spawn(w, 0) ? 0 : -1;
}
#endif
