/* The HTTP proxy choice, kept with the other settings in the Store's data folder. */
#include "util/util.h"
#include "platform/platform.h"
#include "net/net.h"
#include "store/store.h"
#include "store/internal.h"

static int valid_host(const char *host)
{
  u32 label = 0, ip;
  int numeric = 1, dotted = 0;
  const char *p;
  for (p = host; *p; p++) {
    char ch = st_lower(*p);
    if (ch == '.') {
      if (!label || p[-1] == '-') return 0;
      dotted = 1;
      label = 0;
      continue;
    }
    if (ch < '0' || ch > '9') {
      numeric = 0;
      if ((ch < 'a' || ch > 'z') && (ch != '-' || !label)) return 0;
    }
    if (++label > 63) return 0;
  }
  if (!label || p[-1] == '-') return 0;
  return !numeric || !dotted || parse_ip(host, &ip);
}

static const char *parse_proxy(st_proxy *proxy, int on, const char *host, const char *port)
{
  u32 value = 0;
  if ((on || *host) && (st_len(host) >= sizeof proxy->host || !valid_host(host)))
    return "Invalid HTTP proxy host. Enter a hostname or IPv4 address.";
  if (on || *port) {
    if (st_len(port) > 5 || !st_parse_u32(port, &value) || st_istarts(port, "0x") || !value || value > 65535u)
      return "Invalid HTTP proxy port. Enter a number from 1 to 65535.";
  }
  proxy->on = on;
  proxy->port = (u16)value;
  st_copy(proxy->host, sizeof proxy->host, host);
  return 0;
}

void proxy_load(void)
{
  char path[300], *text, *port;
  st_proxy proxy = { "", 0, 0 };
  data_path(path, sizeof path, "proxy.txt");
  text = pl_read_all(path, 0, 264);
  if (text && (st_starts(text, "0\n") || st_starts(text, "1\n"))) {
    proxy.on = text[0] == '1';
    for (port = text + 2; *port && *port != '\n'; port++) {}
    if (*port) {
      *port++ = 0;
      parse_proxy(&proxy, proxy.on, text + 2, port);
    }
  } else if (pl_exists(path)) proxy.on = 1;          /* a damaged choice must not send requests directly */
  http_proxy_set(&proxy);
  pl_free(text);
}

const char *store_proxy_set(int on, const char *host, const char *port)
{
  char path[300], text[264];
  st_proxy proxy = { "", 0, 0 };
  const char *error = parse_proxy(&proxy, on, host, port);
  if (error) return error;
  data_path(path, sizeof path, "proxy.txt");
  st_fmt(text, sizeof text, "%d\n%s\n%s", on, host, port);
  if (pl_write_all(path, text, st_len(text))) return "The HTTP proxy settings could not be saved.";
  http_proxy_set(&proxy);
  return 0;
}
