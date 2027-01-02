/* language.c - the language of the screen. English is in the program itself. Each other one is a file, <id>.json, that is
 * downloaded when the user chooses it: Homebrew comes without them.
 *
 *   <app>\data-provider.txt   where they come from: a repository with languages/index.json, the list, and a file for each
 *   <data>\languages          those that were downloaded
 *   <data>\languages.json     the list as it was read last, so that it is there at once and without a connection
 *   <data>\lang               the user's own. Nothing touches them, and one with the same name takes the place of ours
 *   <data>\language           the one that was chosen, "en" for English; not there: the unit's, which the screen finds out
 *   <data>\language-wanted    one that was chosen and is not here yet: the connection went, or the car was switched off, before
 *                             it was downloaded. It is tried again by itself, also after a new start, until it is here - or until
 *                             something else is chosen, or the download is called off
 *   <app>\qml\lang            up to 1.7 they all came with Homebrew, and an update leaves them behind. The one in use is
 *                             taken over. languages-old names the one to check before removing the folder on a later start.
 *
 * The list names each file with its SHA-256, and a file that is not the one listed is not kept. When the list is read and
 * a file that is here has changed there, the new one is downloaded too.
 * The service only finds them, fetches them and hands them out. The screen translates (qml/Words.js). */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define MOST 96u
#define WAS_HANS "zh-CN"                               /* what zh-Hans was called in 1.7 */
#define FILE_MAX (256u * 1024u)
#define LIST_MAX (64u * 1024u)
#define RETRY_FIRST 3000u                              /* ms: how soon a chosen language that did not come is tried again, */
#define RETRY_MOST 300000u                             /* and how seldom in the end: each time it waits twice as long */
#define LIST_AGE 600000u                               /* ms: a list that was read is not read again sooner, unless asked for */

enum { NOT_HERE, LOADED, OWN, OLD };                   /* where its file is */
typedef struct {
  char id[12], code[12], name[40], english[40];
  char file[40], sha[65];                              /* as the list has it */
  char has[65];                                        /* the SHA-256 of the file that was downloaded */
  u32 size;
  u8 here, offered;
} lang;
static lang g_lang[MOST];
static u32 g_n;
static char g_id[12];
static int g_old;                                     /* waiting to learn which of the old files the screen needs */
static int g_old_incomplete;                          /* a missing entry may have changed the screen's automatic choice */
static char g_base[300];                               /* the provider's address, up to its last slash; "": there is none */
static struct { int running, look, choose, first; char id[12]; } g_todo;      /* what the thread is to do next */
static struct { int looking, read; u32 at; char getting[12], failed[12], error[200], list_error[200]; u32 done, total; int waiting; } g_now;      /* done of total bytes: of the one that is being got */
static volatile int g_cancel;                          /* the user does not want it any more */
static char g_want[12];                                /* chosen, and not here yet: it is downloaded as soon as that works */

static int id_ok(const char *id)
{
  u32 i;
  for (i = 0; id[i]; i++) if (!((id[i] >= 'a' && id[i] <= 'z') || (id[i] >= 'A' && id[i] <= 'Z') || id[i] == '-')) return 0;
  return i >= 2 && i < sizeof g_id;
}

static void lang_path(char *out, u32 cap, const char *id, int here)
{
  if (here == OLD) {
    st_fmt(out, cap, "%s\\qml\\lang\\%s.json", g_st.app_dir, id);
    /* A direct update from 1.7 has only the old name. Prefer the newer file when both are there. */
    if (st_eq(id, "zh-Hans") && !pl_exists(out)) st_fmt(out, cap, "%s\\qml\\lang\\" WAS_HANS ".json", g_st.app_dir);
  } else st_fmt(out, cap, "%s\\%s\\%s.json", g_st.data_dir, here == OWN ? "lang" : "languages", id);
}

static int find(const char *id)
{
  u32 i;
  for (i = 0; i < g_n; i++) if (st_eq(g_lang[i].id, id)) return (int)i;
  return -1;
}

/* is this the text of a language file; name: what the language calls itself ("title", or "name" as the files had it up to 1.7).
 * The text is changed by it */
static int sound(char *t, u32 size, char *name, u32 cap)
{
  js_arena a;
  js_node *j = js_parse(t, size, &a), *w;
  int ok = 0;
  if (!j) return 0;
  w = js_get(j, "words");
  st_copy(name, cap, js_str(j, "title", js_str(j, "name", "")));
  ok = w && w->type == JS_OBJ && name[0];
  js_free(&a);
  return ok;
}

