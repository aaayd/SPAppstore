#!/usr/bin/env python3
"""A made-up IHU 3.0 or 3.2: runs the very programs that go into the car, on an emulated Cortex-A9 or Cortex-A15.

  python tests/arm_unit.py 3.0 --root <folder> [--port N] [--web N] [--slow] [--boot]

The unit's own way: the screen's program (build/pkg/SPAppstore.exe) is started, starts the service, and registers the hosts that
the service wants. The folder stands in for the unit's drives, --port is where the service's 47110 can be reached on this
PC, --web the local port that plays GitHub and every other server. --boot: the unit has just started and starts only the
service, by itself, as while updates in the background are on; time goes ten times as fast. The self-test runs in here with UNIT=3.0 or UNIT=3.2.

Windows CE, Qt and the HMI are stand-ins written here, so this cannot show that a unit accepts the package. What it does
show is what ends a program there, and it is strict about it. The program ends with a report ("CRASH") for:
  an instruction that the processor lacks; memory that is not the program's own; writing past the end of a piece of memory,
  or into one that was given back; giving one back twice; a stack that is used up (it has the size that the program asks for);
  a function called that has no stand-in.
And a program that is linked to a library or a function that the unit does not have is not started (NotStarted), as Windows CE does it. What this unit has
is what ihu/on-both-units.txt lists, and what a file "exports" in the folder adds to it in the same way. Libraries in the program's own folder are
loaded too, but their DllMain is not called.
Threads take turns in the middle of their work, also between any two calls, in an order that is different each time."""
import ctypes
import ctypes.wintypes as wt
import json
import os
import random
import re
import select
import socket
import struct
import sys
import threading
import time

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, UC_PROT_EXEC, UC_PROT_READ, Uc, UcError
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CPUS = {"3.0": UC_CPU_ARM_CORTEX_A9, "3.2": UC_CPU_ARM_CORTEX_A15}
DRIVERS = {"3.0": "DDI_SGX.dll", "3.2": "DDI_RGX.dll"}                    # how the Store tells them apart
STORE = "\\HDD3\\Qt\\0x000000C1\\app\\"
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
SP, LR, PC, CPSR = UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR
HEAP, HEAP_SIZE, SHARED, STACKS, STUBS, BACK = 0x20000000, 0x10000000, 0x40000000, 0x50000000, 0x70000000, 0x700FFF00
STACK_STEP, FENCE, INVALID = 0x00200000, 16, 0xFFFFFFFF
FOREVER = 0xFFFFFFFF
if os.name == "nt":
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for f, res, args in (("CreateFileW", wt.HANDLE, [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]), ("ReadFile", wt.BOOL, [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.LPVOID]),
                         ("WriteFile", wt.BOOL, [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.LPVOID]), ("SetFilePointer", wt.DWORD, [wt.HANDLE, wt.LONG, wt.LPVOID, wt.DWORD]),
                         ("GetFileSize", wt.DWORD, [wt.HANDLE, wt.LPVOID]), ("FlushFileBuffers", wt.BOOL, [wt.HANDLE]), ("CloseHandle", wt.BOOL, [wt.HANDLE]), ("DeleteFileW", wt.BOOL, [wt.LPCWSTR]),
                         ("CreateDirectoryW", wt.BOOL, [wt.LPCWSTR, wt.LPVOID]), ("RemoveDirectoryW", wt.BOOL, [wt.LPCWSTR]), ("GetFileAttributesW", wt.DWORD, [wt.LPCWSTR]), ("MoveFileW", wt.BOOL, [wt.LPCWSTR, wt.LPCWSTR]),
                         ("FindFirstFileW", wt.HANDLE, [wt.LPCWSTR, wt.LPVOID]), ("FindNextFileW", wt.BOOL, [wt.HANDLE, wt.LPVOID]), ("FindClose", wt.BOOL, [wt.HANDLE])):
        getattr(k32, f).restype, getattr(k32, f).argtypes = res, args
    FindData, last_error, sock_error = wt.WIN32_FIND_DATAW, ctypes.get_last_error, lambda e: e
else:
    import pc_files
    k32 = pc_files.Kernel32()
    FindData, last_error, sock_error = pc_files.FindData, lambda: k32.error, lambda e: pc_files.SOCKETS.get(e, e)


class Crash(Exception):
    pass


class NotStarted(Crash):
    """the unit's loader refuses a program: none of its lines run"""
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class Wait:
    """what a call gives back that has to wait: try_() is asked until it says something else than None"""

    def __init__(self, try_, ms=FOREVER, late=0):
        self.try_, self.late = try_, late
        self.end = None if ms == FOREVER else time.monotonic() + ms / 1000 / Wait.fast
    fast = 1                                                # so many times faster do the program's waits and its clock go


class Thread:
    def __init__(self, proc, entry, args, name):
        self.proc, self.name, self.wait, self.done, self.error, self.inside = proc, name, None, False, 0, None
        slot = proc.stacks.pop() if proc.stacks else proc.slots
        proc.slots = max(proc.slots, slot + 1)
        self.slot, self.low = slot, STACKS + slot * STACK_STEP + STACK_STEP - proc.stack         # below it is nothing: running over ends in a crash
        if slot not in proc.mapped:
            proc.uc.mem_map(self.low, proc.stack)
            proc.mapped.add(slot)
        proc.uc.mem_write(self.low, b"\xCC" * proc.stack)
        self.top = self.low + proc.stack - 64
        self.context = proc.uc.context_save()
        self.regs = dict(zip(R, list(args) + [0xBADC0DE] * (4 - len(args))))
        self.regs.update({SP: self.top, LR: BACK | 1, PC: entry})
        self.new = True

    def used(self):
        """bytes of the stack that were ever written to"""
        b = bytes(self.proc.uc.mem_read(self.low, self.proc.stack))
        return self.proc.stack - (len(b) - len(b.lstrip(b"\xCC")))


