/* mood.cpp - the colour that the car's mood light is set to, for the colours of the screen (qml/Material.js).
 *
 * The unit keeps it among the user's settings, as a number: 0 the colour follows the temperature, 1 off, 2 to 8 one of the seven
 * colours, in the order of the car's own menu. Its own browser reads it in this way: a new object, one question, away with it. It
 * is only read here, never set.
 *
 * The unit's function waits for a lock, with no end, and nobody has seen it in every car. So it runs beside the start of Qt in a
 * thread, and when it does not answer the screen comes in its usual colours. Should it end the program, a mark is left: after two of
 * those this version does not ask again. */
#include "view.h"

static const wchar_t *const NAMES[] = { L"by temperature", L"off", L"Frosty White", L"Toscana White", L"Ember Gold", L"Sunset", L"Rainforest", L"Glacier Blue", L"Grape Yard" };
static HANDLE g_asking;
static volatile int g_mood = -1;

static int ask()
{
  static unsigned room[256];                               /* the unit's object, about 120 bytes */
  HANDLE m = LoadLibraryW(L"AppSettingLib.dll");
  if (!m) return -1;
  void *(*make)(void *) = (void *(*)(void *))GetProcAddressW(m, L"??0APS_UserDataSetting@@QAA@XZ");
  void (*drop)(void *) = (void (*)(void *))GetProcAddressW(m, L"??1APS_UserDataSetting@@UAA@XZ");
  unsigned (*mood)(void *) = (unsigned (*)(void *))GetProcAddressW(m, L"?GetMoodlightColorTemperature@APS_UserDataSetting@@QAAEXZ");
  if (!make || !drop || !mood) return -1;
  make(room);
  int n = (int)(mood(room) & 0xFF);
  drop(room);
  return n;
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
  if (before >= 2) { ihu_log(L"[store] mood light: asking for it did not end well twice, so it is left out"); return 0; }
  g_mood = ask();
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
  int n = g_mood;
  ihu_log(L"[store] mood light: %d (%s)", n, n < 0 ? L"not to be had" : n > 8 ? L"unknown" : NAMES[n]);
  if (n < 2 || n > 8) return;
  wchar_t text[16];
  wsprintfW(text, L"mood %d", n);
  QCoreApplication::setApplicationVersion(QString::fromWCharArray((const ushort_t *)text, 6));
}
