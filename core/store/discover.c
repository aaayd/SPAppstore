/* discover.c - finds repositories that others have published on GitHub, for the user to choose from.
 *
 * No search knows them all, so several are asked, none of which needs an account. gitgrep.com looks for the
 * spappstore.json itself, but in an index that lacks most repositories. GitHub's own search knows every repository, but
 * only by its name, description, topics and README, so it also names some that have nothing to do with this.
 * That is only where to look. So each one found is asked for its spappstore.json, on its default branch, and is
 * shown only if that can be read now, lists an app, and does not say "discoverable": false. Whatever
 * cannot be made sure of is not shown. If a search does not answer, the others have to do, and what was known stays.
 * This goes on beside everything else, like the pictures: a job takes the network from it, and it goes on after that.
 * What was found is kept, also on the disk (discover.bin), so that the page is full at once; opening it brings that up
 * to date. The search is not asked again within KEEP_MS unless the user wants it, and a repository whose index is still
 * the same does not send it again. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define GITHUB "https://api.github.com/search/repositories?per_page=100&q="
#define ANYWHERE "%20in%3Aname%2Cdescription%2Creadme%2Ctopics"
/* the surest first: there is room for FOUND_MAX. In December 2026 they gave 7, 33 and 57 repositories, 15 of them to show */
static const struct { const char *host, *url; int github; } g_from[] = {
  { "gitgrep.com", "https://www.gitgrep.com/api/search?q=filename%3Aspappstore.json%20path%3A%2F", 0 },
  { "github.com", GITHUB "spappstore" ANYWHERE, 1 },
  { "github.com", GITHUB "sensus%20ihu" ANYWHERE, 1 }
};
#define FROM_N ((u32)(sizeof g_from / sizeof g_from[0]))
static struct { u32 ms, from; } g_rest[FROM_N];       /* one that asked not to be asked for a while */
#define BUSY "The search is busy right now. Try again in a few minutes."
#define FOUND_MAX 160u
#define ANSWER_MAX (1024u * 1024u)
#define KEEP_MS (10u * 60u * 1000u)
#define AGAIN_MS 15000u                               /* GitHub allows 10 searches a minute, and two of them are its */
#define LIST_MAX 64u                                  /* apps of one repository that can be looked at before it is added */
#define FAILS_MAX 3                                   /* in a row: then the network is taken to be gone */

typedef struct { u32 id, ihu; char name[64], summary[200]; } item;
typedef struct { char full[140], name[80], names[1000], etag[100]; u32 apps, nlist; item *list; } found;     /* names: the screen searches in them; list: the first LIST_MAX apps */
static struct { found *f; u32 n, checked, total, skipped, at; int looking, looked, partly; char error[200]; } g_dis;      /* partly: not every search answered */

static int g_cut;                                     /* a job wanted the network while something was read */
static int cut(void) { if (!job_waits()) return 0; g_cut = 1; return 1; }

/* lets a job have the network if one wants it. 1: it did, and what was being read has to be read again */
static int gave_way(void)
{
  if (!g_cut && !job_waits()) return 0;
  http_background(0);
  net_end();
  while (job_waits() && !g_st.quit) pl_sleep(200);
  net_begin();
  g_cut = 0;
  http_background(cut);
  return !g_st.quit;
}

static int sink_buf(void *ctx, const u8 *p, u32 n) { st_buf *b = ctx; sb_add(b, p, n); return b->failed; }

/* 0: read (free the arena and the buffer); 2: it is still the one called "etag"; 1: the server answered, but not with that; -1: it could not be asked */
static int read_json(const char *url, const char *etag, u32 max, st_sink *s, st_buf *b, js_arena *a, js_node **root, char *err, u32 errcap)
{
  sb_init(b);
  memset(s, 0, sizeof *s);
  s->data = sink_buf; s->ctx = b; s->max = max; s->etag = etag;
  if (http_get(url, s, err, errcap)) { sb_free(b); return s->status && s->status != 200 ? 1 : -1; }
  if (s->status == 304) { sb_free(b); return 2; }
  *root = b->p ? js_parse(b->p, b->len, a) : 0;
  if (*root) return 0;
  sb_free(b);
  st_copy(err, errcap, "The answer could not be read.");
  return 1;
}

