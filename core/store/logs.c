/* logs.c - saves the Store's log files to a USB stick, when asked to; and deletes old ones of all apps.
 *
 * When that is done the stick may be taken out, and the screen says so. The screen's program copies its logs to the stick too, by itself
 * (view/stick_logs.cpp): it is waited for, and <data>\\stick-saved tells it to leave the stick alone until one is plugged in anew.
 *
 * With the Store's own go those of the other apps, out of the folder that all share, each app's in a folder of its name.
 *
 * Every time gets a folder of its own there, SPAppstore-logs\0001 and so on, so nothing saved earlier is lost.
 *
 * The apps keep ten runs of each of their programs in the folder they share (ihu/applog.h). What is older than the days
 * the user chose goes from there, at the start, when the choice changes, and when a new day begins: *.log in the
 * folders of the apps and nothing else. One that is open cannot be deleted, so the log of a program that runs stays.
 * The choice is kept in <data>\\log-days.txt. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define SHARED "\\HDD3\\homebrew\\logs"
#define OTHERS_MOST 24u                               /* files of other apps, of up to 512 kB each: the service does nothing else while it copies */

/* The names say how old they are: view.log is this run, view.1.log the one before, up to 9 (docs/logging.md). The newest of all apps
 * go first, so what is left out is old. */
typedef struct { const char *app, *stick; char age; u32 saved, failed; } others_ctx;

static void save_other(void *ctx, const char *name, int isdir)
{
  others_ctx *c = ctx;
  char from[400], to[400];
  u32 n = st_len(name);
  char age = n > 6 && name[n - 6] == '.' && name[n - 5] >= '1' && name[n - 5] <= '9' ? name[n - 5] : '0';
  if (isdir || n < 5 || n > 100 || !st_ieq(name + n - 4, ".log") || age != c->age || c->saved + c->failed >= OTHERS_MOST) return;
  st_fmt(to, sizeof to, "%s\\%s", c->stick, c->app);
  if (!pl_exists(to) && pl_mkdirs(to)) { c->failed++; return; }
  st_fmt(from, sizeof from, SHARED "\\%s\\%s", c->app, name);
  st_fmt(to, sizeof to, "%s\\%s\\%s", c->stick, c->app, name);
  if (!pl_copy_open(from, to)) c->saved++;
  else if (pl_exists(from)) { c->failed++; pl_log("logs: %s could not be saved", from); }      /* else its app has just moved it */
}

static void save_app(void *ctx, const char *name, int isdir)
{
  others_ctx *c = ctx;
  char dir[200];
  if (!isdir || st_len(name) > 100 || st_ieq(name, "Homebrew")) return;      /* the Store's own are saved already */
  c->app = name;
  st_fmt(dir, sizeof dir, SHARED "\\%s", name);
  pl_list(dir, save_other, c);
}

#define STICK_WAIT 10000u                             /* ms, for the screen's copy to end */

static int save_logs(char *said, u32 cap)
{
  static const char *const TEMP[] = { "SPAppstore.log", "SPAppstore_boot.log" };
  static const char *const DATA[] = { "store.log", "view.log" };
  sticks_t sticks;
  others_ctx others;
  char dir[80], from[300], to[340];
  u32 i, k, saved = 0, failed = 0;
  sticks_find(&sticks);
  if (!sticks.n) {
    pl_log("logs: no USB stick");
    st_copy(said, cap, "No USB stick found. Plug one in, wait a few seconds and tap again.");
    return -1;
  }
  for (k = 0; k < sticks.n; k++) {
    for (i = 1; i < 10000; i++) {
      st_fmt(dir, sizeof dir, "\\%s\\SPAppstore-logs\\%s%u", sticks.names[k], i < 10 ? "000" : i < 100 ? "00" : i < 1000 ? "0" : "", i);
      if (!pl_exists(dir)) break;
    }
    pl_log("logs: saving to %s", dir);
    if (i < 10000 && pl_mkdirs(dir) == 0) break;
    pl_log("logs: the folder could not be made");
  }
  if (k == sticks.n) {
    st_copy(said, cap, "The USB stick cannot be written to. It may be full or write-protected.");
    return -1;
  }
  for (i = 0; i < 4; i++) {
    const char *name = i < 2 ? DATA[i] : TEMP[i - 2];
    if (i < 2) data_path(from, sizeof from, name);
    else st_fmt(from, sizeof from, "\\Temp\\%s", name);
    if (!pl_exists(from)) continue;
    st_fmt(to, sizeof to, "%s\\%s", dir, name);
    if (pl_copy_open(from, to)) { failed++; pl_log("logs: %s could not be saved", from); }
    else saved++;
  }
  memset(&others, 0, sizeof others);
  others.stick = dir;
  for (others.age = '0'; others.age <= '9' && !others.failed; others.age++) pl_list(SHARED, save_app, &others);      /* one that fails: the stick is full, or gone */
  saved += others.saved; failed += others.failed;
  if (failed || !saved) {
    st_fmt(said, cap, "Only %u of %u logs could be saved. The USB stick may be full, or was taken out.", saved, saved + failed);
    return -1;
  }
  st_fmt(said, cap, "%u logs saved to the USB stick, in the folder %s. You can take it out now. Read them before you share them.", saved, st_find(dir, "SPAppstore-logs"));
  pl_log("logs: %u saved", saved);
  data_path(from, sizeof from, "stick-saved");
  pl_write_all(from, "1", 1);
  return 0;
}

