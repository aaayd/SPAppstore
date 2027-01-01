/* needs.c - is everything there that a program needs before its first line runs?
 *
 * Windows CE does not start a program that is linked to a library which is not to be found, or to a function that the
 * library does not have. For what the unit starts by itself that is so at every start, and no guard inside the program
 * can help, as none of its lines run. So its list of imports is read before it is installed, and that of the libraries
 * that the app brings along.
 *
 * To refuse a good app would be worse than to let a bad one through. "Missing" is said only when that is certain, and
 * what cannot be told goes to store.log:
 *   - A library that the app brings: its file says which functions it has. It is never loaded, as that would run it.
 *   - A library of the unit whose file can be read: the same. Many are in the ROM, where a file cannot be read. Of those only
 *     the ones that this very service is linked to are asked, as they are loaded anyway, and only by name.
 *   - A library that is nowhere: where the unit's loader looks is not known in full. So first this has to see all the
 *     libraries that every unit has (KNOWN); then the loader itself is asked for the one that is missing.
 * Not looked at: libraries that are loaded later (delay-load, LoadLibrary), and what the unit's own libraries need. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

#define PROGRAM_MAX (48u * 1024u * 1024u)
#define NAME_MAX 64u                                  /* of a library */
#define FUNCTION_MAX 1024u
#define OWN_MAX 48u                                   /* libraries of the app that are followed */

/* on every unit: the @dll lines of ihu/on-both-units.txt (tests/names.py compares them) */
static const char *const KNOWN[] = {
  "appsettinglib.dll", "coredll.dll", "fwpuclnt.dll", "iphlpapi.dll", "ipilib.dll", "iviextension.dll", "nstandardlib.dll", "nstoragelib.dll", "qt5core.dll",
  "qt5gui.dll", "qt5network.dll", "qt5qml.dll", "qt5quick.dll", "qtvictoriaif.dll", "toolhelp.dll", "ws2.dll" };

static u32 rd16(const u8 *p) { return p[0] | (u32)p[1] << 8; }
static u32 rd32(const u8 *p) { return rd16(p) | rd16(p + 2) << 16; }

/* ---- a program or library, as it lies in its file. Nothing in it is believed ---- */

typedef struct { u8 *f; u32 n, sections, table, exports, imports; } image;

/* what is at an address of the program, and how many bytes follow in the file; 0: nothing */
static const u8 *at(const image *m, u32 rva, u32 *left)
{
  u32 i;
  for (i = 0; i < m->sections; i++) {
    const u8 *s = m->f + m->table + 40 * i;
    u32 va = rd32(s + 12), size = rd32(s + 16), off = rd32(s + 20);
    if (off > m->n) continue;
    if (size > m->n - off) size = m->n - off;
    if (rva < va || rva - va >= size) continue;
    *left = size - (rva - va);
    return m->f + off + (rva - va);
  }
  return 0;
}

static const u8 *bytes(const image *m, u32 rva, u32 n)
{
  u32 left = 0;
  const u8 *p = at(m, rva, &left);
  return p && left >= n ? p : 0;
}

/* a name that ends within max bytes and is plain text; 0: it is not */
static const char *text(const image *m, u32 rva, u32 max)
{
  u32 left = 0, i;
  const u8 *p = at(m, rva, &left);
  if (!p) return 0;
  for (i = 0; i < left && i < max; i++) {
    if (!p[i]) return i ? (const char *)p : 0;
    if (p[i] <= ' ' || p[i] > '~') return 0;
  }
  return 0;
}

static void image_close(image *m) { pl_free(m->f); m->f = 0; }

/* 0: it is a program for the unit, to be closed */
static int image_open(image *m, const char *path)
{
  u32 pe, size, dirs, cpu;
  memset(m, 0, sizeof *m);
  m->f = pl_read_all(path, &m->n, PROGRAM_MAX);
  if (!m->f) return -1;
  if (m->n < 64 || m->f[0] != 'M' || m->f[1] != 'Z') goto no;
  pe = rd32(m->f + 60);
  if (pe > m->n || m->n - pe < 24 + 96 || rd32(m->f + pe) != 0x4550u || rd16(m->f + pe + 24) != 0x10Bu) goto no;
  cpu = rd16(m->f + pe + 4);
  if (cpu != 0x1C0u && cpu != 0x1C2u && cpu != 0x1C4u) goto no;
  m->sections = rd16(m->f + pe + 6);
  size = rd16(m->f + pe + 20);
  m->table = pe + 24 + size;
  if (size < 96 || m->sections > 96 || m->table > m->n || m->n - m->table < m->sections * 40) goto no;
  dirs = rd32(m->f + pe + 24 + 92);
  if (dirs > 0 && size >= 96 + 8) m->exports = rd32(m->f + pe + 24 + 96);
  if (dirs > 1 && size >= 96 + 16) m->imports = rd32(m->f + pe + 24 + 104);
  return 0;
no:
  image_close(m);
  return -1;
}