/* text of strangers, for one line on the screen */
static void one_line(char *out, u32 cap, const char *in)
{
  st_copy(out, cap, in);
  utf8_trim(out);
  for (; *out; out++) if ((u8)*out < 0x20 || *out == 0x7F) *out = ' ';
}

/* one more to look at, in the order of the alphabet, unless it is there already. It has to be user/repo and nothing else */
static void candidate(found *all, u32 *n, const char *full)
{
  char url[300], name[200];
  u32 k;
  if (*n == FOUND_MAX || st_len(full) >= sizeof all->full) return;
  expand_repo(full, url, sizeof url);
  if (!github_name(url, name, sizeof name) || !st_eq(name, full)) return;
  for (k = 0; k < *n && !st_ieq(all[k].full, full); k++) {}
  if (k < *n) return;
  for (k = (*n)++; k && st_before(full, all[k - 1].full); k--) all[k] = all[k - 1];
  memset(&all[k], 0, sizeof all[k]);
  st_copy(all[k].full, sizeof all[k].full, full);
}

static int resting(u32 which) { return g_rest[which].ms && pl_ticks() - g_rest[which].from < g_rest[which].ms; }

/* asks one of the searches; the repositories it names go into all[]. As read_json */
static int search(u32 which, found *all, u32 *n, char *err, u32 errcap)
{
  st_sink s;
  st_buf b;
  js_arena a;
  js_node *root = 0, *i;
  int rc;
  if (resting(which)) { st_copy(err, errcap, BUSY); return 1; }
  rc = read_json(g_from[which].url, 0, ANSWER_MAX, &s, &b, &a, &root, err, errcap);
  if (rc > 0 && (s.status == 429 || s.status == 503 || (g_from[which].github && s.status == 403))) {      /* GitHub says 403 when it was asked too often */
    u32 sec = !s.retry_after ? 60 : s.retry_after > 3600 ? 3600 : s.retry_after;
    pl_lock(); g_rest[which].ms = sec * 1000u; g_rest[which].from = pl_ticks(); pl_unlock();
    st_copy(err, errcap, BUSY);
  } else if (rc > 0 && s.status != 200) st_fmt(err, errcap, "The search does not work right now (%s answered %u). Try again later.", g_from[which].host, s.status);
  if (rc) return rc;
  i = js_get(root, "items");
  if (!i || i->type != JS_ARR) { st_copy(err, errcap, "The search gave an answer that this version does not understand."); rc = 1; }
  for (i = rc ? 0 : i->child; i; i = i->next) {
    if (g_from[which].github) {
      const js_node *fork = js_get(i, "fork");        /* a copy of another one, which is found itself */
      if (!fork || fork->type != JS_BOOL || !fork->num) candidate(all, n, js_str(i, "full_name", ""));
    } else if (st_eq(js_str(i, "path", ""), "spappstore.json")) candidate(all, n, js_str(js_get(i, "repository_info"), "full_name", ""));
  }
  js_free(&a); sb_free(&b);
  return rc;
}

/* what is known of this one from before; its list is shared, see free_lists. 0: nothing */
static int known(const char *full, found *out)
{
  u32 i;
  int is;
  pl_lock();
  for (i = 0; i < g_dis.n && !st_eq(g_dis.f[i].full, full); i++) {}
  is = i < g_dis.n;
  if (is) *out = g_dis.f[i];
  pl_unlock();
  return is;
}

