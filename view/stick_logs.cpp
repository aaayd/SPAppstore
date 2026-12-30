/* stick_logs.cpp - the helper thread: starts the service if the unit has not, and copies the logs to a USB stick. */
#include "view.h"

wchar_t g_base[260];                               /* "\HDD3\Qt\0x000000C1\" */

static void copy_log(const wchar_t *stick, const wchar_t *name)
{
  static BYTE buf[4096];
  wchar_t from[320], to[320];
  DWORD n, put;
  wsprintfW(from, L"%sdata\\%s", g_base, name);
  wsprintfW(to, L"\\%s\\SPAppstore-%s", stick, name);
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

/* The unit shows a USB stick as a folder \UH<number>. With one plugged in, the Store's two log
 * files are copied to it: the only way to read them when nothing appears on the screen. */
bool logs_to_stick(bool list)
{
  WIN32_FIND_DATAW fd;
  HANDLE h = FindFirstFileW(L"\\*", &fd);
  bool found = false;
  if (h == INVALID_HANDLE_VALUE) return false;
  do {
    if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
    if (list) ihu_log(L"[store] root folder \\%s", fd.cFileName);
    if (fd.cFileName[0] == L'U' && fd.cFileName[1] == L'H') {
      found = true;
      copy_log(fd.cFileName, L"view.log"); copy_log(fd.cFileName, L"store.log"); copy_log(fd.cFileName, L"view-install.log");
    }
  } while (FindNextFileW(h, &fd));
  FindClose(h);
  return found;
}

static bool stick_there()
{
  WIN32_FIND_DATAW fd;
  HANDLE h = FindFirstFileW(L"\\UH*", &fd);
  if (h == INVALID_HANDLE_VALUE) return false;
  FindClose(h);
  return true;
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
  /* every ten seconds for two minutes, and again for two minutes whenever a stick is plugged in later */
  bool there = false;
  for (int left = 12; ; Sleep(10000)) {
    trial_look();
    if (left > 0) { there = logs_to_stick(false); left--; continue; }
    bool now = stick_there();
    if (now && !there) left = 12;
    there = now;
  }
}
