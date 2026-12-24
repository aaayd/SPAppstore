/* json.c - a small JSON reader.
 *
 * Parses in place: strings are unescaped inside the caller's text and nodes
 * point into it. Enough for a repository index; numbers are non-negative
 * integers (anything else reads as 0 with the text kept in str). */
#include "util/util.h"
#include "platform/platform.h"

typedef struct { char *p, *end; js_arena *a; int depth, bad; } js_ctx;

static js_node *js_new(js_ctx *c, u8 type)
{
  js_node *n;
  if (c->a->used + sizeof(js_node) > c->a->cap) { c->bad = 1; return 0; }
  n = (js_node *)(void *)(c->a->mem + c->a->used);
  c->a->used += sizeof(js_node);
  memset(n, 0, sizeof *n);
  n->type = type;
  return n;
}

static void js_ws(js_ctx *c)
{
  while (c->p < c->end && (*c->p == ' ' || *c->p == '\t' || *c->p == '\r' || *c->p == '\n')) c->p++;
}

static int js_hex4(const char *p, u32 *out)
{
  u32 v = 0; int i;
  for (i = 0; i < 4; i++) {
    char ch = st_lower(p[i]);
    if (ch >= '0' && ch <= '9') v = v * 16 + (u32)(ch - '0');
    else if (ch >= 'a' && ch <= 'f') v = v * 16 + (u32)(ch - 'a' + 10);
    else return 0;
  }
  *out = v;
  return 1;
}

/* returns the unescaped string (terminated in place) or NULL */
static char *js_string(js_ctx *c)
{
  char *start, *w;
  if (c->p >= c->end || *c->p != '"') { c->bad = 1; return 0; }
  start = w = ++c->p;
  while (c->p < c->end && *c->p != '"') {
    if ((u8)*c->p < 0x20) { c->bad = 1; return 0; }
    if (*c->p == '\\') {
      char e;
      if (++c->p >= c->end) { c->bad = 1; return 0; }
      e = *c->p++;
      if (e == 'n') *w++ = '\n';
      else if (e == 't') *w++ = '\t';
      else if (e == 'r') *w++ = '\r';
      else if (e == 'b' || e == 'f') *w++ = ' ';
      else if (e == 'u') {
        u32 cp;
        if (c->end - c->p < 4 || !js_hex4(c->p, &cp)) { c->bad = 1; return 0; }
        c->p += 4;
        if (cp >= 0xD800 && cp < 0xDC00 && c->end - c->p >= 6 && c->p[0] == '\\' && c->p[1] == 'u') {
          u32 lo;
          if (js_hex4(c->p + 2, &lo) && lo >= 0xDC00 && lo < 0xE000) {
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            c->p += 6;
          }
        }
        if (cp == 0) cp = ' ';
        /* the escape is at least as long as its UTF-8 form, so this never overtakes the reader */
        if (cp < 0x80) *w++ = (char)cp;
        else if (cp < 0x800) { *w++ = (char)(0xC0 | (cp >> 6)); *w++ = (char)(0x80 | (cp & 63)); }
        else if (cp < 0x10000) {
          *w++ = (char)(0xE0 | (cp >> 12)); *w++ = (char)(0x80 | ((cp >> 6) & 63)); *w++ = (char)(0x80 | (cp & 63));
        } else {
          *w++ = (char)(0xF0 | (cp >> 18)); *w++ = (char)(0x80 | ((cp >> 12) & 63));
          *w++ = (char)(0x80 | ((cp >> 6) & 63)); *w++ = (char)(0x80 | (cp & 63));
        }
      } else *w++ = e;                /* \" \\ \/ */
    } else *w++ = *c->p++;
  }
  if (c->p >= c->end) { c->bad = 1; return 0; }
  c->p++;                             /* closing quote */
  *w = 0;
  return start;
}

