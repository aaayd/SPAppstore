/* util.h - types, strings, a growable buffer, a JSON reader, checksums.
 *
 * The service is plain C with no C library. The same sources build for the IHU
 * (Thumb-2 WinCE, SDK crt0) and for a Windows PC, where the whole install path
 * can be tested against a folder that stands in for the unit's drives. */
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);

/* ---- strings (strings.c) -------------------------------------------------- */
u32 st_len(const char *s);
char st_lower(char c);                                 /* ASCII */
int st_eq(const char *a, const char *b);
int st_before(const char *a, const char *b);          /* in the alphabet, whatever the case */
int st_ieq(const char *a, const char *b);             /* ASCII case-insensitive */
int st_starts(const char *s, const char *prefix);
int st_istarts(const char *s, const char *prefix);
const char *st_find(const char *hay, const char *needle);
void st_copy(char *dst, u32 cap, const char *src);    /* always terminates */
void st_cat(char *dst, u32 cap, const char *src);
int st_fmt(char *out, u32 cap, const char *fmt, ...); /* %s %d %u %x %08x %c %% */
int st_vfmt(char *out, u32 cap, const char *fmt, __builtin_va_list ap);
int st_parse_u32(const char *s, u32 *out);            /* decimal or 0x hex, whole string */
void st_hex(char *out, const u8 *in, u32 n);          /* lower-case, terminated */

typedef struct { char *p; u32 len, cap; int failed; } st_buf;
void sb_init(st_buf *b);
void sb_free(st_buf *b);
void sb_add(st_buf *b, const void *data, u32 n);
void sb_str(st_buf *b, const char *s);
void sb_fmt(st_buf *b, const char *fmt, ...);
void sb_json(st_buf *b, const char *s);               /* quoted + escaped JSON string */

/* ---- JSON reader (json.c) ---------------------------------------------- */
enum { JS_NULL, JS_BOOL, JS_NUM, JS_STR, JS_ARR, JS_OBJ };
typedef struct js_node {
  u8 type;
  const char *key;            /* member name when inside an object */
  const char *str;            /* JS_STR: text; JS_NUM: the digits as written */
  u32 num;                    /* JS_NUM (non-negative integers) / JS_BOOL */
  struct js_node *child, *next;
} js_node;
typedef struct { char *mem; u32 used, cap; } js_arena;
js_node *js_parse(char *text, u32 len, js_arena *a);  /* text is modified in place */
void js_free(js_arena *a);
js_node *js_get(js_node *obj, const char *key);
const char *js_str(js_node *obj, const char *key, const char *dflt);
u32 js_num(js_node *obj, const char *key, u32 dflt);

/* ---- checksums (hash.c) ----------------------------------------------------- */
void sha256_hex_file(const char *path, char out[65]);     /* "" when the file cannot be read */