/* 0: saved, and "said" says where; -1: "said" says why not */
int store_save_logs(char *said, u32 cap)
{
  int rc;
  if (!pl_stick_lock(STICK_WAIT)) {
    pl_log("logs: the stick is still being written to");
    st_copy(said, cap, "The USB stick is still being written to. Leave it in, wait a moment and tap again.");
    return -1;
  }
  rc = save_logs(said, cap);
  pl_stick_unlock();
  return rc;
}

/* ---- the old ones in the shared folder */

#define DAYS_USUAL 30u
#define DAYS_MOST 365u
#define DAY_2024 739251u                              /* before that the unit did not know the time: such a date says nothing */

typedef struct { const char *dir; u32 day, second, keep, gone; int all; } clean_ctx;

static void clean_file(void *ctx, const char *name, int isdir)
{
  clean_ctx *c = ctx;
  char path[400];
  u32 n = st_len(name), day, second;
  if (isdir || n < 5 || !st_ieq(name + n - 4, ".log") || st_len(c->dir) + n + 2 > sizeof path) return;
  st_fmt(path, sizeof path, "%s\\%s", c->dir, name);
  if (c->all) { if (!pl_delete(path)) c->gone++; return; }
  if (pl_written(path, &day, &second) || day < DAY_2024 || day > c->day) return;
  day = c->day - day;                                 /* its age */
  if (day > c->keep || (day == c->keep && c->second > second)) if (!pl_delete(path)) c->gone++;
}

static void clean_app(void *ctx, const char *name, int isdir)
{
  clean_ctx *c = ctx;
  char dir[300];
  if (!isdir || st_len(name) > 200) return;
  st_fmt(dir, sizeof dir, SHARED "\\%s", name);
  c->dir = dir;
  pl_list(dir, clean_file, c);
}

/* those of any age; what is open stays here too */
void logs_clear(void)
{
  clean_ctx c;
  memset(&c, 0, sizeof c);
  c.all = 1;
  pl_list(SHARED, clean_app, &c);
  pl_log("logs: %u deleted", c.gone);
}

static int g_cleaning, g_clean_again;

static void clean_thread(void *arg)
{
  clean_ctx c;
  int again;
  (void)arg;
  do {
    memset(&c, 0, sizeof c);
    pl_lock(); c.keep = g_st.log_days; g_clean_again = 0; pl_unlock();
    pl_now(&c.day, &c.second);
    if (c.keep && c.day >= DAY_2024) pl_list(SHARED, clean_app, &c);
    if (c.gone) pl_log("logs: %u older than %u days deleted", c.gone, c.keep);
    pl_lock(); again = g_clean_again; if (!again) g_cleaning = 0; pl_unlock();
  } while (again);
}

static void clean_start(void)
{
  int go;
  pl_lock(); go = !g_cleaning; g_cleaning = g_clean_again = 1; pl_unlock();
  if (go && pl_thread(clean_thread, 0)) { pl_lock(); g_cleaning = 0; pl_unlock(); }
}

void logs_tick(void)
{
  static u32 done;
  u32 day, second;
  pl_now(&day, &second);
  if (day == done) return;
  done = day;
  clean_start();
}

void logs_load(void)
{
  char path[300], *text;
  u32 size = 0, days;
  data_path(path, sizeof path, "log-days.txt");
  text = pl_read_all(path, &size, 16);
  g_st.log_days = text && st_parse_u32(text, &days) && days <= DAYS_MOST ? days : DAYS_USUAL;
  pl_free(text);
}

const char *logs_keep(u32 days)
{
  const char *why;
  char text[16];
  if (days > DAYS_MOST) return "That is too long.";
  st_fmt(text, sizeof text, "%u", days);
  if ((why = keep_choice("log-days.txt", text)) != 0) return why;
  pl_lock(); g_st.log_days = days; pl_unlock();
  pl_log("logs: kept for %u days (0: always)", days);
  clean_start();
  return 0;
}
