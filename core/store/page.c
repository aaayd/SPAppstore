/* page.c - the page of an app: what its author wrote about it, and the pictures in that.
 *
 * An index entry may name two Markdown files, "page" and "changes" (docs/repositories.md). They are read when the user
 * opens the app, not before. This file only fetches: qml/Markdown.js makes the text into what is shown.
 * The pictures have to lie in the repository, below its index: so a page cannot have the car ask some other server,
 * and the screen can ask for one by its number only.
 * All of it is kept in <data>\pages, each file behind a line with what the server called it (its ETag). What is there
 * is shown at once; then the server is asked whether it is still the same.
 * One thread does it, for the app opened last. A refresh lets it go first (page_first), any other job goes before it. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define TEXT_MAX 65536u                               /* the rest of a longer one is left out */
#define PICS 12u                                      /* of both texts together */
#define SIDE_MAX 2560u                                /* a picture's sides, and what it holds: a small file can be a huge picture, */
#define PIXELS_MAX 3000000u                           /* and the screen has to have room for it */
#define KEEP_MAX (16u * 1024u * 1024u)                /* of the folder; then it starts anew */
#define FILE_MAX (ST_ICON_MAX + 128u)

enum { WAITS, READY, NONE };
typedef struct { char ref[200], path[ST_PAGE_PATH]; int state; u32 w, h, crc; } picture;
static struct { u32 serial, repo, id; char base[300], path[2][ST_PAGE_PATH]; } g_next;      /* the app opened last */
static struct {                                       /* the one that is shown. The thread reads base and path without the lock: only take() changes them */
  u32 repo, id;
  char base[300], path[2][ST_PAGE_PATH];              /* the index; the page and the changes, from there */
  char *text[2];
  u32 rev;                                            /* grows with every change of the texts */
  int loading;
  char error[200];
  picture pics[PICS]; u32 npics;
} g_page;
static int g_running, g_first;
static u32 g_mine;                                    /* the opening that the thread works on */

/* ---- addresses ------------------------------------------------------------ */

/* where "ref", written in the file "from", points to: a path below the index. 0: it leaves the repository, or has
 * something in it that is not allowed */
int page_path(const char *from, const char *ref, char *out, u32 cap)
{
  u32 n = 0, i, k;
  out[0] = 0;
  if (ref[0] == '/') ref++;                           /* on GitHub that is the top of the repository */
  else for (i = 0; from[i]; i++) if (from[i] == '/') n = i + 1;
  if (n >= cap) return 0;
  st_copy(out, n + 1, from);
  while (*ref && *ref != '?' && *ref != '#') {
    for (k = 0; ref[k] && ref[k] != '/' && ref[k] != '?' && ref[k] != '#'; k++) {
      char c = st_lower(ref[k]);
      if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '+' || c == '@')) { out[0] = 0; return 0; }
    }
    if (k == 2 && ref[0] == '.' && ref[1] == '.') {
      if (!n) { out[0] = 0; return 0; }
      for (n--; n && out[n - 1] != '/'; n--) {}
      out[n] = 0;
    } else if (k && !(k == 1 && ref[0] == '.')) {
      if (n + k + 2 > cap) { out[0] = 0; return 0; }
      memcpy(out + n, ref, k);
      n += k;
      if (ref[k] == '/') out[n++] = '/';
      out[n] = 0;
    }
    ref += k;
    if (*ref == '/') ref++;
  }
  if (!n || out[n - 1] == '/') { out[0] = 0; return 0; }
  return 1;
}

/* the same for a picture, whose address may also be written out in full */
static int picture_path(const char *from, const char *ref, char *out, u32 cap)
{
  char top[300];
  u32 n;
  http_resolve(g_page.base, "", top, sizeof top);     /* up to the last slash */
  n = st_len(top);
  if (n && st_istarts(ref, top)) return page_path("", ref + n, out, cap);
  return page_path(from, ref, out, cap);              /* another https:// has a colon in it, which is refused */
}

/* ---- what is kept ---------------------------------------------------------- */

static void kept(char *out, u32 cap, const char *path)
{
  char url[300], dir[260];
  u32 h = 2166136261u, i;
  http_resolve(g_page.base, path, url, sizeof url);
  for (i = 0; url[i]; i++) h = (h ^ (u8)url[i]) * 16777619u;
  data_path(dir, sizeof dir, "pages");
  st_fmt(out, cap, "%s\\%08x%08x", dir, h, st_crc32(0, (const u8 *)url, i));
}

