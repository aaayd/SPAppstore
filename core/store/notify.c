/* notify.c - what the unit is asked to show as its own notifications: that an app is being updated, that updates are ready,
 * and that there are new apps and repositories.
 *
 * On as shipped. <data>\notify-off holds the sum of the N_* that the user switched off; N_ALL is the switch for all of them.
 * The view hands them to the unit (net/notice.h says why), so they wait here until it is there. Each is about one thing (a
 * tag): what is new about it takes the place of what was there.
 *
 * Nothing is told twice. <data>\notify-seen has a checksum for each thing that is known: an update that was announced, an app, a
 * repository. The apps of a repository that is read for the first time are no news, nor is anything at the very first look.
 * Discover searches once a day by itself, for as long as new repositories are to be told about. */
#include "util/util.h"
#include "util/zip.h"
#include "platform/platform.h"
#include "net/net.h"
#include "net/notice.h"
#include "net/permit.h"
#include "store/store.h"
#include "store/internal.h"

enum { N_UPDATING = 1, N_READY = 2, N_APPS = 4, N_REPOS = 8, N_ALL = 16 };
static const struct { const char *name; u32 bit; } KINDS[] = { { "all", N_ALL }, { "updating", N_UPDATING }, { "ready", N_READY }, { "apps", N_APPS }, { "repos", N_REPOS } };
#define NKINDS 5u

enum { T_READY, T_APPS, T_REPOS, T_SELF, T_ON, T_APP };      /* the tags; from T_APP on: one for each app that is updated */
#define APP_TAGS (NOTICE_TAGS - T_APP)
#define LEAST_MS (g_st.quick ? 0u : 6000u)            /* a small app is updated faster than anybody can read */
#define STALE_MS 600000u                              /* no view for so long: it is no news any more */
#define ANSWER_MS 5000u
#define DURATION 2u                                   /* as shipped */
#define PICTURE_MAX 176u                              /* the largest icon of an app on the unit; the unit's own size for these is 84 */

typedef struct { u32 order, posted, shown_at; int put, take, shown; char title[96], text[240], picture[160]; } note;
static note g_notes[NOTICE_TAGS];                     /* these under the lock */
static u32 g_order, g_off, g_duration;
static int g_running;
#ifdef ST_IHU
static notice_block *g_block;
#endif

#define SEEN_MAX 3000u
static u32 g_seen[SEEN_MAX], g_nseen, g_day;          /* these too */
static int g_changed;
#define SLOTS 8192u                                   /* a power of two, and well over SEEN_MAX: most are found at the first look */
static u16 g_slot[SLOTS];                             /* where each is in g_seen, plus one; 0: free */

/* ---- the safety ---------------------------------------------------------------------------------
 * As in background.c: a mark goes to the disk before the unit is given one, and away a moment after. A service that finds it
 * switches all of them off, as the unit went down with one. So they are when the view ends twice while it hands one over. And
 * with the recovery stick plugged in nothing is told and nothing searched for; it leaves them switched off. */
#define MARK_MS (g_st.quick ? 100u : 2000u)
static volatile int g_marked, g_held;                 /* held: this service is about to be replaced, so the unit is given none */
#ifdef ST_IHU
static int g_strikes;
#endif
static char g_why[160];                               /* why they are off, if it was not the user; under the lock */

static int rescued(void) { return background_stick() != 0; }

static int mark(int on)
{
  char path[300];
  data_path(path, sizeof path, "notify-step");
  if (!on) { pl_delete(path); g_marked = 0; return 0; }
  if (pl_write_all(path, "1", 1)) return -1;
  g_marked = 1;
  return 0;
}

/* from here on none is handed over, until notify_go_on; what was under way is waited for */
void notify_settle(void) { u32 i; pl_lock(); g_held = 1; pl_unlock(); for (i = 0; g_marked && i < 200; i++) pl_sleep(50); }
void notify_go_on(void) { g_held = 0; }

/* ---- handing over --------------------------------------------------------------------------- */

/* is there a view that could take one */
static int viewed(void)
{
#ifdef ST_IHU
  u32 beat;
  if (!g_block) g_block = pl_shared(NOTICE_MAP, sizeof *g_block);
  beat = g_block ? PERMIT_LOAD(g_block->beat) : 0;
  return beat && pl_ticks() - beat <= ANSWER_MS;
#else
  return 1;
#endif
}

