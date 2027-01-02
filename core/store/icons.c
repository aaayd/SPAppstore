/* icons.c - the pictures of the apps.
 *
 * Of an app that is listed: the PNG its index entry names as "icon"; without one, the first of NAMES in the
 * package. Only the parts of a zip that are needed are asked for, so a large package is not downloaded for its
 * picture. A VBF has to be read from the start, which is done up to WHOLE_MAX.
 * Of an app that is installed: the same picture, or the first of NAMES in its folder.
 * They are kept in <data>\icons, named by the package's checksum and the picture's address, so that each is
 * fetched once; an empty file says that there is none. The screen gets them from the local API. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "util/vbf.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

static const char *const NAMES[] = { "icon.png", "tile_icon.png", "app_pane.png" };
#define NNAMES 3u
#define TAIL 65536u                                   /* of a zip: small packages come whole */
#define WHOLE_MAX (4u * 1024u * 1024u)
#define FAILS_MAX 3                                   /* then the network is taken to be gone */

static void cached(char *out, u32 cap, const st_app *a)
{
  char dir[260], sha[20];
  data_path(dir, sizeof dir, "icons");
  st_copy(sha, 17, a->sha256);
  st_fmt(out, cap, "%s\\%s-%08x.png", dir, sha, st_crc32(0, (const u8 *)a->icon, st_len(a->icon)));
}

int icon_png(const u8 *p, u32 n) { return n > 8 && p[0] == 0x89 && p[1] == 'P' && p[2] == 'N' && p[3] == 'G' && n <= ST_ICON_MAX; }

typedef struct { u8 *p; u32 n, cap, skip; int full; } part;

static int sink_part(void *ctx, const u8 *p, u32 n)
{
  part *m = ctx;
  u32 k;
  if (m->skip) { k = m->skip < n ? m->skip : n; m->skip -= k; p += k; n -= k; }
  k = m->cap - m->n < n ? m->cap - m->n : n;
  memcpy(m->p + m->n, p, k);
  m->n += k;
  if (k < n) { m->full = 1; return 1; }               /* a server that knows no ranges goes on sending */
  return 0;
}

/* n bytes at "from"; 0: ok, -2: the server does not have it, -1: could not be read */
static int fetch(const char *url, u32 from, u8 *buf, u32 n, char *err, u32 errcap)
{
  st_sink s;
  part m;
  int rc;
  memset(&s, 0, sizeof s);
  memset(&m, 0, sizeof m);
  m.p = buf; m.cap = n;
  s.data = sink_part; s.ctx = &m; s.max = 0xFFFFFFFFu;
  s.from = from; s.count = n; s.skip = &m.skip; s.skip_max = WHOLE_MAX;
  rc = http_get(url, &s, err, errcap);
  if (m.n == n && (!rc || m.full)) { err[0] = 0; return 0; }
  if (!rc) st_copy(err, errcap, "the server sent less than asked for");
  return s.status >= 400 && !http_later(s.status) ? -2 : -1;
}

/* the best picture of an open zip; its bytes, or 0 */
static int pick(zip_t *z, zip_entry *best)
{
  zip_entry e;
  u32 pos = 0, k, rank = NNAMES;
  while (zip_entry_at(z, &pos, &e) == 0)
    for (k = 0; k < rank; k++) if (!e.isdir && e.usize && e.usize <= ST_ICON_MAX && st_ieq(e.name, NAMES[k])) { rank = k; *best = e; }
  return rank < NNAMES;
}

