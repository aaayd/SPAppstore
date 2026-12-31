/* address.c - how a repository address is typed, kept and shown. */
#include "util/util.h"
#include "util/zip.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

static int safe_word(const char *s, u32 n)
{
  u32 i;
  if (!n) return 0;
  for (i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.')) return 0;
  }
  return 1;
}

int safe_ref(const char *s)                    /* a branch, or a branch and a folder */
{
  u32 i, n = st_len(s);
  if (!n || s[0] == '/') return 0;
  for (i = 0; i < n; i++) if (s[i] != '/' && !safe_word(s + i, 1)) return 0;
  return 1;
}

static int ends_with(const char *s, const char *tail)
{
  u32 a = st_len(s), b = st_len(tail);
  return a >= b && st_ieq(s + a - b, tail);
}

/* g is "user/repo", "user/repo@branch" or "user/repo/tree/branch[/folder]" (changed in place) */
static int github_address(char *g, char *out, u32 cap)
{
  const char *ref = "main";
  char *repo;
  u32 i;
  for (repo = g; *repo && *repo != '/'; repo++) {}
  if (!*repo) return 0;
  *repo++ = 0;
  for (i = 0; repo[i] && repo[i] != '/' && repo[i] != '@'; i++) {}
  if (repo[i] == '@') { repo[i] = 0; ref = repo + i + 1; }
  else if (repo[i] == '/') {
    repo[i] = 0;
    ref = repo + i + 1;
    if (!st_istarts(ref, "tree/") && !st_istarts(ref, "blob/")) return 0;
    ref += 5;
  }
  if (ends_with(repo, ".git")) repo[st_len(repo) - 4] = 0;
  if (!safe_word(g, st_len(g)) || !safe_word(repo, st_len(repo)) || !safe_ref(ref)) return 0;
  st_fmt(out, cap, "https://raw.githubusercontent.com/%s/%s/%s%s", g, repo, ref,
         ends_with(ref, ".json") ? "" : "/spappstore.json");
  return 1;
}

/* What people type, and what it is read as:
 *   user/repo, user/repo@branch                  that GitHub repository's spappstore.json
 *   github.com/user/repo[/tree/branch[/folder]]  the same, as copied from a browser
 *   example.org/apps                             a web address typed without https://
 *   https://...                                  used as given
 * An address that names a folder rather than an index is completed when it is
 * first read (see alt_url). */
void expand_repo(const char *in, char *out, u32 cap)
{
  char buf[300];
  const char *q;
  u32 n, i;
  int scheme = 0, host = 0;
  st_copy(buf, sizeof buf, in);
  n = st_len(buf);
  while (n && (buf[n - 1] == ' ' || buf[n - 1] == '\t' || buf[n - 1] == '/')) buf[--n] = 0;
  st_copy(out, cap, buf);
  q = buf;
  if (st_istarts(q, "https://")) { q += 8; scheme = 1; }
  else if (st_find(q, "://")) return;                 /* any other scheme: left for the check to refuse */
  if (st_istarts(q, "www.github.com/")) q += 4;
  if (st_istarts(q, "github.com/")) { github_address(buf + (q - buf) + 11, out, cap); return; }
  if (scheme) return;
  for (i = 0; q[i] && q[i] != '/'; i++) if (q[i] == '.' || q[i] == ':') host = 1;
  if (host || st_ieq(q, "localhost") || st_istarts(q, "localhost/")) st_fmt(out, cap, "https://%s", q);
  else github_address(buf, out, cap);                 /* GitHub user names have no dots */
}

/* The shortest thing a user could type for this address. It is what the screen
 * shows, and expand_repo turns it back into the address:
 *   https://raw.githubusercontent.com/user/repo/main/spappstore.json -> user/repo
 *   .../user/repo/dev/spappstore.json                                -> user/repo@dev
 *   https://example.org/apps/spappstore.json                         -> example.org/apps */
void repo_label(const char *url, char *out, u32 cap)
{
  static const char RAW[] = "https://raw.githubusercontent.com/", IDX[] = "/spappstore.json";
  char buf[300];
  char *user, *repo, *ref, *p;
  u32 n;
  st_copy(out, cap, url);
  if (!st_istarts(url, "https://")) return;
  st_copy(buf, sizeof buf, url);
  n = st_len(buf);
  if (ends_with(buf, IDX)) buf[n - (sizeof IDX - 1)] = 0;
  else if (st_istarts(buf, RAW)) { st_copy(out, cap, buf + 8); return; }
  if (st_istarts(buf, RAW)) {
    user = buf + sizeof RAW - 1;
    for (repo = user; *repo && *repo != '/'; repo++) {}
    for (ref = *repo ? repo + 1 : repo; *ref && *ref != '/'; ref++) {}
    if (*repo && *ref && ref[1]) {
      *repo++ = 0; *ref++ = 0;
      for (p = ref; *p && *p != '/'; p++) {}
      if (*p) st_fmt(out, cap, "github.com/%s/%s/tree/%s", user, repo, ref);       /* a folder of the repository */
      else if (st_eq(ref, "main") || st_eq(ref, "master")) st_fmt(out, cap, "%s/%s", user, repo);
      else st_fmt(out, cap, "%s/%s@%s", user, repo, ref);
      return;
    }
  }
  st_copy(out, cap, buf + 8);                         /* any other host: without https:// and the file name */
}

u32 github_name(const char *url, char *name, u32 cap)
{
  static const char RAW[] = "https://raw.githubusercontent.com/";
  u32 i = sizeof RAW - 1, slashes = 0;
  if (!st_istarts(url, RAW)) return 0;
  for (; url[i]; i++) {
    if (url[i] != '/' || ++slashes < 2) continue;
    if (name) st_copy(name, i - (sizeof RAW - 1) + 1 < cap ? i - (sizeof RAW - 1) + 1 : cap, url + sizeof RAW - 1);
    return url[i + 1] ? i + 1 : 0;
  }
  return 0;
}

static u32 name_sum(const char *name)
{
  char t[200];
  u32 i;
  for (i = 0; name[i] && i < sizeof t; i++) t[i] = st_lower(name[i]);
  return st_crc32(0, (const u8 *)t, i);
}

void repo_names_of(repo_names *all)
{
  char name[200];
  u32 i;
  for (i = all->n = 0; i < g_st.nrepos; i++) if (github_name(g_st.repos[i].url, name, sizeof name)) all->sum[all->n++] = name_sum(name);
}

int repo_named(const repo_names *all, const char *full)
{
  u32 i, sum = name_sum(full);
  for (i = 0; i < all->n && all->sum[i] != sum; i++) {}
  return i < all->n;
}

/* Where else to look when "url" holds no index: spappstore.json in the folder it
 * names, or the "master" branch where "main" was assumed. 0 when there is nowhere. */
int alt_url(const char *url, char *out, u32 cap)
{
  static const char MAIN[] = "/main/spappstore.json";
  u32 n = st_len(url);
  if (st_find(url, "?") || st_find(url, "#")) return 0;
  if (ends_with(url, MAIN)) {
    n -= sizeof MAIN - 1;
    st_copy(out, cap < n + 1 ? cap : n + 1, url);
    st_cat(out, cap, "/master/spappstore.json");
    return 1;
  }
  if (ends_with(url, ".json")) return 0;
  while (n && url[n - 1] == '/') n--;
  st_copy(out, cap < n + 1 ? cap : n + 1, url);
  st_cat(out, cap, "/spappstore.json");
  return 1;
}