/* reads the repository's own index. 1: to be shown; 0: not; -1: it could not be read, so nobody knows */
static int judge(found *f, char *err, u32 errcap)
{
  char url[300];
  found *was = pl_alloc(sizeof *was);
  item *list;
  st_sink s;
  st_buf b;
  st_app app;
  js_arena a;
  js_node *root = 0, *n;
  int rc;
  st_fmt(url, sizeof url, "https://raw.githubusercontent.com/%s/HEAD/spappstore.json", f->full);      /* HEAD: the default branch */
  rc = read_json(url, was && known(f->full, was) ? was->etag : 0, ST_INDEX_MAX, &s, &b, &a, &root, err, errcap);
  if (rc == 2) *f = *was;
  pl_free(was);
  if (rc == 2) return 1;
  if (rc < 0) return -1;                              /* also when it broke off in the middle of an answer with status 200 */
  if (rc) return s.status == 404 || s.status == 200 ? 0 : -1;       /* gone, or no index; else the server has a problem */
  n = js_get(root, "discoverable");
  if (n && !(n->type == JS_BOOL && n->num)) { pl_log("discover: %s does not want to be found", f->full); goto out; }
  if (js_num(root, "format", 0) != 1) goto out;
  one_line(f->name, sizeof f->name, js_str(root, "name", ""));
  list = pl_alloc(LIST_MAX * sizeof *list);
  n = js_get(root, "apps");
  for (n = (n && n->type == JS_ARR) ? n->child : 0; n; n = n->next) {
    if (!index_app(n, url, &app) || app.id == ST_STORE_ID) continue;      /* the source of Homebrew's own updates is not for people */
    one_line(app.name, sizeof app.name, app.name);
    if (st_len(f->names) + st_len(app.name) + 3 < sizeof f->names) { if (f->apps) st_cat(f->names, sizeof f->names, ", "); st_cat(f->names, sizeof f->names, app.name); }
    if (f->apps++ >= LIST_MAX || !list) continue;
    list[f->nlist].id = app.id; list[f->nlist].ihu = app.ihu;
    st_copy(list[f->nlist].name, sizeof list->name, app.name);
    one_line(list[f->nlist++].summary, sizeof list->summary, app.summary);
  }
  if (f->nlist && (f->list = pl_alloc(f->nlist * sizeof *list)) != 0) memcpy(f->list, list, f->nlist * sizeof *list);
  if (f->list) st_copy(f->etag, sizeof f->etag, s.tag);
  else f->nlist = 0;
  pl_free(list);
out:
  js_free(&a); sb_free(&b);
  return f->apps > 0;
}

/* with the lock held: the lists of f that are not those of what is shown now */
static void free_lists(found *f, u32 n)
{
  u32 i, k;
  for (i = 0; f && i < n; i++) {
    for (k = 0; k < g_dis.n && g_dis.f[k].list != f[i].list; k++) {}
    if (k == g_dis.n) pl_free(f[i].list);
  }
}

/* ---- on the disk: the head, the found ones, then all their lists. Only for the build that wrote it, as listed.bin */
typedef struct { u32 magic, version, size_found, size_item, n, nitems, crc, zero; } head;      /* crc: of what follows; zero: so that the pointers after it are at a multiple of 8 */
#define MAGIC 0x31534944u                             /* "DIS1" */
#define FILE_MAX (sizeof(head) + FOUND_MAX * (sizeof(found) + LIST_MAX * sizeof(item)))

static void discover_save(void)
{
  head h;
  found *f;
  item *l;
  u8 *p;
  u32 i, n;
  memset(&h, 0, sizeof h);
  h.magic = MAGIC; h.version = ST_VERSION_CODE; h.size_found = sizeof(found); h.size_item = sizeof(item);
  pl_lock();
  h.n = g_dis.n;
  for (i = 0; i < h.n; i++) h.nitems += g_dis.f[i].nlist;
  n = sizeof h + h.n * sizeof *f + h.nitems * sizeof *l;
  p = pl_alloc(n);
  if (p) {
    f = (found *)(p + sizeof h);
    l = (item *)(f + h.n);
    for (i = 0; i < h.n; i++) { f[i] = g_dis.f[i]; f[i].list = 0; memcpy(l, g_dis.f[i].list, f[i].nlist * sizeof *l); l += f[i].nlist; }
  }
  pl_unlock();
  if (!p) return;
  h.crc = st_crc32(0, p + sizeof h, n - sizeof h);
  memcpy(p, &h, sizeof h);
  cache_write("discover.bin", p, n);
  pl_free(p);
}