/* a kept file without its first line (pl_free *all), or 0; tag: what is in that line */
static u8 *read_kept(const char *file, u8 **all, u32 *n, char *tag, u32 cap)
{
  u32 size = 0, i;
  u8 *p = *all = pl_read_all(file, &size, FILE_MAX);
  if (tag) tag[0] = 0;
  for (i = 0; p && i < size && i < 120; i++) {
    if (p[i] != '\n') continue;
    if (tag) { p[i] = 0; st_copy(tag, cap, (const char *)p); }
    *n = size - i - 1;
    return p + i + 1;
  }
  pl_free(p);
  *all = 0;
  return 0;
}

typedef struct { const char *dir; u32 bytes; } sum_ctx;
static void sum_one(void *vctx, const char *name, int isdir)
{
  sum_ctx *c = vctx;
  char path[320];
  pl_file f;
  if (isdir) return;
  st_fmt(path, sizeof path, "%s\\%s", c->dir, name);
  f = pl_open(path, 0);
  if (f) c->bytes += pl_size(f);
  pl_close(f);
}

static void make_room(void)
{
  char dir[260];
  sum_ctx c;
  data_path(dir, sizeof dir, "pages");
  c.dir = dir; c.bytes = 0;
  if (pl_isdir(dir)) pl_list(dir, sum_one, &c);
  if (c.bytes > KEEP_MAX) { pl_log("pages: %u kB are kept, starting anew", c.bytes >> 10); pl_rmtree(dir); }
  pl_mkdirs(dir);
}

/* ---- pictures ----------------------------------------------------------------- */

/* PNG: 1, JPEG: 2, with its size; 0: neither, or damaged at the start */
static int picture_size(const u8 *p, u32 n, u32 *w, u32 *h)
{
  u32 i = 2;
  *w = *h = 0;
  if (icon_png(p, n) && n > 24) {
    if (p[16] || p[17] || p[20] || p[21]) *w = *h = 0xFFFFu;     /* over 65535 */
    else { *w = (u32)p[18] << 8 | p[19]; *h = (u32)p[22] << 8 | p[23]; }
    return *w && *h ? 1 : 0;
  }
  if (n < 4 || p[0] != 0xFF || p[1] != 0xD8) return 0;
  while (i + 9 < n) {                                 /* from one marker to the next, to the one with the size */
    u32 m, len;
    if (p[i] != 0xFF) return 0;
    m = p[i + 1];
    if (m == 0xFF) { i++; continue; }
    if (m == 1 || (m >= 0xD0 && m <= 0xD8)) { i += 2; continue; }
    if (m == 0xD9 || m == 0xDA) return 0;
    len = (u32)p[i + 2] << 8 | p[i + 3];
    if (m >= 0xC0 && m <= 0xCF && m != 0xC4 && m != 0xC8 && m != 0xCC) {
      *h = (u32)p[i + 5] << 8 | p[i + 6]; *w = (u32)p[i + 7] << 8 | p[i + 8];
      return *w && *h ? 2 : 0;
    }
    if (len < 2 || len > n - i - 2) return 0;
    i += 2 + len;
  }
  return 0;
}

static int picture_ok(const u8 *p, u32 n, u32 *w, u32 *h)
{
  return n <= ST_ICON_MAX && picture_size(p, n, w, h) && *w <= SIDE_MAX && *h <= SIDE_MAX && *w * *h <= PIXELS_MAX;
}

/* with the lock held: one more that a text names, each only once */
static void name_picture(const char *from, const char *ref, u32 len)
{
  picture *p = &g_page.pics[g_page.npics];
  u32 i;
  if (g_page.npics == PICS || !len || len >= sizeof p->ref) return;
  st_copy(p->ref, len + 1, ref);
  for (i = 0; i < g_page.npics; i++) if (st_eq(g_page.pics[i].ref, p->ref)) return;
  p->state = picture_path(from, p->ref, p->path, sizeof p->path) ? WAITS : NONE;
  p->w = p->h = p->crc = 0;
  g_page.npics++;
}

/* finds ![words](address) and <img src="address">, as qml/Markdown.js does */
static void find_pictures(const char *from, const char *t)
{
  u32 i, n;
  for (; *t; t++) {
    if (t[0] == '!' && t[1] == '[') {
      for (i = 2; t[i] && t[i] != ']' && t[i] != '\n' && i < 400; i++) {}
      if (t[i] != ']' || t[i + 1] != '(') continue;
      for (i += 2; t[i] == ' ' || t[i] == '<'; i++) {}
      for (n = 0; t[i + n] && t[i + n] != ')' && t[i + n] != '>' && t[i + n] != ' ' && t[i + n] != '\n' && t[i + n] != '\r'; n++) {}
      name_picture(from, t + i, n);
    } else if (st_istarts(t, "<img ")) {
      for (i = 4; t[i] && t[i] != '>' && t[i] != '\n' && !st_istarts(t + i, " src=\""); i++) {}
      if (t[i] != ' ') continue;
      i += 6;
      for (n = 0; t[i + n] && t[i + n] != '"' && t[i + n] != '>' && t[i + n] != '\n'; n++) {}
      name_picture(from, t + i, n);
    }
  }
}

