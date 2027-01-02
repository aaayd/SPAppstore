/* repos.c - the repository list, and reading what is in the repositories. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

static u32 g_refresh;                                 /* the refresh that has the network */
static int g_all;                                     /* it reads everything */
static u32 g_edits;                                   /* counts the changes to the list */

static int stopped(void) { return job_stopped(g_refresh); }

void repos_append(const char *url)
{
  memset(&g_st.repos[g_st.nrepos], 0, sizeof(st_repo));
  st_copy(g_st.repos[g_st.nrepos].url, sizeof g_st.repos[0].url, url);
  g_st.nrepos++;
  g_edits++;
}

static void drop_listed(st_app *list, u32 *count, u32 idx, int gone);

static int on_default(const st_repo *r)
{
  char branch[200];
  branch_of(r, branch, sizeof branch);
  return branch[0] && st_eq(branch, r->default_branch[0] ? r->default_branch : "master");
}

int store_repo_add(const char *input, u32 instead, char *err, u32 errcap)
{
  char url[300], name[200], is[200];
  u32 i;
  int any;                                            /* no branch was typed: it is the one that is listed on its default branch, whatever that is called */
  while (*input == ' ') input++;
  expand_repo(input, url, sizeof url);
  if (!http_url_ok(url)) { st_copy(err, errcap, "Enter a GitHub repository as user/repo, or a web address. Only https is allowed."); return -1; }
  any = !st_find(input, "@") && !st_find(input, "/tree/") && !st_find(input, "/blob/") && !st_find(input, "githubusercontent") && github_name(url, name, sizeof name);
  pl_lock();
  if (instead != ST_REPO_SELF && instead >= g_st.nrepos) { pl_unlock(); st_copy(err, errcap, "That repository is no longer in the list."); return -1; }
  for (i = 0; i < g_st.nrepos; i++) {
    if (i == instead) continue;
    if (st_ieq(g_st.repos[i].url, url) || (any && github_name(g_st.repos[i].url, is, sizeof is) && st_ieq(name, is) && on_default(&g_st.repos[i]))) { pl_unlock(); st_copy(err, errcap, "That repository is already in the list."); return -1; }
  }
  if (instead == ST_REPO_SELF && g_st.nrepos >= ST_MAX_REPOS) { pl_unlock(); st_copy(err, errcap, "The repository list is full."); return -1; }
  if (job_busy()) { pl_unlock(); st_copy(err, errcap, "Wait for the current job to finish."); return -1; }
  if (instead == ST_REPO_SELF) repos_append(url);
  else {
    st_repo *r = &g_st.repos[instead];
    char was[300];
    int off = r->off;
    st_copy(was, sizeof was, r->url);
    memset(r, 0, sizeof *r);
    st_copy(r->url, sizeof r->url, url);
    r->off = off;
    drop_listed(g_st.apps, &g_st.napps, instead, 0);
    drop_listed(g_st.old, &g_st.nold, instead, 0);
    g_edits++;
    auto_removed(was);
    pl_log("repository %s: replaced", was);
  }
  save_repos();
  auto_chosen(url);
  pl_unlock();
  pl_log("repository added: %s", url);
  return 0;
}

/* forgets what a repository listed; with "gone" the ones after it move up by one */
static void drop_listed(st_app *list, u32 *count, u32 idx, int gone)
{
  u32 i, w = 0;
  for (i = 0; i < *count; i++) {
    if (list[i].repo == idx) continue;
    if (gone && list[i].repo > idx && list[i].repo != ST_REPO_SELF) list[i].repo--;
    if (w != i) list[w] = list[i];
    w++;
  }
  *count = w;
}

int store_repo_remove(u32 idx)
{
  char url[300];
  u32 i;
  pl_lock();
  if (idx >= g_st.nrepos || job_busy()) { pl_unlock(); return -1; }
  st_copy(url, sizeof url, g_st.repos[idx].url);
  pl_log("repository removed: %s", url);
  for (i = idx; i + 1 < g_st.nrepos; i++) g_st.repos[i] = g_st.repos[i + 1];
  g_st.nrepos--;
  drop_listed(g_st.apps, &g_st.napps, idx, 1);
  drop_listed(g_st.old, &g_st.nold, idx, 1);
  g_edits++;
  save_repos();
  auto_removed(url);
  pl_unlock();
  return 0;
}