/* is the name there the one that is looked for? 0: yes; else which of them comes first. bad: there is no name */
static int compare(const image *m, u32 rva, const char *name, int *bad)
{
  u32 left = 0, i;
  const u8 *p = at(m, rva, &left);
  for (i = 0; p && i < left; i++) {
    if (p[i] != (u8)name[i]) return p[i] < (u8)name[i] ? -1 : 1;
    if (!p[i]) return 0;
  }
  *bad = 1;
  return 1;
}

/* does a library have this function? name 0: the one with this number. 1, 0, or -1: its list cannot be read */
static int has(const image *m, const char *name, u32 number)
{
  const u8 *e, *functions, *names, *numbers;
  u32 first, nf, nn, i, lo, hi;
  int bad = 0;
  if (!m->exports) return 0;
  if (!(e = bytes(m, m->exports, 40))) return -1;
  first = rd32(e + 16); nf = rd32(e + 20); nn = rd32(e + 24);
  if (nf > 65536 || nn > 65536) return -1;
  functions = nf ? bytes(m, rd32(e + 28), nf * 4) : e;
  if (!functions) return -1;
  if (!name) return number >= first && number - first < nf && rd32(functions + 4 * (number - first)) != 0;
  if (!nn) return 0;
  names = bytes(m, rd32(e + 32), nn * 4);
  numbers = bytes(m, rd32(e + 36), nn * 2);
  if (!names || !numbers) return -1;
  for (lo = 0, hi = nn; lo < hi; ) {                  /* they are in order, ... */
    int c;
    i = lo + (hi - lo) / 2;
    c = compare(m, rd32(names + 4 * i), name, &bad);
    if (bad) return -1;
    if (!c) return rd16(numbers + 2 * i) < nf ? rd32(functions + 4 * rd16(numbers + 2 * i)) != 0 : -1;
    if (c < 0) lo = i + 1; else hi = i;
  }
  for (i = 0; i < nn; i++) {                          /* ... but before one is called missing, all are looked at */
    if (!compare(m, rd32(names + 4 * i), name, &bad)) return 1;
    if (bad) return -1;
  }
  return 0;
}

/* ---- where libraries are ---- */

typedef struct { const char *name; int depth, found; const char *dir; } search;

static void look_below(void *vctx, const char *name, int isdir)
{
  search *s = vctx, sub;
  char *path;
  if (s->found) return;
  if (!isdir) { s->found = st_ieq(name, s->name); return; }
  if (s->depth >= 5 || (s->depth == 1 && !st_ieq(name, "app"))) return;           /* \HDD3\Qt\<id>\app: not its data */
  if (!(path = pl_alloc(600))) { s->found = 1; return; }
  st_fmt(path, 600, "%s\\%s", s->dir, name);
  if (st_len(path) > 380) { s->found = 1; pl_free(path); return; }                /* longer than pl_list takes: not known */
  sub = *s; sub.dir = path; sub.depth++;
  if (pl_list(path, look_below, &sub) && !pl_exists(path)) sub.found = 1;         /* it went away: not known */
  s->found = sub.found;
  pl_free(path);
}

/* is there an app on the unit that brings a library of this name? If that app runs, to ask the loader for it could run
 * the library in here */
static int another_has(const char *name)
{
  search s;
  s.name = name; s.depth = 0; s.found = 0; s.dir = g_st.qt_root;
  pl_list(g_st.qt_root, look_below, &s);
  return s.found;
}

typedef struct { char dir[2][260]; int sees_all; } places;      /* the unit's own libraries: \Windows, and where its Qt is */

static int in_place(const places *p, int i, const char *name)
{
  char path[340];
  if (!p->dir[i][0]) return 0;
  st_fmt(path, sizeof path, "%s\\%s", p->dir[i], name);
  return pl_exists(path);
}

static int is_known(const char *name)
{
  u32 i;
  for (i = 0; i < sizeof KNOWN / sizeof *KNOWN; i++) if (st_ieq(name, KNOWN[i])) return 1;
  return 0;
}

static void places_find(places *p)
{
  u32 i;
  const char *not = 0;
  memset(p, 0, sizeof *p);
  st_copy(p->dir[0], sizeof p->dir[0], "\\Windows");
  if (pl_library_folder(p->dir[1], sizeof p->dir[1]) || st_ieq(p->dir[1], p->dir[0])) p->dir[1][0] = 0;
  for (i = 0; i < sizeof KNOWN / sizeof *KNOWN && !not; i++) if (!in_place(p, 0, KNOWN[i]) && !in_place(p, 1, KNOWN[i])) not = KNOWN[i];
  p->sees_all = !not;
  pl_log("needs: the unit's libraries are in %s%s%s%s%s", p->dir[0], p->dir[1][0] ? " and " : "", p->dir[1],
         not ? ", but not all of them: a missing library cannot be told. Not seen: " : "", not ? not : "");
}