/* looks into a zip on its server. 1: *out has the picture; 0: there is none; -1, -2: could not be read, see fetch */
static int search_zip(const st_app *a, const char *tmp, u8 **out, u32 *n, char *err, u32 errcap)
{
  u32 tlen = a->size < TAIL ? a->size : TAIL, base = a->size - tlen, i, cd = 0, cdlen = 0, from, len;
  u8 *tail = pl_alloc(tlen + 1), *more = 0;
  zip_t z;
  zip_entry e;
  int rc = -1, found = 0;
  memset(&z, 0, sizeof z);
  if (!tail || tlen < 22 || (rc = fetch(a->url, base, tail, tlen, err, errcap)) != 0) goto out;
  for (i = tlen - 21; i-- > 0 && !found; )
    if (tail[i] == 'P' && tail[i + 1] == 'K' && tail[i + 2] == 5 && tail[i + 3] == 6) {
      memcpy(&cdlen, tail + i + 12, 4); memcpy(&cd, tail + i + 16, 4);
      found = cd <= a->size && cdlen <= a->size - cd && cdlen <= WHOLE_MAX;
    }
  rc = 0;
  if (!found || !cdlen) goto out;
  z.cd = pl_alloc(cdlen + 1);
  z.cdlen = cdlen;
  if (!z.cd) goto out;
  if (cd >= base) memcpy(z.cd, tail + (cd - base), cdlen);
  else if ((rc = fetch(a->url, cd, z.cd, cdlen, err, errcap)) != 0) goto out;
  if (!pick(&z, &e) || e.offset >= a->size) goto out;
  from = e.offset;                                    /* its header there may be longer than the one in the list */
  len = e.csize + 30 + st_len(e.name) + 1024;
  if (e.csize > a->size || len > a->size - from) len = a->size - from;
  if (len > 2 * ST_ICON_MAX) goto out;
  if (from >= base) { if (pl_write_all(tmp, tail + (from - base), len)) goto out; }
  else {
    more = pl_alloc(len);
    if (!more) goto out;
    if ((rc = fetch(a->url, from, more, len, err, errcap)) != 0) goto out;
    if (pl_write_all(tmp, more, len)) goto out;
  }
  z.f = pl_open(tmp, 0);
  z.fsize = len;
  e.offset = 0;
  if (z.f && !zip_extract(&z, &e, 0, out, ST_ICON_MAX, err, errcap)) { *n = e.usize; rc = 1; }
out:
  zip_close(&z);
  pl_free(tail); pl_free(more);
  pl_delete(tmp);
  return rc;
}

/* the same for a VBF, which is downloaded whole */
static int search_vbf(const st_app *a, const char *tmp, u8 **out, u32 *n, char *err, u32 errcap)
{
  char zip[320];
  u8 *all = a->size <= WHOLE_MAX ? pl_alloc(a->size) : 0;
  zip_t z;
  zip_entry e;
  int rc = 0;
  if (!all) return 0;
  st_fmt(zip, sizeof zip, "%s.zip", tmp);
  if ((rc = fetch(a->url, 0, all, a->size, err, errcap)) != 0) {}
  else if (!pl_write_all(tmp, all, a->size) && !vbf_to_zip(tmp, zip, ST_PKG_MAX, 0, err, errcap) && !zip_open(&z, zip, err, errcap)) {
    if (pick(&z, &e) && !zip_extract(&z, &e, 0, out, ST_ICON_MAX, err, errcap)) { *n = e.usize; rc = 1; }
    zip_close(&z);
  }
  pl_free(all);
  pl_delete(tmp); pl_delete(zip);
  return rc;
}

static int named(const st_app *a, u8 **out, u32 *n, char *err, u32 errcap)
{
  st_sink s;
  part m;
  int rc;
  memset(&s, 0, sizeof s);
  memset(&m, 0, sizeof m);
  m.p = pl_alloc(ST_ICON_MAX);
  m.cap = ST_ICON_MAX;
  if (!m.p) return -1;
  s.data = sink_part; s.ctx = &m; s.max = ST_ICON_MAX;
  rc = http_get(a->icon, &s, err, errcap);
  if (rc) {
    int large = s.status == 200 && (s.total ? s.total > s.max : s.got + 8192u > s.max);
    pl_free(m.p);
    if (http_later(s.status)) return -1;                  /* the server cannot right now: another time */
    return s.status >= 400 || large ? 0 : -1;         /* not there, or too large: look in the package. Else it broke off: another time */
  }
  *out = m.p; *n = m.n;
  return 1;
}

