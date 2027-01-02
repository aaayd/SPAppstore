/* http.c - a small HTTPS client on BearSSL.
 *
 * GET only, HTTP/1.1, follows redirects, understands
 * Content-Length and chunked bodies, and hands the body to a sink as it
 * arrives so a package never has to fit in memory. Server certificates are
 * checked against the roots in cacert.pem (shipped next to the service) and
 * against the host name. Plain http:// is refused on the unit.
 *
 * The last connection is kept for a moment, since most requests go to the same server as the one before: opening
 * one takes several round trips and most of the work of the unit's processor. It counts on what net_begin is for,
 * that one thread at a time uses the network; net_end closes it. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "net/roots.h"

static int g_allow_plain;

static u16 g_test_web;

void http_allow_plain(int on) { g_allow_plain = on; }
void http_test_web(u16 port) { g_test_web = port; }

/* ---- connection ---------------------------------------------------------------- */

static int (*g_stopped)(void);
static struct { char host[128], err[160]; u16 port; } g_dead[18];      /* servers that did not answer */
static u32 g_ndead;

void http_background(int (*stopped)(void)) { g_stopped = stopped; g_ndead = 0; pl_net_stop(stopped); }
static int (*g_cancelled)(void);
void http_cancel(int (*cancelled)(void)) { g_cancelled = cancelled; pl_net_stop(cancelled ? cancelled : g_stopped); }
int http_stopped(void) { return (g_stopped && g_stopped()) || (g_cancelled && g_cancelled()); }

#define IO_TIMEOUT (g_stopped ? 12000u : 30000u)
#define CONNECT_TIMEOUT (g_stopped ? 5000u : 20000u)
#define URL_CAP 2048u                                 /* where GitHub sends a release download is about 930 characters long */
#define LINE_CAP (URL_CAP + 64u)

typedef struct {
  int sock, tls, tunnel;
  br_ssl_client_context *sc;
  br_x509_minimal_context *xc;
  br_sslio_context io;
  u8 *iobuf;
} conn;

/* pl_recv, which can be stopped */
static int recv_some(int sock, void *buf, u32 n)
{
  u32 t0 = pl_ticks();
  int r;
  do r = http_stopped() ? -1 : pl_recv(sock, buf, n, 250);
  while (r == -2 && pl_ticks() - t0 < IO_TIMEOUT);
  return r;
}

static int low_read(void *ctx, unsigned char *buf, size_t len)
{
  int r = recv_some(*(int *)ctx, buf, (u32)len);
  return r > 0 ? r : -1;
}

static int low_write(void *ctx, const unsigned char *buf, size_t len)
{
  return pl_send(*(int *)ctx, buf, (u32)len) ? -1 : (int)len;
}

static void conn_close(conn *c)
{
  if (c->sock >= 0) pl_closesock(c->sock);
  pl_free(c->sc); pl_free(c->xc); pl_free(c->iobuf);
  memset(c, 0, sizeof *c);
  c->sock = -1;
}

static const char *tls_error(int e)
{
  switch (e) {
  case BR_ERR_X509_EXPIRED: return "The server certificate is expired or not yet valid (check the unit's clock)";
  case BR_ERR_X509_NOT_TRUSTED: return "The server certificate is not from a trusted authority";
  case BR_ERR_X509_BAD_SERVER_NAME: return "The server certificate is for a different host";
  case BR_ERR_IO: return "The connection was lost";
  default: return "The secure connection failed";
  }
}

/* Which of the texts that begin here say that it was the network, and nothing that another try could not get past. They are passed on
 * and shown as they are, so whoever has to know asks here instead of looking for words */