static void look_one(void *ctx, const char *file, int isdir)
{
  char id[12], path[300], name[40], *t;
  u32 n = st_len(file), size = 0;
  int here = *(int *)ctx;
  lang *l;
  if (isdir || n < 7 || n - 5 >= sizeof id || !st_ieq(file + n - 5, ".json")) return;
  st_copy(id, n - 4, file);
  if (here == OLD && st_eq(id, WAS_HANS)) st_copy(id, sizeof id, "zh-Hans");
  if (!id_ok(id) || st_eq(id, "en") || find(id) >= 0) return;
  if (g_n == MOST) {
    if (here == OLD) g_old_incomplete = 1;
    pl_log("languages: there are more than %u", MOST);
    return;
  }
  lang_path(path, sizeof path, id, here);
  t = pl_read_all(path, &size, FILE_MAX);
  if (!t || !sound(t, size, name, sizeof name)) {
    if (here == OLD) g_old_incomplete = 1;
    pl_log(t ? "languages: %s is no language file" : "languages: %s cannot be read, or is too large", path);
  } else {
    l = &g_lang[g_n++];
    memset(l, 0, sizeof *l);
    st_copy(l->id, sizeof l->id, id);
    st_copy(l->name, sizeof l->name, name);
    l->here = (u8)here;
    if (here == LOADED) sha256_hex_file(path, l->has);
  }
  pl_free(t);
}

/* ---- the list of the provider ------------------------------------------------ */

/* user/repo, user/repo@branch, or an address of a folder */
static void read_base(void)
{
  char path[300], line[200], *t, *p;
  u32 n = 0, i;
  g_base[0] = 0;
  st_fmt(path, sizeof path, "%s\\data-provider.txt", g_st.app_dir);
  t = pl_read_all(path, &n, 4096);
  for (p = t; p && *p && !g_base[0]; ) {
    for (i = 0; p[i] && p[i] != '\n' && p[i] != '\r'; i++) if (i + 1 < sizeof line) line[i] = p[i];
    line[i < sizeof line ? i : sizeof line - 1] = 0;
    for (p += i; *p == '\n' || *p == '\r'; p++) {}
    for (i = st_len(line); i && (line[i - 1] == ' ' || line[i - 1] == '\t' || line[i - 1] == '/'); ) line[--i] = 0;
    if (!line[0] || line[0] == '#') continue;
    if (st_find(line, "://")) st_fmt(g_base, sizeof g_base, "%s/", line);
    else {
      const char *branch = "HEAD";                     /* the default branch */
      for (i = 0; line[i] && line[i] != '@'; i++) {}
      if (line[i]) { line[i] = 0; branch = line + i + 1; }
      if (safe_ref(line) && st_find(line, "/") && safe_ref(branch)) st_fmt(g_base, sizeof g_base, "https://raw.githubusercontent.com/%s/%s/", line, branch);
    }
    if (!http_url_ok(g_base)) g_base[0] = 0;
  }
  pl_free(t);
  if (!g_base[0]) pl_log("languages: no address in data-provider.txt, so none can be downloaded");
}

/* with the lock held: takes over what the list says. The text is changed by it. The number of languages, or -1: it is no list */
static int take_list(char *t, u32 size)
{
  char path[80];
  js_arena a;
  js_node *j = js_parse(t, size, &a), *n;
  u32 i, k;
  int count = 0;
  n = j ? js_get(j, "languages") : 0;
  if (!n || n->type != JS_ARR) { if (j) js_free(&a); return -1; }
  for (i = 0; i < g_n; i++) g_lang[i].offered = 0;
  for (n = n->child; n; n = n->next) {
    const char *id = js_str(n, "id", ""), *file = js_str(n, "file", ""), *sha = js_str(n, "sha256", ""), *name = js_str(n, "title", "");
    js_node *own = js_get(n, "bundled");
    lang *l;
    int at;
    if (n->type != JS_OBJ || !id_ok(id) || st_eq(id, "en") || (own && own->num) || !name[0] || st_len(sha) != 64 || st_len(file) >= sizeof l->file ||
        !page_path("", file, path, sizeof path) || st_find(file, "/")) continue;
    at = find(id);
    if (at < 0) {
      if (g_n == MOST) continue;
      at = (int)g_n++;
      memset(&g_lang[at], 0, sizeof g_lang[0]);
      st_copy(g_lang[at].id, sizeof g_lang[0].id, id);
    }
    l = &g_lang[at];
    if (l->here != OWN) st_copy(l->name, sizeof l->name, name);      /* the user's own file says what it is called */
    st_copy(l->code, sizeof l->code, js_str(n, "code", ""));
    st_copy(l->english, sizeof l->english, js_str(n, "english", ""));
    st_copy(l->file, sizeof l->file, file);
    st_copy(l->sha, sizeof l->sha, sha);
    l->size = js_num(n, "size", 0);
    l->offered = 1;
    count++;
  }
  js_free(&a);
  for (i = k = 0; i < g_n; i++) if (g_lang[i].here != NOT_HERE || g_lang[i].offered) g_lang[k++] = g_lang[i];      /* what it has no more */
  g_n = k;
  return count;
}

