/* vbf.c - takes the app out of a VBF made for installing from a USB stick.
 *
 * Such a VBF is a text header, then blocks: address, length (both big-endian, 4 bytes), the bytes, and a
 * CRC-16 of them. The first block is a text that lists the files: ...,P=<folder>,F=<name>,... for each of the
 * blocks after it. With data format 0x10 the bytes of each block are LZSS-packed.
 * What it puts elsewhere than into an app's folder (launcher icons, data) is left out: that is the Store's own
 * job when it installs. Nothing is held in memory but the list. */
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
} blk;

static u32 be32(const u8 *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }

static int raw_byte(blk *b)
{
  if (b->ipos >= b->ilen) {
    u32 n = b->remain < IO ? b->remain : IO;
    if (!n) return -1;
    if (pl_read(b->f, b->in, n) != (int)n) { b->bad = 1; return -1; }
    b->remain -= n; b->ipos = 0; b->ilen = n;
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
  if (c >= 0) {
    int k;
    b->crc ^= (u32)c << 8;
    for (k = 0; k < 8; k++) b->crc = (b->crc & 0x8000u) ? (b->crc << 1) ^ 0x1021u : b->crc << 1;
    b->crc &= 0xFFFFu;
  }
  return c;
}

/* the next block of the file; 0 ok, 1 no more, -1 damaged */
static int begin(blk *b)
{
  u8 h[8];
  int n = pl_read(b->f, h, 8);
  if (n == 0) return 1;
  if (n != 8) return -1;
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

/* the header: where it ends, and whether the blocks are packed; 0 ok */
static int read_header(pl_file f, u32 *at, int *packed)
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

/* a file's place on the unit -> its name inside the app folder ('/' between folders); 0 = it goes elsewhere */
static int in_app(const char *folder, const char *name, char *out, u32 cap)
{
  char full[600], *seg[64], *p;
  u32 n = 0, i;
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
  if (n < 5 || !st_ieq(seg[0], "HDD3") || !st_ieq(seg[1], "Qt") || !st_istarts(seg[2], "0x") || st_len(seg[2]) != 10 || !st_ieq(seg[3], "app")) return 0;
  out[0] = 0;
  for (i = 4; i < n; i++) { st_cat(out, cap, seg[i]); if (i + 1 < n) st_cat(out, cap, "/"); }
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

int vbf_to_zip(const char *vbf, const char *zip, u32 max_total, char *err, u32 errcap)
{
  static const char *const NOT = "This VBF does not install files; firmware and other VBFs cannot be installed here.";
  blk *b = pl_alloc(sizeof *b);
  char *list = pl_alloc(LIST_MAX + 1), *at = list, folder[300], name[260], rel[260];
  u8 *buf = pl_alloc(IO);
  zip_out z;
  u32 start = 0, n = 0, total = 0, files = 0;
  int c, rc = -1, open = 0;

  if (!b || !list || !buf) { st_copy(err, errcap, "Out of memory."); goto out; }
  b->in = pl_alloc(IO);
  b->f = pl_open(vbf, 0);
  if (!b->in || !b->f) { st_copy(err, errcap, "The package file could not be opened."); goto out; }
  st_copy(err, errcap, NOT);
  if (read_header(b->f, &start, &b->packed) || pl_seek(b->f, start) || begin(b)) goto out;
  while ((c = next(b)) >= 0 && n < LIST_MAX) list[n++] = c ? (char)c : ' ';
  list[n] = 0;
  if (n >= LIST_MAX || end(b) || join_list(list)) goto out;
  if (zip_out_open(&z, zip)) { st_copy(err, errcap, "The work file could not be created."); goto out; }
  open = 1;
  folder[0] = 0;
  while (next_file(&at, folder, sizeof folder, name, sizeof name)) {
    int ours = in_app(folder, name, rel, sizeof rel);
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
  open = 0;
  if (zip_out_close(&z)) { st_copy(err, errcap, "Writing the package failed (is the unit's storage full?)."); goto out; }
  err[0] = 0;
  rc = 0;
out:
  if (open) zip_out_close(&z);
  if (rc) pl_delete(zip);
  if (b) { pl_close(b->f); pl_free(b->in); }
  pl_free(b); pl_free(list); pl_free(buf);
  return rc;
}