class Process:
    def __init__(self, unit, path, real, cmdline):
        self.unit, self.path, self.name = unit, path, path.split("\\")[-1]
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc.ctl_set_cpu_model(CPUS[unit.ihu])
        uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)       # the floating-point unit is on
        uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.folder, self.own = os.path.dirname(real.replace("\\", os.sep)), {}          # own: the libraries that came with it
        self.base, entry, self.stack, imports = self.load(real.replace("\\", os.sep))
        uc.mem_map(HEAP, HEAP_SIZE)
        uc.mem_map(STUBS, 0x100000)
        self.names, self.stubs = [], {}
        self.at, self.free, self.given, self.fresh, self.peak, self.now_used = HEAP + 16, {}, {}, [], 0, 0
        self.stacks, self.slots, self.mapped, self.threads, self.stack_peak = [], 0, set(), [], {}
        self.handles, self.over, self.sock_error, self.sock_errors, self.statics = {}, False, 0, {}, {}
        self.qt = {"links": {}, "timers": {}, "props": {}, "told": [], "sources": [], "order": [], "tile": None, "notices": [], "access": -1}
        self.link(self.name, self.base, imports)
        uc.hook_add(UC_HOOK_CODE, self.called, begin=STUBS, end=STUBS + 0xFFFFF)
        self.threads.append(Thread(self, self.base + entry, (self.base, 0, self.text(cmdline), 5), "main"))

    # ---- the loader
    def load(self, path):
        exe = open(path, "rb").read()
        pe = struct.unpack_from("<I", exe, 0x3C)[0]
        opt = pe + 24
        entry, base, size, stack, imports = (struct.unpack_from("<I", exe, opt + o)[0] for o in (16, 28, 56, 72, 104))
        self.uc.mem_map(base, (size + 0xFFF) & ~0xFFF)                      # nothing is moved: two in one place end in an error
        self.uc.mem_write(base, exe[:opt + 224])                            # what the file begins with is there too
        for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
            vs, va, rs, ro = struct.unpack_from("<4I", exe, opt + struct.unpack_from("<H", exe, pe + 20)[0] + 40 * i + 8)
            self.uc.mem_write(base + va, exe[ro:ro + min(rs, vs)])
        self.whole_loads(base, (size + 0xFFF) & ~0xFFF, *struct.unpack_from("<II", exe, opt + 120))
        return base, entry, stack, imports

    def whole_loads(self, base, end, table, length):
        """ldrd r0, r6, [r0, #56]: a turn can end between its two halves. The emulator then does all of it once more, with an address that the
        first half has overwritten; a processor puts the address back. So behind the program there are two loads for each of these, the one of
        the address last, and a jump there and back. Looked for only in the functions that the program lists (.pdata), and not in the constants among their code: the
        address 0006e950 of a text looks like such a load."""
        code, there = lambda a: struct.unpack("<H", self.uc.mem_read(base + a, 2))[0], b""
        jump = lambda a, to: (lambda d: struct.pack("<HH", 0xF000 | (d >> 31 & 1) << 10 | d >> 12 & 0x3FF,
                                                    0x9000 | (~(d >> 23 ^ d >> 31) & 1) << 13 | (~(d >> 22 ^ d >> 31) & 1) << 11 | d >> 1 & 0x7FF))((to - a - 4) & INVALID)
        for i in range(length // 8):
            at, how = struct.unpack("<II", self.uc.mem_read(base + table + 8 * i, 8))
            at, n = at & ~1, 2 * (how >> 2 & 0x7FF if how & 3 else self.u32(base + how) & 0x3FFFF)
            stop, it, constants = at + n, 0, set()                           # it: how many more belong to an IT block
            while at < stop:
                if at in constants:
                    at += 4
                    continue
                a = code(at)
                if a >> 11 == 9:                                             # ldr r1, [pc, #264]: what is there is no code
                    constants.add((at + 4 & ~3) + (a & 0xFF) * 4)
                if a < 0xE800:
                    it = 4 - (a & -a & 15).bit_length() + 1 if a & 0xFF00 == 0xBF00 and a & 15 else max(it - 1, 0)
                    at += 2
                    continue
                b = code(at + 2)
                if a == 0xF8DF:
                    constants.add((at + 4 & ~3) + (b & 0xFFF))
                if a & 0xFF50 == 0xE950 and a & 0x20 == 0 and a & 15 == b >> 12 and not it:
                    rn, second, off = a & 15, b >> 8 & 15, (b & 0xFF) * 4 * (1 if a & 0x80 else -1)
                    load = lambda r, o: struct.pack("<HH", *((0xF8D0 | rn, r << 12 | o) if o >= 0 else (0xF850 | rn, r << 12 | 0xC00 | -o)))
                    if off >= -252:
                        self.uc.mem_write(base + at, jump(at, end + len(there)))
                        there += load(second, off + 4) + load(rn, off)
                        there += jump(end + len(there), at + 4)
                at, it = at + 4, max(it - 1, 0)
        if there:
            self.uc.mem_map(base + end, (len(there) + 0xFFF) & ~0xFFF, UC_PROT_READ | UC_PROT_EXEC)
            self.uc.mem_write(base + end, there)

    def link(self, who, base, imports):
        """fills in where the functions are that a program or library is linked to"""
        at = base + imports
        while imports and self.u32(at + 12):
            ilt, iat, k = base + (self.u32(at) or self.u32(at + 16)), base + self.u32(at + 16), 0
            dll = self.cstr(base + self.u32(at + 12))
            has = self.library(who, dll)
            while self.u32(ilt + 4 * k):
                v = self.u32(ilt + 4 * k)
                n = "#%d" % (v & 0xFFFF) if v >> 31 else self.cstr(base + v + 2)
                if n not in has:
                    raise NotStarted(127, "%s is not started: %s has no %s" % (who, dll, n))
                self.w32(iat + 4 * k, has[n] if isinstance(has, dict) else self.alloc(64) if n.startswith("?staticMetaObject") else self.stub(n))
                k += 1
            at += 20

    def library(self, who, dll):
        """what a library has: {function: address} of one in the program's own folder, the names of one of the unit's"""
        dll += "" if "." in dll else ".dll"
        path = os.path.join(self.folder, dll)
        if dll.lower() in self.own:
            return self.own[dll.lower()]
        if not os.path.isfile(path):
            if dll.lower() not in self.unit.dlls:
                raise NotStarted(126, "%s is not started: there is no %s" % (who, dll))
            return self.unit.has[dll.lower()]
        base, _, _, imports = self.load(path)
        has = self.own[dll.lower()] = {}
        at = base + self.u32(base + self.u32(base + 0x3C) + 24 + 96)
        if at != base:
            first, nf, nn, functions, names, numbers = struct.unpack("<6I", self.uc.mem_read(at + 16, 24))
            to = [self.u32(base + functions + 4 * i) for i in range(nf)]
            has.update({"#%d" % (first + i): base + a for i, a in enumerate(to) if a})
            for i in range(nn):
                a = to[struct.unpack("<H", self.uc.mem_read(base + numbers + 2 * i, 2))[0]]
                has.update({self.cstr(base + self.u32(base + names + 4 * i)): base + a} if a else {})
        self.link(dll, base, imports)
        return has

    # ---- memory
    def u32(self, a):
        return struct.unpack("<I", self.uc.mem_read(a, 4))[0]

    def w32(self, a, *v):
        self.uc.mem_write(a, struct.pack("<%dI" % len(v), *[x & INVALID for x in v]))

    def cstr(self, a):
        b = b""
        while b"\0" not in b:
            b += bytes(self.uc.mem_read(a + len(b), 16))
        return b[:b.index(b"\0")].decode("latin-1")

    def wstr(self, a, n=None):
        if n is not None:
            return bytes(self.uc.mem_read(a, 2 * n)).decode("utf-16le")
        b = b""
        while True:
            b += bytes(self.uc.mem_read(a + len(b), 2))
            if b[-2:] == b"\0\0":
                return b[:-2].decode("utf-16le", "replace")

    def stub(self, name):
        if name not in self.stubs:
            self.stubs[name] = STUBS + 4 * len(self.names)
            self.uc.mem_write(self.stubs[name], b"\x00\xbf\x70\x47")          # nop; bx lr
            self.names.append(name)
        return self.stubs[name] | 1

    def alloc(self, n, fill=b"\0"):
        size = (n + 2 * FENCE + 15) & ~15
        if self.free.get(size):
            at = self.free[size].pop()
        else:
            at, self.at = self.at, self.at + size
            if self.at > HEAP + HEAP_SIZE:
                raise Crash("more than %d MB of memory in use" % (HEAP_SIZE >> 20))
        self.uc.mem_write(at, b"\xFD" * FENCE + fill * n + b"\xFD" * (size - FENCE - n))
        self.given[at + FENCE] = (n, size)
        self.now_used += n
        self.peak = max(self.peak, self.now_used)
        return at + FENCE

    def fences(self, a):
        n, size = self.given[a]
        around = bytes(self.uc.mem_read(a - FENCE, FENCE)), bytes(self.uc.mem_read(a + n, size - FENCE - n))
        if any(b.strip(b"\xFD") for b in around):
            raise Crash("written %s a piece of memory of %d bytes" % ("before" if around[0].strip(b"\xFD") else "past the end of", n))

    def give_back(self, a):
        if a not in self.given:
            raise Crash("memory given back that is not the program's, or a second time: %x" % a)
        self.fences(a)
        n, size = self.given.pop(a)
        self.now_used -= n
        self.uc.mem_write(a, b"\xDD" * n)
        self.fresh.append((a, n, size))
        if len(self.fresh) > 64:                                           # kept for a while, to see who still writes to it
            self.look_at_old(1)

    def look_at_old(self, many):
        for a, n, size in self.fresh[:many]:
            if bytes(self.uc.mem_read(a, n)).strip(b"\xDD"):
                raise Crash("written to a piece of memory of %d bytes after it was given back" % n)
            self.free.setdefault(size, []).append(a - FENCE)
        del self.fresh[:many]

    def check_all(self):
        for a in list(self.given):
            self.fences(a)
        self.look_at_old(len(self.fresh))

    def text(self, s):
        b = s.encode("utf-16le") + b"\0\0"
        a = self.alloc(len(b))
        self.uc.mem_write(a, b)
        return a

    def arg(self, i):
        return self.uc.reg_read(R[i]) if i < 4 else self.u32(self.uc.reg_read(SP) + 4 * (i - 4))

    def where(self):
        a = lambda r: self.uc.reg_read(r)
        inside = lambda v: "%s+%x" % (self.name, v - self.base) if self.base <= v < self.base + 0x200000 else "%x" % v
        stack = [struct.unpack_from("<I", s)[0] for s in [bytes(self.uc.mem_read(a(SP) + 4 * i, 4)) for i in range(400) if a(SP) + 4 * i < self.unit.current.top + 60]] if a(SP) >= self.unit.current.low else []
        return "pc %s, lr %s, sp %x (stack %x to %x), r0-r3 %s\n  from: %s" % (inside(a(PC)), inside(a(LR)), a(SP), self.unit.current.low, self.unit.current.top, " ".join("%x" % a(r) for r in R),
                                                                            " ".join("%x" % (v - self.base) for v in stack if v & 1 and self.base < v < self.base + 0x100000)[:300])

    # ---- the unit's functions
    def called(self, uc, at, _size, _):
        t = self.unit.current
        if at & 2:                                                          # on its way back
            t.answered = 0
            return
        if at == BACK & ~1:
            t.back = True
            uc.emu_stop()
            return
        name = self.names[(at - STUBS) // 4] if at < STUBS + 4 * len(self.names) else "a wild address"
        self.unit.calls += 1
        t.answered = at                                                     # a turn can end right here: then this must not be done twice
        try:
            f = CALLS.get(name) or next((v for k, v in STARTS if name.startswith(k)), None)
            if f is None:
                raise Crash("a function was called that has no stand-in here: " + name)
            r = f(self, t)
        except (UcError, Crash) as e:
            t.fault = "%s in %s" % (e, name)
            uc.emu_stop()
            return
        if isinstance(r, Wait):
            t.wait = r
            uc.emu_stop()
        else:
            uc.reg_write(R[0], (r or 0) & INVALID)
            if self.over or random.random() < 0.1:                          # another thread's turn
                t.returned = True
                uc.emu_stop()


# ---- Windows CE --------------------------------------------------------------------------------

class Mutex:
    owner, count = None, 0


def fail(t, code, r=0):
    t.error = code
    return r


def last(t, ok, bad=0):
    """what a function of the PC's Windows said, with its error"""
    if not ok:
        t.error = last_error()
    return ok


def real_path(p, a):
    path = p.wstr(a)
    full = p.unit.root + path
    if not os.path.exists(full.replace("\\", os.sep)) and path.lower().startswith(STORE.lower()):    # of the Store itself the stand-in unit may have only what a test needs
        mine = os.path.join(HERE, "build", "pkg", *path[len(STORE):].split("\\"))
        # Missing settings on the unit must stay missing, including when a test removes the language provider.
        if os.path.exists(mine) and not path.endswith((".tmp", ".pem", "repo.txt", "repos.txt", "data-provider.txt")):
            return mine
    return full


def create_file(p, t):
    if p.wstr(p.arg(0)) == "SYS1:":
        return p.unit.handle(p, "SYS1") if os.path.isfile(os.path.join(p.unit.root, "board")) else fail(t, 55, INVALID)
    write = p.arg(1) & 0x40000000
    path = p.unit.root + p.wstr(p.arg(0)) if write else real_path(p, p.arg(0))
    if path.lower().startswith((p.unit.root + "\\Windows\\").lower()) and path.lower().endswith(".dll") and os.path.exists(path.replace("\\", os.sep)) and not os.path.getsize(path.replace("\\", os.sep)):
        return fail(t, 5, INVALID)                                          # an empty one stands for a library in the ROM: it is seen, and cannot be read
    h = k32.CreateFileW(path, p.arg(1), p.arg(2), None, p.arg(4), p.arg(5), None)
    if h is None or h == wt.HANDLE(-1).value:
        return fail(t, last_error(), INVALID)
    p.unit.files.add(h)
    p.handles[h] = 1
    return h


def read_file(p, t):
    buf, n = ctypes.create_string_buffer(max(1, p.arg(2))), wt.DWORD()
    ok = last(t, k32.ReadFile(p.arg(0), buf, p.arg(2), ctypes.byref(n), None))
    p.uc.mem_write(p.arg(1), buf.raw[:n.value]) if n.value else None
    p.w32(p.arg(3), n.value)
    return ok


def write_file(p, t):
    b, n = bytes(p.uc.mem_read(p.arg(1), p.arg(2))) if p.arg(2) else b"", wt.DWORD()
    ok = last(t, k32.WriteFile(p.arg(0), b, len(b), ctypes.byref(n), None))
    p.w32(p.arg(3), n.value)
    return ok


def file_size(p, t):
    hi = wt.DWORD()
    n = k32.GetFileSize(p.arg(0), ctypes.byref(hi))
    if p.arg(1):
        p.w32(p.arg(1), hi.value)
    return n


def found(p, at, fd):
    """CE's WIN32_FIND_DATAW: no reserved fields and no short name, but an object number"""
    name = fd.cFileName.encode("utf-16le") + b"\0\0"
    p.uc.mem_write(at, bytes(fd)[:36] + struct.pack("<I", 0) + name)


def find_first(p, t):
    fd = FindData()
    h = k32.FindFirstFileW(p.unit.root + p.wstr(p.arg(0)), ctypes.byref(fd))
    if h is None or h == wt.HANDLE(-1).value:
        return fail(t, last_error(), INVALID)
    while fd.cFileName in (".", ".."):                                      # CE does not list these
        if not k32.FindNextFileW(h, ctypes.byref(fd)):
            k32.FindClose(h)
            return fail(t, 18, INVALID)
    found(p, p.arg(1), fd)
    return p.unit.handle(p, ("find", h))


def find_next(p, t):
    fd = FindData()
    if not k32.FindNextFileW(p.unit.objects[p.arg(0)][1], ctypes.byref(fd)):
        return fail(t, last_error())
    found(p, p.arg(1), fd)
    return 1


def close(p, t):
    h = p.arg(0)
    if h in p.unit.files:
        p.unit.files.discard(h)
        return k32.CloseHandle(h)
    if h not in p.unit.objects:
        raise Crash("a handle closed that is not open: %x" % h)
    o = p.unit.objects.pop(h)
    if isinstance(o, tuple) and o[0] == "find":
        k32.FindClose(o[1])
    return 1


def module_name(p, t):
    path = p.path
    if p.arg(0):                                                            # a library of the unit: its Qt is where the apps' package is, if a test has made that
        dll = p.unit.loaded.get(p.arg(0))
        if not dll:
            return fail(t, 6)
        path = next((d + dll for d in ("\\SD2\\APL\\", "\\Windows\\") if os.path.isfile(p.unit.file(d + dll))), "\\Windows\\" + dll)
    if len(path) >= p.arg(2):
        return fail(t, 122)
    p.uc.mem_write(p.arg(1), path.encode("utf-16le") + b"\0\0")
    return len(path)


def load_library(p, t):
    name = p.wstr(p.arg(0))
    dll = name.lower()
    if dll not in p.unit.dlls:
        p.unit.say(p, "the loader was asked for %s: there is none" % name)
        return fail(t, 126)
    h = 0x1234 + 4 * sorted(p.unit.dlls).index(dll)
    p.unit.loaded[h] = dll
    if dll in p.unit.strange:
        p.unit.say(p, "THE LOADER RAN %s" % name)
    return h


def create_mutex(p, t):
    name = p.wstr(p.arg(2)) if p.arg(2) else None
    t.error = 0
    m = p.unit.named.get(name) if name else None
    if m and any(o is m for o in p.unit.objects.values()):
        t.error = 183
    else:
        m = Mutex()
        if name:
            p.unit.named[name] = m
    return p.unit.handle(p, m)


def wait_one(p, t):
    if p.arg(0) not in p.unit.objects:
        raise Crash("waited for a handle that is not open: %x" % p.arg(0))
    o, ms = p.unit.objects[p.arg(0)], p.arg(1)

    def ready():
        if isinstance(o, Mutex):
            if o.owner in (None, t) or o.owner.done:
                o.owner, o.count = t, o.count + 1
                return 0
            return None
        return 0 if (o.over if isinstance(o, Process) else o.done) else None
    r = ready()
    return r if r is not None else Wait(ready, ms, 258)


def release(p, t):
    m = p.unit.objects[p.arg(0)]
    if m.owner is not t:
        raise Crash("a mutex given back by a thread that does not have it")
    m.count -= 1
    if not m.count:
        m.owner = None
    return 1


def create_thread(p, t):
    if p.arg(1):
        raise Crash("a thread with a stack size of its own is not known here")
    n = Thread(p, p.arg(2), (p.arg(3),), "thread %x" % ((p.arg(2) & ~1) - p.base))
    p.threads.append(n)
    if p.arg(5):
        p.w32(p.arg(5), 1000 + n.slot)
    return p.unit.handle(p, n)


def create_process(p, t):
    path, line = p.wstr(p.arg(0)), p.wstr(p.arg(1)) if p.arg(1) else ""
    real = real_path(p, p.arg(0))
    if not os.path.isfile(real.replace("\\", os.sep)):
        return fail(t, 2)
    try:
        q = p.unit.start(path, real, line)
    except NotStarted as e:
        p.unit.say(p, str(e))
        return fail(t, e.code)
    p.w32(p.arg(9), p.unit.handle(p, q), p.unit.handle(p, q.threads[0]), 7, 8)
    return 1


def mapping(p, t):
    name, size = p.wstr(p.arg(5)), (p.arg(4) + 0xFFF) & ~0xFFF
    t.error = 183 if name in p.unit.shared else 0
    if name not in p.unit.shared:
        raw = ctypes.create_string_buffer(size + 0x1000)
        p.unit.shared[name] = raw, (ctypes.addressof(raw) + 0xFFF) & ~0xFFF, size, SHARED + 0x10000 * len(p.unit.shared)
    return p.unit.handle(p, ("map", name))


def view(p, t):
    name = p.unit.objects[p.arg(0)][1]
    _, at, size, where = p.unit.shared[name]
    if name not in p.statics:
        p.uc.mem_map_ptr(where, size, 3, ctypes.c_void_p(at))
        p.statics[name] = where
    return where


def system_time(p, t):
    n = time.gmtime()
    p.uc.mem_write(p.arg(0), struct.pack("<8H", n.tm_year, n.tm_mon, (n.tm_wday + 1) % 7, n.tm_mday, n.tm_hour, n.tm_min, n.tm_sec, 0))


def to_wide(p, t):
    n = struct.unpack("<i", struct.pack("<I", p.arg(3)))[0]
    b = (bytes(p.uc.mem_read(p.arg(2), n)) if n >= 0 else p.cstr(p.arg(2)).encode("latin-1") + b"\0").decode("utf-8", "replace").encode("utf-16le")
    if p.arg(5):
        if len(b) // 2 > p.arg(5):
            return fail(t, 122)
        p.uc.mem_write(p.arg(4), b)
    return len(b) // 2


def to_utf8(p, t):
    n = struct.unpack("<i", struct.pack("<I", p.arg(3)))[0]
    b = (p.wstr(p.arg(2), n) if n >= 0 else p.wstr(p.arg(2)) + "\0").encode("utf-8", "replace")
    if p.arg(5):
        if len(b) > p.arg(5):
            return fail(t, 122)
        p.uc.mem_write(p.arg(4), b)
    return len(b)


def printf(p, t):
    f, k, out, i = p.wstr(p.arg(1)), 2, "", 0
    while i < len(f):
        if f[i] != "%":
            out, i = out + f[i], i + 1
            continue
        j = i + 1
        while f[j] in "0123456789l":
            j += 1
        v, spec, k = p.arg(k), f[i + 1:j].replace("l", ""), k + 1
        out += p.wstr(v) if f[j] == "s" else ("%" + spec + f[j]) % v if f[j] in "xX" else ("%" + spec + "d") % (v - (1 << 32) if f[j] == "d" and v >> 31 else v)
        i = j + 1
    if len(out) > 1023:
        raise Crash("wsprintfW with more than 1024 characters")
    p.uc.mem_write(p.arg(0), out.encode("utf-16le") + b"\0\0")
    return len(out)


def end_process(p, t):
    if p.arg(0) != 66:
        raise Crash("TerminateProcess of something else than itself")
    p.over = True


def late_function(p, t):
    if p.arg(1) < 0x10000:
        raise Crash("a function asked for by its number: nobody has seen what a unit does then")
    name = p.wstr(p.arg(1))
    return p.stub(name) if name in p.unit.known and name in p.unit.has[p.unit.loaded[p.arg(0)]] else fail(t, 127)


def device(p, t):
    if p.unit.objects.get(p.arg(0)) != "SYS1" or p.arg(1) != 0xF6000011:
        return fail(t, 87)
    b = open(os.path.join(p.unit.root, "board")).read()
    info = [0] * 58 + [int(b[0]), int(b[2:].strip(), 0)]
    p.w32(p.arg(4), *info)
    p.w32(p.arg(6), 240)
    return 1


def restart(p, t):
    if p.arg(0) != 0x101003C:                                               # IOCTL_HAL_REBOOT
        return fail(t, 87)
    print("the unit was told to restart", flush=True)                       # it goes on here, for the test to look around
    return 1


def random_bytes(p, t):
    p.uc.mem_write(p.arg(1), os.urandom(p.arg(0)))
    return 1


# ---- the network -------------------------------------------------------------------------------

def sock(p, h):
    if not isinstance(p.unit.objects.get(h), socket.socket):
        raise Crash("a socket used that is not open: %x" % h)
    return p.unit.objects[h]


def sock_fail(p, code):
    p.sock_error = code
    return INVALID


def winerror(e):
    return e.winerror if os.name == "nt" else sock_error(e.errno)


def address(p, a):
    f, port, ip = struct.unpack("<H2s4s", p.uc.mem_read(a, 8))
    return socket.inet_ntoa(ip), struct.unpack(">H", port)[0]


def new_socket(p, t):
    s = socket.socket()
    if os.name != "nt":                                                     # a port that was in use a moment ago can be had on Windows as it is
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setblocking(False)
    return p.unit.handle(p, s)


def connect(p, t):
    s, (ip, port) = sock(p, p.arg(0)), address(p, p.arg(1))
    if ip != "127.0.0.1":
        if not p.unit.web or port != 443:
            return sock_fail(p, 10065)
        ip, port = "127.0.0.1", p.unit.web
    e = s.connect_ex((ip, port))
    return 0 if not e else sock_fail(p, sock_error(e))


def bind(p, t):
    ip, port = address(p, p.arg(1))
    try:
        sock(p, p.arg(0)).bind((ip, p.unit.port if port == 47110 else port))
    except OSError as e:
        return sock_fail(p, winerror(e))
    return 0


def accept(p, t):
    def ready():
        try:
            c, _ = sock(p, h).accept()
        except BlockingIOError:
            return None
        except OSError as e:
            return sock_fail(p, winerror(e))
        c.setblocking(False)
        return p.unit.handle(p, c)
    h = p.arg(0)
    return Wait(ready)


def other_port(s):
    try:
        return s.getpeername()[1]
    except OSError:                                                         # a Mac does not know it any more once the other side is gone
        return 0


def receive(p, t):
    h, at, n = p.arg(0), p.arg(1), p.arg(2)

    def ready():
        try:
            b = sock(p, h).recv(min(n, 4096) if p.unit.slow else n)
        except BlockingIOError:
            return None
        except OSError as e:
            return sock_fail(p, winerror(e))
        p.uc.mem_write(at, b) if b else None
        return len(b)
    if p.unit.slow and (n > 1000 or other_port(sock(p, h)) == p.unit.web):
        end = time.monotonic() + 0.02
        return Wait(lambda: ready() if time.monotonic() > end else None)
    r = ready()
    return Wait(ready) if r is None else r


def send(p, t):
    h, b = p.arg(0), bytes(p.uc.mem_read(p.arg(1), p.arg(2)))

    def ready():
        try:
            return sock(p, h).send(b)
        except BlockingIOError:
            return None
        except OSError as e:
            return sock_fail(p, winerror(e))
    r = ready()
    return Wait(ready) if r is None else r


def close_socket(p, t):
    s = sock(p, p.arg(0))
    p.sock_errors.pop(s, None)
    s.close()
    p.unit.objects.pop(p.arg(0))


def select_(p, t):
    sets, tv = [p.arg(i) for i in (1, 2, 3)], p.arg(4)
    ms = FOREVER if not tv else self_ms(p.u32(tv), p.u32(tv + 4))
    want = [[p.u32(s + 4 + 4 * i) for i in range(p.u32(s))] if s else [] for s in sets]

    def ready():
        got = select.select(*[[sock(p, h) for h in w] for w in want], 0)
        if os.name != "nt":                                                 # Windows has a connection that failed in the third set, others in the second
            for s in list(got[1]):
                e = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)        # it can be asked for only once
                if e:
                    p.sock_errors[s] = e
                    got[1].remove(s)
                    got[2].append(s)
        if not any(got):
            return None
        for s, w, g in zip(sets, want, got):
            if s:
                hs = [h for h in w if sock(p, h) in g]
                p.w32(s, len(hs), *hs)
        return sum(map(len, got))
    r = ready()
    return r if r is not None else Wait(ready, ms, 0)


def self_ms(s, us):
    return s * 1000 + us // 1000


def sock_option(p, t):
    s = sock(p, p.arg(0))
    p.w32(p.arg(3), sock_error(p.sock_errors.pop(s, 0) or s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)))
    return 0