const char *store_repo_switch(u32 idx, int on)
{
  const char *why = 0;
  pl_lock();
  if (idx >= g_st.nrepos) why = "That repository is no longer in the list.";
  else if (job_busy()) why = "Wait for the current job to finish.";
  else if (g_st.repos[idx].off == !!on) {
    st_repo *r = &g_st.repos[idx];
    pl_log("repository %s: switched %s", r->url, on ? "on" : "off");
    r->off = !on;
    r->loaded = 0; r->apps = 0; r->error[0] = r->etag[0] = 0;
    drop_listed(g_st.apps, &g_st.napps, idx, 0);
    drop_listed(g_st.old, &g_st.nold, idx, 0);
    g_edits++;
    save_repos();
  }
  pl_unlock();
  return why;
}

const char *store_repo_branch(u32 idx, const char *branch)
{
  char url[300], name[200];
  const char *p, *why = 0;
  st_repo *r;
  u32 i;
  int known = 0;
  pl_lock();
  r = &g_st.repos[idx < ST_MAX_REPOS ? idx : 0];
  if (idx >= g_st.nrepos) why = "That repository is no longer in the list.";
  else if (job_busy()) why = "Wait for the current job to finish.";
  else {
    for (p = r->branches; branch_next(&p, name, sizeof name); ) if (st_eq(name, branch)) known = 1;
    if (!known || !branch_url(r, branch, url, sizeof url)) why = "That repository has no such branch.";
    for (i = 0; !why && i < g_st.nrepos; i++)
      if (i != idx && st_eq(g_st.repos[i].url, url)) why = "That branch is already in the list.";
  }
  if (!why) {
    pl_log("repository %s: now %s", r->url, url);
    st_copy(r->url, sizeof r->url, url);
    r->picked = 1;
    r->loaded = 0; r->apps = 0; r->error[0] = r->etag[0] = 0;
    drop_listed(g_st.apps, &g_st.napps, idx, 0);      /* what the other branch listed goes */
    drop_listed(g_st.old, &g_st.nold, idx, 0);
    g_edits++;
    save_repos();
  }
  pl_unlock();
  return why;
}

void repos_forget(void)
{
  u32 i;
  for (i = 0; i < g_st.nrepos; i++) {
    st_repo *r = &g_st.repos[i];
    r->loaded = 0; r->apps = 0; r->branches_day = 0;
    r->error[0] = r->etag[0] = 0;
  }
  g_st.napps = g_st.nold = 0;
  g_edits++;
}

static int sink_mem(void *ctx, const u8 *p, u32 n)
{
  st_buf *b = ctx;
  sb_add(b, p, n);
  job_done(g_refresh, b->len);
  return b->failed;
}

static int hex64(const char *s, char *out)
{
  u32 i;
  for (i = 0; i < 64; i++) {
    char c = s[i];
    if (c >= 'A' && c <= 'F') c = (char)(c + 32);
    if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return 0;
    out[i] = c;
  }
  out[64] = 0;
  return s[64] == 0;
}

/* downloads and parses one address: 0 = an index (root is set), 1 = the server
 * answered but there is no index there, 2 = it is still the one that the server called "etag", -1 = the server
 * could not be asked, or cannot answer right now. What it calls this one goes into "tag" */