int http_unreachable(const char *err) { return st_starts(err, "Cannot reach"); }
int http_lost(const char *err) { return http_unreachable(err) || st_find(err, "connection") != 0; }
int http_later(u32 status) { return status == 408 || status == 429 || status >= 500; }
int http_passes(const char *err)
{
  static const char ANSWERED[] = "The server answered ";
  const char *p = err + sizeof ANSWERED - 1;
  u32 status = 0;
  if (http_lost(err) || st_starts(err, "The download stopped before")) return 1;
  if (!st_starts(err, ANSWERED)) return 0;
  for (; *p >= '0' && *p <= '9' && status < 1000; p++) status = status * 10 + (u32)(*p - '0');
  return http_later(status);
}

static int is_local(const char *host);

#define KEEP_MS 15000u                                /* servers close one that is not used after a while */
static struct { conn c; char host[128]; u16 port; int open, tls; u32 at, route; } g_keep;
static st_proxy g_proxy;
static u32 g_route, g_last_route;
static int g_request;

static void close_kept(void)
{
  if (g_keep.open) conn_close(&g_keep.c);
  g_keep.open = 0;
}

void http_close(void)
{
  pl_lock();
  close_kept();
  pl_unlock();
}

void http_proxy_get(st_proxy *proxy)
{
  pl_lock();
  *proxy = g_proxy;
  pl_unlock();
}

void http_proxy_set(const st_proxy *proxy)
{
  pl_lock();
  if (g_proxy.on != proxy->on || g_proxy.port != proxy->port || !st_eq(g_proxy.host, proxy->host)) {
    g_proxy = *proxy;
    g_route++;
    if (!g_request) close_kept();
  }
  pl_unlock();
}

/* Read only through the blank line so the TLS layer owns every byte after it. */
static int proxy_connect(int sock, const char *host, u16 port, char *err, u32 errcap)
{
  char request[320], status[13];
  u32 started = pl_ticks(), total = 0, n = 0, tail = 0, code;
  int len = st_fmt(request, sizeof request, "CONNECT %s:%u HTTP/1.1\r\nHost: %s:%u\r\n\r\n",
                   host, (u32)port, host, (u32)port);
  if (pl_send(sock, request, (u32)len)) {
    st_copy(err, errcap, "Could not send CONNECT to the HTTP proxy.");
    return -1;
  }
  while (!http_stopped() && total < 8192u && pl_ticks() - started < IO_TIMEOUT) {
    u8 ch;
    int got = pl_recv(sock, &ch, 1, 250);
    if (got == -2) continue;
    if (got <= 0) break;
    total++;
    if (n < sizeof status) status[n] = (char)ch;
    n++;
    tail = (tail << 8) | ch;
    if (tail != 0x0D0A0D0Au) continue;
    if (n < sizeof status || memcmp(status, "HTTP/1.", 7) || (status[7] != '0' && status[7] != '1') ||
        status[8] != ' ' || status[9] < '1' || status[9] > '5' || status[10] < '0' || status[10] > '9' ||
        status[11] < '0' || status[11] > '9' || (status[12] != ' ' && status[12] != '\r')) break;
    code = (u32)(status[9] - '0') * 100u + (u32)(status[10] - '0') * 10u + (u32)(status[11] - '0');
    if (code < 200) { n = tail = 0; continue; }
    if (code < 300) return 0;
    st_fmt(err, errcap, "The HTTP proxy refused CONNECT (HTTP %u).", code);
    return -1;
  }
  st_copy(err, errcap, "The HTTP proxy did not send a complete, valid CONNECT reply.");
  return -1;
}

