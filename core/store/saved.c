/* saved.c - what the Store keeps on the unit: its repositories and the apps it installed. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

st_state g_st;

void data_path(char *out, u32 cap, const char *name) { st_fmt(out, cap, "%s\\%s", g_st.data_dir, name); }
const char *keep_choice(const char *name, const char *text)
{
  char path[300];
  data_path(path, sizeof path, name);
  if (!text) { char fresh[320]; st_fmt(fresh, sizeof fresh, "%s.tmp", path); pl_delete(fresh); }      /* or name_back would bring it back */
  return (text ? pl_write_all(path, text, st_len(text)) : pl_exists(path) && pl_delete(path)) ? "The choice could not be saved." : 0;
}
int kept_choice(const char *name)
{
  char path[300];
  data_path(path, sizeof path, name);
  return pl_exists(path);
}
void app_root(char *out, u32 cap, u32 id) { st_fmt(out, cap, "%s\\0x%08X", g_st.qt_root, id); }
void icon_path(char *out, u32 cap, const char *kind, u32 id)
{
  st_fmt(out, cap, "%s\\%s\\0x%08X001.png", g_st.icon_root, kind, id);
}

st_inst *store_installed(u32 id)
{
  u32 i;
  for (i = 0; i < g_st.ninst; i++) if (g_st.inst[i].id == id) return &g_st.inst[i];
  return 0;
}

/* Nobody hands out PackageIDs, so two apps can have the same one. It is another app when both its name and its
 * repository are others: an app may be renamed, and may move to another repository. The branch does not count. */
static void inst_manifest(st_inst *s)
{
  if (!s->tile_looked) {
    char path[300];
    u32 n = 0;
    st_manifest *m = pl_alloc(sizeof *m);
    u8 *raw;
    app_root(path, sizeof path, s->id);
    st_cat(path, sizeof path, "\\app\\ManifestFile.ini");
    raw = pl_read_all(path, &n, 256u * 1024u);
    if (m && raw) { manifest_read(raw, n, m); st_copy(s->tile, sizeof s->tile, m->name); st_copy(s->view, sizeof s->view, m->view); }
    pl_free(raw); pl_free(m);
    s->tile_looked = 1;
  }
}

const char *inst_view(st_inst *s) { inst_manifest(s); return s->view; }

static int tile_is(st_inst *s, const char *name)      /* the name on its tile; that of its repository may be another */
{
  inst_manifest(s);
  return s->tile[0] && st_ieq(s->tile, name);
}

st_inst *store_conflict(const st_app *a, const char *repo_url)
{
  char was[200], is[200];
  st_inst *s = store_installed(a->id);
  if (s && a->url[0] == '\\') return st_ieq(s->name, a->name) || !a->name[0] || tile_is(s, a->name) ? 0 : s;    /* from a USB stick: there is only the name */
  if (!s || !s->repo[0] || st_ieq(s->name, a->name) || st_ieq(s->repo, repo_url)) return 0;
  if (github_name(s->repo, was, sizeof was) && github_name(repo_url, is, sizeof is) && st_ieq(was, is)) return 0;
  return s;
}

/* installed.json goes when Homebrew itself is removed by other means than its own (leave.c), and the apps stay. Nothing on
 * the unit says who put an app there. What can be told is that it is the same app: its manifest has the ID and the name.
 * An ID as the factory apps have is never taken over, as one of them could have the same name.
 * So the user is asked before the Store takes it over, and install.c looks at the package too. m->id is "" when there is
 * no manifest that can be read. */
int store_lost(const st_app *a, st_manifest *m)
{
  char path[300];
  u32 n = 0, id;
  u8 *raw;
  memset(m, 0, sizeof *m);
  if (a->id == ST_STORE_ID || store_installed(a->id)) return 0;
  app_root(path, sizeof path, a->id);
  st_cat(path, sizeof path, "\\app\\ManifestFile.ini");
  raw = pl_read_all(path, &n, 256u * 1024u);
  if (raw) manifest_read(raw, n, m);
  pl_free(raw);
  return a->id >= ST_FIRST_OWN_ID && st_parse_u32(m->id, &id) && id == a->id && m->name[0] && st_ieq(m->name, a->name) && m->view[0];
}

