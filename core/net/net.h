/* net.h - getting online: the network permit, HTTPS, the internet switch */
#pragma once
#include "util/util.h"

/* ---- the network permit, asked of the view (permit.c) --------------------- */
void permit_enable(int on);
int permit_acquire(const char *host, char *why, u32 whycap);   /* 0: connect now */
void permit_release(void);
int permit_held(const char *host);                    /* what was opened to that host can still be used */

/* ---- HTTPS client (http.c) ---------------------------------------------- */
typedef struct {
  int (*data)(void *ctx, const u8 *p, u32 n);         /* non-zero stops the download */
  void *ctx;
  u32 max;                                            /* refuse bodies larger than this */
  u32 total;                                          /* out: Content-Length or 0 */
  u32 got;                                            /* out: bytes delivered */
  u32 from, count;                                    /* ask for these bytes only; count 0 = everything */
  u32 *skip, skip_max;                                /* with count: how much of what comes is to be passed over (servers that send
                                                       * everything all the same); more than skip_max is not done */
  u32 status;                                         /* out: the server's last HTTP status, 0 if it never answered */
  const char *etag;                                   /* what the server called the version that is here already (its "tag" then), or 0: if it
                                                       * is still that one, the status is 304, nothing comes, and that is no error */
  char tag[100];                                      /* out: what it calls this one; "" = nothing, or too long */
  u32 retry_after;                                    /* out: the seconds its last answer asked to wait, 0 if it did not */
} st_sink;
int http_load_roots(const char *pem_path);            /* number of trusted roots, <=0 on failure */
int http_get(const char *url, st_sink *sink, char *err, u32 errcap);  /* 0 ok */
/* For what goes on in the background (a refresh, the pictures): short timeouts, a server that did not answer is not
 * tried again until the next call of this, and everything ends soon once stopped() says so. 0: back to normal. */
void http_background(int (*stopped)(void));
int http_stopped(void);
void http_close(void);                                /* the connection that is kept for the next request to the same server */
int http_url_ok(const char *url);                     /* https://, or http:// when testing on a PC */
void http_allow_plain(int on);
void http_test_web(u16 port);                         /* test on a PC: every other host is this port of the PC, by its own name */
void http_resolve(const char *base, const char *ref, char *out, u32 cap);

/* ---- permission to go online (allow.c) ----------------------------------- */
void allow_init(void);
int allow_active(void);
const char *allow_set(int on);
