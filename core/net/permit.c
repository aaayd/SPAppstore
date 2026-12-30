/* permit.c - the service's side of the network permit: asks the view to register a host with the
 * unit's network framework before the service connects to it (permit.h says why). */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "net/permit.h"

#define VIEW_GONE_MS 5000u                  /* a view that has not looked for this long is not there */
#define VIEW_WAIT_MS 10000u                 /* the view may still be starting */
#define ANSWER_MS 25000u                    /* how long the view may take to answer */

static permit_block *g_block;
static int g_on, g_alone;
static char g_held[256];
static u16 g_port;
static u32 g_epoch;                         /* the view that holds it */
static wchar_t g_map[40] = PERMIT_MAP;

#ifndef ST_IHU
void permit_map(const char *name) { u32 i; for (i = 0; name[i] && i < 39; i++) g_map[i] = (u8)name[i]; g_map[i] = 0; }
#endif

void permit_enable(int on)
{
  g_on = on;
  if (on && !g_block) g_block = pl_shared(g_map, sizeof(permit_block));
  if (on && !g_block) pl_log("permit: no shared memory with the screen");
}

static int view_alive(void)
{
  u32 beat = PERMIT_LOAD(g_block->beat);
  return beat && pl_ticks() - beat < VIEW_GONE_MS;
}

void permit_alone(int on) { g_alone = on; }
int permit_screen(void) { return g_on && g_block && view_alive(); }
int permit_shown(void) { return permit_screen() && !PERMIT_LOAD(g_block->hidden); }

static u32 ask(const char *host, u16 port)
{
  u32 seq = g_block->want + 1;
  st_copy(g_block->host, sizeof g_block->host, host);
  g_block->port = port;
  PERMIT_STORE(g_block->want, seq);
  return seq;
}

int permit_acquire(const char *host, u16 port, char *why, u32 whycap)
{
  u32 t, seq;
  if (!g_on || st_eq(host, "127.0.0.1")) return 0;
  if (!g_block) { st_copy(why, whycap, "no connection to the Store's screen"); return -1; }
  if (st_len(host) >= sizeof g_held) { st_copy(why, whycap, "the host name is too long"); return -1; }
  for (t = pl_ticks(); !view_alive(); pl_sleep(100)) {
    if (http_stopped()) { g_held[0] = 0; st_copy(why, whycap, "stopped"); return -1; }
    if (g_alone || pl_ticks() - t > VIEW_WAIT_MS) {
      g_held[0] = 0;
      st_copy(why, whycap, "open the Store's screen: the network permit is registered by it");
      pl_log("permit: no screen is running, cannot register %s", host);
      return -1;
    }
  }
  if (g_port == port && st_ieq(g_held, host) && g_epoch == PERMIT_LOAD(g_block->epoch)) return 0;                  /* still registered from the last connection */
  g_held[0] = 0;
  pl_log("permit: asking the screen to register %s", host);
  seq = ask(host, port);
  for (t = pl_ticks(); PERMIT_LOAD(g_block->done) != seq; pl_sleep(50)) {
    if (http_stopped()) { st_copy(why, whycap, "stopped"); return -1; }      /* the next request takes the place of this one */
    if (!view_alive()) { st_copy(why, whycap, "the Store's screen closed during the network request"); pl_log("permit: %s", why); return -1; }
    if (pl_ticks() - t > ANSWER_MS) { st_copy(why, whycap, "the Store's screen did not answer the network request"); pl_log("permit: %s", why); return -1; }
  }
  if (g_block->state != PERMIT_READY) {
    st_copy(why, whycap, g_block->text);
    pl_log("permit: refused for %s: %s", host, why);
    return -1;
  }
  st_copy(g_held, sizeof g_held, host);
  g_port = port;
  g_epoch = PERMIT_LOAD(g_block->epoch);
  pl_log("permit: granted for %s (%s) after %u ms", host, g_block->text, pl_ticks() - t);
  return 0;
}

int permit_held(const char *host, u16 port)
{
  if (!g_on || st_eq(host, "127.0.0.1")) return 1;
  return g_block && view_alive() && g_port == port && st_ieq(g_held, host) && g_epoch == PERMIT_LOAD(g_block->epoch);
}

void permit_release(void)
{
  if (!g_on || !g_block || !g_held[0]) return;
  g_held[0] = 0;
  ask("", 0);
}
