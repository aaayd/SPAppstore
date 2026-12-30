/* cpu.c - can this unit's processor run the programs of a package?
 *
 * The IHU 3.0 has a Cortex-A9 with a small floating-point unit. A program built for the Cortex-A15 of the 3.2 has
 * instructions that the A9 does not know (a division, vfma, NEON): it ends in the middle, and one that starts with the
 * unit can take the unit down with it. So what is installed without anybody watching is read first, instruction by
 * instruction: tests/names.py does the same to Homebrew's own programs before a release. Only functions that the
 * program lists (.pdata) are read, without the constants between them. What cannot be read is not installed: that can
 * still be done by hand.
 *
 * By hand, only the programs that the unit starts by itself are read (service_check). An app that ends when somebody opens it is
 * a nuisance. A service that ends at every start of the unit can make it restart again and again, and then nobody can take it out. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define PROGRAM_MAX (48u * 1024u * 1024u)

static u32 rd16(const u8 *p) { return p[0] | (u32)p[1] << 8; }
static u32 rd32(const u8 *p) { return rd16(p) | rd16(p + 2) << 16; }

#define SURE 2                                        /* old: a Cortex-A9, but not NEON, which the one of a 3.0 may have */

/* one Thumb instruction of 32 bits; 0: this processor has it. old: a Cortex-A9 */
static const char *thumb_lacks(u32 a, u32 b, int old)
{
  if ((a & 0xEF00u) == 0xEE00u && (b & 0x0E10u) == 0x0A00u && ((a & 0xFFB0u) == 0xFEB0u || (a & 0xFF80u) == 0xFE00u)) return "ARMv8 floating point";
  if (!old) return 0;
  if ((a & 0xFFD0u) == 0xFB90u && (b & 0xF0F0u) == 0xF0F0u) return "sdiv/udiv";
  if ((a & 0xEF00u) == 0xEE00u && (b & 0x0E10u) == 0x0A00u && ((a & 0x00B0u) == 0x00A0u || (a & 0x00B0u) == 0x0090u)) return "vfma";
  if (old != SURE && ((a & 0xEF00u) == 0xEF00u || (a & 0xFF10u) == 0xF900u)) return "NEON";
  return 0;
}

/* the same for ARM code */
static const char *arm_lacks(u32 w, int old)
{
  if ((w & 0xFF000E10u) == 0xFE000A00u) return "ARMv8 floating point";
  if (!old) return 0;
  if ((w >> 28) != 15 && (w & 0x0FD0F0F0u) == 0x0710F010u) return "sdiv/udiv";
  if ((w >> 28) != 15 && (w & 0x0F000E10u) == 0x0E000A00u && ((w & 0x00B00000u) == 0x00A00000u || (w & 0x00B00000u) == 0x00900000u)) return "vfma";
  if (old != SURE && ((w & 0xFE000000u) == 0xF2000000u || (w & 0xFF100000u) == 0xF4000000u)) return "NEON";
  return 0;
}

static void is_data(u8 *data, u32 size, u32 at, u32 n)
{
  for (; n >= 2 && at < size; at += 2, n -= 2) data[at >> 4] |= (u8)(1u << (at >> 1 & 7));
}

