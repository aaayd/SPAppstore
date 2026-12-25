/* usb.c - apps, and the Store itself, from VBFs on a USB stick.
 *
 * These are the same files that the unit's own software download takes; installed here they need no waiting and no
 * restart. The list shows one folder at a time, with the folders in it; the first one is the top of all sticks
 * together. Looking at it reads only what the list shows: which app a VBF holds, its name, version and picture.
 * Everything else is checked when it is installed, which is done like a download: package.c, install.c, selfupdate.c.
 * Such a VBF comes from nobody in particular: there is no repository that says what its checksum should be, only the
 * checksums inside it. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/vbf.h"
#include "store/store.h"
#include "store/internal.h"

#define FILES_MAX 32
#define DIRS_MAX 64
#define DIR_CAP 240                                   /* longest path of a folder; the file's name comes after it */

typedef struct { st_app app; char file[260], problem[200]; } usb_file;    /* app.url: the path; problem: why it is of no use */
typedef struct { char path[DIR_CAP]; } usb_dir;
static struct { usb_file *f; usb_dir *d; u32 n, nd, more, look; int looking, stick; char dir[DIR_CAP], next[DIR_CAP]; } g_usb;     /* dir: the folder shown, "" = the top; next: the one being read */

/* ---- sticks: root folders \UH<number>, there while they are plugged in ------------------------ */

static void stick(void *ctx, const char *name, int isdir)
{
  sticks_t *s = ctx;
  if (isdir && s->n < 4 && st_len(name) < sizeof s->names[0] && st_starts(name, "UH") && name[2] >= '0' && name[2] <= '9')
    st_copy(s->names[s->n++], sizeof s->names[0], name);
}

void sticks_find(sticks_t *s)
{
  memset(s, 0, sizeof *s);
  pl_list("", stick, s);
}

/* ---- looking ---------------------------------------------------------------------------------- */

typedef struct { usb_file *f; usb_dir *d; u32 n, nd, more; const char *dir; } look_ctx;

static const char *base_name(const char *path)
{
  const char *p = path;
  for (; *path; path++) if (*path == '\\') p = path + 1;
  return p;
}

static int before(const char *a, const char *b)       /* in the alphabet, whatever the case */
{
  while (*a && st_lower(*a) == st_lower(*b)) { a++; b++; }
  return (u8)st_lower(*a) < (u8)st_lower(*b);
}

static void look_one(void *vctx, const char *name, int isdir)
{
  look_ctx *c = vctx;
  usb_file *f;
  u32 n = st_len(name), i;
  if (isdir) {
    if (name[0] == '.' || name[0] == '$' || st_ieq(name, "System Volume Information")) return;     /* the PC's own */
    if (c->nd >= DIRS_MAX || n + st_len(c->dir) + 2 > DIR_CAP) { c->more++; return; }
    for (i = c->nd++; i && before(name, base_name(c->d[i - 1].path)); i--) c->d[i] = c->d[i - 1];
    st_fmt(c->d[i].path, DIR_CAP, "%s\\%s", c->dir, name);
    return;
  }
  if (n < 5 || !st_ieq(name + n - 4, ".vbf") || st_starts(name, "._")) return;     /* "._": what a Mac leaves behind */
  if (c->n >= FILES_MAX) { c->more++; return; }
  for (i = c->n++; i && before(name, c->f[i - 1].file); i--) c->f[i] = c->f[i - 1];
  f = &c->f[i];
  memset(f, 0, sizeof *f);
  st_copy(f->file, sizeof f->file, name);
  utf8_trim(f->file);
  if (n + st_len(c->dir) + 2 > sizeof f->app.url || n >= sizeof f->file) st_copy(f->problem, sizeof f->problem, "Its file name is too long.");
  else st_fmt(f->app.url, sizeof f->app.url, "%s\\%s", c->dir, name);
}

