/* autostart.c - opens one app after the unit has started, the one the user picked in the Installed list.
 *
 * The unit starts this service about a minute after it was switched on. Then QtArbiter, its app manager, is
 * asked once to open the app (IPI_QtArbiter::RequestActivateQtApplication). A service that starts later, after
 * an update for example, does nothing.
 * <data>\autostart holds the ID. <data>\autostart-try is there from the request until the unit has run on for
 * a minute: if it is found at a start, the unit went down right after, and this one start goes without. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define BOOT_MS 180000u                               /* a service that starts later than this was not started with the unit */
#define OPEN_MS 75000u                                /* the home screen is up by then */
#define SETTLE_MS 60000u

static u32 g_id;
static volatile int g_state;                          /* 0 nothing to do, 1 to be opened, 2 being asked, 3 asked, watching */
static u32 g_asked;

static void id_path(char *out, u32 cap) { data_path(out, cap, "autostart"); }
static void try_path(char *out, u32 cap) { data_path(out, cap, "autostart-try"); }

u32 autostart_id(void) { return g_id; }

void autostart_load(void)
{
  char path[300], *t;
  u32 n = 0;
  id_path(path, sizeof path);
  t = pl_read_all(path, &n, 16);
  g_id = 0;
  if (t && !st_parse_u32(t, &g_id)) g_id = 0;
  pl_free(t);
  if (g_id && !store_installed(g_id)) { pl_log("autostart: 0x%08X is not installed any more", g_id); autostart_set(0); }
  try_path(path, sizeof path);
  if (g_id && g_st.unit_started && pl_uptime() < BOOT_MS) {
    if (pl_exists(path)) pl_log("autostart: the unit went down soon after the last one, so this start goes without");
    else { g_state = 1; pl_log("autostart: 0x%08X is to be opened", g_id); }
  }
  pl_delete(path);
}

/* id 0 = no app; 0, or why not */
const char *autostart_set(u32 id)
{
  char path[300], text[16];
  id_path(path, sizeof path);
  if (id && !store_installed(id)) return "Only apps installed by the Store can start with the car.";
  if (id) {
    st_fmt(text, sizeof text, "0x%08X", id);
    if (pl_write_all(path, text, st_len(text))) return "The choice could not be saved.";
  } else if (pl_exists(path) && pl_delete(path)) return "The choice could not be saved.";
  if (id != g_id) pl_log("autostart: %s%s", id ? "from the next start on, " : "off", id ? text : "");
  g_id = id;
  if (g_state == 1) g_state = 0;                      /* a change counts from the next start on */
  return 0;
}

static void open_thread(void *arg)
{
  char path[300], id[16];
  int rc;
  (void)arg;
  st_fmt(id, sizeof id, "0x%08X", g_id);
  try_path(path, sizeof path);
  if (pl_write_all(path, id, st_len(id))) { pl_log("autostart: no room for the safety mark, nothing is opened"); g_state = 0; return; }
  rc = pl_open_app(id);
  pl_log("autostart: opening %s, %u s after the unit started: %s (%x)", id, pl_uptime() / 1000u, rc ? "NOT taken" : "asked for", (u32)rc);
  g_asked = pl_ticks();
  g_state = 3;
}

/* about once a second */
void autostart_tick(void)
{
  char path[300];
  if (g_state == 1 && pl_uptime() >= OPEN_MS) {
    int busy;
    pl_lock(); busy = g_st.job.running && !st_eq(g_st.job.kind, "refresh"); pl_unlock();
    if (busy) return;
    g_state = 2;
    if (pl_thread(open_thread, 0)) g_state = 0;
  } else if (g_state == 3 && pl_ticks() - g_asked > SETTLE_MS) {
    try_path(path, sizeof path);
    pl_delete(path);
    g_state = 0;
  }
}
