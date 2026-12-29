/* background.c - updates apps, and Homebrew itself, when the car is started, without anybody opening Homebrew.
 *
 * Off as shipped. While it is on, the unit starts this service (boot_line in autostart.c), and a service that crashes
 * there can take the unit down at every start: it did on the IHU 3.0. So nothing here is trusted:
 *
 *   - Before each step a mark goes to the disk (<data>\background-step), and away after it. The first thing a service
 *     does is to look for one (background_first, before the unit's Qt is touched). If it is there, the last step ended in
 *     a crash, or the unit went down in it, which cannot be told apart. Then all this is switched off at once: the unit does not
 *     start the service any more, and the user is told what it was. The line in the manifest is put back by the user only.
 *   - Switching it on begins a test run that installs nothing. Its first part runs at once, with the screen open. The second
 *     one runs when the unit has started the service by itself. <data>\background-test.txt says which step was begun and
 *     which was done, and ends with "complete" only if all were. No update happens at a start that does not find that.
 *   - After an update of Homebrew the new program has to run for a while before the unit is told to start it, and does
 *     the second part again.
 *   - A version of an app is tried once. Its programs are checked for instructions this processor lacks (cpu.c), the
 *     version before is kept, and if the unit goes down in the next start its service is not started any more either.
 *   - A USB stick with a file named homebrew_recovery switches off all of this, and every other homebrew service (rescue()).
 *
 * The unit mostly sleeps when the car is off, and wakes: the clock has then gone on while the ticks stood still. That
 * counts as a start for the updates, but not for the test. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define BOOT_MS 180000u                               /* a service that starts later than this was not started with the unit */
#define SETTLE_MS (g_st.quick ? 2000u : 60000u)       /* this long nothing is done but to be there */
#define RETRY_MS (g_st.quick ? 1500u : 60000u)        /* the car's connection takes 80 to 330 s to be there */
#define TRIES 30
#define CLOSED_S (g_st.quick ? 3u : 30u)              /* nobody has seen the screen for this long: it is not in use */
#define REPLACE_MS (g_st.quick ? 0u : 240000u)        /* Homebrew is not replaced sooner after the start of the unit */
#define TRY_MAX (30u * 1024u * 1024u)                 /* the largest app that the test downloads */

enum { OFF, FIRST, SECOND, ON };
static const char *const STATES[] = { "off", "first", "second", "on" };

/* the texts under the lock */
static struct {
  int state, armed, running, working, settled, due, left;
  volatile int stop;
  u32 since, up, wall, ticks;                         /* since: when this service started; up: how long the unit had run when the first part was done */
  char step[160], note[300], off[600], last[300], stick[64];
  int marked;
} g_bg;

static void file(char *out, u32 cap, const char *what) { char name[40]; st_fmt(name, sizeof name, "background%s", what); data_path(out, cap, name); }

static void say(char *what, u32 cap, const char *text) { pl_lock(); st_copy(what, cap, text); pl_unlock(); }
#define SAY(field, text) say(g_bg.field, sizeof g_bg.field, text)

static void drop(const char *what)
{
  char path[300];
  file(path, sizeof path, what); pl_delete(path);
  st_cat(path, sizeof path, ".tmp"); pl_delete(path);
}

/* the number at *p, and on to what comes after it */
static u32 take(const char **p)
{
  char t[16];
  u32 n = 0, v = 0;
  while (**p == ' ') (*p)++;
  while (**p > ' ' && n + 1 < sizeof t) t[n++] = *(*p)++;
  t[n] = 0;
  return st_parse_u32(t, &v) ? v : 0;
}

/* ---- the mark ------------------------------------------------------------------------------- */

static int mark(const char *kind, const char *text)
{
  char path[300], b[260];
  file(path, sizeof path, "-step");
  st_fmt(b, sizeof b, "%u %u %s\n%s", pl_uptime(), (u32)ST_VERSION_CODE, kind, text);
  if (pl_write_all(path, b, st_len(b))) { pl_log("background: the safety mark could not be written"); return -1; }
  g_bg.marked = 1;
  SAY(step, text);
  return 0;
}

static void unmark(void)
{
  drop("-step");
  g_bg.marked = 0;
  SAY(step, "");
}

/* ---- the record of the test ------------------------------------------------------------------- */

