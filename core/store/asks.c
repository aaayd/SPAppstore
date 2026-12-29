/* asks.c - the questions that the user does not want any more: "Don't show again", and the switches in the settings.
 * Each is kept as the file <data>\\<name>-unasked. The screen asks, or not; the service only remembers it.
 * Two more choices are kept here: whether the screen can show all there is to know of an app (<data>\\details), and how it lists
 * the apps (<data>\\view): as cards, or as tiles with or without their names. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static const char *const g_names[ASKS] = { "add", "install", "uninstall" };        /* in the order of ASK_ADD, ASK_INSTALL, ASK_UNINSTALL */
#define VIEWS 3
static const char *const g_views[VIEWS] = { "list", "names", "pictures" };         /* the first is what it is without a choice */

static void ask_path(char *out, u32 cap, u32 i)
{
  char name[40];
  st_fmt(name, sizeof name, "%s-unasked", g_names[i]);
  data_path(out, cap, name);
}

void asks_load(void)
{
  char path[300];
  char *text;
  u32 i, n;
  for (i = 0; i < ASKS; i++) { ask_path(path, sizeof path, i); g_st.unasked[i] = pl_exists(path); }
  data_path(path, sizeof path, "details");
  g_st.details = pl_exists(path);
  data_path(path, sizeof path, "view");
  text = pl_read_all(path, &n, 16);
  for (i = 0; text && i < VIEWS; i++) if (st_eq(text, g_views[i])) g_st.view = i;
  pl_free(text);
}

const char *store_view_name(void) { return g_views[g_st.view]; }

const char *store_view(const char *name)
{
  char path[300];
  u32 i;
  for (i = 0; i < VIEWS && !st_eq(name, g_views[i]); i++) {}
  if (i == VIEWS) return "There is no such view.";
  data_path(path, sizeof path, "view");
  if (pl_write_all(path, name, st_len(name))) return "The choice could not be saved.";
  pl_lock(); g_st.view = i; pl_unlock();
  return 0;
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

const char *store_details(int on)
{
  char path[300];
  data_path(path, sizeof path, "details");
  if (on ? pl_write_all(path, "1", 1) : pl_exists(path) && pl_delete(path)) return "The choice could not be saved.";
  pl_lock(); g_st.details = on; pl_unlock();
  return 0;
}
