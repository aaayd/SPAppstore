# Winsock on the IHU (ws2.dll). The unit is known to export every name
# except listen and accept; those two are
# standard ws2.dll exports but have not been cross-checked yet.
@dll WS2.dll
int WSAStartup(WORD ver, void *data);
int WSAGetLastError(void);
SOCKET socket(int af, int type, int proto);
int connect(SOCKET s, const void *addr, int len);
int bind(SOCKET s, const void *addr, int len);
int listen(SOCKET s, int backlog);
SOCKET accept(SOCKET s, void *addr, int *len);
int send(SOCKET s, const char *buf, int len, int flags);
int recv(SOCKET s, char *buf, int len, int flags);
int closesocket(SOCKET s);
int select(int n, fd_set *r, fd_set *w, fd_set *e, const struct timeval *tv);
int ioctlsocket(SOCKET s, long cmd, unsigned long *arg);
int getsockopt(SOCKET s, int level, int name, char *val, int *len);
struct hostent *gethostbyname(const char *name);
