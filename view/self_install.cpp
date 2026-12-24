/* self_install.cpp - the view replaces its own program with a newer, staged one.
 *
 * The service (core/store/update.c) can replace every staged file except one it is itself running, and
 * except the view program while the view is on screen. When the view and the service are started
 * together by the unit, the view program is never free for the service to overwrite. So the view
 * updates its own program here, the way the service hands its program over: a newer copy of the
 * view sits staged in data\update\app\ (put there by the service's update job). The running view
 * starts that staged copy as an installer and ends; the installer waits for the old view to let
 * go of its file, copies itself into place and ends. The unit opens the (now new) view the next
 * time the tile is used. Ending leaves a black tile, so each download gets one such try only
 * (the file view-tried beside it), and only when it is newer than this view. We never relaunch the view ourselves, so there is no made-up command
 * line and no reused run id. */
#include "view.h"

static wchar_t wlower(wchar_t c) { return (c >= L'A' && c <= L'Z') ? (wchar_t)(c + 32) : c; }

/* index of needle in haystack (ASCII, case-insensitive), or -1 */
static int wfind_ci(const wchar_t *h, const wchar_t *n)
{
  for (int i = 0; h[i]; i++) {
    int j = 0;
    while (n[j] && wlower(h[i + j]) == wlower(n[j])) j++;
    if (!n[j]) return i;
  }
  return -1;
}

