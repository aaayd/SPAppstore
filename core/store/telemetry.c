/* telemetry.c - one report about the unit and the car, if the user agrees to it: once, and again only when what is in it changes.
 *
 * What it says is all in write_report(): nothing in it names the car or its owner, and there is no number to tell cars
 * apart or to join two reports. The screen shows the very text that is sent. docs/telemetry.md is the page for users.
 *
 *   <data>\telemetry        "1" the user agreed, "0" did not; not there: was not asked yet. Nobody is asked twice: it is "0" as
 *                           soon as the question is on the screen, so one that never gets an answer is a no
 *   <data>\telemetry-sent   the version that sent it. From then on nothing goes out by itself any more, as long as FORMAT is the
 *                           same; with another version the user can share it again (the info page)
 *   <data>\telemetry-format what FORMAT was then. Not there: 1
 *   <data>\telemetry-tried  the version that has made its try, written before it: one for each version, whatever comes of it
 *   <data>\car-reading      the version that is just reading the car's settings. Still there later: that ended it, or never came
 *                           back, and this version does not try it again
 *
 * The address comes from the build (build.py, TELEMETRY_URL). It is no secret, as everybody can read it out of the
 * program: all it can do is take a report. Without one there is no telemetry and no question. "preview" asks and shows
 * everything and sends nothing. What the server answers is not looked at, apart from its status. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "net/permit.h"
#include "store/store.h"
#include "store/internal.h"

#ifndef ST_TELEMETRY
#define ST_TELEMETRY ""
#endif
/* What is in the report. One higher whenever a field is added or means something else, and never for anything else: every car
 * that agreed then sends it once more. First teach it to the server (server/src/worker.js), and docs/telemetry.md, the full list */
#define FORMAT 1u
#define CAR_WAIT_MS 5000u
#define FRESH_MS 60000u                               /* so long after a refresh that got through there still is a connection */

static char g_url[200] = ST_TELEMETRY;
static int g_asked, g_agreed;
static int g_again;                                   /* the user wants it sent again, this once */
static int g_wanted;                                  /* the refresh that is going on, or comes next, is the screen's */
static u32 g_sent, g_format;                          /* the version that sent it, or 0, and what FORMAT was */
static int g_tried, g_waiting;                        /* this version has made its try; there was no connection for it yet */
static u32 g_online;                                  /* when a refresh last got through, or 0 */
static volatile int g_reading, g_sending, g_given_way;
static char *g_report;                                /* once it is there it stays as it is */

void telemetry_url(const char *url) { st_copy(g_url, sizeof g_url, url); }
static int preview(void) { return st_eq(g_url, "preview"); }
static int there(void) { return preview() || http_url_ok(g_url); }

static u32 version_in(const char *name)               /* the version in the file, or 0 */
{
  char path[300], *t;
  u32 n = 0, v = 0;
  data_path(path, sizeof path, name);
  t = pl_read_all(path, &n, 16);
  if (!t || !st_parse_u32(t, &v)) v = 0;
  pl_free(t);
  return v;
}

static int is_version(const char *name) { return version_in(name) == ST_VERSION_CODE; }

static int put(const char *name, const char *text)
{
  char path[300];
  data_path(path, sizeof path, name);
  return pl_write_all(path, text, st_len(text));
}

static int put_number(const char *name, u32 v)
{
  char t[16];
  st_fmt(t, sizeof t, "%u", v);
  return put(name, t);
}

void telemetry_load(void)
{
  char path[300], *t;
  u32 n = 0;
  data_path(path, sizeof path, "telemetry");
  t = pl_read_all(path, &n, 16);
  g_asked = t && (t[0] == '0' || t[0] == '1');
  g_agreed = g_asked && t[0] == '1';
  pl_free(t);
  g_sent = version_in("telemetry-sent");
  g_format = version_in("telemetry-format");
  if (!g_format) g_format = 1;                        /* 1.4.3 did not write it down */
  g_tried = is_version("telemetry-tried") || g_sent == ST_VERSION_CODE;
  if (there()) pl_log("hardware report: %s%s%s", g_sent && g_format == FORMAT ? "sent before" : !g_asked ? "the user was not asked yet" : g_agreed ? "agreed to" : "not wanted", !g_sent && g_tried ? ", this version has tried" : "",
                      preview() ? "; this build sends nothing" : "");
}