static int fetch_index(const char *url, const char *etag, st_buf *body, js_arena *arena, js_node **root, char *tag, char *err, u32 errcap)
{
  st_sink sink;
  sb_free(body);
  sb_init(body);
  memset(&sink, 0, sizeof sink);
  sink.data = sink_mem; sink.ctx = body; sink.max = ST_INDEX_MAX; sink.etag = etag;
  if (http_get(url, &sink, err, errcap)) return sink.status && sink.status != 200 && !http_later(sink.status) ? 1 : -1;
  if (sink.status == 304) return 2;
  st_copy(tag, sizeof sink.tag, sink.tag);
  *root = body->p ? js_parse(body->p, body->len, arena) : 0;
  if (*root && (*root)->type == JS_OBJ && js_get(*root, "format") && js_get(*root, "apps")) return 0;
  if (*root) js_free(arena);
  st_copy(err, errcap, "That address does not hold a repository index (spappstore.json).");
  return 1;
}

/* "main" is what an address without a branch is read as */
static int assumed_main(const char *url)
{
  u32 at = github_name(url, 0, 0);
  return at && st_eq(url + at, "main/spappstore.json");
}

typedef struct { st_app old[ST_MAX_OLD]; u32 n; } old_list;

/* a text of the index. One that is too long is cut, but not in the middle of a character */
static void text_of(char *out, u32 cap, js_node *n, const char *key)
{
  st_copy(out, cap, js_str(n, key, ""));
  utf8_trim(out);
}

/* what an app and each of its older versions say about their package; 0 = incomplete or not allowed */
static int read_package(js_node *n, const char *base, st_app *a)
{
  const char *url = js_str(n, "url", "");
  http_resolve(base, url, a->url, sizeof a->url);
  a->size = js_num(n, "size", 0);
  a->version_code = js_num(n, "versionCode", 0);
  a->ihu = parse_ihu(js_get(n, "ihu"));
  text_of(a->version, sizeof a->version, n, "version");
  return url[0] && http_url_ok(a->url) && a->size && a->size <= ST_PKG_MAX && hex64(js_str(n, "sha256", ""), a->sha256);
}

/* one entry of an index. 0: it lacks something, or is not allowed */
int index_app(js_node *n, const char *base, st_app *a)
{
  js_node *idn = js_get(n, "id");
  memset(a, 0, sizeof *a);
  if (idn && idn->type == JS_NUM) a->id = idn->num;
  else if (idn && idn->type == JS_STR) st_parse_u32(idn->str, &a->id);
  text_of(a->name, sizeof a->name, n, "name");
  if (!read_package(n, base, a) || !a->id || !a->name[0]) return 0;
  text_of(a->summary, sizeof a->summary, n, "summary");
  text_of(a->author, sizeof a->author, n, "author");
  if (js_str(n, "icon", "")[0]) http_resolve(base, js_str(n, "icon", ""), a->icon, sizeof a->icon);
  if (!http_url_ok(a->icon)) a->icon[0] = 0;
  page_path("", js_str(n, "page", ""), a->page, sizeof a->page);
  page_path("", js_str(n, "changes", ""), a->changes, sizeof a->changes);
  return 1;
}

/* the app's "versions": those with a number below that of the app itself, each number once */
static void read_versions(js_node *n, const char *base, const st_app *app, u32 ridx, old_list *olds)
{
  u32 first = olds->n, i;
  n = js_get(n, "versions");
  for (n = (n && n->type == JS_ARR) ? n->child : 0; n && olds->n < ST_MAX_OLD && olds->n - first < ST_MAX_OLD_EACH; n = n->next) {
    st_app *o = &olds->old[olds->n];
    if (n->type != JS_OBJ) continue;
    *o = *app;
    o->repo = ridx;
    if (!read_package(n, base, o) || !o->version_code || o->version_code >= app->version_code) continue;
    for (i = first; i < olds->n && olds->old[i].version_code != o->version_code; i++) {}
    if (i == olds->n) olds->n++;
  }
}

/* what was listed before stays, for a source that could not be reached or has nothing new */
static void keep_old(old_list *olds, u32 repo)
{
  u32 k;
  pl_lock();
  for (k = 0; k < g_st.nold && olds->n < ST_MAX_OLD; k++) if (g_st.old[k].repo == repo) olds->old[olds->n++] = g_st.old[k];
  pl_unlock();
}