static bool file_bytes_equal(const wchar_t *a, const wchar_t *b)
{
  HANDLE ha = CreateFileW(a, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
  if (ha == INVALID_HANDLE_VALUE) return false;
  HANDLE hb = CreateFileW(b, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
  bool eq = false;
  if (hb != INVALID_HANDLE_VALUE) {
    if (GetFileSize(ha, 0) == GetFileSize(hb, 0)) {
      static BYTE ba[4096], bb[4096];
      DWORD ra, rb;
      eq = true;
      for (;;) {
        BOOL oa = ReadFile(ha, ba, sizeof ba, &ra, 0), ob = ReadFile(hb, bb, sizeof bb, &rb, 0);
        if (!oa || !ob || ra != rb) { eq = (ra == 0 && rb == 0); break; }
        if (ra == 0) break;
        for (DWORD i = 0; i < ra; i++) if (ba[i] != bb[i]) { eq = false; break; }
        if (!eq) break;
      }
    }
    CloseHandle(hb);
  }
  CloseHandle(ha);
  return eq;
}

static bool copy_whole(const wchar_t *src, const wchar_t *dst)
{
  HANDLE a = CreateFileW(src, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
  if (a == INVALID_HANDLE_VALUE) return false;
  HANDLE b = CreateFileW(dst, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  bool ok = false;
  if (b != INVALID_HANDLE_VALUE) {
    static BYTE buf[4096];
    DWORD r, w;
    ok = true;
    while (ReadFile(a, buf, sizeof buf, &r, 0) && r) if (!WriteFile(b, buf, r, &w, 0) || w != r) { ok = false; break; }
    FlushFileBuffers(b);
    CloseHandle(b);
  }
  CloseHandle(a);
  return ok;
}

/* ApplicationVersion in a ManifestFile.ini (UTF-16 or plain text); 0 = none */
static DWORD manifest_version(const wchar_t *path)
{
  static const char KEY[] = "ApplicationVersion";
  static char text[8192];
  DWORD size = 0, n = 0, v = 0, i, k;
  BYTE *raw = (BYTE *)ihu_read_file(path, &size);
  if (!raw) return 0;
  for (i = 0; i < size && n < sizeof text - 1; i++) if (raw[i]) text[n++] = (char)raw[i];   /* the text is ASCII: drop the zero halves */
  text[n] = 0;
  ihu_free(raw);
  for (i = 0; i < n; i++) {
    for (k = 0; KEY[k] && text[i + k] == KEY[k]; k++) {}
    if (KEY[k]) continue;
    for (i += k; text[i] == ' ' || text[i] == '\t' || text[i] == '=' || text[i] == '"'; i++) {}
    while (text[i] >= '0' && text[i] <= '9') v = v * 10 + (DWORD)(text[i++] - '0');
    return v;
  }
  return 0;
}

bool view_is_staged()
{
  wchar_t mod[320];
  return GetModuleFileNameW(0, mod, 320) > 0 && wfind_ci(mod, L"\\data\\update\\app\\") >= 0;
}

/* 1 = this process must end (it handed the update over, or it is the installer and is done). */
int view_self_install()
{
  static const wchar_t STAGED[] = L"\\data\\update\\app\\";
  wchar_t mod[320], pkg[320], installed[340], staged[340], newf[348], marker[340], tried[340];
  int n = (int)GetModuleFileNameW(0, mod, 320), at;
  if (n <= 0) return 0;

  at = wfind_ci(mod, STAGED);
  if (at >= 0) {                                        /* we are the staged copy: act as the installer */
    int i;
    for (i = 0; i <= at; i++) pkg[i] = mod[i];          /* pkg = up to and including the '\' before "data" */
    pkg[at + 1] = 0;                                    /* ...\0x000000C1\ */
    wsprintfW(installed, L"%sapp\\SPAppstore.exe", pkg);
    wsprintfW(newf, L"%sapp\\SPAppstore.exe.new", pkg);
    wsprintfW(marker, L"%sdata\\update\\view-handover", pkg);
    ihu_log(L"[store] view installer: replacing %s", installed);
    if (!copy_whole(mod, newf)) { ihu_log(L"[store] view installer: could not stage .new"); DeleteFileW(marker); return 1; }
    for (i = 0; i < 50; i++) {                          /* wait for the old view to let go of its program */
      if (!ihu_file_exists(installed) || DeleteFileW(installed)) break;
      Sleep(200);
    }
    if (ihu_file_exists(installed)) { ihu_log(L"[store] view installer: old view still holds its file; will retry next open"); DeleteFileW(newf); DeleteFileW(marker); return 1; }
    if (!MoveFileW(newf, installed) && !copy_whole(newf, installed)) ihu_log(L"[store] view installer: FAILED to put the new view in place");
    else ihu_log(L"[store] view program updated; the unit opens the new one next time");
    DeleteFileW(newf);
    DeleteFileW(marker);
    return 1;
  }

  /* we are the installed view: is a newer view staged? */
  at = wfind_ci(mod, L"\\app\\");
  if (at < 0) return 0;
  { int i; for (i = 0; i <= at; i++) pkg[i] = mod[i]; pkg[at + 1] = 0; }   /* ...\0x000000C1\ */
  wsprintfW(staged, L"%sdata\\update\\app\\SPAppstore.exe", pkg);
  wsprintfW(marker, L"%sdata\\update\\view-handover", pkg);
  if (!ihu_file_exists(staged)) return 0;               /* nothing staged */
  if (file_bytes_equal(staged, mod)) return 0;          /* already this version; let the service tidy up */
  wsprintfW(newf, L"%sdata\\update\\ready", pkg);
  if (!ihu_file_exists(newf)) { ihu_log(L"[store] a staged view without its marker: not used"); return 0; }
  wsprintfW(newf, L"%sdata\\update\\app\\ManifestFile.ini", pkg);
  wsprintfW(tried, L"%sdata\\update\\older", pkg);           /* the user chose to go back to an older one */
  { DWORD v = manifest_version(newf);
    if (v == ST_VERSION_CODE || (v < ST_VERSION_CODE && !ihu_file_exists(tried))) { ihu_log(L"[store] the staged version %u is not newer than this one: not used", v); return 0; } }
  wsprintfW(tried, L"%sdata\\update\\view-tried", pkg);
  if (ihu_file_exists(tried)) { ihu_log(L"[store] the staged view was tried once and did not get into place: running as we are"); return 0; }
  if (ihu_file_exists(marker)) return 0;                /* a handover is already in flight: run as we are */
  { HANDLE h = CreateFileW(tried, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return 0;            /* could not be remembered: better not than again and again */
    CloseHandle(h); }
  { HANDLE h = CreateFileW(marker, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(h, "1", 1, &w, 0); CloseHandle(h); } }
  ihu_log(L"[store] a newer view is staged; handing over to the installer and ending");
  if (ihu_spawn(staged, 0)) return 1;                   /* the staged copy detects its path and installs itself */
  ihu_log(L"[store] the staged view could not be started, error %u: running as we are", GetLastError());
  DeleteFileW(marker);
  return 0;
}
