/* install.c - installing and removing apps.
 *
 * What the Store will and will not touch:
 *   - it writes an app only to <Qt root>\0x<PackageID>\ and the app's two icon
 *     files, and only for a PackageID that is free or that the Store itself
 *     installed earlier (recorded in installed.json);
 *   - anything else on the unit, including factory apps and apps put there by
 *     other tools, is never replaced or removed. The one exception is the very app
 *     that is to be installed (same ID, name and program), of which only the record is
 *     gone, as an earlier Homebrew was removed: it is taken over when the user said so,
 *     like an update, and its data stays;
 *   - another app that the Store installed under the same PackageID is replaced only
 *     when the user said so, and then nothing of it stays.
 * A package can also be a VBF on a USB stick (usb.c). Then the version it takes the place of is kept, and can be
 * gone back to (previous.c).
 * An app is handed to the unit's own app manager (arbiter.c). When that does not
 * take it, its files are moved into place here and it appears after a restart. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static struct { u32 repo, id, version; int replace, from; st_app app; char url[300]; } g_arg;    /* what the running job is about; app, url: with "from" */

void copy_icon(const char *appdir, const char *file, const char *kind, u32 id)
{
  char src[400], dst[300], dir[300];
  if (!file[0]) return;
  st_fmt(src, sizeof src, "%s\\%s", appdir, file);
  st_fmt(dir, sizeof dir, "%s\\%s", g_st.icon_root, kind);
  icon_path(dst, sizeof dst, kind, id);
  if (!pl_exists(src) || pl_mkdirs(dir) || pl_copy(src, dst)) pl_log("icon %s for 0x%08X was not written", kind, id);
}

/* The old version of an app is moved to <data>\tmp\old-0x<id> while the new one takes its place. If the power goes in
 * between, it is the only copy there is of the app: at the start of the service, what the new one lacks is moved back. And
 * before the next download, which empties that folder, as moving it back can fail too.
 * The app's data stays where it is; versions up to 1.6 moved it too, and an update of the Store can come in between.
 * "-other" after the ID: that was another app, whose data the new one must not get. All of it is moved. */
#define OLD_DIR "old-0x%08X%s"

static void old_one(void *ctx, const char *name, int isdir)
{
  char num[12], from[600], target[300], path[340];
  u32 id;
  if (!isdir || !st_starts(name, "old-0x") || st_len(name) < 14) return;
  st_copy(num, 11, name + 4);
  if (!st_parse_u32(num, &id)) return;
  app_root(target, sizeof target, id);
  st_fmt(path, sizeof path, "%s\\app", target);
  if (!pl_isdir(path)) {
    st_fmt(from, sizeof from, "%s\\tmp\\%s\\app", g_st.data_dir, name);
    if (!pl_isdir(from)) return;                      /* it never got here: there is nothing to put back */
    st_fmt(from, sizeof from, "%s\\data", target);
    if (pl_isdir(from)) st_fmt(from, sizeof from, "%s\\tmp\\%s\\app", g_st.data_dir, name);      /* the data never left */
    else {
      st_fmt(from, sizeof from, "%s\\tmp\\%s", g_st.data_dir, name);
      pl_rmtree(target);                              /* made for the new version, which did not get there */
      st_copy(path, sizeof path, target);
    }
    if (pl_rename(from, path)) { *(int *)ctx = -1; pl_log("0x%08X could not be moved back after a power cut", id); }
    else pl_log("0x%08X was being updated when the power went: the version before is back", id);
    return;
  }
  st_fmt(path, sizeof path, "%s\\data", target);
  if (name[14] || pl_exists(path)) return;
  st_fmt(from, sizeof from, "%s\\tmp\\%s\\data", g_st.data_dir, name);
  if (!pl_isdir(from)) return;
  if (pl_rename(from, path)) { *(int *)ctx = -1; pl_log("the data of 0x%08X could not be moved back after a power cut", id); }
  else pl_log("0x%08X was being updated when the power went: its data is back", id);
}

int install_back(void)
{
  char tmp[300];
  int rc = 0;
  data_path(tmp, sizeof tmp, "tmp");
  pl_list(tmp, old_one, &rc);
  return rc;
}