def by_name(p, t):
    host = p.cstr(p.arg(0)).lower()
    if host != "localhost" and (not p.unit.web or "." not in host):
        p.sock_error = 11001
        return 0
    ip = b"\x7f\0\0\1" if host == "localhost" else bytes([10, 9, 0, 1 + sorted(p.unit.hosts | {host}).index(host) % 250])
    p.unit.hosts.add(host)
    a = p.statics.get("hostent") or p.alloc(64)
    p.statics["hostent"] = a
    p.uc.mem_write(a, struct.pack("<IIHHI", 0, 0, 2, 4, a + 16) + struct.pack("<II", a + 32, 0) + b"\0" * 8 + ip)
    return a


# ---- Qt and the HMI ------------------------------------------------------------------------------

def nstring(p, t):
    p.w32(p.arg(0), p.text(p.wstr(p.arg(1))), 0)
    return p.arg(0)


def programs(p, t):
    """toolhelp.dll: what runs in the unit, and what a test has put into its file "running" """
    path = os.path.join(p.unit.root, "running")
    extra = open(path).read().split() if os.path.exists(path) else []
    if p.arg(0) != 0x40000002:
        return fail(t, 87)
    return p.unit.handle(p, ["programs"] + ["NK.EXE"] + (["VehicleFunction.exe"] if car_light(p)[2] != "gone" else []) + [x.name for x in p.unit.processes] + extra)


