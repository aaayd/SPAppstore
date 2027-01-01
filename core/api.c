/* api.c - the service's local HTTP API, used by the QML view.
 *
 * Listens on 127.0.0.1 only. One request per connection, answered with JSON:
 *   GET  /api/icon?repo=N&id=0x...       an app's picture (PNG); without repo: that of an installed app
 *   GET  /api/icon?usb=K&look=L          the picture of file K in the list of the USB stick
 *   GET  /api/state[?have=TAG]           everything the view shows, and a "tag" for it. With the tag of what the view has already:
 *                                        only {"same":true} if nothing has changed
 *   GET  /api/language?id=pl             the words of a language (store/language.c)
 *   POST /api/language?id=pl             the language of the screen from now on; en: English, an empty id: that of the unit.
 *                                        One that is not on the unit is downloaded first: "languagePacks" in the state
 *   POST /api/language/get?id=pl         downloads it, and leaves the choice as it is
 *   POST /api/language/cancel            breaks off the download of a language: "done" of "total" bytes in "languagePacks" says how far it is
 *   POST /api/language/no                the unit's language is not offered for download again
 *   POST /api/languages/look             reads the list of the languages that can be downloaded; ?again=1: also if that was done a short while ago
 *   POST /api/refresh[?auto=1]           reads the repositories; auto: nobody asked, so what hardly changes is not read again
 *   POST /api/cache/clear                forgets all that can be read again, and deletes the logs in the shared folder
 *   GET  /api/discover/apps?full=user/repo  the apps of a repository that Discover found
 *   GET  /api/page?have=REV              the page of an app that was opened last (store/page.c); without its text if that is REV still
 *   GET  /api/page/picture?n=N&v=CRC     picture N in it
 *   POST /api/page/open?repo=N&id=0x...  reads the page of this app
 *   POST /api/repo/add?url=...           add a repository; &instead=N: in the place of this one
 *   POST /api/repo/remove?index=N        remove one
 *   POST /api/repo/switch?index=N&on=1|0 use a repository, or keep it in the list without reading it
 *   POST /api/repo/branch?index=N&name=B look at another branch of a GitHub repository
 *   POST /api/install?repo=N&id=0x...    install or update an app; &version=V: the older version with this number;
 *                                        &replace=1: also in the place of another app that has its ID, or over the same app
 *                                        that is on the unit without a record ("lost" in the state)
 *   POST /api/queue?apps=N:0x...,N:0x... install or update these (repository and app) one after the other: "queue" in the state.
 *                                        While that goes on it adds to them
 *   POST /api/queue/stop                 not those that still wait
 *   POST /api/queue/cancel?id=0x...      not this one: it leaves the list, or its download is broken off
 *   POST /api/cancel                     break off what is being downloaded; "cancel" of the job in the state says whether that is possible
 *   POST /api/discover                   look for repositories that others have published: "discover" in the state;
 *                                        ?again=1: also if that was done a short while ago
 *   POST /api/usb/look                   read the VBFs and folders on the USB stick again: "usb" in the state;
 *                                        ?look=L&open=K: go into folder K of list L; ?up=1: into the one above
 *   POST /api/usb/install?look=L&n=K     install file K of list L; &replace=1: as above
 *   POST /api/previous?id=0x...          go back to the version that was kept when a new one took its place
 *   POST /api/shown[?language=pl]        the screen has come up: end the trial and keep the language found for Automatic
 *   POST /api/uninstall?id=0x...         remove an app the Store installed
 *   POST /api/leave                      remove Homebrew itself, once no app that it installed is left
 *   POST /api/reset                      remove all apps that Homebrew installed, their logs, and then Homebrew itself
 *   POST /api/allow?on=1|0               permit outgoing web connections in the unit's firewall, or stop
 *   POST /api/proxy?on=1|0&host=H&port=P  set the HTTP CONNECT proxy
 *   POST /api/ihu?version=3.2            which IHU it is, where the hardware leaves two open
 *   POST /api/ihu-any?on=1|0             let apps for other IHU versions in, or not
 *   POST /api/ask?what=add|install|uninstall&on=1|0  ask before Discover adds a repository, or before an app is installed or removed, or not
 *   POST /api/auto-add?on=1|0            put the repositories that Discover finds into the list by itself, or not
 *   POST /api/details?on=1|0            tell more about each app in the state (its package's address and SHA-256, its folder), or not
 *   POST /api/mood?on=1|0               the screen takes the colour of the car's mood light, or not
 *   POST /api/view?as=list|names|pictures  how the screen lists the apps
 *   POST /api/notify?what=all|updating|ready|apps|repos&on=1|0  the unit's notifications (store/notify.c)
 *   POST /api/notify/duration?step=0..3  how long one stays; shows one
 *   POST /api/background?on=1|0          updates when the car starts (store/background.c); on: begins with the test
 *   POST /api/background/seen            the user has read why that was switched off
 *   POST /api/channel?name=B             Homebrew's own updates come from this beta; an empty name: from the releases
 *   POST /api/telemetry?on=1|0           the user agrees to the report about the hardware, or not (store/telemetry.c)
 *   POST /api/telemetry/asked            the question is on the screen: it never comes again, and counts as a no until it is answered
 *   POST /api/telemetry/again            sends it once more, where another version of Homebrew sent it before
 *   POST /api/telemetry/look             puts that report together: "telemetry" in the state shows it. Nothing is sent by this
 *   POST /api/logs/keep?days=N           delete the logs in the shared folder after so many days; 0: never
 *   POST /api/logs/save                  copy the logs to a USB stick; the answer's "said" says where
 *   POST /api/autostart?id=0x...         the app that is opened after the unit starts; 0: none
 *   POST /api/reboot                     restart the unit (not while a job runs)
 *   POST /api/selfupdate                 install the newer Store its update source offers; ?version=V: an older one
 *
 * Only the screen is answered. A page in a web browser on the unit could ask this address, too; but a browser says where its page
 * is from (Origin, Referer), or which name led it here (Host), and then it is refused: see foreign(). */