static void record(const char *word, const char *text)
{
  char path[300];
  u32 n = 0;
  char *was;
  st_buf b;
  file(path, sizeof path, "-test.txt");
  was = text ? pl_read_all(path, &n, 16384) : 0;
  sb_init(&b);
  if (was) sb_str(&b, was);
  else sb_fmt(&b, "Test run of updates in the background, Homebrew " ST_VERSION "\r\n");
  if (text) sb_fmt(&b, "%s %s\r\n", word, text);
  if (!b.failed) pl_write_all(path, b.p, b.len);
  sb_free(&b); pl_free(was);
  if (text) pl_log("background: test: %s %s", word, text);
}

static int recorded(void)                             /* is it complete, for this version */
{
  char path[300], end[40];
  u32 n = 0, k;
  char *t;
  int yes;
  file(path, sizeof path, "-test.txt");
  t = pl_read_all(path, &n, 16384);
  st_fmt(end, sizeof end, "\r\ncomplete %u\r\n", (u32)ST_VERSION_CODE);
  k = st_len(end);
  yes = t && n >= k && st_eq(t + n - k, end);
  pl_free(t);
  return yes;
}

/* ---- on, off --------------------------------------------------------------------------------- */

static int save_state(int state)
{
  char path[300], b[60];
  file(path, sizeof path, "");
  st_fmt(b, sizeof b, "%d %u %u", state, (u32)ST_VERSION_CODE, g_bg.up);
  if (pl_write_all(path, b, st_len(b))) return -1;
  pl_lock(); g_bg.state = state; pl_unlock();
  return 0;
}

/* why: for the user to read, until it is closed; 0: they switched it off */
static void switch_off(const char *why)
{
  char path[300];
  pl_lock(); g_bg.state = OFF; g_bg.stop = 1; g_bg.due = 0; g_bg.armed = 0; pl_unlock();
  drop("");
  boot_sync();                                        /* the unit does not start the service any more */
  SAY(note, "");
  if (!why) { pl_log("background: switched off by the user"); return; }
  SAY(off, why);
  file(path, sizeof path, "-off");
  pl_write_all(path, why, st_len(why));
  pl_log("background: SWITCHED OFF: %s", why);
}

int background_boots(void) { return g_bg.state >= SECOND && g_bg.armed; }

static void manifest_of(char *out, u32 cap, u32 id)
{
  app_root(out, cap, id);
  st_cat(out, cap, "\\app\\ManifestFile.ini");
}

/* takes an app's service out of its manifest; 1: there was one, -1: it could not be changed */
static int silence(u32 id)
{
  static const char WORD[] = "ServiceProcessName";
  char path[300];
  u32 n = 0, i, k = 0;
  u8 *t;
  manifest_of(path, sizeof path, id);
  t = pl_read_all(path, &n, 65536);
  for (i = 0; t && i < n && WORD[k]; i++) if (t[i]) k = t[i] == (u8)WORD[k] ? k + 1 : t[i] == (u8)WORD[0] ? 1 : 0;      /* UTF-16 has a 0 after each letter */
  pl_free(t);
  if (!t || WORD[k]) return 0;
  return boot_line(path, 0) ? -1 : 1;
}

/* The unit went down, or the service ended, in the middle of something. Nothing of the Store runs yet: only files. */
static void crashed(const char *kind, const char *text)
{
  char path[300], why[600], *last;
  const char *p;
  u32 n = 0, id, apps = 0;
  data_path(path, sizeof path, "autostart");          /* it needs the same service, which may be what crashes */
  pl_delete(path);
  file(path, sizeof path, "-last");
  last = pl_read_all(path, &n, 2048);
  for (p = last ? last : ""; (id = take(&p)) != 0; ) if (silence(id) > 0) apps++;
  pl_free(last);
  st_fmt(why, sizeof why, "The unit was switched off, or something crashed, during this step: %s. To be safe nothing of Homebrew starts with the car any more.%s",
         text[0] ? text : "not known", apps ? " Nor do the services of the apps that were updated the last time: install them again to get those back." : "");
  switch_off(why);
  record("STOPPED at", st_eq(kind, "start") ? "the start with the unit" : text);
  drop("-last");
  unmark();                                           /* last: until then the next start does all this again */
}