def next_program(p, t):
    names, at = p.unit.objects.get(p.arg(0)), p.arg(1)
    if not isinstance(names, list) or names[0] != "programs" or p.u32(at) != 564 or len(names) < 2:
        return fail(t, 18)
    p.uc.mem_write(at + 4, bytes(560))
    p.w32(at + 8, 0xCA0016 if names[1] == "VehicleFunction.exe" else 0xCA0000 + 64 * len(names))
    p.uc.mem_write(at + 36, names.pop(1).encode("utf-16-le"))
    return 1


def no_programs(p, t):
    return 1 if p.unit.objects.pop(p.arg(0), None) else fail(t, 6)


def arbiter(p, t, line):
    """the unit's app manager; a test plays it with a file, as for the service made for the PC (core/platform/unit_pc.c)"""
    path = os.path.join(p.unit.root, "arbiter")
    if not os.path.exists(path):
        return -1

    def ready():
        try:
            open(path, "w").write(line)
            return 0
        except OSError:
            return None
    return Wait(ready, 2000, -1)


def stream_control(p, t):
    """the network framework: started, it reports on a thread of its own that the host is registered"""
    if p.arg(1) == 0:
        cb = p.statics["callback"]
        p.threads.append(Thread(p, p.u32(p.u32(cb) + 8), (cb, 0, 0, 0), "callback"))
    return 1