static int conn_open(conn *c, const char *host, u16 port, int tls, const st_proxy *proxy, char *err, u32 errcap)
{
  u8 seed[32];
  u32 days, secs;
  char why[120] = "", permit[160] = "";
  int refused;
  memset(c, 0, sizeof *c);
  c->tls = tls;
  c->tunnel = tls && proxy->on;
  if (c->tunnel && (!proxy->host[0] || !proxy->port)) {
    st_copy(err, errcap, "Invalid HTTP proxy host or port. Check Settings.");
    return -1;
  }
  refused = permit_acquire(c->tunnel ? proxy->host : host, c->tunnel ? proxy->port : 0, permit, sizeof permit);
  if (c->tunnel) c->sock = pl_connect(proxy->host, proxy->port, CONNECT_TIMEOUT, why, sizeof why);
  else if (g_test_web && !is_local(host)) c->sock = pl_connect("127.0.0.1", g_test_web, CONNECT_TIMEOUT, why, sizeof why);
  else c->sock = pl_connect(host, port, CONNECT_TIMEOUT, why, sizeof why);
  if (c->sock < 0) {
    if (c->tunnel) {
      pl_log("HTTP proxy %s:%u: %s%s%s", proxy->host, (u32)proxy->port, why, refused ? "; network permit: " : "", permit);
      st_fmt(err, errcap, "Cannot reach the HTTP proxy (%s).", why);
    } else if (refused) st_fmt(err, errcap, "Cannot reach %s (%s; network permit: %s).", host, why, permit);
    else st_fmt(err, errcap, "Cannot reach %s (%s).", host, why);
    return -1;
  }
  if (!tls) return 0;
  if (c->tunnel && proxy_connect(c->sock, host, port, err, errcap)) { conn_close(c); return -1; }
  if (!g_ntas) { st_copy(err, errcap, "No trusted certificate roots are loaded (cacert.pem is missing)."); conn_close(c); return -1; }
  c->sc = pl_alloc(sizeof *c->sc);
  c->xc = pl_alloc(sizeof *c->xc);
  c->iobuf = pl_alloc(BR_SSL_BUFSIZE_BIDI);
  if (!c->sc || !c->xc || !c->iobuf) { st_copy(err, errcap, "Out of memory."); conn_close(c); return -1; }
  br_ssl_client_init_full(c->sc, c->xc, g_tas, g_ntas);
  pl_now(&days, &secs);
  br_x509_minimal_set_time(c->xc, days, secs);
  br_ssl_engine_set_buffer(&c->sc->eng, c->iobuf, BR_SSL_BUFSIZE_BIDI, 1);
  pl_random(seed, sizeof seed);
  br_ssl_engine_inject_entropy(&c->sc->eng, seed, sizeof seed);
  if (!br_ssl_client_reset(c->sc, host, 0)) { st_copy(err, errcap, "TLS could not start."); conn_close(c); return -1; }
  br_sslio_init(&c->io, &c->sc->eng, low_read, &c->sock, low_write, &c->sock);
  return 0;
}

static int conn_fail(conn *c, char *err, u32 errcap)
{
  if (c->tls) {
    int e = br_ssl_engine_last_error(&c->sc->eng);
    st_fmt(err, errcap, "%s%s (TLS %d).", c->tunnel ? "TLS through the HTTP proxy failed: " : "", tls_error(e), e);
  } else st_copy(err, errcap, "The connection was lost.");
  return -1;
}

static int conn_write(conn *c, const char *p, u32 n)
{
  if (!c->tls) return pl_send(c->sock, p, n);
  if (br_sslio_write_all(&c->io, p, n) < 0) return -1;
  return br_sslio_flush(&c->io) < 0 ? -1 : 0;
}

/* bytes, 0 at a clean end, -1 on error */
static int conn_read(conn *c, u8 *buf, u32 n)
{
  int r;
  if (!c->tls) { r = recv_some(c->sock, buf, n); return r < 0 ? -1 : r; }
  r = br_sslio_read(&c->io, buf, n);
  if (r > 0) return r;
  /* closed: clean (close_notify) or the transport just went away after the data */
  r = br_ssl_engine_last_error(&c->sc->eng);
  return (r == 0 || r == BR_ERR_IO) ? 0 : -1;
}

/* ---- URLs ---------------------------------------------------------------------- */

typedef struct { int tls; char host[128]; u16 port; char path[URL_CAP]; } url_t;

