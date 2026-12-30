/* start_guard.h - for an app with a service: when it ends badly at two starts in a row, the unit does not start it any more.
 *
 * SPDX-License-Identifier: 0BSD        (this file only: copy it into any app, no conditions)
 *
 * The unit starts by itself what an app's manifest names as ServiceProcessName1 to 4. If that ends in a fault, the unit can go
 * down with it, at every start, and nobody gets to remove the app. No other program can catch that fault, so the service keeps count itself:
 *
 *   int ihu_main(void)
 *   {
 *     if (!start_guard_begin()) return 0;      the very first line
 *     ...
 *     start_guard_ok();                        after a minute in which all of it has run, and before it ends by itself
 *
 * It counts in <app>\data\starting. After two starts without start_guard_ok, the third one only turns the service's line in the
 * manifest into a comment, and ends. The unit reads the manifest at its next start. The app itself stays, and opens as before.
 * An update brings a new manifest, and with it another two tries.
 *
 * For a switch in the app's settings: start_guard_switch and start_guard_on, with the file name of the service.
 * How to use it, and what it cannot do: docs/start-guard.md. Tested by tests/start_guard.py; not tried in a car.
 * Needs CreateFileW, ReadFile, WriteFile, SetFilePointer, FlushFileBuffers, CloseHandle, DeleteFileW, CreateDirectoryW,
 * GetModuleFileNameW and Sleep of coredll.dll, and nothing else that could fail before it has counted. */
#pragma once

#define START_GUARD_TRIES 2
#define START_GUARD_MANIFEST 32768u                   /* bytes; one that is larger is left alone, and the service then does not run */

typedef struct { wchar_t app[300]; const wchar_t *exe; } start_guard_place;     /* ...\app\ and the file name of this program */

static int start_guard_where(start_guard_place *w, wchar_t *full)
{
  DWORD n = GetModuleFileNameW(0, full, 260), i, cut = 0;
  if (!n || n >= 260) return 0;
  full[n] = 0;
  for (i = 0; i < n; i++) if (full[i] == '\\') cut = i + 1;
  for (i = 0; i < cut; i++) w->app[i] = full[i];
  w->app[cut] = 0;
  w->exe = full + cut;
  return cut > 0;
}

/* <app>\data\starting; name 0: the folder */
static void start_guard_file(const start_guard_place *w, const char *name, wchar_t *out)
{
  static const char DATA[] = "data";
  DWORD n = 0, i;
  while (w->app[n]) { out[n] = w->app[n]; n++; }
  if (n) n--;                                         /* the last backslash, and then the folder "app" */
  while (n && out[n - 1] != '\\') n--;
  for (i = 0; DATA[i]; i++) out[n++] = DATA[i];
  if (name) { out[n++] = '\\'; for (i = 0; name[i]; i++) out[n++] = name[i]; }
  out[n] = 0;
}

static wchar_t start_guard_low(wchar_t c) { return c >= 'A' && c <= 'Z' ? (wchar_t)(c + 32) : c; }

/* Where the first letter of a line is that says <key><digit>, as an "S" or as the ";" that takes its place. digit 0: any one, and
 * the line has to name exe; which one it was comes back in it. -1: there is no such line */
static LONG start_guard_find(const BYTE *p, DWORD n, const char *key, char *digit, const wchar_t *exe)
{
  DWORD w = n >= 2 && p[0] == 0xFF && p[1] == 0xFE ? 2 : 1, at, q, i;       /* UTF-16 or plain text */
#define START_GUARD_AT(o) ((o) + w <= n ? (wchar_t)(p[o] | (w == 2 ? p[(o) + 1] << 8 : 0)) : (wchar_t)0)
  for (at = w == 2 ? 2 : 0; at + w <= n; ) {
    for (; START_GUARD_AT(at) == ' ' || START_GUARD_AT(at) == '\t'; at += w) {}
    q = at + w;
    if (START_GUARD_AT(at) == ';' || start_guard_low(START_GUARD_AT(at)) == 's') {
      for (i = 0; key[i] && start_guard_low(START_GUARD_AT(q)) == start_guard_low((wchar_t)key[i]); i++) q += w;
      if (!key[i] && START_GUARD_AT(q) >= '1' && START_GUARD_AT(q) <= '4' && (!*digit || START_GUARD_AT(q) == *digit)) {
        char d = (char)START_GUARD_AT(q);
        if (*digit) return (LONG)at;
        for (q += w; START_GUARD_AT(q) == ' ' || START_GUARD_AT(q) == '\t' || START_GUARD_AT(q) == '=' || START_GUARD_AT(q) == '"'; q += w) {}
        for (i = 0; exe[i] && start_guard_low(START_GUARD_AT(q)) == start_guard_low(exe[i]); i++) q += w;
        q = START_GUARD_AT(q);
        if (!exe[i] && (q == 0 || q == '"' || q == ' ' || q == '\t' || q == '\r' || q == '\n')) { *digit = d; return (LONG)at; }
      }
    }
    for (; at + w <= n && START_GUARD_AT(at) != '\n'; at += w) {}
    at += w;
  }
#undef START_GUARD_AT
  return -1;
}