void discover_load(void)
{
  char path[300];
  u32 size = 0, i, sum = 0;
  u8 *p;
  const head *h;
  const found *f;
  const item *l;
  data_path(path, sizeof path, "discover.bin");
  p = pl_read_all(path, &size, FILE_MAX);
  h = (const head *)p;
  if (p && size >= sizeof *h && h->magic == MAGIC && h->version == ST_VERSION_CODE && h->size_found == sizeof *f && h->size_item == sizeof *l &&
      h->n && h->n <= FOUND_MAX && h->nitems <= FOUND_MAX * LIST_MAX && size == sizeof *h + h->n * sizeof *f + h->nitems * sizeof *l &&
      st_crc32(0, p + sizeof *h, size - sizeof *h) == h->crc) {
    f = (const found *)(h + 1);
    l = (const item *)(f + h->n);
    for (i = 0; i < h->n; i++) sum = f[i].nlist <= LIST_MAX ? sum + f[i].nlist : h->nitems + 1;
    if (sum == h->nitems && (g_dis.f = pl_alloc(FOUND_MAX * sizeof *f)) != 0) {
      for (i = 0; i < h->n; i++) {
        found *to = &g_dis.f[i];
        *to = f[i];
        to->list = pl_alloc(to->nlist * sizeof *l + 1);
        if (to->list) memcpy(to->list, l, to->nlist * sizeof *l);
        else to->nlist = 0;
        l += f[i].nlist;
      }
      g_dis.n = h->n;
      pl_log("discover: %u repositories are known from the last time", g_dis.n);
    }
  }
  pl_free(p);
}

int discover_forget(void)
{
  u32 n = g_dis.n;
  if (g_dis.looking) return -1;
  g_dis.n = 0;
  free_lists(g_dis.f, n);
  pl_free(g_dis.f);
  g_dis.f = 0;
  g_dis.looked = 0; g_dis.checked = g_dis.total = g_dis.skipped = 0;
  g_dis.error[0] = 0;
  return 0;
}

static void look_thread(void *arg)
{
  found *all = pl_alloc(FOUND_MAX * sizeof *all), *good = pl_alloc(FOUND_MAX * sizeof *good), *old;
  char err[200] = "", why[200] = "";
  u32 i, n = 0, ngood = 0, skipped = 0, nold;
  int rc = -1, k, fails = 0, first, silent = 0;
  (void)arg;
  pl_lock(); first = !g_dis.n; pl_unlock();           /* with nothing on the screen yet, each one is shown as soon as it is read */
  if (!all || !good) st_copy(err, sizeof err, "Out of memory.");
  else {
    net_begin();
    g_cut = 0;
    http_background(cut);
    for (i = 0; i < FROM_N && !g_st.quit; i++) {
      while ((k = search(i, all, &n, err, sizeof err)) != 0 && gave_way()) {}
      if (!k) { rc = 0; continue; }
      pl_log("discover: search %u at %s: %s", i + 1, g_from[i].host, err);
      if (!silent++) st_copy(why, sizeof why, err);
    }
    if (rc) st_copy(err, sizeof err, why);
    pl_lock();                                        /* one that did not answer may be the one that knew them */
    for (i = 0; !rc && silent && i < g_dis.n; i++) candidate(all, &n, g_dis.f[i].full);
    pl_unlock();
    for (i = 0; !rc && i < n && fails < FAILS_MAX && !g_st.quit; i++) {
      pl_lock(); g_dis.total = n; g_dis.checked = i; pl_unlock();
      gave_way();
      if (g_st.slow) pl_sleep(700);
      k = judge(&all[i], err, sizeof err);
      if (k < 0 && gave_way()) { i--; continue; }
      if (k < 0) {                                    /* one that is known stays as it was */
        pl_log("discover: %s could not be read: %s", all[i].full, err);
        fails++;
        if (!(k = known(all[i].full, &all[i]))) { skipped++; continue; }
      } else fails = 0;
      if (!k) continue;
      good[ngood++] = all[i];
      if (!first) continue;
      pl_lock();
      if (!g_dis.f) g_dis.f = pl_alloc(FOUND_MAX * sizeof *good);
      if (g_dis.f) { g_dis.f[ngood - 1] = all[i]; g_dis.n = ngood; }
      pl_unlock();
    }
    http_background(0);
    net_end();
    if (!rc && fails < FAILS_MAX) err[0] = 0;
    if (!rc) skipped += n - i;
    pl_log("discover: %u found, %u to show, %u could not be read %s", n, ngood, skipped, err);
  }
  pl_lock();
  old = good; nold = ngood;
  if (!rc && !err[0]) { old = g_dis.f; nold = g_dis.n; g_dis.f = good; g_dis.n = ngood; }      /* else what was there stays */
  free_lists(old, nold);
  g_dis.skipped = rc ? 0 : skipped;
  st_copy(g_dis.error, sizeof g_dis.error, err);
  g_dis.partly = !rc && !err[0] && silent;
  if (g_dis.partly) st_fmt(g_dis.error, sizeof g_dis.error, "Some repositories may be missing. %s", why);
  g_dis.at = pl_ticks();
  g_dis.looked = !rc && !err[0];
  pl_unlock();
  pl_free(all); pl_free(old);
  rc = rc || err[0];
  if (!rc) discover_save();
  pl_lock(); g_dis.looking = 0; pl_unlock();          /* only now: the cache can be cleared again */
  if (!rc) { notify_found(); auto_add(); }
}