/* ---- what is on the unit ------------------------------------------------------- */

/* with the lock held: a file that came with 1.7 becomes one that was downloaded */
static void take_old(lang *l)
{
  char from[300], to[300];
  lang_path(from, sizeof from, l->id, OLD);
  data_path(to, sizeof to, "languages");
  pl_mkdirs(to);
  lang_path(to, sizeof to, l->id, LOADED);
  if (pl_copy(from, to)) { pl_log("languages: %s could not be taken over", from); return; }
  l->here = LOADED;
  sha256_hex_file(to, l->has);
  pl_log("languages: %s is taken over from the files of an older Homebrew", l->id);
}

/* with the lock held: the language that was chosen and still has to come, also after a new start; "": none any more */
static void want(const char *id)
{
  if (st_eq(g_want, id)) return;
  st_copy(g_want, sizeof g_want, id);
  if (keep_choice("language-wanted", id[0] ? id : 0)) pl_log("languages: that %s is still wanted could not be saved", id[0] ? id : "nothing");
}

/* With the lock held or at startup. Keep the originals if a copy or a write fails. */
static void keep_old_language(const char *id)
{
  int at;
  if (!g_old || !id_ok(id)) return;
  if (!st_eq(id, "en")) {
    at = find(id);
    if (at < 0 || g_lang[at].here == NOT_HERE) return;
    if (g_lang[at].here == OLD) take_old(&g_lang[at]);
    if (g_lang[at].here == OLD) return;
  }
  if (!keep_choice("languages-old", id)) g_old = 0;
}

void language_shown(const char *id)
{
  pl_lock();
  if (!g_id[0] && !g_st.restart_needed && !g_old_incomplete) keep_old_language(id);
  pl_unlock();
}

void language_load(void)
{
  char path[300], old[300], *t, *saved;
  const char *choice;
  u32 n = 0;
  int here, at, automatic;
  g_n = 0;
  read_base();
  data_path(path, sizeof path, "lang");
  here = OWN; pl_list(path, look_one, &here);          /* first: ours with the same name is then not taken */
  data_path(path, sizeof path, "languages");
  here = LOADED; pl_list(path, look_one, &here);
  data_path(path, sizeof path, "language");
  t = pl_read_all(path, &n, sizeof g_id - 1);
  automatic = !t && !pl_exists(path);
  /* The old file only has room for zh-CN. Use the longer name without writing into it. */
  choice = t && st_eq(t, WAS_HANS) ? "zh-Hans" : t;
  st_fmt(old, sizeof old, "%s\\qml\\lang", g_st.app_dir);
  data_path(path, sizeof path, "languages-old");
  g_old = 0;
  g_old_incomplete = 0;
  if (pl_isdir(old)) {
    /* A service start, or the "1" left by an older beta, says nothing about which file was saved. */
    saved = pl_read_all(path, &n, sizeof g_id - 1);
    if (saved && st_len(saved) == n && (automatic || (choice && st_eq(choice, saved))) && (st_eq(saved, "en") || find(saved) >= 0)) {
      pl_log("languages: the files of an older Homebrew are deleted%s", pl_rmtree(old) ? ", but not all of them" : "");
    } else {
      here = OLD;
      if (pl_list_complete(old, look_one, &here)) g_old_incomplete = 1;
      g_old = 1;
    }
    pl_free(saved);
  }
  if (pl_exists(path)) pl_delete(path);
  g_id[0] = 0;
  if (choice && (st_eq(choice, "en") || find(choice) >= 0)) {
    st_copy(g_id, sizeof g_id, choice);
    keep_old_language(g_id);
  }
  pl_free(t);
  data_path(path, sizeof path, "languages.json");
  t = pl_read_all(path, &n, LIST_MAX);
  if (t) take_list(t, n);
  pl_free(t);
  /* one that was chosen before the connection went or the car was switched off; and the chosen one whose file is gone or
   * damaged, as after a power cut while it was written: both are downloaded again (language_thread) */
  g_want[0] = 0;
  data_path(path, sizeof path, "language-wanted");
  t = pl_read_all(path, &n, sizeof g_id - 1);
  if (t && id_ok(t) && g_base[0]) st_copy(g_want, sizeof g_want, t);
  else if (t) pl_delete(path);
  pl_free(t);
  data_path(path, sizeof path, "language");
  t = pl_read_all(path, &n, sizeof g_id - 1);
  if (t && !g_want[0] && !g_id[0] && g_base[0] && id_ok(t)) {
    at = find(st_eq(t, WAS_HANS) ? "zh-Hans" : t);
    if (at >= 0 && g_lang[at].offered && g_lang[at].here == NOT_HERE) st_copy(g_want, sizeof g_want, g_lang[at].id);
  }
  pl_free(t);
  for (n = 0, at = 0; (u32)at < g_n; at++) n += g_lang[at].here != NOT_HERE;
  pl_log("language: %s, %u besides English are here%s%s", g_id[0] ? g_id : "automatic", n, g_want[0] ? "; still to be downloaded: " : "", g_want);
}

