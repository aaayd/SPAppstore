/* hash.c - checksums of files. */
#include "util/util.h"
#include "platform/platform.h"
#include <bearssl.h>

void sha256_hex_file(const char *path, char out[65])
{
  br_sha256_context h;
  u8 digest[32], *buf = pl_alloc(16384);
  pl_file f = pl_open(path, 0);
  int n;
  out[0] = 0;
  if (f && buf) {
    br_sha256_init(&h);
    while ((n = pl_read(f, buf, 16384)) > 0) br_sha256_update(&h, buf, (size_t)n);
    if (n == 0) { br_sha256_out(&h, digest); st_hex(out, digest, 32); }
  }
  pl_close(f);
  pl_free(buf);
}