static int vbf_url(const char *u)
{
  u32 n = 0;
  while (u[n] && u[n] != '?' && u[n] != '#') n++;
  return n > 4 && st_istarts(u + n - 4, ".vbf");
}

/* fetches the picture of one app if it is not there yet; -1: the network failed, -2: the server answered, but does not have the package */
static int get_icon(st_app *a)
{
  char path[320], tmp[320], err[200] = "";
  u8 *p = 0;
  u32 n = 0;
  int rc = 0;
  cached(path, sizeof path, a);
  if (pl_exists(path)) return 0;
  data_path(tmp, sizeof tmp, "icons\\part");
  if (a->icon[0]) rc = named(a, &p, &n, err, sizeof err);
  if (rc > 0 && !icon_png(p, n)) { pl_log("picture of %s: %s is not a PNG", a->name, a->icon); pl_free(p); p = 0; rc = 0; }
  if (!rc) rc = vbf_url(a->url) ? search_vbf(a, tmp, &p, &n, err, sizeof err) : search_zip(a, tmp, &p, &n, err, sizeof err);
  if (rc > 0 && !icon_png(p, n)) rc = 0;
  if (rc >= 0) pl_write_all(path, rc ? p : (const u8 *)"", rc ? n : 0);
  pl_log("picture of %s: %s %s", a->name, rc > 0 ? "found" : rc ? "could not be fetched:" : "none", err);
  pl_free(p);
  return rc < 0 ? rc : 0;
}

static int has_bytes(const char *path)
{
  pl_file f = pl_open(path, 0);
  u32 n = f ? pl_size(f) : 0;
  pl_close(f);
  return n > 0 && n <= ST_ICON_MAX;
}

void icons_known(st_app *list, u32 n)
{
  char path[320];
  while (n--) { cached(path, sizeof path, list); list->has_icon = has_bytes(path); list++; }
}

typedef struct { u32 n, sum[ST_MAX_APPS]; } tidy_ctx;          /* the checksums of the names that stay; two alike only keep one too many */
static u32 name_sum(const char *name) { return st_crc32(0, (const u8 *)name, st_len(name)); }

/* pictures of versions that are not listed any more */
static void tidy_one(void *ctx, const char *name, int isdir)
{
  tidy_ctx *t = ctx;
  char path[320], dir[260];
  u32 i, sum = name_sum(name);
  if (isdir) return;
  for (i = 0; i < t->n; i++) if (t->sum[i] == sum) return;
  data_path(dir, sizeof dir, "icons");
  st_fmt(path, sizeof path, "%s\\%s", dir, name);
  pl_delete(path);
}

static int g_running, g_again;                        /* g_again: there is a newer list */

