/* unit_pc.c - what a PC does in place of unit_ihu.c, firewall_ihu.c and route_ihu.c. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

#ifndef ST_IHU
static wchar_t g_spawn_args[600];

int pl_reboot(void) { pl_log("restart: only done on a unit"); return 0; }
/* a test that plays QtArbiter makes the file "arbiter" in the stand-in unit and reads the request from it */
int pl_notify_install(int type, const char *id, const char *path)
{
  char line[400];
  int i;
  if (!pl_exists("\\arbiter")) return -1;
  st_fmt(line, sizeof line, "%d %s %s", type, id, path);
  for (i = 0; i < 100; i++) {                         /* fails while the test is just reading the file */
    if (pl_write_all("\\arbiter", line, st_len(line)) == 0) return 0;
    pl_sleep(20);
  }
  return -1;
}
int pl_open_app(const char *id) { return pl_notify_install(3, id, "-"); }     /* 3: this test's number for it */
/* what runs in the stand-in unit: the lines of its file "running" */
int pl_programs(pl_program_fn fn, void *ctx)
{
  u32 n = 0;
  char *t = pl_read_all("\\running", &n, 4096), *p = t, *e;
  while (p && *p) {
    for (e = p; *e && *e != '\r' && *e != '\n'; e++) {}
    n = *e != 0;
    *e = 0;
    if (*p) fn(ctx, p);
    p = e + n;
  }
  pl_free(t);
  return 0;
}
/* the stand-in's libraries are the files in its \\Windows; those of the PC are not asked */
int pl_library_folder(char *out, u32 cap) { (void)out; (void)cap; return -1; }
int pl_library_has(const char *library, const char *function) { (void)library; (void)function; return -1; }
int pl_library_loads(const char *library) { (void)library; return 0; }
/* a file "boot": the stand-in was switched on 70 s before this program started, or when the number in it was the PC's */
u32 pl_uptime(void)
{
  static u32 t0;
  u32 n = 0, at = 0;
  char *t = pl_read_all("\\boot", &n, 16);
  int told = t && n && st_parse_u32(t, &at);
  pl_free(t);
  if (told) return GetTickCount() - at;
  if (!t0) t0 = GetTickCount();
  return pl_exists("\\boot") ? GetTickCount() - t0 + 70000u : 0xFFFFFFFFu;
}
/* the stand-in's board: a file "board" with the revision (one digit) and the structure */
int pl_board(u32 *revision, u32 *structure)
{
  u32 size = 0;
  char *t = pl_read_all("\\board", &size, 32);
  int rc = t && size > 2 && !st_parse_u32(t + 2, structure) ? -1 : t && size > 2 ? 0 : -1;
  if (rc == 0) *revision = (u32)(t[0] - '0');
  pl_free(t);
  return rc;
}
void pl_exit(void) { ExitProcess(0); }

void pl_spawn_args(const char *args) { MultiByteToWideChar(CP_UTF8, 0, args, -1, g_spawn_args, 599); }

static void wcat(wchar_t *dst, u32 cap, const wchar_t *src)
{
  u32 n = 0;
  while (dst[n]) n++;
  while (*src && n + 1 < cap) dst[n++] = *src++;
  dst[n] = 0;
}

int pl_spawn(const char *path, int installer)
{
  wchar_t w[MAX_PATH * 2], cmd[1400];
  STARTUPINFOW si;
  PROCESS_INFORMATION pi;
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  cmd[0] = 0;
  wcat(cmd, 1400, L"\""); wcat(cmd, 1400, w); wcat(cmd, 1400, L"\" "); wcat(cmd, 1400, g_spawn_args);
  if (installer) wcat(cmd, 1400, L" --installer");
  memset(&si, 0, sizeof si);
  si.cb = sizeof si;
  if (!CreateProcessW(w, cmd, 0, 0, FALSE, 0, 0, 0, &si, &pi)) return -1;
  CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
  return 0;
}

int pl_allow_out(int on) { (void)on; return 0; }      /* a PC's firewall is none of our business */
void bind_internet(int s, u32 target) { (void)s; (void)target; }
int add_host_route(u32 dest) { (void)dest; return -1; }
#endif
