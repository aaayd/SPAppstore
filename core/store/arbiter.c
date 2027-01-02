/* arbiter.c - installing through QtArbiter, the unit's own app manager, so that no restart is needed.
 *
 * QtArbiter is what installs apps when they come over the air. It takes a request
 * IPI_QtArbiter::NotifyInstall(type, { id, path of a zip }) from IPILib.dll, and then does everything
 * itself: closes the app, unpacks the zip to \HDD7\Qt\<id>, swaps the files in \HDD3\Qt\<id>\app, writes
 * the launcher icons, has the app registered, and puts the old version back if a step fails.
 *
 * QtArbiter does not answer. What happened is read off the drives:
 *   the unpack folder appears            it has started
 *   folder and zip are both gone         done
 *   folder gone, zip still there         it failed and rolled back
 *   nothing within 20 s                  it refused (busy, an app starting, a package it does not like)
 * After a refusal or a roll-back nothing has changed and the caller can do it the old way. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "store/store.h"
#include "store/internal.h"

#define UNPACK_DIR "\\HDD7\\Qt"
#define START_MS 20000u
#define ROLLBACK_MS 8000u
#define GONE_MS 1500u
#define FINISH_MS 180000u

static void zip_path(char *out, u32 cap, u32 id) { st_fmt(out, cap, HANDOFF_DIR "\\qta\\0x%08X.zip", id); }

/* the version number in an installed app's manifest; 0 = none */
static u32 installed_version(u32 id)
{
  char path[300];
  st_fmt(path, sizeof path, "%s\\0x%08X\\app\\ManifestFile.ini", g_st.qt_root, id);
  return store_manifest_version(path);
}

/* hands the zip (which is moved away) to QtArbiter and waits for the outcome */
int arbiter_install(u32 id, const char *zip, u32 version)
{
  char path[300], unpack[300], idtext[16], data[300];
  u32 t0, gone_at = 0, now, rc;
  int gone = 0;
  int update, started = 0;

  st_fmt(idtext, sizeof idtext, "0x%08X", id);
  st_fmt(unpack, sizeof unpack, UNPACK_DIR "\\%s", idtext);
  zip_path(path, sizeof path, id);
  st_fmt(data, sizeof data, "%s\\%s\\app\\ManifestFile.ini", g_st.qt_root, idtext);
  update = pl_exists(data);
  if (pl_exists(unpack)) { pl_log("arbiter: %s is there already, QtArbiter is not asked", unpack); return ARB_REFUSED; }
  if (pl_mkdirs(HANDOFF_DIR "\\qta")) { pl_log("arbiter: no hand-off folder"); return ARB_REFUSED; }
  if (!st_ieq(zip, path)) {                           /* the Store's own package is made in place */
    pl_delete(path);
    if (pl_rename(zip, path) && pl_copy(zip, path)) {
      pl_delete(path);
      pl_log("arbiter: the package could not be put into the hand-off folder");
      return ARB_REFUSED;
    }
  }
  if (update) {                                       /* QtArbiter expects an installed app to have one */
    st_fmt(data, sizeof data, "%s\\%s\\data", g_st.qt_root, idtext);
    pl_mkdirs(data);
  }
  t0 = pl_ticks();
  rc = (u32)pl_notify_install(!update, idtext, path);   /* 0 = update, 1 = a new app */
  pl_log("arbiter: NotifyInstall(%s, %s): %s (%x), %u ms", update ? "update" : "install", idtext, rc ? "NOT taken" : "taken", rc, pl_ticks() - t0);
  if (rc) { pl_delete(path); return ARB_REFUSED; }

  for (t0 = pl_ticks(); ; pl_sleep(id == ST_STORE_ID ? 10 : 100)) {
    int unpacking = pl_exists(unpack), there = pl_exists(path);
    now = pl_ticks() - t0;
    if (unpacking) {
      if (!started) pl_log("arbiter: +%u ms unpacking", now);
      if (id == ST_STORE_ID && !g_st.unit_started) {
        pl_log("arbiter: this service was not started by the unit; it ends now so that its files are free");
        pl_exit();
      }
      started = 1; gone = 0;
    } else if (started || !there) {
      if (!gone) { gone = 1; gone_at = pl_ticks(); pl_log("arbiter: +%u ms unpack folder gone, zip %s", now, there ? "still there" : "gone"); }
      if (!there && installed_version(id) == version) {
        pl_log("arbiter: +%u ms version %u is installed", now, version);
        return ARB_DONE;
      }
      if (pl_ticks() - gone_at > ROLLBACK_MS) {
        pl_log("arbiter: +%u ms rolled back, version %u is installed", now, installed_version(id));
        pl_delete(path);
        return ARB_REFUSED;
      }
    }
    if (!started && there && now > START_MS && pl_delete(path) == 0) {   /* a zip in use cannot be deleted: then it did start */
      pl_sleep(300);
      if (!pl_exists(unpack)) { pl_log("arbiter: not started within %u s", START_MS / 1000u); return ARB_REFUSED; }
    }
    if (now > FINISH_MS) { pl_log("arbiter: not finished within %u s", FINISH_MS / 1000u); return ARB_STUCK; }
  }
}

