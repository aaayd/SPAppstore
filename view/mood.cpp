/* mood.cpp - the colour that the car's mood light is set to, for the colours of the screen (qml/Material.js).
 *
 * Only the unit's settings program, VehicleFunction.exe, knows it: it keeps every setting as a number in one list in its memory.
 * Number 16 is how the light gets its colour (0 by the temperature, 1 the colour chosen in the menu), number 158 which colour that
 * is, 2 to 8 in the order of the menu. Both are read from there, as they are at that moment. Nothing is ever written.
 *
 * Where the list is differs from version to version, so it is looked for by the small function that gives number 158 to the menu:
 * the same instructions, once each, in the programs of an IHU 3.0 and 3.2. Where they are not found the colours are the usual ones.
 *
 * Two ways before this one: AppSettingLib.dll has number 16 only, and said 0 in a car whose light was purple by choice. The driver's
 * record in the unit's store (NStorageLib.dll) has both, but from the last time that the unit went off, and after the version that
 * read it was closed it did not open again. Do not load that library here.
 *
 * It runs beside the start of Qt in a thread, and when it takes long the screen comes in its usual colours. Should it end the
 * program, a mark is left: after two of those this version does not ask again. */
#include "view.h"

#define TEXT 0x11000u                                      /* where the code of every program of the unit begins */
#define TEXT_MAX 0x200000u
#define PAGE 0x1000u
#define HOW 16u
#define COLOUR 158u

static const wchar_t *const NAMES[] = { L"Frosty White", L"Toscana White", L"Ember Gold", L"Sunset", L"Rainforest", L"Glacier Blue", L"Grape Yard" };
static const wchar_t *g_why = L"not asked";
static HANDLE g_asking;
static int g_how = -1, g_colour = -1;

/* PROCESSENTRY32 of tlhelp32.h, as in core/platform/unit_ihu.c */
struct Program { unsigned size, usage, id, heap, module, threads, parent; int prio; unsigned flags; wchar_t name[260]; unsigned base, key; };
static_assert(sizeof(Program) == 564, "tlhelp32.h");

static BOOL (*g_read)(HANDLE, const void *, void *, DWORD, DWORD *);

static bool same(const wchar_t *a, const wchar_t *b)       /* b in small letters */
{
  for (; *a && *b; a++, b++) if ((*a >= L'A' && *a <= L'Z' ? *a + 32 : *a) != *b) return false;
  return *a == *b;
}

static unsigned program_id(const wchar_t *name)
{
  static Program p;
  HANDLE m = LoadLibraryW(L"toolhelp.dll");
  if (!m) return 0;
  HANDLE (*list)(unsigned, unsigned) = (HANDLE (*)(unsigned, unsigned))GetProcAddressW(m, L"CreateToolhelp32Snapshot");
  BOOL (*first)(HANDLE, Program *) = (BOOL (*)(HANDLE, Program *))GetProcAddressW(m, L"Process32First");
  BOOL (*next)(HANDLE, Program *) = (BOOL (*)(HANDLE, Program *))GetProcAddressW(m, L"Process32Next");
  BOOL (*end)(HANDLE) = (BOOL (*)(HANDLE))GetProcAddressW(m, L"CloseToolhelp32Snapshot");
  if (!list || !first || !next || !end) return 0;
  HANDLE h = list(0x40000002u, 0);                         /* the programs, without their heaps */
  if (!h || h == INVALID_HANDLE_VALUE) return 0;
  unsigned id = 0;
  int n = 0;
  p.size = sizeof p;
  if (first(h, &p)) do {
    p.name[259] = 0;
    if (same(p.name, name)) id = p.id;
    p.size = sizeof p;
  } while (!id && ++n < 400 && next(h, &p));
  end(h);
  return id;
}

static bool words(HANDLE of, unsigned at, unsigned *to, unsigned n)
{
  DWORD got = 0;
  return !(at & 3) && g_read(of, (const void *)at, to, 4 * n, &got) && got == 4 * n;
}

static unsigned called(unsigned at, unsigned bl) { return at + 8 + (unsigned)((int)(bl << 8) >> 6); }