static u32 keep_apps(u32 ridx, st_repo *repo, st_app *found, u32 nfound)
{
  u32 k;
  pl_lock();
  for (k = 0; k < g_st.napps; k++) {
    if (g_st.apps[k].repo != ridx) continue;
    if (nfound == ST_MAX_APPS) { repo->etag[0] = 0; break; }        /* not all of them: next time it is read whole */
    found[nfound++] = g_st.apps[k];
    repo->apps++;
  }
  pl_unlock();
  return nfound;
}

/* reads one repository index into "found" (capacity ST_MAX_APPS); returns the new
 * count. The older versions go into "olds". When the index is found at the other address alt_url gives, or on the
 * repository's default branch, repo->url becomes that address. */
static u32 read_index(u32 ridx, st_repo *repo, st_app *found, u32 nfound, old_list *olds)
{
  st_buf body;
  js_arena arena;
  js_node *root = 0, *n;
  char err[160], err2[160], alt[300], tag[sizeof repo->etag] = "";
  u32 skipped = 0, before = nfound;
  int rc;

  sb_init(&body);
  repo->loaded = 0; repo->apps = 0; repo->error[0] = 0;
  rc = fetch_index(repo->url, repo->etag, &body, &arena, &root, tag, err, sizeof err);
  if (rc == 2) {                                      /* nothing new there */
    sb_free(&body);
    repo->loaded = 1;
    nfound = keep_apps(ridx, repo, found, nfound);
    keep_old(olds, ridx);
    if (olds->n == ST_MAX_OLD) repo->etag[0] = 0;
    return nfound;
  }
  if (rc == 1 && repo->picked) st_copy(err, sizeof err, "There is no app list (spappstore.json) on this branch.");
  else if (rc == 1 && alt_url(repo->url, alt, sizeof alt) &&
      fetch_index(alt, 0, &body, &arena, &root, tag, err2, sizeof err2) == 0) {
    pl_log("repository %s is read from %s", repo->url, alt);
    st_copy(repo->url, sizeof repo->url, alt);
    rc = 0;
  }
  if (rc == 1 && !repo->picked && assumed_main(repo->url) && branches_read(repo) == 0 && repo->default_branch[0] &&
      branch_url(repo, repo->default_branch, alt, sizeof alt) && !st_eq(alt, repo->url) &&
      fetch_index(alt, 0, &body, &arena, &root, tag, err2, sizeof err2) == 0) {
    pl_log("repository %s is read from its default branch, %s", repo->url, alt);
    st_copy(repo->url, sizeof repo->url, alt);
    rc = 0;
  }
  if (rc) {
    st_copy(repo->error, sizeof repo->error, err);
    sb_free(&body);
    return nfound;
  }
  if (js_num(root, "format", 0) != 1) {
    st_copy(repo->error, sizeof repo->error, "This repository needs a newer version of the Store.");
    js_free(&arena); sb_free(&body);
    return nfound;
  }
  text_of(repo->name, sizeof repo->name, root, "name");
  n = js_get(root, "apps");
  for (n = (n && n->type == JS_ARR) ? n->child : 0; n; n = n->next) {
    st_app *a;
    if (nfound >= ST_MAX_APPS) { skipped++; continue; }
    a = &found[nfound];
    if (!index_app(n, repo->url, a)) { skipped++; continue; }
    a->repo = ridx;
    read_versions(n, repo->url, a, ridx, olds);
    nfound++;
  }
  repo->apps = nfound - before;
  repo->loaded = 1;
  st_copy(repo->etag, sizeof repo->etag, skipped || olds->n == ST_MAX_OLD ? "" : tag);        /* only for one that was taken over whole */
  if (skipped) st_fmt(repo->error, sizeof repo->error, "%u entries were skipped (incomplete or not allowed).", skipped);
  js_free(&arena);
  sb_free(&body);
  return nfound;
}

static int g_source_read;                             /* this refresh got through to the update source */

