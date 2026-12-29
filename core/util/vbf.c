/* vbf.c - takes the app out of a VBF made for installing from a USB stick.
 *
 * Such a VBF is a text header, then blocks: address, length (both big-endian, 4 bytes), the bytes, and a
 * CRC-16 of them. The first block is a text that lists the files: ...,P=<folder>,F=<name>,... for each of the
 * blocks after it. With data format 0x10 the bytes of each block are LZSS-packed.
 * What it puts elsewhere than into an app's folder (launcher icons, data) is left out: that is the Store's own
 * job when it installs. Nothing is held in memory but the list. The header may hold a CRC-32 of all that follows it. */
#include "util/util.h"
#include "util/zip.h"
#include "util/vbf.h"

#define HEAD_MAX 65536u
#define LIST_MAX (1024u * 1024u)
#define IO 8192u

typedef struct {
  pl_file f;
  u8 *in; u32 ipos, ilen, remain;                     /* remain: bytes of this block still in the file */
  int packed, bad;
  u32 hold; int held;                                 /* bits read and not used yet */
  u8 win[1024]; u32 r;
  u32 run, from;                                      /* a copy that is under way */
  int ended;
  u32 crc;
  u16 crcs[256];                                      /* of each byte, for "crc" */
  u32 at;                                             /* where in the file the next block begins */
  u32 sum;                                            /* CRC-32 of the file since its header */
  volatile u32 *done;                                 /* counts the bytes read, for a progress bar; or 0 */
} blk;

static u32 be32(const u8 *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }

static int raw_byte(blk *b)
{
  if (b->ipos >= b->ilen) {
    u32 n = b->remain < IO ? b->remain : IO;
    if (!n) return -1;
    if (pl_read(b->f, b->in, n) != (int)n) { b->bad = 1; return -1; }
    b->remain -= n; b->ipos = 0; b->ilen = n;
    b->sum = st_crc32(b->sum, b->in, n);
    if (b->done) *b->done += n;
  }
  return b->in[b->ipos++];
}

/* n bits, the highest first; -1 when the block has no more */
static int bits(blk *b, int n)
{
  while (b->held < n) {
    int c = raw_byte(b);
    if (c < 0) return -1;
    b->hold = (b->hold << 8) | (u32)c;
    b->held += 8;
  }
  b->held -= n;
  return (int)((b->hold >> b->held) & ((1u << n) - 1u));
}

/* the next byte of the block's contents, or -1 at its end */
static int next(blk *b)
{
  int c;
  if (!b->packed) c = raw_byte(b);
  else {
    if (!b->run) {
      if (b->ended || (c = bits(b, 1)) < 0) return -1;
      if (c) { c = bits(b, 8); if (c < 0) return -1; goto put; }
      c = bits(b, 10);
      if (c <= 0) { b->ended = 1; return -1; }        /* 0 ends it */
      b->from = (u32)c;
      c = bits(b, 4);
      if (c < 0) { b->ended = 1; return -1; }
      b->run = (u32)c + 2;
    }
    c = b->win[b->from]; b->from = (b->from + 1) & 1023u; b->run--;
put:
    b->win[b->r] = (u8)c; b->r = (b->r + 1) & 1023u;
  }
  if (c >= 0) b->crc = ((b->crc << 8) ^ b->crcs[(b->crc >> 8) ^ (u32)c]) & 0xFFFFu;
  return c;
}

/* the next block of the file; 0 ok, 1 no more, -1 damaged */
static int begin(blk *b)
{
  u8 h[8];
  int n = pl_read(b->f, h, 8);
  if (n == 0) return 1;
  if (n != 8) return -1;
  b->sum = st_crc32(b->sum, h, 8);
  b->remain = be32(h + 4);
  b->ipos = b->ilen = 0; b->hold = 0; b->held = 0; b->run = 0; b->ended = 0; b->r = 1; b->crc = 0xFFFFu;
  memset(b->win, 0, sizeof b->win);
  return 0;
}