const char *unrecorded(st_app *a)
{
  char root[300];
  app_root(root, sizeof root, a->id);
  if (!pl_exists(root)) { a->lost_looked = 0; return "available"; }
  if (!a->lost_looked) {                              /* the state is asked for all the time */
    st_manifest *m = pl_alloc(sizeof *m);
    if (!m) return "foreign";
    if (store_lost(a, m)) { a->lost_looked = 1; st_copy(a->lost, sizeof a->lost, m->build[0] ? m->build : m->version); }
    else if (m->id[0]) a->lost_looked = 2;            /* without a manifest it may be on its way, and is looked at again */
    pl_free(m);
  }
  return a->lost_looked == 1 ? "lost" : "foreign";
}

/* the repository in the list that an installed app came from; another branch of it counts where that one is not listed.
 * ST_REPO_SELF: none, as for one from a USB stick */
static u32 source_of(const st_inst *s)
{
  char was[200], is[200];
  u32 i, near = ST_REPO_SELF;
  int github = github_name(s->repo, was, sizeof was) != 0;
  for (i = 0; i < g_st.nrepos; i++) {
    if (st_ieq(g_st.repos[i].url, s->repo)) return i;
    if (near == ST_REPO_SELF && github && github_name(g_st.repos[i].url, is, sizeof is) && st_ieq(was, is)) near = i;
  }
  return near;
}

st_app *store_offer(const st_inst *s, int *own)
{
  st_app *best = 0;
  u32 i, from = source_of(s);
  *own = 0;
  for (i = 0; i < g_st.napps; i++) {
    st_app *a = &g_st.apps[i];
    if (a->id != s->id || store_conflict(a, g_st.repos[a->repo].url)) continue;
    if (a->repo == from) { *own = 1; return a; }
    if (!best || (ihu_ok(a) && (!ihu_ok(best) || a->version_code > best->version_code))) best = a;
  }
  return best;
}

/* In repos.txt and default-repos.txt a line that starts with this is a repository that is switched off. Versions
 * before 1.0.0 take it for a comment. LIST_MARK is in every repos.txt written since then: see load_repos. */
#define OFF_MARK "#off "
#define LIST_MARK "#list 2"

void save_repos(void)
{
  st_buf b;
  char path[300];
  u32 i;
  sb_init(&b);
  sb_str(&b, LIST_MARK "\r\n");
  for (i = 0; i < g_st.nrepos; i++) { if (g_st.repos[i].off) sb_str(&b, OFF_MARK); sb_str(&b, g_st.repos[i].url); sb_str(&b, "\r\n"); }
  data_path(path, sizeof path, "repos.txt");
  if (!b.failed) pl_write_all(path, b.p ? b.p : "", b.len);
  sb_free(&b);
}

/* one line of repos.txt or default-repos.txt, written any way a user may type it */
static void add_repo_line(const char *line)
{
  char typed[300], url[300];
  u32 n = 0, i;
  int off;
  while (*line == ' ' || *line == '\t') line++;
  off = st_starts(line, OFF_MARK);
  if (off) line += sizeof OFF_MARK - 1;
  while (*line == ' ' || *line == '\t') line++;
  while (line[n] && line[n] != '\r' && line[n] != '\n' && n + 1 < sizeof typed) { typed[n] = line[n]; n++; }
  typed[n] = 0;
  if (!n || typed[0] == '#') return;
  expand_repo(typed, url, sizeof url);
  if (!http_url_ok(url) || g_st.nrepos >= ST_MAX_REPOS) return;
  for (i = 0; i < g_st.nrepos; i++) if (st_ieq(g_st.repos[i].url, url)) { if (off) g_st.repos[i].off = 1; return; }
  memset(&g_st.repos[g_st.nrepos], 0, sizeof(st_repo));
  st_copy(g_st.repos[g_st.nrepos].url, sizeof g_st.repos[0].url, url);
  g_st.repos[g_st.nrepos].off = off;
  g_st.nrepos++;
}

/* adds the repositories of one file; 0 = there is none, 1 = read, 2 = and it has LIST_MARK */
static int read_repo_file(const char *path)
{
  u32 size = 0;
  int rc;
  char *text = pl_read_all(path, &size, 64u * 1024u), *p;
  if (!text) return 0;
  rc = st_find(text, LIST_MARK) ? 2 : 1;
  for (p = text; *p; ) {
    add_repo_line(p);
    while (*p && *p != '\n') p++;
    if (*p) p++;
  }
  pl_free(text);
  return rc;
}

