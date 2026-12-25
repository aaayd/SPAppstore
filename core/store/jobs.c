/* jobs.c - one job at a time, and what it is doing.
 *
 * A job that needs no network ("offline": removing an app, installing from a USB stick) does not wait for a
 * refresh: without a connection a refresh hangs in timeouts for minutes and is tried again and again. The job
 * takes its place, and the refresh goes on unseen (its number is no longer that of the job shown).
 * The network has one user at a time, so the next job that needs it waits for that. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

static u32 g_shown;                                   /* number of the job g_st.job is about */
static int g_net_used;

u32 job_begin(const char *kind, const char *app, int offline)
{
  u32 job;
  pl_lock();
  if (g_st.job.running && !(offline && st_eq(g_st.job.kind, "refresh"))) { pl_unlock(); return 0; }
  memset(&g_st.job, 0, sizeof g_st.job);
  st_copy(g_st.job.kind, sizeof g_st.job.kind, kind);
  st_copy(g_st.job.app, sizeof g_st.job.app, app);
  st_copy(g_st.job.phase, sizeof g_st.job.phase, "starting");
  g_st.job.running = 1;
  if (!++g_shown) g_shown = 1;
  job = g_shown;
  pl_log("job %u: %s", job, kind);
  pl_unlock();
  return job;
}

int job_start(const char *kind, void (*thread)(void *), int offline)
{
  u32 job = job_begin(kind, "", offline);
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
  for (;;) {
    int mine;
    pl_lock();
    mine = !g_net_used;
    g_net_used = 1;
    pl_unlock();
    if (mine) return;
    pl_sleep(100);
  }
}

void net_end(void)
{
  permit_release();
  pl_lock();
  g_net_used = 0;
  pl_unlock();
}