int discover_looks(void) { int is; pl_lock(); is = g_dis.looking; pl_unlock(); return is; }

int discover_name(u32 i, char *full, u32 cap)
{
  if (!g_dis.looked || i >= g_dis.n) return 0;
  st_copy(full, cap, g_dis.f[i].full);
  return 1;
}

const char *discover_look(int again)
{
  const char *why = 0;
  u32 now = pl_ticks(), i;
  pl_lock();
  for (i = 0; i < FROM_N && resting(i); i++) {}
  if (g_dis.looking || (g_dis.looked && now - g_dis.at < (again || g_dis.partly ? AGAIN_MS : KEEP_MS))) {}      /* it goes on, or is new enough */
  else if (i == FROM_N) {}                            /* all of them asked not to be asked: the message is still there */
  else {
    g_dis.looking = 1;
    g_dis.checked = g_dis.total = g_dis.skipped = 0;
    g_dis.error[0] = 0;
    if (pl_thread(look_thread, 0)) { g_dis.looking = 0; why = "Could not start to look."; }
  }
  pl_unlock();
  return why;
}

void discover_apps_json(st_buf *b, const char *full)
{
  st_app app;
  u32 i, k;
  memset(&app, 0, sizeof app);
  pl_lock();
  for (i = 0; i < g_dis.n && !st_ieq(g_dis.f[i].full, full); i++) {}
  sb_str(b, "{\"apps\":[");
  for (k = 0; i < g_dis.n && k < g_dis.f[i].nlist; k++) {
    const item *l = &g_dis.f[i].list[k];
    app.ihu = l->ihu;
    sb_fmt(b, "%s{\"id\":\"0x%08X\",\"supported\":%s,\"name\":", k ? "," : "", l->id, ihu_ok(&app) ? "true" : "false");
    sb_json(b, l->name);
    sb_str(b, ",\"summary\":"); sb_json(b, l->summary);
    sb_str(b, "}");
  }
  sb_str(b, "]}");
  pl_unlock();
}

/* with the lock held */
void discover_json(st_buf *b)
{
  repo_names here;
  u32 i;
  repo_names_of(&here);
  sb_fmt(b, ",\"discover\":{\"looking\":%s,\"checked\":%u,\"total\":%u,\"skipped\":%u,\"error\":", g_dis.looking ? "true" : "false", g_dis.checked, g_dis.total, g_dis.skipped);
  sb_json(b, g_dis.error);
  sb_str(b, ",\"found\":[");
  for (i = 0; i < g_dis.n; i++) {
    const found *f = &g_dis.f[i];
    sb_fmt(b, "%s{\"added\":%s,\"apps\":%u,\"full\":", i ? "," : "", repo_named(&here, f->full) ? "true" : "false", f->apps);
    sb_json(b, f->full);
    sb_str(b, ",\"name\":"); sb_json(b, f->name);
    sb_str(b, ",\"names\":"); sb_json(b, f->names);
    sb_str(b, "}");
  }
  sb_str(b, "]}");
}