/* ---- the check ---- */

typedef struct {
  places unit;
  char dir[600];                                      /* of the service: there its libraries are looked for first */
  char own[OWN_MAX][NAME_MAX];                        /* the app's libraries that it is linked to, and those that they are linked to ... */
  u32 nown, functions, unknown;
  const char *who;                                    /* whose imports are read */
  char what[160];                                     /* what is missing */
} needs;

static void unknown(needs *c, const char *library, const char *why)
{
  if (++c->unknown <= 12) pl_log("needs: %s, %s: %s", c->who, library, why);
}

/* the name of a library as its file is called; 0: not one that can be looked for */
static int library_name(const char *in, char *out)
{
  u32 i, dot = 0;
  if (!in) return 0;
  for (i = 0; in[i]; i++) {
    char l = st_lower(in[i]);
    if (i >= NAME_MAX - 5 || !((l >= 'a' && l <= 'z') || (l >= '0' && l <= '9') || l == '_' || l == '-' || l == '+' || l == '.')) return 0;
    if (l == '.') dot = i + 1;
    out[i] = in[i];
  }
  if (!i || in[0] == '.' || in[i - 1] == '.') return 0;
  out[i] = 0;
  if (!dot) st_cat(out, NAME_MAX, ".dll");
  return 1;
}

/* The next library in the list of imports: 1, 0: there is no other, -1: the list is damaged */
static int next_library(const image *m, u32 i, char *name, u32 *functions)
{
  const u8 *d = i < 256 ? bytes(m, m->imports + 20 * i, 20) : 0;
  if (!d) return -1;
  if (!rd32(d + 12)) return 0;
  *functions = rd32(d);
  if (!*functions || !rd32(d + 16)) return -1;        /* old linkers leave out the first list: what CE does then is not known */
  return library_name(text(m, rd32(d + 12), NAME_MAX), name) ? 1 : -1;
}

/* the next function: 1 (name 0: by its number), 0, -1 */
static int next_function(const image *m, u32 list, u32 i, const char **name, u32 *number)
{
  const u8 *p = i < 16384 ? bytes(m, list + 4 * i, 4) : 0;
  u32 v;
  if (!p) return -1;
  v = rd32(p);
  *name = 0; *number = v & 0xFFFFu;
  if (!v) return 0;
  if (v >> 31) return v & 0x7FFF0000u ? -1 : 1;
  *name = text(m, v + 2, FUNCTION_MAX);
  return *name ? 1 : -1;
}

static int sound(const image *m)
{
  char library[NAME_MAX];
  const char *name;
  u32 i, k, list, number;
  int rc, more;
  if (!m->imports) return 1;
  for (i = 0; (rc = next_library(m, i, library, &list)) > 0; i++) {
    for (k = 0; (more = next_function(m, list, k, &name, &number)) > 0; k++) {}
    if (more) return 0;
  }
  return rc == 0;
}

