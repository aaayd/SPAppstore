/* language.c - the language of the screen. English is in the program itself. Each other one is a file, <id>.json:
 *
 *   <app>\qml\lang     those that come with Homebrew
 *   <data>\lang        the user's own. An update leaves them alone, and one with the same name takes the place of ours
 *   <data>\language    the one that was chosen, "en" for English; not there: the unit's, which the screen finds out
 *
 * The service only finds them and hands them out. The screen translates (qml/Words.js). */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define MOST 64u
#define WAS_HANS "zh-CN"                               /* what zh-Hans was called in 1.7. An update leaves that file behind */
#define FILE_MAX (256u * 1024u)

static struct { char id[12], name[40]; int own; } g_lang[MOST];
static u32 g_n;
static char g_id[12];

static int id_ok(const char *id)
{
  u32 i;
  for (i = 0; id[i]; i++) if (!((id[i] >= 'a' && id[i] <= 'z') || (id[i] >= 'A' && id[i] <= 'Z') || id[i] == '-')) return 0;
  return i >= 2 && i < sizeof g_id;
}

static void lang_path(char *out, u32 cap, const char *id, int own)
{
  if (own) st_fmt(out, cap, "%s\\lang\\%s.json", g_st.data_dir, id);
  else st_fmt(out, cap, "%s\\qml\\lang\\%s.json", g_st.app_dir, id);
}

static int find(const char *id)
{
  u32 i;
  for (i = 0; i < g_n; i++) if (st_eq(g_lang[i].id, id)) return (int)i;
  return -1;
}

static void look_one(void *ctx, const char *file, int isdir)
{
  char id[12], path[300], *t;
  u32 n = st_len(file), size = 0;
  js_arena a;
  js_node *j;
  if (isdir || n < 7 || n - 5 >= sizeof id || !st_ieq(file + n - 5, ".json")) return;
  st_copy(id, n - 4, file);
  if (!id_ok(id) || st_eq(id, "en") || find(id) >= 0 || (!*(int *)ctx && st_eq(id, WAS_HANS))) return;
  if (g_n == MOST) { pl_log("languages: there are more than %u", MOST); return; }
  lang_path(path, sizeof path, id, *(int *)ctx);
  t = pl_read_all(path, &size, FILE_MAX);
  if (!t) { pl_log("languages: %s cannot be read, or is too large", path); return; }
  j = js_parse(t, size, &a);
  if (j && js_get(j, "words") && js_str(j, "name", "")[0]) {
    st_copy(g_lang[g_n].id, sizeof g_lang[0].id, id);
    st_copy(g_lang[g_n].name, sizeof g_lang[0].name, js_str(j, "name", ""));
    g_lang[g_n++].own = *(int *)ctx;
  } else pl_log("languages: %s is no language file", path);
  if (j) js_free(&a);
  pl_free(t);
}

void language_load(void)
{
  char path[300], *t;
  u32 n = 0;
  int own;
  g_n = 0;
  data_path(path, sizeof path, "lang");
  own = 1; pl_list(path, look_one, &own);             /* first: ours with the same name is then not taken */
  st_fmt(path, sizeof path, "%s\\qml\\lang", g_st.app_dir);
  own = 0; pl_list(path, look_one, &own);
  data_path(path, sizeof path, "language");
  t = pl_read_all(path, &n, sizeof g_id - 1);
  g_id[0] = 0;
  if (t && (st_eq(t, "en") || (id_ok(t) && find(t) >= 0))) st_copy(g_id, sizeof g_id, t);
  else if (t && st_eq(t, WAS_HANS) && find("zh-Hans") >= 0) st_copy(g_id, sizeof g_id, "zh-Hans");
  pl_free(t);
  pl_log("language: %s, %u besides English", g_id[0] ? g_id : "automatic", g_n);
}

const char *language_set(const char *id)
{
  char path[300];
  if (id[0] && !st_eq(id, "en") && find(id) < 0) return "There is no such language.";
  data_path(path, sizeof path, "language");
  if (id[0] ? pl_write_all(path, id, st_len(id)) : pl_exists(path) && pl_delete(path)) return "The choice could not be saved.";
  pl_lock(); st_copy(g_id, sizeof g_id, id); pl_unlock();
  pl_log("language: %s", id[0] ? id : "automatic");
  return 0;
}

/* the whole file of one, or 0; to be freed */
void *language_file(const char *id, u32 *n)
{
  char path[300];
  int i = find(id);
  if (i < 0) return 0;
  lang_path(path, sizeof path, id, g_lang[i].own);
  return pl_read_all(path, n, FILE_MAX);
}

/* with the lock held */
void language_json(st_buf *b)
{
  u32 i;
  sb_fmt(b, ",\"language\":\"%s\",\"languages\":[", g_id);
  for (i = 0; i < g_n; i++) {
    sb_fmt(b, "%s{\"id\":\"%s\",\"name\":", i ? "," : "", g_lang[i].id);
    sb_json(b, g_lang[i].name);
    sb_str(b, "}");
  }
  sb_str(b, "]");
}