/* what the list shows of one file */
static void look_into(usb_file *f, u32 look, u32 k)
{
  static const char *const PARTS[] = { "ManifestFile.ini", "icon.png", "tile_icon.png", "app_pane.png" };   /* pictures: as in icons.c */
  st_buf part[4];
  st_manifest *m = pl_alloc(sizeof *m);
  char path[320];
  pl_file file;
  u32 i, id = 0, mid = 0;
  for (i = 0; i < 4; i++) sb_init(&part[i]);
  file = pl_open(f->app.url, 0);
  f->app.size = file ? pl_size(file) : 0;
  pl_close(file);
  if (!m) st_copy(f->problem, sizeof f->problem, "Out of memory.");
  else if (vbf_look(f->app.url, PARTS, part, 4, ST_ICON_MAX, &id, f->problem, sizeof f->problem)) {}
  else if (!part[0].len) st_copy(f->problem, sizeof f->problem, "The app in it has no ManifestFile.ini.");
  else {
    manifest_read((const u8 *)part[0].p, part[0].len, m);
    if (!st_parse_u32(m->id, &mid) || !mid || mid != id) st_copy(f->problem, sizeof f->problem, "The app in it does not have the ID that the VBF installs it under.");
    if (!st_parse_u32(m->version, &f->app.version_code)) f->app.version_code = 0;
    f->app.repo = ST_REPO_SELF;
    f->app.id = id;
    f->app.ihu = IHU_ALL;
    st_copy(f->app.name, sizeof f->app.name, id == ST_STORE_ID ? "Homebrew" : m->name);
    st_copy(f->app.version, sizeof f->app.version, m->build[0] ? m->build : m->version);
    for (i = 1; i < 4 && !f->app.has_icon; i++) {
      if (!icon_png((const u8 *)part[i].p, part[i].len)) continue;
      st_fmt(path, sizeof path, "%s\\usb\\%u-%u.png", g_st.data_dir, look, k);
      f->app.has_icon = pl_write_all(path, part[i].p, part[i].len) == 0;
    }
  }
  for (i = 0; i < 4; i++) sb_free(&part[i]);
  pl_free(m);
  pl_log("usb: %s: 0x%08X %s %s (%u) %s", f->app.url, f->app.id, f->app.name, f->app.version, f->app.version_code, f->problem);
}

static void look_thread(void *arg)
{
  look_ctx c;
  sticks_t sticks;
  usb_file *old;
  usb_dir *oldd;
  char dir[300], root[40], at[DIR_CAP];
  u32 k, i, look = pl_ticks() | 1u;                     /* from the clock: also another one than before a restart */
  (void)arg;
  memset(&c, 0, sizeof c);
  c.f = pl_alloc(FILES_MAX * sizeof *c.f);
  c.d = pl_alloc(DIRS_MAX * sizeof *c.d);
  pl_lock();
  st_copy(at, sizeof at, g_usb.next);
  if (g_usb.look && (int)(look - g_usb.look) <= 0) look = g_usb.look + 2;      /* the clock stands still for up to 16 ms */
  pl_unlock();
  data_path(dir, sizeof dir, "usb");
  pl_rmtree(dir);
  sticks_find(&sticks);
  if (at[0] && !pl_isdir(at)) at[0] = 0;              /* the stick is another one now: from the top again */
  for (k = 0; c.f && c.d && k < (at[0] ? 1 : sticks.n); k++) {
    st_fmt(root, sizeof root, "\\%s", sticks.names[k]);
    c.dir = at[0] ? at : root;
    pl_list(c.dir, look_one, &c);
  }
  if (c.n) pl_mkdirs(dir);
  for (k = 0; k < c.n; k++) if (!c.f[k].problem[0]) look_into(&c.f[k], look, k);
  pl_lock();
  for (k = 0; k < c.n; k++) for (i = 0; i < g_st.napps; i++)     /* a VBF does not say which IHUs it is for; a repository may */
    if (c.f[k].app.id && g_st.apps[i].id == c.f[k].app.id && st_ieq(g_st.apps[i].name, c.f[k].app.name)) c.f[k].app.ihu = g_st.apps[i].ihu;
  old = g_usb.f; oldd = g_usb.d;
  g_usb.f = c.f; g_usb.n = c.n; g_usb.d = c.d; g_usb.nd = c.nd;
  st_copy(g_usb.dir, sizeof g_usb.dir, at);
  g_usb.more = c.more; g_usb.look = look;
  g_usb.stick = sticks.n > 0;
  g_usb.looking = 0;
  pl_unlock();
  pl_free(old); pl_free(oldd);
  if (sticks.n) pl_log("usb: %s: %u VBFs, %u folders", at[0] ? at : "the top", c.n, c.nd);
}

