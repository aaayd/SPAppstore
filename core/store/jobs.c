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
  if (g_st.job.running && st_eq(g_st.job.kind, "refresh")) {
    pl_log("job %u: stopped for something else", g_shown);
    if (!++g_shown) g_shown = 1;
    g_st.job.running = 0;
    st_copy(g_st.job.phase, sizeof g_st.job.phase, "done");
  }
  busy = g_st.job.running;
  pl_unlock();
  return busy;
}

int job_waits(void) { int b; pl_lock(); b = g_st.job.running; pl_unlock(); return b; }

u32 job_begin(const char *kind, const char *app)
{
  u32 job;
  pl_lock();
  if (st_eq(kind, "refresh") ? g_st.job.running : job_busy()) { pl_unlock(); return 0; }
  memset(&g_st.job, 0, sizeof g_st.job);
  st_copy(g_st.job.kind, sizeof g_st.job.kind, kind);
  st_copy(g_st.job.app, sizeof g_st.job.app, app);
  st_copy(g_st.job.phase, sizeof g_st.job.phase, "starting");
  g_st.job.running = 1;
  g_cancel = 0;
  if (!++g_shown) g_shown = 1;
  job = g_shown;
  pl_log("job %u: %s", job, kind);
  pl_unlock();
  return job;
}

int job_start(const char *kind, void (*thread)(void *))
{
  u32 job = job_begin(kind, "");
  if (!job) return -1;
  if (pl_thread(thread, (void *)(size_t)job)) { job_end(job, "Could not start the job."); return -1; }
  return 0;
}

void job_phase(u32 job, const char *phase, u32 total)
{
  pl_lock();
  if (job == g_shown) {
    st_copy(g_st.job.phase, sizeof g_st.job.phase, phase);
    g_st.job.done = 0;
    g_st.job.total = total;
  }
  pl_unlock();
  pl_log("job %u: %s", job, phase);
  if (g_st.slow) pl_sleep(900);
}

/* Only until all of it is downloaded: half an app must never be left on the unit */
int job_may_cancel(void)
{
  return g_st.job.running && !g_cancel && (st_eq(g_st.job.kind, "update") || st_eq(g_st.job.kind, "install") || st_eq(g_st.job.kind, "selfupdate")) &&
         (st_eq(g_st.job.phase, "starting") || st_eq(g_st.job.phase, "downloading"));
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

int job_past(u32 job, const char *phase)
{
  int go;
  pl_lock();
  go = !g_cancel;
  if (go && job == g_shown) st_copy(g_st.job.phase, sizeof g_st.job.phase, phase);      /* nobody can call it off in between */
  pl_unlock();
  if (go) job_phase(job, phase, 0);
  return go;
}

void job_next(const char *app)
{
  g_cancel = 0;
  g_st.job.live = 0;
  g_st.job.done = g_st.job.total = 0;
  st_copy(g_st.job.phase, sizeof g_st.job.phase, "starting");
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
  pl_lock();
  if (job == g_shown) {
    st_copy(g_st.job.error, sizeof g_st.job.error, error ? error : "");
    st_copy(g_st.job.phase, sizeof g_st.job.phase, error ? "failed" : "done");
    g_st.job.running = 0;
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
