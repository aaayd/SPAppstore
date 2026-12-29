/* zip.c - reads zip archives (stored and deflated entries) straight from a
 * file, so a package is unpacked without holding it in memory. Every entry is
 * checked against its CRC-32 and its declared size. No zip64, no encryption. */
#include "util/util.h"
#include "util/zip.h"

static u32 rd16(const u8 *p) { return (u32)p[0] | ((u32)p[1] << 8); }
static u32 rd32(const u8 *p) { return rd16(p) | (rd16(p + 2) << 16); }

/* Four bytes at a time. The first call makes the tables: start() in main.c does it before there is a second thread */
u32 st_crc32(u32 crc, const u8 *p, u32 n)
{
  static u32 table[4][256];
  u32 i, k;
  if (!table[0][1]) {
    for (i = 0; i < 256; i++) {
      u32 c = i;
      for (k = 0; k < 8; k++) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
      table[0][i] = c;
    }
    for (i = 0; i < 256; i++) for (k = 1; k < 4; k++) table[k][i] = table[0][table[k - 1][i] & 0xFF] ^ (table[k - 1][i] >> 8);
  }
  crc = ~crc;
  for (; n >= 4; n -= 4, p += 4) {
    crc ^= rd32(p);
    crc = table[3][crc & 0xFF] ^ table[2][(crc >> 8) & 0xFF] ^ table[1][(crc >> 16) & 0xFF] ^ table[0][crc >> 24];
  }
  while (n--) crc = table[0][(crc ^ *p++) & 0xFF] ^ (crc >> 8);
  return ~crc;
}

/* ---- archive directory --------------------------------------------------------- */

int zip_open(zip_t *z, const char *path, char *err, u32 errcap)
{
  u8 *tail;
  u32 tlen, i, cdoff;
  int found = 0;
  memset(z, 0, sizeof *z);
  z->f = pl_open(path, 0);
  if (!z->f) { st_copy(err, errcap, "The package file could not be opened."); return -1; }
  z->fsize = pl_size(z->f);
  tlen = z->fsize < 66000u ? z->fsize : 66000u;
  tail = pl_alloc(tlen + 1);
  if (!tail || z->fsize == 0xFFFFFFFFu || tlen < 22 || pl_seek(z->f, z->fsize - tlen) ||
      pl_read(z->f, tail, tlen) != (int)tlen) {
    pl_free(tail);
    st_copy(err, errcap, "The package is not a zip archive.");
    zip_close(z);
    return -1;
  }
  for (i = tlen - 22 + 1; i-- > 0; ) {
    if (rd32(tail + i) == 0x06054b50u) { found = 1; break; }
  }
  if (found) {
    z->count = rd16(tail + i + 10);
    z->cdlen = rd32(tail + i + 12);
    cdoff = rd32(tail + i + 16);
    if (rd16(tail + i + 8) != z->count || z->count == 0xFFFF || cdoff == 0xFFFFFFFFu ||
        z->cdlen > 8u * 1024u * 1024u || cdoff > z->fsize || z->cdlen > z->fsize - cdoff) found = 0;
  }
  pl_free(tail);
  if (!found) { st_copy(err, errcap, "The package is not a zip archive this version can read."); zip_close(z); return -1; }
  z->cd = pl_alloc(z->cdlen + 1);
  if (!z->cd || pl_seek(z->f, cdoff) || pl_read(z->f, z->cd, z->cdlen) != (int)z->cdlen) {
    st_copy(err, errcap, "The package's file list could not be read.");
    zip_close(z);
    return -1;
  }
  return 0;
}

void zip_close(zip_t *z)
{
  pl_close(z->f);
  pl_free(z->cd);
  memset(z, 0, sizeof *z);
}

int zip_entry_at(zip_t *z, u32 *pos, zip_entry *e)
{
  const u8 *h = z->cd + *pos;
  u32 nlen, xlen, clen, flags;
  if (*pos == z->cdlen) return 1;
  if (z->cdlen - *pos < 46 || rd32(h) != 0x02014b50u) return -1;
  flags = rd16(h + 8);
  nlen = rd16(h + 28); xlen = rd16(h + 30); clen = rd16(h + 32);
  if (46 + nlen + xlen + clen > z->cdlen - *pos || nlen == 0 || nlen >= sizeof e->name) return -1;
  memcpy(e->name, h + 46, nlen);
  e->name[nlen] = 0;
  if (st_len(e->name) != nlen) return -1;            /* embedded NUL */
  e->method = (u16)rd16(h + 10);
  e->crc = rd32(h + 16);
  e->csize = rd32(h + 20);
  e->usize = rd32(h + 24);
  e->offset = rd32(h + 42);
  e->isdir = e->name[nlen - 1] == '/';
  if ((flags & 1) || e->csize == 0xFFFFFFFFu || e->usize == 0xFFFFFFFFu || e->offset == 0xFFFFFFFFu) return -1;
  *pos += 46 + nlen + xlen + clen;
  return 0;
}

