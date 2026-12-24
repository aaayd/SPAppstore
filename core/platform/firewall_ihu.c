/* firewall_ihu.c - permission for outgoing connections (Windows Filtering Platform), on the IHU only. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

#ifdef ST_IHU
/* 32-bit layouts of the structures in fwpmtypes.h, only the fields used here have names */
typedef struct { u32 a; u16 b, c; u8 d[8]; } fw_guid;
typedef struct { u32 type; union { u32 u; const void *p; } v; } fw_value;               /* 1 uint8, 2 uint16, 4 pointer to uint64 */
typedef struct { fw_guid field; u32 match; fw_value value; } fw_cond;                   /* match 0: equal */
typedef struct {
  fw_guid key; const wchar_t *name, *text; u32 flags; const void *provider; u32 blob[2];
  fw_guid layer, sublayer; fw_value weight; u32 nconds; fw_cond *conds; u32 action; fw_guid callout;
  u32 pad; u32 context[4]; void *reserved; u32 pad2; u32 id[2]; fw_value effective;
} fw_filter;
typedef struct { fw_guid key; const wchar_t *name, *text; u32 flags; const void *provider; u32 blob[2]; u16 weight, pad; } fw_sublayer;
typedef struct { fw_guid key; const wchar_t *name, *text; u32 flags, wait, pid; const void *sid; const wchar_t *user; BOOL kernel; } fw_session;
_Static_assert(sizeof(fw_cond) == 28 && sizeof(fw_filter) == 152 && sizeof(fw_sublayer) == 44 && sizeof(fw_session) == 48, "fwpmtypes.h layout");
_Static_assert(offsetof(fw_filter, weight) == 72 && offsetof(fw_filter, action) == 88 && offsetof(fw_filter, id) == 136, "fwpmtypes.h layout");

static const fw_guid LAYER_CONNECT_V4 = { 0xc38d57d1, 0x05a7, 0x4c33, { 0x90, 0x4f, 0x7f, 0xbc, 0xee, 0xe6, 0x0e, 0x82 } };
static const fw_guid COND_PROTOCOL = { 0x3971ef2b, 0x623e, 0x4f9a, { 0x8c, 0xb1, 0x6e, 0x79, 0xb8, 0x06, 0xb9, 0xa7 } };
static const fw_guid COND_REMOTE_PORT = { 0xc35a604d, 0xd22b, 0x4e1a, { 0x91, 0xb4, 0x68, 0xf6, 0x74, 0xee, 0x67, 0x4b } };
static const fw_guid OUR_SUBLAYER = { 0x5a7c21e0, 0x91d4, 0x4b0e, { 0xa6, 0x1f, 0x53, 0x50, 0x41, 0x53, 0x00, 0xc1 } };

/* The rules: outgoing TCP to port 443 and UDP to port 53, as
 * *hard* permits (flag 8, FWPM_FILTER_FLAG_CLEAR_ACTION_RIGHT). Without that flag a block in any other
 * sublayer, such as the unit's own, still wins, whatever the weights: the rule is accepted with 0 and
 * connect still says 10013. The session is a dynamic one: the rules last as long as it is open, so it
 * stays open while they are wanted, and closing it takes them back. */
int pl_allow_out(int on)
{
  /* fwpuclnt.dll, resolved at run time (it is a system component, not in our import table) */
  typedef DWORD (*openfn)(const wchar_t *, u32, void *, const void *, HANDLE *);
  typedef DWORD (*h1fn)(HANDLE);
  typedef DWORD (*subfn)(HANDLE, const fw_sublayer *, void *);
  typedef DWORD (*addfn)(HANDLE, const fw_filter *, void *, void *);
  static const struct { u8 proto; u16 port; } RULE[2] = { { 6, 443 }, { 17, 53 } };
  static const u32 HIGH[2] = { 0xffffffffu, 0xffffffffu };
  static HANDLE eng;                                  /* open: the rules are in force */
  HANDLE m = LoadLibraryW(L"fwpuclnt.dll");
  openfn fopen_ = m ? (openfn)GetProcAddressW(m, L"FwpmEngineOpen0") : 0;
  h1fn fclose_ = m ? (h1fn)GetProcAddressW(m, L"FwpmEngineClose0") : 0;
  subfn fsub = m ? (subfn)GetProcAddressW(m, L"FwpmSubLayerAdd0") : 0;
  addfn fadd = m ? (addfn)GetProcAddressW(m, L"FwpmFilterAdd0") : 0;
  fw_session ses;
  fw_sublayer s;
  DWORD r;
  int i;
  if (!fopen_ || !fclose_ || !fsub || !fadd) return -1;
  if (eng) {
    if (on) return 0;
    r = fclose_(eng);
    if (!r) eng = 0;
    return (int)r;
  }
  if (!on) return 0;
  memset(&ses, 0, sizeof ses);
  ses.name = ses.text = L"Homebrew app installer"; ses.flags = 1;      /* FWPM_SESSION_FLAG_DYNAMIC */
  r = fopen_(0, 10, 0, &ses, &eng);                   /* 10: RPC_C_AUTHN_WINNT */
  if (r) { eng = 0; pl_log("firewall: open %x", (u32)r); return (int)r; }
  memset(&s, 0, sizeof s);
  s.key = OUR_SUBLAYER; s.name = s.text = L"Homebrew app installer"; s.weight = 0xffff;
  r = fsub(eng, &s, 0);
  if (r == 0x80320009u) r = 0;                        /* already there */
  if (r) pl_log("firewall: sublayer %x", (u32)r);
  for (i = 0; i < 2 && !r; i++) {
    fw_filter f;
    fw_cond c[2];
    u32 id[2] = { 0, 0 };
    memset(&f, 0, sizeof f);
    memset(c, 0, sizeof c);
    c[0].field = COND_PROTOCOL; c[0].value.type = 1; c[0].value.v.u = RULE[i].proto;
    c[1].field = COND_REMOTE_PORT; c[1].value.type = 2; c[1].value.v.u = RULE[i].port;
    f.name = f.text = L"Homebrew app installer: outgoing";
    f.flags = 8;                                      /* a hard permit, see above */
    f.layer = LAYER_CONNECT_V4; f.sublayer = OUR_SUBLAYER;
    f.weight.type = 4; f.weight.v.p = HIGH;
    f.nconds = 2; f.conds = c;
    f.action = 0x1002;                                /* FWP_ACTION_PERMIT */
    r = fadd(eng, &f, 0, id);
    pl_log("firewall: hard permit, protocol %u port %u: %x, id %u", (u32)RULE[i].proto, (u32)RULE[i].port, (u32)r, id[0]);
  }
  if (r) { fclose_(eng); eng = 0; }
  return (int)r;
}
#endif
