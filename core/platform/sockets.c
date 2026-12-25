/* sockets.c - TCP connections, used the same way on the IHU and on a PC. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

#define ST_FIONBIO 0x8004667Eu

static int g_net_blocked;
static int (*g_stopped)(void);

void pl_net_stop(int (*stopped)(void)) { g_stopped = stopped; }

int pl_net_blocked(void) { int b = g_net_blocked; g_net_blocked = 0; return b; }

int pl_net_init(void)
{
  static int done;
  char data[1024];
  if (done) return 0;
  if (WSAStartup(0x0202, (void *)data)) return -1;
  done = 1;
  return 0;
}

static u16 swap16(u16 v) { return (u16)((v << 8) | (v >> 8)); }

static int wait_sock(SOCKET s, int for_write, u32 timeout_ms)
{
  fd_set set, err;
  struct timeval tv;
  int r;
  set.fd_count = 1; set.fd_array[0] = s;
  err.fd_count = 1; err.fd_array[0] = s;
  tv.tv_sec = (long)(timeout_ms / 1000u);
  tv.tv_usec = (long)((timeout_ms % 1000u) * 1000u);
  r = select(0, for_write ? 0 : &set, for_write ? &set : 0, &err, &tv);
  if (r == 0) return -2;
  if (r < 0) return -1;
  if (for_write && !set.fd_count) return -1;       /* only the error set fired */
  return 0;
}

int parse_ip(const char *s, u32 *out)
{
  u32 parts = 0, v = 0, digits = 0, ip = 0;
  for (;; s++) {
    if (*s >= '0' && *s <= '9') { v = v * 10 + (u32)(*s - '0'); if (++digits > 3 || v > 255) return 0; }
    else if (*s == '.' || *s == 0) {
      if (!digits) return 0;
      ip |= v << (8 * parts);                       /* network byte order in memory */
      parts++; v = 0; digits = 0;
      if (*s == 0) break;
      if (parts > 3) return 0;
    } else return 0;
  }
  if (parts != 4) return 0;
  *out = ip;
  return 1;
}

/* A name is looked up on a thread of its own: without a connection the system may take minutes to say no, and
 * cannot be told to stop. Whoever comes last, the thread or the one that waits, frees the memory. */
#define LOOKUPS_MAX 6
typedef struct { char host[256]; u32 ips[8], n; int e, done, left; } lookup;
static int g_lookups;

static void lookup_thread(void *arg)
{
  lookup *l = arg;
  struct hostent *he = gethostbyname(l->host);
  int left;
  if (!he || !he->h_addr_list || !he->h_addr_list[0] || he->h_length != 4) { l->e = WSAGetLastError(); if (!l->e) l->e = 11001; }
  else for (; l->n < 8 && he->h_addr_list[l->n]; l->n++) memcpy(&l->ips[l->n], he->h_addr_list[l->n], 4);
  pl_lock();
  l->done = 1; left = l->left; g_lookups--;
  pl_unlock();
  if (left) pl_free(l);
}

/* how many addresses; 0 with the reason in *err */
static u32 look_up(const char *host, u32 *ips, u32 timeout_ms, int *err)
{
  lookup *l;
  u32 n = 0, t0 = pl_ticks();
  int done, many;
  *err = -2;
  pl_lock(); many = g_lookups >= LOOKUPS_MAX; if (!many) g_lookups++; pl_unlock();
  if (many) return 0;                                 /* that many still wait for an answer */
  l = pl_alloc(sizeof *l);
  if (l) st_copy(l->host, sizeof l->host, host);
  if (!l || pl_thread(lookup_thread, l)) { pl_free(l); pl_lock(); g_lookups--; pl_unlock(); *err = 8; return 0; }
  for (;;) {
    pl_lock();
    done = l->done;
    if (!done && (pl_ticks() - t0 >= timeout_ms || (g_stopped && g_stopped()))) { l->left = 1; pl_unlock(); return 0; }
    pl_unlock();
    if (done) break;
    pl_sleep(20);
  }
  n = l->n; *err = l->e;
  memcpy(ips, l->ips, sizeof l->ips);
  pl_free(l);
  return n;
}

/* what the numbers mean that a blocked or missing connection gives */
static const char *net_reason(int e)
{
  return e == 10013 ? "not permitted by this unit" : e == 10060 || e == -2 ? "no answer" : e == 10061 ? "refused by the server"
       : e == 10050 || e == 10051 || e == 10065 ? "no route to the internet" : e == 11001 || e == 11004 ? "name not found"
       : e == 11002 ? "the name server did not answer" : "failed";
}

