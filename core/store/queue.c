/* queue.c - installs and updates apps one after the other, while the screen can be used for other things.
 *
 * One job ("update") does them all. An app can be added while it runs. One that fails does not keep the others from being
 * done, unless they would fail too: without a connection, or when the unit's app manager hangs. The list stays after
 * the end, for the screen to say how it went, until the next one begins. It takes no other app's place: that is
 * asked about each time, and goes the usual way (install.c). */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define MOST 64

enum { WAITS, RUNS, DONE, FAILED, SKIPPED, CANCELLED };
static const char *const STATES[] = { "waiting", "running", "done", "failed", "skipped", "cancelled" };

typedef struct { u32 repo, id, code; int state, live, update, own; char name[64], error[200]; } entry;
static entry g_queue[MOST];                           /* these two under the lock */
static u32 g_n;

static void skip_rest(void)
{
  u32 i;
  for (i = 0; i < g_n; i++) if (g_queue[i].state == WAITS) g_queue[i].state = SKIPPED;
}

static void queue_thread(void *arg)
{
  u32 job = (u32)(size_t)arg, i, repo, id, code;
  int own;
  char err[256];
  const char *why;
  for (;;) {
    pl_lock();
    for (i = 0; i < g_n && g_queue[i].state != WAITS; i++) {}
    if (i == g_n) {
      job_end(job, 0);                                /* with the lock held: what comes now begins a new list */
      pl_unlock();
      return;
    }
    g_queue[i].state = RUNS;
    repo = g_queue[i].repo; id = g_queue[i].id; code = g_queue[i].code; own = g_queue[i].own;
    job_next(g_queue[i].name);
    pl_unlock();
    job_phase(job, PH_STARTING, 0);
    why = own ? background_before(id, code, g_queue[i].name) : 0;      /* the name does not change while it runs */
    if (!why) why = install_listed(job, repo, id, err, sizeof err);
    if (own) background_after(id, code, why);
    pl_lock();
    g_queue[i].state = !why ? DONE : st_eq(why, JOB_CANCELLED) ? CANCELLED : FAILED;
    g_queue[i].live = g_st.job.live;
    st_copy(g_queue[i].error, sizeof g_queue[i].error, g_queue[i].state == FAILED ? why : "");
    pl_log("queue: %u of %u, 0x%08X: %s", i + 1, g_n, id, why ? why : "done");
    if (why && (http_unreachable(why) || st_starts(why, INSTALL_STUCK))) skip_rest();
    pl_unlock();
  }
}

/* the number at *p, which goes on to the character after it */
static int number(const char **p, char end, u32 *out)
{
  char t[16];
  u32 n = 0;
  while (**p && **p != end && **p != ',') { if (n + 1 >= sizeof t) return 0; t[n++] = *(*p)++; }
  t[n] = 0;
  return n && st_parse_u32(t, out);
}

const char *queue_add(const char *list, int own)
{
  static entry more[MOST];                            /* under the lock, too */
  const char *p = list, *why = 0;
  u32 n = 0, i, k;
  int running;
  pl_lock();
  running = g_st.job.running && g_st.job.kind == JOB_UPDATE;
  while (!why) {
    entry *e = &more[n];
    if (n == MOST) { why = "Those are too many at once."; break; }
    memset(e, 0, sizeof *e);
    if (!number(&p, ':', &e->repo) || *p++ != ':' || !number(&p, ',', &e->id)) { why = "No app given."; break; }
    for (i = 0; i < g_st.napps && (g_st.apps[i].repo != e->repo || g_st.apps[i].id != e->id); i++) {}
    if (i == g_st.napps) { why = "That app is no longer in the repository list. Refresh and try again."; break; }
    st_copy(e->name, sizeof e->name, g_st.apps[i].name);
    e->code = g_st.apps[i].version_code;
    e->update = store_installed(e->id) != 0;
    e->own = own;
    for (k = 0; k < n && more[k].id != e->id; k++) {}
    if (k == n && running) for (i = 0; i < g_n; i++) if (g_queue[i].id == e->id && g_queue[i].state <= RUNS) k = MOST;      /* it is on its way already */
    if (k == n) n++;
    if (!*p) break;
    p++;
  }
  if (!why && running && g_n + n > MOST) why = "Those are too many at once.";
  if (!why && n) {
    if (!running && job_start(JOB_UPDATE, queue_thread)) why = "Another job is running.";       /* the thread waits for the lock */
    else {
      if (!running) g_n = 0;
      for (i = 0; i < n; i++) g_queue[g_n++] = more[i];
    }
  }
  pl_unlock();
  return why;
}

void queue_stop(void)
{
  pl_lock();
  skip_rest();
  pl_unlock();
  pl_log("queue: the rest is not wanted");
}

/* one of them: at once if it still waits, or by breaking off its download */
const char *queue_cancel(u32 id)
{
  const char *why = "It is not on its way any more.";
  u32 i;
  pl_lock();
  for (i = 0; i < g_n; i++) {
    if (g_queue[i].id != id || g_queue[i].state > RUNS) continue;
    why = 0;
    if (g_queue[i].state == WAITS) { g_queue[i].state = CANCELLED; pl_log("queue: 0x%08X is not wanted any more", id); }
    else if (!job_cancel() && !job_cancelled()) why = "It is downloaded, and being installed already.";
    break;
  }
  pl_unlock();
  return why;
}

void queue_json(st_buf *b)
{
  u32 i;
  sb_str(b, ",\"queue\":[");
  for (i = 0; i < g_n; i++) {
    entry *e = &g_queue[i];
    sb_fmt(b, "%s{\"id\":\"0x%08X\",\"repo\":%u,\"state\":\"%s\",\"live\":%s,\"update\":%s,\"name\":", i ? "," : "", e->id, e->repo, STATES[e->state],
           e->live ? "true" : "false", e->update ? "true" : "false");
    sb_json(b, e->name);
    sb_str(b, ",\"error\":"); sb_json(b, e->error);
    sb_str(b, "}");
  }
  sb_str(b, "]");
}
