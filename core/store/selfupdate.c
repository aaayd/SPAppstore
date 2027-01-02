/* selfupdate.c - another version of the Store itself: downloaded, from a USB stick, or the one that was kept. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

/* Gets and checks the other Store exactly like any app, then leaves it in
 * <data>\update for the next service process to put into place (update.c).
 * The installed files are not touched here. */
static u32 g_version;                                 /* the number of the older one asked for; 0: the newest */
static int g_from;                                    /* or FROM_USB, FROM_KEPT: it is this one */
static st_app g_app;

static const char *do_selfupdate(u32 job, const st_app *app, char *err, u32 errcap)
{
  char stage_app[320], dir[300], path[400];
  const char *why;
  pkg_info info;

  data_path(dir, sizeof dir, "update");
  why = get_package(job, app, &info, err, errcap);
  if (why) return why;
  data_path(path, sizeof path, "tmp");
  st_fmt(stage_app, sizeof stage_app, "%s\\stage\\app", path);
  if (g_from ? info.version_code == ST_VERSION_CODE && !g_st.back : g_version ? info.version_code != g_version : info.version_code <= ST_VERSION_CODE)
    return g_from ? "This is the version that is installed already. Nothing was changed." : g_version ? "The package is not the version the repository lists. Nothing was changed." : "That is not a newer version of the Store. Nothing was changed.";
  st_fmt(path, sizeof path, "%s\\" ST_SVC_EXE, stage_app);
  if (!pl_exists(path)) return "The update does not contain the Store's service. Nothing was changed.";
  why = service_check(stage_app, err, errcap);
  if (why) return why;
  st_fmt(path, sizeof path, "%s\\qml\\main.qml", stage_app);
  if (!pl_exists(path)) return "The update does not contain the Store's screen. Nothing was changed.";
  if (g_from != FROM_KEPT) {                          /* the installed one can be gone back to */
    job_phase(job, PH_KEEPING, 0);
    if (previous_pack(ST_STORE_ID) || previous_commit(ST_STORE_ID, "Homebrew", ST_VERSION, ST_VERSION_CODE, "")) return "The installed version could not be kept to go back to (is the unit's storage full?). Nothing was changed.";
  }
  job_phase(job, PH_INSTALLING, 0);
  st_fmt(path, sizeof path, "%s\\app", dir);
  pl_rmtree(dir);                                     /* an older one. Only now: of one that is in place but for a file in use, this is the rest */
  if (pl_mkdirs(dir) || pl_rename(stage_app, path)) { pl_rmtree(dir); return "The update could not be stored. Nothing was changed."; }
  st_fmt(path, sizeof path, "%s\\older", dir);          /* lets update.c and the screen's program put an older one in place */
  if ((g_version || g_st.back || info.version_code < ST_VERSION_CODE) && pl_write_all(path, app->version, st_len(app->version))) { pl_rmtree(dir); return "The version could not be stored. Nothing was changed."; }
  st_fmt(path, sizeof path, "%s\\ready", dir);          /* written last: only a complete, checked update is ever used */
  if (pl_write_all(path, app->version, st_len(app->version))) { pl_rmtree(dir); return "The update could not be stored. Nothing was changed."; }
  boot_sync();
  if (g_from != FROM_KEPT) trial_begin(info.version_code);
  pl_log("Store update %s is ready (%u files); the service starts again to use it", app->version, info.files);
  return 0;
}

