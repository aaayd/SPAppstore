# Getting the unit online

**Works on the car since build BA (2026-12-24).** The short version, with what the car's log proved, is in
[network-requirements.md](network-requirements.md). This file is how it was found.

How an app on the unit reaches the internet: the values and call orders used here.

## The symptom

    Cannot reach raw.githubusercontent.com (connection to 185.199.111.133: not permitted by this unit, error 10013)

`10013` is `WSAEACCES`: the unit's firewall (Windows Filtering Platform) refuses the `connect`.
Name lookups work.

## How it is done on the car's own route

The firewall is opened by the unit itself, for a destination that an app's **view** has registered
with the unit's network framework. The service cannot register anything.

1. The service sends the host to the view and waits up to 25 s.
2. The view uses `QVICIFStreamCore` from `QtVictoriaIF.dll`,
   loaded at run time, on its main thread:
   * `GetInstance()`
   * `SetOnEventCallback(callback, 100)`: must return true
   * `RequestStreamConnection("https://<host>:443/", 1, 0, "")`: 1 means accepted. The two strings are
     `{ const char *text; unsigned length }`, passed by address
   * `RequestStreamControl(0)`: 1 means accepted
   * the callback's third function gets `(status, data, length)`: status 0 is a grant, anything else a
     refusal. With no status after 2000 ms it goes on as if granted
3. The service looks the name up and tries each address. The socket is **not bound** to an adapter.
4. To give it back: `RequestStreamControl(1)`, then `SetOffEventCallback()`. One host at a time.

The framework knows an app by its run ID (`QVICIFQexecIdManager::GetQexecId`), which must be the
first argument on the view's command line. So the app has to be opened from its tile.

The view takes whichever host the service asks for.
`raw.githubusercontent.com` works on the car; other hosts have not been tried.

## The WFP rules

The service also adds firewall rules of its own for outgoing connections:

* a **dynamic** session (flag 1) that stays open; closing it removes the rules
* a sublayer of weight 0xffff
* rules in `ALE_AUTH_CONNECT_V4` on protocol and remote port (TCP 443, UDP 53), weight all ones, with
  filter **flag 8**, `FWPM_FILTER_FLAG_CLEAR_ACTION_RIGHT`: a *hard* permit

On the phone (Bluetooth) route a /32 route is needed too, added with `CreateIpForwardEntry`, and the socket is bound to that adapter.

## What was wrong here

* Nothing registered the destination with the framework.
* Our rules had no flag 8. A soft permit loses to a block in any other sublayer, whatever the
  weights: the unit accepted them with 0 and `connect` still said 10013.
* The socket was always bound to the adapter with a gateway, and only the first address was tried.

An earlier version of this file blamed a WFP transaction. A unit test disproved that: without the
transaction the result was the same.

## What the tree does now

* `core/net/permit.h`: a block of shared memory in which the service asks and the view answers.
* `core/net/permit.c`: the service's side, called before each connection (`http.c`). The host is
  given back when the job ends.
* `view/permit_view.h`, `view/network.cpp`: the view's side, with the calls above.
* `core/platform/firewall_ihu.c`: `pl_allow_out` adds the hard permits (the *Allow internet access* switch);
  `pl_connect` tries every address unbound and adds a route only when there is none.

If the framework refuses, the service still tries to connect, so the log shows what each part did.
The hard permits are used on the car's route as well, and the run ID is logged and not enforced.

## When Qt switches its own network access off

On a 3.0 (issue #9) Qt refused the app pictures from `127.0.0.1` with "Network access is disabled", and the screen said that the
service did not answer although it ran. Qt 5.1 refuses every address but a file's then. What switches it off there is not known. `view/network.cpp` looks ten times a second and switches it on again. **Not tried in a car yet.**

## Reading the log after a test

`SPAppstore-view.log`:

* `[permit] StreamCore: 1 1 1 1 1`: all five functions were found
* `RequestStreamConnection https://...: 1` and `RequestStreamControl(0) ...: 1`: accepted
* `stream status ...: 0`: granted; another number is the framework's refusal
* `[access] Qt's network access: 1 1 1`: the three functions for it were found
* `[access] Qt had switched its network access off; switched on: 1`: it was off and is on again; `0`: Qt still says that it is off

`SPAppstore-store.log`:

* `firewall: hard permit, protocol 6 port 443: 0, id ...`: the rule is in
* `permit: granted for ...`, then `connected to ...`: it works

`tests/selftest.py` runs the service against a stand-in for the framework (`tests/permit-test.cpp`).
That proves the order and the arguments; the car has since shown that the unit accepts them.