/* one attempt; the socket, or -1 with the reason in *err */
static int connect_one(u32 ip, u16 port, u32 timeout_ms, int phone, int *err)
{
  struct sockaddr_in sa;
  u32 on = 1, off = 0;
  int e = 0;
  SOCKET s = socket(2, 1, 6);                         /* AF_INET, SOCK_STREAM, IPPROTO_TCP */
  if (s == (SOCKET)~(SOCKET)0) { *err = WSAGetLastError(); return -1; }
  memset(&sa, 0, sizeof sa);
  sa.sin_family = 2;                                  /* AF_INET */
  sa.sin_port = swap16(port);
  memcpy(&sa.sin_addr, &ip, 4);
  if (phone) bind_internet((int)s, ip);
  ioctlsocket(s, (long)ST_FIONBIO, (void *)&on);
  if (connect(s, (void *)&sa, sizeof sa) != 0) {
    e = WSAGetLastError();
    if (e == 10035) {
      u32 t0 = pl_ticks();
      do e = wait_sock(s, 1, 250);
      while (e == -2 && pl_ticks() - t0 < timeout_ms && !(g_stopped && g_stopped()));
      if (e == -1) {                                  /* the socket holds the reason */
        int so = 0, n = sizeof so;
        if (getsockopt(s, 0xffff, 0x1007, (void *)&so, &n) == 0 && so) e = so;
      }
    }
  }
  if (e) { closesocket(s); *err = e; return -1; }
  ioctlsocket(s, (long)ST_FIONBIO, (void *)&off);
  return (int)s;
}

/* Every address of the host in turn, and on the car's own
 * route the socket is not bound to anything. Only when there is no route (10050/10051/10065: the
 * phone's Bluetooth internet) is a route added and the socket bound to that adapter. */
int pl_connect(const char *host, u16 port, u32 timeout_ms, char *why, u32 whycap)
{
  u32 ips[8], n = 0, i, t0;
  int e = 0, s;
  if (pl_net_init()) { st_copy(why, whycap, "the network could not be started"); return -1; }
  if (parse_ip(host, &ips[0])) n = 1;
  else {
    n = look_up(host, ips, timeout_ms, &e);
    if (!n) {
      st_fmt(why, whycap, "name lookup: %s, error %d", net_reason(e), e);
      return -1;
    }
  }
  for (i = 0, t0 = pl_ticks(); i < n; i++) {
    const u8 *b = (const u8 *)&ips[i];
    s = connect_one(ips[i], port, timeout_ms, 0, &e);
    if (s < 0 && (e == 10050 || e == 10051 || e == 10065) && add_host_route(ips[i]) == 0)
      s = connect_one(ips[i], port, timeout_ms, 1, &e);
    if (s >= 0) {
      if (b[0] != 127) pl_log("connected to %s (%u.%u.%u.%u)", host, (u32)b[0], (u32)b[1], (u32)b[2], (u32)b[3]);
      return s;
    }
    if (e == 10013) g_net_blocked = 1;                /* WSAEACCES: the unit's firewall refused it */
    st_fmt(why, whycap, "connection to %u.%u.%u.%u: %s, error %d", (u32)b[0], (u32)b[1], (u32)b[2], (u32)b[3], net_reason(e), e);
    if (n > 1) pl_log("%s, address %u of %u: %s", host, i + 1, n, why);
    if (pl_ticks() - t0 >= 2 * timeout_ms || (g_stopped && g_stopped())) break;
  }
  return -1;
}

int pl_listen_loopback(u16 port)
{
  struct sockaddr_in sa;
  SOCKET s;
  if (pl_net_init()) return -1;
  s = socket(2, 1, 6);
  if (s == (SOCKET)~(SOCKET)0) return -1;
  memset(&sa, 0, sizeof sa);
  sa.sin_family = 2;
  sa.sin_port = swap16(port);
  ((u8 *)&sa.sin_addr)[0] = 127; ((u8 *)&sa.sin_addr)[3] = 1;    /* 127.0.0.1 only */
  if (bind(s, (void *)&sa, sizeof sa) != 0 || listen(s, 8) != 0) { closesocket(s); return -1; }
  return (int)s;
}

int pl_accept(int ls, u32 timeout_ms)
{
  SOCKET s;
  int r = wait_sock((SOCKET)ls, 0, timeout_ms);
  if (r) return r;
  s = accept((SOCKET)ls, 0, 0);
  return s == (SOCKET)~(SOCKET)0 ? -1 : (int)s;
}

int pl_send(int s, const void *buf, u32 n)
{
  const char *p = buf;
  while (n) {
    int r = send((SOCKET)s, p, (int)(n > 16384 ? 16384 : n), 0);
    if (r <= 0) return -1;
    p += r; n -= (u32)r;
  }
  return 0;
}

int pl_recv(int s, void *buf, u32 n, u32 timeout_ms)
{
  int r = wait_sock((SOCKET)s, 0, timeout_ms);
  if (r == -2) return -2;
  r = recv((SOCKET)s, buf, (int)n, 0);
  return r < 0 ? -1 : r;
}

void pl_closesock(int s) { closesocket((SOCKET)s); }
