/* previous.c - the version that a new one took the place of, kept so that it can be gone back to.
 *
 * Before a VBF from a USB stick replaces an app, and before any update of the Store itself, the installed app folder
 * is packed into \HDD3\homebrew\Store\previous\0x<id>.zip, with a .json beside it that says what it is. There is one
 * for each app: the last one. It lies outside the Store's own folder, which the unit's app manager swaps.
 *
 * An update of the Store itself is on trial until its screen has shown the service's answers once. The screen's program
 * counts how often it was opened in the meantime (view/main.cpp). At the third time without that, the service goes
 * back to the kept version by itself: a Store with a broken screen could not be told to.
 * A new service that does not run at all cannot do that. So the service program of the version before is kept beside the zip.
 * The screen's program starts that one from there when no service is seen after the third time (view/main.cpp), and it
 * puts its own version back (g_st.back). */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define DIR HANDOFF_DIR "\\previous"
#define OPENS_MAX 3
#define WAIT_MS 45000u                                /* the third opening may still turn out well */

static struct { int looked; u32 code; char version[24]; } g_own;    /* of the Store itself */
static int g_trial;
static u32 g_opens, g_since;

static void ppath(char *out, u32 cap, u32 id, const char *ext) { st_fmt(out, cap, DIR "\\0x%08X.%s", id, ext); }

static int keep_program(void)                         /* the installed service, to be started from here */
{
  char from[300], ha[65], hb[65];
  st_fmt(from, sizeof from, "%s\\" ST_SVC_EXE, g_st.app_dir);
  if (pl_copy(from, DIR "\\" ST_SVC_EXE)) return -1;
  sha256_hex_file(from, ha);
  sha256_hex_file(DIR "\\" ST_SVC_EXE, hb);
  return ha[0] && st_eq(ha, hb) ? 0 : -1;
}

static void changed(u32 id)                           /* the state looks again */
{
  st_inst *s;
  pl_lock();
  if (id == ST_STORE_ID) g_own.looked = 0;
  else if ((s = store_installed(id)) != 0) s->prev_looked = 0;
  pl_unlock();
}

int previous_pack(u32 id)
{
  char zip[300], dir[300];
  int rc;
  ppath(zip, sizeof zip, id, "new");
  app_root(dir, sizeof dir, id);
  st_cat(dir, sizeof dir, "\\app");
  if (id == ST_STORE_ID) st_copy(dir, sizeof dir, g_st.app_dir);
  rc = pl_mkdirs(DIR) ? -1 : pack_app(zip, dir, 0);
  pl_log("the installed version of 0x%08X %s", id, rc ? "could NOT be kept" : "is kept");
  return rc;
}

void previous_unpack(u32 id)                          /* it is not needed after all */
{
  char path[300];
  ppath(path, sizeof path, id, "new"); pl_delete(path);
}

int previous_commit(u32 id, const char *name, const char *version, u32 code, const char *repo)
{
  char zip[300], fresh[300], about[300];
  st_buf b;
  int rc;
  ppath(zip, sizeof zip, id, "zip"); ppath(fresh, sizeof fresh, id, "new"); ppath(about, sizeof about, id, "json");
  pl_delete(about);                                   /* a zip without it means nothing */
  pl_delete(zip);
  sb_init(&b);
  sb_fmt(&b, "{\"versionCode\":%u,\"name\":", code); sb_json(&b, name);
  sb_str(&b, ",\"version\":"); sb_json(&b, version);
  sb_str(&b, ",\"repo\":"); sb_json(&b, repo);
  sb_str(&b, "}");
  rc = b.failed || pl_rename(fresh, zip) || (id == ST_STORE_ID && keep_program()) || pl_write_all(about, b.p, b.len) ? -1 : 0;
  sb_free(&b);
  if (rc) previous_drop(id);
  changed(id);
  return rc;
}

void previous_drop(u32 id)
{
  char path[300];
  ppath(path, sizeof path, id, "json"); pl_delete(path);
  ppath(path, sizeof path, id, "zip"); pl_delete(path);
  if (id == ST_STORE_ID) pl_delete(DIR "\\" ST_SVC_EXE);
  previous_unpack(id);
  changed(id);
}

/* what is kept of an app, ready to be installed; 0: something is */
int previous_get(u32 id, st_app *a, char *repo, u32 cap)
{
  char path[300], *text;
  u32 size = 0;
  js_arena mem;
  js_node *n;
  pl_file f;
  int rc = -1;
  ppath(path, sizeof path, id, "json");
  text = pl_read_all(path, &size, 4096);
  if (!text) return -1;
  n = js_parse(text, size, &mem);
  memset(a, 0, sizeof *a);
  ppath(a->url, sizeof a->url, id, "zip");
  f = pl_open(a->url, 0);
  if (n && n->type == JS_OBJ && f) {
    a->repo = ST_REPO_SELF;
    a->id = id;
    a->ihu = IHU_ALL;
    a->size = pl_size(f);
    a->version_code = js_num(n, "versionCode", 0);
    st_copy(a->name, sizeof a->name, js_str(n, "name", "?"));
    st_copy(a->version, sizeof a->version, js_str(n, "version", ""));
    if (repo) st_copy(repo, cap, js_str(n, "repo", ""));
    rc = 0;
  }
  pl_close(f);
  if (n) js_free(&mem);
  pl_free(text);
  return rc;
}