/* looks in the update source for a Store newer than this one, and for the older ones it lists */
static void check_update(old_list *olds)
{
  st_app *list, best;
  st_repo *src;
  u32 i, n, w, first = olds->n, newest = 0;
  if (!g_st.update_url[0]) return;
  list = pl_alloc(ST_MAX_APPS * sizeof(st_app));
  src = pl_alloc(sizeof *src);
  memset(&best, 0, sizeof best);
  if (list && src) {
    job_phase(g_refresh, PH_OWN_UPDATE, 0);
    channel_url(src->url, sizeof src->url);
    n = read_index(ST_REPO_SELF, src, list, 0, olds);
    g_source_read |= src->loaded;
    for (i = w = first; i < olds->n; i++)             /* older than this one, not only than the newest */
      if (olds->old[i].id == ST_STORE_ID && olds->old[i].version_code < ST_VERSION_CODE) { if (w != i) olds->old[w] = olds->old[i]; w++; }
    olds->n = w;
    for (i = 0; i < n; i++) {                         /* the newest there is older than this one: the other builds are too, and it goes first */
      if (list[i].id != ST_STORE_ID) continue;
      newest = list[i].version_code;
      if (newest >= ST_VERSION_CODE) continue;
      if (olds->n == ST_MAX_OLD) olds->n--;
      if (first > olds->n) break;
      for (w = olds->n++; w > first; w--) olds->old[w] = olds->old[w - 1];
      olds->old[first] = list[i];
    }
    if (!src->loaded) keep_old(olds, ST_REPO_SELF);
    for (i = 0; i < n; i++) {
      if (list[i].id == ST_STORE_ID && list[i].version_code > ST_VERSION_CODE && list[i].version_code > best.version_code && ihu_made_for(&list[i])) best = list[i];
    }
    pl_lock();
    if (stopped()) { pl_unlock(); pl_free(list); pl_free(src); return; }      /* the updates may come from elsewhere now */
    if (src->loaded) { g_st.update = best; g_st.update_newest = newest; }     /* not reached: an update found earlier is still there */
    else if (channel_possible() && st_find(src->error, "answered 404"))
      st_copy(src->error, sizeof src->error, g_st.channel[0] ? "This beta is not there any more. Choose another one." : "The latest release has no update for cars.");
    st_copy(g_st.update_error, sizeof g_st.update_error, src->loaded ? "" : src->error);
    pl_unlock();
    pl_log("Store updates: %s %s", src->loaded ? (best.id ? "newer version" : "this is the newest") : "could not look:",
           src->loaded ? best.version : src->error);
  }
  pl_free(list); pl_free(src);
}

/* which branches the repositories have that could be read; nothing else depends on it */
static void read_branches(u32 job, st_repo *repos, u32 nrepos, u32 edits)
{
  u32 i, today, seconds;
  int rc = 0;
  pl_now(&today, &seconds);
  for (i = 0; i < nrepos && rc >= 0 && !stopped(); i++) {
    if (repos[i].off || !github_name(repos[i].url, 0, 0) || (!repos[i].loaded && !repos[i].picked)) continue;
    if (!g_all && repos[i].branches[0] && repos[i].branches_day == today) continue;
    job_phase(job, PH_BRANCHES, 0);
    job_app(job, repos[i].name);
    rc = branches_read(&repos[i]);
    if (!rc) repos[i].branches_day = today;
  }
  pl_lock();
  if (edits == g_edits) {
    for (i = 0; i < nrepos; i++) {
      memcpy(g_st.repos[i].branches, repos[i].branches, sizeof repos[i].branches);
      memcpy(g_st.repos[i].default_branch, repos[i].default_branch, sizeof repos[i].default_branch);
      g_st.repos[i].no_branches = repos[i].no_branches;
      g_st.repos[i].branches_day = repos[i].branches_day;
    }
  }
  pl_unlock();
}

