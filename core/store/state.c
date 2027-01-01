/* state.c - everything the screen shows, as JSON. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

/* The older versions by their ID, made for each state: every app asks for its own. First of a chain, and the next in it, plus one; in the
 * order of the list. With the lock held */
#define CHAINS 64u
static u8 g_first[CHAINS], g_next[ST_MAX_OLD];

static void versions_index(void)
{
  u32 i;
  memset(g_first, 0, sizeof g_first);
  for (i = g_st.nold; i-- > 0; ) { u8 *first = &g_first[g_st.old[i].id % CHAINS]; g_next[i] = *first; *first = (u8)(i + 1u); }
}

/* is there a folder of an app that the Store did not install. The disk is asked every few seconds only, not for each app with each state */
static int folder_there(st_app *a, const char *root)
{
  u32 now = pl_ticks();
  if (!a->folder || now - a->folder_at > 5000u) { a->folder = pl_exists(root) ? 1 : 2; a->folder_at = now; }
  return a->folder == 1;
}

/* the older versions that can be installed; repo ST_REPO_SELF: of the Store itself */
static void versions_json(st_buf *b, const char *key, u32 repo, u32 id)
{
  u32 i, n = 0;
  sb_fmt(b, ",\"%s\":[", key);
  for (i = g_first[id % CHAINS]; i; i = g_next[i - 1]) {
    st_app *o = &g_st.old[i - 1];
    if (o->repo != repo || o->id != id) continue;
    sb_fmt(b, "%s{\"versionCode\":%u,\"size\":%u,\"supported\":%s,\"version\":", n++ ? "," : "", o->version_code, o->size,
           (repo == ST_REPO_SELF ? ihu_made_for(o) : ihu_ok(o)) ? "true" : "false");
    sb_json(b, o->version);
    sb_str(b, "}");
  }
  sb_str(b, "]");
}