static void selfupdate_thread(void *arg)
{
  st_app *app = pl_alloc(sizeof *app);
  char *err = pl_alloc(256);
  const char *res = "Out of memory.";
  u32 job = (u32)(size_t)arg, i;
  int from;
  pl_lock(); from = g_from; pl_unlock();
  if (!from) net_begin();
  if (app && err) {
    pl_lock();
    if (from) *app = g_app;
    else if (!g_version) *app = g_st.update;
    else for (i = 0; i < g_st.nold; i++) if (g_st.old[i].repo == ST_REPO_SELF && g_st.old[i].version_code == g_version) *app = g_st.old[i];
    pl_unlock();
    job_app(job, "Homebrew");
    if (g_version && app->id && !ihu_made_for(app)) res = "That version is not made for this IHU. Nothing was changed.";
    else if (!from && app->version_code > ST_VERSION_CODE) { notify_self(app->version); res = do_selfupdate(job, app, err, 256); notify_self(0); }
    else res = app->id ? do_selfupdate(job, app, err, 256) : g_version ? "That version is not listed any more. Refresh and try again." : "No newer version of the Store is known. Refresh and try again.";
  }
  if (!res) { notify_settle(); background_handover(); }
  if (!res) {                                         /* the unit's app manager first; it ends this service when it takes it */
    char staged[300];
    int rc;
    data_path(staged, sizeof staged, "tmp\\package.zip"); pl_delete(staged);
    data_path(staged, sizeof staged, "update\\app\\ManifestFile.ini");
    rc = (int)store_manifest_version(staged);
    data_path(staged, sizeof staged, "update\\app");
    job_phase(job, PH_HANDOVER, 0);
    pl_sleep(1500);                                   /* time for the screen to say so */
    if (arbiter_install_self(staged, (u32)rc) == ARB_STUCK) res = "The unit started the update and has not finished. Restart the unit.";
  }
  if (!res) {
    pl_lock();
    memset(&g_st.update, 0, sizeof g_st.update);
    g_st.relaunch = 1;
    pl_unlock();
  }
  if (res) notify_go_on();
  if (!from) net_end();
  job_end(job, res);
  if (!res) { pl_sleep(1500); g_st.quit = 1; }        /* time for the screen to read the result */
  pl_free(app); pl_free(err);
}

/* An update that went in the old way leaves the old screen running until the unit starts again. So the new
 * service hands the whole Store to the unit's app manager, which closes both programs and starts the new
 * ones. Tried once for each version; if the unit does not take it, the restart is still asked for. */
static void finish_thread(void *arg)
{
  char staged[300];
  u32 job = 0, i;
  int rc;
  (void)arg;
  pl_sleep(3000);                                     /* the screen sees the new version first */
  for (i = 0; i < 90 && !(job = job_begin(JOB_SELFUPDATE, "Homebrew")); i++) pl_sleep(1000);
  if (!job) return;
  job_phase(job, PH_HANDOVER, 0);
  notify_settle();
  background_handover();
  pl_sleep(2500);
  data_path(staged, sizeof staged, "update\\app");    /* there while a file in use waits; else all is in place */
  rc = arbiter_install_self(staged, ST_VERSION_CODE);
  notify_go_on();
  job_end(job, rc == ARB_STUCK ? "The unit started the update and has not finished. Restart the unit." : 0);
}

void store_finish_update(void)
{
  char path[300], *seen;
  u32 size = 0;
  int again;
  if (!g_st.update_finish) return;
  data_path(path, sizeof path, "finish-tried");
  seen = pl_read_all(path, &size, 32);
  again = seen && st_eq(seen, ST_VERSION);
  pl_free(seen);
  if (again || pl_write_all(path, ST_VERSION, st_len(ST_VERSION))) return;
  pl_thread(finish_thread, 0);
}

int store_start_selfupdate(u32 version)
{
  int rc;
  pl_lock();                                          /* the thread reads the number after this */
  rc = job_start(JOB_SELFUPDATE, selfupdate_thread);
  if (!rc) { g_version = version; g_from = 0; }
  pl_unlock();
  return rc;
}

/* the same with a file: app->url is its path */
int store_start_selfupdate_from(const st_app *app, int from)
{
  int rc;
  pl_lock();
  rc = job_start(JOB_SELFUPDATE, selfupdate_thread);
  if (!rc) { g_app = *app; g_version = 0; g_from = from; }
  pl_unlock();
  return rc;
}
