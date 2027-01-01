/* mood.cpp - the colour that the car's mood light is set to, for the colours of the screen (qml/Material.js).
 *
 * The unit keeps it in two parts. Among the user's settings is how the light gets its colour: 0 by the temperature, 1 by the colour
 * chosen in the menu. Which one that is, 2 to 8 in the order of the menu, its settings program (VehicleFunction.exe) has for itself
 * alone. It writes it into the driver's record in the unit's store (NBackupData) when the unit goes off or the driver changes, so a
 * colour chosen now is seen after the next time that the car was off. Both are only read here, never set.
 *
 * The record has a byte or more for each of 187 settings (3577 bytes), two pieces of 0x250 and 0x190 bytes, then 0x802 bytes, of which
 * the second is the colour. Read from the unit's programs of an IHU 3.0 and 3.2; no car has confirmed it, so the numbers are in the log.
 *
 * The unit's functions wait for locks, with no end, and nobody has seen them in every car. So this runs beside the start of Qt in a
 * thread, and when it does not answer the screen comes in its usual colours. Should it end the program, a mark is left: after two of
 * those this version does not ask again. */
#include "view.h"

#define RECORD (3577 + 0x250 + 0x190 + 0x802)
#define HOW_AT 17                                          /* how the light got its colour when the record was written */
#define COLOUR_AT (RECORD - 0x802 + 1)

static const wchar_t *const NAMES[] = { L"Frosty White", L"Toscana White", L"Ember Gold", L"Sunset", L"Rainforest", L"Glacier Blue", L"Grape Yard" };
enum { HOW, LEVEL, AMBIENCE, AMBIENCE_LEVEL, DRIVER, ASKED };
static const wchar_t *const ASK[ASKED] = {
  L"?GetMoodlightColorTemperature@APS_UserDataSetting@@QAAEXZ", L"?GetMoodLightIntensitySetting@APS_UserDataSetting@@QAAEXZ",
  L"?GetAmbienceLightLevelTemperatureSetting@APS_UserDataSetting@@QAAEXZ", L"?GetAmbiencelightIntensitySetting@APS_UserDataSetting@@QAAEXZ",
  L"?GetProfileKeyID@APS_UserDataSetting@@QAAEXZ" };
static HANDLE g_asking;
static int g_said[ASKED] = { -1, -1, -1, -1, -1 }, g_record = -1, g_kept_how = -1, g_kept = -1;

static void ask_settings()
{
  static unsigned room[256];                               /* the unit's object, about 120 bytes */
  HANDLE m = LoadLibraryW(L"AppSettingLib.dll");
  if (!m) return;
  void *(*make)(void *) = (void *(*)(void *))GetProcAddressW(m, L"??0APS_UserDataSetting@@QAA@XZ");
  void (*drop)(void *) = (void (*)(void *))GetProcAddressW(m, L"??1APS_UserDataSetting@@UAA@XZ");
  if (!make || !drop) return;
  make(room);
  for (int i = 0; i < ASKED; i++) {
    unsigned (*get)(void *) = (unsigned (*)(void *))GetProcAddressW(m, ASK[i]);
    if (get) g_said[i] = (int)(get(room) & 0xFF);
  }
  drop(room);
}

/* the record of the driver who is logged in: 1 to 12, 13 is the guest */
static void ask_record(int driver)
{
  static unsigned room[256];                               /* the unit's object, about 40 bytes */
  static unsigned char record[RECORD + 64];
  char key[32] = "APS_PROFILE_GUEST";
  if (driver < 1 || driver > 13) return;
  if (driver < 13) {
    int n = 12;
    if (driver > 9) key[n++] = '1';
    key[n++] = (char)('0' + driver % 10);
    key[n] = 0;
  }
  HANDLE m = LoadLibraryW(L"NStorageLib.dll");
  if (!m) return;
  void *(*make)(void *) = (void *(*)(void *))GetProcAddressW(m, L"??0NBackupData@@QAA@XZ");
  void (*drop)(void *) = (void (*)(void *))GetProcAddressW(m, L"??1NBackupData@@UAA@XZ");
  int (*open)(void *, const char *) = (int (*)(void *, const char *))GetProcAddressW(m, L"?OpenKey@NBackupData@@UAAHPBD@Z");
  int (*read)(void *, void *, unsigned) = (int (*)(void *, void *, unsigned))GetProcAddressW(m, L"?Read@NBackupData@@UAAHPAXK@Z");
  int (*close)(void *) = (int (*)(void *))GetProcAddressW(m, L"?CloseKey@NBackupData@@UAAHXZ");
  if (!make || !drop || !open || !read || !close) return;
  make(room);
  g_record = 0;
  if (open(room, key) == 1) {
    g_record = read(room, record, RECORD) == 1 ? 2 : 1;
    close(room);
  }
  drop(room);
  if (g_record == 2) { g_kept_how = record[HOW_AT]; g_kept = record[COLOUR_AT]; }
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
  ask_settings();
  ask_record(g_said[DRIVER]);
  DeleteFileW(mark);
  return 0;
}

void mood_ask()
{
  DWORD tid;
  g_asking = CreateThread(0, 0, asking, 0, 0, &tid);
}

static bool a_colour(int n) { return n >= 2 && n <= 8; }

/* what Material.js looks at when it is loaded: it comes before every item of the screen */
void mood_tell()
{
  if (g_asking && WaitForSingleObject(g_asking, 800) != WAIT_OBJECT_0) { ihu_log(L"[store] mood light: no answer; the usual colours"); return; }
  /* 2 is also what the record has when nobody has ever chosen a colour: with a light that follows the temperature it says nothing */
  int n = a_colour(g_said[HOW]) ? g_said[HOW] : a_colour(g_kept) && (g_said[HOW] == 1 || g_kept != 2) ? g_kept : 0;
  ihu_log(L"[store] mood light: %d (%s); by %d, level %d, ambience %d, level %d; driver %d, record %d: by %d, colour %d", n, n ? NAMES[n - 2] : L"the usual colours",
          g_said[HOW], g_said[LEVEL], g_said[AMBIENCE], g_said[AMBIENCE_LEVEL], g_said[DRIVER], g_record, g_kept_how, g_kept);
  if (!n) return;
  wchar_t text[16];
  wsprintfW(text, L"mood %d", n);
  QCoreApplication::setApplicationVersion(QString::fromWCharArray((const ushort_t *)text, 6));
}