/* one function, code[at..end). data: a bit for each half word that is a constant */
static const char *read_function(const u8 *code, u32 size, u8 *data, u32 at, u32 end, int thumb, int old, u32 *where)
{
  const char *why;
  u32 a, b, i, n;
  if (!thumb) {
    for (; at + 4 <= end; at += 4) {
      if (data[at >> 4] >> (at >> 1 & 7) & 1) continue;
      a = rd32(code + at);
      if ((a & 0x0F7F0000u) == 0x051F0000u) is_data(data, size, at + 8 + ((a & 0x00800000u) ? a & 0xFFFu : 0u - (a & 0xFFFu)), 4);      /* ldr r, [pc, #n] */
      else if ((a & 0x0F3F0E00u) == 0x0D1F0A00u) is_data(data, size, at + 8 + ((a & 0x00800000u) ? (a & 0xFFu) * 4 : 0u - (a & 0xFFu) * 4), a & 0x100u ? 8 : 4);     /* vldr */
      if ((why = arm_lacks(a, old)) != 0) { *where = at; return why; }
    }
    return 0;
  }
  while (at + 2 <= end) {
    if (data[at >> 4] >> (at >> 1 & 7) & 1) { at += 2; continue; }
    a = rd16(code + at);
    if (a < 0xE800u) {
      if ((a & 0xF800u) == 0x4800u) is_data(data, size, ((at + 4) & ~3u) + (a & 0xFFu) * 4, 4);
      at += 2;
      continue;
    }
    if (at + 4 > size) break;
    b = rd16(code + at + 2);
    n = (at + 4) & ~3u;
    if ((a & 0xFE5Fu) == 0xF81Fu) is_data(data, size, a & 0x80u ? n + (b & 0xFFFu) : n - (b & 0xFFFu), 4);
    else if ((a & 0xFE5Fu) == 0xE85Fu && a != 0xE8DFu) is_data(data, size, a & 0x80u ? n + (b & 0xFFu) * 4 : n - (b & 0xFFu) * 4, 8);
    else if ((a & 0xFF3Fu) == 0xED1Fu) is_data(data, size, a & 0x80u ? n + (b & 0xFFu) * 4 : n - (b & 0xFFu) * 4, b & 0x100u ? 8 : 4);
    else if (a == 0xE8DFu && (b & 0xFFE0u) == 0xF000u) {        /* tbb, tbh: the table that follows, up to where its first jump goes */
      u32 wide = b >> 4 & 1, base = at + 4, first = end, to;
      for (i = 0; base + i + wide < first; i += 1 + wide) {
        to = base + 2 * (wide ? rd16(code + base + i) : code[base + i]);
        if (to < first) first = to;
      }
      if (first > base) is_data(data, size, base, (first - base + 1) & ~1u);
    }
    if ((why = thumb_lacks(a, b, old)) != 0) { *where = at; return why; }
    at += 4;
  }
  return 0;
}

/* a program or library; 0: it can run here */
static const char *read_program(const u8 *f, u32 n, int old, u32 *where)
{
  u32 pe, cpu, sections, table, i, k, text = 0, text_n = 0, text_va = 0, list = 0, list_n = 0, entry, base;
  const char *why = 0;
  u8 *data;
  *where = 0;
  if (n < 64) return "it is damaged";
  pe = rd32(f + 60);
  if (pe > n || n - pe < 24 + 96 || rd32(f + pe) != 0x4550u) return "it is damaged";
  cpu = rd16(f + pe + 4);
  if (cpu != 0x1C0u && cpu != 0x1C2u && cpu != 0x1C4u) return "it is not for this kind of processor";
  sections = rd16(f + pe + 6);
  table = pe + 24 + rd16(f + pe + 20);
  entry = rd32(f + pe + 24 + 16);
  base = rd32(f + pe + 24 + 28);
  if (sections > 96 || table > n || n - table < sections * 40) return "it is damaged";
  for (i = 0; i < sections; i++) {
    const u8 *s = f + table + 40 * i;
    char name[9];
    u32 size = rd32(s + 8), va = rd32(s + 12), raw = rd32(s + 16), off = rd32(s + 20);
    if (raw < size) size = raw;
    if (off > n || size > n - off) return "it is damaged";
    memcpy(name, s, 8); name[8] = 0;
    if (st_eq(name, ".text")) { text = off; text_n = size & ~1u; text_va = va; }
    if (st_eq(name, ".pdata")) { list = off; list_n = size / 8; }
  }
  if (!text_n) return cpu && !entry ? 0 : "its instructions cannot be read";      /* a library of pictures has none */
  if (!list_n) return "it does not say where its functions are";
  data = pl_alloc(text_n / 16 + 1);
  if (!data) return "there is not enough memory to read it";
  /* the list counts from the program's own start, or, by older compilers, from the start of the memory: its first entry tells */
  for (i = 0; i < list_n && !(rd32(f + list + 8 * i) & ~1u); i++) {}
  if (i == list_n || rd32(f + list + 8 * i) < base + text_va) base = 0;
  for (i = 0, k = 0; i < list_n && !why; i++) {       /* in the order of their addresses */
    u32 at = rd32(f + list + 8 * i), next = text_n, thumb = at & 1;
    at &= ~1u;
    if (!at) continue;                                /* what fills the section up */
    at -= base;
    if (at < text_va || at - text_va >= text_n) continue;                          /* in another section */
    if (i + 1 < list_n && (rd32(f + list + 8 * (i + 1)) & ~1u)) {
      next = (rd32(f + list + 8 * (i + 1)) & ~1u) - base;
      if (next <= at) { why = "its list of functions is not in order"; break; }
      next = next - text_va < text_n ? next - text_va : text_n;
    }
    if (!(entry & 1) && entry > at && entry - text_va < next) next = entry - text_va;       /* it starts with a few lines of ARM code, which are not listed */
    if (!why) { why = read_function(f + text, text_n, data, at - text_va, next, (int)thumb, old, where); *where += text_va; k++; }
  }
  pl_free(data);
  if (!why && !k) why = "it does not say where its functions are";
  return why;
}

