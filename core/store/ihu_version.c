/* ihu_version.c - which IHU this is, and which apps are made for it. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

/* The IHU 3.0 has a Renesas R-Car H1 with an SGX graphics core, the 3.2 an R-Car H2 with an RGX one, and
 * each one's Windows image holds only its own display driver. The 3.1 is taken to be of the H2 kind; no
 * 3.1 image has been looked at. Which of the two an H2 unit is, its board tells, as far as boards are known. */
static const struct { u32 revision, structure, ihu; } BOARDS[] = {
  { 5, 0x00010000u, IHU_32 },                         /* read on a 3.2 */
};

static u32 ihu_bit(const char *s)
{
  return st_eq(s, "3.0") ? IHU_30 : st_eq(s, "3.1") ? IHU_31 : st_eq(s, "3.2") ? IHU_32 : 0;
}

/* What the hardware says wins. Only on a board not in the list is the user asked which it is: kept in
 * <data>\\ihu, and of no effect where the hardware settles it. */
void detect_ihu(void)
{
  int sgx = pl_exists("\\Windows\\DDI_SGX.dll"), rgx = pl_exists("\\Windows\\DDI_RGX.dll");
  u32 can = sgx == rgx ? 0 : sgx ? IHU_30 : IHU_31 | IHU_32, is, size = 0, i;
  static u32 rev, structure, board;                   /* board: the versions it can be in */
  static int said;
  int saved_used = 0;
  char path[300], *saved;
  if (!said) {
    board = IHU_ALL;
    /* only an H2 unit is asked: the request was read from a 3.2's driver, and a 3.0 needs no answer */
    if (!sgx && pl_board(&rev, &structure) == 0) {
      st_fmt(g_st.board, sizeof g_st.board, "revision %u, structure 0x%08X", rev, structure);
      for (i = 0; i < sizeof BOARDS / sizeof *BOARDS; i++)
        if (BOARDS[i].revision == rev && BOARDS[i].structure == structure) board = BOARDS[i].ihu;
      pl_log("board: %s%s", g_st.board, board == IHU_ALL ? ", not a known one" : "");
    }
  }
  if (can & board) can &= board;
  is = can;
  data_path(path, sizeof path, "ihu");
  saved = pl_read_all(path, &size, 16);
  if (saved && ihu_bit(saved) != can && (ihu_bit(saved) & can)) { is = ihu_bit(saved); saved_used = 1; }
  pl_free(saved);
  if (!said || is != g_st.ihu)
    pl_log("this unit: %s%s (display driver SGX %d, RGX %d)", is == 0 ? "IHU version not known" : is == IHU_30 ? "IHU 3.0"
           : is == IHU_31 ? "IHU 3.1" : is == IHU_32 ? "IHU 3.2" : "IHU 3.1 or 3.2", saved_used ? ", as the user chose" : "", sgx, rgx);
  said = 1;
  g_st.ihu_can = can;
  g_st.ihu = is;
}

/* the user's switch on the info page: apps for other versions may be installed too. Kept as the file <data>\\ihu-any.
 * It does not cover the Store's own updates: a wrong one would leave the unit without a Store. */
static void any_path(char *out, u32 cap) { data_path(out, cap, "ihu-any"); }

void ihu_load_any(void)
{
  char path[300];
  any_path(path, sizeof path);
  g_st.ihu_any = pl_exists(path);
  if (g_st.ihu_any) pl_log("IHU checks are switched off by the user");
}

const char *store_ihu_any(int on)
{
  char path[300];
  any_path(path, sizeof path);
  if (on ? pl_write_all(path, "1", 1) : pl_exists(path) && pl_delete(path)) return "The choice could not be saved.";
  pl_lock(); g_st.ihu_any = on; pl_unlock();
  pl_log("IHU checks switched %s by the user", on ? "off" : "on");
  return 0;
}

const char *store_set_ihu(const char *version)
{
  char path[300];
  if (!(ihu_bit(version) & g_st.ihu_can)) return "This unit's hardware is not of that version.";
  data_path(path, sizeof path, "ihu");
  if (pl_write_all(path, version, st_len(version))) return "The choice could not be saved.";
  pl_lock(); detect_ihu(); pl_unlock();
  return 0;
}

/* the index's "ihu": a list such as ["3.0", "3.2"]. Left out means every version; a list that names
 * none we know means none, so a mistake there never lets an app onto the wrong unit */
u32 parse_ihu(js_node *n)
{
  u32 m = 0;
  if (!n) return IHU_ALL;
  if (n->type != JS_ARR) return 0;
  for (n = n->child; n; n = n->next) {
    if (n->type != JS_STR) continue;
    m |= ihu_bit(n->str);
  }
  return m;
}

int ihu_made_for(const st_app *a) { return a->ihu == IHU_ALL || (a->ihu & g_st.ihu) != 0; }
int ihu_ok(const st_app *a) { return g_st.ihu_any || ihu_made_for(a); }

void ihu_text(u32 m, char *out, u32 cap)
{
  st_fmt(out, cap, "%s%s%s%s%s", m & IHU_30 ? "3.0" : "", (m & IHU_30) && (m & (IHU_31 | IHU_32)) ? ", " : "",
         m & IHU_31 ? "3.1" : "", (m & IHU_31) && (m & IHU_32) ? ", " : "", m & IHU_32 ? "3.2" : "");
}
