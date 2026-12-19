#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Writes samples.txt: instructions as bytes, each with a state to run from.

    ./gen.py > samples.txt

The list is a function of this file alone: the registers and flags come from the generator below,
which starts from SEED, and never from Python's own.  A line is

    NAME WHAT MODE VENDOR NUMBER WISH SEED RIP FLAGS FSBASE GSBASE UNMAPPED POINTERS GPR,... BYTES  # TEXT

NAME starts with the sample's class.  WHAT is `run` (compare the decoding and one instruction
cycle) or `decode` (the decoding alone).  MODE is 64 or 32 (32-bit code in long mode).  NUMBER
answers the model's `any` requests and WISH its `choice` requests, so 0 0 is the processor's own
behavior and 1 with a NUMBER is the freest that the vendor's profile admits.  SEED fills memory
and the vector registers.  UNMAPPED is the number of the page that faults, and POINTERS of the page
whose 8-byte words are user addresses, for the instructions that jump to what they load.
"""
import sys

SEED = 0x5EED_2026_1218
MASK64 = (1 << 64) - 1


class Rng:
    """splitmix64, written out so that the list does not depend on the Python at hand."""

    def __init__(self, seed):
        self.state = seed & MASK64

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def below(self, n):
        return self.next() % n


RAX, RCX, RDX, RBX, RSP, RBP, RSI, RDI, R8, R9, R10, R11, R12, R13, R14, R15 = range(16)
NAMES64 = "rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split()
# The registers that samples use as addresses hold canonical ones.
POINTERS = [RBX, RSP, RBP, RSI, RDI, R12, R13]
CF, PF, AF, ZF, SF, DF, OF = 0x1, 0x4, 0x10, 0x40, 0x80, 0x400, 0x800
CODE = 0x401000
NO_PAGE = 0xFFFF
# Where the samples that need user addresses in memory find them.
TABLE = 0x7E0000003000


class Mem:
    """A memory operand: base + index * scale + disp, or rip + disp."""

    def __init__(self, base=None, index=None, scale=1, disp=0, rip=False, wide=None):
        self.base, self.index, self.scale, self.disp, self.rip = base, index, scale, disp, rip
        # Forces a 32-bit displacement (True) or the shortest (None).
        self.wide = wide

    def text(self):
        if self.rip:
            return "[rip%+d]" % self.disp
        parts = []
        if self.base is not None:
            parts.append(NAMES64[self.base])
        if self.index is not None:
            parts.append("%s*%d" % (NAMES64[self.index], self.scale))
        if self.disp or not parts:
            parts.append("%#x" % (self.disp & 0xFFFFFFFF) if not parts else "%+d" % self.disp)
        return "[" + "+".join(parts).replace("+-", "-").replace("++", "+") + "]"


def le(value, size):
    return (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")


def modrm(reg, rm):
    """The bytes after the opcode, and the REX bits R, X, B."""
    r = (reg >> 3) & 1
    if isinstance(rm, int):
        return bytes([0xC0 | (reg & 7) << 3 | rm & 7]), (r, 0, (rm >> 3) & 1)
    m = rm
    if m.rip:
        return bytes([(reg & 7) << 3 | 5]) + le(m.disp, 4), (r, 0, 0)
    if m.base is None:
        index = 4 if m.index is None else m.index
        sib = {1: 0, 2: 1, 4: 2, 8: 3}[m.scale] << 6 | (index & 7) << 3 | 5
        return bytes([(reg & 7) << 3 | 4, sib]) + le(m.disp, 4), (r, (index >> 3) & 1, 0)
    if m.wide:
        mod, disp = 2, le(m.disp, 4)
    elif m.disp == 0 and m.base & 7 != 5:
        mod, disp = 0, b""
    elif -128 <= m.disp <= 127:
        mod, disp = 1, le(m.disp, 1)
    else:
        mod, disp = 2, le(m.disp, 4)
    if m.index is None and m.base & 7 != 4:
        return bytes([mod << 6 | (reg & 7) << 3 | m.base & 7]) + disp, (r, 0, (m.base >> 3) & 1)
    index = 4 if m.index is None else m.index
    sib = {1: 0, 2: 1, 4: 2, 8: 3}[m.scale] << 6 | (index & 7) << 3 | m.base & 7
    return (bytes([mod << 6 | (reg & 7) << 3 | 4, sib]) + disp,
            (r, (index >> 3) & 1, (m.base >> 3) & 1))


def ins(op, reg=None, rm=None, size=32, imm=b"", pre=b"", rex=False, opreg=None):
    """Prefixes, REX, opcode, ModRM and immediate.  `size` 16 adds 66 and 64 adds REX.W; `opreg` is
    a register in the low bits of the opcode; `rex` forces a REX prefix, as SPL to DIL need."""
    op = bytes(op)
    r = x = b = 0
    tail = b""
    if rm is not None:
        tail, (r, x, b) = modrm(reg or 0, rm)
    if opreg is not None:
        op = op[:-1] + bytes([op[-1] | opreg & 7])
        b = (opreg >> 3) & 1
    w = 1 if size == 64 else 0
    bits = w << 3 | r << 2 | x << 1 | b
    out = bytes(pre) + (b"\x66" if size == 16 else b"")
    if bits or rex:
        out += bytes([0x40 | bits])
    return out + op + tail + bytes(imm)


def vex(pp, mm, opcode, reg, vvvv, rm, length=0, w=0, imm=b""):
    """A VEX instruction, three bytes of prefix unless two can say it."""
    tail, (r, x, b) = modrm(reg, rm)
    last = (~vvvv & 15) << 3 | length << 2 | pp
    if x == 0 and b == 0 and w == 0 and mm == 1:
        head = bytes([0xC5, (r ^ 1) << 7 | last])
    else:
        head = bytes([0xC4, (r ^ 1) << 7 | (x ^ 1) << 6 | (b ^ 1) << 5 | mm, w << 7 | last])
    return head + bytes([opcode]) + tail + bytes(imm)


def regname(reg, size, rex=False):
    if size == 64:
        return NAMES64[reg]
    if size == 32:
        return ("eax ecx edx ebx esp ebp esi edi".split() + ["r%dd" % i for i in range(8, 16)])[reg]
    if size == 16:
        return ("ax cx dx bx sp bp si di".split() + ["r%dw" % i for i in range(8, 16)])[reg]
    low = "al cl dl bl spl bpl sil dil".split() if rex or reg >= 8 else "al cl dl bl ah ch dh bh".split()
    return (low + ["r%db" % i for i in range(8, 16)])[reg]


def operand(rm, size, rex=False):
    if isinstance(rm, int):
        return regname(rm, size, rex)
    return {8: "byte", 16: "word", 32: "dword", 64: "qword", 128: "xmmword", 256: "ymmword"}[size] \
        + " " + rm.text()


class Samples:
    def __init__(self):
        self.rng = Rng(SEED)
        self.lines = []
        self.names = set()
        self.count = {}

    def state(self, wide):
        gpr = [self.rng.next() for _ in range(16)]
        for r in POINTERS:
            gpr[r] = 0x100000000000 + self.rng.below(0x600000000000) & ~0xF
        if not wide:
            gpr = [v & 0x7FFFFFF0 if i in POINTERS else v & 0xFFFFFFFF for i, v in enumerate(gpr)]
        flags = 0
        for bit in (CF, PF, AF, ZF, SF, OF):
            if self.rng.below(2):
                flags |= bit
        return gpr, flags

    def add(self, cls, text, code, what="run", wide=True, vendor="intel", number=0, wish=0,
            regs=None, flags=None, rip=CODE, fs=None, gs=None, unmapped=NO_PAGE, pointers=NO_PAGE):
        """One sample.  `regs` overrides registers of the generated state and `flags` its flags."""
        gpr, drawn = self.state(wide)
        seed = self.rng.below(251)
        for r, v in (regs or {}).items():
            gpr[r] = v & MASK64
        if flags is None:
            flags = drawn
        self.count[cls] = n = self.count.get(cls, 0) + 1
        name = "%s-%03d" % (cls, n)
        assert name not in self.names and 0 < len(code) <= 24, name
        self.names.add(name)
        base = lambda v: 0x200000000000 + self.rng.below(0x100000000000) & ~0xFFF if v is None else v
        fields = [name, what, "64" if wide else "32", vendor, "%d" % number, "%d" % wish,
                  "%d" % seed, "%#x" % rip, "%#x" % flags, "%#x" % base(fs), "%#x" % base(gs),
                  "%#x" % unmapped, "%#x" % pointers, ",".join("%#x" % v for v in gpr), bytes(code).hex()]
        self.lines.append(" ".join(fields) + "  # " + text)

    def small(self, bound=1 << 16):
        return self.rng.below(bound)


S = Samples()

# The forms of a memory operand, in turn.
MEMS = [
    lambda: (Mem(RBX), {}),
    lambda: (Mem(RBP, disp=-24), {}),
    lambda: (Mem(RSI, RCX, 4, 0x40), {RCX: S.small()}),
    lambda: (Mem(rip=True, disp=0x1234), {}),
    lambda: (Mem(R13, disp=0x12345), {}),
    lambda: (Mem(RSP, disp=8), {}),
    lambda: (Mem(R12, R9, 8), {R9: S.small()}),
    lambda: (Mem(RDI, RDX, 1, -0x200, wide=True), {RDX: S.small()}),
]
turn = [0]


def mem():
    turn[0] += 1
    return MEMS[turn[0] % len(MEMS)]()


def reg(low=False):
    """A register that holds no address: any of them, or one of the first four."""
    return S.rng.below(4) if low else [RAX, RCX, RDX, R8, R9, R10, R11, R14, R15][S.rng.below(9)]


def imm_of(size, value=None):
    width = min(size, 32) // 8
    return le(S.rng.next() if value is None else value, width)


# ## Moves

for size in (8, 16, 32, 64):
    op = 0x88 if size == 8 else 0x89
    a, b = reg(size == 8), reg(size == 8)
    S.add("mov", "mov %s, %s" % (regname(a, size), regname(b, size)), ins([op], b, a, size))
    m, r = mem()
    S.add("mov", "mov %s, %s" % (operand(m, size), regname(b, size)), ins([op], b, m, size), regs=r)
    m, r = mem()
    S.add("mov", "mov %s, %s" % (regname(a, size), operand(m, size)), ins([op + 2], a, m, size),
          regs=r)
    m, r = mem()
    i = imm_of(size)
    S.add("mov", "mov %s, %#x" % (operand(m, size), int.from_bytes(i, "little")),
          ins([0xC6 if size == 8 else 0xC7], 0, m, size, i), regs=r)
S.add("mov", "mov sil, r9b", ins([0x88], R9, RSI, 8))
S.add("mov", "mov ah, bl", ins([0x88], RBX, 4, 8))
S.add("mov", "mov cl, 0x7f", ins([0xB0], opreg=RCX, size=8, imm=[0x7F]))
S.add("mov", "mov r10w, 0x8001", ins([0xB8], opreg=R10, size=16, imm=le(0x8001, 2)))
S.add("mov", "mov edx, 0xdeadbeef", ins([0xB8], opreg=RDX, imm=le(0xDEADBEEF, 4)))
S.add("mov", "mov r11, 0x1122334455667788", ins([0xB8], opreg=R11, size=64, imm=le(0x1122334455667788, 8)))
S.add("mov", "mov rax, -2", ins([0xC7], 0, RAX, 64, le(-2, 4)))
S.add("mov", "mov al, [0x123456789a]", ins([0xA0], size=8, imm=le(0x123456789A, 8)))
S.add("mov", "mov [0x123456789a], rax", ins([0xA3], size=64, imm=le(0x123456789A, 8)))
S.add("mov", "mov eax, [0x7fff12345678]", ins([0xA1], imm=le(0x7FFF12345678, 8)))
S.add("mov", "mov ecx, [rbx] (not canonical)", ins([0x8B], RCX, Mem(RBX)), regs={RBX: 0x800000000000})
S.add("mov", "mov [rsp+8], rdx (not canonical)", ins([0x89], RDX, Mem(RSP, disp=8), 64),
      regs={RSP: 0xFFFF7FFFFFFFFFF0})

for size, op, name in ((16, 0xB6, "movzx"), (32, 0xB6, "movzx"), (64, 0xB6, "movzx"),
                       (32, 0xB7, "movzx"), (64, 0xB7, "movzx"), (16, 0xBE, "movsx"),
                       (32, 0xBE, "movsx"), (64, 0xBE, "movsx"), (32, 0xBF, "movsx"),
                       (64, 0xBF, "movsx")):
    src = 8 if op & 1 == 0 else 16
    a = reg()
    if S.rng.below(2):
        m, r = mem()
        S.add("extend", "%s %s, %s" % (name, regname(a, size), operand(m, src)),
              ins([0x0F, op], a, m, size), regs=r)
    else:
        b = reg(src == 8)
        S.add("extend", "%s %s, %s" % (name, regname(a, size), regname(b, src)),
              ins([0x0F, op], a, b, size))
m, r = mem()
S.add("extend", "movsxd r10, %s" % operand(m, 32), ins([0x63], R10, m, 64), regs=r)
S.add("extend", "movsxd rdx, ecx", ins([0x63], RDX, RCX, 64), regs={RCX: 0x80000001})
S.add("extend", "movsxd edx, ecx", ins([0x63], RDX, RCX, 32))
for size, text in ((16, "cbw"), (32, "cwde"), (64, "cdqe")):
    S.add("extend", text, ins([0x98], size=size))
for size, text in ((16, "cwd"), (32, "cdq"), (64, "cqo")):
    S.add("extend", text, ins([0x99], size=size), regs={RAX: 0x8000800080008000 >> S.rng.below(2)})

# ## Arithmetic and logic

ALU = "add or adc sbb and sub xor cmp".split()
for k, name in enumerate(ALU):
    a, b = reg(True), reg(True)
    S.add("alu", "%s %s, %s" % (name, regname(a, 8), regname(b, 8)), ins([8 * k], b, a, 8))
    m, r = mem()
    b = reg()
    S.add("alu", "%s %s, %s" % (name, operand(m, 16), regname(b, 16)), ins([8 * k + 1], b, m, 16),
          regs=r)
    m, r = mem()
    S.add("alu", "%s %s, %s" % (name, regname(b, 32), operand(m, 32)), ins([8 * k + 3], b, m, 32),
          regs=r)
    a, b = reg(), reg()
    S.add("alu", "%s %s, %s" % (name, regname(a, 64), regname(b, 64)), ins([8 * k + 1], b, a, 64))
    i = imm_of(32)
    S.add("alu", "%s %s, %#x" % (name, regname(a, 64), int.from_bytes(i, "little")),
          ins([0x81], k, a, 64, i))
    m, r = mem()
    i = imm_of(8)
    S.add("alu", "%s %s, %#x" % (name, operand(m, 64), i[0]), ins([0x83], k, m, 64, i), regs=r)
    m, r = mem()
    S.add("alu", "%s %s, %#x" % (name, operand(m, 8), i[0]), ins([0x80], k, m, 8, i), regs=r)
    S.add("alu", "%s al, %#x" % (name, i[0]), ins([8 * k + 4], size=8, imm=i))
    i = imm_of(32)
    S.add("alu", "%s eax, %#x" % (name, int.from_bytes(i, "little")), ins([8 * k + 5], imm=i))
    S.add("alu", "%s ax, %#x" % (name, int.from_bytes(i[:2], "little")),
          ins([8 * k + 5], size=16, imm=i[:2]))
# Carries and overflows at the edges.
S.add("alu", "add rax, rcx (carry out)", ins([0x01], RCX, RAX, 64), regs={RAX: MASK64, RCX: 1})
S.add("alu", "add eax, ecx (signed overflow)", ins([0x01], RCX, RAX), regs={RAX: 0x7FFFFFFF, RCX: 1})
S.add("alu", "adc al, cl (carry in)", ins([0x10], RCX, RAX, 8), regs={RAX: 0xFF, RCX: 0}, flags=CF)
S.add("alu", "sbb rdx, rdx (carry in)", ins([0x19], RDX, RDX, 64), flags=CF)
S.add("alu", "sub ax, cx (borrow)", ins([0x29], RCX, RAX, 16), regs={RAX: 0, RCX: 1})
S.add("alu", "cmp r8b, r9b (equal)", ins([0x38], R9, R8, 8), regs={R8: 0x55, R9: 0x55})
S.add("alu", "xor ecx, ecx", ins([0x31], RCX, RCX))

for size in (8, 16, 32, 64):
    a, b = reg(size == 8), reg(size == 8)
    S.add("test", "test %s, %s" % (regname(a, size), regname(b, size)),
          ins([0x84 if size == 8 else 0x85], b, a, size))
    m, r = mem()
    i = imm_of(size)
    S.add("test", "test %s, %#x" % (operand(m, size), int.from_bytes(i, "little")),
          ins([0xF6 if size == 8 else 0xF7], 0, m, size, i), regs=r)
S.add("test", "test al, 0x80", ins([0xA8], size=8, imm=[0x80]))
S.add("test", "test rax, 0x7fffffff", ins([0xA9], size=64, imm=le(0x7FFFFFFF, 4)))

for name, op8, digit in (("inc", 0xFE, 0), ("dec", 0xFE, 1), ("not", 0xF6, 2), ("neg", 0xF6, 3)):
    for size in (8, 16, 32, 64):
        op = op8 if size == 8 else op8 + 1
        if size in (8, 32):
            a = reg(size == 8)
            S.add("unary", "%s %s" % (name, regname(a, size)), ins([op], digit, a, size))
        else:
            m, r = mem()
            S.add("unary", "%s %s" % (name, operand(m, size)), ins([op], digit, m, size), regs=r)
S.add("unary", "inc al (wraps)", ins([0xFE], 0, RAX, 8), regs={RAX: 0xFF})
S.add("unary", "dec rcx (to zero)", ins([0xFF], 1, RCX, 64), regs={RCX: 1})
S.add("unary", "neg eax (of zero)", ins([0xF7], 3, RAX), regs={RAX: 0})
S.add("unary", "neg rax (of the least)", ins([0xF7], 3, RAX, 64), regs={RAX: 1 << 63})

for size, m, r in ((64, Mem(RBX, RCX, 8, 0x10), {}), (32, Mem(RSI, disp=-1), {}),
                   (16, Mem(RBP, RDX, 2), {}), (64, Mem(rip=True, disp=-0x80), {}),
                   (64, Mem(None, RAX, 4, 0x7FFFFFF0), {}), (32, Mem(R13, R14, 1, 0x100), {}),
                   (64, Mem(RSP, disp=0x7F), {})):
    a = reg()
    S.add("lea", "lea %s, %s" % (regname(a, size), m.text()), ins([0x8D], a, m, size), regs=r)
S.add("lea", "lea rax, [ebx+ecx*2] (address size)", ins([0x8D], RAX, Mem(RBX, RCX, 2), 64, pre=[0x67]))

# ## Shifts and rotates

SHIFTS = [(0, "rol"), (1, "ror"), (2, "rcl"), (3, "rcr"), (4, "shl"), (5, "shr"), (7, "sar")]
for digit, name in SHIFTS:
    a = reg()
    S.add("shift", "%s %s, 1" % (name, regname(a, 32)), ins([0xD1], digit, a))
    S.add("shift", "%s %s, cl" % (name, regname(a, 64)), ins([0xD3], digit, a, 64),
          regs={RCX: S.small(64)})
    m, r = mem()
    i = 1 + S.small(15)
    S.add("shift", "%s %s, %d" % (name, operand(m, 16), i), ins([0xC1], digit, m, 16, [i]), regs=r)
    a = reg(True)
    S.add("shift", "%s %s, 0" % (name, regname(a, 8)), ins([0xC0], digit, a, 8, [0]))
    S.add("shift", "%s %s, cl (cl = 0)" % (name, regname(RDX, 32)), ins([0xD3], digit, RDX),
          regs={RCX: 0x100})
    S.add("shift", "%s %s, cl (count above the width)" % (name, regname(RDX, 8)),
          ins([0xD2], digit, RDX, 8), regs={RCX: 9 + S.small(22)})
    m, r = mem()
    S.add("shift", "%s %s, 1" % (name, operand(m, 8)), ins([0xD0], digit, m, 8), regs=r)
S.add("shift", "sal eax, 3 (the alias /6)", ins([0xC1], 6, RAX, 32, [3]))
S.add("shift", "shl rax, 63", ins([0xC1], 4, RAX, 64, [63]))
S.add("shift", "shl rax, 64 (masked to 0)", ins([0xC1], 4, RAX, 64, [64]))
S.add("shift", "rcl ax, 17 (once round)", ins([0xC1], 2, RAX, 16, [17]))
for op, name in ((0xA4, "shld"), (0xAC, "shrd")):
    a, b = reg(), reg()
    S.add("shift", "%s %s, %s, 7" % (name, regname(a, 32), regname(b, 32)),
          ins([0x0F, op], b, a, 32, [7]))
    m, r = mem()
    S.add("shift", "%s %s, %s, cl" % (name, operand(m, 64), regname(b, 64)),
          ins([0x0F, op + 1], b, m, 64), regs={**r, RCX: S.small(64)})
    S.add("shift", "%s %s, %s, 20 (count above the width)" % (name, regname(a, 16), regname(b, 16)),
          ins([0x0F, op], b, a, 16, [20]))
    S.add("shift", "%s %s, %s, 0" % (name, regname(a, 32), regname(b, 32)),
          ins([0x0F, op], b, a, 32, [0]))

# ## Multiplication and division

for size in (8, 16, 32, 64):
    op = 0xF6 if size == 8 else 0xF7
    a = reg(size == 8)
    S.add("mul", "mul %s" % regname(a, size), ins([op], 4, a, size))
    m, r = mem()
    S.add("mul", "imul %s" % operand(m, size), ins([op], 5, m, size), regs=r)
    S.add("mul", "mul %s (by zero)" % regname(RCX, size), ins([op], 4, RCX, size), regs={RCX: 0})
for size in (16, 32, 64):
    a, b = reg(), reg()
    S.add("mul", "imul %s, %s" % (regname(a, size), regname(b, size)), ins([0x0F, 0xAF], a, b, size))
    m, r = mem()
    i = imm_of(size)
    S.add("mul", "imul %s, %s, %#x" % (regname(a, size), operand(m, size), int.from_bytes(i, "little")),
          ins([0x69], a, m, size, i), regs=r)
    S.add("mul", "imul %s, %s, -3" % (regname(a, size), regname(b, size)),
          ins([0x6B], a, b, size, le(-3, 1)))
S.add("mul", "imul eax, ecx (no overflow)", ins([0x0F, 0xAF], RAX, RCX), regs={RAX: 3, RCX: 5})

for size in (8, 16, 32, 64):
    op = 0xF6 if size == 8 else 0xF7
    top = (1 << size) - 1
    low = {RAX: S.rng.next() & top, RDX: S.small(100)} if size > 8 else {RAX: S.small(0x4000)}
    S.add("div", "div %s" % regname(RCX, size), ins([op], 6, RCX, size),
          regs={**low, RCX: 0x7B | 1 << (size - 1)})
    m, r = mem()
    S.add("div", "idiv %s" % operand(m, size), ins([op], 7, m, size),
          regs={**r, **({RAX: S.small(100), RDX: 0} if size > 8 else {RAX: S.small(100)})})
    S.add("div", "div %s (by zero)" % regname(RCX, size), ins([op], 6, RCX, size), regs={RCX: 0})
    S.add("div", "idiv %s (by zero)" % regname(RCX, size), ins([op], 7, RCX, size), regs={RCX: 0})
    S.add("div", "div %s (quotient too large)" % regname(RCX, size), ins([op], 6, RCX, size),
          regs={RAX: top, RDX: 5, RCX: 2})
    S.add("div", "idiv %s (least by -1)" % regname(RCX, size), ins([op], 7, RCX, size),
          regs={RAX: 1 << (size - 1) if size > 8 else 0x8000, RDX: top, RCX: top})
    S.add("div", "idiv %s (negative by positive)" % regname(RCX, size), ins([op], 7, RCX, size),
          regs={RAX: (-1000) & (top if size > 8 else 0xFFFF), RDX: top, RCX: 7})

# ## Exchanges

for size in (8, 16, 32, 64):
    op = 0x86 if size == 8 else 0x87
    a, b = reg(size == 8), reg(size == 8)
    S.add("xchg", "xchg %s, %s" % (regname(a, size), regname(b, size)), ins([op], b, a, size))
    m, r = mem()
    S.add("xchg", "xchg %s, %s" % (operand(m, size), regname(b, size)), ins([op], b, m, size), regs=r)
S.add("xchg", "xchg rax, r10", ins([0x90], opreg=R10, size=64))
S.add("xchg", "xchg eax, ecx", ins([0x90], opreg=RCX))
S.add("xchg", "xchg r8d, eax (41 90 is no nop)", ins([0x90], opreg=R8))
S.add("xchg", "xchg eax, eax (87 C0 clears the upper half)", ins([0x87], RAX, RAX))
for size in (8, 16, 32, 64):
    op = 0xC0 if size == 8 else 0xC1
    a, b = reg(size == 8), reg(size == 8)
    S.add("xadd", "xadd %s, %s" % (regname(a, size), regname(b, size)), ins([0x0F, op], b, a, size))
    m, r = mem()
    S.add("xadd", "lock xadd %s, %s" % (operand(m, size), regname(b, size)),
          ins([0x0F, op], b, m, size, pre=[0xF0]), regs=r)
for size in (8, 16, 32, 64):
    op = 0xB0 if size == 8 else 0xB1
    top = (1 << size) - 1
    v = S.rng.next()
    S.add("cmpxchg", "cmpxchg %s, %s (equal)" % (regname(RCX, size), regname(RDX, size)),
          ins([0x0F, op], RDX, RCX, size), regs={RAX: v, RCX: v & top | S.rng.next() & ~top})
    S.add("cmpxchg", "cmpxchg %s, %s (unequal)" % (regname(RCX, size), regname(RDX, size)),
          ins([0x0F, op], RDX, RCX, size), regs={RAX: v, RCX: v ^ 1})
    m, r = mem()
    S.add("cmpxchg", "lock cmpxchg %s, %s" % (operand(m, size), regname(RDX, size)),
          ins([0x0F, op], RDX, m, size, pre=[0xF0]), regs=r)
m, r = mem()
S.add("cmpxchg", "cmpxchg8b %s" % operand(m, 64), ins([0x0F, 0xC7], 1, m), regs=r)
m, r = mem()
S.add("cmpxchg", "lock cmpxchg16b %s" % m.text(), ins([0x0F, 0xC7], 1, m, 64, pre=[0xF0]), regs=r)
S.add("cmpxchg", "cmpxchg8b eax (a register)", ins([0x0F, 0xC7], 1, RAX))

# ## Conditions

CC = "o no b ae e ne be a s ns p np l ge le g".split()
for k, cc in enumerate(CC):
    a, b = reg(), reg()
    size = (16, 32, 64)[k % 3]
    if k % 2:
        m, r = mem()
        S.add("cmov", "cmov%s %s, %s" % (cc, regname(a, size), operand(m, size)),
              ins([0x0F, 0x40 + k], a, m, size), regs=r)
    else:
        S.add("cmov", "cmov%s %s, %s" % (cc, regname(a, size), regname(b, size)),
              ins([0x0F, 0x40 + k], a, b, size))
    if k % 4 == 3:
        m, r = mem()
        S.add("setcc", "set%s %s" % (cc, operand(m, 8)), ins([0x0F, 0x90 + k], 0, m, 8), regs=r)
    else:
        a = reg(True)
        S.add("setcc", "set%s %s" % (cc, regname(a, 8)), ins([0x0F, 0x90 + k], 0, a, 8))
    d = S.small(256)
    S.add("jcc", "j%s short %+d" % (cc, d - 256 if d > 127 else d), ins([0x70 + k], imm=[d]))
# Each condition both ways, whatever the flags drawn above were.
for k, cc in enumerate(CC):
    for flags in (0, CF | PF | AF | ZF | SF | OF, SF, OF | ZF):
        if (k + flags) % 3 == 0:
            S.add("jcc", "j%s near +0x1000 (flags %#x)" % (cc, flags),
                  ins([0x0F, 0x80 + k], imm=le(0x1000, 4)), flags=flags)
            S.add("setcc", "set%s al (flags %#x)" % (cc, flags), ins([0x0F, 0x90 + k], 0, RAX, 8),
                  flags=flags)
            S.add("cmov", "cmov%s eax, ecx (flags %#x)" % (cc, flags), ins([0x0F, 0x40 + k], RAX, RCX),
                  flags=flags)
S.add("jcc", "jrcxz +5 (rcx = 0)", ins([0xE3], imm=[5]), regs={RCX: 0})
S.add("jcc", "jrcxz +5 (rcx = 2^32)", ins([0xE3], imm=[5]), regs={RCX: 1 << 32})
S.add("jcc", "jecxz +5 (rcx = 2^32)", ins([0xE3], imm=[5], pre=[0x67]), regs={RCX: 1 << 32})
S.add("jcc", "loop -2 (rcx = 1)", ins([0xE2], imm=[0xFE]), regs={RCX: 1})
S.add("jcc", "loop -2 (rcx = 5)", ins([0xE2], imm=[0xFE]), regs={RCX: 5})
S.add("jcc", "loope +3", ins([0xE1], imm=[3]), regs={RCX: 5}, flags=ZF)
S.add("jcc", "loopne +3", ins([0xE0], imm=[3]), regs={RCX: 5}, flags=ZF)

# ## The stack and jumps

S.add("stack", "push rax", ins([0x50], opreg=RAX))
S.add("stack", "push r15", ins([0x50], opreg=R15))
S.add("stack", "push rsp", ins([0x50], opreg=RSP))
S.add("stack", "push cx", ins([0x50], opreg=RCX, size=16))
S.add("stack", "push -128", ins([0x6A], imm=[0x80]))
S.add("stack", "push 0x12345678", ins([0x68], imm=le(0x12345678, 4)))
S.add("stack", "push word 0x8001", ins([0x68], size=16, imm=le(0x8001, 2)))
m, r = mem()
S.add("stack", "push %s" % operand(m, 64), ins([0xFF], 6, m), regs=r)
S.add("stack", "push qword [rsp+8]", ins([0xFF], 6, Mem(RSP, disp=8)))
S.add("stack", "pop rcx", ins([0x58], opreg=RCX))
S.add("stack", "pop r12", ins([0x58], opreg=R12))
S.add("stack", "pop rsp", ins([0x58], opreg=RSP))
S.add("stack", "pop dx", ins([0x58], opreg=RDX, size=16))
m, r = mem()
S.add("stack", "pop %s" % operand(m, 64), ins([0x8F], 0, m), regs=r)
S.add("stack", "pop qword [rsp+8] (the address is taken after the pop)", ins([0x8F], 0, Mem(RSP, disp=8)))
S.add("stack", "pushfq", ins([0x9C]))
S.add("stack", "popfq", ins([0x9D]))
S.add("stack", "pushf (16 bits)", ins([0x9C], size=16))
S.add("stack", "leave", ins([0xC9]))
S.add("stack", "enter 0x20, 0", ins([0xC8], imm=[0x20, 0, 0]))
S.add("stack", "enter 8, 1", ins([0xC8], imm=[8, 0, 1]))
S.add("stack", "push rax (the stack is not canonical)", ins([0x50], opreg=RAX),
      regs={RSP: 0x800000000000})
S.add("stack", "pop rax (the stack is not canonical)", ins([0x58], opreg=RAX),
      regs={RSP: 0x7FFFFFFFFFFC})

S.add("branch", "call +0x100", ins([0xE8], imm=le(0x100, 4)))
S.add("branch", "call -0x2000", ins([0xE8], imm=le(-0x2000, 4)))
S.add("branch", "call rax", ins([0xFF], 2, RAX), regs={RAX: 0x7F0000001000})
S.add("branch", "call rax (not canonical)", ins([0xFF], 2, RAX), regs={RAX: 0x800000000000})
m, r = mem()
S.add("branch", "call %s (the address is not canonical)" % operand(m, 64), ins([0xFF], 2, m), regs=r)
S.add("branch", "ret (the address is not canonical)", ins([0xC3]))
S.add("branch", "ret 0x18 (the address is not canonical)", ins([0xC2], imm=[0x18, 0]))
S.add("branch", "ret (16 bits)", ins([0xC3], size=16))
S.add("branch", "ret", ins([0xC3]), regs={RSP: TABLE + 0x800}, pointers=TABLE >> 12)
S.add("branch", "ret 0x18", ins([0xC2], imm=[0x18, 0]), regs={RSP: TABLE + 0x7F8},
      pointers=TABLE >> 12)
S.add("branch", "ret (the address is split over two pages and not canonical)", ins([0xC3]), regs={RSP: TABLE + 0xFFC},
      pointers=TABLE >> 12)
S.add("branch", "call qword [rbx]", ins([0xFF], 2, Mem(RBX)), regs={RBX: TABLE + 0x40},
      pointers=TABLE >> 12)
S.add("branch", "jmp qword [rbx+rcx*8]", ins([0xFF], 4, Mem(RBX, RCX, 8)),
      regs={RBX: TABLE, RCX: 5}, pointers=TABLE >> 12)
S.add("branch", "jmp short +0x7f", ins([0xEB], imm=[0x7F]))
S.add("branch", "jmp short -0x80", ins([0xEB], imm=[0x80]))
S.add("branch", "jmp near +0x12345", ins([0xE9], imm=le(0x12345, 4)))
S.add("branch", "jmp r11", ins([0xFF], 4, R11), regs={R11: 0xFFFF800000001000})
S.add("branch", "jmp r11 (not canonical)", ins([0xFF], 4, R11), regs={R11: 0x1234800000001000})
m, r = mem()
S.add("branch", "jmp %s (the address is not canonical)" % operand(m, 64), ins([0xFF], 4, m), regs=r)
S.add("branch", "jmp near (66 is ignored on Intel)", ins([0xE9], size=16, imm=le(0x1234, 4)))
S.add("branch", "jmp near (66 cuts the target on AMD)", ins([0xE9], size=16, imm=le(0x1234, 2)),
      vendor="amd")
S.add("branch", "call far [rbx]", ins([0xFF], 3, Mem(RBX)))
S.add("branch", "jmp far [rbx]", ins([0xFF], 5, Mem(RBX)))
S.add("branch", "retf", ins([0xCB]))
S.add("branch", "iretq", ins([0xCF], size=64))

# ## Bits

for op, digit, name in ((0xA3, 4, "bt"), (0xAB, 5, "bts"), (0xB3, 6, "btr"), (0xBB, 7, "btc")):
    a, b = reg(), reg()
    size = (16, 32, 64)[digit % 3]
    S.add("bit", "%s %s, %s" % (name, regname(a, size), regname(b, size)), ins([0x0F, op], b, a, size))
    m, r = mem()
    S.add("bit", "%s %s, %s (the bit is outside the operand)" % (name, operand(m, 32), regname(RDX, 32)),
          ins([0x0F, op], RDX, m, 32), regs={**r, RDX: 0x12345 + digit})
    S.add("bit", "%s %s, %s (a negative offset)" % (name, operand(Mem(RBX), 64), regname(RDX, 64)),
          ins([0x0F, op], RDX, Mem(RBX), 64), regs={RDX: (-77 - digit) & MASK64})
    m, r = mem()
    S.add("bit", "%s %s, 0x47" % (name, operand(m, 32)), ins([0x0F, 0xBA], digit, m, 32, [0x47]), regs=r)
    S.add("bit", "%s %s, 63" % (name, regname(a, 64)), ins([0x0F, 0xBA], digit, a, 64, [63]))
m, r = mem()
S.add("bit", "lock bts %s, 5" % operand(m, 32), ins([0x0F, 0xBA], 5, m, 32, [5], pre=[0xF0]), regs=r)
for pre, op, name in ((b"", 0xBC, "bsf"), (b"", 0xBD, "bsr"), (b"\xF3", 0xB8, "popcnt"),
                      (b"\xF3", 0xBD, "lzcnt"), (b"\xF3", 0xBC, "tzcnt")):
    for size in (16, 32, 64):
        a, b = reg(), reg()
        S.add("scan", "%s %s, %s" % (name, regname(a, size), regname(b, size)),
              ins([0x0F, op], a, b, size, pre=pre))
    m, r = mem()
    S.add("scan", "%s %s, %s" % (name, regname(a, 64), operand(m, 64)),
          ins([0x0F, op], a, m, 64, pre=pre), regs=r)
    S.add("scan", "%s eax, ecx (of zero)" % name, ins([0x0F, op], RAX, RCX, pre=pre), regs={RCX: 0})
    S.add("scan", "%s rax, rcx (of zero, AMD)" % name, ins([0x0F, op], RAX, RCX, 64, pre=pre),
          regs={RCX: 0}, vendor="amd")
    S.add("scan", "%s ax, cx (of one bit)" % name, ins([0x0F, op], RAX, RCX, 16, pre=pre),
          regs={RCX: 0x8000})
S.add("scan", "bswap eax", ins([0x0F, 0xC8], opreg=RAX))
S.add("scan", "bswap r9", ins([0x0F, 0xC8], opreg=R9, size=64))
S.add("scan", "bswap cx (undefined)", ins([0x0F, 0xC8], opreg=RCX, size=16))
S.add("scan", "bswap cx (undefined, AMD)", ins([0x0F, 0xC8], opreg=RCX, size=16), vendor="amd")
m, r = mem()
S.add("scan", "movbe eax, %s" % operand(m, 32), ins([0x0F, 0x38, 0xF0], RAX, m), regs=r)
m, r = mem()
S.add("scan", "movbe %s, rdx" % operand(m, 64), ins([0x0F, 0x38, 0xF1], RDX, m, 64), regs=r)

# BMI1 and BMI2, which are VEX.
S.add("bmi", "andn eax, ecx, edx", vex(0, 2, 0xF2, RAX, RCX, RDX))
S.add("bmi", "andn rax, r9, [rbx]", vex(0, 2, 0xF2, RAX, R9, Mem(RBX), w=1))
S.add("bmi", "blsr ecx, edx", vex(0, 2, 0xF3, 1, RCX, RDX))
S.add("bmi", "blsmsk rcx, rdx", vex(0, 2, 0xF3, 2, RCX, RDX, w=1))
S.add("bmi", "blsi ecx, edx (of zero)", vex(0, 2, 0xF3, 3, RCX, RDX), regs={RDX: 0})
S.add("bmi", "bextr eax, ecx, edx", vex(0, 2, 0xF7, RAX, RDX, RCX), regs={RDX: 0x0C04})
S.add("bmi", "bzhi rax, rcx, rdx", vex(0, 2, 0xF5, RAX, RDX, RCX, w=1), regs={RDX: 37})
S.add("bmi", "bzhi eax, ecx, edx (index above the width)", vex(0, 2, 0xF5, RAX, RDX, RCX),
      regs={RDX: 0x45})
S.add("bmi", "pdep rax, rcx, rdx", vex(3, 2, 0xF5, RAX, RCX, RDX, w=1))
S.add("bmi", "pext eax, ecx, edx", vex(2, 2, 0xF5, RAX, RCX, RDX))
S.add("bmi", "mulx rax, rcx, r8", vex(3, 2, 0xF6, RAX, RCX, R8, w=1))
S.add("bmi", "rorx eax, ecx, 13", vex(3, 3, 0xF0, RAX, 0, RCX, imm=[13]))
S.add("bmi", "sarx rax, rcx, rdx", vex(2, 2, 0xF7, RAX, RDX, RCX, w=1))
S.add("bmi", "shlx eax, ecx, edx", vex(1, 2, 0xF7, RAX, RDX, RCX))
S.add("bmi", "shrx eax, [rbx], edx", vex(3, 2, 0xF7, RAX, RDX, Mem(RBX)))
S.add("bmi", "adcx eax, ecx", ins([0x0F, 0x38, 0xF6], RAX, RCX, pre=[0x66]))
S.add("bmi", "adox rax, rcx", ins([0x0F, 0x38, 0xF6], RAX, RCX, 64, pre=[0xF3]))

# ## Strings

for op, name in ((0xA4, "movs"), (0xAA, "stos"), (0xAC, "lods"), (0xAE, "scas"), (0xA6, "cmps")):
    for size in (8, 16, 32, 64):
        code = ins([op if size == 8 else op + 1], size=size)
        if size in ((8, 32) if op & 4 else (16, 64)):
            S.add("string", "%s (%d bits)" % (name, size), code)
        else:
            S.add("string", "%s (%d bits, backward)" % (name, size), code, flags=DF | ZF)
    code = ins([op + 1], size=32, pre=[0xF3])
    S.add("string", "rep %s (32 bits, rcx = 0)" % name, code, regs={RCX: 0})
    S.add("string", "rep %s (32 bits, rcx = 1)" % name, code, regs={RCX: 1})
    S.add("string", "rep %s (8 bits, rcx = 3)" % name, ins([op], size=8, pre=[0xF3]), regs={RCX: 3})
    S.add("string", "rep %s (64 bits, rcx = 3, backward)" % name, ins([op + 1], size=64, pre=[0xF3]),
          regs={RCX: 3}, flags=DF)
for op, name in ((0xAE, "scas"), (0xA6, "cmps")):
    S.add("string", "repne %s (8 bits, rcx = 2)" % name, ins([op], size=8, pre=[0xF2]), regs={RCX: 2})
    S.add("string", "repne %s (16 bits, rcx = 0)" % name, ins([op + 1], size=16, pre=[0xF2]),
          regs={RCX: 0}, flags=ZF)
S.add("string", "movs (address size)", ins([0xA5], pre=[0x67]))
S.add("string", "stos (address size, rep, ecx = 2)", ins([0xAB], pre=[0x67, 0xF3]),
      regs={RCX: 0x100000002})
S.add("string", "lods fs:", ins([0xAC], size=8, pre=[0x64]), regs={RSI: 0x1230})
S.add("string", "movs (the source is not canonical)", ins([0xA5], size=64), regs={RSI: 1 << 62})
S.add("string", "stos (the target is not canonical)", ins([0xAB], size=64), regs={RDI: 1 << 62})

# ## Prefixes

m = Mem(RBX, disp=0x10)
S.add("prefix", "mov eax, fs:[0x30]", ins([0x8B], RAX, Mem(disp=0x30), pre=[0x64]))
S.add("prefix", "mov rax, gs:[rbx+0x10]", ins([0x8B], RAX, m, 64, pre=[0x65]), regs={RBX: 0x1000})
S.add("prefix", "mov gs:[rbx+0x10], cl", ins([0x88], RCX, m, 8, pre=[0x65]), regs={RBX: 0x1000})
for byte, seg in ((0x26, "es"), (0x2E, "cs"), (0x36, "ss"), (0x3E, "ds")):
    S.add("prefix", "mov eax, %s:[rbx+0x10] (ignored)" % seg, ins([0x8B], RAX, m, pre=[byte]))
S.add("prefix", "mov eax, fs:gs:[rbx+0x10] (the last counts)", ins([0x8B], RAX, m, pre=[0x64, 0x65]),
      regs={RBX: 0x1000})
S.add("prefix", "mov eax, gs:ds:[rbx+0x10]", ins([0x8B], RAX, m, pre=[0x65, 0x3E]), regs={RBX: 0x1000})
S.add("prefix", "add fs:[rbx+0x10], edx (not canonical with the base)", ins([0x01], RDX, m, pre=[0x64]),
      fs=0x7FFFFFFFF000, regs={RBX: 0x7FFFFFFFF000})
S.add("prefix", "mov eax, [ebx+0x10] (address size)", ins([0x8B], RAX, m, pre=[0x67]))
S.add("prefix", "mov eax, [ebx+ecx*4] (address size wraps)", ins([0x8B], RAX, Mem(RBX, RCX, 4), pre=[0x67]),
      regs={RBX: 0xFFFFFFF0, RCX: 0x40000010})
S.add("prefix", "mov ax, [rbx+0x10] (66 twice)", ins([0x8B], RAX, m, 16, pre=[0x66]))
S.add("prefix", "mov rax, [rbx+0x10] (REX.W beats 66)", ins([0x8B], RAX, m, 64, pre=[0x66]))
S.add("prefix", "mov eax, ecx (REX with no bits)", ins([0x89], RCX, RAX, rex=True))
S.add("prefix", "mov eax, ecx (two REX, the last counts)", bytes([0x48, 0x41]) + ins([0x89], RCX, RAX))
S.add("prefix", "mov eax, ecx (REX before 66 is dropped)", bytes([0x48, 0x66]) + ins([0x89], RCX, RAX))
S.add("prefix", "mov r8, r9 (REX.WRB)", ins([0x89], R9, R8, 64))
S.add("prefix", "mov [r8+r9*2], r10 (REX.WRXB)", ins([0x89], R10, Mem(R8, R9, 2), 64),
      regs={R8: 0x100000000000, R9: 0x10})
S.add("prefix", "mov spl, dil (REX names the low bytes)", ins([0x88], RDI, RSP, 8, rex=True))
S.add("prefix", "mov ah, bh (no REX)", ins([0x88], 7, 4, 8))
S.add("prefix", "lock add [rbx+0x10], edx", ins([0x01], RDX, m, pre=[0xF0]))
S.add("prefix", "lock inc byte [rbx+0x10]", ins([0xFE], 0, m, 8, pre=[0xF0]))
S.add("prefix", "lock neg qword [rbx+0x10]", ins([0xF7], 3, m, 64, pre=[0xF0]))
S.add("prefix", "lock xchg [rbx+0x10], edx", ins([0x87], RDX, m, pre=[0xF0]))
S.add("prefix", "lock or word [rbx+0x10], 0x55", ins([0x83], 1, m, 16, [0x55], pre=[0xF0]))
S.add("prefix", "lock btc [rbx+0x10], edx", ins([0x0F, 0xBB], RDX, m, pre=[0xF0]), regs={RDX: 3})
S.add("prefix", "lock add edx, ecx (a register: #UD)", ins([0x01], RCX, RDX, pre=[0xF0]))
S.add("prefix", "lock add edx, [rbx+0x10] (memory is the source: #UD)", ins([0x03], RDX, m, pre=[0xF0]))
S.add("prefix", "lock mov [rbx+0x10], edx (#UD)", ins([0x89], RDX, m, pre=[0xF0]))
S.add("prefix", "lock cmp [rbx+0x10], edx (#UD)", ins([0x39], RDX, m, pre=[0xF0]))
S.add("prefix", "lock test [rbx+0x10], edx (#UD)", ins([0x85], RDX, m, pre=[0xF0]))
S.add("prefix", "lock nop (#UD)", ins([0x90], pre=[0xF0]))
S.add("prefix", "lock xchg edx, ecx (a register: #UD)", ins([0x87], RCX, RDX, pre=[0xF0]))
S.add("prefix", "lock push rax (#UD)", ins([0x50], pre=[0xF0]))
S.add("prefix", "rep add [rbx+0x10], edx (F3 is ignored)", ins([0x01], RDX, m, pre=[0xF3]))
S.add("prefix", "repne mov eax, ecx (F2 is ignored)", ins([0x89], RCX, RAX, pre=[0xF2]))
S.add("prefix", "pause (F3 90)", ins([0x90], pre=[0xF3]))
S.add("prefix", "nop (66 90)", ins([0x90], size=16))
S.add("prefix", "nop dword [rax+rax*1+0] (0F 1F)", ins([0x0F, 0x1F], 0, Mem(RAX, RAX, 1, 0, wide=True)))
S.add("prefix", "xacquire lock add [rbx+0x10], edx", ins([0x01], RDX, m, pre=[0xF2, 0xF0]))
S.add("prefix", "fourteen prefixes and a nop (15 bytes)", bytes([0x66] * 14 + [0x90]))
S.add("prefix", "fifteen prefixes and a nop (16 bytes: #GP)", bytes([0x66] * 15 + [0x90]))
S.add("prefix", "prefixes that make add [..], imm32 16 bytes long",
      bytes([0x2E] * 4) + ins([0x81], 0, Mem(RBX, RCX, 1, 0x100, wide=True), 32, le(1, 4), pre=[0x64]),
      regs={RCX: 8})

# ## Flags and small instructions

for byte, text in ((0xF8, "clc"), (0xF9, "stc"), (0xF5, "cmc"), (0xFC, "cld"), (0xFD, "std"),
                   (0x9F, "lahf"), (0x9E, "sahf"), (0x90, "nop"), (0xCC, "int3"), (0xF1, "int1"),
                   (0xF4, "hlt"), (0xFA, "cli"), (0xFB, "sti")):
    S.add("misc", text, ins([byte]))
S.add("misc", "int 0x80", ins([0xCD], imm=[0x80]))
S.add("misc", "syscall", ins([0x0F, 0x05]))
S.add("misc", "sysenter", ins([0x0F, 0x34]))
S.add("misc", "sysret", ins([0x0F, 0x07]))
S.add("misc", "cpuid", ins([0x0F, 0xA2]), regs={RAX: 1, RCX: 0})
S.add("misc", "rdtsc", ins([0x0F, 0x31]))
S.add("misc", "rdtscp", ins([0x0F, 0x01, 0xF9]))
S.add("misc", "rdrand eax", ins([0x0F, 0xC7], 6, RAX))
S.add("misc", "xgetbv", ins([0x0F, 0x01, 0xD0]), regs={RCX: 0})
S.add("misc", "xgetbv (ecx = 5)", ins([0x0F, 0x01, 0xD0]), regs={RCX: 5})
S.add("misc", "rdmsr", ins([0x0F, 0x32]), regs={RCX: 0x10})
S.add("misc", "wrmsr", ins([0x0F, 0x30]), regs={RCX: 0x10})
S.add("misc", "mov rax, cr0", ins([0x0F, 0x20], 0, RAX))
S.add("misc", "mov cr3, rax", ins([0x0F, 0x22], 3, RAX))
S.add("misc", "mov rax, dr7", ins([0x0F, 0x21], 7, RAX))
S.add("misc", "invlpg [rbx]", ins([0x0F, 0x01], 7, Mem(RBX)))
S.add("misc", "lgdt [rbx]", ins([0x0F, 0x01], 2, Mem(RBX)))
S.add("misc", "sgdt [rbx]", ins([0x0F, 0x01], 0, Mem(RBX)))
S.add("misc", "smsw eax", ins([0x0F, 0x01], 4, RAX))
S.add("misc", "in al, 0x60", ins([0xE4], imm=[0x60]))
S.add("misc", "out dx, eax", ins([0xEF]))
S.add("misc", "ins byte", ins([0x6C]))
S.add("misc", "lfence", ins([0x0F, 0xAE, 0xE8]))
S.add("misc", "mfence", ins([0x0F, 0xAE, 0xF0]))
S.add("misc", "sfence", ins([0x0F, 0xAE, 0xF8]))
S.add("misc", "clflush [rbx]", ins([0x0F, 0xAE], 7, Mem(RBX)))
S.add("misc", "prefetcht0 [rbx]", ins([0x0F, 0x18], 1, Mem(RBX)))
S.add("misc", "prefetchw [rbx]", ins([0x0F, 0x0D], 1, Mem(RBX)))
S.add("misc", "endbr64", ins([0x0F, 0x1E, 0xFA], pre=[0xF3]))
S.add("misc", "rdfsbase rax", ins([0x0F, 0xAE], 0, RAX, 64, pre=[0xF3]))
S.add("misc", "wrgsbase rcx", ins([0x0F, 0xAE], 3, RCX, 64, pre=[0xF3]), regs={RCX: 0x7F0000000000})
S.add("misc", "wrfsbase rcx (not canonical)", ins([0x0F, 0xAE], 2, RCX, 64, pre=[0xF3]),
      regs={RCX: 1 << 60})
S.add("misc", "swapgs", ins([0x0F, 0x01, 0xF8]))
S.add("misc", "mov eax, ds", ins([0x8C], 3, RAX))
S.add("misc", "mov [rbx], fs", ins([0x8C], 4, Mem(RBX)))
S.add("misc", "mov es, eax (a null selector)", ins([0x8E], 0, RAX), regs={RAX: 0})
S.add("misc", "xlat", ins([0xD7]))
S.add("misc", "cmpxchg (0F A6: no instruction)", ins([0x0F, 0xA6], RAX, RCX))
S.add("misc", "crc32 eax, cl", ins([0x0F, 0x38, 0xF0], RAX, RCX, 8, pre=[0xF2]))
S.add("misc", "crc32 rax, qword [rbx]", ins([0x0F, 0x38, 0xF1], RAX, Mem(RBX), 64, pre=[0xF2]))

# ## Undefined and invalid encodings

for code, text in (
        ([0x0F, 0x0B], "ud2"), ([0x0F, 0xFF, 0xC0], "ud0 eax, eax"), ([0x0F, 0xB9, 0xC0], "ud1 eax, eax"),
        ([0x06], "push es"), ([0x07], "pop es"), ([0x0E], "push cs"), ([0x16], "push ss"),
        ([0x17], "pop ss"), ([0x1E], "push ds"), ([0x1F], "pop ds"), ([0x27], "daa"), ([0x2F], "das"),
        ([0x37], "aaa"), ([0x3F], "aas"), ([0x60], "pusha"), ([0x61], "popa"),
        ([0x82, 0xC0, 0x01], "add al, 1 (82)"), ([0x9A, 0, 0, 0, 0, 0, 0], "call far 0:0"),
        ([0xEA, 0, 0, 0, 0, 0, 0], "jmp far 0:0"), ([0xCE], "into"), ([0xD4, 0x0A], "aam"),
        ([0xD5, 0x0A], "aad"), ([0xD6], "salc"), ([0x0F, 0x04], "0F 04"), ([0x0F, 0x0A], "0F 0A"),
        ([0x0F, 0x0C], "0F 0C"), ([0x0F, 0x24, 0xC0], "mov eax, tr0"), ([0x0F, 0x36], "0F 36"),
        ([0x0F, 0x3A, 0xFF, 0xC0, 0x00], "0F 3A FF"), ([0x0F, 0x38, 0xFF, 0xC0], "0F 38 FF"),
        ([0x0F, 0x7A, 0xC0], "0F 7A"), ([0x0F, 0xA7, 0xC0], "0F A7 C0"),
        ([0x8F, 0xC8], "pop (8F /1 on a register)"), ([0x8F, 0x08], "pop (8F /1 on memory)"),
        ([0xC6, 0xC8, 0x00], "mov (C6 /1)"), ([0xC7, 0xC8, 0, 0, 0, 0], "mov (C7 /1)"),
        ([0xC6, 0xF8, 0x00], "xabort 0 (no RTM)"), ([0xC7, 0xF8, 0, 0, 0, 0], "xbegin +0 (no RTM)"),
        ([0xFE, 0xD0], "FE /2"), ([0xFE, 0xF8], "FE /7"), ([0xFF, 0xF8], "FF /7"),
        ([0xF6, 0xC8, 0x55], "test al, 0x55 (F6 /1)"), ([0xF7, 0xC9, 1, 0, 0, 0], "test ecx, 1 (F7 /1)"),
        ([0x8C, 0xF0], "mov eax, segment 6"), ([0x8E, 0xF8], "mov segment 7, eax"),
        ([0x8E, 0xC8], "mov cs, eax"), ([0x8D, 0xC0], "lea eax, eax"),
        ([0x0F, 0x00, 0xF0], "0F 00 /6"), ([0x0F, 0x01, 0xE8], "0F 01 E8"),
        ([0x0F, 0xC7, 0xC8], "cmpxchg8b on a register"), ([0x0F, 0xC7, 0x00], "0F C7 /0 on memory"),
        ([0x0F, 0xAE, 0xC0], "fxsave on a register"), ([0x0F, 0x18, 0xC0], "prefetch on a register"),
        ([0xC4, 0xC0], "VEX with a reserved map"), ([0xC5, 0xF8, 0x77], "vzeroupper"),
        ([0xC5, 0xFC, 0x77], "vzeroall"), ([0xC5, 0xF9, 0x77], "vzeroupper with 66 (#UD)"),
        ([0xF0, 0xC5, 0xF8, 0x77], "lock vzeroupper (#UD)"),
        ([0x66, 0xC5, 0xF8, 0x77], "66 before VEX (#UD)"),
        ([0x48, 0xC5, 0xF8, 0x77], "REX before VEX (#UD)"),
        ([0xC4, 0xE2, 0x7D, 0x18, 0xC1], "vbroadcastss ymm0, xmm1"),
        ([0xC4, 0xE2, 0xFD, 0x18, 0xC1], "vbroadcastss with VEX.W"),
        ([0xC4, 0xE2, 0x79, 0xF7, 0xC1], "shlx with VEX.L clear and 66"),
        ([0xC4, 0xE2, 0x7C, 0xF2, 0xC1], "andn with VEX.L set (#UD)"),
        ([0x62, 0xF1, 0x7C, 0x48, 0x58, 0xC1], "vaddps zmm0, zmm0, zmm1 (no AVX-512)"),
        ([0x62, 0xF1, 0x7C, 0x4C, 0x58, 0xC1], "EVEX with a mask (no AVX-512)"),
        ([0x62, 0x00, 0x00, 0x00, 0x00, 0x00], "EVEX with reserved bits"),
        ([0x8F, 0xE8, 0x78, 0xC0, 0xC1, 0x03], "vprotb (XOP)"),
        ([0xD5, 0x00, 0x89, 0xC8], "REX2 (no APX)"),
        ([0x0F, 0x0F, 0xC1, 0x9E], "pfadd (3DNow!)"),
        ([0x0F, 0x38, 0xF0, 0xC1], "movbe on registers"),
        ([0xF3, 0x0F, 0xB8, 0xC1], "popcnt eax, ecx"), ([0x66, 0xF3, 0x0F, 0xB8, 0xC1], "popcnt ax, cx"),
        ([0xF2, 0x0F, 0xB8, 0xC1], "0F B8 with F2"), ([0x0F, 0xB8, 0xC1], "0F B8 with no prefix"),
        ([0xF3, 0x0F, 0xBC, 0xC1], "tzcnt eax, ecx"), ([0xF2, 0x0F, 0xBC, 0xC1], "bsf with F2"),
        ([0xD8, 0xC1], "fadd st, st(1)"), ([0xD9, 0xD0], "fnop"), ([0xDB, 0xE3], "fninit"),
        ([0x9B], "fwait"), ([0xDF, 0xE0], "fnstsw ax"), ([0xD9, 0xE8], "fld1"),
        ([0xD9, 0xD1], "D9 D1"), ([0xDF, 0xFF], "DF FF"),
        ([0x0F, 0x77], "emms"), ([0x0F, 0x6E, 0xC0], "movd mm0, eax"),
        ([0x0F, 0xEF, 0xC1], "pxor mm0, mm1"),
        ([0x0F, 0x01, 0xC1], "vmcall"), ([0x0F, 0x01, 0xD9], "vmmcall"), ([0x0F, 0x01, 0xC2], "vmlaunch"),
        ([0x0F, 0x01, 0xD8], "vmrun"), ([0x0F, 0x01, 0xCA], "clac"), ([0x0F, 0x01, 0xD5], "xend"),
        ([0x0F, 0x01, 0xEE], "rdpkru"), ([0x0F, 0x01, 0xFC], "clzero"), ([0x0F, 0x01, 0xFA], "monitorx"),
        ([0xF3, 0x0F, 0x01, 0xEA], "saveprevssp"), ([0xF3, 0x0F, 0x1E, 0xC8], "rdsspq-like nop"),
        ([0x0F, 0x05, 0x90], "syscall and one byte more"),
        ([0x0F], "0F alone"), ([0x66], "66 alone"), ([0x48], "REX alone"), ([0x48, 0x8B], "no ModRM"),
        ([0x8B, 0x84], "no SIB"), ([0x8B, 0x80, 0x00], "a cut displacement"),
        ([0xB8, 0x01, 0x02], "a cut immediate"), ([0xC4, 0xE2], "a cut VEX"),
        ([0x62, 0xF1, 0x7C], "a cut EVEX"), ([0xF0], "lock alone"), ([0xF3, 0xF2], "two prefixes alone")):
    cut = text.startswith(("a cut", "no ")) or text.endswith("alone")
    S.add("invalid", text, bytes(code), what="decode" if cut else "run")
S.add("invalid", "ud2 (AMD)", bytes([0x0F, 0x0B]), vendor="amd")
S.add("invalid", "ud0 (AMD takes no ModRM)", bytes([0x0F, 0xFF, 0xC0]), vendor="amd")
S.add("invalid", "salc (AMD)", bytes([0xD6]), vendor="amd")
S.add("invalid", "pfadd (AMD)", bytes([0x0F, 0x0F, 0xC1, 0x9E]), vendor="amd")
S.add("invalid", "vprotb (AMD)", bytes([0x8F, 0xE8, 0x78, 0xC0, 0xC1, 0x03]), vendor="amd")
S.add("invalid", "clzero (AMD)", bytes([0x0F, 0x01, 0xFC]), vendor="amd")
S.add("invalid", "vmmcall (AMD)", bytes([0x0F, 0x01, 0xD9]), vendor="amd")
S.add("invalid", "pop (8F /1 on a register, AMD)", bytes([0x8F, 0xC8]), vendor="amd")
S.add("invalid", "ud2 with every choice wished", bytes([0x0F, 0x0B]), wish=1, number=1)
S.add("invalid", "0F 04 with every choice wished", bytes([0x0F, 0x04]), wish=1, number=1)
S.add("invalid", "EVEX with every choice wished", bytes([0x62, 0xF1, 0x7C, 0x48, 0x58, 0xC1]),
      wish=1, number=1)
S.add("invalid", "lock add edx, ecx with every choice wished", ins([0x01], RCX, RDX, pre=[0xF0]),
      wish=1, number=1)
# Encodings that the decoder leaves to a choice, or to an extension that the model omits.
for code, text, vendor in (
        ([0x0F, 0xAE, 0xC8], "fxrstor on a register", "intel"),
        ([0x0F, 0xAE, 0xE0], "xsave on a register", "intel"),
        ([0x66, 0x0F, 0xAE, 0x3B], "clflushopt [rbx] (no CLFLUSHOPT)", "intel"),
        ([0x66, 0x0F, 0xAE, 0x33], "clwb [rbx] (no CLWB)", "intel"),
        ([0xF3, 0x0F, 0xAE, 0xE0], "ptwrite eax (no PTWRITE)", "intel"),
        ([0x66, 0x0F, 0xAE, 0xF8], "66 sfence", "amd"),
        ([0xF3, 0x41, 0x90], "pause with REX.B", "amd"),
        ([0xF3, 0x41, 0x90], "pause with REX.B", "intel"),
        ([0xC4, 0xE3, 0x7D, 0x00, 0xC1, 0x1B], "vpermq without W", "amd"),
        ([0xC4, 0xE3, 0x7D, 0x00, 0xC1, 0x1B], "vpermq without W", "intel"),
        ([0xC4, 0xE3, 0x7D, 0x01, 0xC1, 0x1B], "vpermpd without W", "amd"),
        ([0x66, 0xF2, 0x0F, 0x38, 0xF0, 0x03], "66 F2 0F 38 F0 (crc32 or movbe)", "intel"),
        ([0x66, 0xF2, 0x0F, 0x38, 0xF1, 0x03], "66 F2 0F 38 F1 (crc32 or movbe)", "amd"),
        ([0xC4, 0xE3, 0x79, 0x5C, 0xC1, 0x20], "vfmaddsubps (FMA4)", "amd"),
        ([0x8F, 0xE9, 0x78, 0x01, 0xC9], "blcfill (TBM)", "amd")):
    for wish in (0, 1):
        S.add("invalid", text + (", %s" % vendor) + (" with every choice wished" if wish else ""),
              bytes(code), vendor=vendor, wish=wish, number=wish)

# ## 32-bit code in long mode

for code, text in (
        ([0x40], "inc eax"), ([0x4F], "dec edi"), ([0x66, 0x41], "inc cx"),
        ([0x06], "push es"), ([0x1F], "pop ds"), ([0x60], "pushad"), ([0x61], "popad"),
        ([0x27], "daa"), ([0x2F], "das"), ([0x37], "aaa"), ([0x3F], "aas"), ([0xD4, 0x0A], "aam"),
        ([0xD4, 0x00], "aam 0 (#DE)"), ([0xD5, 0x0A], "aad"), ([0xD6], "salc"), ([0xCE], "into"),
        ([0x62, 0x03], "bound eax, [ebx]"), ([0x82, 0xC0, 0x01], "add al, 1 (82)"),
        ([0x63, 0xC8], "arpl ax, cx"), ([0xC4, 0x03], "les eax, [ebx]"),
        ([0xC5, 0x03], "lds eax, [ebx]"), ([0xC5, 0xF8, 0x77], "vzeroupper"),
        ([0x9A, 0, 0, 0, 0, 0x23, 0], "call far 0x23:0"), ([0xEA, 0, 0, 0, 0, 0x23, 0], "jmp far 0x23:0"),
        ([0x48], "dec eax (no REX)"), ([0x48, 0x89, 0xC8], "dec eax; mov eax, ecx (one instruction is run)"),
        ([0x89, 0xC8], "mov eax, ecx"), ([0x8B, 0x03], "mov eax, [ebx]"),
        ([0x67, 0x8B, 0x07], "mov eax, [bx] (16-bit address)"),
        ([0x67, 0x8B, 0x42, 0x10], "mov eax, [bp+si+0x10]"),
        ([0x8B, 0x04, 0x8B], "mov eax, [ebx+ecx*4]"), ([0xA1, 0x78, 0x56, 0x34, 0x12], "mov eax, [0x12345678]"),
        ([0x50], "push eax"), ([0x66, 0x50], "push ax"), ([0x58], "pop eax"), ([0xC3], "ret"),
        ([0xE8, 0x00, 0x01, 0x00, 0x00], "call +0x100"), ([0xFF, 0xD0], "call eax"),
        ([0xE3, 0x05], "jecxz +5"), ([0x67, 0xE3, 0x05], "jcxz +5"), ([0x9C], "pushfd"), ([0x9D], "popfd"),
        ([0xC9], "leave"), ([0xA5], "movsd"), ([0xF3, 0xAB], "rep stosd"), ([0x0F, 0xA2], "cpuid"),
        ([0x0F, 0x05], "syscall (invalid on Intel)"), ([0x0F, 0x34], "sysenter"),
        ([0xCD, 0x80], "int 0x80"), ([0x0F, 0x0B], "ud2"), ([0x0F, 0xC8], "bswap eax"),
        ([0xF7, 0xF1], "div ecx")):
    extra = {RCX: 3} if text in ("rep stosd", "div ecx") else {}
    if text == "div ecx":
        extra = {RAX: 1000, RDX: 0, RCX: 7}
    S.add("mode32", text, bytes(code), wide=False, rip=0x8049000, regs=extra)
S.add("mode32", "syscall (AMD)", bytes([0x0F, 0x05]), wide=False, rip=0x8049000, vendor="amd")
S.add("mode32", "sysenter (AMD: #UD in long mode)", bytes([0x0F, 0x34]), wide=False, rip=0x8049000,
      vendor="amd")

# ## SSE and AVX

X = lambda n: "xmm%d" % n
Y = lambda n: "ymm%d" % n
ALIGNED = {RBX: 0x123456789AC0}
for pre, op, name, aligned in ((b"", 0x28, "movaps", True), (b"", 0x10, "movups", False),
                               (b"\x66", 0x6F, "movdqa", True), (b"\xF3", 0x6F, "movdqu", False)):
    S.add("sse", "%s xmm1, xmm9" % name, ins([0x0F, op], 1, 9, pre=pre))
    S.add("sse", "%s xmm2, [rbx]" % name, ins([0x0F, op], 2, Mem(RBX), pre=pre), regs=ALIGNED)
    S.add("sse", "%s [rbx], xmm3" % name, ins([0x0F, op + (1 if op < 0x30 else 0x10)], 3, Mem(RBX), pre=pre),
          regs=ALIGNED)
    S.add("sse", "%s xmm2, [rbx+1] (%s)" % (name, "misaligned: #GP" if aligned else "unaligned"),
          ins([0x0F, op], 2, Mem(RBX, disp=1), pre=pre), regs=ALIGNED)
for op, name in ((0xFC, "paddb"), (0xFD, "paddw"), (0xFE, "paddd"), (0xD4, "paddq"), (0xFA, "psubd"),
                 (0xEF, "pxor"), (0xDB, "pand"), (0xEB, "por"), (0xDF, "pandn"), (0x74, "pcmpeqb"),
                 (0x66, "pcmpgtd"), (0xDC, "paddusb"), (0xED, "paddsw"), (0xD5, "pmullw"),
                 (0xF4, "pmuludq"), (0x60, "punpcklbw"), (0x6D, "punpckhqdq"), (0x63, "packsswb")):
    a, b = S.rng.below(16), S.rng.below(16)
    S.add("sse", "%s %s, %s" % (name, X(a), X(b)), ins([0x0F, op], a, b, pre=[0x66]))
S.add("sse", "paddd xmm1, [rbx]", ins([0x0F, 0xFE], 1, Mem(RBX), pre=[0x66]), regs=ALIGNED)
S.add("sse", "paddd xmm1, [rbx+4] (misaligned: #GP)", ins([0x0F, 0xFE], 1, Mem(RBX, disp=4), pre=[0x66]),
      regs=ALIGNED)
S.add("sse", "pshufd xmm1, xmm2, 0x1b", ins([0x0F, 0x70], 1, 2, imm=[0x1B], pre=[0x66]))
S.add("sse", "pshufb xmm1, xmm2", ins([0x0F, 0x38, 0x00], 1, 2, pre=[0x66]))
S.add("sse", "pslld xmm1, 5", ins([0x0F, 0x72], 6, 1, imm=[5], pre=[0x66]))
S.add("sse", "psrlq xmm1, xmm2", ins([0x0F, 0xD3], 1, 2, pre=[0x66]))
S.add("sse", "psrldq xmm1, 3", ins([0x0F, 0x73], 3, 1, imm=[3], pre=[0x66]))
S.add("sse", "pmovmskb eax, xmm5", ins([0x0F, 0xD7], RAX, 5, pre=[0x66]))
S.add("sse", "movd xmm1, ecx", ins([0x0F, 0x6E], 1, RCX, pre=[0x66]))
S.add("sse", "movq xmm1, rcx", ins([0x0F, 0x6E], 1, RCX, 64, pre=[0x66]))
S.add("sse", "movq rcx, xmm1", ins([0x0F, 0x7E], 1, RCX, 64, pre=[0x66]))
S.add("sse", "movq xmm1, xmm2 (F3 0F 7E)", ins([0x0F, 0x7E], 1, 2, pre=[0xF3]))
S.add("sse", "movss xmm1, xmm2", ins([0x0F, 0x10], 1, 2, pre=[0xF3]))
S.add("sse", "movsd xmm1, [rbx]", ins([0x0F, 0x10], 1, Mem(RBX), pre=[0xF2]))
S.add("sse", "movlps [rbx], xmm1", ins([0x0F, 0x13], 1, Mem(RBX)))
S.add("sse", "movhlps xmm1, xmm2", ins([0x0F, 0x12], 1, 2))
S.add("sse", "movntdq [rbx], xmm1", ins([0x0F, 0xE7], 1, Mem(RBX), pre=[0x66]), regs=ALIGNED)
S.add("sse", "xorps xmm1, xmm1", ins([0x0F, 0x57], 1, 1))
S.add("sse", "andpd xmm1, xmm2", ins([0x0F, 0x54], 1, 2, pre=[0x66]))
S.add("sse", "unpcklps xmm1, xmm2", ins([0x0F, 0x14], 1, 2))
S.add("sse", "shufps xmm1, xmm2, 0x4e", ins([0x0F, 0xC6], 1, 2, imm=[0x4E]))
S.add("sse", "pextrw eax, xmm1, 3", ins([0x0F, 0xC5], RAX, 1, imm=[3], pre=[0x66]))
S.add("sse", "pinsrd xmm1, ecx, 2", ins([0x0F, 0x3A, 0x22], 1, RCX, imm=[2], pre=[0x66]))
S.add("sse", "ptest xmm1, xmm2", ins([0x0F, 0x38, 0x17], 1, 2, pre=[0x66]))
S.add("sse", "pcmpeqq xmm1, xmm1", ins([0x0F, 0x38, 0x29], 1, 1, pre=[0x66]))
S.add("sse", "pmaxud xmm1, xmm2", ins([0x0F, 0x38, 0x3F], 1, 2, pre=[0x66]))
S.add("sse", "aesenc xmm1, xmm2", ins([0x0F, 0x38, 0xDC], 1, 2, pre=[0x66]))
S.add("sse", "pclmulqdq xmm1, xmm2, 0x11", ins([0x0F, 0x3A, 0x44], 1, 2, imm=[0x11], pre=[0x66]))
S.add("sse", "addps xmm1, xmm2", ins([0x0F, 0x58], 1, 2))
S.add("sse", "mulsd xmm1, xmm2", ins([0x0F, 0x59], 1, 2, pre=[0xF2]))
S.add("sse", "cvtsi2sd xmm1, rcx", ins([0x0F, 0x2A], 1, RCX, 64, pre=[0xF2]))
S.add("sse", "cvttsd2si eax, xmm1", ins([0x0F, 0x2C], RAX, 1, pre=[0xF2]))
S.add("sse", "ucomiss xmm1, xmm2", ins([0x0F, 0x2E], 1, 2))
S.add("sse", "sqrtpd xmm1, xmm2", ins([0x0F, 0x51], 1, 2, pre=[0x66]))
S.add("sse", "ldmxcsr [rbx]", ins([0x0F, 0xAE], 2, Mem(RBX)))
S.add("sse", "stmxcsr [rbx]", ins([0x0F, 0xAE], 3, Mem(RBX)))
S.add("avx", "vmovdqa ymm1, ymm2", vex(1, 1, 0x6F, 1, 0, 2, length=1))
S.add("avx", "vmovdqu ymm1, [rbx]", vex(2, 1, 0x6F, 1, 0, Mem(RBX), length=1))
S.add("avx", "vmovdqa [rbx], ymm9", vex(1, 1, 0x7F, 9, 0, Mem(RBX), length=1), regs=ALIGNED)
S.add("avx", "vmovdqa ymm1, [rbx+16] (misaligned: #GP)", vex(1, 1, 0x6F, 1, 0, Mem(RBX, disp=16), length=1),
      regs=ALIGNED)
S.add("avx", "vmovaps xmm1, xmm2 (clears the upper half)", vex(0, 1, 0x28, 1, 0, 2))
S.add("avx", "vpaddd ymm1, ymm2, ymm3", vex(1, 1, 0xFE, 1, 2, 3, length=1))
S.add("avx", "vpaddq xmm1, xmm2, xmm13", vex(1, 1, 0xD4, 1, 2, 13))
S.add("avx", "vpxor ymm8, ymm9, ymm10", vex(1, 1, 0xEF, 8, 9, 10, length=1))
S.add("avx", "vpand ymm1, ymm2, [rbx]", vex(1, 1, 0xDB, 1, 2, Mem(RBX), length=1))
S.add("avx", "vpsubb xmm1, xmm2, xmm3", vex(1, 1, 0xF8, 1, 2, 3))
S.add("avx", "vpcmpeqd ymm1, ymm2, ymm2", vex(1, 1, 0x76, 1, 2, 2, length=1))
S.add("avx", "vpshufb ymm1, ymm2, ymm3", vex(1, 2, 0x00, 1, 2, 3, length=1))
S.add("avx", "vpermq ymm1, ymm2, 0x1b", vex(1, 3, 0x00, 1, 0, 2, length=1, w=1, imm=[0x1B]))
S.add("avx", "vpbroadcastd ymm1, xmm2", vex(1, 2, 0x58, 1, 0, 2, length=1))
S.add("avx", "vinserti128 ymm1, ymm2, xmm3, 1", vex(1, 3, 0x38, 1, 2, 3, length=1, imm=[1]))
S.add("avx", "vextracti128 xmm1, ymm2, 1", vex(1, 3, 0x39, 2, 0, 1, length=1, imm=[1]))
S.add("avx", "vpslld ymm1, ymm2, 7", vex(1, 1, 0x72, 6, 1, 2, length=1, imm=[7]))
S.add("avx", "vpsllvd ymm1, ymm2, ymm3", vex(1, 2, 0x47, 1, 2, 3, length=1))
S.add("avx", "vpmovmskb eax, ymm2", vex(1, 1, 0xD7, RAX, 0, 2, length=1))
S.add("avx", "vmovd xmm1, ecx", vex(1, 1, 0x6E, 1, 0, RCX))
S.add("avx", "vmovq rcx, xmm1", vex(1, 1, 0x7E, 1, 0, RCX, w=1))
S.add("avx", "vxorps ymm1, ymm1, ymm1", vex(0, 1, 0x57, 1, 1, 1, length=1))
S.add("avx", "vandnpd ymm1, ymm2, ymm3", vex(1, 1, 0x55, 1, 2, 3, length=1))
S.add("avx", "vperm2f128 ymm1, ymm2, ymm3, 0x31", vex(1, 3, 0x06, 1, 2, 3, length=1, imm=[0x31]))
S.add("avx", "vaddps ymm1, ymm2, ymm3", vex(0, 1, 0x58, 1, 2, 3, length=1))
S.add("avx", "vfmadd213sd xmm1, xmm2, xmm3", vex(1, 2, 0xA9, 1, 2, 3, w=1))
S.add("avx", "vzeroupper", bytes([0xC5, 0xF8, 0x77]))
S.add("avx", "vzeroall", bytes([0xC5, 0xFC, 0x77]))
S.add("avx", "vptest ymm1, ymm2", vex(1, 2, 0x17, 1, 0, 2, length=1))
S.add("avx", "vpaddd ymm1, ymm2, ymm3 (vvvv with VEX.W ignored)", vex(1, 1, 0xFE, 1, 2, 3, length=1, w=1))
S.add("avx", "vmovdqa ymm1, ymm2 (vvvv not 1111: #UD)", vex(1, 1, 0x6F, 1, 3, 2, length=1))

# ## Results that the manuals leave undefined, as the processor has them and as freely as its
# ## vendor's profile admits

for vendor in ("intel", "amd"):
    for free in (0, 1):
        kw = dict(vendor=vendor, wish=free, number=free * (0x155 + S.small(0x10000)))
        tag = " (%s%s)" % (vendor, ", free" if free else "")
        S.add("undefined", "and eax, ecx" + tag, ins([0x21], RCX, RAX), **kw)
        S.add("undefined", "mul rcx" + tag, ins([0xF7], 4, RCX, 64), **kw)
        S.add("undefined", "imul eax, ecx, 100" + tag, ins([0x6B], RAX, RCX, imm=[100]), **kw)
        S.add("undefined", "div ecx" + tag, ins([0xF7], 6, RCX), regs={RDX: 1, RCX: 0x80000001}, **kw)
        S.add("undefined", "idiv cl" + tag, ins([0xF6], 7, RCX, 8), regs={RAX: 100, RCX: 7}, **kw)
        S.add("undefined", "shl eax, 5" + tag, ins([0xC1], 4, RAX, imm=[5]), **kw)
        S.add("undefined", "shr rax, cl" + tag, ins([0xD3], 5, RAX, 64), regs={RCX: 33}, **kw)
        S.add("undefined", "sar ax, 3" + tag, ins([0xC1], 7, RAX, 16, [3]), **kw)
        S.add("undefined", "rol eax, 9" + tag, ins([0xC1], 0, RAX, imm=[9]), **kw)
        S.add("undefined", "rcr rax, cl" + tag, ins([0xD3], 3, RAX, 64), regs={RCX: 5}, **kw)
        S.add("undefined", "shld eax, ecx, 9" + tag, ins([0x0F, 0xA4], RCX, RAX, imm=[9]), **kw)
        S.add("undefined", "shrd ax, cx, 20" + tag, ins([0x0F, 0xAC], RCX, RAX, 16, [20]), **kw)
        S.add("undefined", "bt eax, ecx" + tag, ins([0x0F, 0xA3], RCX, RAX), **kw)
        S.add("undefined", "bsf eax, ecx" + tag, ins([0x0F, 0xBC], RAX, RCX), **kw)
        S.add("undefined", "bsr eax, ecx (of zero)" + tag, ins([0x0F, 0xBD], RAX, RCX), regs={RCX: 0}, **kw)
        S.add("undefined", "tzcnt eax, ecx" + tag, ins([0x0F, 0xBC], RAX, RCX, pre=[0xF3]), **kw)
        S.add("undefined", "lzcnt eax, ecx" + tag, ins([0x0F, 0xBD], RAX, RCX, pre=[0xF3]), **kw)
        S.add("undefined", "andn eax, ecx, edx" + tag, vex(0, 2, 0xF2, RAX, RCX, RDX), **kw)
        S.add("undefined", "bswap cx" + tag, ins([0x0F, 0xC8], opreg=RCX, size=16), **kw)
        S.add("undefined", "mov eax, [rbx]" + tag, ins([0x8B], RAX, Mem(RBX)), **kw)
        S.add("undefined", "push rax" + tag, ins([0x50], opreg=RAX), **kw)
        S.add("undefined", "rep movsb (rcx = 2)" + tag, ins([0xA4], size=8, pre=[0xF3]), regs={RCX: 2}, **kw)

# ## Page faults

PAGE = 0x7F1234567
EDGE = PAGE << 12
S.add("fault", "mov eax, [rbx] (not mapped)", ins([0x8B], RAX, Mem(RBX)), regs={RBX: EDGE + 0x10},
      unmapped=PAGE)
S.add("fault", "mov [rbx], eax (not mapped)", ins([0x89], RAX, Mem(RBX)), regs={RBX: EDGE + 0x10},
      unmapped=PAGE)
S.add("fault", "mov eax, [rbx] (the last byte is not mapped)", ins([0x8B], RAX, Mem(RBX)),
      regs={RBX: EDGE - 1}, unmapped=PAGE)
S.add("fault", "add [rbx], eax (the last byte is not mapped)", ins([0x01], RAX, Mem(RBX)),
      regs={RBX: EDGE - 3}, unmapped=PAGE)
S.add("fault", "push rax (the stack is not mapped)", ins([0x50], opreg=RAX), regs={RSP: EDGE + 0x1000},
      unmapped=PAGE)
S.add("fault", "call +0 (the stack is not mapped)", ins([0xE8], imm=le(0, 4)), regs={RSP: EDGE + 0x1000},
      unmapped=PAGE)
S.add("fault", "ret (the stack is not mapped)", ins([0xC3]), regs={RSP: EDGE}, unmapped=PAGE)
S.add("fault", "nop (the code is not mapped)", ins([0x90]), rip=EDGE + 0x100, unmapped=PAGE)
S.add("fault", "mov eax, 1 (its last bytes are not mapped)", ins([0xB8], opreg=RAX, imm=le(1, 4)),
      rip=EDGE - 2, unmapped=PAGE)
S.add("fault", "movs (the target is not mapped)", ins([0xA5]), regs={RDI: EDGE + 8}, unmapped=PAGE)
S.add("fault", "rep movsb (the source page ends, rcx = 4)", ins([0xA4], size=8, pre=[0xF3]),
      regs={RSI: EDGE - 2, RCX: 4}, unmapped=PAGE, flags=0)
S.add("fault", "lock add [rbx], eax (not mapped)", ins([0x01], RAX, Mem(RBX), pre=[0xF0]),
      regs={RBX: EDGE + 0x10}, unmapped=PAGE)
S.add("fault", "jmp +0x1000 (the target is not mapped)", ins([0xE9], imm=le(0x1000, 4)),
      rip=EDGE - 0x1000, unmapped=PAGE)

if __name__ == "__main__":
    sys.stdout.write("# Written by gen.py. Do not edit.\n")
    sys.stdout.write("\n".join(S.lines) + "\n")
    sys.stderr.write("%d samples: %s\n" % (len(S.lines), ", ".join(
        "%s %d" % (k, v) for k, v in S.count.items())))