/* ---- the thread ---------------------------------------------------------------- */

static int gone(void) { int g; pl_lock(); g = g_next.serial != g_mine || g_st.quit; pl_unlock(); return g; }

/* a job that wants the network more; a refresh does not, it can take a while */
static int stop(void) { return gone() || job_other(); }

typedef struct { u8 *p; u32 n, cap; int full; } mem;
static int sink(void *vctx, const u8 *p, u32 n)
{
  mem *m = vctx;
  u32 k = m->cap - m->n < n ? m->cap - m->n : n;
  memcpy(m->p + m->n, p, k);
  m->n += k;
  m->full |= k < n;
  return m->full;
}

/* brings a kept file up to date. 1: it is new, 0: as it was, -1: could not be asked, -2: it is not there, or too large.
 * cut: of a longer one the start will do */
static int fetch(const char *path, u32 max, int cut, char *err, u32 errcap)
{
  char url[300], file[320], tag[100];
  u8 *all, *whole;
  u32 n = 0, head;
  st_sink s;
  mem m;
  int rc, was;
  kept(file, sizeof file, path);
  http_resolve(g_page.base, path, url, sizeof url);
  was = read_kept(file, &all, &n, tag, sizeof tag) != 0;
  pl_free(all);
  memset(&s, 0, sizeof s);
  memset(&m, 0, sizeof m);
  whole = pl_alloc(max + 128);
  if (!whole) { st_copy(err, errcap, "Out of memory."); return -1; }
  m.p = whole + 128; m.cap = max;
  s.data = sink; s.ctx = &m; s.max = 0xFFFFFFFFu;
  s.etag = was && tag[0] ? tag : 0;
  if (g_st.slow) pl_sleep(900);
  rc = http_get(url, &s, err, errcap);
  if (!rc && s.status == 304) { pl_free(whole); return 0; }
  if (m.full && s.status == 200) {
    if (cut) { rc = 0; err[0] = 0; }
    else { st_copy(err, errcap, "it is too large"); rc = -2; }
  } else if (rc) rc = s.status >= 400 && s.status < 500 && s.status != 429 ? -2 : -1;
  if (!rc) {
    head = st_len(s.tag) + 1;                         /* its line right before what came */
    memcpy(whole + 128 - head, s.tag, head - 1);
    whole[127] = '\n';
    rc = pl_write_all(file, whole + 128 - head, head + m.n) ? -1 : 1;
    if (rc < 0) st_copy(err, errcap, "it could not be saved");
  } else if (rc == -2) pl_delete(file);
  pl_free(whole);
  return rc;
}

/* takes over what is kept of the two texts, and looks which pictures they name */
static void show_texts(void)
{
  char file[320], *text[2] = { 0, 0 };
  u8 *all, *p;
  u32 k, n;
  picture *old;
  for (k = 0; k < 2; k++) {
    if (!g_page.path[k][0]) continue;
    kept(file, sizeof file, g_page.path[k]);
    p = read_kept(file, &all, &n, 0, 0);
    if (p) {
      text[k] = pl_alloc(n + 1);
      if (text[k]) { memcpy(text[k], p, n); utf8_trim(text[k]); }
    }
    pl_free(all);
  }
  old = pl_alloc(sizeof g_page.pics);
  pl_lock();
  if (g_next.serial != g_mine) { pl_unlock(); pl_free(text[0]); pl_free(text[1]); pl_free(old); return; }
  if (old) memcpy(old, g_page.pics, sizeof g_page.pics);
  n = old ? g_page.npics : 0;
  g_page.npics = 0;
  for (k = 0; k < 2; k++) {
    pl_free(g_page.text[k]);
    g_page.text[k] = text[k];
    if (text[k]) find_pictures(g_page.path[k], text[k]);
  }
  for (k = 0; k < g_page.npics; k++) {                /* those that are there already stay */
    u32 i;
    for (i = 0; i < n; i++) if (st_eq(old[i].ref, g_page.pics[k].ref) && st_eq(old[i].path, g_page.pics[k].path)) { g_page.pics[k] = old[i]; break; }
  }
  g_page.rev++;
  pl_unlock();
  pl_free(old);
}

