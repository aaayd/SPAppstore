/* strings.c - strings without a C library, and a growable buffer. */
#include "util/util.h"
#include "platform/platform.h"

u32 st_len(const char *s) { u32 n = 0; while (s[n]) n++; return n; }

char st_lower(char c) { return (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c; }

int st_eq(const char *a, const char *b)
{
  while (*a && *a == *b) { a++; b++; }
  return *a == *b;
}

int st_before(const char *a, const char *b)
{
  while (*a && st_lower(*a) == st_lower(*b)) { a++; b++; }
  return (u8)st_lower(*a) < (u8)st_lower(*b);
}

int st_ieq(const char *a, const char *b)
{
  while (*a && st_lower(*a) == st_lower(*b)) { a++; b++; }
  return st_lower(*a) == st_lower(*b);
}

int st_starts(const char *s, const char *p)
{
  while (*p) if (*s++ != *p++) return 0;
  return 1;
}

int st_istarts(const char *s, const char *p)
{
  while (*p) if (st_lower(*s++) != st_lower(*p++)) return 0;
  return 1;
}

const char *st_find(const char *hay, const char *needle)
{
  if (!*needle) return hay;
  for (; *hay; hay++) if (*hay == *needle && st_starts(hay, needle)) return hay;
  return 0;
}

void st_copy(char *dst, u32 cap, const char *src)
{
  u32 i = 0;
  if (!cap) return;
  while (src && src[i] && i + 1 < cap) { dst[i] = src[i]; i++; }
  dst[i] = 0;
}

void st_cat(char *dst, u32 cap, const char *src)
{
  u32 n = st_len(dst);
  if (n < cap) st_copy(dst + n, cap - n, src);
}

int st_vfmt(char *out, u32 cap, const char *fmt, __builtin_va_list ap)
{
  u32 o = 0;
#define PUT(c) do { if (o + 1 < cap) out[o] = (char)(c); o++; } while (0)
  for (; *fmt; fmt++) {
    int width = 0, zero = 0;
    if (*fmt != '%') { PUT(*fmt); continue; }
    fmt++;
    if (*fmt == '0') { zero = 1; fmt++; }
    while (*fmt >= '0' && *fmt <= '9') width = width * 10 + (*fmt++ - '0');
    if (*fmt == 's') {
      const char *s = __builtin_va_arg(ap, const char *);
      if (!s) s = "(null)";
      while (*s) { PUT(*s); s++; }
    } else if (*fmt == 'c') {
      PUT(__builtin_va_arg(ap, int));
    } else if (*fmt == 'd' || *fmt == 'u' || *fmt == 'x' || *fmt == 'X') {
      u32 v = __builtin_va_arg(ap, u32), base = (*fmt == 'x' || *fmt == 'X') ? 16 : 10;
      char tmp[12]; int n = 0, neg = 0;
      const char *digits = (*fmt == 'X') ? "0123456789ABCDEF" : "0123456789abcdef";
      if (*fmt == 'd' && (int32_t)v < 0) { neg = 1; v = (u32)(-(int32_t)v); }
      do { tmp[n++] = digits[v % base]; v /= base; } while (v);
      if (neg) PUT('-');
      for (; width > n + neg; width--) PUT(zero ? '0' : ' ');
      while (n) PUT(tmp[--n]);
    } else if (*fmt == '%') {
      PUT('%');
    } else if (!*fmt) {
      break;
    }
  }
#undef PUT
  if (cap) out[o < cap ? o : cap - 1] = 0;
  return (int)o;
}

int st_fmt(char *out, u32 cap, const char *fmt, ...)
{
  __builtin_va_list ap;
  int n;
  __builtin_va_start(ap, fmt);
  n = st_vfmt(out, cap, fmt, ap);
  __builtin_va_end(ap);
  return n;
}

int st_parse_u32(const char *s, u32 *out)
{
  u32 v = 0, base = 10, n = 0;
  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) { base = 16; s += 2; }
  for (; *s; s++, n++) {
    u32 d;
    char c = st_lower(*s);
    if (c >= '0' && c <= '9') d = (u32)(c - '0');
    else if (base == 16 && c >= 'a' && c <= 'f') d = (u32)(c - 'a' + 10);
    else return 0;
    if (v > (0xFFFFFFFFu - d) / base) return 0;
    v = v * base + d;
  }
  if (!n) return 0;
  *out = v;
  return 1;
}

void st_hex(char *out, const u8 *in, u32 n)
{
  static const char d[] = "0123456789abcdef";
  u32 i;
  for (i = 0; i < n; i++) { out[2 * i] = d[in[i] >> 4]; out[2 * i + 1] = d[in[i] & 15]; }
  out[2 * n] = 0;
}

/* ---- growable buffer -------------------------------------------------------- */

void sb_init(st_buf *b) { b->p = 0; b->len = b->cap = 0; b->failed = 0; }
void sb_free(st_buf *b) { pl_free(b->p); sb_init(b); }

void sb_add(st_buf *b, const void *data, u32 n)
{
  if (b->failed) return;
  if (b->len + n + 1 > b->cap) {
    u32 cap = b->cap ? b->cap * 2 : 1024;
    char *p;
    while (cap < b->len + n + 1) cap *= 2;
    p = pl_alloc(cap);
    if (!p) { b->failed = 1; return; }
    if (b->len) memcpy(p, b->p, b->len);
    pl_free(b->p);
    b->p = p; b->cap = cap;
  }
  memcpy(b->p + b->len, data, n);
  b->len += n;
  b->p[b->len] = 0;
}

void sb_str(st_buf *b, const char *s) { sb_add(b, s, st_len(s)); }

void sb_fmt(st_buf *b, const char *fmt, ...)
{
  char tmp[512];
  __builtin_va_list ap;
  __builtin_va_start(ap, fmt);
  st_vfmt(tmp, sizeof tmp, fmt, ap);
  __builtin_va_end(ap);
  sb_str(b, tmp);
}

/* the bytes of the UTF-8 character at s, 0 if it is none: cut off, or never one */
static u32 utf8_len(const char *s)
{
  const u8 *p = (const u8 *)s;
  u32 n = p[0] < 0x80 ? 1 : p[0] >= 0xC2 && p[0] < 0xE0 ? 2 : (p[0] & 0xF0) == 0xE0 ? 3 : p[0] >= 0xF0 && p[0] < 0xF5 ? 4 : 0, i;
  for (i = 1; i < n; i++) if ((p[i] & 0xC0) != 0x80) return 0;
  if ((p[0] == 0xE0 && p[1] < 0xA0) || (p[0] == 0xED && p[1] > 0x9F) || (p[0] == 0xF0 && p[1] < 0x90) || (p[0] == 0xF4 && p[1] > 0x8F)) return 0;
  return n;
}

/* what is no text becomes a "?": one bad name must not make the whole answer unreadable */
void sb_json(st_buf *b, const char *s)
{
  sb_add(b, "\"", 1);
  for (; s && *s; s++) {
    u8 c = (u8)*s;
    if (c == '"' || c == '\\') { char e[2] = { '\\', (char)c }; sb_add(b, e, 2); }
    else if (c == '\n') sb_add(b, "\\n", 2);
    else if (c < 0x20) sb_add(b, " ", 1);
    else {
      u32 n = utf8_len(s);
      sb_add(b, n ? s : "?", n ? n : 1);
      if (n) s += n - 1;
    }
  }
  sb_add(b, "\"", 1);
}
