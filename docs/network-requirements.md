# Outbound HTTPS from an app on the IHU

Volvo SPA Sensus, Windows CE 7. Confirmed on one car, build BA, 2026-12-24, on the car's own
connection (198.18.34.1, gateway 198.18.32.1). Background: [internet.md](internet.md).

## Requirements

| # | Requirement | Without it |
|---|---|---|
| 1 | View process opened from its tile (QtArbiter), Qt event loop running | nothing can register the destination |
| 2 | View registers the host with `QVICIFStreamCore` | `connect` gives 10013 (`WSAEACCES`) |
| 3 | WFP **hard** permit for TCP 443 | some of the host's addresses still give 10013 |
| 4 | Ordinary unbound socket; try every A record | may stop at a blocked address |
| 5 | Own TLS 1.2 client, SNI, CA roots, correct clock | GitHub is HTTPS only |

No proxy, socket bind, added route or login is needed on this route.

## 1. Register the host (view process, main thread)

`LoadLibraryW(L"QtVictoriaIF.dll")`, then `GetProcAddressW`:

```
?GetInstance@QVICIFStreamCore@@SAPAV1@XZ
?SetOnEventCallback@QVICIFStreamCore@@QAA_NPAVAbstractQVICIFStreamCoreCallback@@G@Z
?SetOffEventCallback@QVICIFStreamCore@@QAA_NXZ
?RequestStreamConnection@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@UQVICIF_Common_String@@GW4QVICIF_STREAM_TYPE@1@0@Z
?RequestStreamControl@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@W4QVICIF_CONTROL_TYPE@1@@Z
```

```c
struct Str { const char *p; unsigned n; };            // n excludes the NUL; passed by address

core = GetInstance();
SetOnEventCallback(core, &cb, 100);                   // must return true
RequestStreamConnection(core, &url, 1, 0, &empty);    // "https://<host>:443/", ""  -> 1 = accepted
RequestStreamControl(core, 0);                        // start                      -> 1 = accepted
// wait for callback status 0, or 2000 ms with no callback
...                                                   // connect and transfer
RequestStreamControl(core, 1);                        // stop
SetOffEventCallback(core);
```

* `cb` points to an object whose first word is a 4-entry vtable. Entry 2 is
  `(this, int status, const void *data, unsigned len)`: 0 = granted, other = refused. Entries 0, 1
  and 3 can be empty functions.
* On the car the callback **never fired**; all three grants came from the 2000 ms timeout.
* One host at a time. Register again when a redirect changes the host.
* The framework identifies the app by run ID: the **first** argument QtArbiter passes (`0x00000004`
  here; the second is the package ID).
* A service cannot do this itself. Ours asks the view through shared memory (`core/net/permit.h`).

## 2. WFP hard permit (service process)

`fwpuclnt.dll`, resolved at run time:

| Call | Values |
|---|---|
| `FwpmEngineOpen0` | authn 10, session flags `1` (dynamic). **Keep the handle open**: closing it removes the rules |
| `FwpmSubLayerAdd0` | weight `0xFFFF` |
| `FwpmFilterAdd0` | layer `ALE_AUTH_CONNECT_V4` `{C38D57D1-05A7-4C33-904F-7FBCEEE60E82}` |
| conditions | `IP_PROTOCOL` = 6 and `IP_REMOTE_PORT` = 443 (second filter: 17 and 53) |
| weight | `FWP_UINT64`, all ones |
| action | `0x1002` (permit) |
| **flags** | **`8`**, `FWPM_FILTER_FLAG_CLEAR_ACTION_RIGHT` |

With flags `0` the call also returns 0, but the unit's own block still wins.

## 3. Connect (service process)

`gethostbyname`, then for each address: `socket`, non-blocking `connect`, `select`. Then TLS.

## Evidence

| State | Result |
|---|---|
| Neither (WFP rule with flags 0) | 10013 |
| StreamCore only | .108 and .111: 10013; .110: **connected**, index downloaded |
| StreamCore + hard permit | first address connected every time, including .108; package downloaded and installed |

(Addresses are 185.199.x.133, raw.githubusercontent.com.)

## Not known

* Why StreamCore alone let through only the third address: it may open only the address it resolved
  itself, or the opening may have come a moment later.
* Whether the hard permit works without StreamCore. Not tested; keep both.
* Hosts other than `raw.githubusercontent.com`. Release downloads, from which the Store takes its own updates, go through
  `github.com` and `release-assets.githubusercontent.com`; they work on a PC and are not tried in a car yet.
* `www.gitgrep.com`, which Discover asks: works on a PC, not tried in a car yet.
* The phone (Bluetooth) route.

## Code

`view/permit_view.h`, `view/network.cpp` (1) · `core/net/permit.c`, `core/net/permit.h` (request to the view) ·
`core/platform/firewall_ihu.c` (2) · `core/platform/sockets.c` (3) · `core/net/http.c` (TLS)

## Log lines of a working run

```
view:   [permit] StreamCore: 1 1 1 1 1
view:   [permit] RequestStreamConnection https://raw.githubusercontent.com:443/: 1
view:   [permit] RequestStreamControl(0) raw.githubusercontent.com: 1
store:  permit: granted for raw.githubusercontent.com (accepted, no status) after 2149 ms
store:  firewall: hard permit, protocol 6 port 443: 0, id 65599
store:  connected to raw.githubusercontent.com (185.199.108.133)
```
