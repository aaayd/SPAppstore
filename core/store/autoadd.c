/* autoadd.c - puts the repositories that Discover finds into the list by itself, if the user wants that.
 *
 * Off as shipped; the file <data>\auto-add says that it is on. Then every refresh that the screen asks for looks for
 * repositories too (at most every ten minutes, see discover.c), and what is new goes to the end of the list and is read. Nothing
 * is installed by this, and updates in the background only take an app from the repository it came from.
 *
 * <data>\auto-repos.txt has a line for each repository that this is about: "+user/repo" was added by itself, and "-user/repo"
 * was removed by the user, whoever had added it. That one stays away until the user adds it again. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define MOST 256u
#define LEAVE 8u                                      /* places in the list that are left for what the user adds */
#define TRIES 5

typedef struct { char how, full[140]; } entry;
static entry g_list[MOST];                            /* these two under the lock */
static u32 g_n;

/* all but the last three with the lock held */
static u32 find(const char *full)
{
  u32 i;
  for (i = 0; i < g_n && !st_ieq(g_list[i].full, full); i++) {}
  return i;
}

static void drop(u32 at)
{
  if (at >= g_n) return;
  for (g_n--; at < g_n; at++) g_list[at] = g_list[at + 1];
}

static void note(char how, const char *full)
{
  u32 i;
  if (!full[0] || st_len(full) >= sizeof g_list[0].full) return;
  drop(find(full));
  if (g_n == MOST) {                                  /* the one that was removed first is forgotten first */
    for (i = 0; i < g_n && g_list[i].how != '-'; i++) {}
    drop(i < g_n ? i : 0);
  }
  g_list[g_n].how = how;
  st_copy(g_list[g_n++].full, sizeof g_list[0].full, full);
}

static void save(void)
{
  st_buf b;
  char path[300];
  u32 i;
  sb_init(&b);
  for (i = 0; i < g_n; i++) sb_fmt(&b, "%s%s\r\n", g_list[i].how == '+' ? "+" : "-", g_list[i].full);
  data_path(path, sizeof path, "auto-repos.txt");
  if (b.failed || pl_write_all(path, b.p ? b.p : "", b.len)) pl_log("could not save auto-repos.txt");
  sb_free(&b);
}

static int listed(const char *full)                   /* on whichever branch */
{
  repo_names here;
  repo_names_of(&here);
  return repo_named(&here, full);
}

int auto_is(const char *url)
{
  char name[200];
  u32 i;
  if (!github_name(url, name, sizeof name)) return 0;
  i = find(name);
  return i < g_n && g_list[i].how == '+';
}

void auto_chosen(const char *url)
{
  char name[200];
  u32 i;
  if (!github_name(url, name, sizeof name) || (i = find(name)) == g_n) return;
  drop(i);
  save();
}

void auto_removed(const char *url)
{
  char name[200];
  if (!github_name(url, name, sizeof name) || listed(name)) return;      /* another branch of it is still there */
  note('-', name);
  save();
}

void auto_load(void)
{
  char path[300], line[160], url[300], name[200], *t, *p;
  u32 size = 0, n;
  g_st.auto_add = kept_choice("auto-add");
  data_path(path, sizeof path, "auto-repos.txt");
  t = pl_read_all(path, &size, 64u * 1024u);
  for (p = t; p && *p; ) {
    for (n = 0; p[n] && p[n] != '\r' && p[n] != '\n'; n++) if (n + 1 < sizeof line) line[n] = p[n];
    line[n + 1 < sizeof line ? n : sizeof line - 1] = 0;
    if (n + 1 < sizeof line && (line[0] == '+' || line[0] == '-')) {
      expand_repo(line + 1, url, sizeof url);         /* as in discover.c: user/repo and nothing else */
      if (github_name(url, name, sizeof name) && st_eq(name, line + 1)) note(line[0], name);
    }
    for (p += n; *p == '\r' || *p == '\n'; p++) {}
  }
  pl_free(t);
}

static void wait_job(void) { while (job_waits() && !g_st.quit) pl_sleep(200); }

static int unread(void)                               /* is one of them in the list that nobody has tried to read */
{
  u32 i;
  int is = 0;
  pl_lock();
  for (i = 0; i < g_st.nrepos; i++) is |= !g_st.repos[i].off && !g_st.repos[i].loaded && !g_st.repos[i].error[0] && auto_is(g_st.repos[i].url);
  pl_unlock();
  return is;
}

/* on a thread of its own. Waits for the job that runs: a refresh would not count any more once the list is another */
void auto_add(void)
{
  char full[140], url[300];
  u32 i, n = 0, left = 0;
  int seen;
  for (;;) {
    wait_job();
    pl_lock();
    if (!g_st.job.running || g_st.quit) break;        /* and the lock is kept */
    pl_unlock();
  }
  for (i = 0; g_st.auto_add && !g_st.quit && discover_name(i, full, sizeof full); i++) {
    u32 k = find(full);
    if (listed(full) || (k < g_n && g_list[k].how == '-')) continue;
    if (g_st.nrepos + LEAVE >= ST_MAX_REPOS) { left++; continue; }
    expand_repo(full, url, sizeof url);
    repos_append(url);
    note('+', full);
    pl_log("repository added by itself: %s", url);
    n++;
  }
  if (n) { save_repos(); save(); }
  pl_unlock();
  if (left) pl_log("%u more were found, but the list is full", left);
  for (i = 0; n && i < TRIES && unread() && !g_st.quit; i++) {      /* what the user does takes the place of a refresh: then once more */
    wait_job();
    pl_lock(); seen = g_st.job.kind == JOB_NONE || g_st.job.kind == JOB_REFRESH; pl_unlock();
    if (!seen) pl_sleep(1500);                        /* time for the screen to read how it went */
    store_start_refresh(0);
    wait_job();
  }
}

static void look_thread(void *arg)
{
  (void)arg;
  if (!discover_looks()) auto_add();                  /* what was found a short while ago; else discover.c does it at the end */
}

void auto_look(void)
{
  if (!g_st.auto_add) return;
  discover_look(0);
  pl_thread(look_thread, 0);
}

const char *auto_set(int on)
{
  const char *why = keep_choice("auto-add", on ? "1" : 0);
  if (why) return why;
  pl_lock(); g_st.auto_add = on; pl_unlock();
  pl_log("adds repositories by itself: %s", on ? "yes" : "no");
  auto_look();
  return 0;
}