/* one library, and what is wanted of it; 1: something is missing for certain, and c->what says what */
static int look_at(needs *c, const image *m, const char *library, u32 list)
{
  image from[3];                                      /* in the app's folder, and the two places of the unit */
  char path[680];
  const char *name;
  u32 k, number, i, lost = 0;
  int own, there[3], missing = 0;
  memset(from, 0, sizeof from);
  st_fmt(path, sizeof path, "%s\\%s", c->dir, library);
  own = there[0] = pl_exists(path);
  if (own) image_open(&from[0], path);
  for (i = 0; i < 2; i++) {
    there[i + 1] = in_place(&c->unit, (int)i, library);
    if (!there[i + 1]) continue;
    st_fmt(path, sizeof path, "%s\\%s", c->unit.dir[i], library);
    image_open(&from[i + 1], path);
  }
  if (!there[1] && !there[2] && is_known(library)) there[1] = 1;
  if (!own && !there[1] && !there[2]) {
    if (!c->unit.sees_all) unknown(c, library, "not in the app, and it cannot be told whether the unit has it");
    else if (another_has(library)) unknown(c, library, "not in the app, and not seen on the unit but in an app, so the unit is not asked for it");
    else if (pl_library_loads(library)) unknown(c, library, "not in the app, and not seen on the unit, but its loader does not say that it is missing");
    else { st_fmt(c->what, sizeof c->what, "the library %s", library); missing = 1; }
    return missing;
  }
  for (k = 0; !missing && next_function(m, list, k, &name, &number) > 0; k++) {
    int found = 0, sure = 1;
    c->functions++;
    for (i = 0; i < 3 && !found; i++) {               /* which one the unit takes when there are two is not known: so each has to lack it */
      int is;
      if (!there[i]) continue;
      is = from[i].f ? has(&from[i], name, number) : i && name ? pl_library_has(library, name) : -1;
      if (is > 0) found = 1;
      if (is < 0) sure = 0;
    }
    if (found) continue;
    if (!sure) { lost++; continue; }
    missing = 1;
    if (!name) st_fmt(c->what, sizeof c->what, "function number %u of %s", number, library);
    else {
      char cut[41];                                   /* the user reads less than 200 letters in all (st_job) */
      st_copy(cut, sizeof cut, name);
      pl_log("needs: %s has no %s", library, name);
      st_fmt(c->what, sizeof c->what, "%s%s of %s", cut, st_len(name) >= sizeof cut ? "..." : "", library);
    }
  }
  for (i = 0; i < 3; i++) image_close(&from[i]);
  if (lost) {
    st_fmt(path, sizeof path, "it cannot be told whether %u of its functions are there", lost);
    unknown(c, library, path);
  }
  if (own && !there[1] && !there[2] && !missing) {    /* what it needs itself */
    for (i = 0; i < c->nown && !st_ieq(c->own[i], library); i++) {}
    if (i == OWN_MAX) unknown(c, library, "one library too many, it is not followed");
    else if (i == c->nown) st_copy(c->own[c->nown++], NAME_MAX, library);
  }
  return missing;
}

/* the imports of one program or library; 1: something is missing */
static int look_through(needs *c, const char *file)
{
  char path[680], library[NAME_MAX];
  image m;
  u32 i, list;
  int missing = 0;
  c->who = file;
  st_fmt(path, sizeof path, "%s\\%s", c->dir, file);
  if (image_open(&m, path)) { unknown(c, "all of it", "it cannot be read as a program for this unit"); return 0; }
  if (!sound(&m)) unknown(c, "all of it", "its list of imports cannot be read");
  else if (m.imports) for (i = 0; !missing && next_library(&m, i, library, &list) > 0; i++) missing = look_at(c, &m, library, list);
  image_close(&m);
  return missing;
}

/* what the unit starts by itself out of an app folder; 0: nothing is known to be missing */
const char *needs_check(const char *dir, char *err, u32 cap)
{
  st_manifest *mf = pl_alloc(sizeof *mf);
  needs *c = pl_alloc(sizeof *c);
  char path[600];
  const char *bad = 0;
  u32 n = 0, i, k, last;
  u8 *raw;
  st_fmt(path, sizeof path, "%s\\ManifestFile.ini", dir);
  raw = mf && c ? pl_read_all(path, &n, 65536) : 0;
  if (raw) manifest_read(raw, n, mf);
  for (i = 0; raw && i < 4 && !bad; i++) {
    char *service = mf->service[i], *file = service;
    int missing, up = 0;
    if (!service[0]) continue;
    for (k = 0, last = 0; service[k]; k++) {
      if (service[k] == '/') service[k] = '\\';
      if (service[k] == '\\') last = k + 1;
      if (service[k] == ':' || (service[k] == '.' && service[k + 1] == '.')) up = 1;
    }
    if (up || service[0] == '\\' || !service[last]) { pl_log("needs: %s is not in the app, and not looked at", service); continue; }
    if (!c->unit.dir[0][0]) places_find(&c->unit);
    c->nown = c->functions = c->unknown = 0;
    file = service + last;
    if (last) service[last - 1] = 0;
    st_fmt(c->dir, sizeof c->dir, "%s%s%s", dir, last ? "\\" : "", last ? service : "");
    missing = look_through(c, file);
    for (k = 0; k < c->nown && !missing; k++) missing = look_through(c, c->own[k]);
    if (!missing) {
      pl_log("needs: %s, which starts with the unit: %u function(s) and %u librar%s of its own looked at, nothing is known to be missing; %u thing(s) could not be told",
             file, c->functions, c->nown, c->nown == 1 ? "y" : "ies", c->unknown);
      continue;
    }
    pl_log("needs: %s, which starts with the unit: %s is missing, for %s", file, c->what, c->who);
    st_fmt(err, cap, "%s starts with the unit, but %s is missing. The unit could then restart again and again. Nothing was changed.", file, c->what);
    if (st_len(err) >= sizeof g_st.job.error) st_copy(err, cap, "Something is missing that a service of this app needs, which starts with the unit. The unit could then restart again and again. Nothing was changed.");
    bad = err;
  }
  pl_free(raw); pl_free(mf); pl_free(c);
  return bad;
}
