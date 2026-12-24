/* roots.c - the trusted certificate authorities, read from a PEM bundle. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "net/roots.h"
#include <bearssl.h>

br_x509_trust_anchor *g_tas;
u32 g_ntas;

static void dn_append(void *ctx, const void *buf, size_t len) { sb_add((st_buf *)ctx, buf, (u32)len); }

static u8 *dup_bytes(const u8 *p, size_t n)
{
  u8 *q = pl_alloc((u32)n);
  if (q) memcpy(q, p, n);
  return q;
}

static int add_root(const u8 *der, u32 len, br_x509_decoder_context *dc)
{
  st_buf dn;
  br_x509_pkey *pk;
  br_x509_trust_anchor *ta = &g_tas[g_ntas];
  sb_init(&dn);
  br_x509_decoder_init(dc, dn_append, &dn);
  br_x509_decoder_push(dc, der, len);
  pk = br_x509_decoder_get_pkey(dc);
  if (!pk || br_x509_decoder_last_error(dc) != 0 || dn.failed || !dn.len) { sb_free(&dn); return 0; }
  memset(ta, 0, sizeof *ta);
  ta->dn.data = (unsigned char *)dn.p;       /* kept for the life of the process */
  ta->dn.len = dn.len;
  ta->flags = br_x509_decoder_isCA(dc) ? BR_X509_TA_CA : 0;
  ta->pkey.key_type = pk->key_type;
  if (pk->key_type == BR_KEYTYPE_RSA) {
    ta->pkey.key.rsa.n = dup_bytes(pk->key.rsa.n, pk->key.rsa.nlen);
    ta->pkey.key.rsa.nlen = pk->key.rsa.nlen;
    ta->pkey.key.rsa.e = dup_bytes(pk->key.rsa.e, pk->key.rsa.elen);
    ta->pkey.key.rsa.elen = pk->key.rsa.elen;
    if (!ta->pkey.key.rsa.n || !ta->pkey.key.rsa.e) return 0;
  } else if (pk->key_type == BR_KEYTYPE_EC) {
    ta->pkey.key.ec.curve = pk->key.ec.curve;
    ta->pkey.key.ec.q = dup_bytes(pk->key.ec.q, pk->key.ec.qlen);
    ta->pkey.key.ec.qlen = pk->key.ec.qlen;
    if (!ta->pkey.key.ec.q) return 0;
  } else return 0;
  g_ntas++;
  return 1;
}

static int b64val(char c)
{
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}

int http_load_roots(const char *pem_path)
{
  static const char BEGIN[] = "-----BEGIN CERTIFICATE-----", END[] = "-----END CERTIFICATE-----";
  u32 size = 0, max_roots = 400;
  char *pem = pl_read_all(pem_path, &size, 2u * 1024u * 1024u);
  const char *p;
  u8 *der = pl_alloc(16384);
  br_x509_decoder_context *dc = pl_alloc(sizeof *dc);
  g_ntas = 0;
  if (!g_tas) g_tas = pl_alloc(max_roots * sizeof *g_tas);
  if (!pem || !der || !dc || !g_tas) { pl_free(pem); pl_free(der); pl_free(dc); return -1; }
  for (p = pem; (p = st_find(p, BEGIN)) != 0 && g_ntas < max_roots; ) {
    const char *end = st_find(p, END);
    u32 n = 0, acc = 0, bits = 0;
    if (!end) break;
    for (p += sizeof BEGIN - 1; p < end; p++) {
      int v = b64val(*p);
      if (v < 0) continue;
      acc = (acc << 6) | (u32)v; bits += 6;
      if (bits >= 8) { bits -= 8; if (n < 16384) der[n++] = (u8)(acc >> bits); }
    }
    if (n && n < 16384) add_root(der, n, dc);
    p = end;
  }
  pl_free(pem); pl_free(der); pl_free(dc);
  return (int)g_ntas;
}