#include "util/util.h"
#include "util/zip.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"

static int hexv(char c)
{
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

/* value of one query parameter, percent-decoded; 0 if absent */
static int query(const char *q, const char *key, char *out, u32 cap)
{
  u32 klen = st_len(key);
  while (q && *q) {
    if (st_starts(q, key) && q[klen] == '=') {
      u32 n = 0;
      for (q += klen + 1; *q && *q != '&' && n + 1 < cap; q++) {
        if (*q == '%' && hexv(q[1]) >= 0 && hexv(q[2]) >= 0) {
          int ch = hexv(q[1]) * 16 + hexv(q[2]);
          if (!ch) return 0;
          out[n++] = (char)ch;
          q += 2;
        }
        else if (*q == '+') out[n++] = ' ';
        else out[n++] = *q;
      }
      out[n] = 0;
      return !*q || *q == '&';
    }
    while (*q && *q != '&') q++;
    if (*q) q++;
  }
  return 0;
}

static void reply(int s, int status, const char *type, st_buf *body)
{
  char head[200];
  int n = st_fmt(head, sizeof head,
                 "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %u\r\n"
                 "Cache-Control: no-store\r\nConnection: close\r\n\r\n",
                 status, status == 200 ? "OK" : "Error", type, body->len);
  if (pl_send(s, head, (u32)n) == 0 && body->len) pl_send(s, body->p, body->len);
}

static void result(st_buf *b, const char *error)
{
  if (!error) { sb_str(b, "{\"ok\":true}"); return; }
  sb_str(b, "{\"ok\":false,\"error\":");
  sb_json(b, error);
  sb_str(b, "}");
}

/* The screen asks for the state every other second, and mostly has it already. Then it is spared reading it all again */
static void state(st_buf *b, const char *q)
{
  char tag[24], have[24];
  in_use_often();
  store_state_json(b);
  if (b->failed || !b->len) return;
  st_fmt(tag, sizeof tag, "%08x-%x", st_crc32(0, (const u8 *)b->p, b->len), b->len);
  if (query(q, "have", have, sizeof have) && st_eq(have, tag)) { sb_free(b); sb_str(b, "{\"same\":true}"); return; }
  b->len--;                                           /* the closing bracket */
  sb_fmt(b, ",\"tag\":\"%s\"}", tag);
}

static void reboot_thread(void *arg)
{
  (void)arg;
  pl_sleep(1000);                                     /* time for the answer to reach the screen */
  notify_settle();
  if (pl_reboot()) notify_go_on();
}

/* 0, or why not */
static const char *start_reboot(void)
{
  int busy;
  pl_lock(); busy = g_st.job.running; pl_unlock();
  if (busy) return "Wait for the current job to finish.";
  background_restart();                               /* this one is wanted, it is no crash */
  pl_log("restart of the unit asked for");
  return pl_thread(reboot_thread, 0) ? "Could not start the restart." : 0;
}

/* ---- what can be asked ------------------------------------------------------------------------------ */

typedef struct {
  const char *q;                                      /* all that is behind the "?" */
  u32 a, b;                                           /* the numbers and the text that the table names */
  char text[1200];
  char said[200];                                     /* an answer put together, or an error */
  st_buf *out;
  int status;                                         /* these two for what is not a plain yes or no */
  const char *type;
} asked;

static int number(const char *q, const char *key, u32 *v)      /* 0, and *v is 0: not there, or none */
{
  char t[32];
  *v = 0;
  return query(q, key, t, sizeof t) && st_parse_u32(t, v);
}
static int yes(const char *q, const char *key) { u32 v; return number(q, key, &v) && v == 1; }
static u32 number_or(const char *q, const char *key, u32 other) { u32 v; return number(q, key, &v) ? v : other; }

static const char BUSY[] = "Another job is running.";

/* each: 0, or why not */
static const char *do_refresh(asked *r)
{
  char t[8];
  telemetry_wanted();
  if (store_start_refresh(!query(r->q, "auto", t, sizeof t))) return BUSY;
  auto_look(); notify_search();
  return 0;
}
static const char *do_page_open(asked *r) { return page_open(r->a, r->b); }
static const char *do_cache_clear(asked *r) { (void)r; return store_cache_clear(); }
static const char *do_discover(asked *r) { return discover_look(yes(r->q, "again")); }
static const char *do_repo_add(asked *r) { return store_repo_add(r->text, number_or(r->q, "instead", ST_REPO_SELF), r->said, sizeof r->said) ? r->said : 0; }
static const char *do_repo_remove(asked *r) { return store_repo_remove(r->a) ? "That repository cannot be removed right now." : 0; }
static const char *do_repo_switch(asked *r) { return store_repo_switch(r->a, r->b != 0); }
static const char *do_repo_branch(asked *r) { return store_repo_branch(r->a, r->text); }
static const char *do_install(asked *r) { return store_start_install(r->a, r->b, number_or(r->q, "version", 0), yes(r->q, "replace")) ? BUSY : 0; }
static const char *do_queue(asked *r) { return st_len(r->text) + 1 >= sizeof r->text ? "Those are too many at once." : queue_add(r->text, 0); }      /* and cut off */
static const char *do_queue_stop(asked *r) { (void)r; queue_stop(); return 0; }
static const char *do_queue_cancel(asked *r) { return queue_cancel(r->a); }
static const char *do_cancel(asked *r) { (void)r; return job_cancel() ? 0 : "It is downloaded, and being installed already."; }
static const char *do_usb_look(asked *r)
{
  char t[8];
  u32 look, k;
  if (query(r->q, "up", t, sizeof t)) return usb_look(USB_UP, 0, 0);
  if (!query(r->q, "open", t, sizeof t)) return usb_look(USB_AGAIN, 0, 0);
  if (!number(r->q, "open", &k) || !number(r->q, "look", &look)) return "Which folder?";
  return usb_look(USB_OPEN, look, k);
}
static const char *do_usb_install(asked *r) { return usb_install(r->a, r->b, yes(r->q, "replace")); }
static const char *do_previous(asked *r) { return previous_start(r->a); }
static const char *do_shown(asked *r)
{
  trial_shown();
  language_wake();
  if (query(r->q, "language", r->text, sizeof r->text)) language_shown(r->text);
  return 0;
}
static const char *do_uninstall(asked *r) { return in_use(r->a) ? IN_USE : store_start_uninstall(r->a) ? BUSY : 0; }
static const char *do_leave(asked *r) { (void)r; return leave_start(); }
static const char *do_reset(asked *r) { (void)r; return reset_start(); }
static const char *do_autostart(asked *r) { return autostart_set(r->a); }
static const char *do_allow(asked *r) { return allow_set(r->a != 0); }
static const char *do_proxy(asked *r)
{
  char port[16];
  if (r->a > 1) return "On or off?";
  return query(r->q, "port", port, sizeof port) ? store_proxy_set((int)r->a, r->text, port) : "Invalid HTTP proxy port.";
}
static const char *do_ihu(asked *r) { return store_set_ihu(r->text); }
static const char *do_ihu_any(asked *r) { return store_ihu_any(r->a != 0); }
static const char *do_ask(asked *r) { return ask_set(r->text, r->a != 0); }
static const char *do_notify(asked *r) { return notify_set(r->text, r->a != 0); }
static const char *do_duration(asked *r) { return notify_duration(r->a); }
static const char *do_auto_add(asked *r) { return auto_set(r->a != 0); }
static const char *do_telemetry(asked *r) { return telemetry_set(r->a != 0); }
static const char *do_telemetry_look(asked *r) { (void)r; return telemetry_look(); }
static const char *do_telemetry_asked(asked *r) { (void)r; return telemetry_asked(); }
static const char *do_telemetry_again(asked *r) { (void)r; return telemetry_again(); }
static const char *do_language(asked *r) { return language_set(r->text); }
static const char *do_language_get(asked *r) { return language_get(r->text, 0); }
static const char *do_language_cancel(asked *r) { (void)r; return language_cancel(); }
static const char *do_language_no(asked *r) { (void)r; return language_no(); }
static const char *do_languages_look(asked *r) { return language_look(yes(r->q, "again")); }
static const char *do_details(asked *r) { return store_details(r->a != 0); }
static const char *do_mood(asked *r) { return store_mood(r->a != 0); }
static const char *do_view(asked *r) { return store_view(r->text); }
static const char *do_background(asked *r) { return background_set(r->a != 0); }
static const char *do_background_seen(asked *r) { (void)r; background_seen(); return 0; }
static const char *do_logs_keep(asked *r) { return logs_keep(r->a); }
static const char *do_logs_save(asked *r)
{
  if (store_save_logs(r->said, sizeof r->said)) return r->said;
  sb_str(r->out, "{\"ok\":true,\"said\":"); sb_json(r->out, r->said); sb_str(r->out, "}");
  return 0;
}
static const char *do_reboot(asked *r) { (void)r; return start_reboot(); }
static const char *do_channel(asked *r) { return store_channel_set(r->text); }
static const char *do_selfupdate(asked *r) { return store_start_selfupdate(number_or(r->q, "version", 0)) ? BUSY : 0; }

/* POST. What has to be there: two numbers (asked.a and .b) and a text; "missing" is said without them, but of "on" always ON */
static const char ON[] = "On or off?", NO_APP[] = "No app given.", NO_REPO[] = "No repository given.";
static const struct { const char *path, *a, *b, *text, *missing; const char *(*run)(asked *); } POSTS[] = {
  { "/api/refresh", 0, 0, 0, 0, do_refresh },
  { "/api/cache/clear", 0, 0, 0, 0, do_cache_clear },
  { "/api/discover", 0, 0, 0, 0, do_discover },
  { "/api/page/open", "repo", "id", 0, "Which app?", do_page_open },
  { "/api/repo/add", 0, 0, "url", "No address given.", do_repo_add },
  { "/api/repo/remove", "index", 0, 0, NO_REPO, do_repo_remove },
  { "/api/repo/switch", "index", "on", 0, NO_REPO, do_repo_switch },
  { "/api/repo/branch", "index", 0, "name", "No branch given.", do_repo_branch },
  { "/api/install", "repo", "id", 0, NO_APP, do_install },
  { "/api/uninstall", "id", 0, 0, NO_APP, do_uninstall },
  { "/api/previous", "id", 0, 0, NO_APP, do_previous },
  { "/api/queue", 0, 0, "apps", NO_APP, do_queue },
  { "/api/queue/stop", 0, 0, 0, 0, do_queue_stop },
  { "/api/queue/cancel", "id", 0, 0, NO_APP, do_queue_cancel },
  { "/api/cancel", 0, 0, 0, 0, do_cancel },
  { "/api/usb/look", 0, 0, 0, 0, do_usb_look },
  { "/api/usb/install", "look", "n", 0, "No file given.", do_usb_install },
  { "/api/selfupdate", 0, 0, 0, 0, do_selfupdate },
  { "/api/channel", 0, 0, "name", "Which one?", do_channel },
  { "/api/leave", 0, 0, 0, 0, do_leave },
  { "/api/reset", 0, 0, 0, 0, do_reset },
  { "/api/reboot", 0, 0, 0, 0, do_reboot },
  { "/api/shown", 0, 0, 0, 0, do_shown },
  { "/api/autostart", "id", 0, 0, NO_APP, do_autostart },
  { "/api/background", "on", 0, 0, 0, do_background },
  { "/api/background/seen", 0, 0, 0, 0, do_background_seen },
  { "/api/allow", "on", 0, 0, 0, do_allow },
  { "/api/proxy", "on", 0, "host", "Invalid HTTP proxy host.", do_proxy },
  { "/api/ihu", 0, 0, "version", "No version given.", do_ihu },
  { "/api/ihu-any", "on", 0, 0, 0, do_ihu_any },
  { "/api/ask", "on", 0, "what", "Which question?", do_ask },
  { "/api/notify", "on", 0, "what", "Which one?", do_notify },
  { "/api/notify/duration", "step", 0, 0, "Which duration?", do_duration },
  { "/api/auto-add", "on", 0, 0, 0, do_auto_add },
  { "/api/details", "on", 0, 0, 0, do_details },
  { "/api/mood", "on", 0, 0, 0, do_mood },
  { "/api/view", 0, 0, "as", "List, names or pictures?", do_view },
  { "/api/language", 0, 0, "id", "Which language?", do_language },
  { "/api/language/get", 0, 0, "id", "Which language?", do_language_get },
  { "/api/language/cancel", 0, 0, 0, 0, do_language_cancel },
  { "/api/language/no", 0, 0, 0, 0, do_language_no },
  { "/api/languages/look", 0, 0, 0, 0, do_languages_look },
  { "/api/logs/keep", "days", 0, 0, "How many days?", do_logs_keep },
  { "/api/logs/save", 0, 0, 0, 0, do_logs_save },
  { "/api/telemetry", "on", 0, 0, 0, do_telemetry },
  { "/api/telemetry/look", 0, 0, 0, 0, do_telemetry_look },
  { "/api/telemetry/asked", 0, 0, 0, 0, do_telemetry_asked },
  { "/api/telemetry/again", 0, 0, 0, 0, do_telemetry_again },
};

static void none(asked *r, const char *why) { r->status = 404; result(r->out, why); }

static void get_state(asked *r) { state(r->out, r->q); }
static void get_discover_apps(asked *r)
{
  if (!query(r->q, "full", r->text, sizeof r->text)) r->text[0] = 0;
  discover_apps_json(r->out, r->text);
}
static void get_icon(asked *r)
{
  u32 n = 0, k;
  u8 *pic = number(r->q, "usb", &k) ? usb_icon(number_or(r->q, "look", 0), k, &n) : icon_bytes(number_or(r->q, "repo", ST_REPO_SELF), number_or(r->q, "id", 0), &n);
  if (pic && n) { sb_add(r->out, pic, n); r->type = "image/png"; }
  else none(r, "No picture.");
  pl_free(pic);
}
static void get_page(asked *r) { page_json(r->out, number_or(r->q, "have", 0)); }
static void get_page_picture(asked *r)
{
  u8 *all = 0;
  const u8 *pic = 0;
  u32 k, crc, n = 0;
  char hex[20] = "0x";
  if (number(r->q, "n", &k) && query(r->q, "v", hex + 2, sizeof hex - 2) && st_parse_u32(hex, &crc)) pic = page_picture(k, crc, &all, &n, &r->type);
  if (pic) sb_add(r->out, pic, n);
  else none(r, "No picture.");
  pl_free(all);
}
static void get_language(asked *r)
{
  u32 n = 0;
  void *words = query(r->q, "id", r->text, sizeof r->text) ? language_file(r->text, &n) : 0;
  if (words && n) sb_add(r->out, words, n);
  else none(r, "There is no such language.");
  pl_free(words);
}

static const struct { const char *path; void (*run)(asked *); } GETS[] = {
  { "/api/state", get_state },
  { "/api/icon", get_icon },
  { "/api/page", get_page },
  { "/api/page/picture", get_page_picture },
  { "/api/discover/apps", get_discover_apps },
  { "/api/language", get_language },
};
#define COUNT(t) (sizeof t / sizeof t[0])

static void answer_post(asked *r, const char *path)
{
  const char *why = 0;
  u32 i;
  for (i = 0; i < COUNT(POSTS) && !st_eq(path, POSTS[i].path); i++) {}
  if (i == COUNT(POSTS)) { none(r, "Unknown address."); return; }
  if (POSTS[i].a && !number(r->q, POSTS[i].a, &r->a)) why = st_eq(POSTS[i].a, "on") ? ON : POSTS[i].missing;
  else if (POSTS[i].b && !number(r->q, POSTS[i].b, &r->b)) why = st_eq(POSTS[i].b, "on") ? ON : POSTS[i].missing;
  else if (POSTS[i].text && !query(r->q, POSTS[i].text, r->text, sizeof r->text)) why = POSTS[i].missing;
  else why = POSTS[i].run(r);
  if (why || !r->out->len) result(r->out, why);       /* or it has written its own */
}

static void answer_get(asked *r, const char *path)
{
  u32 i;
  for (i = 0; i < COUNT(GETS) && !st_eq(path, GETS[i].path); i++) {}
  if (i < COUNT(GETS)) GETS[i].run(r);
  else none(r, "Unknown address.");
}

/* the headers, from the end of the first line on: was this sent by a page in a web browser? The screen's Qt names neither, and asks by number */
static int foreign(const char *h)
{
  while ((h = st_find(h, "\n")) != 0) {
    h++;
    if (st_istarts(h, "origin:") || st_istarts(h, "referer:")) return 1;
    if (st_istarts(h, "host:")) {
      for (h += 5; *h == ' '; h++) {}
      if (!st_starts(h, "127.0.0.1") && !st_istarts(h, "localhost")) return 1;
      h += 9;                                         /* and nothing more of a name behind it */
      if (*h && *h != ':' && *h != '\r' && *h != '\n' && *h != ' ') return 1;
    }
  }
  return 0;
}

static void handle(int s)
{
  static asked r;                                     /* one at a time */
  char req[2048];
  char *path, *q, *end;
  u32 n = 0;
  st_buf out;
  int post, bad;

  for (;;) {                                         /* read up to the end of the headers */
    int got = pl_recv(s, req + n, (u32)(sizeof req - 1 - n), 5000);
    if (got <= 0) return;
    n += (u32)got;
    req[n] = 0;
    if (st_find(req, "\r\n\r\n") || st_find(req, "\n\n")) break;
    if (n >= sizeof req - 1) return;
  }
  post = st_starts(req, "POST ");
  if (!post && !st_starts(req, "GET ")) return;
  bad = foreign(req);
  path = req + (post ? 5 : 4);
  for (end = path; *end && *end != ' ' && *end != '\r' && *end != '\n'; end++) {}
  *end = 0;
  for (q = path; *q && *q != '?'; q++) {}
  if (*q) *q++ = 0;

  sb_init(&out);
  memset(&r, 0, sizeof r);
  r.q = q; r.out = &out; r.status = 200; r.type = "application/json; charset=utf-8";
  if (bad) { pl_log("refused: %s was asked for by a web page", path); r.status = 403; result(&out, "Only the screen of Homebrew is answered."); }
  else if (post) answer_post(&r, path);
  else answer_get(&r, path);
  if (out.failed) { sb_free(&out); sb_init(&out); r.status = 500; sb_str(&out, "{\"ok\":false,\"error\":\"Out of memory.\"}"); }
  reply(s, r.status, r.type, &out);
  sb_free(&out);
}

int api_serve(u16 port)
{
  int ls = pl_listen_loopback(port);
  if (ls < 0) { pl_log("cannot listen on 127.0.0.1:%u", (u32)port); return -1; }
  pl_log("listening on 127.0.0.1:%u", (u32)port);
  while (!g_st.quit) {
    int s = pl_accept(ls, 1000);
    background_tick();
    autostart_tick();
    trial_tick();
    logs_tick();
    if (s == -2) { update_tick(); continue; }
    if (s < 0) { pl_sleep(200); continue; }
    handle(s);
    pl_closesock(s);
  }
  pl_closesock(ls);
  return 0;
}
