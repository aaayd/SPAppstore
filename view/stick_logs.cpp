/* stick_logs.cpp - the helper thread: starts the service if the unit has not, and copies the logs to a USB stick. */
#include "view.h"

wchar_t g_base[260];                               /* "\HDD3\Qt\0x000000C1\" */

static void copy_log(const wchar_t *folder, const wchar_t *name)
{
  static BYTE buf[4096];
  wchar_t from[320], to[320];
  DWORD n, put;
  wsprintfW(from, L"%sdata\\%s", g_base, name);
  wsprintfW(to, L"%s\\SPAppstore-%s", folder, name);
  HANDLE a = CreateFileW(from, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (a == INVALID_HANDLE_VALUE) return;
  HANDLE b = CreateFileW(to, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (b != INVALID_HANDLE_VALUE) {
    while (ReadFile(a, buf, sizeof buf, &n, 0) && n) WriteFile(b, buf, n, &put, 0);
    FlushFileBuffers(b);
    CloseHandle(b);
  }
  CloseHandle(a);
}

/* Saving by hand waits for an automatic copy, then leaves a mark before the service releases the mutex. */
static HANDLE stick_mutex()
{
  static HANDLE h;
  if (!h) h = CreateMutexW(0, FALSE, L"SPAppstoreStick");      /* pl_stick_lock in core/platform/system.c */
  return h;
}
static bool lock_stick()
{
  DWORD r = WaitForSingleObject(stick_mutex(), 2000);
  return r == WAIT_OBJECT_0 || r == 0x80 /* WAIT_ABANDONED */;
}
static void saved_mark(wchar_t *path) { wsprintfW(path, L"%sdata\\stick-saved", g_base); }
static bool stick_saved()
{
  wchar_t path[320];
  saved_mark(path);
  /* Only a missing mark permits a copy. An unreadable one may still be protecting a stick. */
  return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES || GetLastError() != 2 /* ERROR_FILE_NOT_FOUND */;
}
static void stick_anew() { wchar_t path[320]; saved_mark(path); DeleteFileW(path); }

static bool stick_name(const wchar_t *stick)
{
  if (stick[0] != L'U' || stick[1] != L'H' || !stick[2]) return false;
  for (unsigned i = 2; stick[i]; i++)                       /* \UH<number>, bounded as in sticks_t */
    if (i >= 23 || stick[i] < L'0' || stick[i] > L'9') return false;
  return true;
}

/* A manual save pauses all sticks until they are all out. Otherwise only look for prepared
 * sticks, so that a music stick left in does not hide a second stick arriving later. */
enum StickScan { AnyStick, PreparedStick, CopyLogs };
static bool scan_sticks(StickScan what, bool list = false)
{
  WIN32_FIND_DATAW fd;
  wchar_t folder[64];
  /* Only a complete listing of the root can show that every stick is out. */
  HANDLE h = FindFirstFileW(list || what == AnyStick ? L"\\*" : L"\\UH*", &fd);
  bool found = false;
  if (h == INVALID_HANDLE_VALUE) return what == AnyStick;
  do {
    if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
    if (list) ihu_log(L"[store] root folder \\%s", fd.cFileName);
    if (!stick_name(fd.cFileName)) continue;
    if (what == AnyStick) { found = true; break; }
    /* Never create this folder here. SPAppstore-logs, created by a manual save, does not count. */
    wsprintfW(folder, L"\\%s\\SPAppstore-auto-logs", fd.cFileName);
    DWORD attr = GetFileAttributesW(folder);
    if (attr == INVALID_FILE_ATTRIBUTES || !(attr & FILE_ATTRIBUTE_DIRECTORY)) continue;
    found = true;
    if (what == PreparedStick) break;
    copy_log(folder, L"view.log"); copy_log(folder, L"store.log"); copy_log(folder, L"view-install.log");
  } while (FindNextFileW(h, &fd));
  if (what == AnyStick && !found && GetLastError() != 18 /* ERROR_NO_MORE_FILES */) found = true;
  FindClose(h);
  return found;
}

void logs_to_stick(bool list, bool anew)
{
  if (!lock_stick()) return;
  if (anew) stick_anew();
  if (!stick_saved()) scan_sticks(CopyLogs, list);
  ReleaseMutex(stick_mutex());
}

DWORD helper(void *)
{
  wchar_t path[320];
  /* The unit starts the service only while something is to start with the car (core/store/autostart.c). Then it gets
   * the time to; else this is what starts it, at once. A second one ends by itself. */
  wsprintfW(path, L"%sdata\\autostart", g_base);
  bool by_unit = ihu_file_exists(path);
  wsprintfW(path, L"%sdata\\background", g_base);     /* or for updates without the screen (core/store/background.c) */
  by_unit = by_unit || ihu_file_exists(path);
  if (by_unit) { logs_to_stick(true); Sleep(6000); }
  service_start();
  if (!by_unit) logs_to_stick(true);
  /* every ten seconds for two minutes, and again when a stick prepared for logs appears */
  bool there = false;
  for (int left = 12; ; Sleep(10000)) {
    trial_look();
    if (!lock_stick()) continue;                     /* the service may be saving a fresh mark */
    if (stick_saved()) {                             /* it may be taken out at any moment */
      left = 0;
      there = scan_sticks(AnyStick);
      if (!there) stick_anew();
    } else if (left > 0) {
      there = scan_sticks(CopyLogs);
      left--;
    } else {
      bool now = scan_sticks(PreparedStick);
      if (now && !there) left = 12;
      there = now;
    }
    ReleaseMutex(stick_mutex());
  }
}