def set_callback(p, t):
    p.statics["callback"] = p.arg(1)
    return 1


def stream_connection(p, t):
    a = p.arg(1)
    host = bytes(p.uc.mem_read(p.u32(a), p.u32(a + 4))).decode("latin-1")
    if not re.fullmatch(r"https://[A-Za-z0-9._-]+:\d+/", host):
        raise Crash("the unit's network framework was given a name that is none: %r" % host[:200])
    p.unit.registered.append(host)
    return 1


def qt_exec(p, t):
    p.qt["order"].append("exec")
    t.inside = "exec"
    return Wait(lambda: None)


def qt_string(p, t):
    p.w32(p.arg(0), p.text(p.wstr(p.arg(1), p.arg(2))))
    return p.arg(0)


def qt_copy(p, t):
    p.w32(p.arg(0), p.u32(p.arg(1)))
    return p.arg(0)


def qt_source(p, t):
    p.qt["sources"].append(p.wstr(p.u32(p.arg(1))))
    p.qt["order"].append("source")


def qt_root(p, t):
    return 0 if p.unit.no_qml and p.qt["sources"][-1].endswith("main.qml") else 0x7000F000


def qt_property(p, t):
    p.qt["props"][p.cstr(p.arg(1))] = p.u32(p.arg(2))
    return 1