/* what is kept of picture k, if it is one that can be shown; over: nothing better will come */
static void show_picture(u32 k, int over)
{
  char file[320];
  u8 *all, *p;
  u32 n = 0, w = 0, h = 0, crc = 0;
  int ok;
  kept(file, sizeof file, g_page.pics[k].path);
  p = read_kept(file, &all, &n, 0, 0);
  ok = p && picture_ok(p, n, &w, &h);
  if (ok) crc = st_crc32(0, p, n);
  else if (p) pl_log("pages: %s is no PNG or JPEG of up to %u x %u, or has more than %u pixels (%u x %u)", g_page.pics[k].path, SIDE_MAX, SIDE_MAX, PIXELS_MAX, w, h);
  pl_free(all);
  pl_lock();
  if (g_next.serial == g_mine && k < g_page.npics) {
    picture *q = &g_page.pics[k];
    q->state = ok ? READY : over ? NONE : WAITS;
    q->w = w; q->h = h; q->crc = crc;
  }
  pl_unlock();
}

/* the network for this thread, once no other job wants it. 0: it is not needed any more */
static int net_mine(int *mine)
{
  while (!*mine && !gone()) {
    if (job_other()) { pl_sleep(200); continue; }
    pl_lock(); g_first = 1; pl_unlock();
    net_begin();
    *mine = 1;
    http_background(stop);
  }
  return *mine && !gone();
}

static void net_back(int *mine)
{
  if (*mine) { http_background(0); net_end(); *mine = 0; }
  pl_lock(); g_first = 0; pl_unlock();
}

/* the same as fetch, and again after a job that came in between */
static int fetch_after(int *mine, const char *path, u32 max, int cut, char *err, u32 errcap)
{
  int rc;
  do {
    if (!net_mine(mine)) return -1;
    rc = fetch(path, max, cut, err, errcap);
    if (rc != -1 || !job_other()) return rc;
    net_back(mine);
  } while (!gone());
  return -1;
}

static void load(void)
{
  char err[200], first[200] = "";
  u32 k, n;
  int rc, news = 0, mine = 0, lost = 0;
  make_room();
  show_texts();
  pl_lock(); n = g_page.npics; pl_unlock();
  for (k = 0; k < n; k++) if (g_page.pics[k].state == WAITS) show_picture(k, 0);
  for (k = 0; k < 2 && !lost; k++) {
    if (!g_page.path[k][0]) continue;
    err[0] = 0;
    rc = fetch_after(&mine, g_page.path[k], TEXT_MAX, 1, err, sizeof err);
    if (gone()) break;
    pl_log("pages: %s of 0x%08X: %s%s", g_page.path[k], g_page.id, rc == 1 ? "read" : rc ? "" : "as it was", rc < 0 ? err : "");
    if (rc < 0 && !first[0]) st_copy(first, sizeof first, err);
    news |= rc == 1 || rc == -2;
    lost = rc == -1;                                  /* no connection: the rest has to do with what is kept */
  }
  if (news && !gone()) show_texts();
  pl_lock();
  if (g_next.serial == g_mine) st_copy(g_page.error, sizeof g_page.error, first);
  n = g_page.npics;
  pl_unlock();
  for (k = 0; k < n && !gone(); k++) {
    if (!g_page.pics[k].path[0]) continue;
    if (g_page.pics[k].state == WAITS) show_picture(k, 0);         /* named only in the new text */
    if (lost) { if (g_page.pics[k].state == WAITS) show_picture(k, 1); continue; }
    err[0] = 0;
    rc = fetch_after(&mine, g_page.pics[k].path, ST_ICON_MAX, 0, err, sizeof err);
    if (gone()) break;
    if (rc < 0) pl_log("pages: picture %s: %s", g_page.pics[k].path, err);
    if (rc || g_page.pics[k].state == WAITS) show_picture(k, 1);      /* also one that is kept, has not changed, and cannot be shown */
    lost = rc == -1;
  }
  net_back(&mine);
}

/* with the lock held, by the thread or while there is none */
static void take(void)
{
  g_mine = g_next.serial;
  st_copy(g_page.base, sizeof g_page.base, g_next.base);
  st_copy(g_page.path[0], sizeof g_page.path[0], g_next.path[0]);
  st_copy(g_page.path[1], sizeof g_page.path[1], g_next.path[1]);
}

static void page_thread(void *arg)
{
  (void)arg;
  for (;;) {
    load();
    pl_lock();
    if (g_next.serial == g_mine || g_st.quit) { g_page.loading = g_running = 0; pl_unlock(); return; }
    take();
    pl_unlock();
  }
}

