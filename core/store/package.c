/* package.c - downloading a package, checking it and unpacking it. */
#include "util/util.h"
#include "platform/platform.h"
#include "util/zip.h"
#include "util/vbf.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

/* turns a zip entry name into a relative device path; refuses anything that could
 * leave the app folder or that Windows CE would not store as written */
static int safe_rel(const char *name, char *out, u32 cap)
{
  u32 i, n = st_len(name), seg = 0;
  if (!n || n >= cap || n > 180 || name[0] == '/') return 0;
  for (i = 0; i < n; i++) {
    u8 c = (u8)name[i];
    if (c < 0x20 || c == '\\' || c == ':' || c == '*' || c == '?' || c == '"' || c == '<' || c == '>' || c == '|') return 0;
    if (c == '/') {
      if (seg == 0) return 0;                         /* "//" */
      if (name[i - 1] == '.' || name[i - 1] == ' ') return 0;   /* "." "..", and names CE would trim */
      seg = 0;
      out[i] = '\\';
    } else { seg++; out[i] = (char)c; }
  }
  if (seg && (name[n - 1] == '.' || name[n - 1] == ' ')) return 0;
  out[n] = 0;
  if (out[n - 1] == '\\') out[n - 1] = 0;
  return 1;
}

/* ManifestFile.ini is UTF-16LE with a BOM in the factory packages; plain text also occurs */
static char *manifest_text(u8 *raw, u32 n)
{
  char *t = pl_alloc(n + 2);
  u32 i, o = 0;
  if (!t) return 0;
  if (n >= 2 && raw[0] == 0xFF && raw[1] == 0xFE) {
    for (i = 2; i + 1 < n; i += 2) t[o++] = (raw[i + 1] == 0 && raw[i] && raw[i] < 128) ? (char)raw[i] : '?';
  } else {
    for (i = 0; i < n; i++) t[o++] = raw[i] ? (char)raw[i] : '?';
  }
  t[o] = 0;
  return t;
}

static int ini_get(const char *text, const char *key, char *out, u32 cap)
{
  const char *p = text;
  u32 klen = st_len(key);
  while (*p) {
    const char *line = p;
    while (*line == ' ' || *line == '\t' || *line == '\r') line++;
    if (st_istarts(line, key)) {
      const char *v = line + klen;
      while (*v == ' ' || *v == '\t') v++;
      if (*v == '=') {
        u32 n = 0;
        v++;
        while (*v == ' ' || *v == '\t') v++;
        if (*v == '"') {
          for (v++; *v && *v != '"' && *v != '\r' && *v != '\n' && n + 1 < cap; v++) out[n++] = *v;
        } else {
          for (; *v && *v != '\r' && *v != '\n' && *v != ';' && n + 1 < cap; v++) out[n++] = *v;
          while (n && (out[n - 1] == ' ' || out[n - 1] == '\t')) n--;
        }
        out[n] = 0;
        return n > 0;
      }
    }
    while (*p && *p != '\n') p++;
    if (*p) p++;
  }
  return 0;
}

static int zip_has(zip_t *z, const char *name)
{
  zip_entry e;
  u32 pos = 0;
  while (zip_entry_at(z, &pos, &e) == 0) if (!e.isdir && st_ieq(e.name, name)) return 1;
  return 0;
}

typedef struct { pl_file f; int failed; } dl_ctx;

static int sink_file(void *ctx, const u8 *p, u32 n)
{
  dl_ctx *d = ctx;
  if (pl_write(d->f, p, n)) { d->failed = 1; return 1; }
  if (g_st.slow) pl_sleep(8000u / (g_st.job.total / (n ? n : 1) + 1));   /* about eight seconds a download */
  g_st.job.done += n;
  return 0;
}

u32 store_manifest_version(const char *path)
{
  u32 n = 0, v = 0;
  u8 *raw = pl_read_all(path, &n, 256u * 1024u);
  char *mf = raw ? manifest_text(raw, n) : 0, text[32];
  text[0] = 0;
  if (mf && ini_get(mf, "ApplicationVersion", text, sizeof text)) st_parse_u32(text, &v);
  pl_free(raw); pl_free(mf);
  return v;
}

/* Downloads the package of "app", checks it against the index and against what a
 * package must be, and unpacks it into <data>\tmp\stage\app. Nothing outside the
 * Store's work folder is touched. Returns 0, or why not. */
