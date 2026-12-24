/* logs.c - saves the Store's log files to a USB stick, when asked to.
 *
 * The unit shows a stick as a folder \UH<number>, which is there only while it is plugged in. Every time gets a
 * folder of its own there, SPAppstore-logs\0001 and so on, so nothing saved earlier is lost. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

typedef struct { char names[4][24]; u32 n; } sticks_t;

static void stick(void *ctx, const char *name, int isdir)
{
  sticks_t *s = ctx;
  if (isdir && s->n < 4 && st_len(name) < sizeof s->names[0] && st_starts(name, "UH") && name[2] >= '0' && name[2] <= '9')
    st_copy(s->names[s->n++], sizeof s->names[0], name);
}

/* 0: saved, and "said" says where; -1: "said" says why not */
int store_save_logs(char *said, u32 cap)
{
  static const char *const TEMP[] = { "SPAppstore.log", "SPAppstore_boot.log" };
  static const char *const DATA[] = { "store.log", "view.log" };
  sticks_t sticks;
  char dir[80], from[300], to[340];
  u32 i, k, saved = 0, failed = 0;
  memset(&sticks, 0, sizeof sticks);
  pl_list("", stick, &sticks);
  if (!sticks.n) {
    pl_log("logs: no USB stick");
    st_copy(said, cap, "No USB stick found. Plug one in, wait a few seconds and tap again.");
    return -1;
  }
  for (k = 0; k < sticks.n; k++) {
    for (i = 1; i < 10000; i++) {
      st_fmt(dir, sizeof dir, "\\%s\\SPAppstore-logs\\%s%u", sticks.names[k], i < 10 ? "000" : i < 100 ? "00" : i < 1000 ? "0" : "", i);
      if (!pl_exists(dir)) break;
    }
    pl_log("logs: saving to %s", dir);
    if (i < 10000 && pl_mkdirs(dir) == 0) break;
    pl_log("logs: the folder could not be made");
  }
  if (k == sticks.n) {
    st_copy(said, cap, "The USB stick cannot be written to. It may be full or write-protected.");
    return -1;
  }
  for (i = 0; i < 4; i++) {
    const char *name = i < 2 ? DATA[i] : TEMP[i - 2];
    if (i < 2) data_path(from, sizeof from, name);
    else st_fmt(from, sizeof from, "\\Temp\\%s", name);
    if (!pl_exists(from)) continue;
    st_fmt(to, sizeof to, "%s\\%s", dir, name);
    if (pl_copy_open(from, to)) { failed++; pl_log("logs: %s could not be saved", from); }
    else saved++;
  }
  if (failed || !saved) {
    st_fmt(said, cap, "Only %u of %u logs could be saved. The USB stick may be full, or was taken out.", saved, saved + failed);
    return -1;
  }
  st_fmt(said, cap, "%u logs saved to the USB stick, in the folder %s. You can take it out now.", saved, st_find(dir, "SPAppstore-logs"));
  pl_log("logs: %u saved", saved);
  return 0;
}