/* ---- what the others call --------------------------------------------------- */

const char *page_open(u32 repo, u32 id)
{
  const char *why = 0;
  const st_app *a = 0;
  int go = 0, start = 0;
  u32 i;
  pl_lock();
  for (i = 0; i < g_st.napps && !a; i++) if (g_st.apps[i].repo == repo && g_st.apps[i].id == id) a = &g_st.apps[i];
  if (!a || a->repo >= g_st.nrepos) why = "This app is not listed any more.";
  g_next.serial++;
  st_copy(g_next.base, sizeof g_next.base, why ? "" : g_st.repos[repo].url);
  st_copy(g_next.path[0], sizeof g_next.path[0], why ? "" : a->page);
  st_copy(g_next.path[1], sizeof g_next.path[1], why ? "" : a->changes);
  go = g_next.path[0][0] || g_next.path[1][0];
  pl_free(g_page.text[0]); pl_free(g_page.text[1]);   /* the thread looks at these with the lock only */
  g_page.text[0] = g_page.text[1] = 0;
  g_page.npics = 0; g_page.error[0] = 0;
  g_page.repo = repo; g_page.id = id; g_page.rev++;
  g_page.loading = go;
  if (!g_running) { take(); start = g_running = go; }  /* else it sees the new number, and goes on with that */
  pl_unlock();
  if (start && pl_thread(page_thread, 0)) { pl_lock(); g_running = g_page.loading = 0; pl_unlock(); why = "Out of memory."; }
  return why;
}

/* the page as JSON; the texts only if they are others than those the screen has (rev) */
void page_json(st_buf *b, u32 rev)
{
  static const char *const STATES[] = { "waits", "ready", "none" };
  u32 i;
  pl_lock();
  sb_fmt(b, "{\"repo\":%u,\"id\":\"0x%08X\",\"rev\":%u,\"loading\":%s,\"waits\":%s,\"error\":", g_page.repo, g_page.id, g_page.rev, g_page.loading ? "true" : "false",
         g_page.loading && g_st.job.running && g_st.job.kind != JOB_REFRESH ? "true" : "false");
  sb_json(b, g_page.error);
  if (rev != g_page.rev) {
    sb_str(b, ",\"page\":"); sb_json(b, g_page.text[0] ? g_page.text[0] : "");
    sb_str(b, ",\"changes\":"); sb_json(b, g_page.text[1] ? g_page.text[1] : "");
  }
  sb_str(b, ",\"pictures\":[");
  for (i = 0; i < g_page.npics; i++) {
    picture *p = &g_page.pics[i];
    sb_fmt(b, "%s{\"state\":\"%s\",\"w\":%u,\"h\":%u,\"url\":\"%s", i ? "," : "", STATES[p->state], p->w, p->h, p->state == READY ? "" : "\"");
    if (p->state == READY) sb_fmt(b, "/api/page/picture?n=%u&v=%08x\"", i, p->crc);
    sb_str(b, ",\"ref\":"); sb_json(b, p->ref);
    sb_str(b, "}");
  }
  sb_str(b, "]}");
  pl_unlock();
}

/* the bytes of picture n (pl_free *all), if it is still the one with this checksum; or 0 */
const u8 *page_picture(u32 n, u32 crc, u8 **all, u32 *size, const char **type)
{
  char file[320] = "";
  const u8 *p = 0;
  u32 w, h;
  int kind;
  *all = 0; *size = 0;
  pl_lock();
  if (n < g_page.npics && g_page.pics[n].state == READY && g_page.pics[n].crc == crc) kept(file, sizeof file, g_page.pics[n].path);
  pl_unlock();
  if (file[0]) p = read_kept(file, all, size, 0, 0);
  if (!p) return 0;
  kind = picture_ok(p, *size, &w, &h) ? picture_size(p, *size, &w, &h) : 0;
  if (!kind) { pl_free(*all); *all = 0; return 0; }   /* another one has taken its place */
  *type = kind == 1 ? "image/png" : "image/jpeg";
  return p;
}

/* a refresh asks between two repositories: does somebody wait for a page? Then that goes first */
void page_first(int (*stopped)(void))
{
  u32 i;
  int wants;
  pl_lock(); wants = g_first || language_first(); pl_unlock();
  if (!wants) return;
  http_background(0);
  net_end();
  for (i = 0; wants && i < 400 && !stopped(); i++) { pl_sleep(50); pl_lock(); wants = g_first || language_first(); pl_unlock(); }
  net_begin();
  http_background(stopped);
}