static js_node *js_value(js_ctx *c)
{
  js_node *n = 0;
  js_ws(c);
  if (c->p >= c->end || c->bad) { c->bad = 1; return 0; }
  if (*c->p == '{' || *c->p == '[') {
    int obj = (*c->p == '{');
    char close = obj ? '}' : ']';
    js_node *last = 0;
    n = js_new(c, obj ? JS_OBJ : JS_ARR);
    if (!n || ++c->depth > 16) { c->bad = 1; return 0; }
    c->p++;
    js_ws(c);
    if (c->p < c->end && *c->p == close) { c->p++; c->depth--; return n; }
    for (;;) {
      js_node *v;
      const char *key = 0;
      js_ws(c);
      if (obj) {
        key = js_string(c);
        js_ws(c);
        if (!key || c->p >= c->end || *c->p != ':') { c->bad = 1; return 0; }
        c->p++;
      }
      v = js_value(c);
      if (!v) return 0;
      v->key = key;
      if (last) last->next = v; else n->child = v;
      last = v;
      js_ws(c);
      if (c->p >= c->end) { c->bad = 1; return 0; }
      if (*c->p == ',') { c->p++; continue; }
      if (*c->p == close) { c->p++; break; }
      c->bad = 1;
      return 0;
    }
    c->depth--;
    return n;
  }
  if (*c->p == '"') {
    char *s = js_string(c);
    if (!s) return 0;
    n = js_new(c, JS_STR);
    if (n) n->str = s;
    return n;
  }
  if (c->end - c->p >= 4 && st_starts(c->p, "true")) { c->p += 4; n = js_new(c, JS_BOOL); if (n) n->num = 1; return n; }
  if (c->end - c->p >= 5 && st_starts(c->p, "false")) { c->p += 5; return js_new(c, JS_BOOL); }
  if (c->end - c->p >= 4 && st_starts(c->p, "null")) { c->p += 4; return js_new(c, JS_NULL); }
  if ((*c->p >= '0' && *c->p <= '9') || *c->p == '-') {
    u32 v = 0; int plain = 1;
    char *s = c->p;
    n = js_new(c, JS_NUM);
    if (!n) return 0;
    while (c->p < c->end && ((*c->p >= '0' && *c->p <= '9') || *c->p == '-' || *c->p == '+' ||
                             *c->p == '.' || *c->p == 'e' || *c->p == 'E')) {
      if (*c->p >= '0' && *c->p <= '9') { if (v > 429496728u) plain = 0; else v = v * 10 + (u32)(*c->p - '0'); }
      else plain = 0;
      c->p++;
    }
    n->num = plain ? v : 0;
    n->str = s;                       /* not terminated: callers use num */
    return n;
  }
  c->bad = 1;
  return 0;
}

js_node *js_parse(char *text, u32 len, js_arena *a)
{
  js_ctx c;
  js_node *n;
  a->cap = (len / 2 + 16) * sizeof(js_node);
  if (a->cap > 4u * 1024u * 1024u) a->cap = 4u * 1024u * 1024u;
  a->used = 0;
  a->mem = pl_alloc(a->cap);
  if (!a->mem) return 0;
  if (len >= 3 && (u8)text[0] == 0xEF && (u8)text[1] == 0xBB && (u8)text[2] == 0xBF) { text += 3; len -= 3; }
  c.p = text; c.end = text + len; c.a = a; c.depth = 0; c.bad = 0;
  n = js_value(&c);
  js_ws(&c);
  if (!n || c.bad || c.p != c.end) { js_free(a); return 0; }
  return n;
}

void js_free(js_arena *a) { pl_free(a->mem); a->mem = 0; a->used = a->cap = 0; }

js_node *js_get(js_node *obj, const char *key)
{
  js_node *n;
  if (!obj || obj->type != JS_OBJ) return 0;
  for (n = obj->child; n; n = n->next) if (n->key && st_eq(n->key, key)) return n;
  return 0;
}

const char *js_str(js_node *obj, const char *key, const char *dflt)
{
  js_node *n = js_get(obj, key);
  return (n && n->type == JS_STR) ? n->str : dflt;
}

u32 js_num(js_node *obj, const char *key, u32 dflt)
{
  js_node *n = js_get(obj, key);
  return (n && n->type == JS_NUM) ? n->num : dflt;
}
