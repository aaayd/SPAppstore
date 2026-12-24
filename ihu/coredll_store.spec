# coredll functions the Store service needs on top of the SDK's spec/coredll.spec.
# Check the names against your own unit's coredll.dll export list before a car test.
@dll COREDLL.dll
BOOL MoveFileW(LPCWSTR from, LPCWSTR to);
BOOL RemoveDirectoryW(LPCWSTR name);
BOOL GetDiskFreeSpaceExW(LPCWSTR dir, void *avail, void *total, void *free);
void GetSystemTime(void *st);
int WideCharToMultiByte(UINT cp, DWORD flags, LPCWSTR s, int n, char *out, int outn, const char *dflt, BOOL *used);