int background_first(void)
{
  char path[300], kind[16], text[200], *t;
  const char *p;
  u32 n = 0, up = 0, code = 0, i, now = pl_uptime();
  int there;
  memset(&g_bg, 0, sizeof g_bg);
  g_bg.since = pl_ticks();
  file(path, sizeof path, "");
  t = pl_read_all(path, &n, 60);
  if (t && t[0] > '0' && t[0] <= '3') {
    p = t;
    g_bg.state = (int)take(&p); code = take(&p); g_bg.up = take(&p);
    g_bg.armed = code == ST_VERSION_CODE;             /* a new version has to show first that it runs */
  }
  pl_free(t);

  file(path, sizeof path, "-step");
  there = pl_exists(path);
  t = pl_read_all(path, &n, 400);
  if (!there) { st_cat(path, sizeof path, ".tmp"); there = pl_exists(path); }     /* it went down while the mark was written */
  if (there) {
    p = t ? t : "";
    up = take(&p); code = take(&p);
    while (*p == ' ') p++;
    for (i = 0; p[i] > ' ' && i + 1 < sizeof kind; i++) kind[i] = p[i];
    kind[i] = 0;
    for (p += i; *p && *p <= ' '; p++) {}
    st_copy(text, sizeof text, p);
    if (st_eq(kind, "homebrew") && code && code != ST_VERSION_CODE) unmark();   /* this version has taken over, as it was to, maybe only at the next start */
    else if (st_eq(kind, "homebrew") && now >= up && !(g_st.unit_started && now < BOOT_MS)) {
      g_bg.left = 1; g_bg.marked = 1;                 /* or is about to */
    } else crashed(kind, text);
  }
  pl_free(t);
  if (g_bg.state >= SECOND && (now < BOOT_MS || (g_bg.state == ON && g_st.unit_started)) && !g_bg.marked && mark("start", "Starting with the car")) switch_off("The unit's storage does not take the safety mark, without which nothing is done in the background.");
  return 0;
}

/* ---- the recovery stick -------------------------------------------------------------------------- */

typedef struct { const char *dir; char *found; u32 cap; int depth; } stick_ctx;

/* Any file will do whose name begins with this, with whatever ending or none: it is not read. So one can be made anywhere,
 * and "homebrew_recovery.txt" or "homebrew_recovery (1)" is as good */
#define RECOVERY "homebrew_recovery"
static void stick_one(void *vctx, const char *name, int isdir)
{
  stick_ctx *c = vctx, sub;
  char dir[300];
  if (c->found[0]) return;
  if (isdir) {
    if (c->depth || name[0] == '.' || name[0] == '$') return;
    st_fmt(dir, sizeof dir, "%s\\%s", c->dir, name);
    sub = *c; sub.dir = dir; sub.depth = 1;
    pl_list(dir, stick_one, &sub);
    return;
  }
  if (st_istarts(name, RECOVERY)) st_copy(c->found, c->cap, name);
}

static int look_for_stick(char *found, u32 cap)
{
  sticks_t s;
  stick_ctx c;
  char dir[40];
  u32 i;
  found[0] = 0;
  sticks_find(&s);
  for (i = 0; i < s.n && !found[0]; i++) {
    st_fmt(dir, sizeof dir, "\\%s", s.names[i]);
    c.dir = dir; c.found = found; c.cap = cap; c.depth = 0;
    pl_list(dir, stick_one, &c);
  }
  return found[0] != 0;
}

/* everything of Homebrew that starts by itself is switched off, once for each time the stick is plugged in */
static void rescue(const char *name)
{
  char why[600];
  u32 ids[ST_MAX_INSTALLED], n, i, bad = 0, had = 0;
  pl_lock();
  for (n = 0; n < g_st.ninst; n++) ids[n] = g_st.inst[n].id;
  pl_unlock();
  pl_log("background: the recovery stick is there: %s", name);
  queue_stop();
  autostart_set(0);
  notify_off("The recovery stick switched them off.");
  for (i = 0; i < n; i++) { int r = silence(ids[i]); if (r) had++; if (r < 0) bad++; }
  st_fmt(why, sizeof why, "The recovery stick is plugged in (%s). Updates in the background and notifications are off, no app opens with the car, and no service of an app that Homebrew installed starts with the unit any more (%u had one). Install an app again to get its service back.%s",
         name, had, bad ? " Some could not be changed: restart the unit with the stick in." : "");
  switch_off(why);
}

