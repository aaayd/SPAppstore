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

/* For a screen that does not come up, make this folder on a stick first. Never make it here:
 * the folder that Save to USB creates (SPAppstore-logs) is for that one save only. */
static bool log_folder(const wchar_t *stick, wchar_t *folder)
{
  if (stick[0] != L'U' || stick[1] != L'H' || !stick[2]) return false;
  for (unsigned i = 2; stick[i]; i++)                       /* \UH<number>, as in sticks_t */
    if (i >= 23 || stick[i] < L'0' || stick[i] > L'9') return false;
  wsprintfW(folder, L"\\%s\\SPAppstore-auto-logs", stick);
  DWORD attr = GetFileAttributesW(folder);
  return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY);
}

/* Look for the same folder between copies, so a music stick does not hide a second stick. */
static bool scan_sticks(bool list, bool copy)
{
  WIN32_FIND_DATAW fd;
  wchar_t folder[64];
  HANDLE h = FindFirstFileW(list ? L"\\*" : L"\\UH*", &fd);
  bool found = false;
  if (h == INVALID_HANDLE_VALUE) return false;
  do {
    if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
    if (list) ihu_log(L"[store] root folder \\%s", fd.cFileName);
    if (!log_folder(fd.cFileName, folder)) continue;
    found = true;
    if (!copy) break;
    copy_log(folder, L"view.log"); copy_log(folder, L"store.log"); copy_log(folder, L"view-install.log");
  } while (FindNextFileW(h, &fd));
  FindClose(h);
  return found;
}

bool logs_to_stick(bool list) { return scan_sticks(list, true); }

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
    if (left > 0) { there = logs_to_stick(false); left--; continue; }
    bool now = scan_sticks(false, false);
    if (now && !there) left = 12;
    there = now;
  }
}