/* ---- inflate (RFC 1951) --------------------------------------------------------- */

#define IN_BUF 8192u
#define WINDOW 32768u

typedef struct {
  pl_file f; u32 remain;                 /* compressed bytes still in the file */
  u8 *in; u32 ipos, ilen;
  u32 bitbuf; int bitcnt;
  u8 *win; u32 out;                      /* bytes produced so far */
  u32 limit, crc;
  pl_file dst; u8 *mem;                  /* one of the two receives the data */
  int err;
} inf_t;

#define FAST 9                           /* codes up to this long, which is nearly all there are, are found in one step */
typedef struct { u16 count[16]; u16 symbol[288]; u16 fast[1u << FAST]; } huff_t;      /* fast: by the next bits: symbol << 4 | length, or 0 */

static void inf_flush(inf_t *s, u32 n)
{
  u32 start = s->out - n;
  s->crc = st_crc32(s->crc, s->win, n);
  if (s->dst) { if (pl_write(s->dst, s->win, n)) s->err = 1; }
  else memcpy(s->mem + start, s->win, n);
}

static void inf_put(inf_t *s, u8 b)
{
  if (s->out >= s->limit) { s->err = 1; return; }
  s->win[s->out & (WINDOW - 1)] = b;
  s->out++;
  if ((s->out & (WINDOW - 1)) == 0) inf_flush(s, WINDOW);
}

/* n bytes as they are */
static void inf_copy(inf_t *s, const u8 *p, u32 n)
{
  if (n > s->limit - s->out) { s->err = 1; return; }
  while (n && !s->err) {
    u32 at = s->out & (WINDOW - 1), k = WINDOW - at < n ? WINDOW - at : n;
    memcpy(s->win + at, p, k);
    s->out += k; p += k; n -= k;
    if ((s->out & (WINDOW - 1)) == 0) inf_flush(s, WINDOW);
  }
}

/* the next piece of the file; 0: there is no more, or it cannot be read */
static int inf_more(inf_t *s)
{
  u32 want = s->remain < IN_BUF ? s->remain : IN_BUF;
  if (!want) return 0;
  if (pl_read(s->f, s->in, want) != (int)want) { s->err = 1; return 0; }
  s->remain -= want; s->ipos = 0; s->ilen = want;
  return 1;
}

/* sees to it that there are "need" bits (up to 24), or all that are left */
static void inf_fill(inf_t *s, int need)
{
  while (s->bitcnt < need) {
    if (s->ipos >= s->ilen && !inf_more(s)) return;
    s->bitbuf |= (u32)s->in[s->ipos++] << s->bitcnt;
    s->bitcnt += 8;
  }
}

static u32 inf_bits(inf_t *s, int need)
{
  u32 v;
  if (s->bitcnt < need) {
    inf_fill(s, need);
    if (s->bitcnt < need) { s->err = 1; return 0; }
  }
  v = s->bitbuf & ((1u << need) - 1u);
  s->bitbuf >>= need;
  s->bitcnt -= need;
  return v;
}

static int huff_build(huff_t *h, const u8 *length, int n)
{
  int sym, len, left;
  u16 offs[16];
  u32 code[16], k;
  memset(h->fast, 0, sizeof h->fast);
  for (len = 0; len <= 15; len++) h->count[len] = 0;
  for (sym = 0; sym < n; sym++) h->count[length[sym]]++;
  if (h->count[0] == n) return 0;
  left = 1;
  for (len = 1; len <= 15; len++) {
    left <<= 1;
    left -= h->count[len];
    if (left < 0) return left;                       /* over-subscribed */
  }
  offs[1] = 0;
  code[1] = 0;
  for (len = 1; len < 15; len++) {
    offs[len + 1] = (u16)(offs[len] + h->count[len]);
    code[len + 1] = (code[len] + h->count[len]) << 1;
  }
  for (sym = 0; sym < n; sym++) {
    if ((len = length[sym]) == 0) continue;
    h->symbol[offs[len]++] = (u16)sym;
    if (len <= FAST) {                               /* the first bit of a code is the lowest one in bitbuf */
      u32 c = code[len], back = 0;
      for (k = 0; k < (u32)len; k++) back |= (c >> k & 1u) << ((u32)len - 1u - k);
      for (k = back; k < (1u << FAST); k += 1u << len) h->fast[k] = (u16)(sym << 4 | len);
    }
    code[len]++;
  }
  return left;                                       /* 0 complete, >0 incomplete */
}

