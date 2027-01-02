/* package.c - getting a package, from a repository or a file, checking it and unpacking it. */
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

/* ManifestFile.ini is UTF-16LE with a BOM in the factory packages; plain text also occurs. Given as UTF-8. */
static char *manifest_text(const u8 *raw, u32 n)
{
  char *t = pl_alloc(n / 2u * 3u + 4u);
  u32 i, o = 0;
  if (!t) return 0;
  if (n >= 2 && raw[0] == 0xFF && raw[1] == 0xFE) {
    for (i = 2; i + 1 < n; i += 2) {
      u32 c = raw[i] | ((u32)raw[i + 1] << 8);
      if (!c || (c >= 0xD800u && c < 0xE000u)) t[o++] = '?';
      else if (c < 0x80u) t[o++] = (char)c;
      else if (c < 0x800u) { t[o++] = (char)(0xC0u | (c >> 6)); t[o++] = (char)(0x80u | (c & 63u)); }
      else { t[o++] = (char)(0xE0u | (c >> 12)); t[o++] = (char)(0x80u | ((c >> 6) & 63u)); t[o++] = (char)(0x80u | (c & 63u)); }
    }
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

void utf8_trim(char *s)
{
  u32 n = st_len(s), i = n, need;
  while (i && ((u8)s[i - 1] & 0xC0u) == 0x80u && n - i < 3) i--;
  if (!i) return;
  need = (u8)s[i - 1] >= 0xF0u ? 3 : (u8)s[i - 1] >= 0xE0u ? 2 : (u8)s[i - 1] >= 0xC0u ? 1 : 0;
  if (n - i < need) s[i - 1] = 0;
}

void manifest_read(const u8 *raw, u32 n, st_manifest *m)
{
  char *t = manifest_text(raw, n), key[24];
  u32 i;
  memset(m, 0, sizeof *m);
  if (!t) return;
  ini_get(t, "PackageID", m->id, sizeof m->id);
  ini_get(t, "ApplicationVersion", m->version, sizeof m->version);
  ini_get(t, "ViewProcessName", m->view, sizeof m->view);
  for (i = 0; i < 4; i++) { st_fmt(key, sizeof key, "ServiceProcessName%u", i + 1); ini_get(t, key, m->service[i], sizeof m->service[i]); }
  /* "IconPath" is also the start of IconPathOTA / IconPathMinimized: ini_get wants '=' right after the key */
  ini_get(t, "IconPath", m->icon, sizeof m->icon);
  ini_get(t, "IconPathOTA", m->icon_ota, sizeof m->icon_ota);
  ini_get(t, "ApplicationName", m->name, sizeof m->name);        /* the first one: those for the languages come later */
  utf8_trim(m->name);
  ini_get(t, "BuildVersion", m->build, sizeof m->build);         /* the version for people, where there is one: "v1.0.2" */
  if ((m->build[0] == 'v' || m->build[0] == 'V') && m->build[1] >= '0' && m->build[1] <= '9') for (i = 0; m->build[i]; i++) m->build[i] = m->build[i + 1];
  utf8_trim(m->build);
  pl_free(t);
}

/* is the file a program for the unit: a Windows program for ARM */
static int runs_here(const char *path)
{
  u8 h[64], p[6];
  pl_file f = pl_open(path, 0);
  u32 at, cpu;
  int yes = f && pl_read(f, h, 64) == 64 && h[0] == 'M' && h[1] == 'Z';
  if (yes) {
    at = h[60] | ((u32)h[61] << 8) | ((u32)h[62] << 16) | ((u32)h[63] << 24);
    yes = at < 0x100000u && pl_seek(f, at) == 0 && pl_read(f, p, 6) == 6 && p[0] == 'P' && p[1] == 'E' && !p[2] && !p[3];
    cpu = yes ? p[4] | ((u32)p[5] << 8) : 0;
    yes = cpu == 0x1C0u || cpu == 0x1C2u || cpu == 0x1C4u;
  }
  pl_close(f);
  return yes;
}

static int zip_has(zip_t *z, const char *name)
{
  zip_entry e;
  u32 pos = 0;
  while (zip_entry_at(z, &pos, &e) == 0) if (!e.isdir && st_ieq(e.name, name)) return 1;
  return 0;
}

typedef struct { pl_file f; int failed; u32 have, skip; } dl_ctx;     /* have: bytes in the file; skip: of what comes, those it has already */

static int sink_file(void *ctx, const u8 *p, u32 n)
{
  dl_ctx *d = ctx;
  u32 k = d->skip < n ? d->skip : n;
  d->skip -= k; p += k; n -= k;
  if (job_cancelled()) return 1;
  if (!n) return 0;
  if (pl_write(d->f, p, n)) { d->failed = 1; return 1; }
  d->have += n;
  if (g_st.slow) pl_sleep(8000u / (g_st.job.total / (n ? n : 1) + 1));   /* about eight seconds a download */
  g_st.job.done += n;
  return 0;
}

#define TRIES 4                                       /* in a row that bring nothing */
#define TRIES_ALL 40

/* The phone's connection comes and goes with the car. A download that broke off goes on where it was, for as long as that
 * gets anywhere; one that never began fails at once. 0: all of it is there, or the server gave another size than it should */
static int download(const st_app *app, dl_ctx *d, char *err, u32 errcap)
{
  st_sink sink;
  u32 all, idle = 0, had, t;
  for (all = 0; ; all++) {
    int rc;
    memset(&sink, 0, sizeof sink);
    sink.data = sink_file; sink.ctx = d; sink.max = app->size;
    had = d->have;
    if (had) { sink.from = had; sink.count = app->size - had; sink.skip = &d->skip; sink.skip_max = had; }
    d->skip = 0;
    rc = http_get(app->url, &sink, err, errcap);
    if (job_cancelled()) return -1;
    if (!rc || d->failed || !d->have || d->have >= app->size) return rc;
    if (sink.status && sink.status != 200 && sink.status != 206 && sink.status < 500) return rc;      /* the server does not want to */
    idle = d->have > had ? 0 : idle + 1;
    if (idle >= TRIES || all >= TRIES_ALL) return rc;
    pl_log("the download broke off at %u of %u bytes (%s); it goes on from there", d->have, app->size, err);
    for (t = 0; t < 10u << idle && !job_cancelled(); t++) pl_sleep(100);
    if (job_cancelled()) return -1;
  }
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

/* 1b. the package is a file: a VBF on a USB stick, or a zip that was kept */
static const char *read_file(u32 job, const st_app *app, const char *pkg, char *err, u32 errcap)
{
  static const char *const GONE = "The file is not there any more. Was the USB stick taken out? Nothing was changed.";
  if (!pl_exists(app->url)) return GONE;
  job_phase(job, PH_READING, app->size);
  if (vbf_is(app->url)) {
    if (!vbf_to_zip(app->url, pkg, ST_PKG_MAX, &g_st.job.done, err, errcap)) return 0;
    return pl_exists(app->url) ? err : GONE;
  }
  return pl_copy(app->url, pkg) ? "The kept version could not be read. Nothing was changed." : 0;
}

/* Gets the package of "app", checks it against the index and against what a
 * package must be, and unpacks it into <data>\tmp\stage\app. Nothing outside the
 * Store's work folder is touched. Returns 0, or why not. */
const char *get_package(u32 job, const st_app *app, pkg_info *info, char *err, u32 errcap)
{
  char pkg[300], stage_app[320], path[600], rel[260], tmp[300];
  char sha[65];
  st_manifest *mf = 0;
  zip_t z;
  zip_entry e;
  dl_ctx dl;
  u8 *raw = 0;
  u32 pos, mid = 0;
  int freemb, rc, local = app->url[0] == '\\';

  memset(info, 0, sizeof *info);
  data_path(tmp, sizeof tmp, "tmp");
  if (install_back()) return "The version before of an app is still in the work folder and could not be put back. Restart the unit and try again. Nothing was installed.";
  pl_rmtree(tmp);
  if (pl_mkdirs(tmp)) return "The Store's work folder could not be created.";
  st_fmt(pkg, sizeof pkg, "%s\\package.zip", tmp);
  st_fmt(stage_app, sizeof stage_app, "%s\\stage\\app", tmp);

  freemb = pl_free_mb(g_st.qt_root);
  if (freemb >= 0 && (u32)freemb < app->size / (1024u * 1024u) * 3u + 16u) return "Not enough free space on the unit.";

  if (local) {
    const char *why = job_past(job, PH_READING) ? read_file(job, app, pkg, err, errcap) : JOB_CANCELLED;      /* it was called off before it began */
    if (why) return why;
    goto look;
  }

  /* 1. download, then check size and SHA-256 against the repository index */
  job_phase(job, PH_DOWNLOADING, app->size);
  memset(&dl, 0, sizeof dl);
  dl.f = pl_open(pkg, 1);
  if (!dl.f) return "The download file could not be created.";
  http_cancel(job_cancelled);                         /* the network is this job's now (net_begin) */
  rc = download(app, &dl, err, errcap);
  http_cancel(0);
  pl_close(dl.f);
  if (job_cancelled()) { pl_rmtree(tmp); return JOB_CANCELLED; }
  if (dl.failed) return "Writing the download failed (is the unit's storage full?).";
  if (rc) return err;
  if (dl.have != app->size) return "The download does not have the size the repository lists.";
  if (!job_past(job, PH_VERIFYING)) { pl_rmtree(tmp); return JOB_CANCELLED; }
  sha256_hex_file(pkg, sha);
  if (!st_eq(sha, app->sha256)) return "The download does not match the checksum the repository lists. Nothing was installed.";

  /* a VBF, as made for a USB stick: the app in it becomes a zip, and is then judged like any other */
  if (vbf_is(pkg)) {
    char vbf[320];
    st_fmt(vbf, sizeof vbf, "%s\\package.vbf", tmp);
    job_phase(job, PH_UNPACKING, 0);
    if (pl_rename(pkg, vbf)) return "The package could not be moved.";
    if (vbf_to_zip(vbf, pkg, ST_PKG_MAX, 0, err, errcap)) return err;
    pl_delete(vbf);
    pl_log("the package is a VBF; the app was taken out of it");
  }

look:
  /* 2. look before unpacking: names, sizes, and a manifest for this very app */
  if (zip_open(&z, pkg, err, errcap)) return err;
  for (pos = 0; (rc = zip_entry_at(&z, &pos, &e)) == 0; ) {
    if (!safe_rel(e.name, rel, sizeof rel)) { pl_free(mf); zip_close(&z); return "The package contains a file name that is not allowed."; }
    if (e.isdir) continue;
    if (e.usize > ST_PKG_MAX - info->total) { pl_free(mf); zip_close(&z); return "The package unpacks to more than is allowed."; }
    info->total += e.usize;
    info->files++;
    if (!mf && st_ieq(e.name, "ManifestFile.ini")) {
      if (zip_extract(&z, &e, 0, &raw, 256u * 1024u, err, errcap)) { zip_close(&z); return err; }
      mf = pl_alloc(sizeof *mf);
      if (mf) manifest_read(raw, e.usize, mf);
      pl_free(raw);
    }
  }
  if (rc < 0 || !info->files) { pl_free(mf); zip_close(&z); return "The package's file list is damaged."; }
  if (!mf) { zip_close(&z); return "The package has no ManifestFile.ini at its top level."; }
  st_copy(info->icon, sizeof info->icon, mf->icon);
  st_copy(info->icon_ota, sizeof info->icon_ota, mf->icon_ota);
  st_copy(info->view, sizeof info->view, mf->view);
  st_parse_u32(mf->version, &info->version_code);
  rc = st_parse_u32(mf->id, &mid) && mid == app->id;
  pl_free(mf);
  if (!rc) { zip_close(&z); return "The package is for a different app ID than the repository lists."; }
  if (!info->view[0] || !zip_has(&z, info->view)) { zip_close(&z); return "The package does not contain the program its manifest names."; }
  if (!safe_rel(info->icon[0] ? info->icon : "x", rel, sizeof rel) || !safe_rel(info->icon_ota[0] ? info->icon_ota : "x", rel, sizeof rel)) {
    zip_close(&z);
    return "The package's manifest names an icon outside the app.";
  }
  if (freemb >= 0 && (u32)freemb < info->total / (1024u * 1024u) + 8u) { zip_close(&z); return "Not enough free space on the unit."; }

  /* 3. unpack into the Store's own work folder; the zip stays, for the caller */
  job_phase(job, PH_UNPACKING, info->total);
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
  if (local && vbf_is(app->url)) {                    /* nobody checked this one before */
    if (info->version_code != app->version_code) return "The file is not the one that was listed. Look at the USB stick again. Nothing was changed.";
    if (!safe_rel(info->view, rel, sizeof rel)) return "The package's manifest names a program outside the app.";
    st_fmt(path, sizeof path, "%s\\%s", stage_app, rel);
    if (!runs_here(path)) return "The app's program is not made for this unit. Nothing was changed.";
  }
  if (background_working()) {                         /* nobody is there to see how it goes */
    job_phase(job, PH_PROGRAMS, 0);
    return cpu_check(stage_app, info->view, err, errcap);
  }
  return 0;
}