def qt_manager(p, t):
    return 0x7000F800 if p.arg(0) == 0x7000F000 else 0                      # that of the engine


def qt_access(p, t):
    """QNetworkAccessManager::networkAccessible: -1 is what Qt says while it does not know, a test sets 0 for switched off"""
    return p.qt["access"] & 0xFFFFFFFF if p.arg(0) == 0x7000F800 else fail(t, 87)


def qt_set_access(p, t):
    p.qt["access"] = p.arg(1) if p.arg(0) == 0x7000F800 else p.qt["access"]
    return 0


def qt_variant(p, t):
    p.w32(p.arg(0), p.arg(1))
    return p.arg(0)


def qt_connect(p, t):
    p.qt["links"][p.cstr(p.arg(2))[1:]] = p.arg(3), p.cstr(p.u32(p.uc.reg_read(SP)))[1:]
    p.w32(p.arg(0), 1)
    return p.arg(0)


def qt_timer(p, t):
    n = len(p.qt["timers"]) + 1
    p.qt["timers"][n] = [p.arg(1) / 1000, time.monotonic() + p.arg(1) / 1000, p.arg(0)]
    return n


def qt_no_timer(p, t):
    if p.qt["timers"].get(p.arg(1)):
        p.qt["timers"][p.arg(1)] = None


