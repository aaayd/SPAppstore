/* update.c - putting a downloaded update of the Store itself into place.
 *
 * The self-update job (selfupdate.c) leaves a verified copy of the new app folder
 * in <data>\update\app and a marker file, <data>\update\ready. It never touches
 * the installed files. That is done here, at the start of a service process:
 *
 *   - every staged file that differs from the installed one replaces it;
 *   - the service's own program cannot be overwritten while it runs. If it can
 *     be renamed aside, the new one is put in its place and started. If not, the
 *     staged copy is started from the update folder as an installer: it waits
 *     for this process to end, copies itself over the installed program and
 *     starts that;
 *   - a file that is in use (the view program, while the Store is on screen)
 *     stays staged and is tried again later;
 *   - the marker goes when nothing is left to do, so a power cut in the middle
 *     only means the rest is done at the next start. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static int g_no_rename;
static u32 g_last_try;

void update_no_rename(int on) { g_no_rename = on; }     /* test switch: a file in use cannot be renamed either */

static void upath(char *out, u32 cap, const char *name)
{
  st_fmt(out, cap, "%s\\update%s%s", g_st.data_dir, name[0] ? "\\" : "", name);
}

static int same_size(const char *a, const char *b)
{
  pl_file f = pl_open(a, 0), g = pl_open(b, 0);
  int same = f && g && pl_size(f) == pl_size(g);
  pl_close(f); pl_close(g);
  return same;
}

static int same_file(const char *a, const char *b)
{
  char ha[65], hb[65];
  if (!same_size(a, b)) return 0;                     /* also if one is not there */
  sha256_hex_file(a, ha);
  sha256_hex_file(b, hb);
  return ha[0] && st_eq(ha, hb);
}

/* The unit does not know an app without its manifest, so that one is never away, not even for a moment: it is written over in
 * place. Nothing here can make a file shorter; a new one that is gets blank lines at its end first, the staged one too, so that
 * the two are the same after it. -1: it has to go the other way */
static int replace_manifest(const char *src, const char *dst)
{
  u32 n = 0, was, o, w;
  pl_file f = pl_open(dst, 0);
  u8 *b, *raw;
  int rc = -1;
  if (!f) return -1;
  was = pl_size(f);
  pl_close(f);
  raw = was <= 65536 ? pl_read_all(src, &n, 65536) : 0;
  b = raw && n > 2 ? pl_alloc((n > was ? n : was) + 2) : 0;
  if (b) {
    memcpy(b, raw, n);
    w = b[0] == 0xFF && b[1] == 0xFE ? 2 : 1;         /* UTF-16 or plain text */
    for (o = n; o < was; o += w) { b[o] = '\n'; if (w == 2) b[o + 1] = 0; }
    rc = (o > n && pl_overwrite(src, b, o)) || pl_overwrite(dst, b, o) ? -1 : 0;
  }
  pl_free(raw); pl_free(b);
  return rc;
}

/* dst becomes a copy of src; on failure dst is as it was */
static int replace_file(const char *src, const char *dst)
{
  char tmp[420], old[420];
  st_fmt(tmp, sizeof tmp, "%s.new", dst);
  st_fmt(old, sizeof old, "%s.old", dst);
  if (pl_copy(src, tmp) || !same_file(src, tmp)) { pl_delete(tmp); return -1; }
  if (pl_exists(dst) && pl_delete(dst)) {             /* in use: move it out of the way if the system lets us */
    pl_delete(old);
    if (g_no_rename || pl_rename(dst, old)) { pl_delete(tmp); return -1; }
  }
  if (pl_rename(tmp, dst)) {
    if (!pl_exists(dst) && pl_exists(old)) pl_rename(old, dst);
    pl_delete(tmp);
    return -1;
  }
  return 0;
}

typedef struct { u32 applied, waiting; int self_differs, self_replaced; } ap_total;
typedef struct { const char *src, *dst; int depth; ap_total *t; } ap_ctx;

