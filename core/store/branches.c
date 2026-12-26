/* branches.c - which branches a GitHub repository has, and moving to another one.
 *
 * Asked the way git itself asks (github.com/<user>/<repo>.git/info/refs), which needs no account and has no
 * hourly limit, unlike GitHub's API. The answer is a list of lines, each with its length in four hex digits
 * in front: HEAD first, with the default branch named among git's capabilities, then refs/heads/... in
 * alphabetical order, then everything else, which can be megabytes and is not waited for. The tags come last
 * and are asked for the same way (channel.c). */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

#define BRANCH_NAME_MAX 100u
#define ANSWER_MAX (64u * 1024u * 1024u)             /* nothing of it is kept, and it is read only as far as the branches */
#define REST_MAX 32768u                              /* with a short rest the connection is of use for the next one; a new one costs more */

typedef struct {
  const char *prefix;                                 /* which refs */
  st_repo *repo;                                      /* gets the default branch; 0: not wanted */
  char *list;                                         /* their names without the prefix, one to a line */
  u32 cap;
  char line[1200];                                    /* what is kept of the current line */
  u32 need, have;                                     /* its length, and how much of it has come */
  int heads, over, bad;
  u32 rest;                                           /* what came after that */
} refs_t;

static int line_done(refs_t *r)
{
  static const char SYM[] = "symref=HEAD:refs/heads/";
  st_repo *repo = r->repo;
  char *ref, *caps, *end;
  u32 n = r->have < sizeof r->line - 1 ? r->have : (u32)sizeof r->line - 1, i;
  r->line[n] = 0;
  if (n < 42 || r->line[0] == '#' || r->line[40] != ' ') return 0;
  ref = r->line + 41;
  for (end = ref; *end && *end != '\n'; end++) {}     /* the capabilities stand behind a zero byte */
  if (repo && end < r->line + n && !*end) {
    for (caps = end + 1; caps < r->line + n && !st_starts(caps, SYM); caps++) {}
    if (caps < r->line + n) {
      caps += sizeof SYM - 1;
      for (i = 0; caps[i] && caps[i] != ' ' && caps[i] != '\n'; i++) {}
      caps[i] = 0;
      if (i <= BRANCH_NAME_MAX && safe_ref(caps)) {
        st_copy(repo->default_branch, sizeof repo->default_branch, caps);
        st_copy(r->list, r->cap, caps);         /* the default one comes first */
      }
    }
  }
  *end = 0;
  if (!st_starts(ref, r->prefix)) { r->over = r->heads; return r->over; }
  r->heads = 1;
  ref += st_len(r->prefix);
  n = st_len(ref);
  if (n > BRANCH_NAME_MAX || !safe_ref(ref) || (repo && st_eq(ref, repo->default_branch))) return 0;
  if (st_len(r->list) + n + 2 > r->cap) { r->over = 1; return 1; }     /* the rest can be typed */
  if (r->list[0]) st_cat(r->list, r->cap, "\n");
  st_cat(r->list, r->cap, ref);
  return 0;
}

static int refs_data(void *ctx, const u8 *p, u32 n)
{
  refs_t *r = ctx;
  u32 i;
  if (r->over) return (r->rest += n) > REST_MAX;
  for (i = 0; i < n; i++) {
    if (r->have < 4 && !r->need) {
      r->line[r->have++] = (char)p[i];
      if (r->have < 4) continue;
      {
        char hex[8] = "0x";
        r->line[4] = 0;
        st_cat(hex, sizeof hex, r->line);
        if (!st_parse_u32(hex, &r->need)) { r->bad = 1; return 1; }
      }
      r->have = 0;
      if (r->need <= 4) r->need = 0;                  /* "0000" separates parts */
      else r->need -= 4;
      continue;
    }
    if (r->have < sizeof r->line - 1) r->line[r->have] = (char)p[i];
    if (++r->have == r->need) {
      int stop = line_done(r);
      r->need = r->have = 0;
      if (stop) return (r->rest = n - i) > REST_MAX;
    }
  }
  return 0;
}