/* reads what is shown again; or (look: the list that k is from) folder k of it, or the folder above */
const char *usb_look(int how, u32 look, u32 k)
{
  const char *why = 0;
  u32 i, cut = 0;
  pl_lock();
  if (how != USB_AGAIN && g_usb.looking) why = "The USB stick is still being read.";
  else if (how == USB_OPEN && (look != g_usb.look || k >= g_usb.nd)) why = "What is on the USB stick has changed. Look at the list again.";
  else if (!g_usb.looking) {
    st_copy(g_usb.next, sizeof g_usb.next, how == USB_OPEN ? g_usb.d[k].path : g_usb.dir);
    if (how == USB_UP) {
      for (i = 1; g_usb.next[0] && g_usb.next[i]; i++) if (g_usb.next[i] == '\\') cut = i;
      g_usb.next[cut] = 0;
      if (!st_find(g_usb.next + (cut ? 1 : 0), "\\")) g_usb.next[0] = 0;       /* only the stick is left: the top */
    }
    g_usb.looking = 1;
    if (pl_thread(look_thread, 0)) { g_usb.looking = 0; why = "Could not start to look."; }
  }
  pl_unlock();
  return why;
}

/* ---- the list, its pictures, and installing from it --------------------------------------------- */

void usb_json(st_buf *b)
{
  u32 k;
  sb_fmt(b, ",\"usb\":{\"stick\":%s,\"looking\":%s,\"look\":%u,\"more\":%u,\"dir\":", g_usb.stick ? "true" : "false", g_usb.looking ? "true" : "false", g_usb.look, g_usb.more);
  sb_json(b, g_usb.dir[0] ? st_find(g_usb.dir + 1, "\\") + 1 : "");           /* without the stick's own folder */
  sb_str(b, ",\"folders\":[");
  for (k = 0; k < g_usb.nd; k++) { if (k) sb_str(b, ","); sb_json(b, base_name(g_usb.d[k].path)); }
  sb_str(b, "],\"files\":[");
  for (k = 0; k < g_usb.n; k++) {
    const usb_file *f = &g_usb.f[k];
    const st_app *a = &f->app;
    st_inst *s = store_installed(a->id), *other = store_conflict(a, "");
    u32 have = a->id == ST_STORE_ID ? ST_VERSION_CODE : s ? s->version_code : 0;
    const char *state = "available";
    char root[300];
    app_root(root, sizeof root, a->id);
    if (f->problem[0]) state = "bad";
    else if (other) state = "conflict";
    else if (s || a->id == ST_STORE_ID) state = a->version_code > have ? "update" : a->version_code < have ? "older" : "installed";
    else if (pl_exists(root)) state = "foreign";
    sb_fmt(b, "%s{\"n\":%u,\"id\":\"0x%08X\",\"size\":%u,\"versionCode\":%u,\"self\":%s,\"supported\":%s,\"state\":\"%s\",\"file\":", k ? "," : "", k, a->id, a->size,
           a->version_code, a->id == ST_STORE_ID ? "true" : "false", ihu_ok(a) ? "true" : "false", state);
    sb_json(b, f->file);
    sb_str(b, ",\"name\":"); sb_json(b, a->name[0] ? a->name : f->file);
    sb_str(b, ",\"version\":"); sb_json(b, a->version);
    sb_str(b, ",\"problem\":"); sb_json(b, f->problem);
    sb_str(b, ",\"conflict\":"); sb_json(b, other ? other->name : "");
    sb_str(b, ",\"installedVersion\":"); sb_json(b, a->id == ST_STORE_ID ? ST_VERSION : s ? s->version : "");
    if (a->has_icon) sb_fmt(b, ",\"icon\":\"/api/icon?usb=%u&look=%u\"}", k, g_usb.look);
    else sb_str(b, ",\"icon\":\"\"}");
  }
  sb_str(b, "]}");
}

u8 *usb_icon(u32 look, u32 k, u32 *n)
{
  char path[320];
  st_fmt(path, sizeof path, "%s\\usb\\%u-%u.png", g_st.data_dir, look, k);
  return pl_read_all(path, n, ST_ICON_MAX);
}

const char *usb_install(u32 look, u32 k, int replace)
{
  st_app *a = pl_alloc(sizeof *a);
  const char *why = 0;
  if (!a) return "Out of memory.";
  pl_lock();
  if (look != g_usb.look || k >= g_usb.n) why = "What is on the USB stick has changed. Look at the list again.";
  else if (g_usb.f[k].problem[0]) why = "This file cannot be installed.";
  else *a = g_usb.f[k].app;
  if (!why && !a->name[0]) { st_copy(a->name, sizeof a->name, g_usb.f[k].file); utf8_trim(a->name); }
  pl_unlock();
  if (!why && (a->id == ST_STORE_ID ? store_start_selfupdate_from(a, FROM_USB) : store_start_install_from(a, "USB stick", FROM_USB, replace)))
    why = "Another job is running.";
  pl_free(a);
  return why;
}