/* where the program keeps the address of its list; 0: not found */
static unsigned list_at(HANDLE of)
{
  /* push {lr}; sub sp, #4; bl the list; mov r2, #158; add r1, sp, #0; bl the number; ldr r0, [sp]; add sp, #4; pop {pc} */
  static const unsigned GIVE[9] = { 0xE52DE004, 0xE24DD004, 0, 0xE3A02000 | COLOUR, 0xE28D1000, 0, 0xE59D0000, 0xE28DD004, 0xE49DF004 };
  static unsigned w[8 + PAGE / 4];                         /* the end of the page before, and one page */
  for (unsigned i = 0; i < 8; i++) w[i] = 0;
  for (unsigned at = TEXT; at < TEXT + TEXT_MAX; at += PAGE) {
    if (!words(of, at, w + 8, PAGE / 4)) return 0;         /* behind the code */
    for (unsigned k = 0; k + 9 <= 8 + PAGE / 4; k++) {
      unsigned i = 0;
      while (i < 9 && (GIVE[i] ? w[k + i] == GIVE[i] : w[k + i] >> 24 == 0xEB)) i++;
      if (i < 9) continue;
      unsigned f[8], from = called(at + 4 * k - 32 + 8, w[k + 2]), to;
      /* the list: ldr r4, [pc, #n]; ldr r0, [r4]; cmp r0, #0 */
      if (!words(of, from, f, 8) || f[4] >> 12 != 0xE59F4 || f[5] != 0xE5940000 || f[6] != 0xE3500000) return 0;
      return words(of, from + 16 + 8 + (f[4] & 0xFFF), &to, 1) ? to : 0;
    }
    for (unsigned i = 0; i < 8; i++) w[i] = w[PAGE / 4 + i];
  }
  return 0;
}

static const wchar_t *ask()
{
  HANDLE core = LoadLibraryW(L"coredll.dll");
  if (!core) return L"no coredll.dll";
  HANDLE (*open)(DWORD, BOOL, DWORD) = (HANDLE (*)(DWORD, BOOL, DWORD))GetProcAddressW(core, L"OpenProcess");
  g_read = (BOOL (*)(HANDLE, const void *, void *, DWORD, DWORD *))GetProcAddressW(core, L"ReadProcessMemory");
  if (!open || !g_read) return L"the unit cannot do that";
  unsigned id = program_id(L"vehiclefunction.exe"), at, list, how, colour;
  if (!id) return L"the settings program does not run";
  HANDLE of = open(0x0410 /* to ask and to read */, 0, id);
  if (!of) return L"the settings program cannot be opened";
  const wchar_t *why = 0;
  if (!(at = list_at(of))) why = L"this settings program is another one";
  else if (!words(of, at, &list, 1) || !list) why = L"its list is not there";
  else if (!words(of, list + 4 * HOW, &how, 1) || !words(of, list + 4 * COLOUR, &colour, 1)) why = L"its list cannot be read";
  else { g_how = (int)how; g_colour = (int)colour; }
  CloseHandle(of);
  return why;
}

/* one byte for each time that it was asked and has not answered */
static DWORD asking(void *)
{
  wchar_t mark[320];
  DWORD put;
  wsprintfW(mark, L"%sdata\\mood-%d", g_base, ST_VERSION_CODE);
  HANDLE h = CreateFileW(mark, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return 0;
  int before = (int)SetFilePointer(h, 0, 0, FILE_END);
  if (before < 2) WriteFile(h, "1", 1, &put, 0);
  CloseHandle(h);
  if (before >= 2) { g_why = L"asking for it did not end well twice, so it is left out"; return 0; }
  DWORD t = GetTickCount();
  g_why = ask();
  ihu_log(L"[store] mood light: asked for %u ms", GetTickCount() - t);
  DeleteFileW(mark);
  return 0;
}

void mood_ask()
{
  DWORD tid;
  g_asking = CreateThread(0, 0, asking, 0, 0, &tid);
}

/* what Material.js looks at when it is loaded: it comes before every item of the screen */
void mood_tell()
{
  if (g_asking && WaitForSingleObject(g_asking, 800) != WAIT_OBJECT_0) { ihu_log(L"[store] mood light: no answer; the usual colours"); return; }
  if (g_why) { ihu_log(L"[store] mood light: %s; the usual colours", g_why); return; }
  bool known = g_colour >= 2 && g_colour <= 8;
  ihu_log(L"[store] mood light: by %d, colour %d (%s)", g_how, g_colour, known ? NAMES[g_colour - 2] : L"unknown");
  if (g_how != 1 || !known) return;
  wchar_t text[16];
  wsprintfW(text, L"mood %d", g_colour);
  QCoreApplication::setApplicationVersion(QString::fromWCharArray((const ushort_t *)text, 6));
}