const char *background_stick(void)
{
  char found[64];
  int fresh;
  if (!look_for_stick(found, sizeof found)) { SAY(stick, ""); return 0; }
  pl_lock(); fresh = !g_bg.stick[0]; st_copy(g_bg.stick, sizeof g_bg.stick, found); pl_unlock();
  if (fresh) rescue(found);
  return g_bg.stick;
}

/* ---- the steps ------------------------------------------------------------------------------------- */

static int unwanted(void) { return g_bg.stop || g_st.quit || background_stick() != 0; }

/* 0: go on. test: it is written down */
static int begin(const char *text, int test)
{
  if (unwanted()) return -1;
  if (test) record("begin", text);
  return mark(test ? "test" : "step", text);
}

static void done(const char *text, int test)
{
  if (test) record("done ", text);
  unmark();
}

static void rest(u32 ms) { u32 t = pl_ticks(); while (pl_ticks() - t < ms && !g_bg.stop && !g_st.quit) pl_sleep(200); }

/* until nobody has seen the Store's screen for a while; 0: so it is. The unit keeps the screen's program running unseen,
 * which does not count. Gives up after half an hour */
static int wait_closed(const char *what)
{
  u32 i, closed = 0;
  for (i = 0; i < 1800 && closed < CLOSED_S; i++) {
    if (g_bg.stop || g_st.quit) return -1;
    if (!permit_shown()) closed++;
    else { if (!i || closed) pl_log("background: Homebrew is open, %s waits", what); closed = 0; }
    pl_sleep(g_st.quick ? 100 : 1000);
  }
  if (closed >= CLOSED_S) return 0;
  pl_log("background: Homebrew was open all the time: %s waits for the next start", what);
  return -1;
}

static void wait_job(void) { while (job_waits() && !g_st.quit) pl_sleep(200); }

/* 0: at least one repository was read; else why not, in err */
static const char *read_repos(char *err, u32 cap)
{
  u32 i, on = 0, good = 0;
  err[0] = 0;
  for (i = 0; i < 100; i++) {
    wait_job();
    if (g_bg.stop) return "it was stopped";
    if (!store_start_refresh(0)) break;
    pl_sleep(200);
  }
  if (i == 100) return "something else was going on all the time";
  wait_job();
  pl_lock();
  for (i = 0; i < g_st.nrepos; i++) {
    st_repo *r = &g_st.repos[i];
    if (r->off) continue;
    on++;
    if (r->loaded && !r->error[0]) good++;
    else if (!err[0]) st_copy(err, cap, r->error);
  }
  pl_unlock();
  if (!on) return "no repository is switched on";
  return good ? 0 : err[0] ? err : "no repository could be read";
}

/* downloads one app, unpacks and checks it, and throws it away: all of an update but the installing. 0, or why not */
static const char *rehearse(char *err, u32 cap)
{
  st_app *app = pl_alloc(sizeof *app);
  char dir[320];
  const char *why;
  pkg_info info;
  u32 i, job;
  int have = 0;
  if (!app) return "out of memory";
  pl_lock();
  for (i = 0; i < g_st.napps; i++) {                  /* the smallest one that is installed, or of all */
    st_app *a = &g_st.apps[i];
    int mine = store_installed(a->id) != 0;
    if (a->id == ST_STORE_ID || a->size > TRY_MAX || !ihu_made_for(a) || mine < have || (app->id && mine == have && a->size >= app->size)) continue;
    *app = *a; have = mine;
  }
  pl_unlock();
  if (!app->id) { record("note ", "no app there that could be tried"); pl_free(app); return 0; }
  while (!(job = job_begin("test", app->name))) { if (g_bg.stop || g_st.quit) { pl_free(app); return "it was stopped"; } pl_sleep(500); }
  net_begin();
  why = get_package(job, app, &info, err, cap);
  net_end();
  data_path(dir, sizeof dir, "tmp\\stage\\app");
  if (!why) {
    char said[256];
    job_phase(job, "checking the programs", 0);
    if (cpu_check(dir, info.view, said, sizeof said)) record("note ", said);      /* it would not be installed: that is what the check is for */
  }
  data_path(dir, sizeof dir, "tmp");
  pl_rmtree(dir); pl_mkdirs(dir);
  job_end(job, 0);
  pl_free(app);
  return why;
}

/* the test did not get through, but nothing crashed */
static void failed(const char *step, const char *why)
{
  char t[600];
  record("FAILED", step);
  unmark();
  if (g_bg.stop) return;
  st_fmt(t, sizeof t, "The test run stopped at this step: %s. The reason: %s", step, why);
  switch_off(t);
}

