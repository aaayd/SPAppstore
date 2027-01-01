/* jobs.c - one job at a time, and what it is doing.
 *
 * Nothing waits for a refresh, which can take a while without a connection: any other job, and any change to the
 * list of repositories, takes its place. Its number is then no longer that of the job shown, by which it knows
 * that it has to stop (job_stopped); nothing it read is used. The network has one user at a time, so a job that
 * needs it waits for the moment that takes. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

static u32 g_shown;                                   /* number of the job g_st.job is about */
static int g_net_used, g_net_wanted;
static volatile int g_cancel;                         /* written under the lock */
/* as the screen knows them (Store.qml, Phases.js), in the order of the enums in store.h */
static const char *const KINDS[JOB_KINDS] = { "", "refresh", "install", "uninstall", "update", "selfupdate", "leave", "reset", "test" };
static const char *const PHASES[PHASE_COUNT] = { "", "starting", "downloading", "reading", "verifying", "keeping", "unpacking", "checking the programs", "installing", "handing over", "removing", "checking for updates", "looking for branches", "allowing internet access", "done", "failed" };
const char *job_kind_name(int kind) { return KINDS[kind]; }
const char *job_phase_name(int phase) { return PHASES[phase]; }
const char JOB_CANCELLED[] = "Cancelled. Nothing was changed.";

int job_stopped(u32 job)
{
  int gone;
  pl_lock(); gone = job != g_shown; pl_unlock();
  return gone;
}

int job_busy(void)
{
  int busy;
  pl_lock();
  if (g_st.job.running && g_st.job.kind == JOB_REFRESH) {
    pl_log("job %u: stopped for something else", g_shown);
    if (!++g_shown) g_shown = 1;
    g_st.job.running = 0;
    g_st.job.phase = PH_DONE;
  }
  busy = g_st.job.running;
  pl_unlock();
  return busy;
}

int job_other(void) { int b; pl_lock(); b = g_st.job.running && g_st.job.kind != JOB_REFRESH; pl_unlock(); return b; }
int job_waits(void) { int b; pl_lock(); b = g_st.job.running; pl_unlock(); return b; }

u32 job_begin(int kind, const char *app)
{
  u32 job;
  pl_lock();
  if (kind == JOB_REFRESH ? g_st.job.running : job_busy()) { pl_unlock(); return 0; }
  memset(&g_st.job, 0, sizeof g_st.job);
  g_st.job.kind = kind;
  st_copy(g_st.job.app, sizeof g_st.job.app, app);
  g_st.job.phase = PH_STARTING;
  g_st.job.running = 1;
  g_cancel = 0;
  if (!++g_shown) g_shown = 1;
  job = g_shown;
  pl_log("job %u: %s", job, job_kind_name(kind));
  pl_unlock();
  return job;
}

int job_start(int kind, void (*thread)(void *))
{
  u32 job = job_begin(kind, "");
  if (!job) return -1;
  if (pl_thread(thread, (void *)(size_t)job)) { job_end(job, "Could not start the job."); return -1; }
  return 0;
}

void job_phase(u32 job, int phase, u32 total)
{
  pl_lock();
  if (job == g_shown) {
    g_st.job.phase = phase;
    g_st.job.done = 0;
    g_st.job.total = total;
  }
  pl_unlock();
  pl_log("job %u: %s", job, job_phase_name(phase));
  if (g_st.slow) pl_sleep(900);
}

/* Only until all of it is downloaded: half an app must never be left on the unit */
int job_may_cancel(void)
{
  return g_st.job.running && !g_cancel && (g_st.job.kind == JOB_UPDATE || g_st.job.kind == JOB_INSTALL || g_st.job.kind == JOB_SELFUPDATE) &&
         (g_st.job.phase == PH_STARTING || g_st.job.phase == PH_DOWNLOADING);
}

int job_cancel(void)
{
  int may;
  pl_lock();
  may = job_may_cancel();
  if (may) { g_cancel = 1; pl_log("job %u: %s is not wanted any more", g_shown, g_st.job.app); }
  pl_unlock();
  return may;
}

int job_cancelled(void) { return g_cancel; }

int job_past(u32 job, int phase)
{
  int go;
  pl_lock();
  go = !g_cancel;
  if (go && job == g_shown) g_st.job.phase = phase;      /* nobody can call it off in between */
  pl_unlock();
  if (go) job_phase(job, phase, 0);
  return go;
}

void job_next(const char *app)
{
  g_cancel = 0;
  g_st.job.live = 0;
  g_st.job.done = g_st.job.total = 0;
  g_st.job.phase = PH_STARTING;
  st_copy(g_st.job.app, sizeof g_st.job.app, app);
}

void job_app(u32 job, const char *app)
{
  pl_lock();
  if (job == g_shown) st_copy(g_st.job.app, sizeof g_st.job.app, app);
  pl_unlock();
}

void job_done(u32 job, u32 bytes)
{
  pl_lock();
  if (job == g_shown) g_st.job.done = bytes;
  pl_unlock();
}

void job_end(u32 job, const char *error)
{
  u32 i;
  pl_lock();
  if (job == g_shown) {
    st_copy(g_st.job.error, sizeof g_st.job.error, error ? error : "");
    g_st.job.phase = error ? PH_FAILED : PH_DONE;
    g_st.job.running = 0;
    for (i = 0; i < g_st.napps; i++) g_st.apps[i].folder = 0;      /* it may have come or gone: look again */
  }
  pl_unlock();
  pl_log("job %u %s %s", job, error ? "failed:" : "finished", error ? error : "");
}

void net_begin(void)
{
  int waiting = 0;
  for (;;) {
    int mine;
    pl_lock();
    mine = !g_net_used;
    g_net_used = 1;
    if (mine == waiting) { g_net_wanted += waiting ? -1 : 1; waiting = !waiting; }
    pl_unlock();
    if (mine) return;
    pl_sleep(100);
  }
}

int net_wanted(void) { int b; pl_lock(); b = g_net_wanted > 0; pl_unlock(); return b; }

void net_end(void)
{
  http_close();
  permit_release();
  pl_lock();
  g_net_used = 0;
  pl_unlock();
}
