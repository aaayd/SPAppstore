/* route_ihu.c - the way to the internet through a phone, on the IHU only. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

#ifdef ST_IHU
/* The adapter that has a real default gateway is the one that reaches the internet:
 * the phone/Bluetooth-PAN tether, or (on a car with its own connectivity) the OEM link.
 * Find it with GetAdaptersInfo and report its IP, gateway and interface index.
 * Offsets are the 32-bit IP_ADAPTER_INFO layout; IpAddressList/GatewayList (+0x1b0/+0x1d8)
 * are confirmed against a unit's log. Returns 1 and fills addr, gw and ifidx; else 0. */
static int find_gw_adapter(u32 *addr, u32 *gw, u32 *ifidx, char *addr_s, char *gw_s)
{
  typedef DWORD (*gaifn)(void *, DWORD *);
  HANDLE m = LoadLibraryW(L"iphlpapi.dll");
  gaifn getinfo = m ? (gaifn)GetProcAddressW(m, L"GetAdaptersInfo") : 0;
  DWORD sz = 0;
  u8 *buf, *a;
  int found = 0;
  if (!getinfo) { pl_log("no GetAdaptersInfo on this unit"); return 0; }
  getinfo(0, &sz);                                    /* ask for the needed size */
  if (!sz || sz > 65536) return 0;
  buf = pl_alloc(sz);
  if (!buf) return 0;
  if (getinfo(buf, &sz) == 0) {
    for (a = buf; a; a = *(u8 **)a) {                  /* IP_ADAPTER_INFO.Next at offset 0 */
      const char *as = (const char *)(a + 0x1b0);      /* IpAddressList.IpAddress.String[16] */
      const char *gs = (const char *)(a + 0x1d8);      /* GatewayList.IpAddress.String[16] */
      u32 aip = 0, gip = 0;
      if (parse_ip(gs, &gip) && gip && parse_ip(as, &aip) && aip) {     /* the adapter with a real gateway */
        if (addr) *addr = aip;
        if (gw) *gw = gip;
        if (ifidx) *ifidx = *(u32 *)(a + 0x19c);       /* IP_ADAPTER_INFO.Index (logged, so it can be checked) */
        if (addr_s) st_copy(addr_s, 20, as);
        if (gw_s) st_copy(gw_s, 20, gs);
        found = 1;
        break;
      }
    }
  }
  pl_free(buf);
  return found;
}

/* On the phone route the socket is bound to the PAN adapter before connecting. */
void bind_internet(int s, u32 target)
{
  u32 aip = 0, gip = 0, ifidx = 0;
  char as[20] = "", gs[20] = "";
  if ((target & 0xff) == 127) return;                 /* 127.x: loopback, bind nothing */
  if (!find_gw_adapter(&aip, &gip, &ifidx, as, gs)) return;
  {
    struct sockaddr_in la;
    memset(&la, 0, sizeof la);
    la.sin_family = 2;
    memcpy(&la.sin_addr, &aip, 4);
    if (bind((SOCKET)s, (void *)&la, sizeof la) == 0) pl_log("bound to the internet adapter %s (gateway %s)", as, gs);
    else pl_log("could not bind to the adapter %s, error %d", as, WSAGetLastError());
  }
}

/* The phone route needs a /32 host route to the destination via the PAN gateway before the
 * connect. CreateIpForwardEntry is resolved at run time (iphlpapi is not in the import table). Only needed where the default
 * route does not already reach the destination (the tethered-phone case); on a car whose own
 * link already has a default route this is never called (see pl_connect in sockets.c). 0 on success (or the
 * route already existing), -1 otherwise. */
int add_host_route(u32 dest)
{
  /* MIB_IPFORWARDROW: 14 DWORDs. dest, mask, policy, nexthop, ifindex, type, proto, age,
   * nexthopAS, metric1..5. */
  typedef DWORD (*cifefn)(void *);
  HANDLE m = LoadLibraryW(L"iphlpapi.dll");
  cifefn create = m ? (cifefn)GetProcAddressW(m, L"CreateIpForwardEntry") : 0;
  u32 gw = 0, ifidx = 0, row[14];
  char gs[20] = "";
  const u8 *d = (const u8 *)&dest;
  DWORD r;
  if (!create) { pl_log("no CreateIpForwardEntry on this unit"); return -1; }
  if (!find_gw_adapter(0, &gw, &ifidx, 0, gs)) { pl_log("the phone gave no gateway"); return -1; }
  memset(row, 0, sizeof row);
  row[0] = dest;                                      /* dwForwardDest (network order) */
  row[1] = 0xFFFFFFFFu;                               /* dwForwardMask: /32 host route */
  row[3] = gw;                                        /* dwForwardNextHop */
  row[4] = ifidx;                                     /* dwForwardIfIndex */
  row[5] = 4;                                         /* dwForwardType: remote (indirect) */
  row[6] = 3;                                         /* dwForwardProto: MIB_IPPROTO_NETMGMT */
  row[9] = 1;                                         /* dwForwardMetric1 */
  row[10] = row[11] = row[12] = row[13] = 0xFFFFFFFFu;/* metric2..5 unused */
  r = create(row);
  if (r == 0 || r == 5010u) {                         /* 5010: ERROR_OBJECT_ALREADY_EXISTS */
    pl_log("route %u.%u.%u.%u/32 via %s if %u metric 1", (u32)d[0], (u32)d[1], (u32)d[2], (u32)d[3], gs, ifidx);
    return 0;
  }
  pl_log("route to %u.%u.%u.%u via %s refused (error %u)", (u32)d[0], (u32)d[1], (u32)d[2], (u32)d[3], gs, (u32)r);
  return -1;
}
#endif