/* 1: the unit has it, or never will; 0: the view is gone */
static int deliver(u32 tag, int show, const note *n)
{
#ifdef ST_IHU
  u32 seq, t, beat;
  g_block->tag = tag;
  g_block->show = show ? 1u : 0u;
  g_block->duration = g_duration;
  st_copy(g_block->title, sizeof g_block->title, n->title);
  st_copy(g_block->text, sizeof g_block->text, n->text);
  st_copy(g_block->picture, sizeof g_block->picture, n->picture);
  seq = g_block->want + 1;
  PERMIT_STORE(g_block->want, seq);
  for (t = pl_ticks(); PERMIT_LOAD(g_block->done) != seq; pl_sleep(50)) {
    if (pl_ticks() - t <= ANSWER_MS) continue;
    beat = PERMIT_LOAD(g_block->beat);                /* 0: it was closed as it should be */
    if (beat && pl_ticks() - beat > ANSWER_MS && ++g_strikes == 2) notify_off("Homebrew's screen crashed while one was shown.");
    return 0;
  }
  if (show) pl_log("notification %u: %s | %s | %s%s", tag, n->title, n->text, n->picture, g_block->taken ? "" : " (this unit did not take it)");
#else
  char line[600];
  int i, ok = 0;
  st_fmt(line, sizeof line, "%u|%s|%s|%s\n", tag, show ? n->title : "", show ? n->text : "", show ? n->picture : "");
  for (i = 0; i < 200 && !ok; i++) {                  /* the test may be reading it, and Windows does not replace a file that is open */
    u32 size = 0;
    char *was = pl_read_all("\\notified.txt", &size, 1u << 20);
    st_buf b;
    if (i) pl_sleep(10);
    if (!was && pl_exists("\\notified.txt")) continue;
    sb_init(&b);
    if (was) sb_str(&b, was);
    sb_str(&b, line);
    ok = !b.failed && pl_write_all("\\notified.txt", b.p, b.len) == 0;
    sb_free(&b); pl_free(was);
  }
  pl_log("notification %u%s: %s", tag, ok ? "" : " COULD NOT BE WRITTEN DOWN", line);
#endif
  return 1;
}

static void notes_thread(void *arg)
{
  static note n;                                      /* one such thread at a time */
  u32 i, best, order, now;
  int show, wait, ok;
  (void)arg;
  for (;;) {
    pl_lock();
    now = pl_ticks();
    best = NOTICE_TAGS; wait = 0;
    for (i = 0; i < NOTICE_TAGS; i++) {
      note *x = &g_notes[i];
      if (x->put && now - x->posted > STALE_MS) x->put = x->take = 0;
      if (x->put) { if (best == NOTICE_TAGS || !g_notes[best].put || x->order < g_notes[best].order) best = i; }
      else if (x->take && !x->shown) x->take = 0;
      else if (x->take && now - x->shown_at < LEAST_MS) wait = 1;
      else if (x->take && best == NOTICE_TAGS) best = i;
    }
    if (g_st.quit || (best == NOTICE_TAGS && !wait)) { g_running = 0; pl_unlock(); return; }
    if (best < NOTICE_TAGS) n = g_notes[best];
    pl_unlock();
    if (best == NOTICE_TAGS) { pl_sleep(200); continue; }
    show = n.put; order = n.order;
    ok = viewed();
    if (ok && rescued()) {                            /* nothing at all is asked of the unit then, and what waited is dropped */
      pl_lock();
      for (i = 0; i < NOTICE_TAGS; i++) g_notes[i].put = g_notes[i].take = g_notes[i].shown = 0;
      g_running = 0;
      pl_unlock();
      return;
    }
    if (ok) {
      int held;
      pl_lock(); held = g_held; if (!held && show) g_marked = 1; pl_unlock();
      if (held) { pl_sleep(200); continue; }
    }
    if (ok && show && mark(1)) { g_marked = 0; pl_log("notifications: the safety mark could not be written, nothing is shown"); pl_lock(); g_notes[best].put = 0; pl_unlock(); continue; }
    if (ok) {
      ok = deliver(best, show, &n);
      if (show) { if (ok) pl_sleep(MARK_MS); mark(0); }
    }
    if (!ok) {                   /* taking away what a view has shown that is gone: the unit may keep it */
      if (!show && pl_ticks() - n.shown_at > STALE_MS) { pl_lock(); g_notes[best].take = g_notes[best].shown = 0; pl_unlock(); }
      pl_sleep(500);
      continue;
    }
    pl_lock();
    if (g_notes[best].order == order) { if (show) g_notes[best].put = 0; else g_notes[best].take = 0; }
    g_notes[best].shown = show; g_notes[best].shown_at = pl_ticks();
    pl_unlock();
    pl_sleep(300);
  }
}

