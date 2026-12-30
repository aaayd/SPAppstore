/* api.c - the service's local HTTP API, used by the QML view.
 *
 * Listens on 127.0.0.1 only. One request per connection, answered with JSON:
 *   GET  /api/icon?repo=N&id=0x...       an app's picture (PNG); without repo: that of an installed app
 *   GET  /api/icon?usb=K&look=L          the picture of file K in the list of the USB stick
 *   GET  /api/state[?have=TAG]           everything the view shows, and a "tag" for it. With the tag of what the view has already:
 *                                        only {"same":true} if nothing has changed
 *   GET  /api/language?id=pl             the words of a language (store/language.c)
 *   POST /api/language?id=pl             the language of the screen from now on; en: English, an empty id: that of the unit
 *   POST /api/refresh[?auto=1]           reads the repositories; auto: nobody asked, so what hardly changes is not read again
 *   POST /api/cache/clear                forgets all that can be read again, and deletes the logs in the shared folder
 *   GET  /api/discover/apps?full=user/repo  the apps of a repository that Discover found
 *   POST /api/refresh                    reload every repository index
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
 *   POST /api/shown                      the screen has come up: an updated Store is not on trial any more
 *   POST /api/uninstall?id=0x...         remove an app the Store installed
 *   POST /api/leave                      remove Homebrew itself, once no app that it installed is left
 *   POST /api/allow?on=1|0               permit outgoing web connections in the unit's firewall, or stop
 *   POST /api/proxy?on=1|0&host=H&port=P  set the HTTP CONNECT proxy
 *   POST /api/ihu?version=3.2            which IHU it is, where the hardware leaves two open
 *   POST /api/ihu-any?on=1|0             let apps for other IHU versions in, or not
 *   POST /api/ask?what=add|install|uninstall&on=1|0  ask before Discover adds a repository, or before an app is installed or removed, or not
 *   POST /api/auto-add?on=1|0            put the repositories that Discover finds into the list by itself, or not
 *   POST /api/details?on=1|0            tell more about each app in the state (its package's address and SHA-256, its folder), or not
 *   POST /api/view?as=list|names|pictures  how the screen lists the apps
 *   POST /api/telemetry?on=1|0           the user agrees to the report about the hardware, or not (store/telemetry.c)
 *   POST /api/telemetry/asked            the question is on the screen: it never comes again, and counts as a no until it is answered
 *   POST /api/telemetry/again            sends it once more, where another version of Homebrew sent it before
 *   POST /api/telemetry/look             puts that report together: "telemetry" in the state shows it. Nothing is sent by this
 *   POST /api/logs/keep?days=N           delete the logs in the shared folder after so many days; 0: never
 *   POST /api/logs/save                  copy the logs to a USB stick; the answer's "said" says where
 *   POST /api/autostart?id=0x...         the app that is opened after the unit starts; 0: none
 *   POST /api/reboot                     restart the unit (not while a job runs)
 *   POST /api/selfupdate                 install the newer Store its update source offers; ?version=V: an older one */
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