/* ---- the thread: reads the list, and downloads ------------------------------------- */

typedef struct { u8 *p; u32 n, cap; int full, shown; } mem;      /* shown: the screen sees how far it is */
static int sink(void *vctx, const u8 *p, u32 n)
{
  mem *m = vctx;
  u32 k = m->cap - m->n < n ? m->cap - m->n : n;
  memcpy(m->p + m->n, p, k);
  m->n += k;
  m->full |= k < n;
  if (m->shown) g_now.done = m->n;
  return m->full || (m->shown && g_cancel);
}

static int stop(void) { return g_st.quit || job_other() || g_cancel; }

/* a file of the provider, with a 0 behind it (pl_free), or 0. A job that wants the network goes first, and then it is asked again;
 * a refresh lets this go first (language_first) */
static u8 *fetch(const char *ref, u32 max, u32 *n, char *err, u32 cap, int shown)
{
  char url[400];
  st_sink s;
  mem m;
  int rc;
  http_resolve(g_base, ref, url, sizeof url);
  for (;;) {
    if (shown) { g_now.waiting = 1; g_now.done = 0; }
    while (job_other() && !g_st.quit && !(shown && g_cancel)) pl_sleep(200);
    if (g_st.quit || (shown && g_cancel)) return 0;
    memset(&s, 0, sizeof s);
    memset(&m, 0, sizeof m);
    m.p = pl_alloc(max + 1);
    if (!m.p) { st_copy(err, cap, "Out of memory."); return 0; }
    m.cap = max; m.shown = shown;
    s.data = sink; s.ctx = &m; s.max = 0xFFFFFFFFu;
    err[0] = 0;
    pl_lock(); g_todo.first = 1; pl_unlock();
    net_begin();
    if (shown) g_now.waiting = 0;
    http_background(stop);
    if (g_st.slow) pl_sleep(1500);
    rc = http_get(url, &s, err, cap);
    http_background(0);
    net_end();
    pl_lock(); g_todo.first = 0; pl_unlock();
    if (!rc && !m.full) { *n = m.n; return m.p; }
    pl_free(m.p);
    if (m.full) { st_copy(err, cap, "It is too large."); return 0; }
    if (!job_other() || (shown && g_cancel)) return 0;
  }
}

static void get(const char *id, int choose);