/* Removing: the same request with type 2 and no path, as the unit's own OTAManager sends it. QtArbiter stops
 * the app, moves \\HDD3\\Qt\\<id> aside, deletes it and takes the app out of its list. So the folder going away
 * is the sign; should it come back, that was a roll-back. */
int arbiter_remove(u32 id)
{
  char folder[300], idtext[16];
  u32 t0, gone_at = 0, now, rc;
  int gone = 0;
  st_fmt(idtext, sizeof idtext, "0x%08X", id);
  st_fmt(folder, sizeof folder, "%s\\%s", g_st.qt_root, idtext);
  if (id == ST_STORE_ID || !pl_exists(folder)) return ARB_REFUSED;
  t0 = pl_ticks();
  rc = (u32)pl_notify_install(2, idtext, "");
  pl_log("arbiter: NotifyInstall(uninstall, %s): %s (%x), %u ms", idtext, rc ? "NOT taken" : "taken", rc, pl_ticks() - t0);
  if (rc) return ARB_REFUSED;
  for (t0 = pl_ticks(); ; pl_sleep(100)) {
    now = pl_ticks() - t0;
    if (!pl_exists(folder)) {
      if (!gone) { gone = 1; gone_at = pl_ticks(); pl_log("arbiter: +%u ms the app's folder is gone", now); }
      if (pl_ticks() - gone_at > GONE_MS) return ARB_DONE;
    } else {
      if (gone) { pl_log("arbiter: +%u ms rolled back", now); return ARB_REFUSED; }
      if (now > START_MS) { pl_log("arbiter: not removed within %u s", START_MS / 1000u); return ARB_REFUSED; }
    }
  }
}

/* ---- the Store itself ------------------------------------------------------------------- */

typedef struct { zip_out *z; const char *base, *over; char rel[260]; u8 *buf; int depth, only_new, bad; } pack_ctx;
#define PACK_BUF 65536u

static void pack_one(void *vctx, const char *name, int isdir)
{
  pack_ctx *c = vctx;
  u32 len = st_len(c->rel), n = st_len(name), i, size, sum;
  char *path = pl_alloc(600);
  if (!path || len + n + 2 > sizeof c->rel) { c->bad = 1; pl_free(path); return; }
  if (c->over && !isdir && n > 4 && (st_ieq(name + n - 4, ".old") || st_ieq(name + n - 4, ".new"))) { pl_free(path); return; }
  if (len) st_cat(c->rel, sizeof c->rel, "\\");
  st_cat(c->rel, sizeof c->rel, name);
  if (isdir) {
    st_fmt(path, 600, "%s\\%s", c->base, c->rel);
    if (c->depth < 12) { c->depth++; pl_list(path, pack_one, c); c->depth--; }
    else c->bad = 1;
  } else {
    pl_file f;
    int newer = 0, got = 0;
    if (c->over) { st_fmt(path, 600, "%s\\%s", c->over, c->rel); newer = pl_exists(path); }
    if (!(c->only_new && newer)) {                    /* second round: only what the first did not have */
      if (!newer) st_fmt(path, 600, "%s\\%s", c->base, c->rel);
      f = pl_open(path, 0);
      size = f ? pl_size(f) : 0;
      for (i = 0; c->rel[i]; i++) if (c->rel[i] == '\\') c->rel[i] = '/';
      if (!f || zip_out_begin(c->z, c->rel)) c->bad = 1;
      for (sum = 0; !c->bad && (got = pl_read(f, c->buf, PACK_BUF)) > 0; sum += (u32)got) if (zip_out_data(c->z, c->buf, (u32)got)) c->bad = 1;
      if (c->bad || got < 0 || sum != size || zip_out_end(c->z)) c->bad = 1;
      for (i = 0; c->rel[i]; i++) if (c->rel[i] == '/') c->rel[i] = '\\';
      pl_close(f);
    }
  }
  c->rel[len] = 0;
  pl_free(path);
}

