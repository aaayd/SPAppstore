/* listed.c - what the repositories listed the last time, kept in <data>\listed.bin.
 *
 * So the apps are on the screen at once when Homebrew starts, with or without a connection; a refresh then brings
 * the list up to date in the background. The file is only for the build that wrote it: it holds the structures as
 * they are. Without it, or with one that does not fit, the list is empty until the first refresh, as ever.
 * An update of Homebrew itself is not kept: it is offered when its source was read. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "store/store.h"
#include "store/internal.h"

typedef struct { u32 magic, version, size_repo, size_app, nrepos, napps, nold, crc; } head;    /* crc: of what follows */
#define MAGIC 0x3154534Cu                             /* "LST1" */
#define LISTED_MAX (sizeof(head) + ST_MAX_REPOS * sizeof(st_repo) + (ST_MAX_APPS + ST_MAX_OLD) * sizeof(st_app))

static int same(const u8 *a, const u8 *b, u32 n) { while (n && *a == *b) { a++; b++; n--; } return !n; }

void listed_save(const st_repo *repos, u32 nrepos, const st_app *apps, u32 napps, const st_app *old, u32 nold)
{
  char path[300];
  u32 a = nrepos * sizeof(st_repo), b = napps * sizeof(st_app), c = nold * sizeof(st_app), n = sizeof(head) + a + b + c, size = 0;
  u8 *p = pl_alloc(n), *was;
  head h;
  if (!p) return;
  memset(&h, 0, sizeof h);
  h.magic = MAGIC; h.version = ST_VERSION_CODE; h.size_repo = sizeof(st_repo); h.size_app = sizeof(st_app);
  h.nrepos = nrepos; h.napps = napps; h.nold = nold;
  memcpy(p + sizeof h, repos, a);
  memcpy(p + sizeof h + a, apps, b);
  memcpy(p + sizeof h + a + b, old, c);
  h.crc = st_crc32(0, p + sizeof h, n - sizeof h);
  memcpy(p, &h, sizeof h);
  data_path(path, sizeof path, "listed.bin");
  was = pl_read_all(path, &size, LISTED_MAX);         /* mostly nothing is new: spare the disk */
  if ((!was || size != n || !same(was, p, n)) && pl_write_all(path, p, n)) pl_log("could not save the list of apps");
  pl_free(was); pl_free(p);
}

/* takes over what came from a repository that is in the list and on; to[]: where each one is now */
static u32 take(st_app *to, const st_app *from, u32 n, const u32 *now, u32 nrepos)
{
  u32 i, w = 0;
  for (i = 0; i < n; i++) {
    if (from[i].repo >= nrepos || now[from[i].repo] == ST_REPO_SELF) continue;
    to[w] = from[i];
    to[w++].repo = now[from[i].repo];
  }
  return w;
}

void listed_load(void)
{
  char path[300];
  u32 size = 0, now[ST_MAX_REPOS], i, k;
  u8 *p;
  const head *h;
  const st_repo *repos;
  const st_app *apps;
  data_path(path, sizeof path, "listed.bin");
  p = pl_read_all(path, &size, LISTED_MAX);
  h = (const head *)p;
  if (!p || size < sizeof *h || h->magic != MAGIC || h->version != ST_VERSION_CODE || h->size_repo != sizeof(st_repo) || h->size_app != sizeof(st_app) ||
      h->nrepos > ST_MAX_REPOS || h->napps > ST_MAX_APPS || h->nold > ST_MAX_OLD ||
      size != sizeof *h + h->nrepos * sizeof(st_repo) + (h->napps + h->nold) * sizeof(st_app) || st_crc32(0, p + sizeof *h, size - sizeof *h) != h->crc) {
    if (p) pl_log("the list of apps from the last time does not fit this version");
    pl_free(p);
    return;
  }
  repos = (const st_repo *)(p + sizeof *h);
  apps = (const st_app *)(repos + h->nrepos);
  for (i = 0; i < h->nrepos; i++) {
    now[i] = ST_REPO_SELF;                            /* gone, or off */
    for (k = 0; k < g_st.nrepos; k++) {
      if (g_st.repos[k].off || !st_ieq(g_st.repos[k].url, repos[i].url)) continue;
      now[i] = k;
      g_st.repos[k] = repos[i];
      g_st.repos[k].off = 0;
      g_st.repos[k].loaded = repos[i].loaded || repos[i].apps;
      if (!repos[i].loaded) g_st.repos[k].error[0] = 0;       /* whether it can be reached now is not known yet */
    }
  }
  g_st.napps = take(g_st.apps, apps, h->napps, now, h->nrepos);
  g_st.nold = take(g_st.old, apps + h->napps, h->nold, now, h->nrepos);
  icons_known(g_st.apps, g_st.napps);
  pl_log("%u apps are listed from the last time", g_st.napps);
  pl_free(p);
}