static int url_parse(const char *u, url_t *o)
{
  u32 i = 0, port = 0;
  const char *p;
  if (st_istarts(u, "https://")) { o->tls = 1; p = u + 8; o->port = 443; }
  else if (st_istarts(u, "http://")) { o->tls = 0; p = u + 7; o->port = 80; }
  else return 0;
  while (*p && *p != '/' && *p != ':' && *p != '?' && *p != '#') {
    char c = st_lower(*p);                             /* the unit's network framework gets the name: nothing but a real one */
    if (i + 1 >= sizeof o->host || !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_')) return 0;
    o->host[i++] = *p++;
  }
  o->host[i] = 0;
  if (!i) return 0;
  if (*p == ':') {
    for (p++; *p >= '0' && *p <= '9'; p++) { port = port * 10 + (u32)(*p - '0'); if (port > 65535) return 0; }
    if (!port) return 0;
    o->port = (u16)port;
  }
  for (i = 0; *p && *p != '#'; p++) {
    if (i + 2 >= sizeof o->path || (u8)*p <= ' ') return 0;
    if (i == 0 && *p != '/') o->path[i++] = '/';
    o->path[i++] = *p;
  }
  if (!i) o->path[i++] = '/';
  o->path[i] = 0;
  return 1;
}

static int is_local(const char *host) { return st_eq(host, "127.0.0.1") || st_ieq(host, "localhost"); }

int http_url_ok(const char *url)
{
  url_t u;
  if (!url_parse(url, &u)) return 0;
  return u.tls || (g_allow_plain && is_local(u.host));
}

/* resolves a link found at "base": absolute, host-relative ("/x") or relative */
void http_resolve(const char *base, const char *ref, char *out, u32 cap)
{
  u32 n, slash = 0, i, scheme_end = 0;
  if (st_istarts(ref, "https://") || st_istarts(ref, "http://")) { st_copy(out, cap, ref); return; }
  for (i = 0; base[i]; i++) if (base[i] == ':' && base[i + 1] == '/' && base[i + 2] == '/') { scheme_end = i + 3; break; }
  if (scheme_end && ref[0] == '/' && ref[1] == '/') {
    st_copy(out, cap < scheme_end - 1 ? cap : scheme_end - 1, base);
    st_cat(out, cap, ref);
    return;
  }
  n = scheme_end;
  while (base[n] && base[n] != '/' && base[n] != '?' && base[n] != '#') n++;      /* end of host */
  if (ref[0] == '/') {
    st_copy(out, cap < n + 1 ? cap : n + 1, base);
    st_cat(out, cap, ref);
    return;
  }
  slash = n;
  for (i = n; base[i] && base[i] != '?' && base[i] != '#'; i++) if (base[i] == '/') slash = i;
  st_copy(out, cap < slash + 1 ? cap : slash + 1, base);
  st_cat(out, cap, "/");
  st_cat(out, cap, ref);
}

/* ---- response ------------------------------------------------------------------ */

typedef struct { conn *c; u8 *buf; u32 pos, len; int eof, err; } rd_t;

static int rd_fill(rd_t *r)
{
  int n;
  if (r->eof || r->err) return 0;
  n = conn_read(r->c, r->buf, 8192);
  if (n < 0) { r->err = 1; return 0; }
  if (n == 0) { r->eof = 1; return 0; }
  r->pos = 0; r->len = (u32)n;
  return 1;
}

static int rd_byte(rd_t *r)
{
  if (r->pos >= r->len && !rd_fill(r)) return -1;
  return r->buf[r->pos++];
}

/* reads one header line (without CR LF): its length, or -1 on error. Of a line that does not fit, the
 * start is kept and the length says so (cap or more): github.com sends headers of 4 kB that nobody here reads */
static int rd_line(rd_t *r, char *out, u32 cap)
{
  u32 n = 0;
  for (;;) {
    int ch = rd_byte(r);
    if (ch < 0) return -1;
    if (ch == '\n') break;
    if (ch == '\r') continue;
    if (n >= 65536u) return -1;
    if (n + 1 < cap) out[n] = (char)ch;
    n++;
  }
  out[n < cap ? n : cap - 1] = 0;
  return (int)n;
}

static int deliver(rd_t *r, st_sink *sink, u32 want, int until_close, char *err, u32 errcap)
{
  while (until_close || want) {
    u32 n;
    if (r->pos >= r->len && !rd_fill(r)) {
      if (r->err || !until_close) { st_copy(err, errcap, "The download stopped before it was complete."); return -1; }
      return 0;
    }
    n = r->len - r->pos;
    if (!until_close && n > want) n = want;
    if (sink->got + n > sink->max) { st_copy(err, errcap, "The file is larger than allowed."); return -1; }
    if (sink->data(sink->ctx, r->buf + r->pos, n)) { st_copy(err, errcap, "The download was stopped."); return -1; }
    sink->got += n;
    r->pos += n;
    if (!until_close) want -= n;
  }
  return 0;
}

/* passes over the short text that comes with an answer that is not used. 1: all of it */
static int drain(rd_t *r, u32 n)
{
  if (n > 16384u) return 0;
  while (n--) if (rd_byte(r) < 0) return 0;
  return 1;
}

/* on g_keep.c, which is open if "kept". *again: the kept one was closed by the server meanwhile, nothing came */
static int exchange(const url_t *u, const st_proxy *proxy, st_sink *sink, char *location, u32 loccap, int kept, int *again, char *err, u32 errcap)
{
  conn *c = &g_keep.c;
  rd_t r;
  st_buf req;
  char *line;
  u32 status = 0, length = 0;
  int have_length = 0, chunked = 0, keep, rc = -1, n;

  location[0] = 0;
  *again = 0;
  if (!kept && conn_open(c, u->host, u->port, u->tls, proxy, err, errcap)) return -1;
  g_keep.open = 0;                                    /* until all of the answer was read */
  memset(&r, 0, sizeof r);
  r.c = c;
  r.buf = pl_alloc(8192);
  line = pl_alloc(LINE_CAP);
  sb_init(&req);
  sb_str(&req, sink->post ? "POST " : "GET "); sb_str(&req, u->path);        /* sb_fmt is for short texts */
  sb_fmt(&req, " HTTP/1.1\r\nHost: %s", u->host);
  if (u->port != (u->tls ? 443 : 80)) sb_fmt(&req, ":%u", (u32)u->port);
  sb_str(&req, "\r\nUser-Agent: SPAppstore/" ST_VERSION "\r\nAccept: */*\r\nAccept-Encoding: identity\r\nConnection: keep-alive\r\n");
  if (sink->etag && sink->etag[0]) { sb_str(&req, "If-None-Match: "); sb_str(&req, sink->etag); sb_str(&req, "\r\n"); }
  if (sink->count) sb_fmt(&req, "Range: bytes=%u-%u\r\n", sink->from, sink->from + sink->count - 1);
  if (sink->post) sb_fmt(&req, "Content-Type: application/json\r\nContent-Length: %u\r\n", sink->post_len);
  sb_str(&req, "\r\n");
  if (sink->post) sb_add(&req, sink->post, sink->post_len);
  if (!r.buf || !line || req.failed) { st_copy(err, errcap, "Out of memory."); goto out; }
  if (sink->post) sink->posted = 1;
  if (conn_write(c, req.p, req.len)) { *again = kept; conn_fail(c, err, errcap); goto out; }

  n = rd_line(&r, line, LINE_CAP);
  if (n < 12 || !st_starts(line, "HTTP/1.")) {
    if (r.err || r.eof) { *again = kept && !r.len; conn_fail(c, err, errcap); }
    else st_copy(err, errcap, "The server did not answer with HTTP.");
    goto out;
  }
  status = (u32)(line[9] - '0') * 100u + (u32)(line[10] - '0') * 10u + (u32)(line[11] - '0');
  sink->status = status;
  keep = line[7] == '1';
  for (;;) {
    char *v;
    n = rd_line(&r, line, LINE_CAP);
    if (n < 0) { st_copy(err, errcap, "The server's reply headers could not be read."); goto out; }
    if (n == 0) break;
    v = line;
    while (*v && *v != ':') v++;
    if (!*v) continue;
    *v++ = 0;
    while (*v == ' ' || *v == '\t') v++;
    if (st_ieq(line, "Content-Length")) have_length = st_parse_u32(v, &length);
    else if (st_ieq(line, "Connection")) { if (st_ieq(v, "close")) keep = 0; }
    else if (st_ieq(line, "ETag")) { if (st_len(v) < sizeof sink->tag) st_copy(sink->tag, sizeof sink->tag, v); }
    else if (st_ieq(line, "Retry-After")) { if (!st_parse_u32(v, &sink->retry_after)) sink->retry_after = 0; }
    else if (st_ieq(line, "Transfer-Encoding")) chunked = st_find(v, "chunked") != 0;
    else if (st_ieq(line, "Location")) {
      if (n >= (int)LINE_CAP || st_len(v) >= loccap) { st_copy(err, errcap, "The server redirected to an address that is too long."); goto out; }
      st_copy(location, loccap, v);
    }
  }
  if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308) {
    if (location[0]) rc = 1;
    else st_copy(err, errcap, "The server redirected without saying where to.");
    g_keep.open = keep && have_length && !chunked && drain(&r, length);
    goto out;
  }
  if (status == 304 && sink->etag && sink->etag[0]) { g_keep.open = keep; rc = 0; goto out; }
  if (sink->count && status == 200) {                 /* it sends everything: what comes before is passed over */
    if (sink->from > sink->skip_max) { st_copy(err, errcap, "The server cannot send parts of a file."); goto out; }
    *sink->skip = sink->from;
  } else if (sink->count && status == 206) *sink->skip = 0;
  else if (status != 200) {
    st_fmt(err, errcap, "The server answered %u for %s.", status, u->path);
    g_keep.open = keep && have_length && !chunked && drain(&r, length);
    goto out;
  }

  sink->total = (have_length && !chunked) ? length : 0;
  if (sink->total > sink->max) { st_copy(err, errcap, "The file is larger than allowed."); goto out; }
  if (chunked) {
    for (;;) {
      u32 size = 0, digits = 0;
      const char *p;
      if (rd_line(&r, line, LINE_CAP) < 0) { st_copy(err, errcap, "The download stopped before it was complete."); goto out; }
      for (p = line; ; p++, digits++) {
        char ch = *p;
        u32 d;
        if (ch >= '0' && ch <= '9') d = (u32)(ch - '0');
        else if (ch >= 'a' && ch <= 'f') d = (u32)(ch - 'a' + 10);
        else if (ch >= 'A' && ch <= 'F') d = (u32)(ch - 'A' + 10);
        else break;
        if (size >> 28) { digits = 0; break; }
        size = size * 16 + d;
      }
      if (!digits) { st_copy(err, errcap, "The server sent a malformed reply."); goto out; }
      if (size == 0) {                                /* nothing but an empty line should follow */
        while (keep && (n = rd_line(&r, line, LINE_CAP)) != 0) if (n < 0) keep = 0;
        break;
      }
      if (deliver(&r, sink, size, 0, err, errcap)) goto out;
      if (rd_line(&r, line, LINE_CAP) != 0) { st_copy(err, errcap, "The server sent a malformed reply."); goto out; }
    }
  } else if (deliver(&r, sink, length, !have_length, err, errcap)) goto out;
  g_keep.open = keep && (chunked || have_length);
  rc = 0;
out:
  if (r.pos < r.len) g_keep.open = 0;                 /* more than was announced */
  sb_free(&req);
  pl_free(r.buf); pl_free(line);
  if (g_keep.open) {
    st_copy(g_keep.host, sizeof g_keep.host, u->host);
    g_keep.port = u->port; g_keep.tls = u->tls; g_keep.at = pl_ticks();
  } else conn_close(c);
  return rc;
}

