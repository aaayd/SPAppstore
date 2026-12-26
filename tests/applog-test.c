/* applog-test.c - ihu/applog.h on a PC, one run of a program: applog-test <drive> <app> <program> [<lines> [<hold ms>]] */
#include <windows.h>
#include <stdlib.h>
#include <string.h>
#include "../ihu/applog.h"

int wmain(int argc, wchar_t **argv)
{
  char line[101];
  int i, n = argc > 4 ? _wtoi(argv[4]) : 1;
  if (argc < 4) return 2;
  applog_start(argv[1], argv[2], argv[3]);
  memset(line, 'x', 98); line[98] = '\r'; line[99] = '\n'; line[100] = 0;
  for (i = 0; i < n; i++) applog_write(line, 100);
  if (argc > 5) Sleep((DWORD)_wtoi(argv[5]));
  return applog.file ? 0 : 1;
}