/* after the last byte: 0 if the checksum is right */
static int end(blk *b)
{
  u8 c[2];
  while (b->remain || b->ipos < b->ilen) { b->ipos = b->ilen; if (b->remain && raw_byte(b) < 0) return -1; }
  if (b->bad || pl_read(b->f, c, 2) != 2) return -1;
  b->sum = st_crc32(b->sum, c, 2);
  return (((u32)c[0] << 8) | c[1]) == b->crc ? 0 : -1;
}

int vbf_is(const char *path)
{
  u8 h[4];
  pl_file f = pl_open(path, 0);
  int yes = f && pl_read(f, h, 4) == 4 && st_lower((char)h[0]) == 'v' && st_lower((char)h[1]) == 'b' && st_lower((char)h[2]) == 'f' && h[3] == '_';
  pl_close(f);
  return yes;
}

/* the header: where it ends, whether the blocks are packed, and the checksum of what follows, if it has one; 0 ok */
static int read_header(pl_file f, u32 *at, int *packed, int *summed, u32 *sum)
{
  u32 size = pl_size(f), n = size < HEAD_MAX ? size : HEAD_MAX, i;
  char *t = pl_alloc(n + 1);
  const char *p, *v;
  int depth = 0, rc = -1;
  if (!t || pl_read(f, t, n) != (int)n) goto out;
  for (i = 0; i < n; i++) if (!t[i]) break;           /* the text ends at the first 0 byte at the latest */
  t[i] = 0;
  p = st_find(t, "header");
  if (!p) goto out;
  for (i = (u32)(p - t); t[i]; i++) {
    if (t[i] == '{') depth++;
    else if (t[i] == '}' && --depth <= 0) break;
  }
  if (!t[i] || depth) goto out;
  t[i] = 0;                                           /* what follows is data */
  *at = i + 1;
  *packed = 0;
  v = st_find(p, "data_format_identifier");
  if (v) {
    while (*v && *v != '=') v++;
    while (*v == '=' || *v == ' ' || *v == '\t') v++;
    if (st_istarts(v, "0x10")) *packed = 1;
    else if (!st_istarts(v, "0x00")) goto out;
  }
  *summed = 0;
  v = st_find(p, "file_checksum");
  if (v) {
    char num[12];
    while (*v && *v != '=') v++;
    while (*v == '=' || *v == ' ' || *v == '\t') v++;
    for (i = 0; v[i] && v[i] != ';' && v[i] != ' ' && v[i] != '\r' && v[i] != '\n' && i + 1 < sizeof num; i++) num[i] = v[i];
    num[i] = 0;
    *summed = st_parse_u32(num, sum);
  }
  rc = 0;
out:
  pl_free(t);
  return rc;
}

/* the quoted pieces between "description = {" and "}" put together; they are cut at any place. In t itself. */
static int join_list(char *t)
{
  const char *p = st_find(t, "description");
  char *o = t;
  int in = 0;
  if (!p) return -1;
  while (*p && *p != '{') p++;
  if (!*p) return -1;
  for (p++; *p && (in || *p != '}'); p++) {
    if (*p == '"') in = !in;
    else if (in) *o++ = *p;
  }
  *o = 0;
  return 0;
}

/* A file's place on the unit -> its name inside the app folder ('/' between folders) and the app's ID; 0 = it goes
 * elsewhere. Homebrew's VBF for a unit that has it already (deploy-vbf.py --update) puts the files where its service
 * looks for an update; they are its app folder all the same. */
