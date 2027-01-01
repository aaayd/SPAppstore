/* files.c - files and folders. */
#include "util/util.h"
#include "platform/platform.h"
#include "platform/win.h"

pl_file pl_open(const char *path, int write)
{
  wchar_t w[MAX_PATH * 2];
  HANDLE h;
  if (!wpath(path, w, MAX_PATH * 2)) return 0;
  h = CreateFileW(w, write ? GENERIC_WRITE : GENERIC_READ, FILE_SHARE_READ, 0,
                  write ? CREATE_ALWAYS : OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  return h == INVALID_HANDLE_VALUE ? 0 : (pl_file)h;
}

int pl_read(pl_file f, void *buf, u32 n)
{
  DWORD got = 0;
  if (!ReadFile((HANDLE)f, buf, n, &got, 0)) return -1;
  return (int)got;
}

int pl_write(pl_file f, const void *buf, u32 n)
{
  DWORD put = 0;
  if (!n) return 0;
  return (WriteFile((HANDLE)f, buf, n, &put, 0) && put == n) ? 0 : -1;
}

int pl_seek(pl_file f, u32 pos)
{
  return SetFilePointer((HANDLE)f, (LONG)pos, 0, FILE_BEGIN) == 0xFFFFFFFFu ? -1 : 0;
}

u32 pl_size(pl_file f)
{
  DWORD hi = 0, lo = GetFileSize((HANDLE)f, &hi);
  return (hi || lo == 0xFFFFFFFFu) ? 0xFFFFFFFFu : lo;
}

void pl_close(pl_file f) { if (f) CloseHandle((HANDLE)f); }

static DWORD attrs(const char *path)
{
  wchar_t w[MAX_PATH * 2];
  if (!wpath(path, w, MAX_PATH * 2)) return INVALID_FILE_ATTRIBUTES;
  return GetFileAttributesW(w);
}

int pl_exists(const char *path) { return attrs(path) != INVALID_FILE_ATTRIBUTES; }

int pl_isdir(const char *path)
{
  DWORD a = attrs(path);
  return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}

int pl_mkdirs(const char *path)
{
  char part[400];
  wchar_t w[MAX_PATH * 2];
  u32 i, n = st_len(path);
  if (n >= sizeof part) return -1;
  for (i = 1; i <= n; i++) {
    if (path[i] != '\\' && path[i] != 0) continue;
    memcpy(part, path, i);
    part[i] = 0;
    if (wpath(part, w, MAX_PATH * 2)) CreateDirectoryW(w, 0);   /* fails for parts that exist */
  }
  return pl_isdir(path) ? 0 : -1;
}

int pl_delete(const char *path)
{
  wchar_t w[MAX_PATH * 2];
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  return DeleteFileW(w) ? 0 : -1;
}

int pl_rename(const char *from, const char *to)
{
  wchar_t a[MAX_PATH * 2], b[MAX_PATH * 2];
  if (!wpath(from, a, MAX_PATH * 2) || !wpath(to, b, MAX_PATH * 2)) return -1;
  return MoveFileW(a, b) ? 0 : -1;
}

static int list(const char *dir, pl_list_fn fn, void *ctx, int strict)
{
  char pat[400], name[780];
  wchar_t w[MAX_PATH * 2];
  WIN32_FIND_DATAW fd;
  HANDLE h;
  int rc = 0;
  st_fmt(pat, sizeof pat, "%s\\*", dir);
  if (!wpath(pat, w, MAX_PATH * 2)) return -1;
  h = FindFirstFileW(w, &fd);
  if (h == INVALID_HANDLE_VALUE) return -1;
  do {
    if (fd.cFileName[0] == L'.' && (!fd.cFileName[1] || (fd.cFileName[1] == L'.' && !fd.cFileName[2]))) continue;
    if (WideCharToMultiByte(CP_UTF8, 0, fd.cFileName, -1, name, sizeof name, 0, 0) <= 0) {
      if (strict) rc = -1;
      continue;
    }
    fn(ctx, name, (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0);
  } while (FindNextFileW(h, &fd));
  if (strict && GetLastError() != 18) rc = -1;         /* ERROR_NO_MORE_FILES */
  FindClose(h);
  return rc;
}

int pl_list(const char *dir, pl_list_fn fn, void *ctx) { return list(dir, fn, ctx, 0); }
int pl_list_complete(const char *dir, pl_list_fn fn, void *ctx) { return list(dir, fn, ctx, 1); }

int pl_written(const char *path, u32 *days, u32 *seconds)
{
  wchar_t w[MAX_PATH * 2];
  WIN32_FIND_DATAW fd;
  HANDLE h;
  u32 part[2], rest = 0, minutes = 0, i;
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  h = FindFirstFileW(w, &fd);
  if (h == INVALID_HANDLE_VALUE) return -1;
  FindClose(h);
  /* 64 bits of 100 ns since 1601, divided by a minute of them bit by bit: there is no C library to do it */
  memcpy(part, &fd.ftLastWriteTime, sizeof part);     /* the low half comes first; the unit's SDK has other names for them */
  for (i = 0; i < 64; i++) {
    rest = rest * 2 + (part[1 - i / 32] >> (31 - i % 32) & 1u);
    minutes *= 2;
    if (rest >= 600000000u) { rest -= 600000000u; minutes++; }
  }
  *days = 584754u + minutes / 1440u;                  /* 1 January 1601 */
  *seconds = minutes % 1440u * 60u;
  return 0;
}

typedef struct { const char *dir; int depth, failed; } rm_ctx;

static int rmtree(const char *path, int depth);

static void rm_one(void *vctx, const char *name, int isdir)
{
  rm_ctx *c = vctx;
  char *full = pl_alloc(800);
  if (!full) { c->failed = 1; return; }
  st_fmt(full, 800, "%s\\%s", c->dir, name);
  if (isdir) { if (rmtree(full, c->depth + 1)) c->failed = 1; }
  else if (pl_delete(full)) c->failed = 1;
  pl_free(full);
}

static int rmtree(const char *path, int depth)
{
  rm_ctx c;
  wchar_t *w;
  int ok;
  if (depth > 24) return -1;
  c.dir = path; c.depth = depth; c.failed = 0;
  pl_list(path, rm_one, &c);
  w = pl_alloc(MAX_PATH * 2 * sizeof(wchar_t));
  if (!w) return -1;
  ok = wpath(path, w, MAX_PATH * 2) && RemoveDirectoryW(w);
  pl_free(w);
  return (ok && !c.failed) ? 0 : -1;
}

int pl_rmtree(const char *path)
{
  if (!pl_exists(path)) return 0;
  if (!pl_isdir(path)) return pl_delete(path);
  return rmtree(path, 0);
}

int pl_copy_open(const char *from, const char *to)
{
  wchar_t w[MAX_PATH * 2];
  HANDLE a = INVALID_HANDLE_VALUE, b = INVALID_HANDLE_VALUE;
  u8 *buf = pl_alloc(16384);
  DWORD n = 0, put = 0;
  int rc = -1;
  if (buf && wpath(from, w, MAX_PATH * 2))
    a = CreateFileW(w, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (a != INVALID_HANDLE_VALUE && wpath(to, w, MAX_PATH * 2))
    b = CreateFileW(w, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (b != INVALID_HANDLE_VALUE) {
    for (;;) {
      if (!ReadFile(a, buf, 16384, &n, 0)) break;
      if (!n) { rc = FlushFileBuffers(b) ? 0 : -1; break; }
      if (!WriteFile(b, buf, n, &put, 0) || put != n) break;
    }
    CloseHandle(b);
  }
  if (a != INVALID_HANDLE_VALUE) CloseHandle(a);
  pl_free(buf);
  return rc;
}

int pl_copy(const char *from, const char *to)
{
  pl_file a = pl_open(from, 0), b;
  u8 *buf;
  int n, rc = -1;
  if (!a) return -1;
  b = pl_open(to, 1);
  buf = pl_alloc(16384);
  if (b && buf) {
    rc = 0;
    while ((n = pl_read(a, buf, 16384)) > 0) if (pl_write(b, buf, (u32)n)) { rc = -1; break; }
    if (n < 0 || !FlushFileBuffers((HANDLE)b)) rc = -1;     /* what it takes the place of may be deleted next, and then the power goes */
  }
  pl_free(buf);
  pl_close(a); pl_close(b);
  return rc;
}

static u32 megabytes(DWORD lo, DWORD hi) { return hi >= 0x400 ? 0x7FFFFFFFu : (u32)((hi << 12) | (lo >> 20)); }

int pl_space_mb(const char *path, u32 *size)
{
  wchar_t w[MAX_PATH * 2];
  struct { DWORD lo, hi; } avail = { 0, 0 }, total = { 0, 0 }, fre = { 0, 0 };
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  if (!GetDiskFreeSpaceExW(w, (void *)&avail, (void *)&total, (void *)&fre)) return -1;
  if (size) *size = megabytes(total.lo, total.hi);
  return (int)megabytes(avail.lo, avail.hi);
}

int pl_free_mb(const char *path) { return pl_space_mb(path, 0); }

void *pl_read_all(const char *path, u32 *size, u32 max)
{
  pl_file f = pl_open(path, 0);
  u32 n;
  u8 *b;
  if (!f) return 0;
  n = pl_size(f);
  if (n > max) { pl_close(f); return 0; }
  b = pl_alloc(n + 2);
  if (b && pl_read(f, b, n) != (int)n) { pl_free(b); b = 0; }
  pl_close(f);
  if (b && size) *size = n;
  return b;
}

/* For a file the unit cannot do without: a new one put in its place would leave it without one between two renames.
 * n may not be less than its size, as nothing here can make a file shorter. */
int pl_overwrite(const char *path, const void *data, u32 n)
{
  wchar_t w[MAX_PATH * 2];
  DWORD put = 0;
  HANDLE f;
  int rc = -1;
  if (!wpath(path, w, MAX_PATH * 2)) return -1;
  f = CreateFileW(w, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (f == INVALID_HANDLE_VALUE) return -1;
  if (GetFileSize(f, 0) <= n && WriteFile(f, data, n, &put, 0) && put == n) rc = FlushFileBuffers(f) ? 0 : -1;
  CloseHandle(f);
  return rc;
}

/* writes to a temporary name first so a power cut cannot leave half a file */
int pl_write_all(const char *path, const void *data, u32 n)
{
  char tmp[400];
  pl_file f;
  int rc;
  st_fmt(tmp, sizeof tmp, "%s.tmp", path);
  f = pl_open(tmp, 1);
  if (!f) return -1;
  rc = pl_write(f, data, n);
  if (!FlushFileBuffers((HANDLE)f)) rc = -1;          /* it may not be on the disk: the old one stays */
  pl_close(f);
  if (rc) { pl_delete(tmp); return -1; }
  pl_delete(path);
  return pl_rename(tmp, path);
}
