/* asks.c - the questions that the user does not want any more: "Don't show again", and the switches in the settings.
 * Each is kept as the file <data>\\<name>-unasked. The screen asks, or not; the service only remembers it. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static const char *const g_names[ASKS] = { "add", "install" };        /* in the order of ASK_ADD, ASK_INSTALL */

static void ask_path(char *out, u32 cap, u32 i)
{
  char name[40];
  st_fmt(name, sizeof name, "%s-unasked", g_names[i]);
  data_path(out, cap, name);
}

void asks_load(void)
{
  char path[300];
  u32 i;
  for (i = 0; i < ASKS; i++) { ask_path(path, sizeof path, i); g_st.unasked[i] = pl_exists(path); }
}

const char *ask_set(const char *what, int on)
{
  char path[300];
  u32 i;
  for (i = 0; i < ASKS && !st_eq(what, g_names[i]); i++) {}
  if (i == ASKS) return "There is no such question.";
  ask_path(path, sizeof path, i);
  if (on ? pl_exists(path) && pl_delete(path) : pl_write_all(path, "1", 1)) return "The choice could not be saved.";
  pl_lock(); g_st.unasked[i] = !on; pl_unlock();
  pl_log("asks before %s: %s", g_names[i], on ? "yes" : "no");
  return 0;
}
