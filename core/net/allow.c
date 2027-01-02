/* allow.c - the "Allow internet access" switch.
 *
 * The unit filters network connections (Windows Filtering Platform). When the user turns the
 * switch on, two rules are added that permit outgoing connections to a web server's secure port
 * (TCP 443) and name lookups (UDP 53), nothing incoming and nothing else. The unit's own rules
 * are not touched. The rules are gone after a restart of the unit; the choice is kept in
 * <data>\allow-internet and the service adds them again when it starts. Off by default. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"

static int g_active;

static void marker(char *out, u32 cap) { st_fmt(out, cap, "%s\\allow-internet", g_st.data_dir); }

static int apply(int on)
{
  int r = pl_allow_out(on);
  pl_log("internet access %s: %s (%x)", on ? "allowed" : "no longer allowed", r ? "REFUSED by the unit" : "done", (u32)r);
  g_active = on && !r;
  return r;
}

void allow_init(void)
{
  char path[300];
  marker(path, sizeof path);
  if (pl_exists(path)) apply(1);
}

int allow_active(void) { return g_active; }

/* 0, or why not */
const char *allow_set(int on)
{
  char path[300];
  marker(path, sizeof path);
  if (!on) pl_delete(path);                           /* first: it has to end at the next restart, whatever the unit says now */
  if (apply(on)) return on ? "The unit refused the permission. Nothing was changed." : "The permission could not be taken back now. It ends at the next restart.";
  if (on && pl_write_all(path, "1", 1)) return "Allowed until the next restart; the choice could not be saved.";
  return 0;
}