/* The user's list, or the one shipped with the Store on the first run. A list saved before 1.0.0 gets the shipped
 * repositories once, and those that are shipped switched off are switched off in it. */
static void load_repos(void)
{
  char own[300], shipped[300];
  data_path(own, sizeof own, "repos.txt");
  st_fmt(shipped, sizeof shipped, "%s\\default-repos.txt", g_st.app_dir);
  if (!pl_exists(own)) read_repo_file(shipped);
  else if (read_repo_file(own) == 1 && read_repo_file(shipped)) { pl_log("the list of repositories got the shipped ones"); save_repos(); }
}

/* update-repo.txt, shipped in the app folder: the one repository Store updates
 * are taken from, written as a user would type it. No line, no updates. */
static void load_update_source(void)
{
  char path[300], line[300];
  u32 size = 0, n;
  char *text, *p;
  st_fmt(path, sizeof path, "%s\\update-repo.txt", g_st.app_dir);
  text = pl_read_all(path, &size, 16u * 1024u);
  for (p = text; p && *p && !g_st.update_url[0]; ) {
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    for (n = 0; p[n] && p[n] != '\r' && p[n] != '\n' && n + 1 < sizeof line; n++) line[n] = p[n];
    line[n] = 0;
    if (n && line[0] != '#') {
      expand_repo(line, g_st.update_url, sizeof g_st.update_url);
      if (!http_url_ok(g_st.update_url)) g_st.update_url[0] = 0;
    }
    while (*p && *p != '\n') p++;
  }
  pl_free(text);
  pl_log("Store updates: %s", g_st.update_url[0] ? g_st.update_url : "no update source set");
}

#define INST_COPY "installed-copy.json"

void save_installed(void)
{
  st_buf b;
  char path[300];
  u32 i;
  sb_init(&b);
  sb_str(&b, "[");
  for (i = 0; i < g_st.ninst; i++) {
    st_inst *s = &g_st.inst[i];
    sb_fmt(&b, "%s\r\n {\"id\":\"0x%08X\",\"versionCode\":%u,\"name\":", i ? "," : "", s->id, s->version_code);
    sb_json(&b, s->name);
    sb_str(&b, ",\"version\":"); sb_json(&b, s->version);
    sb_str(&b, ",\"repo\":"); sb_json(&b, s->repo);
    sb_str(&b, "}");
  }
  sb_str(&b, "\r\n]\r\n");
  data_path(path, sizeof path, "installed.json");
  if (b.failed || pl_write_all(path, b.p, b.len)) pl_log("could not save installed.json");
  else {                                              /* only once that one is good: one of the two always is */
    data_path(path, sizeof path, INST_COPY);
    if (pl_write_all(path, b.p, b.len)) pl_log("could not save " INST_COPY);
  }
  sb_free(&b);
}

/* -1: it is not there, or cannot be read */
static int read_installed(const char *name)
{
  char path[300], root[300];
  u32 size = 0;
  js_arena a;
  js_node *n;
  char *text;
  int rc = -1;
  data_path(path, sizeof path, name);
  text = pl_read_all(path, &size, 256u * 1024u);
  if (!text) return -1;
  n = js_parse(text, size, &a);
  if (n && n->type == JS_ARR) {
    rc = 0;
    for (n = n->child; n && g_st.ninst < ST_MAX_INSTALLED; n = n->next) {
      st_inst *s = &g_st.inst[g_st.ninst];
      u32 id;
      if (!st_parse_u32(js_str(n, "id", ""), &id) || !id || store_installed(id)) continue;
      app_root(root, sizeof root, id);
      if (!pl_isdir(root)) continue;                  /* removed behind our back: forget it */
      memset(s, 0, sizeof *s);
      s->id = id;
      s->version_code = js_num(n, "versionCode", 0);
      st_copy(s->name, sizeof s->name, js_str(n, "name", "?"));
      st_copy(s->version, sizeof s->version, js_str(n, "version", ""));
      st_copy(s->repo, sizeof s->repo, js_str(n, "repo", ""));
      g_st.ninst++;
    }
    js_free(&a);
  } else if (n) js_free(&a);
  pl_free(text);
  return rc;
}

