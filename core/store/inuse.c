/* inuse.c - which installed apps are open right now.
 *
 * The unit does not remove an app that one of its four tiles on the home screen shows (navigation, media, telephone, other):
 * the Download Centre greys its button, and QtArbiter drops the request without a word. An app that plays holds the media tile until
 * another source is chosen, also while Homebrew is on the screen. No function of the unit tells which apps these are. But the unit runs
 * an app's screen program just as long as it has a tile, so that is looked for. The app's service does not count: it runs all the time.
 * See docs/qtarbiter.md. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define EVERY_MS 3000u                                /* the screen asks for the state more often than that */

const char IN_USE[] = "The unit does not remove an app that is open. Choose another source or app first. Nothing was removed.";

typedef struct { char name[ST_MAX_INSTALLED][64]; int on[ST_MAX_INSTALLED]; u32 id[ST_MAX_INSTALLED], n; } look;

static void one(void *ctx, const char *program)
{
  look *k = ctx;
  u32 i;
  for (i = 0; i < k->n; i++) if (k->name[i][0] && st_ieq(k->name[i], program)) k->on[i] = 1;
}

/* sets "used" of all that are installed. age: the last look is good enough if it is not older, in ms */
void in_use_look(u32 age)
{
  static u32 at;
  static int looked, lost;
  look *k;
  u32 i;
  int bad;
  st_inst *s;
  if (looked && pl_ticks() - at < age) return;
  if (!(k = pl_alloc(sizeof *k))) return;
  pl_lock();
  for (i = 0; i < g_st.ninst; i++) {
    s = &g_st.inst[i];
    k->id[i] = s->id;
    st_copy(k->name[i], sizeof k->name[i], inst_view(s));
  }
  k->n = g_st.ninst;
  pl_unlock();
  bad = k->n ? pl_programs(one, k) : 0;               /* without the lock: the unit takes its time */
  if (bad && !lost) pl_log("in use: the unit does not say which programs run");
  lost = bad;
  pl_lock();
  for (i = 0; i < k->n; i++) {
    s = store_installed(k->id[i]);
    if (!s || s->used == (k->on[i] && !bad)) continue;
    s->used = k->on[i] && !bad;
    pl_log("in use: 0x%08X %s is %s", s->id, s->name, s->used ? "open" : "closed");
  }
  looked = 1; at = pl_ticks();
  pl_unlock();
  pl_free(k);
}

void in_use_often(void) { in_use_look(EVERY_MS); }

int in_use(u32 id)
{
  st_inst *s;
  int yes;
  in_use_look(0);
  pl_lock();
  s = store_installed(id);
  yes = s && s->used;
  pl_unlock();
  return yes;
}