static const char *try_files(void)
{
  static const char TEXT[] = "written by the test run";
  char path[300], ini[300];
  char *t;
  u32 n = 0, was, now = 0;
  int same;
  file(path, sizeof path, "-try");
  if (pl_write_all(path, TEXT, sizeof TEXT - 1)) return "a file could not be written.";
  t = pl_read_all(path, &n, 100);
  same = t && st_eq(t, TEXT);
  pl_free(t);
  if (!same) return "what was written could not be read again.";
  /* the line that has the unit start the service: put into a copy of the manifest, and out again */
  st_fmt(ini, sizeof ini, "%s\\ManifestFile.ini", g_st.app_dir);
  was = store_manifest_version(ini);
  same = pl_copy(ini, path) == 0 && boot_line(path, 1) == 0 && store_manifest_version(path) == was && boot_line(path, 0) == 0;
  if (same) now = store_manifest_version(path);
  if (pl_delete(path)) return "a file could not be deleted.";
  return same && now == was ? 0 : "Homebrew's manifest could not be changed.";
}

static void test_first(void)
{
  static const char *const STEP[] = { "Writing files", "Reading the repositories", "Downloading and checking an app" };
  char err[256];
  const char *why;
  u32 i;
  record("", 0);
  for (i = 0; i < 3; i++) {
    if (begin(STEP[i], 1)) { if (!g_bg.stop) failed(STEP[i], "the safety mark could not be written."); return; }
    why = i == 0 ? try_files() : i == 1 ? read_repos(err, sizeof err) : rehearse(err, sizeof err);
    if (why) { failed(STEP[i], why); return; }
    done(STEP[i], 1);
    if (g_bg.stop) return;
  }
  g_bg.up = pl_uptime();
  if (save_state(SECOND)) { failed("Saving the result", "a file could not be written."); return; }
  g_bg.armed = 1;
  if (boot_sync()) { failed("Telling the unit to start Homebrew's service", "Homebrew's manifest could not be changed."); return; }
  record("done ", "the first part; the second one runs when the unit starts Homebrew's service");
}

/* reads the repositories; without a connection again and again, as it takes a while to be there. 0: they are read */
static int get_online(const char *step, int test)
{
  char err[256], note[300];
  const char *why = "";
  int i;
  for (i = 0; i < TRIES; i++) {
    if (begin(step, test && !i)) return -1;
    why = read_repos(err, sizeof err);
    unmark();
    if (!why) { if (test) record("done ", step); SAY(note, ""); return 0; }
    st_fmt(note, sizeof note, "No connection at the last start: %s", why);
    if (!g_bg.stop) SAY(note, note);
    rest(RETRY_MS);
  }
  if (test) record("note ", note);
  return -1;
}

static void test_second(void)
{
  static const char *const STEP[] = { "Reading the repositories, without the screen", "Downloading and checking an app, without the screen", "Running for another minute" };
  char err[256], num[12];
  const char *why;
  int i;
  record("done ", "the unit started Homebrew's service");
  for (i = 0; ; i++) {
    if (i == 5 || wait_closed("the test")) { if (!g_bg.stop && !g_st.quit) record("note ", "Homebrew was open all the time"); return; }
    record("note ", permit_screen() ? "Homebrew is closed; the unit keeps its screen running unseen" : "Homebrew is closed, and its screen is not running");
    if (get_online(STEP[0], 1)) return;               /* the next start tries again: nothing went wrong but the connection */
    if (begin(STEP[1], 1)) return;
    why = rehearse(err, sizeof err);
    if (why || !permit_shown()) break;
    unmark();
    record("note ", "Homebrew was opened meanwhile, so that does not count");
  }
  if (why) {
    char note[300];
    unmark();
    record("note ", why);
    st_fmt(note, sizeof note, "At the last start: %s", why);
    if (!g_bg.stop) SAY(note, note);
    return;
  }
  done(STEP[1], 1);
  if (begin(STEP[2], 1)) return;
  rest(SETTLE_MS);
  if (g_bg.stop || g_st.quit) { unmark(); return; }
  done(STEP[2], 1);
  st_fmt(num, sizeof num, "%u", (u32)ST_VERSION_CODE);
  record("complete", num);
  if (!recorded() || save_state(ON)) { failed("Saving the result", "a file could not be written."); return; }
  pl_log("background: the test is complete; updates begin at the next start");
}