static void load_installed(void)
{
  char path[300], bad[300];
  int damaged;
  if (!read_installed("installed.json")) {
    data_path(path, sizeof path, INST_COPY);
    if (!pl_exists(path)) save_installed();           /* the version before made none */
    return;
  }
  data_path(path, sizeof path, "installed.json");
  damaged = pl_exists(path);
  if (damaged) {                                      /* kept aside, as the next save writes over it */
    data_path(bad, sizeof bad, "installed-damaged.json");
    pl_delete(bad);
    if (pl_rename(path, bad)) pl_log("the damaged installed.json could not be kept");
    pl_log("installed.json could not be read");
  }
  if (!read_installed(INST_COPY)) { pl_log("the list of installed apps is taken from its copy"); save_installed(); }
  else if (damaged) pl_log("starting with an empty list");
}

/* The icons have an install file of their own, which may not have been applied:
 * the Store puts its own two launcher icons into place, when missing or changed. */
void own_icons(void)
{
  static const char *const ICON[2][2] = { { "app_pane.png", "APPICON" }, { "icon.png", "OTAICON" } };
  char path[300], src[300], now[65], own[65];
  u32 i;
  for (i = 0; i < 2; i++) {
    icon_path(path, sizeof path, ICON[i][1], ST_STORE_ID);
    st_fmt(src, sizeof src, "%s\\%s", g_st.app_dir, ICON[i][0]);
    sha256_hex_file(path, now);                       /* empty when there is no such file */
    sha256_hex_file(src, own);
    if (!st_eq(now, own)) copy_icon(g_st.app_dir, ICON[i][0], ICON[i][1], ST_STORE_ID);
  }
}

/* pl_write_all deletes the old file and then gives the new one its name. If the power goes in between, only the new one is
 * there, under the other name, and it is complete. One that holds nothing is from the first time it was ever written */
static void name_back(const char *name)
{
  char path[300], fresh[320], *t;
  u32 n = 0;
  data_path(path, sizeof path, name);
  st_fmt(fresh, sizeof fresh, "%s.tmp", path);
  if (!pl_exists(fresh)) return;
  if (pl_exists(path)) { pl_delete(fresh); return; }  /* it went before the old one was deleted: that one counts, also if it is deleted later */
  t = pl_read_all(fresh, &n, 256u * 1024u);
  if (t && n && t[0] && pl_rename(fresh, path) == 0) pl_log("%s was missing after a power cut, and is back", name);
  pl_free(t);
}

void store_init(void)
{
  /* not "autostart": what makes the unit start something by itself is rather lost than brought back (background.c) */
  static const char *const KEEP[] = { "repos.txt", "installed.json", INST_COPY, "auto-repos.txt", "telemetry", "telemetry-sent", "telemetry-format", "notify-off", "notify-duration",
    "language", "language-wanted", "language-no", "proxy.txt", "channel.txt", "build.txt", "ihu", "ihu-any", "auto-add", "add-unasked", "install-unasked", "uninstall-unasked",
    "details", "mood-off", "view", "log-days.txt" };
  char tmp[300];
  u32 i;
  pl_mkdirs(g_st.data_dir);
  data_path(tmp, sizeof tmp, "tmp");
  if (!install_back()) pl_rmtree(tmp);                /* leftovers of an interrupted job */
  pl_mkdirs(tmp);
  for (i = 0; i < sizeof KEEP / sizeof KEEP[0]; i++) name_back(KEEP[i]);
  load_repos();
  load_installed();
  load_update_source();
  channel_load();
  listed_load();
  discover_load();
  notify_load();                                      /* before the next one, which may find the recovery stick */
  background_load();
  autostart_load();
  detect_ihu();
  ihu_load_any();
  asks_load();
  auto_load();
  logs_load();
  proxy_load();
  language_load();
  telemetry_load();
  if (g_st.updated) notify_updated_self();
  own_icons();
  leave_load();
  trial_load();
  pl_log("store ready: %u repositories, %u apps installed by the Store", g_st.nrepos, g_st.ninst);
}
