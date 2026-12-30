/* autostart.c - opens one app after the unit has started, the one the user picked in the Installed list.
 *
 * The unit starts by itself only what an app's manifest names as its service. The Store's names none as it is shipped,
 * so nothing of the Store runs before somebody opens it, and a Store that crashes cannot take the unit down at every
 * start (it did on the IHU 3.0). Only while an app is picked here is the line in the installed manifest: boot_line().
 *
 * With it the unit starts this service about a minute after it was switched on. Then QtArbiter, its app manager, is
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

static int blank(const u8 *c, u32 w) { return (*c == '\r' || *c == '\n') && (w == 1 || !c[1]); }

/* Earlier versions renamed it twice, and a unit that went down in between was left with ManifestFile.ini.new and .old */
void manifest_back(const char *path)
{
  char other[420];
  int i;
  for (i = 0; i < 2 && !pl_exists(path); i++) {
    st_fmt(other, sizeof other, "%s.%s", path, i ? "old" : "new");
    if (pl_exists(other) && pl_rename(other, path) == 0) pl_log("the manifest was missing, and is back");
  }
}

/* Puts the line that has the unit start the service into a manifest, at the end of [Common], or takes it out.
 * The rest stays as it is, but for blank lines at the end. 0: it is as wanted */
int boot_line(const char *path, int on)
{
  static const char LINE[] = "ServiceProcessName1\t\t= \"" ST_SVC_EXE "\"";
  u32 n = 0, w, p, o = 0, at = 0, returns = 0, i, keep = 0;
  int common = 0, there = 0, rc = -1;
  u8 *raw = pl_read_all(path, &n, 65536), *out = raw ? pl_alloc(n + 2u * (sizeof LINE + 8u)) : 0;
  if (!out) { pl_free(raw); return -1; }
  w = n >= 2 && raw[0] == 0xFF && raw[1] == 0xFE ? 2 : 1;               /* UTF-16 or plain text */
  p = o = w == 2 ? 2 : 0;
  memcpy(out, raw, o);                                /* the byte-order mark */
  while (p + w <= n) {
    char head[24];
    u32 from = p, k = 0, cr = 0;
    for (; p + w <= n; p += w) {
      u32 c = raw[p] | (w == 2 ? (u32)raw[p + 1] << 8 : 0);
      if (c == '\n') { p += w; break; }
      if (c == '\r') { cr++; continue; }
      if (k < sizeof head - 1 && (k || (c != ' ' && c != '\t'))) head[k++] = c < 128 ? (char)c : '?';
    }
    head[k] = 0;
    if (head[0] == '[') common = st_istarts(head, "[Common]");
    if (common && (st_istarts(head, "ServiceProcessName") || st_istarts(head, "ServicePriorityLevel"))) { there = 1; if (!on) continue; }
    memcpy(out + o, raw + from, p - from);
    o += p - from;
    if (common && k) { at = o; returns = cr; }                          /* after the last line of [Common] that says something */
  }
  if (on == there) rc = 0;
  else if (!on || at) {
    if (on) {
      u32 len = (u32)(sizeof LINE - 1 + returns + 1) * w, c;
      for (i = o; i-- > at; ) out[i + len] = out[i];
      for (i = 0; i < len / w; i++) {
        c = i < sizeof LINE - 1 ? (u8)LINE[i] : i < sizeof LINE - 1 + returns ? '\r' : '\n';
        out[at + i * w] = (u8)c;
        if (w == 2) out[at + i * w + 1] = 0;
      }
      o += len;
      keep = at + len;
    }
    /* The length stays, once the line has been in: blank lines at the end stand in for it. */
    if (on && o > n) {
      for (i = o; i > n && i > keep && blank(out + i - w, w); i -= w) {}
      o = i;
    }
    for (i = 0; o < n; o += w, i++) { out[o] = ((n - o) / w) & 1 ? '\n' : '\r'; if (w == 2) out[o + 1] = 0; }
    for (i = 0; (rc = pl_overwrite(path, out, o)) != 0 && i < 10; i++) pl_sleep(50);     /* somebody may be reading it */
    pl_log("autostart: the unit %s the service by itself%s", on ? "starts" : "does not start", rc ? ": the manifest could NOT be changed" : ", from its next start on");
  }
  pl_free(raw); pl_free(out);
  return rc;
}

/* The installed manifest follows the choice, and so does the one of an update that waits: it takes the place of the other */
int boot_sync(void)
{
  char path[300];
  int on, rc;
  id_path(path, sizeof path);
  on = pl_exists(path);
  data_path(path, sizeof path, "update\\app\\ManifestFile.ini");
  if (pl_exists(path)) boot_line(path, on);
  on |= background_boots();                           /* not in the update: a new version first has to show that it runs */
  st_fmt(path, sizeof path, "%s\\ManifestFile.ini", g_st.app_dir);
  rc = boot_line(path, on);
  return rc;
}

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
  boot_sync();                                        /* also after an update, and from a version that always had the line */
}

/* id 0 = no app; 0, or why not */
const char *autostart_set(u32 id)
{
  char path[300], text[16];
  id_path(path, sizeof path);
  if (id && background_stick()) return "Homebrew's recovery stick is plugged in: nothing of Homebrew starts by itself now. Take it out first.";
  if (id && !store_installed(id)) return "Only apps installed by the Store can start with the car.";
  if (id) {
    st_fmt(text, sizeof text, "0x%08X", id);
    if (pl_write_all(path, text, st_len(text))) return "The choice could not be saved.";
  } else if (pl_exists(path) && pl_delete(path)) return "The choice could not be saved.";
  if (boot_sync() && id) {                            /* turned off, it is tried again when the service starts */
    pl_delete(path);
    boot_sync();
    g_id = 0;
    return "Homebrew could not be set to start with the car.";
  }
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
    if (job_other()) return;
    g_state = 2;
    if (pl_thread(open_thread, 0)) g_state = 0;
  } else if (g_state == 3 && pl_ticks() - g_asked > SETTLE_MS) {
    try_path(path, sizeof path);
    pl_delete(path);
    g_state = 0;
  }
}