static int one_request(const url_t *u, const st_proxy *proxy, u32 route, st_sink *sink, char *location, u32 loccap, char *err, u32 errcap)
{
  int again, rc;
  int tunnel = u->tls && proxy->on;
  const char *peer = tunnel ? proxy->host : u->host;
  if (g_keep.open && g_keep.route == route && g_keep.tls == u->tls && g_keep.port == u->port &&
      st_ieq(g_keep.host, u->host) && pl_ticks() - g_keep.at < KEEP_MS && permit_held(peer, tunnel ? proxy->port : 0)) {
    rc = exchange(u, proxy, sink, location, loccap, 1, &again, err, errcap);
    if (!again || http_stopped()) return rc;
  }
  close_kept();
  g_keep.route = route;
  return exchange(u, proxy, sink, location, loccap, 0, &again, err, errcap);
}

typedef struct { char cur[URL_CAP], loc[URL_CAP], next[URL_CAP]; url_t u; } get_t;      /* too much for a stack on the unit */

static int get(get_t *g, const st_proxy *proxy, u32 route, const char *url, st_sink *sink, char *err, u32 errcap)
{
  int hop;
  u32 i;
  st_copy(g->cur, sizeof g->cur, url);
  sink->got = sink->total = sink->status = sink->retry_after = 0;
  for (hop = 0; hop < 6; hop++) {
    int rc;
    if (!url_parse(g->cur, &g->u)) { st_copy(err, errcap, "That is not a valid web address."); return -1; }
    if (!g->u.tls && !(g_allow_plain && is_local(g->u.host))) {
      st_copy(err, errcap, "Only https:// addresses are allowed.");
      return -1;
    }
    if (http_stopped()) { st_copy(err, errcap, "Stopped."); return -1; }
    for (i = 0; i < g_ndead; i++)
      if (g_dead[i].port == g->u.port && st_ieq(g_dead[i].host, g->u.host)) { st_copy(err, errcap, g_dead[i].err); return -1; }
    sink->status = 0; sink->tag[0] = 0;
    rc = one_request(&g->u, proxy, route, sink, g->loc, sizeof g->loc, err, errcap);
    if (rc < 0 && !sink->status && g_stopped && g_ndead < sizeof g_dead / sizeof g_dead[0]) {
      st_copy(g_dead[g_ndead].host, sizeof g_dead[0].host, g->u.host);
      st_copy(g_dead[g_ndead].err, sizeof g_dead[0].err, err);
      g_dead[g_ndead++].port = g->u.port;
    }
    if (rc <= 0) return rc;
    if (sink->post) { st_copy(err, errcap, "The server wants it sent somewhere else."); return -1; }
    http_resolve(g->cur, g->loc, g->next, sizeof g->next);
    st_copy(g->cur, sizeof g->cur, g->next);
  }
  st_copy(err, errcap, "Too many redirects.");
  return -1;
}

int http_get(const char *url, st_sink *sink, char *err, u32 errcap)
{
  get_t *g = pl_alloc(sizeof *g);
  st_proxy proxy;
  u32 route;
  int rc;
  if (!g) { st_copy(err, errcap, "Out of memory."); return -1; }
  /* The current GET and its redirects use one configuration. A change closes any idle connection
   * immediately, or closes the in-flight request's kept connection as soon as the request returns. */
  pl_lock();
  g_request = 1;
  proxy = g_proxy;
  route = g_route;
  pl_unlock();
  if (g_last_route != route) { g_ndead = 0; g_last_route = route; }
  rc = get(g, &proxy, route, url, sink, err, errcap);
  pl_lock();
  g_request = 0;
  if (route != g_route) close_kept();
  pl_unlock();
  pl_free(g);
  return rc;
}