static int huff_decode(inf_t *s, const huff_t *h)
{
  int code = 0, first = 0, index = 0, len;
  u32 e;
  if (s->bitcnt < 15) inf_fill(s, 15);               /* the longest code; at the end of the file there may be less */
  if (s->err) return -1;
  e = h->fast[s->bitbuf & ((1u << FAST) - 1u)];
  if (e && (int)(e & 15u) <= s->bitcnt) {
    s->bitbuf >>= e & 15u;
    s->bitcnt -= (int)(e & 15u);
    return (int)(e >> 4);
  }
  for (len = 1; len <= 15 && len <= s->bitcnt; len++) {
    int count = h->count[len];
    code |= (int)(s->bitbuf >> (len - 1) & 1u);
    if (code - count < first) {
      s->bitbuf >>= len;
      s->bitcnt -= len;
      return h->symbol[index + (code - first)];
    }
    index += count;
    first += count;
    first <<= 1;
    code <<= 1;
  }
  return -1;
}

static void inf_codes(inf_t *s, const huff_t *lencode, const huff_t *distcode)
{
  static const u16 lbase[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
                                 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258 };
  static const u8 lext[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0 };
  static const u16 dbase[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193,
                                 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
  static const u8 dext[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13 };
  for (;;) {
    int sym = huff_decode(s, lencode);
    u32 len, dist;
    if (sym < 0 || s->err) { s->err = 1; return; }
    if (sym < 256) { inf_put(s, (u8)sym); if (s->err) return; continue; }
    if (sym == 256) return;
    sym -= 257;
    if (sym >= 29) { s->err = 1; return; }
    len = lbase[sym] + inf_bits(s, lext[sym]);
    sym = huff_decode(s, distcode);
    if (sym < 0 || sym >= 30 || s->err) { s->err = 1; return; }
    dist = dbase[sym] + inf_bits(s, dext[sym]);
    if (s->err || dist > s->out || dist > WINDOW) { s->err = 1; return; }
    {
      u32 to = s->out & (WINDOW - 1), from = (s->out - dist) & (WINDOW - 1);
      if (to + len < WINDOW && from + len <= WINDOW && len <= s->limit - s->out) {       /* mostly: neither place goes over the end of the window */
        u8 *w = s->win + to;
        const u8 *r = s->win + from;
        s->out += len;
        while (len--) *w++ = *r++;                   /* byte by byte: what is copied may begin in what is written */
        continue;
      }
    }
    while (len--) {
      inf_put(s, s->win[(s->out - dist) & (WINDOW - 1)]);
      if (s->err) return;
    }
  }
}

static void inf_run(inf_t *s)
{
  huff_t *lencode = pl_alloc(sizeof(huff_t)), *distcode = pl_alloc(sizeof(huff_t));
  u8 *lengths = pl_alloc(320);
  int last = 0;
  if (!lencode || !distcode || !lengths) s->err = 1;
  while (!s->err && !last) {
    u32 type;
    last = (int)inf_bits(s, 1);
    type = inf_bits(s, 2);
    if (s->err) break;
    if (type == 0) {
      u32 len, nlen;
      inf_bits(s, s->bitcnt & 7);                    /* stored blocks start on a byte */
      len = inf_bits(s, 16);
      nlen = inf_bits(s, 16);
      if (s->err || len != (~nlen & 0xFFFFu)) { s->err = 1; break; }
      for (; len && s->bitcnt && !s->err; len--) inf_put(s, (u8)inf_bits(s, 8));       /* whole bytes that were read ahead */
      while (len && !s->err) {
        u32 k;
        if (s->ipos >= s->ilen && !inf_more(s)) { s->err = 1; break; }
        k = s->ilen - s->ipos < len ? s->ilen - s->ipos : len;
        inf_copy(s, s->in + s->ipos, k);
        s->ipos += k; len -= k;
      }
    } else if (type == 1) {
      int i;
      for (i = 0; i < 144; i++) lengths[i] = 8;
      for (; i < 256; i++) lengths[i] = 9;
      for (; i < 280; i++) lengths[i] = 7;
      for (; i < 288; i++) lengths[i] = 8;
      huff_build(lencode, lengths, 288);
      for (i = 0; i < 30; i++) lengths[i] = 5;
      huff_build(distcode, lengths, 30);
      inf_codes(s, lencode, distcode);
    } else if (type == 2) {
      static const u8 order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
      int nlen = (int)inf_bits(s, 5) + 257, ndist = (int)inf_bits(s, 5) + 1, ncode = (int)inf_bits(s, 4) + 4;
      int index, r;
      if (s->err || nlen > 286 || ndist > 30) { s->err = 1; break; }
      for (index = 0; index < ncode; index++) lengths[order[index]] = (u8)inf_bits(s, 3);
      for (; index < 19; index++) lengths[order[index]] = 0;
      if (s->err || huff_build(lencode, lengths, 19) != 0) { s->err = 1; break; }
      index = 0;
      while (index < nlen + ndist) {
        int sym = huff_decode(s, lencode), len = 0, rep;
        if (sym < 0 || s->err) { s->err = 1; break; }
        if (sym < 16) { lengths[index++] = (u8)sym; continue; }
        if (sym == 16) {
          if (index == 0) { s->err = 1; break; }
          len = lengths[index - 1];
          rep = 3 + (int)inf_bits(s, 2);
        } else if (sym == 17) rep = 3 + (int)inf_bits(s, 3);
        else rep = 11 + (int)inf_bits(s, 7);
        if (s->err || index + rep > nlen + ndist) { s->err = 1; break; }
        while (rep--) lengths[index++] = (u8)len;
      }
      if (s->err || lengths[256] == 0) { s->err = 1; break; }
      r = huff_build(lencode, lengths, nlen);
      if (r < 0 || (r > 0 && nlen - lencode->count[0] != 1)) { s->err = 1; break; }
      r = huff_build(distcode, lengths + nlen, ndist);
      if (r < 0 || (r > 0 && ndist - distcode->count[0] != 1)) { s->err = 1; break; }
      inf_codes(s, lencode, distcode);
    } else s->err = 1;
  }
  pl_free(lencode); pl_free(distcode); pl_free(lengths);
}

/* ---- one entry ------------------------------------------------------------------ */

int zip_extract(zip_t *z, const zip_entry *e, const char *dst, u8 **out_mem, u32 max, char *err, u32 errcap)
{
  u8 hdr[30];
  inf_t *s;
  u32 data, rem;
  int ok = 0;
  if (out_mem) *out_mem = 0;
  if (e->method != 0 && e->method != 8) { st_fmt(err, errcap, "%s uses a compression method this version cannot read.", e->name); return -1; }
  if (e->usize > max) { st_fmt(err, errcap, "%s is larger than allowed.", e->name); return -1; }
  if (pl_seek(z->f, e->offset) || pl_read(z->f, hdr, 30) != 30 || rd32(hdr) != 0x04034b50u) {
    st_fmt(err, errcap, "The package is damaged (%s).", e->name);
    return -1;
  }
  data = e->offset + 30 + rd16(hdr + 26) + rd16(hdr + 28);
  if (data > z->fsize || e->csize > z->fsize - data || pl_seek(z->f, data)) {
    st_fmt(err, errcap, "The package is damaged (%s).", e->name);
    return -1;
  }
  s = pl_alloc(sizeof *s);
  if (!s) { st_copy(err, errcap, "Out of memory."); return -1; }
  s->f = z->f; s->remain = e->csize; s->limit = e->usize;
  s->in = pl_alloc(IN_BUF);
  s->win = pl_alloc(WINDOW);
  if (out_mem) s->mem = pl_alloc(e->usize + 2);
  else s->dst = pl_open(dst, 1);
  if (!s->in || !s->win || (out_mem ? !s->mem : !s->dst)) {
    st_fmt(err, errcap, out_mem ? "Out of memory." : "Could not create %s.", dst ? dst : "");
    goto out;
  }
  if (e->method == 0) {
    if (e->csize != e->usize) s->err = 1;
    for (rem = e->csize; rem && !s->err; ) {
      u32 n = rem < IN_BUF ? rem : IN_BUF;
      if (pl_read(z->f, s->in, n) != (int)n) { s->err = 1; break; }
      inf_copy(s, s->in, n);
      rem -= n;
    }
  } else inf_run(s);
  if (!s->err && (s->out & (WINDOW - 1))) inf_flush(s, s->out & (WINDOW - 1));
  if (s->err || s->out != e->usize || s->crc != e->crc) {
    st_fmt(err, errcap, "The package is damaged (%s does not match its checksum).", e->name);
    goto out;
  }
  ok = 1;
out:
  pl_close(s->dst);
  if (!ok) { pl_free(s->mem); if (!out_mem && dst) pl_delete(dst); }
  else if (out_mem) *out_mem = s->mem;
  pl_free(s->in); pl_free(s->win); pl_free(s);
  return ok ? 0 : -1;
}

/* ---- writing ---------------------------------------------------------------------------- */

static void put(u8 *p, u32 v, u32 n) { while (n--) { *p++ = (u8)v; v >>= 8; } }

int zip_out_open(zip_out *z, const char *path)
{
  memset(z, 0, sizeof *z);
  z->cdcap = 65536;
  z->cd = pl_alloc(z->cdcap);
  z->f = z->cd ? pl_open(path, 1) : 0;
  if (!z->f) { pl_free(z->cd); return -1; }
  return 0;
}

/* the header in front of a file: that of its entry in the list, without a few fields */
static int local_header(zip_out *z, const u8 *entry, const char *name, u32 len)
{
  u8 h[30];
  put(h, 0x04034B50u, 4);
  memcpy(h + 4, entry + 6, 24);
  put(h + 28, 0, 2);
  return pl_write(z->f, h, 30) || (name && pl_write(z->f, name, len)) ? -1 : 0;
}

int zip_out_begin(zip_out *z, const char *name)
{
  u32 len = st_len(name);
  u8 *h;
  if (!z->bad && z->cdlen + 46 + len > z->cdcap) {    /* many files */
    u8 *more = pl_alloc(z->cdcap * 2);
    if (more) { memcpy(more, z->cd, z->cdlen); pl_free(z->cd); z->cd = more; z->cdcap *= 2; } else z->bad = 1;
  }
  if (z->bad || len > 1000) { z->bad = 1; return -1; }
  h = z->cd + z->cdlen;
  memset(h, 0, 46);
  put(h, 0x02014B50u, 4); put(h + 4, 20, 2); put(h + 6, 20, 2);
  put(h + 12, 0, 2); put(h + 14, 0x5C21, 2);          /* 1 January 2026 */
  put(h + 28, len, 2); put(h + 42, z->pos, 4);
  memcpy(h + 46, name, len);
  z->len = z->crc = 0;
  if (local_header(z, h, name, len)) { z->bad = 1; return -1; }
  z->cdlen += 46 + len;
  return 0;
}

int zip_out_data(zip_out *z, const void *data, u32 n)
{
  if (z->bad || (n && pl_write(z->f, data, n))) { z->bad = 1; return -1; }
  z->crc = st_crc32(z->crc, data, n);
  z->len += n;
  return 0;
}

int zip_out_end(zip_out *z)
{
  u8 *h;
  u32 len = 0, pos;
  if (z->bad) return -1;
  for (pos = 0; ; pos += 46 + len) {                  /* the last entry of the list */
    h = z->cd + pos;
    len = rd16(h + 28);
    if (pos + 46 + len >= z->cdlen) break;
  }
  put(h + 16, z->crc, 4); put(h + 20, z->len, 4); put(h + 24, z->len, 4);
  if (pl_seek(z->f, z->pos) || local_header(z, h, 0, 0) || pl_seek(z->f, z->pos + 30 + len + z->len)) { z->bad = 1; return -1; }
  z->pos += 30 + len + z->len;
  z->count++;
  return 0;
}

int zip_out_add(zip_out *z, const char *name, const void *data, u32 n)
{
  return zip_out_begin(z, name) || zip_out_data(z, data, n) || zip_out_end(z) ? -1 : 0;
}

int zip_out_close(zip_out *z)
{
  u8 e[22];
  memset(e, 0, sizeof e);
  put(e, 0x06054B50u, 4); put(e + 8, z->count, 2); put(e + 10, z->count, 2); put(e + 12, z->cdlen, 4); put(e + 16, z->pos, 4);
  if (!z->bad && (pl_write(z->f, z->cd, z->cdlen) || pl_write(z->f, e, 22))) z->bad = 1;
  pl_close(z->f);
  pl_free(z->cd);
  return z->bad ? -1 : 0;
}