/* an app that is gone: its icons, its record, and that it starts with the car. Holds the lock on its own. */
static void forget(u32 id)
{
  char path[300], name[40];
  u32 i;
  for (i = 0; i < 2; i++) {                           /* a version that was moved aside must not come back (install_back) */
    st_fmt(name, sizeof name, "tmp\\" OLD_DIR, id, i ? "-other" : "");
    data_path(path, sizeof path, name); pl_rmtree(path);
  }
  icon_path(path, sizeof path, "APPICON", id); pl_delete(path);
  icon_path(path, sizeof path, "OTAICON", id); pl_delete(path);
  previous_drop(id);
  pl_lock();
  for (i = 0; i < g_st.ninst; i++) {
    if (g_st.inst[i].id != id) continue;
    for (; i + 1 < g_st.ninst; i++) g_st.inst[i] = g_st.inst[i + 1];
    g_st.ninst--;
    break;
  }
  save_installed();
  if (autostart_id() == id) autostart_set(0);
  pl_unlock();
}

#define NOT_OURS "An app with this ID is already on the unit and was not installed by the Store. It is left alone."

static const char *do_install(u32 job, const st_app *app, const char *repo_url, char *err, u32 errcap)
{
  char stage_app[320], aside[300], old[320], target[300], path[600], rel[300], tmp[300];
  const char *why;
  st_manifest there;
  pkg_info info;
  st_inst *rec;
  int updating, other = 0, lost = 0, live = 0, keep;  /* other: another app has the ID now, and makes room; lost: this one is there without a record; keep: it can be gone back to */
  st_inst was;

  if (app->id == ST_STORE_ID) return "The Store cannot replace itself. It is updated from its own update source.";
  if (!ihu_ok(app)) return g_st.ihu ? "Your IHU is not supported for this application. Nothing was installed."
                                    : "The version of this IHU could not be read, and this application is only for some versions. Nothing was installed.";
  app_root(target, sizeof target, app->id);
  updating = store_installed(app->id) != 0;
  if (pl_exists(target) && !updating) {
    lost = store_lost(app, &there);
    if (!lost) return NOT_OURS;
    if (!g_arg.replace) return "This app is already on the unit, but Homebrew has no record of it. Nothing was installed.";
  }

  pl_lock();
  rec = store_conflict(app, repo_url);
  if (rec) {
    other = 1;
    st_fmt(err, errcap, "This conflicts with an app that is installed: %s has the same ID. Nothing was installed.", rec->name);
    pl_log("0x%08X %s would replace another app, %s: %s", app->id, app->name, rec->name, g_arg.replace ? "the user wants that" : "refused");
  }
  pl_unlock();
  if (other && !g_arg.replace) return err;
  err[0] = 0;
  if (!updating && g_st.ninst >= ST_MAX_INSTALLED) return "Homebrew cannot keep track of more apps. Remove one first. Nothing was installed.";

  why = get_package(job, app, &info, err, errcap);
  if (why) return why;
  if (lost) {
    if (!st_ieq(info.view, there.view)) { pl_log("0x%08X on the unit runs %s, the package %s: another app", app->id, there.view, info.view); return NOT_OURS; }
    pl_log("0x%08X %s is on the unit without a record: the user wants it taken over", app->id, app->name);
    updating = 1;
  }
  data_path(tmp, sizeof tmp, "tmp");
  st_fmt(stage_app, sizeof stage_app, "%s\\stage\\app", tmp);
  why = service_check(stage_app, err, errcap);        /* by hand, what ends when it is opened may be tried; what ends at every start may not */
  if (why) return why;
  why = needs_check(stage_app, err, errcap);
  if (why) return why;
  memset(&was, 0, sizeof was);
  pl_lock();
  rec = store_installed(app->id);
  if (rec) was = *rec;
  pl_unlock();
  keep = (g_arg.from == FROM_USB || background_working()) && updating && !other && !lost;
  if (keep) {
    job_phase(job, PH_KEEPING, 0);
    if (previous_pack(app->id)) return "The installed version could not be kept to go back to (is the unit's storage full?). Nothing was changed.";
  }
  st_fmt(aside, sizeof aside, "%s\\" OLD_DIR, tmp, app->id, other ? "-other" : "");
  st_copy(old, sizeof old, aside);

  /* the other app goes only now that the new one is here and checked. When the unit does not remove it live, the
   * new one goes over it like an update, without its data. */
  if (other) {
    job_phase(job, PH_REMOVING, 0);
    if (!in_use(app->id) && arbiter_remove(app->id) == ARB_DONE) { forget(app->id); updating = 0; }     /* one that is open the unit would refuse, after 20 s */
  }

  /* 4a. the unit's own app manager does it, and the app is there at once */
  job_phase(job, PH_HANDOVER, 0);
  st_fmt(path, sizeof path, "%s\\package.zip", tmp);
  switch (arbiter_install(app->id, path, info.version_code)) {
    case ARB_DONE: live = 1; break;
    case ARB_STUCK:
      if (keep) previous_commit(app->id, was.name, was.version, was.version_code, was.repo);
      return INSTALL_STUCK " Restart the unit, then look again.";
  }
  pl_delete(path);
  st_fmt(path, sizeof path, "%s\\app", target);
  if (live) {
    st_fmt(rel, sizeof rel, "%s\\data", target);
    if (other) pl_rmtree(rel);
    pl_mkdirs(rel);
    goto placed;
  }

  /* 4b. or it is moved into place and appears after a restart; on an update the app's data folder is not touched */
  job_phase(job, PH_INSTALLING, 0);
  st_copy(rel, sizeof rel, other ? target : path);    /* what makes room, and where it goes */
  if (!other) st_fmt(old + st_len(old), sizeof old - st_len(old), "\\app");
  if (updating && pl_exists(rel) && ((!other && pl_mkdirs(aside)) || pl_rename(rel, old))) {
    previous_unpack(app->id);
    return "The installed version could not be moved aside. If the app is open, restart the unit and try again.";
  }
  if (pl_mkdirs(target) || pl_rename(stage_app, path)) {
    if (!updating || other) pl_rmtree(target);
    previous_unpack(app->id);
    if (updating && pl_exists(old) && pl_rename(old, rel)) {
      pl_log("0x%08X could not be moved back, its version before is in %s", app->id, old);
      return "The app could not be moved into place, and the version before could not be put back yet. Restart the unit, then look again.";
    }
    return other && !updating ? "The app could not be moved into place. The one that had its ID is removed." : "The app could not be moved into place. Nothing was changed.";
  }
  st_fmt(rel, sizeof rel, "%s\\data", target);
  pl_mkdirs(rel);
  pl_rmtree(aside);
placed:
  if (other) forget(app->id);                         /* what is still known of it */
  if (keep) previous_commit(app->id, was.name, was.version, was.version_code, was.repo);
  else previous_drop(app->id);                        /* older versions are in the repository; and this may be the one that was kept */
  copy_icon(path, info.icon, "APPICON", app->id);
  copy_icon(path, info.icon_ota, "OTAICON", app->id);

  /* 5. remember that this app is ours */
  pl_lock();
  rec = store_installed(app->id);
  if (!rec && g_st.ninst < ST_MAX_INSTALLED) { rec = &g_st.inst[g_st.ninst++]; }
  if (rec) {
    memset(rec, 0, sizeof *rec);
    rec->id = app->id;
    rec->version_code = app->version_code;
    /* one app stays one app: a VBF does not say which repository updates it */
    if (keep && g_arg.from) repo_url = was.repo;
    st_copy(rec->name, sizeof rec->name, keep && g_arg.from ? was.name : app->name);
    st_copy(rec->version, sizeof rec->version, app->version);
    st_copy(rec->repo, sizeof rec->repo, repo_url);
    save_installed();
  }
  g_st.job.live = live;
  if (!live) g_st.restart_needed = 1;
  pl_unlock();
  data_path(tmp, sizeof tmp, "tmp");
  pl_rmtree(tmp);
  pl_mkdirs(tmp);
  pl_log("installed 0x%08X %s %s (%u files, %u bytes), %s", app->id, app->name, app->version, info.files, info.total, live ? "ready now" : "after a restart");
  return 0;
}

