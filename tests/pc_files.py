"""The files and socket errors of Windows for tests/arm_unit.py, on a Mac.

On Windows the emulated unit hands its file calls to kernel32. Here is what it uses of that, with the same arguments, the same
refusals (a file that is open, a name that is taken, a folder that is not empty) and the same error numbers."""
import ctypes
import errno
import fcntl
import fnmatch
import os
import shutil

SHARE = {0x80000000: 1, 0x40000000: 2}                                       # GENERIC_READ, GENERIC_WRITE: what the others must allow
NEW, ALWAYS, EXISTING, OPEN_ALWAYS, TRUNCATE = 1, 2, 3, 4, 5
GONE = 0xFFFFFFFF
ERRORS = {errno.ENOENT: 2, errno.ENOTDIR: 3, errno.EACCES: 5, errno.EPERM: 5, errno.EISDIR: 5, errno.EEXIST: 183, errno.ENOTEMPTY: 145, errno.ENOSPC: 112}
SOCKETS = {errno.EINPROGRESS: 10035, errno.EWOULDBLOCK: 10035, errno.EACCES: 10013, errno.EADDRINUSE: 10048, errno.EADDRNOTAVAIL: 10049, errno.ENETDOWN: 10050,
           errno.ENETUNREACH: 10051, errno.ECONNABORTED: 10053, errno.ECONNRESET: 10054, errno.EPIPE: 10054, errno.EINVAL: 10022, errno.ENOTCONN: 10057, errno.ETIMEDOUT: 10060,
           errno.ECONNREFUSED: 10061, errno.EHOSTUNREACH: 10065}


class FindData(ctypes.Structure):
    """WIN32_FIND_DATAW up to the name; that of ctypes.wintypes has other sizes where a long has 8 bytes"""
    _fields_ = [("head", ctypes.c_uint32 * 11)]
    cFileName = ""


class Opened:
    def __init__(self, fd, path, access, share):
        self.fd, self.path, self.access, self.share = fd, path, access, share


def key(path):
    return os.path.realpath(path).lower()