static int in_app(const char *folder, const char *name, char *out, u32 cap, u32 *id)
{
  char full[600], *seg[64], *p;
  u32 n = 0, i, at = 4;
  st_fmt(full, sizeof full, "%s\\%s", folder, name);
  for (p = full; *p; ) {
    char *s;
    while (*p == '\\' || *p == '/') p++;
    if (!*p) break;
    for (s = p; *p && *p != '\\' && *p != '/'; p++) {}
    if (*p) *p++ = 0;
    if (st_eq(s, ".")) continue;
    if (st_eq(s, "..")) { if (n) n--; continue; }
    if (n >= 64) return 0;
    seg[n++] = s;
  }
  if (n < 5 || !st_ieq(seg[0], "HDD3") || !st_ieq(seg[1], "Qt") || !st_istarts(seg[2], "0x") || st_len(seg[2]) != 10 || !st_parse_u32(seg[2], id)) return 0;
  if (n > 6 && st_ieq(seg[2], "0x000000C1") && st_ieq(seg[3], "data") && st_ieq(seg[4], "update") && st_ieq(seg[5], "app")) at = 6;
  else if (!st_ieq(seg[3], "app")) return 0;
  out[0] = 0;
  for (i = at; i < n; i++) { st_cat(out, cap, seg[i]); if (i + 1 < n) st_cat(out, cap, "/"); }
  return 1;
}

/* the next P= and F= of the list; 0 = no more */
static int next_file(char **at, char *folder, u32 fcap, char *name, u32 ncap)
{
  char *p = *at;
  int got = 0;
  while (*p && !got) {
    char *s = p, was;
    while (*p && *p != ',') p++;
    was = *p; *p = 0;
    if (st_starts(s, "P=")) st_copy(folder, fcap, s + 2);
    else if (st_starts(s, "F=")) { st_copy(name, ncap, s + 2); got = 1; }
    if (was) p++;
  }
  *at = p;
  return got;
}

static const char NOT[] = "This VBF does not install an app; firmware and other VBFs cannot be installed here.";
static const char TWO[] = "This VBF holds more than one app; those cannot be installed here.";

static void vbf_close(blk *b)
{
  if (b) { pl_close(b->f); pl_free(b->in); }
  pl_free(b);
}

/* opens a VBF and reads its list of files; the first of them comes next. 0, or why not */
static blk *vbf_open(const char *vbf, char **list, int *summed, u32 *sum, char *err, u32 errcap)
{
  blk *b = pl_alloc(sizeof *b);
  char *l = pl_alloc(LIST_MAX + 1);
  u32 start = 0, n = 0, i, k;
  int c;
  if (b) b->in = pl_alloc(IO);
  for (i = 0; b && i < 256; i++) {
    u32 v = i << 8;
    for (k = 0; k < 8; k++) v = (v & 0x8000u) ? (v << 1) ^ 0x1021u : v << 1;
    b->crcs[i] = (u16)v;
  }
  if (!b || !l || !b->in) { st_copy(err, errcap, "Out of memory."); goto bad; }
  b->f = pl_open(vbf, 0);
  if (!b->f) { st_copy(err, errcap, "The package file could not be opened."); goto bad; }
  st_copy(err, errcap, NOT);
  if (read_header(b->f, &start, &b->packed, summed, sum) || pl_seek(b->f, start) || begin(b)) goto bad;
  b->at = start + 10 + b->remain;
  while ((c = next(b)) >= 0 && n < LIST_MAX) l[n++] = c ? (char)c : ' ';
  l[n] = 0;
  if (n >= LIST_MAX) goto bad;
  if (end(b)) { st_copy(err, errcap, "The VBF is damaged: its list of files does not match its checksum."); goto bad; }
  if (join_list(l)) goto bad;
  *list = l;
  return b;
bad:
  vbf_close(b); pl_free(l);
  return 0;
}