/* installs what g_arg says; 0, or why not, which may be in err */
static const char *install_arg(u32 job, char *err, u32 errcap)
{
  st_app *app = pl_alloc(sizeof *app);
  char *repo_url = pl_alloc(300);
  const char *res = "Out of memory.";
  u32 i;
  int found = 0, from, same = 0, update = 0;
  pl_lock(); from = g_arg.from; pl_unlock();
  if (!from) net_begin();
  if (app && repo_url) {
    pl_lock();
    if (from) { *app = g_arg.app; st_copy(repo_url, 300, g_arg.url); found = 1; }
    else {
    for (i = 0; i < g_st.napps; i++) {
      if (g_st.apps[i].repo == g_arg.repo && g_st.apps[i].id == g_arg.id) { *app = g_st.apps[i]; found = 1; break; }
    }
    if (found && g_arg.version && g_arg.version != app->version_code) {     /* going back to an older one */
      for (i = 0, found = 0; i < g_st.nold && !found; i++)
        if (g_st.old[i].repo == g_arg.repo && g_st.old[i].id == g_arg.id && g_st.old[i].version_code == g_arg.version) { *app = g_st.old[i]; found = 1; }
    }
    if (found) {
      st_inst *s = store_installed(app->id);
      st_copy(repo_url, 300, g_st.repos[app->repo].url);
      same = s && !store_conflict(app, repo_url);
      update = same && app->version_code > s->version_code;
    }
    }
    pl_unlock();
    if (found) job_app(job, app->name);
    if (found && !from) notify_loading(app, same);
    res = found ? do_install(job, app, repo_url, err, errcap) : "That app is no longer in the repository list. Refresh and try again.";
    if (found && !from) notify_loaded(app, same, update, !res ? 1 : st_eq(res, JOB_CANCELLED) ? -1 : 0);
  }
  if (!from) net_end();
  pl_free(app); pl_free(repo_url);
  return res;
}

