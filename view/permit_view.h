/* permit_view.h - the view's side of the network permit (core/net/permit.h says what it is for).
 *
 * Calls the unit's network framework in this order and with these arguments (docs/internet.md):
 *   SetOnEventCallback(callback, 100), RequestStreamConnection("https://<host>:<port>/", 1, 0, ""),
 *   RequestStreamControl(0); then status 0 in the callback, or two seconds without any, is a grant.
 *   Giving it back: RequestStreamControl(1), SetOffEventCallback().
 * tick() must run on the thread that made the application object. The framework's calls come in
 * through a table, so tools/permit-test.cpp can run all this on a PC against a stand-in. */
#pragma once
#include "../core/net/permit.h"

struct stream_text { const char *p; unsigned n; };       /* QVICIF_Common_String, handed over by address */

struct stream_calls {                                    /* the framework's members; the first argument is its object */
  void *(*instance)();
  int (*set_on)(void *, void *callback, unsigned short interval);
  int (*set_off)(void *);
  int (*connect)(void *, stream_text *url, unsigned short, int type, stream_text *);
  int (*control)(void *, int what);                      /* 0 start, 1 stop */
};

/* What the framework calls. Laid out as the C++ object it expects: one pointer to four functions. */
struct stream_callback { void *const *vtable; volatile int got, status; volatile unsigned bytes; };
static void cb_unused(stream_callback *) {}              /* the callers clean up their own arguments */
static void cb_data(stream_callback *c, int status, const void *, unsigned n)
{
  if (c->got) return;                                    /* the first one is the answer */
  c->status = status; c->bytes = n;
  __atomic_store_n(&c->got, 1, __ATOMIC_RELEASE);
}
static void *const g_cb_vtable[4] = { (void *)cb_unused, (void *)cb_unused, (void *)cb_data, (void *)cb_unused };

typedef void (*permit_log)(const char *text, const char *host, int value);

class PermitView {
public:
  void init(permit_block *b, const stream_calls *c, const char *problem, permit_log l)
  {
    block = b; calls = c; trouble = problem; log = l; core = 0; state = Idle; host[0] = 0;
    cb.vtable = g_cb_vtable; cb.got = 0;
    seen = PERMIT_LOAD(b->done);                         /* a request an earlier view left unanswered is taken up */
    PERMIT_STORE(b->epoch, b->epoch + 1);
  }

  void tick(unsigned now, bool hidden = false)
  {
    PERMIT_STORE(block->hidden, hidden ? 1u : 0u);         /* before the beat, which says that it holds */
    PERMIT_STORE(block->beat, now ? now : 1);
    unsigned want = PERMIT_LOAD(block->want);
    if (want != seen) { seen = want; request(now); }
    if (state != Pending) return;
    if (__atomic_load_n(&cb.got, __ATOMIC_ACQUIRE)) {
      int status = cb.status;
      log("stream status", host, status);
      if (status == 0) { state = Held; answer(PERMIT_READY, "registered"); }
      else { drop(); answer(PERMIT_FAILED, "the unit's network framework rejected the registration", status); }
    } else if (now - since >= 2000) {
      log("no status after 2000 ms, going on", host, 0);
      state = Held;
      answer(PERMIT_READY, "accepted, no status");
    }
  }

  void close() { drop(); PERMIT_STORE(block->beat, 0); }

private:
  enum { Idle, Pending, Held };

  void request(unsigned now)
  {
    drop();
    for (unsigned i = 0; i < sizeof host; i++) host[i] = block->host[i];
    host[sizeof host - 1] = 0;
    if (!host[0]) { answer(PERMIT_READY, "released"); return; }
    if (!calls) { answer(PERMIT_FAILED, trouble); return; }
    core = calls->instance();
    if (!core) { answer(PERMIT_FAILED, "the unit's network framework is not available"); return; }
    cb.got = 0;
    if (!(calls->set_on(core, &cb, 100) & 0xff)) {
      core = 0;
      answer(PERMIT_FAILED, "the unit's network framework is already in use");
      return;
    }
    char url[300];
    unsigned n = put(url, 0, "https://");
    n = put(url, n, host);
    unsigned port = block->port ? block->port : 443;
    char digits[6];
    unsigned at = sizeof digits - 1;
    digits[at] = 0;
    do {
      digits[--at] = (char)('0' + port % 10);
      port /= 10;
    } while (port && at);
    n = put(url, n, ":");
    n = put(url, n, digits + at);
    n = put(url, n, "/");
    stream_text u = { url, n }, none = { "", 0 };
    int r = calls->connect(core, &u, 1, 0, &none);       /* 1: accepted */
    log("RequestStreamConnection", url, r);
    if (r == 1) { r = calls->control(core, 0); log("RequestStreamControl(0)", host, r); }
    if (r != 1) { drop(); answer(PERMIT_FAILED, "the unit did not accept the registration", r); return; }
    since = now;
    state = Pending;
  }

  void drop()
  {
    if (core) {
      int stop = calls->control(core, 1), off = calls->set_off(core) & 0xff;
      log("released, RequestStreamControl(1)", host, stop);
      if (!off) log("SetOffEventCallback failed", host, off);
    }
    core = 0;
    state = Idle;
  }

  static unsigned put(char *d, unsigned at, const char *s)
  {
    while (*s) d[at++] = *s++;
    d[at] = 0;
    return at;
  }

  void answer(unsigned result, const char *text, int code = 0)
  {
    unsigned n = 0;
    while (text[n] && n < sizeof block->text - 20) { block->text[n] = text[n]; n++; }
    block->text[n] = 0;
    if (code) {
      char d[12];
      int i = 0;
      unsigned v = code < 0 ? 0u - (unsigned)code : (unsigned)code;
      n = put(block->text, n, code < 0 ? " (-" : " (");
      do d[i++] = (char)('0' + v % 10); while ((v /= 10) != 0);
      while (i) block->text[n++] = d[--i];
      block->text[n++] = ')';
      block->text[n] = 0;
    }
    block->state = result;
    PERMIT_STORE(block->done, seen);
  }

  permit_block *block;
  const stream_calls *calls;
  const char *trouble;
  permit_log log;
  void *core;
  int state;
  unsigned seen, since;
  char host[256];
  stream_callback cb;
};
