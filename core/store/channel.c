/* channel.c - where Homebrew's own updates come from: the full releases, or the builds of one beta branch.
 *
 * The update source is .../releases/latest/download/spappstore.json of a GitHub project. A beta is a release of the
 * same project with the tag beta-<name>, which only holds the index of that branch's newest build
 * (docs/releasing.md). So the tags say which betas there are. The choice is kept in <data>\\channel.txt. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static const char SITE[] = "https://github.com/", LATEST[] = "/releases/latest/download/spappstore.json";

/* "user/repo" of the update source; 0: it is not of the kind that has betas */
static int project(char *name, u32 cap)
{
  u32 n = st_len(g_st.update_url), a = sizeof SITE - 1, b = sizeof LATEST - 1;
  if (n <= a + b || !st_starts(g_st.update_url, SITE) || !st_eq(g_st.update_url + n - b, LATEST) || n - a - b >= cap) return 0;
  st_copy(name, n - a - b + 1, g_st.update_url + a);
  return 1;
}

int channel_possible(void) { char name[200]; return project(name, sizeof name); }

static int name_ok(const char *s) { return st_len(s) < sizeof g_st.channel && safe_ref(s) && !st_find(s, "/"); }

void channel_load(void)
{
  char path[300], *text;
  u32 size = 0;
  data_path(path, sizeof path, "channel.txt");
  text = pl_read_all(path, &size, 256);
  if (text && text[0] && name_ok(text) && channel_possible()) {
    st_copy(g_st.channel, sizeof g_st.channel, text);
    pl_log("Store updates come from the beta %s", g_st.channel);
  }
  pl_free(text);
}

/* the address of the index to look in now */
void channel_url(char *out, u32 cap)
{
  char name[200];
  if (g_st.channel[0] && project(name, sizeof name)) st_fmt(out, cap, "%s%s/releases/download/beta-%s/spappstore.json", SITE, name, g_st.channel);
  else st_copy(out, cap, g_st.update_url);
}

/* which betas there are; what was known stays when github.com does not say */
void channels_read(void)
{
  char name[200], *list;
  if (!project(name, sizeof name)) return;
  list = pl_alloc(sizeof g_st.channels);
  if (list && tags_read(name, "refs/tags/beta-", list, sizeof g_st.channels) == 0) {
    pl_lock();
    st_copy(g_st.channels, sizeof g_st.channels, list);
    pl_unlock();
  }
  pl_free(list);
}

/* "" = the full releases. 0, or why not. What the other one offered is forgotten: the caller refreshes. */
const char *store_channel_set(const char *name)
{
  char path[300], one[120];
  const char *p, *why = 0;
  int known = !name[0];
  u32 i, w;
  if (!channel_possible()) return "This Homebrew has no betas.";
  data_path(path, sizeof path, "channel.txt");
  pl_lock();
  for (p = g_st.channels; !known && branch_next(&p, one, sizeof one); ) known = st_eq(one, name);
  if (g_st.job.running) why = "Another job is running.";
  else if (!known || (name[0] && !name_ok(name))) why = "There is no such beta.";
  else if (name[0] ? pl_write_all(path, name, st_len(name)) : (pl_exists(path) && pl_delete(path))) why = "The choice could not be saved.";
  else {
    st_copy(g_st.channel, sizeof g_st.channel, name);
    memset(&g_st.update, 0, sizeof g_st.update);
    g_st.update_newest = 0;
    g_st.update_error[0] = 0;
    for (i = w = 0; i < g_st.nold; i++) if (g_st.old[i].repo != ST_REPO_SELF) { if (w != i) g_st.old[w] = g_st.old[i]; w++; }
    g_st.nold = w;
  }
  pl_unlock();
  if (!why) pl_log("Store updates come from %s%s", name[0] ? "the beta " : "the releases", name);
  return why;
}