/* One letter is written over in place, so the manifest is whole at any moment, also if the power goes */
static int start_guard_letter(const wchar_t *path, LONG at, char letter)
{
  int i;
  for (i = 0; i < 10; i++) {                          /* somebody may be reading it */
    DWORD put = 0;
    HANDLE h;
    if (i) Sleep(50);
    h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) continue;
    if (SetFilePointer(h, at, 0, FILE_BEGIN) != (DWORD)at || !WriteFile(h, &letter, 1, &put, 0) || put != 1 || !FlushFileBuffers(h)) put = 0;
    CloseHandle(h);
    if (put) return 1;
  }
  return 0;
}

/* what: 1 on, 0 off, -1 only look. The answer: 1 on, 0 off, -1 it could not be read or changed, or there is no such service */
static int start_guard_line(const start_guard_place *w, const wchar_t *exe, int what)
{
  static const char NAME[] = "ManifestFile.ini";
  static BYTE text[START_GUARD_MANIFEST];
  wchar_t path[330];
  DWORD n = 0, i, k = 0;
  LONG at, level;
  char digit = 0;
  HANDLE h;
  int on, got;
  while (w->app[k]) { path[k] = w->app[k]; k++; }
  for (i = 0; i < sizeof NAME; i++) path[k + i] = NAME[i];
  h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return -1;
  got = ReadFile(h, text, sizeof text, &n, 0);
  CloseHandle(h);
  if (!got || n >= sizeof text) return -1;
  at = start_guard_find(text, n, "erviceProcessName", &digit, exe);
  if (at < 0) return -1;
  on = text[at] != ';';
  if (what < 0 || on == what) return on;
  if (!start_guard_letter(path, at, what ? 'S' : ';')) return -1;
  level = start_guard_find(text, n, "ervicePriorityLevel", &digit, exe);       /* it belongs to the other line, and means nothing alone */
  if (level >= 0) start_guard_letter(path, level, what ? 'S' : ';');
  return what;
}

/* The first line of the service. 0: end at once, without doing anything */
static int start_guard_begin(void)
{
  start_guard_place w;
  wchar_t full[260], path[330];
  DWORD n, put = 0;
  HANDLE h;
  if (!start_guard_where(&w, full)) return 0;
  start_guard_file(&w, 0, path);
  CreateDirectoryW(path, 0);
  start_guard_file(&w, "starting", path);
  h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return 0;            /* it cannot be counted: then nothing is risked */
  n = SetFilePointer(h, 0, 0, FILE_END);              /* one byte for each start */
  if (n < START_GUARD_TRIES && (!WriteFile(h, "1", 1, &put, 0) || put != 1 || !FlushFileBuffers(h))) put = 0;
  CloseHandle(h);
  if (n < START_GUARD_TRIES) return put == 1;
  if (start_guard_line(&w, w.exe, 0) == 0) DeleteFileW(path);        /* else the next start tries that again, and ends as well */
  return 0;
}

/* It has run as it should. Call it once it has done everything that could go wrong, and a minute has passed */
static void start_guard_ok(void)
{
  start_guard_place w;
  wchar_t full[260], path[330];
  if (!start_guard_where(&w, full)) return;
  start_guard_file(&w, "starting", path);
  DeleteFileW(path);
}

/* For the app's screen, whose program is in the same folder: does the unit start this service by itself? 1 yes, 0 no, -1 not known */
static inline int start_guard_on(const wchar_t *service)
{
  start_guard_place w;
  wchar_t full[260];
  return start_guard_where(&w, full) ? start_guard_line(&w, service, -1) : -1;
}

/* The user switches it, from the unit's next start on. 1: done */
static inline int start_guard_switch(const wchar_t *service, int on)
{
  start_guard_place w;
  wchar_t full[260], path[330];
  if (!start_guard_where(&w, full)) return 0;
  on = on != 0;
  if (on) { start_guard_file(&w, "starting", path); DeleteFileW(path); }
  return start_guard_line(&w, service, on) == on;
}
