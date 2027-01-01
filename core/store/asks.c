/* asks.c - the questions that the user does not want any more: "Don't show again", and the switches in the settings.
 * Each is kept as the file <data>\\<name>-unasked. The screen asks, or not; the service only remembers it.
 * Two more choices are kept here: whether the screen can show all there is to know of an app (<data>\\details), and how it lists
 * the apps (<data>\\view): as cards, or as tiles with or without their names. And that the screen does not take the colour of the
 * car's mood light (<data>\\mood-off): the view reads that file itself, before it draws anything (view/mood.cpp). */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static const char *const g_names[ASKS] = { "add", "install", "uninstall" };        /* in the order of ASK_ADD, ASK_INSTALL, ASK_UNINSTALL */
#define VIEWS 3
static const char *const g_views[VIEWS] = { "list", "names", "pictures" };         /* the first is what it is without a choice */

static const char *const g_files[ASKS] = { "add-unasked", "install-unasked", "uninstall-unasked" };

void asks_load(void)
{
  char path[300];
  char *text;
  u32 i, n;
  for (i = 0; i < ASKS; i++) g_st.unasked[i] = kept_choice(g_files[i]);
  g_st.details = kept_choice("details");
  g_st.mood_off = kept_choice("mood-off");
  data_path(path, sizeof path, "view");
  text = pl_read_all(path, &n, 16);
  for (i = 0; text && i < VIEWS; i++) if (st_eq(text, g_views[i])) g_st.view = i;
  pl_free(text);
}

const char *store_view_name(void) { return g_views[g_st.view]; }

const char *store_view(const char *name)
{
  const char *why;
  u32 i;
  for (i = 0; i < VIEWS && !st_eq(name, g_views[i]); i++) {}
  if (i == VIEWS) return "There is no such view.";
  if ((why = keep_choice("view", name)) != 0) return why;
  pl_lock(); g_st.view = i; pl_unlock();
  return 0;
}

const char *ask_set(const char *what, int on)
{
  const char *why;
  u32 i;
  for (i = 0; i < ASKS && !st_eq(what, g_names[i]); i++) {}
  if (i == ASKS) return "There is no such question.";
  if ((why = keep_choice(g_files[i], on ? 0 : "1")) != 0) return why;
  pl_lock(); g_st.unasked[i] = !on; pl_unlock();
  pl_log("asks before %s: %s", g_names[i], on ? "yes" : "no");
  return 0;
}

const char *store_details(int on)
{
  const char *why = keep_choice("details", on ? "1" : 0);
  if (why) return why;
  pl_lock(); g_st.details = on; pl_unlock();
  return 0;
}

const char *store_mood(int on)
{
  const char *why = keep_choice("mood-off", on ? 0 : "1");
  if (why) return why;
  pl_lock(); g_st.mood_off = !on; pl_unlock();
  return 0;
}