static void refresh_thread(void *arg)
{
  st_app *found = pl_alloc(ST_MAX_APPS * sizeof(st_app));
  st_repo *repos = pl_alloc(ST_MAX_REPOS * sizeof(st_repo));
  old_list *olds = pl_alloc(sizeof *olds);
  u32 job = (u32)(size_t)arg, i, k, nrepos, nfound = 0, attempt, edits;
  char asked[300];
  int changed = 0, used = 0;
  if (!found || !repos || !olds) { pl_free(found); pl_free(repos); pl_free(olds); job_end(job, "Out of memory."); return; }
  net_begin();
  g_refresh = job;
  g_source_read = 0;
  http_background(stopped);
  pl_lock();
  edits = g_edits;
  detect_ihu();
  nrepos = g_st.nrepos;
  memcpy(repos, g_st.repos, nrepos * sizeof(st_repo));      /* also if it is stopped before the first pass: read_branches writes back what is here */
  pl_unlock();
  for (attempt = 0; attempt < 2 && !stopped(); attempt++) {
    http_background(stopped);
    pl_net_blocked();                                 /* clear, so we only see this pass's result */
    nfound = olds->n = 0;
    changed = 0;
    pl_lock();
    if (edits == g_edits) memcpy(repos, g_st.repos, nrepos * sizeof(st_repo));       /* else it is stopped anyway */
    pl_unlock();
    check_update(olds);                               /* first of all: a newer Homebrew is offered while the rest is read */
    for (i = 0; i < nrepos; i++) {
      if (repos[i].off) continue;
      page_first(stopped);
      job_phase(g_refresh, PH_DOWNLOADING, 0);
      job_app(job, repos[i].url);
      st_copy(asked, sizeof asked, repos[i].url);
      nfound = read_index(i, &repos[i], found, nfound, olds);
      if (!repos[i].loaded) {                         /* not reached this time: what it listed before stays */
        nfound = keep_apps(i, &repos[i], found, nfound);
        keep_old(olds, i);
      }
      if (!st_eq(asked, repos[i].url)) {              /* found at a completed address: keep that one */
        for (k = 0; k < nrepos; k++) if (k != i && st_ieq(repos[k].url, repos[i].url)) break;
        if (k < nrepos) { st_copy(repos[i].url, sizeof repos[i].url, asked); repos[i].etag[0] = 0; }
        else changed = 1;
      }
      pl_log("repository %s: %u apps %s", repos[i].url, repos[i].apps, repos[i].error);
    }
    /* the unit's firewall turned the connections away: allow web access and try once more */
    if (attempt == 0 && pl_net_blocked() && !allow_active()) {
      job_phase(g_refresh, PH_ALLOWING, 0);
      if (allow_set(1) == 0) { pl_log("internet was blocked; added the firewall permit, trying again"); continue; }
    }
    break;
  }
  icons_known(found, nfound);
  pl_lock();
  if (edits == g_edits && !stopped()) {
    used = 1;
    memcpy(g_st.repos, repos, nrepos * sizeof(st_repo));
    if (changed) save_repos();
    memcpy(g_st.apps, found, nfound * sizeof(st_app));
    g_st.napps = nfound;
    memcpy(g_st.old, olds->old, olds->n * sizeof(st_app));
    g_st.nold = olds->n;
  } else pl_log("something else took the place of this refresh, what was read is not used");
  pl_unlock();
  read_branches(job, repos, nrepos, edits);           /* last: the apps can be seen already, and it is another host */
  for (i = k = 0; i < nrepos; i++) k |= repos[i].loaded;
  if (used && k) listed_save(repos, nrepos, found, nfound, olds->old, olds->n);
  pl_free(found); pl_free(repos); pl_free(olds);
  if (!stopped() && (g_all || !g_st.channels[0])) channels_read();       /* the same server as the branches */
  http_background(0);
  net_end();
  job_end(job, 0);
  if (used && k) icons_start();                       /* the pictures come in after the list */
  if (used && (k || g_source_read) && !background_runs()) notify_look();      /* a round tells at its end what it has left */
  telemetry_after_refresh(k || g_source_read);
}

int store_start_refresh(int all)
{
  int rc;
  pl_lock();
  rc = job_start(JOB_REFRESH, refresh_thread);
  if (!rc) g_all = all;
  pl_unlock();
  return rc;
}