static void apply_one(void *vctx, const char *name, int isdir)
{
  ap_ctx *c = vctx, sub;
  char *s = pl_alloc(420), *d = pl_alloc(420);
  if (!s || !d) { c->t->waiting++; pl_free(s); pl_free(d); return; }
  st_fmt(s, 420, "%s\\%s", c->src, name);
  st_fmt(d, 420, "%s\\%s", c->dst, name);
  if (isdir) {
    if (c->depth < 12 && pl_mkdirs(d) == 0) {
      sub.src = s; sub.dst = d; sub.depth = c->depth + 1; sub.t = c->t;
      pl_list(s, apply_one, &sub);
    } else c->t->waiting++;
  } else if (!same_file(s, d)) {
    int self = c->depth == 0 && st_ieq(name, ST_SVC_EXE);
    int whole = c->depth == 0 && st_ieq(name, "ManifestFile.ini") && replace_manifest(s, d) == 0;
    if (whole || replace_file(s, d) == 0) {
      c->t->applied++;
      if (self) c->t->self_replaced = 1;
      pl_log("update: %s replaced", d);
    } else if (self) c->t->self_differs = 1;
    else { c->t->waiting++; pl_log("update: %s is in use, it is replaced later", d); }
  }
  pl_free(s); pl_free(d);
}

static void apply(ap_total *t)
{
  char stage[300];
  ap_ctx c;
  upath(stage, sizeof stage, "app");
  t->applied = t->waiting = 0;
  t->self_differs = t->self_replaced = 0;
  c.src = stage; c.dst = g_st.app_dir; c.depth = 0; c.t = t;
  if (pl_list(stage, apply_one, &c)) t->waiting++;
}

/* files a replacement left behind, once nothing holds them any more */
static void sweep_one(void *vctx, const char *name, int isdir)
{
  char path[420];
  u32 n = st_len(name);
  (void)vctx;
  if (isdir || n < 5 || !(st_ieq(name + n - 4, ".old") || st_ieq(name + n - 4, ".new"))) return;
  st_fmt(path, sizeof path, "%s\\%s", g_st.app_dir, name);
  pl_delete(path);
}

static int relaunch(const char *exe, int installer)
{
  char path[300];
  st_fmt(path, sizeof path, "%s\\handover", g_st.data_dir);   /* tells the new process to wait for this one to end */
  pl_write_all(path, "1", 1);
  if (pl_spawn(exe, installer)) { pl_delete(path); pl_log("update: could not start %s", exe); return -1; }
  return 0;
}

void update_relaunch(void)
{
  char exe[300];
  st_fmt(exe, sizeof exe, "%s\\%s", g_st.app_dir, ST_SVC_EXE);
  if (g_st.back) upath(exe, sizeof exe, "app\\" ST_SVC_EXE);     /* the installed one does not run: the staged one puts itself in its place */
  relaunch(exe, g_st.back);
}

static void finished(void)
{
  char path[300];
  upath(path, sizeof path, "ready");
  pl_delete(path);                                    /* first: what is left of the folder means nothing without it */
  upath(path, sizeof path, "");
  pl_rmtree(path);
  g_st.update_pending = 0;
  pl_log("update: the Store is now version " ST_VERSION);
}

/* called once at the start of the service, before anything else is set up;
 * 1 = another process takes over, this one must end */