static void look(void)
{
  char err[200] = "", ids[MOST][12];
  u32 n = 0, i, changed = 0;
  int count = -1;
  u8 *p = fetch("languages/index.json", LIST_MAX, &n, err, sizeof err, 0), *copy = 0;
  if (p) {
    copy = pl_alloc(n + 1);
    if (copy) memcpy(copy, p, n);
    pl_lock();
    count = take_list((char *)p, n);
    for (i = 0; count >= 0 && i < g_n; i++)            /* those that are here, and are others there now */
      if (g_lang[i].here == LOADED && g_lang[i].offered && g_lang[i].has[0] && !st_ieq(g_lang[i].has, g_lang[i].sha)) st_copy(ids[changed++], sizeof ids[0], g_lang[i].id);
    pl_unlock();
    if (count >= 0 && copy) cache_write("languages.json", copy, n);
    else if (count < 0) st_copy(err, sizeof err, "The list of languages cannot be read.");
  }
  pl_free(p); pl_free(copy);
  pl_lock();
  g_now.looking = 0;
  g_now.read |= count >= 0;
  if (count >= 0) g_now.at = pl_ticks();
  st_copy(g_now.list_error, sizeof g_now.list_error, count >= 0 ? "" : err[0] ? err : "The list of languages cannot be read.");
  pl_unlock();
  pl_log("languages: %s%s", count >= 0 ? "the list was read" : "the list was not read: ", count >= 0 ? "" : err);
  for (i = 0; i < changed; i++) get(ids[i], 0);
}

/* choose: it is the language of the screen from then on */
static void get(const char *id, int choose)
{
  char ref[80], path[300], tmp[300], sha[65] = "", name[40], err[200] = "";
  const char *why = 0;
  lang l;
  u32 n = 0;
  int at, shown, gone = 0;
  u8 *p;
  memset(&l, 0, sizeof l);
  pl_lock();
  at = find(id);
  shown = st_eq(g_now.getting, id);                    /* not one that is brought up to date on the side */
  if (at >= 0) l = g_lang[at];
  if (shown) { g_now.done = 0; g_now.total = l.size; }
  else if (!g_now.read) st_copy(err, sizeof err, g_now.list_error);      /* nobody knows what there is */
  pl_unlock();
  if (at < 0 || (!l.offered && l.here == NOT_HERE)) { why = err[0] ? err : "There is no such language."; gone = !err[0]; }
  else if (l.here == OWN || (l.here == LOADED && st_ieq(l.has, l.sha))) { /* it is here */ }
  else {
    st_fmt(ref, sizeof ref, "languages/%s", l.file);
    p = fetch(ref, FILE_MAX, &n, err, sizeof err, shown);
    if (!p) why = shown && g_cancel ? "" : err[0] ? err : "The language could not be downloaded.";
    else {
      data_path(tmp, sizeof tmp, "tmp\\language.json");
      if (pl_write_all(tmp, p, n)) why = "The language could not be saved.";
      else {
        sha256_hex_file(tmp, sha);
        if (!st_ieq(sha, l.sha) || !sound((char *)p, n, name, sizeof name)) why = "The file is not the one that the list names. Try again later.";
      }
      if (!why) {
        data_path(path, sizeof path, "languages");
        pl_mkdirs(path);
        lang_path(path, sizeof path, id, LOADED);
        if (pl_copy(tmp, path)) why = "The language could not be saved.";
      }
      pl_delete(tmp);
      pl_free(p);
    }
  }
  pl_lock();
  at = find(id);
  if (!why && at >= 0 && sha[0] && g_lang[at].here != OWN) { g_lang[at].here = LOADED; st_copy(g_lang[at].has, sizeof g_lang[0].has, sha); }
  if (st_eq(g_want, id)) choose = 1;                   /* however it came: it was chosen */
  if (!why && choose && (why = keep_choice("language", id)) == 0) st_copy(g_id, sizeof g_id, id);
  /* it is wanted until it is here: not any more when it was called off, or when the list was read and does not have it */
  if (st_eq(g_want, id) && (!why || !why[0] || (gone && g_now.read))) want("");
  if (shown) { g_now.getting[0] = 0; g_now.done = g_now.total = 0; g_now.waiting = 0; g_cancel = 0; }
  if (why && !why[0]) why = "it was called off";       /* which the user knows */
  else if (why || st_eq(g_now.failed, id)) {
    st_copy(g_now.failed, sizeof g_now.failed, why ? id : "");
    st_copy(g_now.error, sizeof g_now.error, why ? why : "");
  }
  pl_unlock();
  pl_log("languages: %s %s%s", id, why ? "was not downloaded: " : sha[0] ? "was downloaded" : "is here", why ? why : "");
}