static void install_thread(void *arg)
{
  char err[256];
  u32 job = (u32)(size_t)arg;
  job_end(job, install_arg(job, err, sizeof err));
}

const char *install_listed(u32 job, u32 repo, u32 id, char *err, u32 errcap)
{
  pl_lock();
  g_arg.repo = repo; g_arg.id = id; g_arg.version = 0; g_arg.replace = 0; g_arg.from = 0;
  pl_unlock();
  return install_arg(job, err, errcap);
}

int store_start_install(u32 repo, u32 id, u32 version, int replace)
{
  int rc;
  pl_lock();                                          /* the thread reads what it is about after this */
  rc = job_start(JOB_INSTALL, install_thread);
  if (!rc) { g_arg.repo = repo; g_arg.id = id; g_arg.version = version; g_arg.replace = replace; g_arg.from = 0; }
  pl_unlock();
  return rc;
}

/* the same with a file: app->url is its path */
int store_start_install_from(const st_app *app, const char *repo, int from, int replace)
{
  int rc;
  pl_lock();
  rc = job_start(JOB_INSTALL, install_thread);
  if (!rc) { g_arg.app = *app; g_arg.id = app->id; g_arg.replace = replace; g_arg.from = from; st_copy(g_arg.url, sizeof g_arg.url, repo); }
  pl_unlock();
  return rc;
}

/* ---- uninstall ------------------------------------------------------------------------ */

const char *uninstall_one(u32 job, u32 id)
{
  char target[300];
  int live;
  st_inst *rec;
  pl_lock();
  rec = store_installed(id);
  if (rec) job_app(job, rec->name);
  pl_unlock();
  if (!rec || id == ST_STORE_ID) return "Only apps installed by the Store can be removed here.";
  job_phase(job, PH_REMOVING, 0);
  app_root(target, sizeof target, id);
  live = arbiter_remove(id) == ARB_DONE;              /* the unit's app manager first: gone from the menu at once */
  if (!live && in_use(id)) return IN_USE;             /* it was opened meanwhile: its files are not taken away under it */
  if (!live && pl_rmtree(target)) return "Some files could not be removed. If the app is open, restart the unit and try again.";
  forget(id);
  pl_lock();
  g_st.job.live = live;                               /* no other job can have taken the place of a removal */
  if (!live) g_st.restart_needed = 1;
  pl_unlock();
  pl_log("removed 0x%08X, %s", id, live ? "gone now" : "gone from the menu after a restart");
  return 0;
}

static void uninstall_thread(void *arg)
{
  u32 job = (u32)(size_t)arg, id;
  pl_lock(); id = g_arg.id; pl_unlock();
  job_end(job, uninstall_one(job, id));
}

int store_start_uninstall(u32 id)
{
  int rc;
  pl_lock();
  rc = job_start(JOB_UNINSTALL, uninstall_thread);
  if (!rc) g_arg.id = id;
  pl_unlock();
  return rc;
}
