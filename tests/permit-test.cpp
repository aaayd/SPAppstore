// permit-test.cpp - runs the view's half of the network permit (view/permit_view.h) on a PC against a
// stand-in for the unit's network framework; tools/selftest.py runs the real service against it.
//   permit-test ok | silent | reject <seconds>     how the stand-in answers a registration
// Prints each call it gets, so the test can check their order and arguments.
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../view/permit_view.h"

static const char *g_mode;
static stream_callback *g_cb;
static int g_core;

static DWORD WINAPI answer(void *)                        // the framework calls from a thread of its own
{
  typedef void (*data_fn)(stream_callback *, int, const void *, unsigned);
  stream_callback *c = g_cb;
  Sleep(150);
  if (c && strcmp(g_mode, "silent")) ((data_fn)c->vtable[2])(c, strcmp(g_mode, "reject") ? 0 : 7, "x", 1);
  return 0;
}
static void *instance() { return &g_core; }
static int set_on(void *o, void *cb, unsigned short n) { printf("on %d %u\n", o == &g_core, n); g_cb = (stream_callback *)cb; return 1; }
static int set_off(void *) { printf("off\n"); g_cb = 0; return 1; }
static int connect_(void *, stream_text *u, unsigned short a, int t, stream_text *x) { printf("connect %.*s %u %d %u\n", (int)u->n, u->p, a, t, x->n); return 1; }
static int control(void *, int w) { printf("control %d\n", w); if (!w) CreateThread(0, 0, answer, 0, 0, 0); return 1; }
static void logger(const char *t, const char *h, int v) { printf("# %s %s: %d\n", t, h, v); }

int main(int argc, char **argv)
{
  static const stream_calls calls = { instance, set_on, set_off, connect_, control };
  static PermitView v;
  if (argc < 3) return 2;
  g_mode = argv[1];
  setvbuf(stdout, 0, _IONBF, 0);
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, sizeof(permit_block), PERMIT_MAP);
  permit_block *b = (permit_block *)MapViewOfFile(h, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(permit_block));
  if (!b) return 3;
  v.init(b, &calls, 0, logger);
  for (int i = atoi(argv[2]) * 10; i > 0; i--) { v.tick(GetTickCount()); Sleep(PERMIT_BEAT_MS); }
  v.close();
  return 0;
}