static void start(void)                               /* with the lock held */
{
  if (g_running) return;
  g_running = 1;
  if (pl_thread(notes_thread, 0)) g_running = 0;
}

static int wanted(u32 kind) { return !(g_off & (N_ALL | kind)); }

static void post(u32 kind, u32 tag, const char *title, const char *text, const char *picture)
{
  note *n = &g_notes[tag];
  char own[300];
  st_fmt(own, sizeof own, "%s\\icon.png", g_st.app_dir);
  pl_lock();
  if (wanted(kind)) {
    st_copy(n->title, sizeof n->title, title); utf8_trim(n->title);
    st_copy(n->text, sizeof n->text, text); utf8_trim(n->text);
    st_copy(n->picture, sizeof n->picture, picture ? picture : own);
    n->order = ++g_order; n->posted = pl_ticks();
    n->put = 1; n->take = 0;
    start();
  }
  pl_unlock();
}

/* once it has been there for a moment. now: at once, and not at all if it was not shown yet */
static void away(u32 tag, int now)
{
  note *n = &g_notes[tag];
  int is;
  pl_lock();
  is = n->put || n->shown;                            /* put: it may be on its way to the unit already. If not, the thread drops this */
  if (now) { n->put = 0; n->shown_at = pl_ticks() - LEAST_MS; }
  if (is) { n->take = 1; if (now) n->order = ++g_order; start(); }
  pl_unlock();
}

/* ---- what is known -------------------------------------------------------------------------------- */

static u32 key(const char *kind, const char *text, u32 a, u32 b)
{
  char t[340];
  u32 i;
  st_fmt(t, sizeof t, "%s:%s:%x:%x", kind, text, a, b);
  for (i = 0; t[i]; i++) t[i] = st_lower(t[i]);
  return st_crc32(0, (const u8 *)t, i);
}

/* with the lock held: these two */
static u32 slot(u32 k)                                /* its own, or the free one where it belongs */
{
  u32 at = k & (SLOTS - 1u);
  while (g_slot[at] && g_seen[g_slot[at] - 1] != k) at = (at + 1u) & (SLOTS - 1u);
  return at;
}

static void slots_anew(void)
{
  u32 i;
  memset(g_slot, 0, sizeof g_slot);
  for (i = 0; i < g_nseen; i++) g_slot[slot(g_seen[i])] = (u16)(i + 1u);
}

static int note_seen(u32 k)                           /* 1: it was not known */
{
  u32 i, at = slot(k);
  if (g_slot[at]) return 0;
  if (g_nseen == SEEN_MAX) {                          /* the oldest third is forgotten */
    g_nseen -= SEEN_MAX / 3u;
    for (i = 0; i < g_nseen; i++) g_seen[i] = g_seen[i + SEEN_MAX / 3u];
    slots_anew();
    at = slot(k);
  }
  g_seen[g_nseen++] = k;
  g_slot[at] = (u16)g_nseen;
  g_changed = 1;
  return 1;
}

static void save_seen(void)                           /* with the lock held */
{
  st_buf b;
  char path[300];
  if (!g_changed) return;
  sb_init(&b);
  sb_add(&b, &g_day, 4);
  sb_add(&b, g_seen, g_nseen * 4u);
  data_path(path, sizeof path, "notify-seen");
  if (b.failed || pl_write_all(path, b.p, b.len)) pl_log("could not save notify-seen");
  else g_changed = 0;
  sb_free(&b);
}

static void repo_name(const char *url, char *out, u32 cap) { if (!github_name(url, out, cap)) st_copy(out, cap, url); }