typedef struct { const char *dir; char *err; u32 cap; int depth, old, bad; u32 programs; } cpu_ctx;

static void cpu_one(void *vctx, const char *name, int isdir)
{
  cpu_ctx *c = vctx, sub;
  char *path;
  pl_file f;
  u8 mz[2];
  u32 n = 0, where = 0;
  int program;
  if (c->bad || !(path = pl_alloc(600))) { c->bad = 1; return; }
  st_fmt(path, 600, "%s\\%s", c->dir, name);
  if (isdir) {
    if (c->depth < 12) {
      sub = *c; sub.dir = path; sub.depth++;
      pl_list(path, cpu_one, &sub);
      c->bad = sub.bad; c->programs = sub.programs;
    }
    pl_free(path);
    return;
  }
  f = pl_open(path, 0);
  program = f && pl_read(f, mz, 2) == 2 && mz[0] == 'M' && mz[1] == 'Z';
  pl_close(f);
  if (program) {
    u8 *all = pl_read_all(path, &n, PROGRAM_MAX);
    const char *why = all ? read_program(all, n, c->old, &where) : "it could not be read";
    pl_free(all);
    c->programs++;
    if (why) {
      c->bad = 1;
      pl_log("cpu: %s: %s, at %x", name, why, where);
      if (why[0] == 'i' && why[1] == 't') st_fmt(c->err, c->cap, "%s was not installed by itself: %s.", name, why);
      else if (st_starts(why, "there is")) st_fmt(c->err, c->cap, "%s was not installed by itself: %s.", name, why);
      else st_fmt(c->err, c->cap, "%s has instructions that this IHU's processor does not have (%s). It was not installed.", name, why);
    }
  }
  pl_free(path);
}

/* every program and library in an app folder; 0: the processor can run them all. view: the one its manifest names */
const char *cpu_check(const char *dir, const char *view, char *err, u32 cap)
{
  cpu_ctx c;
  char path[600];
  pl_file f;
  u8 mz[2] = { 0, 0 };
  if (g_st.any_cpu) return 0;
  c.dir = dir; c.err = err; c.cap = cap; c.depth = 0; c.bad = 0; c.programs = 0;
  c.old = g_st.ihu != IHU_32;                         /* not known, or could be an older one: the strict way */
  st_fmt(path, sizeof path, "%s\\%s", dir, view);
  f = pl_open(path, 0);
  if (f) pl_read(f, mz, 2);
  pl_close(f);
  if (mz[0] != 'M' || mz[1] != 'Z') { st_copy(err, cap, "The app's program is not a program for this unit. It was not installed."); return err; }
  err[0] = 0;
  if (pl_list(dir, cpu_one, &c) || c.bad) { if (!err[0]) st_copy(err, cap, "The app's programs could not be checked. It was not installed."); return err; }
  pl_log("cpu: %u program(s) checked for a %s, all instructions are there", c.programs, c.old ? "Cortex-A9" : "Cortex-A15");
  return 0;
}

/* the programs in an app folder that the unit starts by itself; 0: none of them has an instruction that this processor
 * lacks for certain. One that cannot be read is let through: nothing is known against it, and somebody asked for it */
const char *service_check(const char *dir, char *err, u32 cap)
{
  st_manifest *m = pl_alloc(sizeof *m);
  char path[600];
  const char *why, *bad = 0;
  u32 n = 0, where = 0, i;
  u8 *raw;
  st_fmt(path, sizeof path, "%s\\ManifestFile.ini", dir);
  raw = m && !g_st.any_cpu ? pl_read_all(path, &n, 65536) : 0;
  if (raw) manifest_read(raw, n, m);
  for (i = 0; raw && i < 4 && !bad; i++) {
    u8 *program;
    if (!m->service[i][0]) continue;
    st_fmt(path, sizeof path, "%s\\%s", dir, m->service[i]);
    program = pl_read_all(path, &n, PROGRAM_MAX);
    why = program ? read_program(program, n, g_st.ihu != IHU_32 ? SURE : 0, &where) : "it could not be read";
    pl_free(program);
    if (!why) continue;
    pl_log("cpu: %s, which starts with the unit: %s, at %x", m->service[i], why, where);
    if (st_starts(why, "it ") || st_starts(why, "its ") || st_starts(why, "there is")) continue;
    st_fmt(err, cap, "%s starts with the unit, and this IHU's processor cannot run it (%s). The unit could then restart again and again. Nothing was changed.", m->service[i], why);
    bad = err;
  }
  pl_free(raw); pl_free(m);
  return bad;
}