int update_on_start(void)
{
  char marker[300], dir[300], tries[300], exe[300];
  ap_total t;
  char *seen;
  u32 n = 0, size = 0, staged;
  int older;

  st_fmt(dir, sizeof dir, "%s\\ManifestFile.ini", g_st.app_dir);
  manifest_back(dir);
  pl_list(g_st.app_dir, sweep_one, 0);
  upath(dir, sizeof dir, "");
  upath(marker, sizeof marker, "ready");
  upath(tries, sizeof tries, "tries");
  if (!pl_exists(marker)) { pl_rmtree(dir); return 0; }      /* nothing staged, or an abandoned download */

  upath(exe, sizeof exe, "app\\ManifestFile.ini");
  staged = store_manifest_version(exe);
  upath(dir, sizeof dir, "older");
  older = pl_exists(dir);                             /* the user chose to go back */
  upath(dir, sizeof dir, "");
  if (staged && staged < ST_VERSION_CODE && !older) {           /* a newer Store came in another way, from a USB stick: keep that one */
    pl_log("update: the downloaded version %u is older than this one, it is discarded", staged);
    pl_delete(marker);
    pl_rmtree(dir);
    return 0;
  }

  seen = pl_read_all(tries, &size, 16);
  if (seen && size) n = (u32)(seen[0] - '0');
  pl_free(seen);
  if (n >= 3) {                                       /* never loop: the Store keeps running as it is */
    pl_log("update: gave up after %u tries, the downloaded update is discarded", n);
    pl_delete(marker);
    pl_rmtree(dir);
    return 0;
  }

  /* It did not come through the Store, but from the unit's own software download (the _update.vbf): then nobody has kept this version yet */
  data_path(dir, sizeof dir, "trial");
  if (!n && !older && staged > ST_VERSION_CODE && !pl_exists(dir)) {
    if (previous_pack(ST_STORE_ID) || previous_commit(ST_STORE_ID, "Homebrew", ST_VERSION, ST_VERSION_CODE, "")) pl_log("update: it goes in without a way back");
    else trial_begin(staged);
  }

  boot_sync();
  pl_log("update: putting the downloaded version into place");
  apply(&t);
  /* the screen still shows the old version's files, unless the unit's app manager put them all there */
  if (n || t.applied || t.waiting || t.self_replaced || t.self_differs) g_st.restart_needed = 1;
  else pl_log("update: the unit had put every file into place");
  if (!t.self_replaced && !t.self_differs) {
    pl_delete(tries);                                 /* this is the new service: it got through */
    g_st.update_finish = g_st.restart_needed && !g_st.unit_started;
  }
  if (t.self_replaced || t.self_differs) {
    char digit[2];
    digit[0] = (char)('0' + n + 1); digit[1] = 0;
    pl_write_all(tries, digit, 1);
    if (t.self_replaced) st_fmt(exe, sizeof exe, "%s\\%s", g_st.app_dir, ST_SVC_EXE);
    else upath(exe, sizeof exe, "app\\" ST_SVC_EXE);
    pl_log("update: the service is replaced %s", t.self_replaced ? "and starts again" : "by the staged copy");
    if (relaunch(exe, !t.self_replaced) == 0) return 1;
    t.waiting++;                                      /* could not hand over: carry on as the old version */
  }
  if (t.waiting) { g_st.update_pending = 1; g_last_try = pl_ticks(); }
  else finished();
  g_st.updated = staged == ST_VERSION_CODE && !older;
  return 0;
}

/* called now and then while the service idles: files that were in use may be free now */
void update_tick(void)
{
  ap_total t;
  int busy;
  if (!g_st.update_pending || pl_ticks() - g_last_try < 120000u) return;
  g_last_try = pl_ticks();
  pl_lock(); busy = g_st.job.running; pl_unlock();
  if (busy) return;
  apply(&t);
  if (!t.waiting && !t.self_differs) { pl_lock(); finished(); pl_unlock(); }
}

/* the staged service program, started from the update folder: put it into place */
void update_installer(void)
{
  char src[300], dst[300];
  u32 i;
  int rc = -1;
  upath(src, sizeof src, "app\\" ST_SVC_EXE);
  st_fmt(dst, sizeof dst, "%s\\%s", g_st.app_dir, ST_SVC_EXE);
  for (i = 0; i < 25 && rc; i++) {                    /* the old process may need a moment to let go of its file */
    rc = same_file(src, dst) ? 0 : replace_file(src, dst);
    if (rc) pl_sleep(200);
  }
  pl_log("update: the service program was %s", rc ? "NOT replaced, the old one starts again" : "replaced");
  relaunch(dst, 0);
}