/* ---- the updates ----------------------------------------------------------------------------------- */

/* the versions that were tried, one "id code" to a line: add, take out again, or only ask */
static int tried(u32 id, u32 code, int how)
{
  char path[300], line[40], *t, *at;
  u32 n = 0, k;
  st_buf b;
  int there;
  file(path, sizeof path, "-tried");
  t = pl_read_all(path, &n, 8192);
  st_fmt(line, sizeof line, "%u %u\n", id, code);
  k = st_len(line);
  for (at = t; at && *at; ) { if (st_starts(at, line)) break; while (*at && *at++ != '\n') {} }
  there = at && *at;
  if (how && (how > 0) != there) {
    sb_init(&b);
    if (how > 0) { sb_str(&b, line); if (t && n < 4000) sb_str(&b, t); }     /* the newest first; a list that long begins again */
    else { *at = 0; sb_str(&b, t); sb_str(&b, at + k); }
    if (!b.failed) pl_write_all(path, b.p ? b.p : "", b.len);
    sb_free(&b);
  }
  pl_free(t);
  return there;
}

static u32 code_of(u32 id)                            /* of the version that a repository offers for an installed app */
{
  u32 i, code = 0;
  pl_lock();
  for (i = 0; i < g_st.napps; i++) if (g_st.apps[i].id == id && g_st.apps[i].version_code > code) code = g_st.apps[i].version_code;
  pl_unlock();
  return code;
}

int background_working(void) { return g_bg.working; }
int background_runs(void) { return g_bg.running; }

const char *background_before(u32 id, const char *name)
{
  char text[160];
  if (unwanted()) return "Updates in the background were switched off.";
  st_fmt(text, sizeof text, "Updating %s", name);
  tried(id, code_of(id), 1);
  if (mark("app", text)) return "The safety mark could not be written. Nothing was changed.";
  g_bg.working = 1;
  return 0;
}

void background_after(u32 id, const char *why)
{
  g_bg.working = 0;
  if (why && (st_eq(why, JOB_CANCELLED) || st_starts(why, "Cannot reach") || st_find(why, "connection"))) tried(id, code_of(id), -1);     /* that says nothing about the app */
  unmark();
}

/* the same repository, whichever of its branches the user looks at now */
static int same_repo(const char *a, const char *b)
{
  char x[200], y[200];
  return st_ieq(a, b) || (github_name(a, x, sizeof x) && github_name(b, y, sizeof y) && st_ieq(x, y));
}

/* "repo:id,repo:id" of what has an update from the repository it came from, and is for this IHU whatever the user allows; how many */
static u32 collect(char *list, u32 cap, char *ids, u32 idcap)
{
  u32 i, n = 0, codes[32];
  struct { u32 repo, id; } a[32];
  list[0] = ids[0] = 0;
  pl_lock();
  for (i = 0; i < g_st.napps && n < 32; i++) {
    st_app *p = &g_st.apps[i];
    st_inst *s = store_installed(p->id);
    if (!s || p->id == ST_STORE_ID || p->version_code <= s->version_code || !ihu_made_for(p) || g_st.repos[p->repo].off) continue;
    if (!same_repo(s->repo, g_st.repos[p->repo].url) || store_conflict(p, g_st.repos[p->repo].url)) continue;
    a[n].repo = p->repo; a[n].id = p->id; codes[n++] = p->version_code;
  }
  pl_unlock();
  {
    u32 k = 0;
    char one[40];
    for (i = 0; i < n; i++) {
      if (tried(a[i].id, codes[i], 0)) { pl_log("background: 0x%08X %u was tried before, it is left to the user", a[i].id, codes[i]); continue; }
      st_fmt(one, sizeof one, "%s%u:%u", k ? "," : "", a[i].repo, a[i].id); st_cat(list, cap, one);
      st_fmt(one, sizeof one, "%u ", a[i].id); st_cat(ids, idcap, one);
      k++;
    }
    return k;
  }
}