int vbf_look(const char *vbf, const char *const *names, st_buf *parts, u32 nparts, u32 max, u32 *id, char *err, u32 errcap)
{
  char *list = 0, *at, folder[300], name[260], rel[260];
  u32 sum, k, size, pos, files = 0, other;
  int c, rc = -1, summed;
  blk *b = vbf_open(vbf, &list, &summed, &sum, err, errcap);
  if (!b) return -1;
  size = pl_size(b->f);
  pos = b->at;
  at = list; folder[0] = 0; *id = 0;
  while (next_file(&at, folder, sizeof folder, name, sizeof name)) {
    st_copy(err, errcap, "The VBF is damaged: it ends too early. Was it copied completely?");
    if (pos > size || pl_seek(b->f, pos) || begin(b)) goto out;
    if (b->remain > size - pos || size - pos - b->remain < 10) goto out;
    pos += b->remain + 10;
    if (!in_app(folder, name, rel, sizeof rel, &other)) continue;
    if (files++ && other != *id) { st_copy(err, errcap, TWO); goto out; }
    *id = other;
    for (k = 0; k < nparts && !st_ieq(rel, names[k]); k++) {}
    if (k == nparts || parts[k].len) continue;
    while ((c = next(b)) >= 0 && parts[k].len < max) { u8 u = (u8)c; sb_add(&parts[k], &u, 1); }
    if (c >= 0) { sb_free(&parts[k]); sb_init(&parts[k]); }              /* too large to be what it says */
    else if (end(b)) { st_fmt(err, errcap, "The VBF is damaged (%s does not match its checksum).", name); goto out; }
  }
  if (!files) { st_copy(err, errcap, NOT); goto out; }
  err[0] = 0;
  rc = 0;
out:
  vbf_close(b); pl_free(list);
  return rc;
}

int vbf_to_zip(const char *vbf, const char *zip, u32 max_total, volatile u32 *done, char *err, u32 errcap)
{
  char *list = 0, *at, folder[300], name[260], rel[260];
  u8 *buf = pl_alloc(IO);
  zip_out z;
  u32 n = 0, total = 0, files = 0, sum = 0, id = 0, other;
  int c, rc = -1, open = 0, summed = 0;
  blk *b = vbf_open(vbf, &list, &summed, &sum, err, errcap);

  if (!b) goto out;
  if (!buf) { st_copy(err, errcap, "Out of memory."); goto out; }
  b->done = done;
  at = list;
  if (zip_out_open(&z, zip)) { st_copy(err, errcap, "The work file could not be created."); goto out; }
  open = 1;
  folder[0] = 0;
  while (next_file(&at, folder, sizeof folder, name, sizeof name)) {
    int ours = in_app(folder, name, rel, sizeof rel, &other);
    if (ours && files && other != id) { st_copy(err, errcap, TWO); goto out; }
    if (ours) id = other;
    st_copy(err, errcap, "The package is damaged: the VBF holds fewer files than it lists.");
    if (begin(b)) goto out;
    if (ours) { zip_out_begin(&z, rel); files++; }
    for (n = 0; ; ) {
      c = next(b);
      if (c >= 0) buf[n++] = (u8)c;
      if (n && (n == IO || c < 0)) {
        if (n > max_total - total) { st_copy(err, errcap, "The package unpacks to more than is allowed."); goto out; }
        total += n;
        if (ours) zip_out_data(&z, buf, n);
        n = 0;
      }
      if (c < 0) break;
    }
    if (end(b)) { st_fmt(err, errcap, "The package is damaged (%s does not match its checksum).", name); goto out; }
    if (ours && zip_out_end(&z)) { st_copy(err, errcap, "Writing the package failed (is the unit's storage full?)."); goto out; }
  }
  if (!files) { st_copy(err, errcap, NOT); goto out; }
  while ((c = pl_read(b->f, buf, IO)) > 0) b->sum = st_crc32(b->sum, buf, (u32)c);
  if (summed && sum != b->sum) { st_copy(err, errcap, "The package is damaged: the VBF does not match its checksum."); goto out; }
  open = 0;
  if (zip_out_close(&z)) { st_copy(err, errcap, "Writing the package failed (is the unit's storage full?)."); goto out; }
  err[0] = 0;
  rc = 0;
out:
  if (open) zip_out_close(&z);
  if (rc) pl_delete(zip);
  vbf_close(b); pl_free(list); pl_free(buf);
  return rc;
}