def qt_window(p, t):
    p.qt["told"].append("show" if p.names[(p.uc.reg_read(PC) - STUBS) // 4].startswith("?show") else "hide")


def ivi_place(p, t):
    p.w32(p.arg(1), *p.unit.layout)
    return p.arg(1)


def ivi_start(p, t):
    p.w32(p.arg(1), 0, 3, 2, 0)
    return p.arg(1)


def ivi_tile(p, t):
    p.qt["tile"] = p.wstr(p.u32(p.arg(1))), p.wstr(p.u32(p.arg(3)))


def ivi_notice(p, t):
    m, q = p.arg(1), lambda i: p.wstr(p.u32(m + i))
    w = p.uc.mem_read(m, 68)
    p.qt["notices"].append({"id": w[0], "numbers": (w[1],) + struct.unpack_from("<5i", w, 4) + (w[48],) + struct.unpack_from("<2i", w, 52) + (w[60],), "title": q(36), "text": q(40), "picture": q(64), "rest": q(24) + q(28) + q(32) + q(44)})


def ivi_told(p, t):
    n = p.names[(p.uc.reg_read(PC) - STUBS) // 4]
    p.qt["told"].append("%s %d" % (n[1:n.index("@")], p.arg(1)))


def app_object(p, t):
    p.qt["order"].append("app " + " ".join(p.cstr(p.u32(p.arg(2) + 4 * i)) for i in range(1, p.u32(p.arg(1)))))
    return p.arg(0)


def this(p, t):
    return p.arg(0)


def nothing(p, t):
    return 0


def yes(p, t):
    return 1


def fill(*at):
    """a function of the unit that writes these numbers into the structure it is given"""
    def f(p, t):
        for offset, v in at:
            p.w32(p.arg(0) + offset, v)
        return 1
    return f


CAR = ["VehicleType", "Engine", "PropulsionType", "Gearbox", "IHULevel", "RadioAmpAndSpeakerSystem", "SteeringWheelPosition", "CombinedInstrument", "HeadUpDisplay", "TelematicModule"]


def car_setting(p, t):
    n = p.names[(p.uc.reg_read(PC) - STUBS) // 4]
    return 0x5500 + 21 + CAR.index(n[4:n.index("@")])               # only the low byte is the value


def car_vin(p, t):
    p.vin = p.alloc(32)
    p.uc.mem_write(p.vin, b"YV1ZZTESTKT123456")
    return p.vin


def car_vin_gone(p, t):
    if not hasattr(p, "vin"):                                       # the screen's program asks for something else
        return p.arg(0)
    p.unit.say(p, "the VIN was wiped" if bytes(p.uc.mem_read(p.vin, 17)) == bytes(17) else "THE VIN IS STILL THERE")
    return p.arg(0)


SETTINGS = {"3.0": (0x7F2E8, 0x12720, 0xDBFDC, 0xB1000), "3.2": (0x80FF0, 0x129E4, 0xDE144, 0xA4000)}   # the unit's settings program: two functions, a word of its data, the end of its code


def car_light(p):
    """the file "mood" of the made-up unit: how the light gets its colour, the colour, and what is wrong with the settings program"""
    path = os.path.join(p.unit.root, "mood")
    said = open(path).read().split() if os.path.exists(path) else ["0"]
    return said + ["0", "0", ""][len(said):]


def open_process(p, t):
    if p.arg(2) != 0xCA0016 or car_light(p)[2] == "closed":
        return fail(t, 5)
    return p.unit.handle(p, "settings program")


def read_process(p, t):
    """the words that the unit's settings program has at these places, in the 3.0 and the 3.2; everywhere else zeros, or nothing at all"""
    assert p.unit.objects.get(p.arg(0)) == "settings program", "read from something that is not open"
    how, colour, wrong = car_light(p)
    if wrong == "hang":
        return Wait(lambda: None)
    if wrong == "crash":
        raise Crash("the unit's function ends the program")
    give, lists, word, end = SETTINGS[p.unit.ihu]
    call = lambda at, to: 0xEB000000 | (to - at - 8 >> 2) & 0xFFFFFF
    there = {give + 4 * i: w for i, w in enumerate((0xE52DE004, 0xE24DD004, call(give + 8, lists), 0xE3A0209E, 0xE28D1000, call(give + 20, 0x15000), 0xE59D0000, 0xE28DD004, 0xE49DF004))}
    there.update({lists + 4 * i: w for i, w in enumerate((0xE1A0C00D, 0xE92D5810, 0xE28DB010, 0xE24DD004, 0xE59F4050, 0xE5940000, 0xE3500000))})
    there.update({lists + 0x68: word, word: 0 if wrong == "early" else 0x2A0040, 0x2A0040 + 4 * 16: int(how), 0x2A0040 + 4 * 158: int(colour)})
    if wrong == "other":
        there[give + 12] += 1
    if wrong == "unlike":
        there[lists + 20] += 1
    at, n = p.arg(1), p.arg(3)
    if not (0x11000 <= at and at + n <= end or at in there and n == 4) or wrong == "unread" and at >= 0x2A0040:
        p.w32(p.arg(4), 0)
        return fail(t, 299)
    p.uc.mem_write(p.arg(2), b"".join(struct.pack("<I", there.get(at + i, 0)) for i in range(0, n, 4)))
    p.w32(p.arg(4), n)
    return 1


CALLS = {
    "GetSystemInfo": fill((20, 4), (32, 0x0002000F)), "GlobalMemoryStatus": fill((8, 1024 << 20), (12, 500 << 20)), "GetVersionExW": fill((4, 7), (8, 0), (12, 2864)),
    "IsProcessorFeaturePresent": lambda p, t: p.arg(0) in (0x80000001, 0x8000001B),
    "LocalAlloc": lambda p, t: p.alloc(p.arg(1), b"\0" if p.arg(0) & 0x40 else b"\xCD"), "LocalFree": lambda p, t: p.give_back(p.arg(0)), "GetTickCount": lambda p, t: p.unit.ticks(),
    "GetLastError": lambda p, t: t.error, "OutputDebugStringW": lambda p, t: p.unit.say(p, p.wstr(p.arg(0)).rstrip()), "GetModuleFileNameW": module_name, "Sleep": lambda p, t: Wait(lambda: None, p.arg(0)),
    "CreateFileW": create_file, "ReadFile": read_file, "WriteFile": write_file, "GetFileSize": file_size, "SetFilePointer": lambda p, t: k32.SetFilePointer(p.arg(0), ctypes.c_long(p.arg(1)), None, p.arg(3)),
    "FlushFileBuffers": lambda p, t: last(t, k32.FlushFileBuffers(p.arg(0))), "CloseHandle": close, "FindClose": close, "FindFirstFileW": find_first, "FindNextFileW": find_next,
    "DeleteFileW": lambda p, t: last(t, k32.DeleteFileW(p.unit.root + p.wstr(p.arg(0)))), "CreateDirectoryW": lambda p, t: last(t, k32.CreateDirectoryW(p.unit.root + p.wstr(p.arg(0)), None)),
    "RemoveDirectoryW": lambda p, t: last(t, k32.RemoveDirectoryW(p.unit.root + p.wstr(p.arg(0)))), "MoveFileW": lambda p, t: last(t, k32.MoveFileW(p.unit.root + p.wstr(p.arg(0)), p.unit.root + p.wstr(p.arg(1)))),
    "GetFileAttributesW": lambda p, t: k32.GetFileAttributesW(real_path(p, p.arg(0))), "GetDiskFreeSpaceExW": lambda p, t: [p.w32(p.arg(i), 0, 1) for i in (1, 2, 3)] and 1,
    "CreateMutexW": create_mutex, "ReleaseMutex": release, "WaitForSingleObject": wait_one, "CreateThread": create_thread, "CreateProcessW": create_process, "TerminateProcess": end_process,
    "CreateFileMappingW": mapping, "MapViewOfFile": view, "GetSystemTime": system_time, "MultiByteToWideChar": to_wide, "WideCharToMultiByte": to_utf8, "wsprintfW": printf,
    "LoadLibraryW": load_library, "GetProcAddressW": late_function, "DeviceIoControl": device, "CeGenRandom": random_bytes, "KernelIoControl": restart,
    "WSAStartup": nothing, "WSAGetLastError": lambda p, t: p.sock_error, "socket": new_socket, "connect": connect, "bind": bind, "listen": lambda p, t: sock(p, p.arg(0)).listen(p.arg(1)), "accept": accept,
    "send": send, "recv": receive, "closesocket": close_socket, "select": select_, "ioctlsocket": nothing, "getsockopt": sock_option, "gethostbyname": by_name,
    "FwpmEngineOpen0": lambda p, t: p.w32(p.arg(4), 77), "FwpmEngineClose0": nothing, "FwpmSubLayerAdd0": nothing, "FwpmFilterAdd0": nothing,
    "OpenProcess": open_process, "ReadProcessMemory": read_process, "CreateToolhelp32Snapshot": programs, "Process32First": next_program, "Process32Next": next_program, "CloseToolhelp32Snapshot": no_programs,
    "??0NString@@QAA@PB_W@Z": nstring, "??0QVariant@@QAA@H@Z": qt_variant}
STARTS = [
    ("?GetVINCurrent@", car_vin), ("??1APS_UserDataSetting@", car_vin_gone), *(("?Get%s@APS_" % n, car_setting) for n in CAR),
    ("?NotifyInstall@", lambda p, t: arbiter(p, t, "%d %s %s" % (p.arg(0), p.wstr(p.u32(p.arg(1))), p.wstr(p.u32(p.arg(1) + 8)) if p.u32(p.arg(1) + 8) else ""))),
    ("?RequestActivateQtApplication@", lambda p, t: arbiter(p, t, "3 %s -" % p.wstr(p.u32(p.arg(0))))), ("?GetInstance@", yes), ("??_FIPI_", this), ("?GetQexecId@", lambda p, t: 4),
    ("?SetOnEventCallback@", set_callback), ("?SetOffEventCallback@", yes), ("?RequestStreamConnection@", stream_connection), ("?RequestStreamControl@", stream_control),
    ("??0QCoreApplication", app_object), ("??0QGuiApplication", app_object), ("?exec@", qt_exec), ("?fromWCharArray@", qt_string), ("?fromLocalFile@", qt_copy), ("?setSource@", qt_source), ("?rootObject@", qt_root),
    ("?setNetworkAccessible@", qt_set_access), ("?setProperty@", qt_property), ("?connect@", qt_connect), ("?startTimer@", qt_timer), ("?killTimer@", qt_no_timer), ("?show@QWindow", qt_window), ("?hide@QWindow", qt_window), ("?utf16@", lambda p, t: p.u32(p.arg(0))),
    ("??0QIVI", lambda p, t: p.qt["order"].append("hmi") or p.arg(0)), ("?getWidgetAttribute@", ivi_place), ("?requestGetStartUp", ivi_start), ("?registerAppDescriptions@", ivi_tile), ("?report", ivi_told), ("?requestNotificationMessage@", ivi_notice), ("?request", ivi_told),
    ("?qt_metacall@QObject", lambda p, t: p.arg(2)), ("?engine@", lambda p, t: 0x7000F000), ("?networkAccessManager@", qt_manager), ("?networkAccessible@", qt_access), ("?requestedFormat@", this), ("??0", this), ("??1", this), ("?resize@QWindow", nothing), ("?requestActivate@QWindow", nothing), ("?q", nothing), ("?set", nothing), ("?add", nothing), ("?event", nothing)]


class Unit:
    def __init__(self, ihu, root, port=47110, web=0, slow=False, no_qml=False, quiet=False):
        self.ihu, self.root, self.port, self.web, self.slow, self.no_qml, self.quiet = ihu, os.path.abspath(root), port, web, slow, no_qml, quiet
        self.processes, self.current, self.objects, self.files, self.named, self.shared = [], None, {}, set(), {}, {}
        self.next, self.calls, self.log, self.registered, self.hosts, self.turns, self.t0 = 0x40000001, 0, [], [], set(), 0, time.monotonic() - 400
        self.layout, self.crash, self.slice = (8, 320, 748, 576, 8, 499, 3), None, None
        self.known, self.dlls, self.has, self.loaded, self.strange = set(), set(), {}, {}, set()       # strange: those that only a test has put there
        for path in (os.path.join(HERE, "ihu", "on-both-units.txt"), os.path.join(self.root, "exports")):
            for line in open(path, encoding="utf-8") if os.path.exists(path) else ():
                if line.startswith("@dll"):
                    dll = line.split()[1].lower()
                    self.strange |= {dll} if path.endswith("exports") and dll not in self.dlls else set()
                    self.dlls.add(dll)
                    has = self.has.setdefault(dll, set())
                elif line.strip() and not line.startswith("# "):            # "#5" is a function that has only a number
                    self.known.add(line.strip())
                    has.add(line.strip())
        threading.Thread(target=self.clock, daemon=True).start()

    def clock(self):
        """ends a turn that takes long, as the unit's kernel does, wherever the program is"""
        while True:
            time.sleep(0.01)
            s = self.slice
            if s and time.monotonic() - s[1] > 0.03:
                s[0].emu_stop()

    def ticks(self):
        return int((time.monotonic() - self.t0) * 1000 * Wait.fast) & INVALID

    def say(self, p, line):
        self.log.append(line)
        if not self.quiet:
            print("%s: %s" % (p.name, line), flush=True)

    def file(self, path):
        """where a file of the unit is on this PC"""
        return self.root + path.replace("\\", os.sep)

    def handle(self, p, o):
        self.objects[self.next] = o
        p.handles[self.next] = 1
        self.next += 4
        return self.next - 4

    def start(self, path, real, cmdline):
        p = Process(self, path, real, cmdline)
        self.processes.append(p)
        return p

    def open_store(self, cmdline='0x000000c1 0x00000004 "" ""'):
        return self.start(STORE + "SPAppstore.exe", os.path.join(HERE, "build", "pkg", "SPAppstore.exe"), cmdline)

    def give(self, p, t):
        """one turn for a thread; False: it still waits"""
        uc = p.uc
        if t.wait:
            w = t.wait
            self.current = t
            r = w.try_()
            if r is None and w.end is not None and time.monotonic() >= w.end:
                r = w.late
            if r is None and t.inside == "exec":
                return self.event(p, t)
            if r is None:
                return False
            t.wait = None
            t.regs[R[0]] = r & INVALID
        self.current = t
        if t.new:
            t.new = False
        else:
            uc.context_restore(t.context)
        for reg, v in t.regs.items():
            if reg != PC:
                uc.reg_write(reg, v)
        at, t.regs = t.regs[PC], {}
        t.returned, t.back, t.fault, t.answered = False, False, None, 0
        self.slice = uc, time.monotonic()
        try:
            uc.emu_start(at, 0)
            n = 0
            while not (t.returned or t.back or t.fault or t.wait) and uc.reg_read(CPSR) & 0x0600FC00 and n < 8:       # never in the middle of an IT block
                uc.emu_start(uc.reg_read(PC) | 1, 0, count=1)
                n += 1
        except UcError as e:
            t.fault = str(e)
        self.slice = None
        if t.fault:
            self.crash = "CRASH on the IHU %s in %s, %s: %s\n  %s" % (self.ihu, p.name, t.name, t.fault, p.where())
            print(self.crash, flush=True)
            raise Crash(self.crash)
        t.context = uc.context_save()
        if t.answered:                                                      # in a stand-in that is done: go on where it was called from
            t.regs = {PC: uc.reg_read(LR)}
        elif t.back:
            self.back(p, t)
        else:                                                               # anywhere else
            t.regs = {PC: uc.reg_read(PC) | (uc.reg_read(CPSR) >> 5 & 1)}
        self.turns += 1
        return True

    def back(self, p, t):
        if t.inside:                                                        # out of an event, into the loop again
            t.inside, t.wait = "exec", Wait(lambda: None)
            return
        p.stack_peak[t.name] = max(p.stack_peak.get(t.name, 0), t.used())
        t.done = True
        p.threads.remove(t)
        p.stacks.append(t.slot)
        if t.name == "main":
            p.over = True

    def event(self, p, t):
        """the event loop: the next timer that is due"""
        now = time.monotonic()
        for n, timer in p.qt["timers"].items():
            if timer and timer[1] <= now:
                timer[1] = now + timer[0]
                self.call(p, t, p.u32(p.u32(timer[2]) + 4 * 6), timer[2], 0x7000F000)        # timerEvent is number 6 in QObject's table
                return True
        return False

    def call(self, p, t, fn, *args):
        t.inside, t.wait = "event", None
        t.regs = dict(zip(R, args))
        t.regs.update({SP: t.top - 0x4000, LR: BACK | 1, PC: fn})

    def emit(self, p, signal):
        """a signal of Qt or the HMI, through the program's own table of slots"""
        t = p.threads[0]
        self.run(until=lambda: t.inside == "exec")
        receiver, slot = p.qt["links"][signal]
        names = {"onWill()": 0, "onDid()": 1, "onFrame()": 2, "onFull()": 3, "onGesture()": 4, "onSwitch()": 5}
        a = p.alloc(16)
        self.call(p, t, p.u32(p.u32(receiver) + 8), receiver, 0, names[slot], a)
        self.run(until=lambda: t.inside == "exec")

    def run(self, seconds=None, until=None):
        end = seconds and time.monotonic() + seconds
        while (not end or time.monotonic() < end) and not (until and until()) and self.processes:
            busy = False
            for p in list(self.processes):
                for t in random.sample(p.threads, len(p.threads)):
                    if not p.over and self.give(p, t):
                        busy = True
                if p.over:
                    self.gone(p)
            if not busy:
                time.sleep(0.002)

    def gone(self, p):
        p.check_all()
        self.processes.remove(p)
        self.measure(p)
        for t in p.threads:
            t.done = True
        for h in p.handles:                                                 # what it had open is closed with it: its files, its mutex
            o = self.objects.pop(h, None)
            if h in self.files:
                self.files.discard(h)
                k32.CloseHandle(h)
            elif isinstance(o, socket.socket):
                o.close()
            elif isinstance(o, tuple) and o[0] == "find":
                k32.FindClose(o[1])

    def end(self, p):
        """it is ended from outside, wherever it is"""
        p.over = True
        self.gone(p)

    def measure(self, p):
        for t in p.threads:
            p.stack_peak[t.name] = max(p.stack_peak.get(t.name, 0), t.used())
        return {"program": p.name, "stack": p.stack, "stacks": p.stack_peak, "memory": p.peak}


def main():
    a = sys.argv[1:]
    get = lambda n, d: int(a[a.index(n) + 1]) if n in a else d
    root = a[a.index("--root") + 1]
    os.makedirs(os.path.join(root, "Windows"), exist_ok=True)
    u = Unit(a[0], root, get("--port", 47110), get("--web", 0), "--slow" in a)
    boot = "--boot" in a                                    # the unit has just started, and starts the service by itself: there is no screen
    if boot:
        Wait.fast = 10
        u.t0 = time.monotonic() - 70 / Wait.fast
    screen = u.open_store() if not boot else u.start(STORE + "SPAppstoreService.exe", os.path.join(HERE, "build", "pkg", "SPAppstoreService.exe"), '0x000000c1 0x00000004 "" ""')
    out, crashed = os.path.join(os.path.dirname(u.root), "emulator.json"), 0
    try:
        while u.processes:
            u.run(1)
            if not boot and "show" in screen.qt["told"] and "drawn" not in screen.qt["told"]:
                screen.qt["told"].append("drawn")
                u.emit(screen, "frameSwapped()")
            for p in u.processes:
                p.check_all()
            seen = [u.measure(p) for p in u.processes]
            old = json.load(open(out)) if os.path.exists(out) else {}
            for m in seen:
                o = old.setdefault(m["program"], {"stack": m["stack"], "stacks": {}, "memory": 0})
                o["memory"] = max(o["memory"], m["memory"])
                for k, v in m["stacks"].items():
                    o["stacks"][k] = max(v, o["stacks"].get(k, 0))
            open(out + ".new", "w").write(json.dumps(old))
            os.replace(out + ".new", out)
    except Crash as e:
        if not u.crash:
            print("CRASH: %s" % e, flush=True)
        open(os.path.join(os.path.dirname(u.root), "crash.txt"), "a").write((u.crash or "CRASH: %s" % e) + "\n")
        crashed = 99
    os._exit(crashed)


if __name__ == "__main__":
    main()
