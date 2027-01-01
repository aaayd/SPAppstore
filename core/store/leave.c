/* leave.c - Homebrew removes itself from the unit, for example before the car is sold.
 *
 * QtArbiter does it, with the request that removes any other app (arbiter.c). It moves the whole folder of the app aside,
 * and gives up when a program still runs from there. It stops the screen, but only a service that the unit started itself:
 * one that the Store started ends right after the request was taken. So nobody is left to look how it went. Should the
 * unit not do it, Homebrew is still there. A file in its data folder then tells the next service, and the user is told.
 *
 * Only while no app that the Store installed is left: its record of them goes with the Store. The reset removes those
 * first, one by one, each as if the user had asked for it. Every app is off the record as soon as it is gone, so a reset that
 * is cut short, by the power for example, leaves a Store that knows what is still there, and it can be asked for again.
 * If one app cannot be removed the Store stays: without it nobody could remove that app any more.
 * What stays: the logs of this last run in \HDD3\homebrew\logs, which are open until the end, and the version that the unit's
 * software download keeps for the part number of the VBF. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define WAIT_MS 20000u                                /* as arbiter_remove: after this it was refused */
static int g_stayed;                                  /* the unit was asked, and Homebrew is still there */

static void asked_path(char *out, u32 cap) { data_path(out, cap, "leaving"); }

/* at the start of the service */
void leave_load(void)
{
  char path[300];
  asked_path(path, sizeof path);
  g_stayed = pl_exists(path);
  if (g_stayed) pl_log("leave: the unit was asked to remove Homebrew and did not");
  pl_delete(path);
}

int leave_stayed(void) { return g_stayed; }

/* neither may start the service again */
static const char *starts_off(void)
{
  background_set(0);
  return autostart_set(0) ? "Homebrew could not be kept from starting with the car. Nothing was removed." : 0;
}

static void leave_thread(void *arg)
{
  static const char *const KIND[2] = { "APPICON", "OTAICON" };
  char path[300], icon[300], folder[300], id[16];
  u32 job = (u32)(size_t)arg, t0, i;
  job_app(job, "Homebrew");
  job_phase(job, PH_REMOVING, 0);
  st_fmt(id, sizeof id, "0x%08X", ST_STORE_ID);
  app_root(folder, sizeof folder, ST_STORE_ID);
  asked_path(path, sizeof path);
  if (pl_write_all(path, "1", 1)) { job_end(job, "The unit's storage cannot be written to. Nothing was changed."); return; }
  /* These first: once the request is taken the unit may end this process at any moment. Should Homebrew stay, own_icons
   * puts the icons back; what was kept to go back to is gone then, and nothing else. */
  previous_drop(ST_STORE_ID);
  for (i = 0; i < 2; i++) { icon_path(icon, sizeof icon, KIND[i], ST_STORE_ID); pl_delete(icon); }
  if (pl_rmtree(HANDOFF_DIR)) pl_log("leave: not all of " HANDOFF_DIR " could be deleted");
  if (pl_notify_install(2, id, "")) {
    pl_delete(path);
    own_icons();
    job_end(job, "The unit did not take the request, so Homebrew is still here. Restart the unit and try again.");
    return;
  }
  pl_log("leave: the unit was asked to remove Homebrew");
  if (!g_st.unit_started) {
    pl_log("leave: this service was not started by the unit; it ends now so that its files are free");
    pl_exit();
  }
  for (t0 = pl_ticks(); pl_ticks() - t0 < WAIT_MS; pl_sleep(100)) if (!pl_exists(folder)) pl_exit();
  pl_delete(path);
  own_icons();
  job_end(job, "The unit did not remove Homebrew. Restart the unit and try again.");
}

/* 0, or why not */
const char *leave_start(void)
{
  const char *why = 0;
  pl_lock();
  if (g_st.ninst) why = "Uninstall the apps that Homebrew installed first.";
  else if (g_st.update_pending) why = "An update of Homebrew is not finished yet. Restart the unit first.";
  else if (job_busy()) why = "Wait for the current job to finish.";
  pl_unlock();
  if (why) return why;
  if ((why = starts_off()) != 0) return why;
  g_stayed = 0;
  return job_start(JOB_LEAVE, leave_thread) ? "Another job is running." : 0;
}

static u32 first_app(void) { u32 id; pl_lock(); id = g_st.ninst ? g_st.inst[0].id : 0; pl_unlock(); return id; }

static void reset_thread(void *arg)
{
  u32 job = (u32)(size_t)arg, id, n = 0;
  const char *why;
  for (; (id = first_app()) != 0; n++) {
    if ((why = uninstall_one(job, id)) == 0) continue;
    pl_log("reset: 0x%08X stays, and so does Homebrew: %s", id, why);
    job_end(job, "Not every app could be removed, so Homebrew is still here too. Restart the unit and try again.");
    return;
  }
  pl_log("reset: %u apps removed", n);
  job_app(job, "Homebrew");
  if (starts_off()) { job_end(job, "The apps are gone, but Homebrew could not be kept from starting with the car. Restart the unit and try again."); return; }
  logs_clear();
  leave_thread(arg);
}

/* 0, or why not */
const char *reset_start(void)
{
  const char *why = 0;
  u32 i;
  in_use(0);                                          /* looks anew at all of them */
  pl_lock();
  for (i = 0; i < g_st.ninst; i++) if (g_st.inst[i].used) why = "An app is still open. Apps, then Manage shows which one. Close it first. Nothing was removed.";
  if (why) ;
  else if (g_st.update_pending) why = "An update of Homebrew is not finished yet. Restart the unit first.";
  else if (job_busy()) why = "Wait for the current job to finish.";
  pl_unlock();
  if (why) return why;
  g_stayed = 0;
  return job_start(JOB_RESET, reset_thread) ? "Another job is running." : 0;
}