static void icons_thread(void *arg)
{
  st_app *list = pl_alloc(ST_MAX_APPS * sizeof(st_app));
  char dir[260];
  u32 i, k, n = 0;
  int fails = 0, whole = 1, mine = 0, rc;
  (void)arg;
once_more:
  pl_lock(); g_again = 0; pl_unlock();
  fails = 0; whole = 1; n = 0;
  data_path(dir, sizeof dir, "icons");
  if (list && !pl_mkdirs(dir)) {
    pl_lock();
    n = g_st.napps;
    memcpy(list, g_st.apps, n * sizeof(st_app));
    for (i = 0; i < g_st.nrepos; i++) whole &= g_st.repos[i].loaded || g_st.repos[i].off;
    pl_unlock();
    for (i = 0; i < n && fails < FAILS_MAX && !g_st.quit && !g_again; i++) {
      if (list[i].has_icon) continue;
      if (mine && (job_waits() || net_wanted())) { http_background(0); net_end(); mine = 0; pl_sleep(300); }
      while (job_waits()) pl_sleep(200);              /* what the user asks for goes first */
      if (!mine) { net_begin(); http_background(job_waits); mine = 1; }
      rc = get_icon(&list[i]);
      if (rc == -1 && job_waits()) { i--; continue; } /* it was stopped for a job: once more after that */
      fails = rc == -1 ? fails + 1 : 0;            /* a package that is gone says that the network is there */
      icons_known(&list[i], 1);
      if (!list[i].has_icon) continue;
      pl_lock();
      for (k = 0; k < g_st.napps; k++) if (st_eq(g_st.apps[k].sha256, list[i].sha256) && st_eq(g_st.apps[k].icon, list[i].icon)) g_st.apps[k].has_icon = 1;
      pl_unlock();
    }
    if (mine) { http_background(0); net_end(); mine = 0; }
    if (whole && n && !g_again) {
      tidy_ctx t;
      char path[320];
      for (t.n = 0; t.n < n; t.n++) { cached(path, sizeof path, &list[t.n]); t.sum[t.n] = name_sum(path + st_len(dir) + 1); }
      pl_list(dir, tidy_one, &t);
    }
  }
  pl_lock();
  if (list && g_again && !g_st.quit) { pl_unlock(); goto once_more; }
  g_running = 0;
  pl_unlock();
  pl_free(list);
}

void icons_start(void)
{
  int go;
  pl_lock(); go = !g_running; g_running = g_again = 1; pl_unlock();
  if (go && pl_thread(icons_thread, 0)) { pl_lock(); g_running = 0; pl_unlock(); }
}

static int own_icon(u32 id, char *path, u32 cap)
{
  u32 k;
  for (k = 0; k < NNAMES; k++) {
    st_fmt(path, cap, "%s\\0x%08X\\app\\%s", g_st.qt_root, id, NAMES[k]);
    if (has_bytes(path)) return 1;
  }
  return 0;
}

/* where the screen gets the picture, as JSON text; "" = it shows a letter. With the lock held. */
void icon_json(st_buf *b, const st_app *a, st_inst *s)
{
  u32 i;
  for (i = 0; !a && i < g_st.napps; i++)              /* an installed app looks as it does in its repository */
    if (g_st.apps[i].id == s->id && g_st.apps[i].has_icon && st_eq(g_st.repos[g_st.apps[i].repo].url, s->repo)) a = &g_st.apps[i];
  if (a && a->has_icon) {
    char sha[20];
    st_copy(sha, 17, a->sha256);
    sb_fmt(b, ",\"icon\":\"/api/icon?repo=%u&id=0x%08X&v=%s%08x\"", a->repo, a->id, sha, st_crc32(0, (const u8 *)a->icon, st_len(a->icon)));
    return;
  }
  if (s) {
    if (!s->icon) { char path[320]; s->icon = own_icon(s->id, path, sizeof path) ? 1 : 2; }
    if (s->icon == 1) { sb_fmt(b, ",\"icon\":\"/api/icon?id=0x%08X&v=%u\"", s->id, s->version_code); return; }
  }
  sb_str(b, ",\"icon\":\"\"");
}

/* the bytes of a picture (pl_free them), or 0. repo ST_REPO_SELF: of the installed app */
u8 *icon_bytes(u32 repo, u32 id, u32 *n)
{
  char path[320];
  u32 i;
  path[0] = 0;
  pl_lock();
  if (repo == ST_REPO_SELF) { if (!store_installed(id) || !own_icon(id, path, sizeof path)) path[0] = 0; }
  else for (i = 0; i < g_st.napps; i++) if (g_st.apps[i].repo == repo && g_st.apps[i].id == id) { cached(path, sizeof path, &g_st.apps[i]); break; }
  pl_unlock();
  return path[0] ? pl_read_all(path, n, ST_ICON_MAX) : 0;
}
