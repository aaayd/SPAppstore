#!/usr/bin/env python3
"""Starts the programs made for the unit on an emulated Cortex-A9 (IHU 3.0) and Cortex-A15 (IHU 3.2).

  python tests/emulate.py          after python build.py package (or car); takes a few seconds

  needs: pip install "unicorn>=2"

Up to 1.1.2 the programs held instructions that an A9 does not have, and the service ended in its first log line there.
Windows CE is a few stand-ins written here, and Qt does nothing, so this shows that the processor can run the service
up to where it waits for the screen, and that ihu/divide.s divides right. It does not show that a unit accepts the programs."""
import os
import random
import struct
import sys

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, UC_MODE_THUMB, Uc, UcError
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CPUS = {"Cortex-A9": UC_CPU_ARM_CORTEX_A9, "Cortex-A15": UC_CPU_ARM_CORTEX_A15}
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
HEAP, STACK, STUBS, END = 0x20000000, 0x60000000, 0x70000000, 0x7000FFF0
results = []


def check(what, ok, more=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok   " if ok else "FAIL ", what, "" if ok else "\n      " + str(more)))


def start(path, cpu, cmdline):
    """runs a program from its entry until it listens or ends -> (what it logged, what stopped it)"""
    exe = open(path, "rb").read()
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.ctl_set_cpu_model(CPUS[cpu])
    uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)     # the floating-point unit is on
    uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
    u32 = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]
    text = lambda s: s.encode("utf-16-le") + b"\0\0"
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    opt = pe + 24
    entry, base, size, imports = (struct.unpack_from("<I", exe, opt + o)[0] for o in (16, 28, 56, 104))
    for at, n in ((base, (size + 0xFFF) & ~0xFFF), (HEAP, 0x4000000), (STACK, 0x400000), (STUBS, 0x10000)):
        uc.mem_map(at, n)
    for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
        vs, va, rs, ro = struct.unpack_from("<4I", exe, opt + struct.unpack_from("<H", exe, pe + 20)[0] + 40 * i + 8)
        uc.mem_write(base + va, exe[ro:ro + min(rs, vs)])
    names, at = [], base + imports
    while u32(at + 12):
        k, ilt, iat = 0, base + (u32(at) or u32(at + 16)), base + u32(at + 16)
        while u32(ilt + 4 * k):
            v = u32(ilt + 4 * k)
            stub = STUBS + 4 * len(names)
            names.append("#%d" % (v & 0xFFFF) if v >> 31 else bytes(uc.mem_read(base + v + 2, 96)).split(b"\0")[0].decode())
            uc.mem_write(stub, b"\x70\x47\x00\xbf")               # bx lr
            uc.mem_write(iat + 4 * k, struct.pack("<I", stub | 1))
            k += 1
        at += 20
    state = {"heap": HEAP, "ticks": 10000, "stopped": "it returned"}
    log = []

    def called(uc, address, size, _):
        name = names[(address - STUBS) // 4] if address < STUBS + 4 * len(names) else ""
        a, ret = [uc.reg_read(r) for r in R], 0
        if name == "LocalAlloc":
            ret = state["heap"]
            state["heap"] += (a[1] + 15) & ~15
        elif name == "GetModuleFileNameW":
            own = "\\HDD3\\Qt\\0x000000C1\\app\\" + os.path.basename(path)
            uc.mem_write(a[1], text(own))
            ret = len(own)
        elif name == "GetTickCount":
            state["ticks"] += 7
            ret = state["ticks"]
        elif name in ("CreateMutexW", "CreateEventW"):
            ret = 50
        elif name in ("CreateFileW", "GetFileAttributesW"):       # no file is there
            ret = 0xFFFFFFFF
        elif name == "OutputDebugStringW":
            log.append(bytes(uc.mem_read(a[0], 1200)).decode("utf-16-le", "replace").split("\0")[0].strip())
            if "listening on" in log[-1]:
                state["stopped"] = "listening"
                uc.emu_stop()
        elif name == "Sleep":
            state["ticks"] += a[0]
        elif name == "TerminateProcess":
            state["stopped"] = name
            uc.emu_stop()
        uc.reg_write(R[0], ret)
    uc.hook_add(UC_HOOK_CODE, called, begin=STUBS, end=STUBS + 0xFFFF)
    uc.mem_write(STACK + 0x380000, text(cmdline))
    uc.reg_write(R[2], STACK + 0x380000)
    uc.reg_write(UC_ARM_REG_SP, STACK + 0x300000)
    uc.reg_write(UC_ARM_REG_LR, END)
    try:
        uc.emu_start(base + entry, END, count=200000000)
    except UcError as e:
        state["stopped"] = "%s at %x" % (e, uc.reg_read(UC_ARM_REG_PC) - base)
    return log, state["stopped"]


def lacks_division():
    """the check of the check: an emulated A9 must refuse udiv, an A15 take it"""
    took = {}
    for cpu, model in CPUS.items():
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.ctl_set_cpu_model(model)
        uc.mem_map(0x10000, 0x1000)
        uc.mem_write(0x10000, bytes.fromhex("b0fbf1f0"))          # udiv r0, r0, r1
        uc.reg_write(R[0], 42)
        uc.reg_write(R[1], 6)
        try:
            uc.emu_start(0x10001, 0x10004)
            took[cpu] = uc.reg_read(R[0]) == 7
        except UcError:
            took[cpu] = False
    check("the emulated A9 has no udiv, the A15 has", took == {"Cortex-A9": False, "Cortex-A15": True}, took)


def division():
    """ihu/divide.s against Python, from the object file that goes into every program"""
    obj = open(os.path.join(HERE, "build", "ihu", "lib", "divide_s.o"), "rb").read()
    sections, (symbols, count) = struct.unpack_from("<H", obj, 2)[0], struct.unpack_from("<II", obj, 8)
    for i in range(sections):
        name, _, _, size, at, relocs, _, nrelocs = struct.unpack_from("<8sIIIIIIH", obj, 20 + 40 * i)
        if name.startswith(b".text"):
            code = bytearray(obj[at:at + size])
            break
    where = {}
    for i in range(count):
        e = obj[symbols + 18 * i:symbols + 18 * i + 18]
        name = e[:8].rstrip(b"\0") if e[:4] != b"\0" * 4 else obj[symbols + 18 * count + struct.unpack("<I", e[4:8])[0]:].split(b"\0")[0]
        where[name.decode("latin-1")] = struct.unpack("<I", e[8:12])[0]
    for i in range(nrelocs):                                       # the one call from __rt_sdiv to __rt_udiv
        at = struct.unpack_from("<I", obj, relocs + 10 * i)[0]
        d = (where["__rt_udiv"] - at - 4) >> 1
        s, i1, i2 = d >> 23 & 1, d >> 22 & 1, d >> 21 & 1
        code[at:at + 4] = struct.pack("<HH", 0xF000 | s << 10 | d >> 11 & 0x3FF, 0xD000 | (~(i1 ^ s) & 1) << 13 | (~(i2 ^ s) & 1) << 11 | d & 0x7FF)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
    for at in (0x10000, 0x20000, 0x30000):
        uc.mem_map(at, 0x1000)
    uc.mem_write(0x10000, bytes(code))

    def call(name, a, b):
        for r, v in ((R[0], b), (R[1], a), (UC_ARM_REG_R4, 0x44444444), (UC_ARM_REG_R5, 0x55555555), (UC_ARM_REG_SP, 0x20800), (UC_ARM_REG_LR, 0x30001)):
            uc.reg_write(r, v)
        uc.emu_start(0x10000 + where[name] | 1, 0x30000)
        kept = [uc.reg_read(r) for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP)] == [0x44444444, 0x55555555, 0x20800]
        return (uc.reg_read(R[0]), uc.reg_read(R[1])) if kept else "a register was not kept"
    rnd = random.Random(1)
    edge = [0, 1, 2, 3, 7, 10, 16, 0x7FFFFFFF, 0x80000000, 0x80000001, 0xFFFFFFFE, 0xFFFFFFFF]
    pairs = [(a, b) for a in edge for b in edge[1:]] + [(rnd.getrandbits(rnd.randint(1, 32)), rnd.getrandbits(rnd.randint(1, 32)) or 1) for _ in range(5000)]
    signed = lambda v: v - (1 << 32) if v >> 31 else v
    bad = []
    for a, b in pairs:
        x, y = signed(a), signed(b)
        q = abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1)
        if call("__rt_udiv", a, b) != (a // b, a % b) or call("__rt_sdiv", a, b) != (q & 0xFFFFFFFF, (x - q * y) & 0xFFFFFFFF):
            bad.append((a, b))
    check("divide.s: %d divisions, with and without sign" % (2 * len(pairs)), not bad, bad[:5])


def main():
    svc = os.path.join(HERE, "build", "pkg", "SPAppstoreService.exe")
    if not os.path.isfile(svc):
        sys.exit("build the programs first: python build.py package")
    lacks_division()
    division()
    for cpu in CPUS:
        for who, cmdline in (("by the unit", '0x000000c1 0x00000004 "" ""'), ("by the Store", "")):
            log, stopped = start(svc, cpu, cmdline)
            check("%s: the service started %s runs until it listens" % (cpu, who),
                  stopped == "listening" and "starting (%s)" % who in log[0], (stopped, log))
    print("%d of %d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