/* "A, B and 3 more" */
typedef struct { u32 n; char text[240]; } names;
static void name_add(names *l, const char *name)
{
  l->n++;
  if (l->n <= 3) { if (l->n > 1) st_cat(l->text, sizeof l->text, ", "); st_cat(l->text, sizeof l->text, name); }
}
static const char *names_text(names *l)
{
  char more[40];
  if (l->n > 3) { st_fmt(more, sizeof more, " and %u more", l->n - 3); st_cat(l->text, sizeof l->text, more); }
  return l->text;
}

static const char *plural(u32 n) { return n == 1 ? "" : "s"; }

/* ---- what is told ---------------------------------------------------------------------------------- */

void notify_look(void)
{
  names *up = pl_alloc(sizeof *up), *fresh = pl_alloc(sizeof *fresh);
  u8 *first = pl_alloc(ST_MAX_REPOS + ST_MAX_APPS), *is = first + ST_MAX_REPOS;
  char name[300], title[64];
  u32 i, k;
  int news = 0;
  if (!up || !fresh || !first) { pl_free(up); pl_free(fresh); pl_free(first); return; }
  pl_lock();
  for (i = 0; i < g_st.nrepos; i++) {
    if (g_st.repos[i].off || !g_st.repos[i].loaded) continue;
    repo_name(g_st.repos[i].url, name, sizeof name);
    first[i] = (u8)(1 + note_seen(key("repo", name, 0, 0)));      /* 1: read before, 2: now for the first time */
  }
  for (i = 0; i < g_st.napps; i++) {
    st_app *a = &g_st.apps[i];
    if (a->id == ST_STORE_ID || !first[a->repo]) continue;
    repo_name(g_st.repos[a->repo].url, name, sizeof name);
    if (note_seen(key("app", name, a->id, 0))) is[i] = first[a->repo];      /* 1: new in a repository that was read before; 2: in a new one */
  }
  for (i = 0; i < g_st.napps; i++) {                  /* an app that several repositories list is new once, and not if one of them had it */
    st_app *a = &g_st.apps[i];
    if (is[i] != 1 || store_installed(a->id) || !ihu_ok(a)) continue;
    for (k = 0; k < g_st.napps; k++) if (k != i && g_st.apps[k].id == a->id && st_ieq(g_st.apps[k].name, a->name) && (is[k] != 1 || k < i)) break;
    if (k == g_st.napps) name_add(fresh, a->name);
  }
  for (i = 0; i < g_st.ninst; i++) {
    int own;
    st_inst *s = &g_st.inst[i];
    st_app *a = s->id == ST_STORE_ID ? 0 : store_offer(s, &own);
    if (!a || !first[a->repo] || a->version_code <= s->version_code || !ihu_ok(a)) continue;
    name_add(up, a->name);
    if (wanted(N_READY)) news |= note_seen(key("update", "", a->id, a->version_code));      /* with it off they are news when it is on again */
  }
  if (g_st.update.id) {
    name_add(up, "Homebrew");
    if (wanted(N_READY)) news |= note_seen(key("update", "", ST_STORE_ID, g_st.update.version_code));
  }
  save_seen();
  pl_unlock();
  if (!up->n) away(T_READY, 1);
  else if (news) {
    st_fmt(title, sizeof title, "%u app%s ready to update", up->n, plural(up->n));
    post(N_READY, T_READY, title, names_text(up), 0);
  }
  if (fresh->n) {
    st_fmt(title, sizeof title, "%u new app%s found", fresh->n, plural(fresh->n));
    post(N_APPS, T_APPS, title, names_text(fresh), 0);
  }
  pl_free(up); pl_free(fresh); pl_free(first);
}

void notify_found(void)
{
  names *l = pl_alloc(sizeof *l);
  char full[140], title[64];
  repo_names here;
  u32 i, day, s;
  int before;
  if (!l) return;
  pl_now(&day, &s);
  pl_lock();
  repo_names_of(&here);
  before = !note_seen(key("discover", "", 0, 0));     /* has it ever found anything */
  for (i = 0; discover_name(i, full, sizeof full); i++) {
    if (note_seen(key("found", full, 0, 0)) && before && !repo_named(&here, full)) name_add(l, full);
  }
  if (day != g_day) { g_day = day; g_changed = 1; }
  save_seen();
  pl_unlock();
  if (l->n) {
    st_fmt(title, sizeof title, "%u new repositor%s found", l->n, l->n == 1 ? "y" : "ies");
    post(N_REPOS, T_REPOS, title, names_text(l), 0);
  }
  pl_free(l);
}