/* ---- the report ------------------------------------------------------------------- */

static struct { int code[CAR_CODES], year; volatile int done; } g_car;

static void car_thread(void *arg)
{
  (void)arg;
  pl_car(g_car.code, &g_car.year);
  __atomic_store_n(&g_car.done, 1, __ATOMIC_RELEASE);
}

/* the unit's own functions can wait for ever, or end the program: a thread for the one, a mark for the other */
static int read_car(void)
{
  char path[300];
  u32 t;
  if (is_version("car-reading")) { pl_log("hardware report: reading the car's settings did not end well before, so it is left out"); return 0; }
  if (put_number("car-reading", ST_VERSION_CODE)) return 0;
  if (pl_thread(car_thread, 0)) return 0;
  for (t = pl_ticks(); !__atomic_load_n(&g_car.done, __ATOMIC_ACQUIRE); pl_sleep(20))
    if (pl_ticks() - t > CAR_WAIT_MS) { pl_log("hardware report: the car's settings do not answer"); return 0; }
  data_path(path, sizeof path, "car-reading");
  pl_delete(path);
  return 1;
}

static void number(st_buf *b, const char *key, int ok, u32 v)
{
  if (ok) sb_fmt(b, "\"%s\":%u", key, v);
  else sb_fmt(b, "\"%s\":\"unknown\"", key);
}

static void text(st_buf *b, const char *key, int ok, const char *v) { sb_fmt(b, "\"%s\":\"%s\"", key, ok ? v : "unknown"); }

static void write_report(st_buf *b, int car)
{
  static const char *const CODE[CAR_CODES] = { "model_code", "engine_code", "propulsion_code", "gearbox_code", "ihu_level_code", "amplifier_code",
                                               "steering_code", "driver_display_code", "head_up_display_code", "connectivity_code" };
  const char *v = ST_VERSION;
  char t[48];
  pl_hw h;
  u32 rev = 0, structure = 0, i, one, size;
  int board, room;
  pl_hardware(&h);
  pl_lock(); one = g_st.ihu; pl_unlock();
  one = one == IHU_30 || one == IHU_31 || one == IHU_32 ? one : 0;
  board = g_st.board[0] && pl_board(&rev, &structure) == 0;       /* only a unit that was asked before: see ihu_version.c */
  for (i = 0; v[i] && v[i] != '-' && i < sizeof t - 1; i++) t[i] = v[i];
  t[i] = 0;
  sb_fmt(b, "{\"format\":%u,\"homebrew\":{\"version\":\"%s\",\"channel\":\"%s\"},\"unit\":{", FORMAT, t, v[i] ? "beta" : "release");
  ihu_text(one, t, sizeof t);
  text(b, "ihu", one != 0, t); sb_str(b, ",");
  text(b, "ihu_from", one != 0, one == g_st.ihu_can ? "detected" : "chosen"); sb_str(b, ",");
  number(b, "board_revision", board, rev); sb_str(b, ",");
  st_fmt(t, sizeof t, "0x%08X", structure);
  text(b, "board_structure", board, t); sb_str(b, ",");
  st_fmt(t, sizeof t, "%u.%u.%u", h.os[0], h.os[1], h.os[2]);
  text(b, "windows_ce", h.os[0] != 0, t);
  sb_str(b, "},\"hardware\":{");
  st_fmt(t, sizeof t, "ARM level %u revision %u", h.cpu_level, h.cpu_revision);
  text(b, "cpu", h.cpu_level != 0, t); sb_str(b, ",");
  number(b, "cores", h.cores != 0, h.cores); sb_str(b, ",");
  st_fmt(t, sizeof t, "0x%08X", h.features);
  text(b, "cpu_features", h.features != 0, t); sb_str(b, ",");
  i = pl_exists("\\Windows\\DDI_SGX.dll") ? 1 : 0;
  if (pl_exists("\\Windows\\DDI_RGX.dll")) i |= 2;
  text(b, "gpu", i == 1 || i == 2, i == 1 ? "SGX" : "RGX"); sb_str(b, ",");
  number(b, "ram_mb", h.ram_mb != 0, h.ram_mb); sb_str(b, ",");
  number(b, "ram_free_mb", h.ram_mb != 0, h.ram_free_mb); sb_str(b, ",");
  size = 0;
  room = pl_space_mb(g_st.qt_root, &size);
  number(b, "storage_gb", room >= 0 && size != 0, (size + 512u) / 1024u); sb_str(b, ",");
  number(b, "storage_free_gb", room >= 0 && size != 0, ((u32)room + 512u) / 1024u);
  sb_str(b, "},\"car\":{");
  for (i = 0; i < CAR_CODES; i++) { number(b, CODE[i], car && g_car.code[i] >= 0, (u32)g_car.code[i]); sb_str(b, ","); }
  number(b, "year", car && g_car.year > 0, (u32)g_car.year);
  sb_str(b, "}}");
}