/* The published update leaves the pictures out, so a whole package is made of the installed app folder
 * with the staged files on top. Without any, it is an app folder as it is. */
int pack_app(const char *zip, const char *base, const char *over)
{
  zip_out z;
  pack_ctx *c = pl_alloc(sizeof *c);
  int rc = -1;
  if (c) c->buf = pl_alloc(PACK_BUF);
  if (c && c->buf && zip_out_open(&z, zip) == 0) {
    c->z = &z;
    c->base = base; c->over = over;
    rc = pl_list(c->base, pack_one, c);
    c->base = over; c->over = base; c->only_new = 1;
    if (!rc && over && pl_exists(over)) rc = pl_list(c->base, pack_one, c);
    if (zip_out_close(&z) || c->bad) rc = -1;
  }
  if (c) pl_free(c->buf);
  pl_free(c);
  if (rc) pl_delete(zip);
  return rc;
}

static void keep_one(void *vctx, const char *name, int isdir)
{
  char *a = pl_alloc(400), *b = pl_alloc(400);
  const char *const *dir = vctx;                      /* from, to */
  u32 n = st_len(name);
  if (a && b && !isdir && !st_ieq(name, "handover") && !st_istarts(name, "background-step") && !st_istarts(name, "notify-step") && !(n > 4 && st_ieq(name + n - 4, ".log"))) {
    st_fmt(a, 400, "%s\\%s", dir[0], name);
    st_fmt(b, 400, "%s\\%s", dir[1], name);
    if (!pl_exists(b) && pl_copy(a, b)) pl_log("arbiter: %s could not be copied", a);
  }
  pl_free(a); pl_free(b);
}

/* At the start of the service: should the data folder not have come through the swap, the settings are
 * put back. What is there is never overwritten. The safety marks of background.c and notify.c stay out: up to 1.3 the first came back here after
 * the new version had taken it away, and the next start took the update for a crash. */
void arbiter_restore(void)
{
  const char *dir[2];
  dir[0] = HANDOFF_DIR "\\keep"; dir[1] = g_st.data_dir;
  if (!pl_exists(dir[0])) return;
  pl_list(dir[0], keep_one, dir);
  pl_rmtree(dir[0]);
}

/* The staged update of the Store, through QtArbiter. On success this normally never returns: the unit
 * starts the new version. QtArbiter unpacks first, then stops the service, then copies the data folder and
 * swaps the files (read in the 3.2's QtArbiter.exe). It can only stop a service it started; one that the
 * Store started itself, after an update the old way, ends by itself once the unpacking is seen. If the
 * unit rolls back then, the update is still staged and the next start of the service puts it into place. */
int arbiter_install_self(const char *staged, u32 version)
{
  char zip[300];
  const char *dir[2];
  int rc;
  dir[0] = g_st.data_dir; dir[1] = HANDOFF_DIR "\\keep";
  zip_path(zip, sizeof zip, ST_STORE_ID);
  pl_rmtree(dir[1]);
  if (pl_mkdirs(HANDOFF_DIR "\\qta") || pl_mkdirs(dir[1]) || pack_app(zip, g_st.app_dir, staged)) { pl_log("arbiter: the Store's own package could not be made"); return ARB_REFUSED; }
  pl_list(dir[0], keep_one, dir);
  rc = arbiter_install(ST_STORE_ID, zip, version);
  if (rc == ARB_REFUSED) pl_rmtree(dir[1]);           /* nothing was swapped. At the next start it would bring back what was switched off, and so deleted, since */
  return rc;
}