int notify_search(void)
{
  u32 day, s;
  int go;
  if (rescued()) return 0;
  pl_now(&day, &s);
  pl_lock(); go = wanted(N_REPOS) && day != g_day; pl_unlock();
  if (go) discover_look(0);
  return go;
}

/* is this what the file has already? The unit may be reading it */
static int same_file(const char *path, const u8 *p, u32 n)
{
  u32 had = 0;
  u8 *was = pl_read_all(path, &had, 1u << 20);
  u32 i = 0;
  int same;
  if (was && had == n) while (i < n && was[i] == p[i]) i++;
  same = was && had == n && i == n;
  pl_free(was);
  return same;
}

/* a copy of the app's icon: the one in its folder is replaced while the notification is there. 0: the Store's own */
static const char *picture_of(u32 repo, u32 id, int installed, char *out, u32 cap)
{
  char dir[300];
  u32 n = 0, k;
  u8 *p = 0;
  int ok = 0;
  data_path(dir, sizeof dir, "notify");
  if (pl_mkdirs(dir)) return 0;
  st_fmt(out, cap, "%s\\0x%08X.png", dir, id);
  for (k = installed ? 0 : 1; k < 2 && !ok; k++) {                    /* the installed one is made for this unit */
    p = icon_bytes(k ? repo : ST_REPO_SELF, id, &n);
    ok = p && icon_png(p, n) && n > 24 && !p[16] && !p[17] && !p[20] && !p[21] && ((u32)p[18] << 8 | p[19]) <= PICTURE_MAX && ((u32)p[22] << 8 | p[23]) <= PICTURE_MAX &&
         (same_file(out, p, n) || !pl_write_all(out, p, n));
    pl_free(p);
  }
  return ok ? out : 0;
}

/* with the lock held: the tag of an app, always the same one, so that what is said of it takes the place of what was. With more
 * apps than tags the one that was told about the longest time ago gives its up */
static u32 tag_of(u32 id)
{
  static struct { u32 id, used; } tags[APP_TAGS];
  static u32 count;
  u32 i, at = 0;
  for (i = 0; i < APP_TAGS && tags[i].id != id; i++) if (tags[i].used < tags[at].used) at = i;
  if (i < APP_TAGS) at = i;
  tags[at].id = id; tags[at].used = ++count;
  return T_APP + at;
}

void notify_loading(const st_app *app, int same)
{
  char text[64], path[320];
  u32 tag;
  int go;
  pl_lock(); go = wanted(N_UPDATING); tag = tag_of(app->id); pl_unlock();
  if (!go) return;
  away(T_READY, 1);
  st_fmt(text, sizeof text, "Downloading version %s", app->version);
  post(N_UPDATING, tag, app->name, text, picture_of(app->repo, app->id, same, path, sizeof path));
}

void notify_loaded(const st_app *app, int same, int update, int ok)
{
  char text[64], path[320];
  u32 tag;
  int go;
  pl_lock(); go = wanted(N_UPDATING); tag = tag_of(app->id); pl_unlock();
  if (!go || ok < 0) { away(tag, 1); return; }        /* it was switched off meanwhile; or the user has called it off, and knows */
  if (ok) st_fmt(text, sizeof text, update ? "Updated to %s" : "Installed version %s", app->version);
  else st_fmt(text, sizeof text, "Could not be %s. Open Homebrew to try again.", update ? "updated" : "installed");
  post(N_UPDATING, tag, app->name, text, picture_of(app->repo, app->id, same || ok, path, sizeof path));
}

void notify_updated_self(void) { post(N_UPDATING, T_SELF, "Homebrew", "Updated to " ST_VERSION, 0); }

void notify_self(const char *version)
{
  char text[64];
  if (!version) { away(T_SELF, 1); return; }
  away(T_READY, 1);
  st_fmt(text, sizeof text, "Downloading version %s", version);
  post(N_UPDATING, T_SELF, "Homebrew", text, 0);
}