static void update_self(void)
{
  char text[160], version[24];
  u32 code = 0;
  pl_lock();
  if (g_st.update.id && g_st.update.version_code > ST_VERSION_CODE && ihu_made_for(&g_st.update)) code = g_st.update.version_code;
  st_copy(version, sizeof version, g_st.update.version);
  pl_unlock();
  if (!code || tried(ST_STORE_ID, code, 0)) return;
  while (pl_uptime() < REPLACE_MS) { if (g_bg.stop || g_st.quit) return; pl_sleep(1000); }
  wait_job();
  if (wait_closed("its own update") || unwanted()) return;
  tried(ST_STORE_ID, code, 1);
  st_fmt(text, sizeof text, "Updating Homebrew to %s", version);
  if (mark("homebrew", text)) return;
  g_bg.working = 1;
  if (!store_start_selfupdate(0)) {
    int bad;
    char err[200];
    wait_job();
    pl_lock(); bad = g_st.job.error[0] != 0; st_copy(err, sizeof err, g_st.job.error); pl_unlock();
    if (!bad) return;                                 /* this service ends now, and the new one finds the mark */
    if (st_starts(err, "Cannot reach") || st_find(err, "connection")) tried(ST_STORE_ID, code, -1);
    pl_log("background: Homebrew was not updated: %s", err);
  } else tried(ST_STORE_ID, code, -1);
  g_bg.working = 0;
  unmark();
}

static void update_all(void)
{
  char list[1100], ids[500], path[300], said[300];
  u32 n;
  if (get_online("Looking for updates", 0)) return;
  n = collect(list, sizeof list, ids, sizeof ids);
  pl_log("background: %u app(s) to update", n);
  if (n && !unwanted()) {
    file(path, sizeof path, "-last");                 /* these may be what the next start fails on */
    pl_write_all(path, ids, st_len(ids));
    wait_job();
    if (!queue_add(list, 1)) {
      wait_job();
      st_fmt(said, sizeof said, "%u app%s had an update at the last start", n, n == 1 ? "" : "s");
      SAY(last, said);
      if (!begin("Watching the unit after the updates", 0)) { rest(SETTLE_MS); unmark(); }
    }
  }
  if (!g_bg.stop && !begin("Looking for new repositories", 0)) {
    u32 i;
    if (notify_search()) for (i = 0; i < 900 && discover_looks() && !g_bg.stop && !g_st.quit; i++) pl_sleep(200);
    unmark();
  }
  if (!g_bg.stop) update_self();
}

static void round_thread(void *arg)
{
  int state;
  (void)arg;
  pl_lock(); state = g_bg.state; pl_unlock();
  permit_alone(1);
  if (state == FIRST) test_first();
  else if (state == SECOND) test_second();
  else if (state == ON && recorded()) update_all();
  permit_alone(0);
  if (!g_st.quit) notify_look();
  if (g_bg.stop && g_bg.marked) unmark();
  pl_lock(); g_bg.running = 0; pl_unlock();
}

static int start_round(void)
{
  int rc = -1;
  pl_lock();
  if (!g_bg.running) {
    g_bg.running = 1; g_bg.stop = 0; g_bg.due = 0;
    rc = pl_thread(round_thread, 0);
    if (rc) g_bg.running = 0;
  }
  pl_unlock();
  return rc;
}

/* ---- from outside ------------------------------------------------------------------------------------ */

static u32 minutes(void)                              /* by the clock */
{
  u32 d, s;
  pl_now(&d, &s);
#ifndef ST_IHU
  if (pl_exists("\\slept")) s += 3600;                /* test: the unit slept for an hour */
#endif
  return d * 1440u + s / 60u;
}

void background_load(void)
{
  char path[300], *t;
  u32 n = 0;
  int with_unit = pl_uptime() < BOOT_MS;
  file(path, sizeof path, "-off");
  t = pl_read_all(path, &n, sizeof g_bg.off - 1);
  if (t) SAY(off, t);
  pl_free(t);
  g_bg.wall = minutes(); g_bg.ticks = pl_ticks();
  if (g_bg.state && background_stick()) return;
  if (g_bg.state == FIRST) switch_off("The test run was interrupted. Nothing was changed.");
  else if (g_bg.state && !g_bg.armed) {               /* another version than the one that was tested */
    pl_log("background: this version of Homebrew does the second part of the test first");
    record("", 0);
    if (save_state(SECOND)) switch_off("The state of the updates in the background could not be saved.");
  } else if (g_bg.state == ON && !recorded()) switch_off("The record of the test run is not complete. Run the test again.");
  else if (g_bg.state == SECOND && !g_st.unit_started && pl_uptime() < g_bg.up)
    SAY(note, "The unit was restarted, but did not start Homebrew's service by itself.");
  if (g_bg.state == ON && (with_unit || g_st.unit_started)) g_bg.due = 1;       /* the unit starts its services anew at times, long after itself */
  if (g_bg.state == SECOND && with_unit && g_st.unit_started) g_bg.due = 1;
  if (g_bg.state) pl_log("background: %s%s", STATES[g_bg.state], g_bg.due ? ", to be run at this start" : "");
}