static void handle(int s)
{
  char req[2048], arg[400], err[200];
  char *path, *q, *end;
  u32 n = 0, v = 0, id = 0;
  st_buf out;
  int post, status = 200;
  const char *type = "application/json; charset=utf-8";

  for (;;) {                                         /* read up to the end of the headers */
    int r = pl_recv(s, req + n, (u32)(sizeof req - 1 - n), 5000);
    if (r <= 0) return;
    n += (u32)r;
    req[n] = 0;
    if (st_find(req, "\r\n\r\n") || st_find(req, "\n\n")) break;
    if (n >= sizeof req - 1) return;
  }
  post = st_starts(req, "POST ");
  if (!post && !st_starts(req, "GET ")) return;
  path = req + (post ? 5 : 4);
  for (end = path; *end && *end != ' ' && *end != '\r' && *end != '\n'; end++) {}
  *end = 0;
  for (q = path; *q && *q != '?'; q++) {}
  if (*q) *q++ = 0;

  sb_init(&out);
  err[0] = 0;
  if (st_eq(path, "/api/state")) state(&out, q);
  else if (st_eq(path, "/api/discover/apps")) {
    if (!query(q, "full", arg, sizeof arg)) arg[0] = 0;
    discover_apps_json(&out, arg);
  }
  else if (st_eq(path, "/api/icon")) {
    u8 *pic;
    if (!query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) id = 0;
    if (query(q, "usb", arg, sizeof arg) && st_parse_u32(arg, &v)) {
      if (!query(q, "look", arg, sizeof arg) || !st_parse_u32(arg, &id)) id = 0;
      pic = usb_icon(id, v, &n);
    } else {
      if (!query(q, "repo", arg, sizeof arg) || !st_parse_u32(arg, &v)) v = ST_REPO_SELF;
      pic = icon_bytes(v, id, &n);
    }
    if (pic && n) { sb_add(&out, pic, n); type = "image/png"; }
    else { status = 404; result(&out, "No picture."); }
    pl_free(pic);
  }
  else if (st_eq(path, "/api/page")) {
    if (!query(q, "have", arg, sizeof arg) || !st_parse_u32(arg, &v)) v = 0;
    page_json(&out, v);
  }
  else if (st_eq(path, "/api/page/picture")) {
    u8 *all = 0;
    const u8 *pic = 0;
    u32 crc;
    char hex[20] = "0x";
    if (query(q, "n", arg, sizeof arg) && st_parse_u32(arg, &v) && query(q, "v", hex + 2, sizeof hex - 2) && st_parse_u32(hex, &crc)) pic = page_picture(v, crc, &all, &n, &type);
    if (pic) sb_add(&out, pic, n);
    else { status = 404; result(&out, "No picture."); }
    pl_free(all);
  }
  else if (!post && st_eq(path, "/api/language")) {
    void *words = query(q, "id", arg, sizeof arg) ? language_file(arg, &n) : 0;
    if (words && n) sb_add(&out, words, n);
    else { status = 404; result(&out, "There is no such language."); }
    pl_free(words);
  }
  else if (!post) { status = 404; result(&out, "Unknown address."); }
  else if (st_eq(path, "/api/refresh")) {
    int bad;
    telemetry_wanted();
    bad = store_start_refresh(!query(q, "auto", arg, sizeof arg));
    if (!bad) { auto_look(); notify_search(); }
    result(&out, bad ? "Another job is running." : 0);
  }
  else if (st_eq(path, "/api/page/open")) {
    if (!query(q, "repo", arg, sizeof arg) || !st_parse_u32(arg, &v) || !query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "Which app?");
    else result(&out, page_open(v, id));
  }
  else if (st_eq(path, "/api/cache/clear")) result(&out, store_cache_clear());
  else if (st_eq(path, "/api/discover")) result(&out, discover_look(query(q, "again", arg, sizeof arg) && st_eq(arg, "1")));
  else if (st_eq(path, "/api/repo/add")) {
    if (!query(q, "url", arg, sizeof arg)) result(&out, "No address given.");
    else result(&out, store_repo_add(arg, query(q, "instead", err, sizeof err) && st_parse_u32(err, &v) ? v : ST_REPO_SELF, err, sizeof err) ? err : 0);
  } else if (st_eq(path, "/api/repo/remove")) {
    if (!query(q, "index", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "No repository given.");
    else result(&out, store_repo_remove(v) ? "That repository cannot be removed right now." : 0);
  } else if (st_eq(path, "/api/repo/switch")) {
    u32 on = 0;
    if (!query(q, "index", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "No repository given.");
    else if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &on)) result(&out, "On or off?");
    else result(&out, store_repo_switch(v, on != 0));
  } else if (st_eq(path, "/api/repo/branch")) {
    if (!query(q, "index", arg, sizeof arg) || !st_parse_u32(arg, &v) || !query(q, "name", arg, sizeof arg)) result(&out, "No branch given.");
    else result(&out, store_repo_branch(v, arg));
  } else if (st_eq(path, "/api/install")) {
    if (!query(q, "repo", arg, sizeof arg) || !st_parse_u32(arg, &v) ||
        !query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "No app given.");
    else {
      if (!query(q, "version", arg, sizeof arg) || !st_parse_u32(arg, &n)) n = 0;
      result(&out, store_start_install(v, id, n, query(q, "replace", arg, sizeof arg) && st_eq(arg, "1")) ? "Another job is running." : 0);
    }
  } else if (st_eq(path, "/api/queue")) {
    char list[1200];
    if (!query(q, "apps", list, sizeof list)) result(&out, "No app given.");
    else if (st_len(list) + 1 >= sizeof list) result(&out, "Those are too many at once.");      /* and cut off */
    else result(&out, queue_add(list, 0));
  } else if (st_eq(path, "/api/queue/stop")) { queue_stop(); result(&out, 0); }
  else if (st_eq(path, "/api/queue/cancel")) {
    if (!query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "No app given.");
    else result(&out, queue_cancel(id));
  }
  else if (st_eq(path, "/api/cancel")) result(&out, job_cancel() ? 0 : "It is downloaded, and being installed already.");
  else if (st_eq(path, "/api/usb/look")) {
    if (query(q, "up", arg, sizeof arg)) result(&out, usb_look(USB_UP, 0, 0));
    else if (!query(q, "open", arg, sizeof arg)) result(&out, usb_look(USB_AGAIN, 0, 0));
    else if (!st_parse_u32(arg, &n) || !query(q, "look", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "Which folder?");
    else result(&out, usb_look(USB_OPEN, v, n));
  }
  else if (st_eq(path, "/api/usb/install")) {
    if (!query(q, "look", arg, sizeof arg) || !st_parse_u32(arg, &v) || !query(q, "n", arg, sizeof arg) || !st_parse_u32(arg, &n)) result(&out, "No file given.");
    else result(&out, usb_install(v, n, query(q, "replace", arg, sizeof arg) && st_eq(arg, "1")));
  } else if (st_eq(path, "/api/previous")) {
    if (!query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "No app given.");
    else result(&out, previous_start(id));
  } else if (st_eq(path, "/api/shown")) { trial_shown(); result(&out, 0); }
  else if (st_eq(path, "/api/uninstall")) {
    if (!query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "No app given.");
    else result(&out, in_use(id) ? IN_USE : store_start_uninstall(id) ? "Another job is running." : 0);
  } else if (st_eq(path, "/api/leave")) result(&out, leave_start());
  else if (st_eq(path, "/api/autostart")) {
    if (!query(q, "id", arg, sizeof arg) || !st_parse_u32(arg, &id)) result(&out, "No app given.");
    else result(&out, autostart_set(id));
  } else if (st_eq(path, "/api/allow")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, allow_set(v != 0));
  } else if (st_eq(path, "/api/proxy")) {
    char port[16];
    if (!query(q, "on", arg, sizeof arg) || (!st_eq(arg, "0") && !st_eq(arg, "1"))) result(&out, "On or off?");
    else {
      v = arg[0] == '1';
      if (!query(q, "host", arg, sizeof arg)) result(&out, "Invalid HTTP proxy host.");
      else if (!query(q, "port", port, sizeof port)) result(&out, "Invalid HTTP proxy port.");
      else result(&out, store_proxy_set((int)v, arg, port));
    }
  } else if (st_eq(path, "/api/ihu")) {
    if (!query(q, "version", arg, sizeof arg)) result(&out, "No version given.");
    else result(&out, store_set_ihu(arg));
  } else if (st_eq(path, "/api/ihu-any")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, store_ihu_any(v != 0));
  } else if (st_eq(path, "/api/ask")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else if (!query(q, "what", arg, sizeof arg)) result(&out, "Which question?");
    else result(&out, ask_set(arg, v != 0));
  } else if (st_eq(path, "/api/notify")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else if (!query(q, "what", arg, sizeof arg)) result(&out, "Which one?");
    else result(&out, notify_set(arg, v != 0));
  } else if (st_eq(path, "/api/notify/duration")) {
    if (!query(q, "step", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "Which duration?");
    else result(&out, notify_duration(v));
  } else if (st_eq(path, "/api/auto-add")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, auto_set(v != 0));
  } else if (st_eq(path, "/api/telemetry")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, telemetry_set(v != 0));
  } else if (st_eq(path, "/api/telemetry/look")) result(&out, telemetry_look());
  else if (st_eq(path, "/api/telemetry/asked")) result(&out, telemetry_asked());
  else if (st_eq(path, "/api/telemetry/again")) result(&out, telemetry_again());
  else if (st_eq(path, "/api/language")) {
    if (!query(q, "id", arg, sizeof arg)) result(&out, "Which language?");
    else result(&out, language_set(arg));
  } else if (st_eq(path, "/api/details")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, store_details(v != 0));
  } else if (st_eq(path, "/api/view")) {
    if (!query(q, "as", arg, sizeof arg)) result(&out, "List, names or pictures?");
    else result(&out, store_view(arg));
  } else if (st_eq(path, "/api/background")) {
    if (!query(q, "on", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "On or off?");
    else result(&out, background_set(v != 0));
  } else if (st_eq(path, "/api/background/seen")) { background_seen(); result(&out, 0); }
  else if (st_eq(path, "/api/logs/keep")) {
    if (!query(q, "days", arg, sizeof arg) || !st_parse_u32(arg, &v)) result(&out, "How many days?");
    else result(&out, logs_keep(v));
  } else if (st_eq(path, "/api/logs/save")) {
    if (store_save_logs(err, sizeof err)) result(&out, err);
    else { sb_str(&out, "{\"ok\":true,\"said\":"); sb_json(&out, err); sb_str(&out, "}"); }
  } else if (st_eq(path, "/api/reboot")) result(&out, start_reboot());
  else if (st_eq(path, "/api/channel")) {
    if (!query(q, "name", arg, sizeof arg)) result(&out, "Which one?");
    else result(&out, store_channel_set(arg));
  }
  else if (st_eq(path, "/api/selfupdate")) {
    if (!query(q, "version", arg, sizeof arg) || !st_parse_u32(arg, &v)) v = 0;
    result(&out, store_start_selfupdate(v) ? "Another job is running." : 0);
  }
  else { status = 404; result(&out, "Unknown address."); }
  if (out.failed) { sb_free(&out); sb_init(&out); status = 500; sb_str(&out, "{\"ok\":false,\"error\":\"Out of memory.\"}"); }
  reply(s, status, type, &out);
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