/* asks github.com for the refs of "user/repo". 0: done; -1: it could not be reached; 1: it gave no list */
static int refs_ask(refs_t *r, const char *name, char *err, u32 errcap)
{
  char url[300];
  st_sink sink;
  st_fmt(url, sizeof url, "https://github.com/%s.git/info/refs?service=git-upload-pack", name);
  memset(&sink, 0, sizeof sink);
  sink.data = refs_data; sink.ctx = r; sink.max = ANSWER_MAX;
  err[0] = 0;
  if (http_get(url, &sink, err, errcap) && !r->over) return sink.status ? 1 : -1;
  return 0;
}

/* the tags that begin with "prefix" (refs/tags/...), without it, one to a line; as refs_ask */
int tags_read(const char *name, const char *prefix, char *list, u32 cap)
{
  refs_t *r = pl_alloc(sizeof *r);
  char err[160] = "Out of memory.";
  int rc = -1;
  list[0] = 0;
  if (r) {
    r->prefix = prefix; r->list = list; r->cap = cap;
    rc = refs_ask(r, name, err, sizeof err);
    if (!rc && r->bad) { rc = 1; st_copy(err, sizeof err, "not a list of tags"); }
  }
  if (rc) pl_log("tags of %s: %s", name, err);
  pl_free(r);
  return rc;
}

/* fills in the branches of a GitHub repository. 0: done, or not on GitHub; -1: github.com could not be
 * reached; 1: it gave no list. What was known before stays unless there is something newer. */
int branches_read(st_repo *repo)
{
  st_repo *now;
  refs_t *r;
  char name[200], err[160];
  int rc = 0;
  if (!github_name(repo->url, name, sizeof name)) return 0;
  now = pl_alloc(sizeof *now);
  r = pl_alloc(sizeof *r);
  if (now && r) {
    r->prefix = "refs/heads/"; r->repo = now; r->list = now->branches; r->cap = sizeof now->branches;
    rc = refs_ask(r, name, err, sizeof err);
    if (!rc && (r->bad || !now->branches[0])) { rc = 1; st_copy(err, sizeof err, "no branches in the answer"); }
    if (!rc) {
      st_copy(repo->branches, sizeof repo->branches, now->branches);
      st_copy(repo->default_branch, sizeof repo->default_branch, now->default_branch);
    }
    repo->no_branches = rc != 0;
    pl_log("branches of %s: %s", name, rc ? err : "read");
  }
  pl_free(now); pl_free(r);
  return rc;
}

/* one name of the list at *p, which moves on; 0 at the end */
int branch_next(const char **p, char *out, u32 cap)
{
  u32 n = 0;
  if (!**p) return 0;
  while (**p && **p != '\n') { if (n + 1 < cap) out[n++] = **p; (*p)++; }
  if (**p) (*p)++;
  out[n] = 0;
  return 1;
}

/* the branch an address is on; "" when it is not on GitHub. A branch may have slashes in its name, and a
 * folder may follow it: the longest known branch that fits is the one. */
void branch_of(const st_repo *repo, char *out, u32 cap)
{
  char name[BRANCH_NAME_MAX + 4];
  const char *p = repo->branches, *ref;
  u32 at = github_name(repo->url, 0, 0), i, best = 0;
  out[0] = 0;
  if (!at) return;
  ref = repo->url + at;
  while (branch_next(&p, name, sizeof name - 1)) {
    i = st_len(name);
    if (i > best && st_starts(ref, name) && ref[i] == '/') best = i;
  }
  if (!best) while (ref[best] && ref[best] != '/') best++;
  st_copy(out, best + 1 < cap ? best + 1 : cap, ref);
}

/* moves the address to a branch, keeping the folder. 0 when it does not fit */
int branch_url(const st_repo *repo, const char *branch, char *out, u32 cap)
{
  char now[200];
  u32 at = github_name(repo->url, 0, 0);
  branch_of(repo, now, sizeof now);
  if (!at || st_len(repo->url) - st_len(now) + st_len(branch) + 1 > cap) return 0;
  st_copy(out, at + 1, repo->url);
  st_cat(out, cap, branch);
  st_cat(out, cap, repo->url + at + st_len(now));
  return 1;
}