/* "previous": what can be gone back to, or null. With the lock held. */
void previous_json(st_buf *b, u32 id)
{
  st_inst *s = id == ST_STORE_ID ? 0 : store_installed(id);
  int *looked = s ? &s->prev_looked : &g_own.looked;
  u32 *code = s ? &s->prev_code : &g_own.code;
  char *version = s ? s->prev : g_own.version;
  if (!*looked) {
    st_app *a = pl_alloc(sizeof *a);
    int there = a && previous_get(id, a, 0, 0) == 0 && !(id == ST_STORE_ID && a->version_code == ST_VERSION_CODE);
    *looked = there ? 1 : 2;
    *code = there ? a->version_code : 0;
    st_copy(version, 24, there ? a->version : "");
    pl_free(a);
  }
  if (*looked != 1) { sb_str(b, ",\"previous\":null"); return; }
  sb_fmt(b, ",\"previous\":{\"versionCode\":%u,\"version\":", *code);
  sb_json(b, version);
  sb_str(b, "}");
}

const char *previous_start(u32 id)
{
  st_app *a = pl_alloc(sizeof *a);
  char *repo = pl_alloc(300);
  const char *why = "Nothing is kept of the version before.";
  if (a && repo && (id == ST_STORE_ID || store_installed(id)) && previous_get(id, a, repo, 300) == 0)
    why = (id == ST_STORE_ID ? store_start_selfupdate_from(a, FROM_KEPT) : store_start_install_from(a, repo, FROM_KEPT, 0)) ? "Another job is running." : 0;
  pl_free(a); pl_free(repo);
  return why;
}

/* ---- the Store itself on trial ------------------------------------------------------------- */

static void opens_path(char *out, u32 cap) { data_path(out, cap, "trial-opens"); }

static void trial_end(void)
{
  char path[300];
  data_path(path, sizeof path, "trial"); pl_delete(path);
  opens_path(path, sizeof path); pl_delete(path);
  g_trial = 0;
}

void trial_begin(u32 code)                            /* the version that is about to be put in place */
{
  char path[300], num[12];
  trial_end();
  st_fmt(num, sizeof num, "%u", code);
  data_path(path, sizeof path, "trial");
  pl_write_all(path, num, st_len(num));
}

void trial_load(void)                                 /* at the start of the service */
{
  char path[300], *text;
  u32 code = 0;
  st_app *a;
  if (g_st.back) return;                              /* it is not this version that is on trial */
  a = pl_alloc(sizeof *a);
  data_path(path, sizeof path, "trial");
  text = pl_read_all(path, &code, 16);
  if (!text || !st_parse_u32(text, &code) || code != ST_VERSION_CODE) trial_end();
  else { g_trial = 1; pl_log("this version is on trial until its screen has come up"); }
  pl_free(text);
  if (a && previous_get(ST_STORE_ID, a, 0, 0) == 0 && a->version_code == ST_VERSION_CODE) previous_drop(ST_STORE_ID);   /* gone back to */
  pl_free(a);
}

void trial_shown(void)                                /* the screen works */
{
  char path[300];
  if (!g_trial) return;
  opens_path(path, sizeof path); pl_delete(path);
  g_opens = 0;
  if (g_st.restart_needed) return;                    /* it may still be the old screen */
  pl_log("the screen has come up: this version stays");
  trial_end();
}

void trial_tick(void)
{
  static u32 last;
  char path[300];
  pl_file f;
  u32 n = 0;
  int busy;
  if (!g_trial || pl_ticks() - last < 2000u) return;
  last = pl_ticks();
  opens_path(path, sizeof path);
  f = pl_open(path, 0);
  if (f) n = pl_size(f);
  pl_close(f);
  if (n != g_opens) { g_opens = n; g_since = pl_ticks(); return; }
  if (n < OPENS_MAX || pl_ticks() - g_since < WAIT_MS) return;
  pl_lock(); busy = g_st.job.running && !st_eq(g_st.job.kind, "refresh"); pl_unlock();
  if (busy) return;
  pl_log("the screen was opened %u times and never came up: going back", n);
  if (previous_start(ST_STORE_ID)) pl_log("there is nothing to go back to");
  g_trial = 0;                                        /* one try with each start of the service */
}