static void language_thread(void *arg)
{
  char tried[12] = "";                                 /* the one for which the list was read, once */
  u32 pause = RETRY_FIRST, waited;
  (void)arg;
  for (;;) {
    char id[12];
    int want_list, choose, known, other = 0;
    pl_lock();
    if (!g_todo.look && !g_todo.id[0] && g_want[0] && g_base[0] && !g_st.quit) {
      /* nothing is asked for, and the language that was chosen is not here yet: once more after a while, which gets longer.
       * Whatever is asked for in between goes first, and then the wait begins anew */
      pl_unlock();
      for (waited = 0; waited < pause && !other; waited += 250) {
        pl_sleep(250);
        pl_lock(); other = g_st.quit || g_todo.look || g_todo.id[0] || !g_want[0]; pl_unlock();
      }
      pl_lock();
      if (other) pause = RETRY_FIRST;
      else if (g_want[0]) {
        pause = pause < 15000u ? 15000u : pause * 2 > RETRY_MOST ? RETRY_MOST : pause * 2;
        st_copy(g_todo.id, sizeof g_todo.id, g_want); g_todo.choose = 1;
        tried[0] = 0;                                  /* the list is read for it again, if it never was */
      }
    }
    want_list = g_todo.look; choose = g_todo.choose;
    st_copy(id, sizeof id, g_todo.id);
    known = id[0] && find(id) >= 0 && g_lang[find(id)].offered;
    if (id[0] && !known && !g_now.read && !st_eq(tried, id)) { want_list = 1; st_copy(tried, sizeof tried, id); }     /* it may be on a list that was never read */
    if ((!want_list && !id[0]) || g_st.quit) { g_todo.running = 0; g_now.looking = 0; g_now.getting[0] = 0; pl_unlock(); return; }
    g_todo.look = 0;
    if (want_list) g_now.looking = 1;
    else { g_todo.id[0] = 0; g_todo.choose = 0; }
    pl_unlock();
    if (want_list) look();
    else get(id, choose);
  }
}

/* with the lock held. 0, or why not */
static const char *begin(void)
{
  if (g_todo.running) return 0;
  g_todo.running = 1;
  pl_unlock();
  if (pl_thread(language_thread, 0)) {
    pl_lock();
    g_todo.running = g_todo.look = g_now.looking = 0; g_todo.id[0] = g_now.getting[0] = 0;
    return "Out of memory.";
  }
  pl_lock();
  return 0;
}

/* ---- what the others call ----------------------------------------------------------- */

/* reads the list of the provider. again: also if that was done a short while ago */
const char *language_look(int again)
{
  const char *why = 0;
  pl_lock();
  if (!g_base[0]) why = "This Homebrew has nowhere to get languages from.";
  else if (again || !g_now.read || pl_ticks() - g_now.at > LIST_AGE) {
    g_todo.look = 1; g_now.looking = 1; g_now.list_error[0] = 0;
    why = begin();
  }
  pl_unlock();
  return why;
}

/* downloads one, if it is not here. choose: and makes it the language of the screen */
const char *language_get(const char *id, int choose)
{
  const char *why = 0;
  int at;
  pl_lock();
  at = id_ok(id) ? find(id) : -1;
  if (!id_ok(id) || (at < 0 && !g_base[0])) why = "There is no such language.";
  else if (at >= 0 && !g_lang[at].offered && g_lang[at].here == NOT_HERE) why = "There is no such language.";
  else if (g_todo.id[0] && !st_eq(g_todo.id, id)) why = "Another language is being downloaded.";
  else {
    st_copy(g_todo.id, sizeof g_todo.id, id); g_todo.choose = choose;
    st_copy(g_now.getting, sizeof g_now.getting, id);
    g_now.failed[0] = 0; g_now.error[0] = 0;
    g_now.done = g_now.total = 0; g_now.waiting = 1; g_cancel = 0;
    why = begin();
  }
  pl_unlock();
  return why;
}