void store_state_json(st_buf *b)
{
  char root[300];
  char label[300];
  const char *p, *sep;
  st_proxy proxy;
  u32 i;
  http_proxy_get(&proxy);
  pl_lock();
  versions_index();
  sb_fmt(b, "{\"version\":\"%s\",\"storeId\":\"0x%08X\",\"roots\":%u,\"restartNeeded\":%s,\"freeMb\":%d,",
         ST_VERSION, ST_STORE_ID, (u32)g_st.roots, g_st.restart_needed ? "true" : "false", pl_free_mb(g_st.qt_root));
  sb_fmt(b, "\"job\":{\"running\":%s,\"live\":%s,\"done\":%u,\"total\":%u,\"kind\":", g_st.job.running ? "true" : "false", g_st.job.live ? "true" : "false",
         g_st.job.done, g_st.job.total);
  sb_json(b, job_kind_name(g_st.job.kind));
  sb_str(b, ",\"phase\":"); sb_json(b, job_phase_name(g_st.job.phase));
  sb_str(b, ",\"app\":"); sb_json(b, g_st.job.app);
  sb_fmt(b, ",\"cancel\":%s", job_may_cancel() ? "true" : "false");
  sb_str(b, ",\"error\":"); sb_json(b, g_st.job.error);
  ihu_text(g_st.ihu, label, sizeof label);
  sb_fmt(b, "},\"ihu\":\"%s\"", label);
  ihu_text(g_st.ihu_can, label, sizeof label);
  sb_fmt(b, ",\"ihuCan\":\"%s\",\"board\":\"%s\",\"ihuAny\":%s", label, g_st.board, g_st.ihu_any ? "true" : "false");
  sb_fmt(b, ",\"autostart\":\"0x%08X\"", autostart_id());
  sb_fmt(b, ",\"addAsk\":%s,\"installAsk\":%s,\"uninstallAsk\":%s", g_st.unasked[ASK_ADD] ? "false" : "true", g_st.unasked[ASK_INSTALL] ? "false" : "true",
         g_st.unasked[ASK_UNINSTALL] ? "false" : "true");
  sb_fmt(b, ",\"logDays\":%u,\"details\":%s,\"mood\":%s,\"autoAdd\":%s,\"view\":\"%s\"", g_st.log_days, g_st.details ? "true" : "false", g_st.mood_off ? "false" : "true", g_st.auto_add ? "true" : "false", store_view_name());
  sb_fmt(b, ",\"canLeave\":true,\"canReset\":true,\"stayed\":%s", leave_stayed() ? "true" : "false");
  sb_fmt(b, ",\"proxy\":{\"on\":%s,\"port\":%u,\"host\":", proxy.on ? "true" : "false", (u32)proxy.port);
  sb_json(b, proxy.host);
  sb_str(b, "}");
  sb_fmt(b, ",\"allowed\":%s", allow_active() ? "true" : "false");
  sb_fmt(b, ",\"update\":{\"source\":%s,\"available\":%s,\"pending\":%s,\"size\":%u,\"version\":",
         g_st.update_url[0] ? "true" : "false", g_st.update.id ? "true" : "false", g_st.update_pending ? "true" : "false",
         g_st.update.size);
  sb_json(b, g_st.update.version);
  sb_str(b, ",\"error\":"); sb_json(b, g_st.update_error);
  sb_fmt(b, ",\"offline\":%s", http_lost(g_st.update_error) ? "true" : "false");       /* that, and not what the server said */
  sb_fmt(b, ",\"newestCode\":%u,\"canBeta\":%s,\"channel\":", g_st.update_newest, channel_possible() ? "true" : "false");
  sb_json(b, g_st.channel);
  sb_str(b, ",\"channels\":[");
  for (p = g_st.channels, sep = ""; branch_next(&p, label, sizeof label); sep = ",") { sb_str(b, sep); sb_json(b, label); }
  sb_str(b, "]");
  versions_json(b, "older", ST_REPO_SELF, ST_STORE_ID);
  previous_json(b, ST_STORE_ID);
  sb_str(b, "}");
  usb_json(b);
  discover_json(b);
  queue_json(b);
  background_json(b);
  telemetry_json(b);
  language_json(b);
  notify_json(b);
  sb_str(b, ",\"repos\":[");
  for (i = 0; i < g_st.nrepos; i++) {
    st_repo *r = &g_st.repos[i];
    sb_fmt(b, "%s{\"index\":%u,\"apps\":%u,\"loaded\":%s,\"on\":%s,\"auto\":%s,\"url\":", i ? "," : "", i, r->apps, r->loaded ? "true" : "false", r->off ? "false" : "true", auto_is(r->url) ? "true" : "false");
    sb_json(b, r->url);
    repo_label(r->url, label, sizeof label);
    sb_str(b, ",\"label\":"); sb_json(b, label);
    sb_str(b, ",\"name\":"); sb_json(b, r->name);
    sb_str(b, ",\"error\":"); sb_json(b, r->error);
    sb_fmt(b, ",\"offline\":%s", http_lost(r->error) ? "true" : "false");
    branch_of(r, label, sizeof label);
    sb_str(b, ",\"branch\":"); sb_json(b, label);
    sb_str(b, ",\"defaultBranch\":"); sb_json(b, r->default_branch);
    sb_fmt(b, ",\"noBranches\":%s,\"branches\":[", r->no_branches ? "true" : "false");
    for (p = r->branches, sep = ""; branch_next(&p, label, sizeof label); sep = ",") { sb_str(b, sep); sb_json(b, label); }
    sb_str(b, "]}");
  }
  sb_str(b, "],\"apps\":[");
  for (i = 0; i < g_st.napps; i++) {
    st_app *a = &g_st.apps[i];
    st_inst *s = store_installed(a->id), *other = store_conflict(a, g_st.repos[a->repo].url);
    const char *state = "available";
    app_root(root, sizeof root, a->id);
    if (a->id == ST_STORE_ID) state = "self";
    else if (other) state = "conflict";                /* another app has its ID */
    else if (s) state = (a->version_code > s->version_code) ? "update" : "installed";
    else if (folder_there(a, root)) state = unrecorded(a);                        /* on the unit all the same */
    else a->lost_looked = 0;
    sb_fmt(b, "%s{\"repo\":%u,\"id\":\"0x%08X\",\"size\":%u,\"versionCode\":%u,\"state\":\"%s\",\"name\":",
           i ? "," : "", a->repo, a->id, a->size, a->version_code, state);
    sb_json(b, a->name);
    sb_str(b, ",\"version\":"); sb_json(b, a->version);
    sb_str(b, ",\"summary\":"); sb_json(b, a->summary);
    sb_str(b, ",\"author\":"); sb_json(b, a->author);
    ihu_text(a->ihu, label, sizeof label);
    sb_fmt(b, ",\"supported\":%s,\"madeFor\":%s,\"ihu\":\"%s\"", ihu_ok(a) ? "true" : "false", ihu_made_for(a) ? "true" : "false", a->ihu == IHU_ALL ? "" : label);
    sb_fmt(b, ",\"page\":%s", a->page[0] || a->changes[0] ? "true" : "false");       /* it has one from its author */
    sb_str(b, ",\"installedVersion\":"); sb_json(b, s ? s->version : st_eq(state, "lost") ? a->lost : "");
    sb_str(b, ",\"conflict\":"); sb_json(b, other ? other->name : "");
    versions_json(b, "versions", a->repo, a->id);
    if (g_st.details) {
      sb_str(b, ",\"url\":"); sb_json(b, a->url);
      sb_str(b, ",\"sha256\":"); sb_json(b, a->sha256);
      sb_str(b, ",\"folder\":"); sb_json(b, s && !other ? root : "");
    }
    icon_json(b, a, other ? 0 : s);
    sb_str(b, "}");
  }
  sb_str(b, "],\"installed\":[");
  for (i = 0; i < g_st.ninst; i++) {
    st_inst *s = &g_st.inst[i];
    sb_fmt(b, "%s{\"id\":\"0x%08X\",\"versionCode\":%u,\"name\":", i ? "," : "", s->id, s->version_code);
    sb_json(b, s->name);
    sb_str(b, ",\"version\":"); sb_json(b, s->version);
    sb_str(b, ",\"repo\":"); sb_json(b, s->repo);
    repo_label(s->repo, label, sizeof label);
    sb_str(b, ",\"repoLabel\":"); sb_json(b, label);
    if (g_st.details) { app_root(root, sizeof root, s->id); sb_str(b, ",\"folder\":"); sb_json(b, root); }
    icon_json(b, 0, s);
    previous_json(b, s->id);
    if (s->used) sb_str(b, ",\"inUse\":true");         /* the unit does not remove it now */
    sb_str(b, "}");
  }
  sb_str(b, "]}");
  pl_unlock();
}