const char *get_package(u32 job, const st_app *app, pkg_info *info, char *err, u32 errcap)
{
  char pkg[300], stage_app[320], path[600], rel[260], tmp[300];
  char sha[65], view[128], idtext[32], vertext[32];
  zip_t z;
  zip_entry e;
  dl_ctx dl;
  st_sink sink;
  u8 *raw = 0;
  char *mf = 0;
  u32 pos, mid = 0;
  int have_manifest = 0, freemb, rc;

  memset(info, 0, sizeof *info);
  data_path(tmp, sizeof tmp, "tmp");
  pl_rmtree(tmp);
  if (pl_mkdirs(tmp)) return "The Store's work folder could not be created.";
  st_fmt(pkg, sizeof pkg, "%s\\package.zip", tmp);
  st_fmt(stage_app, sizeof stage_app, "%s\\stage\\app", tmp);

  freemb = pl_free_mb(g_st.qt_root);
  if (freemb >= 0 && (u32)freemb < app->size / (1024u * 1024u) * 3u + 16u) return "Not enough free space on the unit.";

  /* 1. download, then check size and SHA-256 against the repository index */
  job_phase(job, "downloading", app->size);
  memset(&dl, 0, sizeof dl);
  dl.f = pl_open(pkg, 1);
  if (!dl.f) return "The download file could not be created.";
  memset(&sink, 0, sizeof sink);
  sink.data = sink_file; sink.ctx = &dl; sink.max = app->size;
  rc = http_get(app->url, &sink, err, errcap);
  pl_close(dl.f);
  if (dl.failed) return "Writing the download failed (is the unit's storage full?).";
  if (rc) return err;
  if (sink.got != app->size) return "The download does not have the size the repository lists.";
  job_phase(job, "verifying", 0);
  sha256_hex_file(pkg, sha);
  if (!st_eq(sha, app->sha256)) return "The download does not match the checksum the repository lists. Nothing was installed.";

  /* a VBF, as made for a USB stick: the app in it becomes a zip, and is then judged like any other */
  if (vbf_is(pkg)) {
    char vbf[320];
    st_fmt(vbf, sizeof vbf, "%s\\package.vbf", tmp);
    job_phase(job, "unpacking", 0);
    if (pl_rename(pkg, vbf)) return "The package could not be moved.";
    if (vbf_to_zip(vbf, pkg, ST_PKG_MAX, err, errcap)) return err;
    pl_delete(vbf);
    pl_log("the package is a VBF; the app was taken out of it");
  }

  /* 2. look before unpacking: names, sizes, and a manifest for this very app */
  if (zip_open(&z, pkg, err, errcap)) return err;
  for (pos = 0; (rc = zip_entry_at(&z, &pos, &e)) == 0; ) {
    if (!safe_rel(e.name, rel, sizeof rel)) { zip_close(&z); return "The package contains a file name that is not allowed."; }
    if (e.isdir) continue;
    if (e.usize > ST_PKG_MAX - info->total) { zip_close(&z); return "The package unpacks to more than is allowed."; }
    info->total += e.usize;
    info->files++;
    if (st_ieq(e.name, "ManifestFile.ini")) {
      if (zip_extract(&z, &e, 0, &raw, 256u * 1024u, err, errcap)) { zip_close(&z); return err; }
      mf = manifest_text(raw, e.usize);
      pl_free(raw);
      have_manifest = 1;
    }
  }
  if (rc < 0 || !info->files) { pl_free(mf); zip_close(&z); return "The package's file list is damaged."; }
  if (!have_manifest || !mf) { pl_free(mf); zip_close(&z); return "The package has no ManifestFile.ini at its top level."; }
  view[0] = idtext[0] = vertext[0] = 0;
  ini_get(mf, "PackageID", idtext, sizeof idtext);
  ini_get(mf, "ApplicationVersion", vertext, sizeof vertext);
  ini_get(mf, "ViewProcessName", view, sizeof view);
  ini_get(mf, "IconPathOTA", info->icon_ota, sizeof info->icon_ota);
  /* "IconPath" is also the start of IconPathOTA / IconPathMinimized: ini_get wants '=' right after the key */
  ini_get(mf, "IconPath", info->icon, sizeof info->icon);
  pl_free(mf);
  st_parse_u32(vertext, &info->version_code);
  if (!st_parse_u32(idtext, &mid) || mid != app->id) { zip_close(&z); return "The package is for a different app ID than the repository lists."; }
  if (!view[0] || !zip_has(&z, view)) { zip_close(&z); return "The package does not contain the program its manifest names."; }
  if (!safe_rel(info->icon[0] ? info->icon : "x", rel, sizeof rel) || !safe_rel(info->icon_ota[0] ? info->icon_ota : "x", rel, sizeof rel)) {
    zip_close(&z);
    return "The package's manifest names an icon outside the app.";
  }
  if (freemb >= 0 && (u32)freemb < info->total / (1024u * 1024u) + 8u) { zip_close(&z); return "Not enough free space on the unit."; }

  /* 3. unpack into the Store's own work folder; the zip stays, for the caller */
  job_phase(job, "unpacking", info->total);
  if (pl_mkdirs(stage_app)) { zip_close(&z); return "The work folder could not be created."; }
  for (pos = 0; zip_entry_at(&z, &pos, &e) == 0; ) {
    u32 i, last = 0;
    safe_rel(e.name, rel, sizeof rel);
    st_fmt(path, sizeof path, "%s\\%s", stage_app, rel);
    if (e.isdir) { pl_mkdirs(path); continue; }
    for (i = 0; path[i]; i++) if (path[i] == '\\') last = i;
    path[last] = 0;
    if (pl_mkdirs(path)) { zip_close(&z); return "A folder of the app could not be created."; }
    path[last] = '\\';
    if (zip_extract(&z, &e, path, 0, ST_PKG_MAX, err, errcap)) { zip_close(&z); return err; }
    pl_lock(); g_st.job.done += e.usize; pl_unlock();
  }
  zip_close(&z);
  return 0;
}