const char *language_set(const char *id)
{
  const char *why = 0;
  int at = -1, here;
  if (id[0] && !st_eq(id, "en")) {
    pl_lock();
    at = id_ok(id) ? find(id) : -1;
    here = at >= 0 && g_lang[at].here != NOT_HERE;
    if (at >= 0 && g_lang[at].here == OLD) take_old(&g_lang[at]);
    pl_unlock();
    if (at < 0) return "There is no such language.";
    if (!here) {                                       /* and it is chosen once it is here: also when that takes a new start */
      pl_lock(); want(id); pl_unlock();
      why = language_get(id, 1);
      if (why) { pl_lock(); want(""); pl_unlock(); }
      return why;
    }
  }
  pl_lock();
  if (!id[0] && g_id[0] && kept_choice("languages-old")) {
    why = keep_choice("languages-old", 0);           /* forget the manual choice's marker before switching to Automatic */
    if (!why) g_old = 1;
  }
  if (!why) why = keep_choice("language", id[0] ? id : 0);
  if (why) { pl_unlock(); return why; }
  st_copy(g_id, sizeof g_id, id);
  want("");
  if (g_todo.id[0]) g_todo.choose = 0;                 /* another one was on its way to be chosen */
  pl_unlock();
  pl_log("language: %s", id[0] ? id : "automatic");
  return 0;
}

/* the one that is being downloaded is not wanted any more */
const char *language_cancel(void)
{
  pl_lock();
  if (g_now.getting[0]) g_cancel = 1;
  else want("");                                       /* the one that waits for its next try */
  pl_unlock();
  return 0;
}

/* the screen has come up: if a chosen language still has to come, now is the time */
void language_wake(void)
{
  pl_lock();
  if (g_want[0] && g_base[0]) begin();
  pl_unlock();
}

/* the unit's language is offered once, and this is the answer no */
const char *language_no(void) { return keep_choice("language-no", "1"); }

/* the whole file of one, or 0; to be freed */
void *language_file(const char *id, u32 *n)
{
  char path[300];
  int at, here = NOT_HERE;
  pl_lock();
  at = find(id);
  if (at >= 0) {
    if (g_lang[at].here == OLD) take_old(&g_lang[at]);     /* the screen uses it: it stays */
    here = g_lang[at].here;
  }
  pl_unlock();
  if (here == NOT_HERE) return 0;
  lang_path(path, sizeof path, id, here);
  return pl_read_all(path, n, FILE_MAX);
}

/* a refresh asks between two repositories: does somebody wait for a language? */
int language_first(void) { return g_todo.first; }

/* with the lock held. "languages" are those that can be used now, as before there was anything to download; "languagePacks" is all
 * that the provider has */
void language_json(st_buf *b)
{
  u32 i, k;
  sb_fmt(b, ",\"language\":\"%s\",\"languages\":[", g_id);
  for (i = k = 0; i < g_n; i++) {
    lang *l = &g_lang[i];
    if (l->here == NOT_HERE) continue;
    sb_fmt(b, "%s{\"id\":\"%s\",\"own\":%s,\"rev\":\"%c%c%c%c%c%c\",\"name\":", k++ ? "," : "", l->id, l->here == OWN ? "true" : "false",
           l->has[0] ? l->has[0] : '0', l->has[0] ? l->has[1] : '0', l->has[0] ? l->has[2] : '0', l->has[0] ? l->has[3] : '0', l->has[0] ? l->has[4] : '0', l->has[0] ? l->has[5] : '0');
    sb_json(b, l->name);
    sb_str(b, "}");
  }
  sb_fmt(b, "],\"languagePacks\":{\"can\":%s,\"read\":%s,\"loading\":%s,\"ask\":%s,\"getting\":\"%s\",\"failed\":\"%s\",\"error\":",
         g_base[0] ? "true" : "false", g_now.read ? "true" : "false", g_now.looking ? "true" : "false", kept_choice("language-no") ? "false" : "true", g_now.getting, g_now.failed);
  sb_json(b, g_now.error);
  sb_fmt(b, ",\"wanted\":\"%s\"", g_want);
  sb_fmt(b, ",\"done\":%u,\"total\":%u,\"waiting\":%s", g_now.done, g_now.total, g_now.getting[0] && g_now.waiting ? "true" : "false");
  sb_str(b, ",\"listError\":"); sb_json(b, g_now.list_error);
  sb_str(b, ",\"list\":[");
  for (i = k = 0; i < g_n; i++) {
    lang *l = &g_lang[i];
    if (!l->offered) continue;
    sb_fmt(b, "%s{\"id\":\"%s\",\"size\":%u,\"here\":%s,\"name\":", k++ ? "," : "", l->id, l->size, l->here != NOT_HERE ? "true" : "false");
    sb_json(b, l->name);
    sb_str(b, ",\"code\":"); sb_json(b, l->code);
    sb_str(b, ",\"english\":"); sb_json(b, l->english);
    sb_str(b, "}");
  }
  sb_str(b, "]}");
}