/* about once a second */
void background_tick(void)
{
  static u32 last, seen, looks;
  sticks_t s;
  u32 now = pl_ticks(), i, k, sum = 0, wall;
  if (!g_bg.settled && now - g_bg.since >= SETTLE_MS) {
    g_bg.settled = 1;
    if (g_bg.marked && !g_bg.running) unmark();       /* the start went well */
    if (g_bg.state == ON && g_st.unit_started && pl_uptime() < BOOT_MS + SETTLE_MS) drop("-last");
    if (g_bg.state >= SECOND && !g_bg.armed) { g_bg.armed = 1; boot_sync(); }
  }
  if (now - last < (g_st.quick ? 500u : 5000u)) return;
  last = now;
  sticks_find(&s);                                    /* a stick is read a few times after it was plugged in, not for ever */
  for (i = 0; i < s.n; i++) for (k = 0; s.names[i][k]; k++) sum = sum * 31u + (u8)s.names[i][k];
  if (sum != seen) { seen = sum; looks = 0; }
  if (!s.n) { if (g_bg.stick[0]) SAY(stick, ""); }
  else if (looks < 6) { looks++; background_stick(); }
  wall = minutes();
  if (wall > g_bg.wall && wall - g_bg.wall > (now - g_bg.ticks) / 60000u + 10u) {
    pl_log("background: the unit slept for about %u minutes", wall - g_bg.wall);
    if (g_bg.state == ON && !g_bg.running) { g_bg.due = 1; g_bg.settled = 0; g_bg.since = now; if (mark("start", "Waking up with the car")) g_bg.due = 0; }
  }
  g_bg.wall = wall; g_bg.ticks = now;
  if (g_bg.due && g_bg.settled && !job_waits() && !g_bg.stick[0]) start_round();
}

const char *background_set(int on)
{
  const char *stick;
  int running;
  if (!on) {
    pl_lock(); running = g_bg.running; pl_unlock();
    if (g_bg.state) { switch_off(0); if (g_bg.working) queue_stop(); }
    if (!running && g_bg.marked) unmark();
    return 0;
  }
  if (g_bg.state) return 0;
  if ((stick = background_stick()) != 0) return "Homebrew's recovery stick is plugged in. Take it out first.";
  if (!allow_active()) return "Allow internet access first, on the Repositories tab.";
  for (running = 0; g_bg.running && running < 30; running++) pl_sleep(100);
  if (g_bg.running) return "The last run is just ending. Try again in a moment.";
  if (job_waits() && !st_eq(g_st.job.kind, "refresh")) return "Wait for the current job to finish.";
  background_seen();
  SAY(note, "");
  g_bg.up = 0;
  if (save_state(FIRST)) return "The choice could not be saved.";
  if (start_round()) { switch_off(0); return "The test run could not be started."; }
  pl_log("background: the user wants it: the test run begins");
  return 0;
}

void background_seen(void) { drop("-off"); SAY(off, ""); }

void background_handover(void) { if (g_bg.marked) mark("homebrew", "Updating Homebrew"); }

void background_restart(void) { g_bg.stop = 1; if (g_bg.marked) unmark(); }

void background_end(void)
{
  if (g_bg.marked && !g_bg.working) {                 /* asked to end for another version, or altogether */
    if (!g_st.relaunch) unmark();
  }
}

void background_json(st_buf *b)
{
  sb_fmt(b, ",\"background\":{\"state\":\"%s\",\"running\":%s,\"step\":", STATES[g_bg.state], g_bg.running ? "true" : "false");
  sb_json(b, g_bg.step);
  sb_str(b, ",\"note\":"); sb_json(b, g_bg.note);
  sb_str(b, ",\"off\":"); sb_json(b, g_bg.off);
  sb_str(b, ",\"last\":"); sb_json(b, g_bg.last);
  sb_str(b, ",\"stick\":"); sb_json(b, g_bg.stick);
  sb_str(b, "}");
}