class Kernel32:
    def __init__(self):
        self.error, self.opened, self.finds, self.next = 0, {}, {}, 0x1000

    def fail(self, code, r=0):
        self.error = code
        return r

    def do(self, f, *args):
        try:
            f(*args)
            return 1
        except OSError as e:
            return self.fail(ERRORS.get(e.errno, 31))

    def busy(self, path):
        """does the unit have it open, or a test (hold() in harness.py)"""
        k = key(path)
        if any(o.path == k for o in self.opened.values()):
            return True
        try:
            with open(path, "rb") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            pass
        return False

    def busy_below(self, path):
        return self.busy(path) if os.path.isfile(path) else any(self.busy(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files)

    def number(self):
        self.next += 4
        return self.next

    # ---- one file
    def CreateFileW(self, path, access, share, _security, how, _flags, _template):
        path = path.replace("\\", os.sep)
        there = os.path.exists(path)
        if os.path.isdir(path):
            return self.fail(5, None)
        if how == NEW and there:
            return self.fail(80, None)
        if how in (EXISTING, TRUNCATE) and not there:
            return self.fail(2 if os.path.isdir(os.path.dirname(path)) else 3, None)
        wants = sum(bit for a, bit in SHARE.items() if access & a)
        for o in self.opened.values():
            has = sum(bit for a, bit in SHARE.items() if o.access & a)
            if o.path == key(path) and (wants & ~o.share or has & ~share):
                return self.fail(32, None)
        flags = os.O_RDWR if access & 0x40000000 else os.O_RDONLY
        try:
            fd = os.open(path, flags | (os.O_CREAT if how in (NEW, ALWAYS, OPEN_ALWAYS) else 0) | (os.O_TRUNC if how in (ALWAYS, TRUNCATE) else 0), 0o644)
        except OSError as e:
            return self.fail(3 if e.errno == errno.ENOENT else ERRORS.get(e.errno, 31), None)
        self.error = 183 if there and how in (ALWAYS, OPEN_ALWAYS) else 0
        h = self.number()
        self.opened[h] = Opened(fd, key(path), access, share)
        return h

    def ReadFile(self, h, buf, n, got, _):
        if h not in self.opened:
            return self.fail(6)
        if not self.opened[h].access & 0x80000000:
            return self.fail(5)
        b = os.read(self.opened[h].fd, n)
        ctypes.memmove(buf, b, len(b))
        got._obj.value = len(b)
        return 1

    def WriteFile(self, h, b, n, put, _):
        if h not in self.opened:
            return self.fail(6)
        if not self.opened[h].access & 0x40000000:
            return self.fail(5)
        done = 0
        while done < n:
            done += os.write(self.opened[h].fd, b[done:n])
        put._obj.value = done
        return 1

    def SetFilePointer(self, h, by, _high, whence):
        if h not in self.opened:
            return self.fail(6, GONE)
        by = ctypes.c_int32(by.value).value
        try:
            return os.lseek(self.opened[h].fd, by, whence) & GONE
        except OSError:
            return self.fail(131, GONE)

    def GetFileSize(self, h, high):
        if h not in self.opened:
            return self.fail(6, GONE)
        n = os.fstat(self.opened[h].fd).st_size
        high._obj.value = n >> 32
        return n & GONE

    def FlushFileBuffers(self, h):
        return 1 if h in self.opened else self.fail(6)

    def CloseHandle(self, h):
        if h not in self.opened:
            return self.fail(6)
        os.close(self.opened.pop(h).fd)
        return 1

    # ---- names
    def GetFileAttributesW(self, path):
        path = path.replace("\\", os.sep)
        return 0x10 if os.path.isdir(path) else 0x80 if os.path.exists(path) else self.fail(2 if os.path.isdir(os.path.dirname(path)) else 3, GONE)

    def DeleteFileW(self, path):
        path = path.replace("\\", os.sep)
        if os.path.isdir(path):
            return self.fail(5)
        return self.fail(32) if self.busy(path) else self.do(os.remove, path)

    def CreateDirectoryW(self, path, _):
        path = path.replace("\\", os.sep)
        return self.do(os.mkdir, path) if os.path.isdir(os.path.dirname(path.rstrip(os.sep))) else self.fail(3)

    def RemoveDirectoryW(self, path):
        return self.do(os.rmdir, path.replace("\\", os.sep))

    def MoveFileW(self, a, b):
        a, b = a.replace("\\", os.sep), b.replace("\\", os.sep)
        if not os.path.exists(a):
            return self.fail(2)
        if os.path.exists(b) and key(a) != key(b):                          # os.rename would replace it
            return self.fail(183)
        if self.busy_below(a):
            return self.fail(5 if os.path.isdir(a) else 32)
        return self.do(shutil.move if os.path.isfile(a) else os.rename, a, b)

    # ---- what is in a folder
    def FindFirstFileW(self, pattern, data):
        folder, name = os.path.split(pattern.replace("\\", os.sep))
        if not os.path.isdir(folder):
            return self.fail(3, None)
        name = "*" if name == "*.*" else name
        found = [(n, os.path.join(folder, n)) for n in sorted(os.listdir(folder), key=str.lower) if fnmatch.fnmatchcase(n.lower(), name.lower())]
        if not found:
            return self.fail(2, None)
        h = self.number()
        self.finds[h] = found
        self.FindNextFileW(h, data)
        return h

    def FindNextFileW(self, h, data):
        while self.finds[h]:
            name, path = self.finds[h].pop(0)
            try:
                s = os.stat(path)
            except OSError:                                                  # gone since the folder was read
                continue
            t = [int(x * 10**7) + 116444736000000000 for x in (s.st_ctime, s.st_atime, s.st_mtime)]
            folder = os.path.isdir(path)
            size = 0 if folder else s.st_size
            data._obj.head[:] = [0x10 if folder else 0x80] + [v for x in t for v in (x & GONE, x >> 32)] + [size >> 32, size & GONE, 0, 0]
            data._obj.cFileName = name
            return 1
        return self.fail(18)

    def FindClose(self, h):
        return 1 if self.finds.pop(h, None) is not None else self.fail(6)