/* ---- the switches ------------------------------------------------------------------------------------ */

void notify_load(void)
{
  char path[300], *t;
  u32 n = 0, *p;
  memset(g_notes, 0, sizeof g_notes);
  g_off = g_nseen = g_day = 0;
  data_path(path, sizeof path, "notify-off");
  t = pl_read_all(path, &n, 250);
  for (n = 0; t && t[n] >= '0' && t[n] <= '9'; n++) g_off = g_off * 10u + (u32)(t[n] - '0');
  if (t && t[n] == '\n') st_copy(g_why, sizeof g_why, t + n + 1);
  pl_free(t);
  data_path(path, sizeof path, "notify-duration");
  t = pl_read_all(path, &n, 16);
  g_duration = t && n == 1 && t[0] >= '0' && t[0] <= '0' + (int)NOTICE_LONGEST ? (u32)(t[0] - '0') : DURATION;
  pl_free(t);
  data_path(path, sizeof path, "notify-seen");
  p = pl_read_all(path, &n, 4u + 4u * SEEN_MAX);
  if (p && n >= 4) { g_day = p[0]; g_nseen = n / 4u - 1u; memcpy(g_seen, p + 1, g_nseen * 4u); slots_anew(); }
  pl_free(p);
  data_path(path, sizeof path, "notify-step");
  if (pl_exists(path)) { notify_off("The unit went down, or was switched off, while one was shown."); mark(0); }
}

void notify_off(const char *why)
{
  char path[300], t[200];
  if (g_off & N_ALL) return;
  notify_set("all", 0);
  pl_lock(); g_off |= N_ALL; st_copy(g_why, sizeof g_why, why); pl_unlock();
  data_path(path, sizeof path, "notify-off");
  st_fmt(t, sizeof t, "%u\n%s", g_off, why);
  pl_write_all(path, t, st_len(t));
  pl_log("notifications: SWITCHED OFF: %s", why);
}

const char *notify_set(const char *what, int on)
{
  const char *why;
  char num[12];
  u32 i, off;
  for (i = 0; i < NKINDS && !st_eq(what, KINDS[i].name); i++) {}
  if (i == NKINDS) return "There is no such notification.";
  if (on && rescued()) return "Homebrew's recovery stick is plugged in. Take it out first.";
  pl_lock();
  off = on ? g_off & ~KINDS[i].bit : g_off | KINDS[i].bit;
  pl_unlock();
  st_fmt(num, sizeof num, "%u", off);
  if ((why = keep_choice("notify-off", off ? num : 0)) != 0) return why;
  pl_lock();
  g_off = off;
  g_why[0] = 0;
  pl_unlock();
  for (i = 0; off & N_ALL && i < NOTICE_TAGS; i++) away(i, 1);      /* what is still there goes too */
  pl_log("notifications: %s %s", what, on ? "on" : "off");
  if (on && st_eq(what, "all")) post(0, T_ON, "Notifications are on", "Homebrew tells you here about updates, new apps and new repositories.", 0);
  return 0;
}

const char *notify_duration(u32 step)
{
  static const char *const NAME[] = { "Short", "Medium", "Long", "Extra long" };
  const char *why;
  char text[64], num[12];
  if (step > NOTICE_LONGEST) return "There is no such duration.";
  if (rescued()) return "Homebrew's recovery stick is plugged in. Take it out first.";
  st_fmt(num, sizeof num, "%u", step);
  if ((why = keep_choice("notify-duration", num)) != 0) return why;
  pl_lock(); g_duration = step; pl_unlock();
  pl_log("notifications: duration %u", step);
  st_fmt(text, sizeof text, "%s: this is how long they stay.", NAME[step]);
  post(0, T_ON, "Notification duration", text, 0);    /* to try it */
  return 0;
}

void notify_json(st_buf *b)
{
  u32 i;
  sb_str(b, ",\"notify\":{");
  for (i = 0; i < NKINDS; i++) sb_fmt(b, "%s\"%s\":%s", i ? "," : "", KINDS[i].name, g_off & KINDS[i].bit ? "false" : "true");
  sb_fmt(b, ",\"duration\":%u,\"why\":", g_duration); sb_json(b, g_why);
  sb_str(b, "}");
}