static int make_report(void)                          /* 1: it is there */
{
  st_buf b;
  int have;
  pl_lock(); have = g_report != 0; pl_unlock();
  if (have) return 1;
  sb_init(&b);
  write_report(&b, read_car());
  sb_add(&b, "", 1);
  if (b.failed) { sb_free(&b); return 0; }
  pl_log("hardware report: %u bytes", b.len - 1);
  for (have = 0; have < (int)b.len - 1; have += 400) { char part[401]; st_copy(part, sizeof part, b.p + have); pl_log("  %s", part); }
  pl_lock(); g_report = b.p; pl_unlock();             /* kept until the end */
  return 1;
}

static void look_thread(void *arg) { (void)arg; make_report(); g_reading = 0; }

const char *telemetry_look(void)
{
  if (!there()) return "This build sends no reports.";
  pl_lock();
  if (g_report || g_reading) { pl_unlock(); return 0; }
  g_reading = 1;
  pl_unlock();
  if (pl_thread(look_thread, 0)) { g_reading = 0; return "Out of memory."; }
  return 0;
}

/* ---- sending ---------------------------------------------------------------------- */

static int nothing(void *ctx, const u8 *p, u32 n) { (void)ctx; (void)p; (void)n; return 0; }       /* the answer is not used */
static st_sink g_sink;                                /* only one is sent at a time */

static int give_way(void)
{
  if (g_sink.posted) return 0;                        /* it may be there already: wait for the answer, which takes 12 seconds at most */
  if ((!g_agreed && !g_again) || job_waits() || net_wanted()) g_given_way = 1;
  return g_given_way;
}

/* is there something that this version should still send */
static int wish(void) { return there() && !preview() && !g_tried && !g_sending && (g_again || (g_agreed && (!g_sent || g_format != FORMAT))); }

static void send_thread(void *arg)
{
  char err[200], path[300];
  u32 t;
  int screen = permit_screen(), made;
  (void)arg;
  for (t = pl_ticks(); g_reading && pl_ticks() - t < 2 * CAR_WAIT_MS; ) pl_sleep(50);
  g_given_way = 0;
  memset(&g_sink, 0, sizeof g_sink);
  pl_lock(); g_reading = 1; pl_unlock();              /* or a look at it meanwhile would read the car a second time, and find it busy */
  made = make_report();
  g_reading = 0;
  if (made && !give_way() && !put_number("telemetry-tried", ST_VERSION_CODE)) {      /* before it is sent: it must not go out twice */
    g_sink.data = nothing; g_sink.max = 4096;
    g_sink.post = g_report; g_sink.post_len = st_len(g_report);
    err[0] = 0;
    net_begin();
    http_background(give_way);
    http_get(g_url, &g_sink, err, sizeof err);
    http_background(0);
    net_end();
    if (g_sink.status == 200) {
      put_number("telemetry-sent", ST_VERSION_CODE);
      put_number("telemetry-format", FORMAT);
      pl_lock(); g_sent = ST_VERSION_CODE; g_format = FORMAT; g_tried = 1; g_again = 0; pl_unlock();
      pl_log("hardware report: sent");
    } else if (!g_sink.posted && (g_given_way || (screen && !permit_screen()))) {   /* the user did something else, or closed the screen: that was no try */
      data_path(path, sizeof path, "telemetry-tried");
      pl_delete(path);
      pl_lock(); g_waiting = 1; pl_unlock();
      pl_log("hardware report: made way for something else");
    } else {
      pl_lock(); g_tried = 1; g_again = 0; pl_unlock();
      pl_log("hardware report: not sent, and this version does not try again: %s", err);
    }
  } else { pl_lock(); g_waiting = 1; pl_unlock(); }
  g_sending = 0;
}

