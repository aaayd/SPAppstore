/* permit.h - how the service asks the view for the network, shared by both programs.
 *
 * The unit opens its firewall for an app only when the app's *view* registers the destination with
 * the unit's network framework (QVICIFStreamCore in QtVictoriaIF.dll); a service cannot do it, the
 * framework knows the app by the run ID its view was started with. So the service writes the host
 * it wants into a small block of shared memory, and the view answers there (view/permit_view.h).
 * One host at a time. See docs/internet.md. */
#pragma once

#define PERMIT_MAP L"SPAppstorePermit"
#define PERMIT_BEAT_MS 100u                 /* how often the view looks */
#define PERMIT_WAITING 0u
#define PERMIT_READY 1u
#define PERMIT_FAILED 2u

typedef struct {
  unsigned beat;                            /* view: GetTickCount() at its last look, never 0; 0: no view yet */
  unsigned want;                            /* service: counts up with each request, written last */
  char host[256];                           /* service: the host wanted, "" = give the registration back */
  unsigned done;                            /* view: the request that state and text answer, written last */
  unsigned state;                           /* view: PERMIT_READY or PERMIT_FAILED */
  unsigned epoch;                           /* view: changes when a new view starts; what the old one held is gone */
  char text[156];                           /* view: what happened, for the log and the screen */
  unsigned hidden;                          /* view: 1 while the unit shows nothing of it. It was the end of text, which views before 1.4 leave 0 */
  unsigned port;                            /* service: port of the proxy, 0 keeps the standard registration */
} permit_block;

#define PERMIT_LOAD(p) __atomic_load_n(&(p), __ATOMIC_ACQUIRE)
#define PERMIT_STORE(p, v) __atomic_store_n(&(p), (v), __ATOMIC_RELEASE)