/* with the lock held: 1 if the thread has to be started */
static int begin(void)
{
  if (!wish()) return 0;
  g_waiting = 0;
  g_sending = 1;
  return 1;
}

static void start(void) { if (pl_thread(send_thread, 0)) g_sending = 0; }

void telemetry_wanted(void) { g_wanted = 1; }         /* the refresh that starts now was asked for by the screen */

/* online: the refresh got through to a server. Only then is it tried */
void telemetry_after_refresh(int online)
{
  int go = 0;
  pl_lock();
  g_online = online ? pl_ticks() | 1u : 0;
  if (g_wanted && !background_runs()) {                /* a round's refresh is not the screen's, also if one of the screen's could not begin before it */
    g_wanted = 0;
    if (online) go = begin();
    else g_waiting = wish();
  }
  pl_unlock();
  if (go) start();
}

/* the user has just said yes: at once if there is a connection for certain, else after a refresh, which shows it */
static void now(void)
{
  int go = 0, look = 0;
  pl_lock();
  if (wish()) {
    if (g_online && pl_ticks() - g_online < FRESH_MS) go = begin();
    else { look = g_wanted = 1; g_waiting = 1; }
  }
  pl_unlock();
  if (go) start();
  if (look) store_start_refresh(0);                   /* not while something else goes on: then it waits for the next one */
}

/* the question is on the screen. That is kept before there is an answer: the screen can be closed without one, or this
 * service can end, and then it would come again every time. An answer that is there already stays */
const char *telemetry_asked(void)
{
  const char *why;
  int before;
  if (!there()) return "This build sends no reports.";
  pl_lock(); before = g_asked; pl_unlock();
  if (before) return 0;
  if ((why = keep_choice("telemetry", "0")) != 0) { pl_log("hardware report: that the user was asked could not be saved"); return why; }
  pl_lock(); g_asked = 1; pl_unlock();
  pl_log("hardware report: the user is asked");
  return 0;
}

const char *telemetry_set(int on)
{
  const char *why;
  if (!there()) return "This build sends no reports.";
  if ((why = keep_choice("telemetry", on ? "1" : "0")) != 0) return why;
  pl_lock();
  g_asked = 1; g_agreed = on;
  if (!on) g_again = g_waiting = 0;
  pl_unlock();
  pl_log("hardware report: %s", on ? "the user agreed" : "the user does not want it");
  if (on) now();
  return 0;
}

const char *telemetry_again(void)
{
  int may;
  if (!there() || preview()) return "This build sends no reports.";
  pl_lock();
  may = g_sent && !g_tried;
  if (may) g_again = 1;
  pl_unlock();
  if (!may) return g_sent == ST_VERSION_CODE ? "It was shared with this version already." : g_tried ? "This version has tried already. The next one can try again." : "It was not shared before.";
  pl_log("hardware report: the user shares it again");
  now();
  return 0;
}

/* with the lock held. state: "" nothing to do, "waiting" for a connection, "sending", "sent", by this version or an earlier one,
 * "failed": this version has tried. again: the user can share it again */
void telemetry_json(st_buf *b)
{
  const char *state = g_sending ? "sending" : g_sent == ST_VERSION_CODE ? "sent" : g_tried ? "failed" : g_waiting ? "waiting" : g_sent ? "sent" : "";
  if (!there()) { sb_str(b, ",\"telemetry\":null"); return; }
  sb_fmt(b, ",\"telemetry\":{\"preview\":%s,\"asked\":%s,\"on\":%s,\"state\":\"%s\",", preview() ? "true" : "false", g_asked ? "true" : "false", g_agreed ? "true" : "false", state);
  sb_fmt(b, "\"before\":%s,\"again\":%s,\"report\":", g_sent ? "true" : "false", g_sent && !g_tried && !g_sending && !g_again && !preview() ? "true" : "false");
  sb_json(b, g_report ? g_report : "");
  sb_str(b, "}");
}
