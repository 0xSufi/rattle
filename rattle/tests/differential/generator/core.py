# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""The typed core: types, expressions that carry their type and range, statements and scopes.

Every integer expression knows an interval that holds its value. A plain `+`, `-`, `*`, `/`, `%`, `<<`, `>>`
or index is written only where those intervals show that it can't overflow, divide by zero, shift too far or
leave its array, so no program panics, with overflow checks on or off.
"""

from contextlib import contextmanager

from .rng import forked


class Ty:
    """A type. Two are equal if they are written the same."""

    name = ""

    def __eq__(self, other):
        return isinstance(other, Ty) and self.name == other.name

    def __hash__(self):
        return hash(self.name)


class IntT(Ty):
    def __init__(self, name, bits, signed):
        self.name, self.bits, self.signed = name, bits, signed
        self.lo = -(1 << (bits - 1)) if signed else 0
        self.hi = (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1

    def wrap(self, value):
        value &= (1 << self.bits) - 1
        return value - (1 << self.bits) if self.signed and value > self.hi else value

    def holds(self, low, high):
        return self.lo <= low and high <= self.hi


class PlainT(Ty):
    def __init__(self, name):
        self.name = name


class TupT(Ty):
    def __init__(self, elems):
        self.elems = elems
        self.name = "(%s)" % ", ".join(e.name for e in elems)


class ArrT(Ty):
    def __init__(self, elem, n):
        self.elem, self.n = elem, n
        self.name = "[%s; %d]" % (elem.name, n)


class OptT(Ty):
    def __init__(self, elem):
        self.elem = elem
        self.name = "Option<%s>" % elem.name


class StructT(Ty):
    def __init__(self, name, fields, derives):
        self.name, self.fields, self.derives = name, fields, derives


class EnumT(Ty):
    """Each variant is a name, a kind (`unit`, `tuple` or `struct`) and its fields."""

    def __init__(self, name, variants, derives):
        self.name, self.variants, self.derives = name, variants, derives


I8, I16, I32, I64, I128 = (IntT("i%d" % b, b, True) for b in (8, 16, 32, 64, 128))
U8, U16, U32, U64, U128 = (IntT("u%d" % b, b, False) for b in (8, 16, 32, 64, 128))
ISIZE, USIZE = IntT("isize", 64, True), IntT("usize", 64, False)
INTS = [I8, I16, I32, I64, I128, ISIZE, U8, U16, U32, U64, U128, USIZE]
NARROW = [I8, I16, I32, I64, ISIZE, U8, U16, U32, U64, USIZE]
BOOL, CHAR = PlainT("bool"), PlainT("char")
UNSIGNED_OF = {I8: U8, I16: U16, I32: U32, I64: U64, I128: U128, ISIZE: USIZE}
SIGNED_OF = {v: k for k, v in UNSIGNED_OF.items()}
CHARS = ["'a'", "'Z'", "'0'", "'9'", "' '", "'~'", "'q'", "'\\u{e9}'", "'\\u{3b1}'", "'\\u{1f600}'", "'\\n'", "'_'"]

# `From` between integers: each type with those that it converts to without loss.
LOSSLESS = {
    U8: [U16, U32, U64, U128, USIZE, I16, I32, I64, I128, ISIZE],
    U16: [U32, U64, U128, USIZE, I32, I64, I128],
    U32: [U64, U128, I64, I128],
    U64: [U128, I128],
    I8: [I16, I32, I64, I128, ISIZE],
    I16: [I32, I64, I128, ISIZE],
    I32: [I64, I128],
    I64: [I128],
}


class Ex:
    """An expression: its text, its type, an interval that holds its value, and whether it needs no parentheses."""

    __slots__ = ("c", "ty", "lo", "hi", "atom")

    def __init__(self, c, ty, lo=None, hi=None, atom=False):
        self.c, self.ty, self.atom = c, ty, atom
        if isinstance(ty, IntT):
            self.lo = ty.lo if lo is None else max(lo, ty.lo)
            self.hi = ty.hi if hi is None else min(hi, ty.hi)
            assert self.lo <= self.hi, (c, lo, hi)
        else:
            self.lo = self.hi = None


def P(ex):
    """The expression's text, as an operand or a receiver."""
    return ex.c if ex.atom else "(%s)" % ex.c


def operand(code):
    """Text that can stand before `as`, `.` or a `{`: it gets parentheses if it has a space or a brace outside
    every bracket."""
    depth = 0
    for at, char in enumerate(code):
        if char in "([{":
            if char == "{" and depth == 0:
                return "(%s)" % code
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0 and char == ")" and at == len(code) - 1 and code[0] == "(":
                return code
        elif char == " " and depth == 0:
            return "(%s)" % code
    return code


def H(ex):
    """The expression's text, where a `{` would be taken for the start of a block: after `if`, `while` or `match`."""
    return "(%s)" % ex.c if "{" in ex.c else ex.c


class Var:
    """A variable. `ref` is 0 for a value, 1 for a `&` and 2 for a `&mut`."""

    def __init__(self, name, ty, mut=False, lo=None, hi=None, ref=0):
        self.name, self.ty, self.mut, self.ref = name, ty, mut, ref
        self.lo, self.hi = lo, hi
        self.frozen = False  # It can't be assigned for now.
        self.hidden = False  # It can't be read for now.
        self.used = False


class Fn:
    def __init__(self, name, params, ret, cost):
        self.name, self.params, self.ret, self.cost = name, params, ret, cost
        self.called = False
        self.has_mut = any(kind == "mut" for kind, _ in params)


class Prog:
    """What the sections of one program share."""

    def __init__(self, feats):
        self.feats = feats
        self.used = set()
        self.tags = 0
        self.wide_trace = False
        self.text_trace = False


INT_PRODUCTIONS = [
    ("leaf", None, 12),
    ("wrap", "wrapping", 12),
    ("plain", "plain_ops", 14),
    ("bit", "bitops", 8),
    ("shift", "shifts", 8),
    ("cast", "casts", 12),
    ("div", "divs", 7),
    ("checked", "checked", 6),
    ("sat", "saturating", 5),
    ("meth", "int_methods", 7),
    ("unary", None, 4),
    ("if", None, 4),
    ("match", "matches", 3),
    ("block", "shadowing", 2),
    ("call", None, 6),
    ("const", "consts", 3),
    ("char", "chars", 2),
    ("float", "floats", 2),
]

STATEMENTS = [
    ("let", None, 22),
    ("let_agg", None, 10),
    ("trace", None, 8),
    ("assign", None, 14),
    ("if", None, 8),
    ("match", "matches", 6),
    ("for", "loops", 7),
    ("while", "loops", 4),
    ("loop_value", "loops", 3),
    ("label", "labels", 3),
    ("scope", "shadowing", 4),
    ("call_mut", "refs", 4),
    ("swap", "refs", 2),
    ("agg", None, 5),
]

BUDGET = 260  # How many values a section may trace as it runs, more or less.


class Core:
    """The generator of one section: its items, its body, and what is in scope."""

    def __init__(self, prog, k, rng):
        self.p, self.k, self.r = prog, k, rng
        self.items = []  # Each is a list of lines.
        self.buf, self.ind = [], 1
        self.scopes = [[]]
        self.names = 0
        self.fns, self.consts, self.types = [], [], []
        self.mult, self.cost = 1, 0
        self.loops = []  # The kind of each loop around this point, and its label if any.
        self.statements = 0

    # Features, names and output.

    def on(self, feature):
        if feature in self.p.feats:
            self.p.used.add(feature)
            return True
        return False

    def name(self, prefix="v"):
        self.names += 1
        return "%s%d" % (prefix, self.names)

    def tag(self):
        self.p.tags += 1
        return self.p.tags

    def e(self, line):
        self.buf.append("    " * self.ind + line)
        self.statements += 1

    @contextmanager
    def blk(self, head, tail="}", flush=True):
        """A block with a scope of its own. With `flush`, it ends by tracing its variables that nothing read."""
        self.e(head)
        self.ind += 1
        self.scopes.append([])
        try:
            yield
        finally:
            if flush:
                self.flush_scope()
            self.scopes.pop()
            self.ind -= 1
            self.e(tail)

    @contextmanager
    def item(self):
        """An item at the top level, which sees none of the section's variables."""
        saved = (self.buf, self.ind, self.scopes, self.mult, self.cost, self.loops)
        self.buf, self.ind, self.scopes, self.mult, self.cost, self.loops = [], 0, [[]], 1, 0, []
        try:
            yield
        finally:
            self.items.append(self.buf)
            self.item_cost = self.cost
            self.buf, self.ind, self.scopes, self.mult, self.cost, self.loops = saved

    @contextmanager
    def loop(self, kind, count, label=None):
        self.loops.append((kind, label))
        self.mult *= max(count, 1)
        try:
            yield
        finally:
            self.mult //= max(count, 1)
            self.loops.pop()

    def room(self, need=1):
        return self.cost + need * self.mult <= BUDGET

    # Scopes.

    def declare(self, name, ty, mut=False, lo=None, hi=None, ref=0):
        var = Var(name, ty, mut, lo, hi, ref)
        self.scopes[-1].append(var)
        return var

    def scan(self):
        """The variables in scope, innermost first."""
        seen = set()
        for scope in reversed(self.scopes):
            for var in reversed(scope):
                if var.name not in seen:
                    seen.add(var.name)
                    yield var

    def _leaves(self, var, code, ty, lo, hi, want, out, depth, whole=None):
        if ty == want:
            out.append((whole or code, lo, hi, var))
        if depth >= 3:
            return
        if isinstance(ty, TupT):
            for at, elem in enumerate(ty.elems):
                self._leaves(var, "%s.%d" % (code, at), elem, None, None, want, out, depth + 1)
        elif isinstance(ty, ArrT) and ty.n <= 6:
            for at in range(ty.n):
                self._leaves(var, "%s[%d]" % (code, at), ty.elem, None, None, want, out, depth + 1)
        elif isinstance(ty, StructT):
            for field, elem in ty.fields:
                self._leaves(var, "%s.%s" % (code, field), elem, None, None, want, out, depth + 1)

    def readable(self, want):
        """Every place of this type that can be read: its text, its interval and its variable."""
        out = []
        for var in self.scan():
            if not var.hidden:
                whole = "(*%s)" % var.name if var.ref else var.name
                self._leaves(var, var.name, var.ty, var.lo, var.hi, want, out, 0, whole)
        return out

    def writable(self, want):
        out = []
        for var in self.scan():
            if not var.hidden and not var.frozen and (var.ref == 2 or (var.mut and not var.ref)):
                whole = "*%s" % var.name if var.ref else var.name
                self._leaves(var, var.name, var.ty, var.lo, var.hi, want, out, 0, whole)
        return out

    def flush_scope(self):
        for var in self.scopes[-1]:
            if not var.used and not var.hidden and not var.name.startswith("_"):
                current = next((v for v in self.scan() if v.name == var.name), None)
                if current is var and self.room(4):
                    self.trace_var(var)

    # Types and literals.

    def ity(self):
        ty = self.r.pick(INTS)
        if ty.bits == 128 and not self.on("wide"):
            ty = I64 if ty.signed else U64
        return ty

    def narrow_ity(self):
        return self.r.pick(NARROW)

    def small_ity(self):
        return self.r.pick([I8, I16, I32, U8, U16, U32])

    def pick_val(self, ty):
        k = self.r.below(16)
        bits = self.r.below(1 << 64) | (self.r.below(1 << 64) << 64)
        if k < 3:
            return bits % (min(20, ty.hi) + 1)
        if k == 3:
            return ty.hi
        if k == 4:
            return ty.lo
        if k == 5:
            return ty.hi - bits % 3
        if k == 6:
            return ty.lo + bits % 3
        if k == 7 and ty.signed:
            return -(1 + bits % 20)
        if k == 8:
            return (1 << (bits % (ty.bits - (1 if ty.signed else 0)))) - (bits >> 70) % 2
        if k == 9:
            return ty.wrap(0x5555_5555_5555_5555_5555_5555_5555_5555 << (bits % 2))
        if k == 10:
            return ty.wrap(bits) % 256 if not ty.signed else ty.wrap(bits) % 128
        return ty.wrap(bits)

    def lit(self, ty, value):
        """An integer literal with its suffix. One below zero comes in parentheses."""
        assert ty.lo <= value <= ty.hi, (ty.name, value)
        style = self.r.below(12)
        if value < 0:
            return "(%d%s)" % (value, ty.name)
        if style < 3 and self.on("literals"):
            if style == 0:
                return "0x%x%s" % (value, ty.name)
            if style == 1 and value < (1 << 16):
                return "0b%s_%s" % (bin(value)[2:], ty.name)
            if style == 2:
                digits = "%d" % value
                return "%s_%s" % (digits, ty.name) if len(digits) < 4 else "%s_%s%s" % (digits[:-3], digits[-3:], ty.name)
        return "%d%s" % (value, ty.name)

    def literal(self, ty, low=None, high=None):
        if low is None:
            value = self.pick_val(ty)
        else:
            k = self.r.below(4)
            value = low if k == 0 else high if k == 1 else self.r.between(low, high)
        return Ex(self.lit(ty, value), ty, value, value, True)

    # Integer expressions.

    def leaf(self, ty):
        k = self.r.below(100)
        places = self.readable(ty)
        if places and k < 70:
            code, lo, hi, var = self.r.pick(places)
            var.used = True
            return Ex(code, ty, lo, hi, True)
        return self.literal(ty)

    @forked
    def int(self, ty, d):
        """An expression of this integer type, at most `d` operators deep."""
        if d <= 0:
            return self.leaf(ty)
        kind = self.r.weighted(INT_PRODUCTIONS)
        feature = next(f for k, f, _ in INT_PRODUCTIONS if k == kind)
        if feature and not self.on(feature):
            return self.leaf(ty)
        return getattr(self, "int_" + kind)(ty, d - 1)

    def int_leaf(self, ty, d):
        return self.leaf(ty)

    def int_wrap(self, ty, d):
        k = self.r.below(10)
        a = self.int(ty, d)
        if k < 7:
            op = ["wrapping_add", "wrapping_sub", "wrapping_mul"][k % 3]
            return Ex("%s.%s(%s)" % (P(a), op, self.int(ty, d).c), ty, atom=True)
        if k == 7:
            return Ex("%s.wrapping_neg()" % P(a), ty, atom=True)
        if k == 8 and ty.signed:
            return Ex("%s.wrapping_abs()" % P(a), ty, atom=True)
        return Ex("%s.wrapping_pow(%du32)" % (P(a), self.r.below(6)), ty, atom=True)

    def int_plain(self, ty, d):
        op = self.r.pick("++--**")
        a, b = self.int(ty, d), self.int(ty, d)
        for attempt in range(2):
            if op == "+":
                lo, hi = a.lo + b.lo, a.hi + b.hi
            elif op == "-":
                lo, hi = a.lo - b.hi, a.hi - b.lo
            else:
                corners = [a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi]
                lo, hi = min(corners), max(corners)
            if ty.holds(lo, hi):
                return Ex("%s %s %s" % (P(a), op, P(b)), ty, lo, hi)
            if attempt:
                break
            # Narrow both operands so that the result fits.
            if op == "+":
                a = self.bounded(ty, ty.lo // 2, ty.hi // 2, d)
                b = self.bounded(ty, ty.lo // 2, ty.hi // 2, d)
            elif op == "-" and ty.signed:
                a = self.bounded(ty, ty.lo // 2, ty.hi // 2, d)
                b = self.bounded(ty, ty.lo // 2 + 1, ty.hi // 2, d)
            elif op == "-":
                middle = self.r.pick([ty.hi // 2, 100, 1, ty.hi // 3])
                a = self.bounded(ty, middle, ty.hi, d)
                b = self.bounded(ty, 0, middle, d)
            else:
                side = 1 << ((ty.bits - 1) // 2)
                a = self.bounded(ty, -(side - 1) if ty.signed else 0, side - 1, d)
                b = self.bounded(ty, -(side - 1) if ty.signed else 0, side - 1, d)
        op = {"+": "wrapping_add", "-": "wrapping_sub", "*": "wrapping_mul"}[op]
        return Ex("%s.%s(%s)" % (P(a), op, b.c), ty, atom=True)

    def int_bit(self, ty, d):
        k = self.r.below(7)
        a = self.int(ty, d)
        if k == 6:
            lo, hi = (-a.hi - 1, -a.lo - 1) if ty.signed else (ty.hi - a.hi, ty.hi - a.lo)
            return Ex("!%s" % P(a), ty, lo, hi)
        b = self.int(ty, d)
        op = "&|^"[k % 3]
        lo = hi = None
        if a.lo >= 0 and b.lo >= 0:
            lo, hi = 0, min(a.hi, b.hi) if op == "&" else (1 << max(a.hi, b.hi).bit_length()) - 1
        elif op == "&" and (a.lo >= 0 or b.lo >= 0):
            lo, hi = 0, a.hi if a.lo >= 0 else b.hi
        return Ex("%s %s %s" % (P(a), op, P(b)), ty, lo, hi)

    def shift_amount(self, ty, d):
        by = self.ity() if self.r.chance(60) else U32
        return self.bounded(by, 0, min(ty.bits - 1, by.hi), d)

    def int_shift(self, ty, d):
        k = self.r.below(10)
        a = self.int(ty, d)
        if k < 2:
            return Ex("%s << %s" % (P(a), P(self.shift_amount(ty, d))), ty)
        if k < 4:
            s = self.shift_amount(ty, d)
            lo, hi = min(a.lo >> s.lo, a.lo >> s.hi), max(a.hi >> s.lo, a.hi >> s.hi)
            return Ex("%s >> %s" % (P(a), P(s)), ty, lo, hi)
        n = self.int(U32, d)
        if k < 8:
            op = ["wrapping_shl", "wrapping_shr", "rotate_left", "rotate_right"][k - 4]
            return Ex("%s.%s(%s)" % (P(a), op, n.c), ty, atom=True)
        op = "checked_shl" if k == 8 else "checked_shr"
        return Ex("%s.%s(%s).unwrap_or(%s)" % (P(a), op, n.c, self.literal(ty).c), ty, atom=True)

    def cast(self, ex, ty):
        if ty.holds(ex.lo, ex.hi):
            return Ex("%s as %s" % (P(ex), ty.name), ty, ex.lo, ex.hi)
        return Ex("%s as %s" % (P(ex), ty.name), ty)

    def int_cast(self, ty, d):
        k = self.r.below(12)
        if k == 0:
            return Ex("%s as %s" % (P(self.boolean(d)), ty.name), ty, 0, 1)
        if k == 1:
            sources = [s for s, targets in LOSSLESS.items() if ty in targets]
            if sources:
                e = self.int(self.r.pick(sources), d)
                return Ex("%s::from(%s)" % (ty.name, e.c), ty, e.lo, e.hi, True)
        if k == 2:
            e = self.int(self.other_ity(ty), d)
            return Ex("%s::try_from(%s).unwrap_or(%s)" % (ty.name, e.c, self.literal(ty).c), ty, atom=True)
        if k == 3:
            # Through a second type, as in `x as i8 as u64`.
            middle = self.other_ity(ty)
            return self.cast(self.cast(self.int(self.other_ity(middle), d), middle), ty)
        return self.cast(self.int(self.other_ity(ty), d), ty)

    def other_ity(self, ty):
        other = self.ity()
        return other if other != ty else (U16 if ty != U16 else I64)

    def divisor(self, ty, d):
        return self.bounded(ty, 1, self.r.pick([2, 3, 7, 10, 16, 100, ty.hi, ty.hi]) if ty.hi >= 100 else ty.hi, d)

    def euclid(self, op):
        """A wrapping Euclidean division, or the plain one of that name where the switch is off.

        The switch changes one word and no random choice, so that the rest of the program stays as it was.
        """
        if op.endswith("_euclid") and not self.on("wrapping_euclid"):
            return op[:-len("_euclid")]
        return op

    def int_div(self, ty, d):
        k = self.r.below(12)
        a = self.int(ty, d)
        if k < 2:
            b = self.divisor(ty, d)
            return Ex("%s / %s" % (P(a), P(b)), ty, min(a.lo, 0), max(a.hi, 0))
        if k < 4:
            b = self.divisor(ty, d)
            lo = max(a.lo, -(b.hi - 1)) if a.lo < 0 else 0
            hi = min(a.hi, b.hi - 1) if a.hi > 0 else 0
            return Ex("%s %% %s" % (P(a), P(b)), ty, lo, hi)
        if k < 6:
            op = "rem_euclid" if k == 4 else "div_euclid"
            b = self.divisor(ty, d)
            lo, hi = (0, b.hi - 1) if k == 4 else (min(a.lo, 0), max(a.hi, 0))
            return Ex("%s.%s(%s)" % (P(a), op, b.c), ty, lo, hi, True)
        b = self.int(ty, d)
        if k < 9:
            op = self.euclid(["wrapping_div", "wrapping_rem", "wrapping_div_euclid"][k - 6])
            return Ex("%s.%s(%s | 1)" % (P(a), op, P(b)), ty, atom=True)
        op = ["checked_div", "checked_rem", "checked_rem_euclid"][k - 9]
        return Ex("%s.%s(%s).unwrap_or(%s)" % (P(a), op, b.c, self.literal(ty).c), ty, atom=True)

    def int_checked(self, ty, d):
        k = self.r.below(9)
        a = self.int(ty, d)
        if k < 5:
            op = ["checked_add", "checked_sub", "checked_mul", "checked_div", "checked_rem"][k]
            call = "%s.%s(%s)" % (P(a), op, self.int(ty, d).c)
        elif k == 5:
            call = "%s.checked_neg()" % P(a)
        elif k == 6 and ty.signed:
            call = "%s.checked_abs()" % P(a)
        else:
            call = "%s.checked_pow(%du32)" % (P(a), self.r.below(5))
        other = self.literal(ty).c
        form = self.r.below(6)
        if form == 0:
            return Ex("match %s { Some(w) => w, None => %s }" % (call, other), ty)
        if form == 1:
            return Ex("if let Some(w) = %s { w } else { %s }" % (call, other), ty)
        if form == 2:
            return Ex("%s.is_some() as %s" % (call, ty.name), ty, 0, 1)
        if form == 3:
            return Ex("%s.unwrap_or_default()" % call, ty, atom=True)
        return Ex("%s.unwrap_or(%s)" % (call, other), ty, atom=True)

    def int_sat(self, ty, d):
        k = self.r.below(10)
        a = self.int(ty, d)
        if k < 3:
            op = ["saturating_add", "saturating_sub", "saturating_mul"][k]
            return Ex("%s.%s(%s)" % (P(a), op, self.int(ty, d).c), ty, atom=True)
        if k == 3:
            return Ex("%s.saturating_pow(%du32)" % (P(a), self.r.below(5)), ty, atom=True)
        if k < 7:
            op = ["overflowing_add", "overflowing_sub", "overflowing_mul"][k - 4]
            return Ex("%s.%s(%s).0" % (P(a), op, self.int(ty, d).c), ty, atom=True)
        if k < 9:
            op = ["overflowing_add", "overflowing_mul"][k - 7]
            return Ex("%s.%s(%s).1 as %s" % (P(a), op, self.int(ty, d).c, ty.name), ty, 0, 1)
        if ty.signed:
            return Ex("%s.saturating_neg()" % P(a), ty, atom=True)
        return Ex("%s.saturating_sub(%s)" % (P(a), self.int(ty, d).c), ty, atom=True)

    def int_meth(self, ty, d):
        k = self.r.below(16)
        if k < 4:
            source = self.ity()
            op = ["count_ones", "count_zeros", "leading_zeros", "trailing_zeros"][k]
            counted = Ex("%s.%s()" % (P(self.int(source, d)), op), U32, 0, source.bits, True)
            return counted if ty == U32 else self.cast(counted, ty)
        a = self.int(ty, d)
        if k < 7:
            op = ["swap_bytes", "reverse_bits", "to_be"][k - 4]
            return Ex("%s.%s()" % (P(a), op), ty, atom=True)
        if k < 9:
            b = self.int(ty, d)
            if k == 7:
                return Ex("%s.min(%s)" % (P(a), b.c), ty, min(a.lo, b.lo), min(a.hi, b.hi), True)
            return Ex("%s.max(%s)" % (P(a), b.c), ty, max(a.lo, b.lo), max(a.hi, b.hi), True)
        if k == 9:
            low, high = sorted([self.pick_val(ty), self.pick_val(ty)])
            return Ex("%s.clamp(%s, %s)" % (P(a), self.lit(ty, low), self.lit(ty, high)), ty, low, high, True)
        if k == 10 and ty.signed:
            return Ex("%s.signum()" % P(a), ty, -1, 1, True)
        if k == 11:
            unsigned = UNSIGNED_OF.get(ty, ty)
            differ = Ex("%s.abs_diff(%s)" % (P(a), self.int(ty, d).c), unsigned, atom=True)
            return differ if unsigned == ty else self.cast(differ, ty)
        if k == 12:
            return Ex("%s::%s" % (ty.name, self.r.pick(["MAX", "MIN"])), ty, atom=True)
        if k == 13:
            return Ex("%s::from_be_bytes(%s.to_le_bytes())" % (ty.name, P(a)), ty, atom=True)
        if k == 14:
            source = self.ity()
            at = self.r.below(source.bits // 8)
            byte = Ex("%s.to_le_bytes()[%d]" % (P(self.int(source, d)), at), U8, atom=True)
            return byte if ty == U8 else self.cast(byte, ty)
        if not ty.signed:
            return Ex("%s.is_power_of_two() as %s" % (P(a), ty.name), ty, 0, 1)
        return Ex("%s.unsigned_abs() as %s" % (P(a), ty.name), ty)

    def int_unary(self, ty, d):
        a = self.int(ty, d)
        k = self.r.below(3)
        if ty.signed and a.lo > ty.lo and self.on("plain_ops"):
            if k == 0:
                return Ex("%s.abs()" % P(a), ty, 0, max(-a.lo, a.hi), True)
            return Ex("-%s" % P(a), ty, -a.hi, -a.lo)
        if k == 0 and self.on("bitops"):
            lo, hi = (-a.hi - 1, -a.lo - 1) if ty.signed else (ty.hi - a.hi, ty.hi - a.lo)
            return Ex("!%s" % P(a), ty, lo, hi)
        return a

    def int_if(self, ty, d):
        c, a, b = self.boolean(d), self.int(ty, d), self.int(ty, d)
        return Ex("if %s { %s } else { %s }" % (c.c, a.c, b.c), ty, min(a.lo, b.lo), max(a.hi, b.hi))

    def int_match(self, ty, d):
        """A `match` on a narrow integer, by literals, ranges, `|`, `@` and guards that don't overlap."""
        over = self.small_ity()
        subject = self.int(over, d)
        count = self.r.between(2, 4)
        span = over.hi - over.lo
        cuts = sorted({over.lo + self.r.below(span) for _ in range(2 * count)} | {self.pick_val(over) for _ in range(2)})
        arms, lo, hi, at = [], None, None, 0
        while at + 1 < len(cuts) and len(arms) < count:
            first, second = cuts[at], cuts[at + 1]
            at += 2
            form = self.r.below(6)
            bound = None
            if form == 0:
                pattern = self.pattern_literal(over, first)
            elif form == 1 and first != second:
                pattern = "%s | %s" % (self.pattern_literal(over, first), self.pattern_literal(over, second))
            elif form == 2 and second - 1 > first:
                pattern = "%s..%s" % (self.pattern_literal(over, first), self.pattern_literal(over, second))
            else:
                pattern = "%s..=%s" % (self.pattern_literal(over, first), self.pattern_literal(over, second))
            guard = ""
            self.scopes.append([])
            if form >= 4:
                bound = self.name("n")
                pattern = "%s @ (%s)" % (bound, pattern) if "|" in pattern else "%s @ %s" % (bound, pattern)
                bound = self.declare(bound, over, lo=first, hi=second)
                if form == 5:
                    guard = " if %s" % self.boolean(d).c
            value = self.int(ty, d)
            if bound:
                value = self.reading(bound, value)
            self.scopes.pop()
            arms.append("%s%s => %s" % (pattern, guard, value.c))
            lo, hi = (value.lo, value.hi) if lo is None else (min(lo, value.lo), max(hi, value.hi))
        last = self.int(ty, d)
        lo, hi = (last.lo, last.hi) if lo is None else (min(lo, last.lo), max(hi, last.hi))
        arms.append("_ => %s" % last.c)
        return Ex("match %s { %s }" % (subject.c, ", ".join(arms)), ty, lo, hi)

    def pattern_literal(self, ty, value):
        return "%d%s" % (value, ty.name) if value >= 0 else "-%d%s" % (-value, ty.name)

    def int_block(self, ty, d):
        """A block with a `let` of its own, which may shadow."""
        inner = self.ity()
        first = self.int(inner, d)
        visible = [v.name for v in self.scan() if not v.hidden and not v.frozen and not v.ref and isinstance(v.ty, IntT)]
        name = self.r.pick(visible) if visible and self.r.chance(50) else self.name()
        self.scopes.append([])
        var = self.declare(name, inner, lo=first.lo, hi=first.hi)
        value = self.reading(var, self.int(ty, d))
        self.scopes.pop()
        return Ex("{ let %s: %s = %s; %s }" % (name, inner.name, first.c, value.c), ty, value.lo, value.hi)

    def reading(self, var, value):
        """The value, or one that reads the variable too if the value doesn't, so that no binding is dead."""
        if var.used or not isinstance(value.ty, IntT) or not isinstance(var.ty, IntT):
            return value
        var.used = True
        cast = var.name if var.ty == value.ty else "(%s as %s)" % (var.name, value.ty.name)
        if self.on("bitops"):
            return Ex("%s ^ %s" % (P(value), cast), value.ty)
        return Ex("%s.wrapping_add(%s)" % (P(value), cast), value.ty, atom=True)

    def int_call(self, ty, d):
        fits = [f for f in self.fns if f.ret == ty and not f.has_mut and self.room(f.cost)]
        if not fits:
            return self.leaf(ty)
        f = self.r.pick(fits)
        f.called = True
        self.cost += f.cost * self.mult
        return Ex("%s(%s)" % (f.name, ", ".join(self.argument(kind, t, d) for kind, t in f.params)), ty, atom=True)

    def argument(self, kind, ty, d):
        if kind == "val":
            return self.value(ty, d).c
        places = [p for p in self.readable(ty)]
        if places and self.r.chance(70):
            code, _, _, var = self.r.pick(places)
            var.used = True
            return "&%s" % code
        return "&%s" % P(self.value(ty, d))

    def int_const(self, ty, d):
        fits = [c for c in self.consts if c[1] == ty]
        if not fits:
            return self.leaf(ty)
        name, _, value = self.r.pick(fits)
        return Ex(name, ty, value, value, True)

    def int_char(self, ty, d):
        c = self.char(d)
        k = self.r.below(4)
        if k == 0:
            return Ex("%s.to_digit(16).unwrap_or(99)" % P(c), U32, 0, 99, True) if ty == U32 else Ex("%s as %s" % (P(c), ty.name), ty)
        if k == 1:
            return Ex("%s.len_utf8() as %s" % (P(c), ty.name), ty, 1, 4)
        if k == 2:
            test = self.r.pick(["is_ascii_digit", "is_ascii_alphabetic", "is_ascii_uppercase", "is_ascii_punctuation", "is_ascii"])
            return Ex("%s.%s() as %s" % (P(c), test, ty.name), ty, 0, 1)
        return Ex("%s as %s" % (P(c), ty.name), ty)

    @forked
    def char(self, d):
        k = self.r.below(10)
        places = self.readable(CHAR)
        if places and k < 3:
            code, _, _, var = self.r.pick(places)
            var.used = True
            return Ex(code, CHAR, atom=True)
        if d <= 0 or k < 5:
            return Ex(self.r.pick(CHARS), CHAR, atom=True)
        if k == 5:
            return Ex("%s as char" % P(self.int(U8, d - 1)), CHAR)
        if k == 6:
            return Ex("char::from_u32(%s).unwrap_or('x')" % self.int(U32, d - 1).c, CHAR, atom=True)
        if k == 7:
            return Ex("char::from_digit(%s, 36).unwrap_or('?')" % self.bounded(U32, 0, 40, d - 1).c, CHAR, atom=True)
        if k == 8:
            return Ex("%s.%s()" % (P(self.char(d - 1)), self.r.pick(["to_ascii_uppercase", "to_ascii_lowercase"])), CHAR, atom=True)
        return Ex("if %s { %s } else { %s }" % (self.boolean(d - 1).c, self.char(d - 1).c, self.char(d - 1).c), CHAR)

    def int_float(self, ty, d):
        """Through a float and back. A cast to an integer saturates, and gives 0 for a NaN."""
        f = self.float(d)
        return Ex("%s as %s" % (P(f), ty.name), ty)

    @forked
    def float(self, d, kind=None):
        """An `f32` or `f64` expression. It uses only operations that IEEE 754 fixes, so its bits are defined
        unless it is a NaN."""
        kind = kind or self.r.pick(["f64", "f64", "f32"])
        k = self.r.below(12)
        if d <= 0 or k < 3:
            if k % 3 == 0:
                return Ex("%s as %s" % (P(self.int(self.ity(), max(d - 1, 0))), kind), PlainT(kind))
            number = self.r.pick(["0.5", "1.25", "3.0", "-2.75", "1e10", "0.1", "-0.0", "255.5", "1e-3", "65536.0", "-1.5e9", "16777217.0"])
            return Ex(("(%s%s)" if number[0] == "-" else "%s%s") % (number, kind), PlainT(kind), atom=True)
        if k < 7:
            op = "+-*/"[k - 3]
            return Ex("%s %s %s" % (P(self.float(d - 1, kind)), op, P(self.float(d - 1, kind))), PlainT(kind))
        if k < 9:
            op = self.r.pick(["floor", "ceil", "trunc", "abs", "sqrt", "round"])
            return Ex("%s.%s()" % (P(self.float(d - 1, kind)), op), PlainT(kind), atom=True)
        if k == 9:
            other = "f32" if kind == "f64" else "f64"
            return Ex("%s as %s" % (P(self.float(d - 1, other)), kind), PlainT(kind))
        if k == 10:
            return Ex("-%s" % P(self.float(d - 1, kind)), PlainT(kind))
        return Ex("if %s { %s } else { %s }" % (self.boolean(d - 1).c, self.float(d - 1, kind).c, self.float(d - 1, kind).c), PlainT(kind))

    @forked
    def bounded(self, ty, lo, hi, d):
        """An expression of this type whose value is surely from `lo` to `hi`."""
        assert ty.lo <= lo <= hi <= ty.hi, (ty.name, lo, hi)
        if lo == ty.lo and hi == ty.hi:
            return self.int(ty, d)
        k = self.r.below(10)
        places = [(c, l, h, v) for c, l, h, v in self.readable(ty) if l is not None and lo <= l and h <= hi]
        if places and k < 3:
            code, l, h, var = self.r.pick(places)
            var.used = True
            return Ex(code, ty, l, h, True)
        if d <= 0 or k < 4:
            return self.literal(ty, lo, hi)
        if k < 6:
            sources = [s for s in INTS if s != ty and lo <= s.lo and s.hi <= hi and (s.bits < 128 or self.on("wide"))]
            if sources and self.on("casts"):
                source = self.r.pick(sources)
                return Ex("%s as %s" % (P(self.int(source, d - 1)), ty.name), ty, source.lo, source.hi)
            if lo <= 0 and hi >= 1:
                return Ex("%s as %s" % (P(self.boolean(d - 1)), ty.name), ty, 0, 1)
        width = hi - lo + 1
        inner = self.int(ty, d - 1)
        if k < 9 and width <= ty.hi:
            if inner.lo >= 0 and width & (width - 1) == 0 and self.r.chance(60) and self.on("bitops"):
                reduced = Ex("%s & %s" % (P(inner), self.lit(ty, width - 1)), ty, 0, width - 1)
            elif inner.lo >= 0 and self.on("divs"):
                reduced = Ex("%s %% %s" % (P(inner), self.lit(ty, width)), ty, 0, width - 1)
            elif self.on("divs"):
                reduced = Ex("%s.rem_euclid(%s)" % (P(inner), self.lit(ty, width)), ty, 0, width - 1, True)
            else:
                return self.literal(ty, lo, hi)
            if lo == 0:
                return reduced
            return Ex("%s + %s" % (P(reduced), self.lit(ty, lo)), ty, lo, hi)
        if lo == ty.lo:
            return Ex("%s.min(%s)" % (P(inner), self.lit(ty, hi)), ty, lo, hi, True)
        if hi == ty.hi:
            return Ex("%s.max(%s)" % (P(inner), self.lit(ty, lo)), ty, lo, hi, True)
        return Ex("%s.clamp(%s, %s)" % (P(inner), self.lit(ty, lo), self.lit(ty, hi)), ty, lo, hi, True)

    def index(self, n, d=1):
        """An index into an array of `n` elements."""
        return self.bounded(USIZE, 0, n - 1, d)

    # Booleans.

    @forked
    def boolean(self, d):
        k = self.r.below(20)
        places = self.readable(BOOL)
        if d <= 0 or k < 2:
            if places and k % 2:
                code, _, _, var = self.r.pick(places)
                var.used = True
                return Ex(code, BOOL, atom=True)
            if d <= 0:
                ty = self.ity()
                return Ex("%s %s %s" % (P(self.leaf(ty)), self.r.pick(["<", "==", ">=", "!="]), P(self.leaf(ty))), BOOL)
            return Ex(self.r.pick(["true", "false"]), BOOL, atom=True)
        d -= 1
        if k < 10:
            ty = self.ity()
            op = self.r.pick(["<", "<=", ">", ">=", "==", "!="])
            return Ex("%s %s %s" % (P(self.int(ty, d)), op, P(self.int(ty, d))), BOOL)
        if k < 13:
            return Ex("%s %s %s" % (P(self.boolean(d)), self.r.pick(["&&", "||", "^", "&", "|", "==", "!="]), P(self.boolean(d))), BOOL)
        if k == 13:
            return Ex("!%s" % P(self.boolean(d)), BOOL)
        if k == 14:
            ty = self.ity()
            low, high = sorted([self.pick_val(ty), self.pick_val(ty)])
            dots = self.r.pick(["..", "..="])
            return Ex("(%s%s%s).contains(&%s)" % (self.lit(ty, low), dots, self.lit(ty, high), P(self.int(ty, d))), BOOL, atom=True)
        if k == 15:
            ty = self.ity()
            test = "is_power_of_two" if not ty.signed else self.r.pick(["is_negative", "is_positive"])
            return Ex("%s.%s()" % (P(self.int(ty, d)), test), BOOL, atom=True)
        if k == 16 and self.on("matches"):
            ty = self.small_ity()
            low, high = sorted([self.pick_val(ty), self.pick_val(ty)])
            pattern = "%s..=%s" % (self.pattern_literal(ty, low), self.pattern_literal(ty, high))
            other = self.pick_val(ty)
            if self.r.chance(40) and not low <= other <= high:
                pattern += " | %s" % self.pattern_literal(ty, other)
            return Ex("matches!(%s, %s)" % (self.int(ty, d).c, pattern), BOOL, atom=True)
        if k == 17:
            # Two values of one aggregate type, compared whole.
            for var in self.scan():
                if not var.hidden and not var.ref and self.comparable(var.ty) and self.r.chance(60):
                    var.used = True
                    op = self.r.pick(["==", "!=", "<", ">="] if self.ordered(var.ty) else ["==", "!="])
                    return Ex("%s %s %s" % (var.name, op, P(self.value(var.ty, d))), BOOL)
        if k == 18 and self.on("chars"):
            return Ex("%s %s %s" % (P(self.char(d)), self.r.pick(["<", "==", ">"]), P(self.char(d))), BOOL)
        ty = self.ity()
        return Ex("%s %s %s" % (P(self.int(ty, d)), self.r.pick(["<", ">", "=="]), P(self.int(ty, d))), BOOL)

    def comparable(self, ty):
        if isinstance(ty, (TupT, ArrT, OptT)):
            return all(self.comparable(e) for e in (ty.elems if isinstance(ty, TupT) else [ty.elem]))
        if isinstance(ty, (StructT, EnumT)):
            return ty.derives
        return isinstance(ty, IntT) or ty in (BOOL, CHAR)

    def ordered(self, ty):
        return self.comparable(ty)

    # Values of any type.

    @forked
    def value(self, ty, d):
        if isinstance(ty, IntT):
            return self.int(ty, d)
        if ty == BOOL:
            return self.boolean(d)
        if ty == CHAR:
            return self.char(d)
        places = self.readable(ty)
        if places and (d <= 0 or self.r.chance(35)):
            code, _, _, var = self.r.pick(places)
            var.used = True
            return Ex(code, ty, atom=True)
        d = max(d - 1, 0)
        if isinstance(ty, TupT):
            return Ex("(%s)" % ", ".join(self.value(e, d).c for e in ty.elems), ty, atom=True)
        if isinstance(ty, ArrT):
            if self.r.chance(30):
                return Ex("[%s; %d]" % (self.value(ty.elem, d).c, ty.n), ty, atom=True)
            return Ex("[%s]" % ", ".join(self.value(ty.elem, d).c for _ in range(ty.n)), ty, atom=True)
        if isinstance(ty, OptT):
            k = self.r.below(6)
            if k == 0:
                return Ex("None::<%s>" % ty.elem.name, ty, atom=True)
            if k == 1 and isinstance(ty.elem, IntT) and self.on("checked"):
                op = self.r.pick(["checked_add", "checked_sub", "checked_mul", "checked_div"])
                return Ex("%s.%s(%s)" % (P(self.int(ty.elem, d)), op, self.int(ty.elem, d).c), ty, atom=True)
            if k == 2:
                return Ex("if %s { Some(%s) } else { None }" % (self.boolean(d).c, self.value(ty.elem, d).c), ty)
            return Ex("Some(%s)" % self.value(ty.elem, d).c, ty, atom=True)
        if isinstance(ty, StructT):
            if ty.derives and self.on("derives") and self.r.chance(8):
                return Ex("%s::default()" % ty.name, ty, atom=True)
            fields = ["%s: %s" % (f, self.value(t, d).c) for f, t in ty.fields]
            if places and self.r.chance(25):
                # Struct update syntax takes the other fields from a value in scope.
                code, _, _, var = self.r.pick(places)
                var.used = True
                kept = self.r.between(1, len(fields))
                return Ex("%s { %s, ..%s }" % (ty.name, ", ".join(self.r.shuffled(fields)[:kept]), code), ty)
            return Ex("%s { %s }" % (ty.name, ", ".join(self.r.shuffled(fields))), ty)
        if isinstance(ty, EnumT):
            vname, kind, fields = self.r.pick(ty.variants)
            if kind == "unit":
                return Ex("%s::%s" % (ty.name, vname), ty, atom=True)
            if kind == "tuple":
                return Ex("%s::%s(%s)" % (ty.name, vname, ", ".join(self.value(t, d).c for _, t in fields)), ty, atom=True)
            return Ex("%s::%s { %s }" % (ty.name, vname, ", ".join("%s: %s" % (f, self.value(t, d).c) for f, t in fields)), ty)
        raise AssertionError(ty.name)

    def scalar_ty(self):
        k = self.r.below(10)
        if k == 0:
            return BOOL
        if k == 1 and self.on("chars"):
            return CHAR
        return self.ity()

    @forked
    def agg_ty(self, depth=1):
        """A type with parts, from the features that are on. It may be one of the section's own types."""
        k = self.r.below(12)
        if k < 3 and self.on("tuples"):
            return TupT([self.part_ty(depth) for _ in range(self.r.between(2, 3))])
        if k < 6 and self.on("arrays"):
            return ArrT(self.part_ty(depth) if self.r.chance(30) else self.ity(), self.r.between(1, 5))
        if k < 8 and self.on("options"):
            return OptT(self.scalar_ty())
        if self.types:
            return self.r.pick(self.types)
        return self.ity()

    def part_ty(self, depth):
        if depth > 0 and self.r.chance(25):
            return self.agg_ty(depth - 1)
        return self.scalar_ty()

    # The section's own types.

    @forked
    def make_struct(self):
        name = "S%d%s" % (self.k, "abcdefgh"[len(self.types)])
        fields = [("f%d" % at, self.part_ty(1)) for at in range(self.r.between(1, 4))]
        ty = StructT(name, fields, self.on("derives"))
        self.types.append(ty)
        with self.item():
            self.derive_line(ty, True)
            with self.blk("struct %s {" % name, flush=False):
                for field, t in fields:
                    self.e("%s: %s," % (field, t.name))
            self.manual_copy(ty)
            with self.blk("fn tr_%s(tag: u32, v: &%s) {" % (name, name), flush=False):
                for field, t in fields:
                    self.e(self.trace_code(t, "v.%s" % field, "tag", 0))
        return ty

    @forked
    def make_enum(self):
        name = "E%d%s" % (self.k, "abcdefgh"[len(self.types)])
        variants = [("A", "unit", [])]
        for at in range(self.r.between(1, 3)):
            kind = self.r.pick(["unit", "tuple", "tuple", "struct"])
            count = 0 if kind == "unit" else self.r.between(1, 2)
            fields = [("g%d" % n, self.part_ty(0)) for n in range(count)]
            variants.append(("BCDE"[at], kind, fields))
        ty = EnumT(name, variants, self.on("derives"))
        self.types.append(ty)
        with self.item():
            self.derive_line(ty, False)
            with self.blk("enum %s {" % name, flush=False):
                for at, (vname, kind, fields) in enumerate(variants):
                    if at == 0 and ty.derives:
                        self.e("#[default]")
                    if kind == "unit":
                        self.e("%s," % vname)
                    elif kind == "tuple":
                        self.e("%s(%s)," % (vname, ", ".join(t.name for _, t in fields)))
                    else:
                        self.e("%s { %s }," % (vname, ", ".join("%s: %s" % (f, t.name) for f, t in fields)))
            self.manual_copy(ty)
            with self.blk("fn tr_%s(tag: u32, v: &%s) {" % (name, name), flush=False):
                with self.blk("match *v {", flush=False):
                    for at, (vname, kind, fields) in enumerate(variants):
                        binds = ", ".join(f for f, _ in fields)
                        pattern = {"unit": "", "tuple": "(%s)" % binds, "struct": " { %s }" % binds}[kind]
                        with self.blk("%s::%s%s => {" % (name, vname, pattern), flush=False):
                            self.e("t(tag, %d);" % at)
                            for field, t in fields:
                                self.e(self.trace_code(t, field, "tag", 0))
        return ty

    def derive_line(self, ty, is_struct):
        if ty.derives:
            self.e("#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Default%s)]" % (", Debug" if self.on("debug_fmt") else ""))

    def manual_copy(self, ty):
        if not ty.derives:
            self.e("impl Clone for %s { fn clone(&self) -> %s { *self } }" % (ty.name, ty.name))
            self.e("impl Copy for %s {}" % ty.name)

    # Tracing.

    def trace_code(self, ty, code, tag, depth):
        """One line that traces every scalar in the value of the place `code`."""
        if depth == 0:
            code = operand(code)
        if isinstance(ty, IntT) and ty.bits == 128:
            self.p.wide_trace = True
            return "tw(%s, %s as u128);" % (tag, code)
        if isinstance(ty, IntT) or ty in (BOOL, CHAR):
            return "t(%s, %s as u64);" % (tag, code)
        if isinstance(ty, PlainT):
            return "t(%s, if %s.is_nan() { 1 } else { %s.to_bits() as u64 });" % (tag, code, code)
        if isinstance(ty, TupT):
            return " ".join(self.trace_code(e, "%s.%d" % (code, at), tag, depth) for at, e in enumerate(ty.elems))
        if isinstance(ty, ArrT):
            w = "w%d" % depth
            return "for %s in %s.iter() { %s }" % (w, code, self.trace_code(ty.elem, "(*%s)" % w, tag, depth + 1))
        if isinstance(ty, OptT):
            w = "w%d" % depth
            inner = self.trace_code(ty.elem, w, tag, depth + 1)
            return "match %s { Some(%s) => { t(%s, 1); %s } None => { t(%s, 0); } }" % (code, w, tag, inner, tag)
        return "tr_%s(%s, &%s);" % (ty.name, tag, code)

    def leaves_of(self, ty):
        if isinstance(ty, TupT):
            return sum(self.leaves_of(e) for e in ty.elems)
        if isinstance(ty, ArrT):
            return ty.n * self.leaves_of(ty.elem)
        if isinstance(ty, StructT):
            return sum(self.leaves_of(t) for _, t in ty.fields)
        return 2

    def tr(self, ex):
        """Traces an expression's value, under a tag of its own."""
        code = ex.c if isinstance(ex, Ex) else ex
        ty = ex.ty if isinstance(ex, Ex) else U64
        self.cost += self.mult * self.leaves_of(ty)
        if isinstance(ty, (IntT, PlainT)) and not (isinstance(ex, Ex) and ex.atom):
            code = "(%s)" % code
        if isinstance(ty, PlainT) and ty not in (BOOL, CHAR) and not (isinstance(ex, Ex) and ex.atom and code.isidentifier()):
            # A float is named first, since its trace reads it twice.
            self.e("{ let w = %s; %s }" % (code, self.trace_code(ty, "w", self.tag(), 0)))
            return
        self.e(self.trace_code(ty, code, self.tag(), 0))

    def trace_var(self, var):
        var.used = True
        self.cost += self.mult * self.leaves_of(var.ty)
        code = "(*%s)" % var.name if var.ref else var.name
        self.e(self.trace_code(var.ty, code, self.tag(), 0))

    # Statements.

    @forked
    def stmts(self, count, d):
        for _ in range(count):
            self.stmt(d)

    @forked
    def stmt(self, d):
        if not self.room(2):
            return
        kind = self.r.weighted(STATEMENTS)
        feature = next(f for k, f, _ in STATEMENTS if k == kind)
        if (feature and not self.on(feature)) or (d <= 0 and kind in ("if", "match", "for", "while", "loop_value", "label", "scope")):
            kind = "let"
        getattr(self, "st_" + kind)(d)

    def let(self, ty, ex, mut=False, name=None):
        name = name or self.name()
        self.e("let %s%s: %s = %s;" % ("mut " if mut else "", name, ty.name, ex.c))
        if mut or not isinstance(ty, IntT):
            return self.declare(name, ty, mut)
        return self.declare(name, ty, False, ex.lo, ex.hi)

    def st_let(self, d):
        ty = self.scalar_ty()
        self.let(ty, self.value(ty, self.r.between(1, 3)), self.r.chance(35))

    def st_let_agg(self, d):
        ty = self.agg_ty()
        self.let(ty, self.value(ty, 2), self.r.chance(45))

    def st_trace(self, d):
        places = [v for v in self.scan() if not v.hidden]
        if places and self.r.chance(60):
            self.trace_var(self.r.pick(places))
        else:
            ty = self.ity()
            self.tr(self.int(ty, 3))

    def st_assign(self, d):
        ty = self.scalar_ty()
        targets = self.writable(ty)
        if not targets:
            return self.st_let(d)
        code, _, _, var = self.r.pick(targets)
        if isinstance(var.ty, ArrT) and code.endswith("]") and code.count("[") == 1 and self.r.chance(50):
            code = "%s[%s]" % (var.name, self.index(var.ty.n).c)
        k = self.r.below(10)
        if not isinstance(ty, IntT) or k < 4:
            self.e("%s = %s;" % (code, self.value(ty, 2).c))
        elif k < 6 and self.on("bitops"):
            self.e("%s %s= %s;" % (code, self.r.pick("^|&"), self.int(ty, 2).c))
        elif k == 6 and self.on("shifts"):
            self.e("%s %s= %s;" % (code, self.r.pick(["<<", ">>"]), self.shift_amount(ty, 1).c))
        elif k == 7 and self.on("divs"):
            self.e("%s %s= %s;" % (code, self.r.pick("/%"), self.divisor(ty, 1).c))
        elif self.on("wrapping"):
            read = "(%s)" % code if code.startswith("*") else code
            self.e("%s = %s.%s(%s);" % (code, read, self.r.pick(["wrapping_add", "wrapping_sub", "wrapping_mul"]), self.int(ty, 2).c))
        else:
            self.e("%s = %s;" % (code, self.int(ty, 2).c))

    def st_if(self, d):
        with self.blk("if %s {" % H(self.boolean(2))):
            self.stmts(self.r.between(1, 3), d - 1)
        k = self.r.below(4)
        if k == 0:
            with self.blk("else if %s {" % H(self.boolean(1))):
                self.stmts(self.r.between(1, 2), d - 1)
        if k < 3:
            with self.blk("else {"):
                self.stmts(self.r.between(1, 3), d - 1)

    def st_match(self, d):
        """A `match` on a value with parts. Its last arms take whatever the others leave."""
        ty = self.agg_ty()
        if isinstance(ty, IntT):
            ty = TupT([self.small_ity(), self.small_ity()])
        subject = self.value(ty, 2)
        with self.blk("match %s {" % H(subject), flush=False):
            for _ in range(self.r.between(0, 2)):
                self.scopes.append([])
                pattern = self.pattern(ty, 2, True)
                guard = " if %s" % self.boolean(1).c if self.r.chance(30) else ""
                self.scopes.pop()
                with self.blk("%s%s => {" % (pattern, guard)):
                    self.bind_pattern()
                    self.stmts(self.r.between(1, 2), d - 1)
            if isinstance(ty, EnumT) and self.r.chance(70):
                for vname, kind, fields in ty.variants:
                    binds = [(self.name("p"), t) for _, t in fields]
                    text = {"unit": "", "tuple": "(%s)" % ", ".join(n for n, _ in binds), "struct": " { %s }" % ", ".join("%s: %s" % (f, n) for (f, _), (n, _) in zip(fields, binds))}[kind]
                    with self.blk("%s::%s%s => {" % (ty.name, vname, text)):
                        for n, t in binds:
                            self.declare(n, t)
                        self.stmts(self.r.between(1, 2), d - 1)
            else:
                name = self.name("p") if self.r.chance(50) else "_"
                with self.blk("%s => {" % name):
                    if name != "_":
                        self.declare(name, ty)
                    self.stmts(self.r.between(1, 2), d - 1)

    def pattern(self, ty, depth, refutable):
        """A pattern for this type. It records what it binds in `self.bound`, for `bind_pattern`."""
        if depth == 2:
            self.bound = []
        k = self.r.below(10)
        if isinstance(ty, IntT):
            if not refutable or k < 4 or ty.bits > 64:
                name = self.name("p")
                self.bound.append((name, ty, None, None))
                return name
            if k == 4:
                return "_"
            low, high = sorted([self.pick_val(ty), self.pick_val(ty)])
            if k < 7:
                return self.pattern_literal(ty, low)
            if k == 7:
                return "%s | %s" % (self.pattern_literal(ty, low), self.pattern_literal(ty, high)) if depth < 2 else self.pattern_literal(ty, low)
            text = "%s..=%s" % (self.pattern_literal(ty, low), self.pattern_literal(ty, high))
            if k == 8:
                return text
            name = self.name("p")
            self.bound.append((name, ty, low, high))
            return "%s @ %s" % (name, text)
        if ty == BOOL:
            if refutable and k < 4:
                return self.r.pick(["true", "false"])
        if ty == CHAR:
            if refutable and k < 4:
                return self.r.pick(["'a'..='z'", "'0'..='9'", "'Z'", "' ' | '_'"]) if depth < 2 else "'a'..='z'"
        if isinstance(ty, TupT):
            return "(%s)" % ", ".join(self.sub_pattern(e, depth, refutable) for e in ty.elems)
        if isinstance(ty, ArrT) and self.on("slices") and ty.n >= 2 and k < 6:
            first = self.sub_pattern(ty.elem, depth, refutable)
            last = self.sub_pattern(ty.elem, depth, refutable)
            return "[%s, .., %s]" % (first, last) if ty.n > 2 or k < 3 else "[%s, %s]" % (first, last)
        if isinstance(ty, OptT) and refutable:
            if k < 3:
                return "None"
            inner = self.sub_pattern(ty.elem, depth, refutable)
            return "Some(%s)" % inner
        if isinstance(ty, StructT) and k < 7:
            kept = self.r.sample(ty.fields, self.r.between(1, len(ty.fields)))
            parts = ["%s: %s" % (f, self.sub_pattern(t, depth, refutable)) for f, t in kept]
            return "%s { %s%s }" % (ty.name, ", ".join(parts), ", .." if len(kept) < len(ty.fields) else "")
        if isinstance(ty, EnumT) and refutable:
            vname, kind, fields = self.r.pick(ty.variants)
            if kind == "unit":
                return "%s::%s" % (ty.name, vname)
            if kind == "tuple":
                return "%s::%s(%s)" % (ty.name, vname, ", ".join(self.sub_pattern(t, depth, refutable) for _, t in fields))
            return "%s::%s { %s }" % (ty.name, vname, ", ".join("%s: %s" % (f, self.sub_pattern(t, depth, refutable)) for f, t in fields))
        if k < 8:
            name = self.name("p")
            self.bound.append((name, ty, None, None))
            return name
        return "_"

    def sub_pattern(self, ty, depth, refutable):
        if depth <= 0:
            if self.r.chance(30):
                return "_"
            name = self.name("p")
            self.bound.append((name, ty, None, None))
            return name
        text = self.pattern(ty, depth - 1, refutable)
        return "(%s)" % text if " | " in text else text

    def bind_pattern(self):
        for name, ty, lo, hi in self.bound:
            self.declare(name, ty, False, lo, hi)
        self.bound = []

    def st_for(self, d):
        k = self.r.below(10)
        arrays = [v for v in self.scan() if isinstance(v.ty, ArrT) and not v.hidden and not v.ref]
        if k < 5 or not arrays or not self.on("arrays"):
            n = self.r.between(1, 5)
            ty = self.narrow_ity()
            name = self.name("i")
            low = self.r.pick([0, 0, 1, 3, ty.lo, ty.hi - n])
            if k % 3 == 0:
                head, lo, hi = "(%s..%s).rev()" % (self.lit(ty, low), self.lit(ty, low + n)), low, low + n - 1
            elif k % 3 == 1:
                head, lo, hi = "%s..=%s" % (self.lit(ty, low), self.lit(ty, low + n - 1)), low, low + n - 1
            else:
                head, lo, hi = "%s..%s" % (self.lit(ty, low), self.lit(ty, low + n)), low, low + n - 1
            with self.loop("for", n), self.blk("for %s in %s {" % (name, head)):
                self.declare(name, ty, False, lo, hi)
                self.loop_body(d)
            return
        var = self.r.pick(arrays)
        var.used = True
        name = self.name("x")
        with self.loop("for", var.ty.n):
            if k < 7:
                with self.blk("for %s in %s {" % (name, var.name)):
                    self.declare(name, var.ty.elem)
                    self.loop_body(d)
            elif k < 9 or not var.mut or var.frozen or not self.on("refs"):
                at = self.name("i")
                # The array is borrowed for the whole loop, so nothing in the loop may write to it.
                was, var.frozen = var.frozen, True
                with self.blk("for (%s, %s) in %s.iter().enumerate() {" % (at, name, var.name)):
                    self.declare(at, USIZE, False, 0, var.ty.n - 1)
                    self.declare(name, var.ty.elem, ref=1)
                    self.loop_body(d)
                var.frozen = was
            else:
                var.hidden = True
                with self.blk("for %s in %s.iter_mut() {" % (name, var.name)):
                    self.declare(name, var.ty.elem, ref=2)
                    self.loop_body(d)
                var.hidden = False

    def loop_body(self, d):
        self.stmts(self.r.between(1, 2), d - 1)
        k = self.r.below(8)
        kind = self.loops[-1][0]
        if k == 0 and kind == "for":
            self.e("if %s { continue; }" % H(self.boolean(1)))
        elif k == 1 and kind in ("for", "while"):
            self.e("if %s { break; }" % H(self.boolean(1)))
        self.stmts(self.r.between(1, 2), d - 1)

    def st_while(self, d):
        n = self.r.between(1, 5)
        ty = self.narrow_ity()
        name = self.name("c")
        self.e("let mut %s: %s = 0;" % (name, ty.name))
        counter = self.declare(name, ty, False, 0, n)
        with self.loop("while", n), self.blk("while %s < %s {" % (name, self.lit(ty, n))):
            # Nothing in the body can assign the counter or skip its step, so the loop ends.
            self.stmts(self.r.between(1, 3), d - 1)
            if self.r.chance(25):
                self.e("if %s { break; }" % H(self.boolean(1)))
            self.flush_scope()
            self.e("%s += 1;" % name)
        counter.used = True

    def st_loop_value(self, d):
        n = self.r.between(1, 4)
        ty = self.ity()
        name, result = self.name("c"), self.name()
        self.e("let mut %s: u32 = 0;" % name)
        counter = self.declare(name, U32, False, 0, n)
        counter.used = True
        with self.loop("value", n + 1), self.blk("let %s: %s = loop {" % (result, ty.name), "};"):
            self.stmts(self.r.between(1, 2), d - 1)
            if self.r.chance(40):
                self.e("if %s { break %s; }" % (H(self.boolean(1)), self.int(ty, 2).c))
            self.e("if %s >= %du32 { break %s; }" % (name, n, self.int(ty, 2).c))
            self.flush_scope()
            self.e("%s += 1;" % name)
        self.declare(result, ty)

    def st_label(self, d):
        k = self.r.below(3)
        label = "'%s" % self.name("a")
        if k == 0:
            # A labeled block that is left early with a value.
            ty = self.ity()
            result = self.name()
            with self.blk("let %s: %s = %s: {" % (result, ty.name, label), "};", flush=False):
                self.stmts(1, d - 1)
                self.e("if %s { break %s %s; }" % (H(self.boolean(2)), label, self.int(ty, 2).c))
                self.stmts(1, d - 1)
                self.flush_scope()
                self.e(self.int(ty, 2).c)
            self.declare(result, ty)
            return
        n, m = self.r.between(2, 4), self.r.between(2, 3)
        i, j = self.name("i"), self.name("j")
        with self.loop("for", n, label), self.blk("%s: for %s in 0..%dusize {" % (label, i, n)):
            self.declare(i, USIZE, False, 0, n - 1)
            self.stmts(1, d - 2)
            with self.loop("for", m), self.blk("for %s in 0..%du8 {" % (j, m)):
                self.declare(j, U8, False, 0, m - 1)
                self.e("if %s { continue %s; }" % (H(self.boolean(2)), label))
                self.stmts(1, d - 2)
                if k == 1:
                    self.e("if %s { break %s; }" % (H(self.boolean(2)), label))
                else:
                    self.e("if %s { break; }" % H(self.boolean(2)))
                self.tr(self.int(self.ity(), 1))

    def st_scope(self, d):
        with self.blk("{"):
            visible = [v for v in self.scan() if not v.hidden and not v.frozen and not v.ref and isinstance(v.ty, IntT)]
            if visible:
                # Shadow a variable with one of another type, made from it.
                old = self.r.pick(visible)
                ty = self.ity()
                ex = self.int(ty, 2)
                self.e("let %s: %s = %s;" % (old.name, ty.name, ex.c))
                self.declare(old.name, ty, False, ex.lo, ex.hi)
            self.stmts(self.r.between(1, 3), d - 1)

    def st_call_mut(self, d):
        fits = [f for f in self.fns if f.has_mut and self.room(f.cost)]
        if not fits:
            return self.st_assign(d)
        f = self.r.pick(fits)
        arguments, hidden = [], []
        for kind, ty in f.params:
            if kind != "mut":
                continue
            targets = [t for t in self.writable(ty)]
            if not targets:
                for var in hidden:
                    var.hidden = False
                return self.st_assign(d)
            code, _, _, var = self.r.pick(targets)
            var.hidden = True
            hidden.append(var)
            arguments.append("&mut %s" % code)
        arguments.reverse()
        words = [arguments.pop() if kind == "mut" else self.argument(kind, ty, 2) for kind, ty in f.params]
        for var in hidden:
            var.hidden = False
        self.cost += f.cost * self.mult
        f.called = True
        result = self.name()
        self.e("let %s: %s = %s(%s);" % (result, f.ret.name, f.name, ", ".join(words)))
        self.declare(result, f.ret)

    def call_once(self, f):
        """A call of a function that nothing has called, so that no function is dead."""
        places = [self.let(ty, self.value(ty, 1), True) for kind, ty in f.params if kind == "mut"]
        for place in places:
            # The other arguments can't read what is lent to the call.
            place.hidden = True
        left = list(places)
        words = ["&mut %s" % left.pop(0).name if kind == "mut" else self.argument(kind, ty, 1) for kind, ty in f.params]
        for place in places:
            place.hidden = False
        f.called = True
        self.cost += f.cost * self.mult
        self.tr(Ex("%s(%s)" % (f.name, ", ".join(words)), f.ret, atom=True))

    def st_swap(self, d):
        ty = self.scalar_ty() if self.r.chance(50) else self.agg_ty()
        roots = {}
        for code, _, _, var in self.writable(ty):
            roots.setdefault(var.name, (code, var))
        if len(roots) < 2:
            return self.st_assign(d)
        (a, first), (b, _) = self.r.sample([roots[name] for name in sorted(roots)], 2)
        k = self.r.below(4)
        if k == 0 or (k == 1 and "*" in a + b):
            self.e("std::mem::swap(&mut %s, &mut %s);" % (a, b))
        elif k == 1:
            self.e("(%s, %s) = (%s, %s);" % (a, b, b, a))
        elif k == 2:
            old = self.name()
            first.hidden = True
            self.e("let %s: %s = std::mem::replace(&mut %s, %s);" % (old, ty.name, a, self.value(ty, 1).c))
            first.hidden = False
            self.declare(old, ty)
        else:
            old = self.name()
            self.e("let %s: %s = %s;" % (old, ty.name, "(%s)" % a if a.startswith("*") else a))
            self.e("%s = %s;" % (a, "(%s)" % b if b.startswith("*") else b))
            self.e("%s = %s;" % (b, old))

    def st_agg(self, d):
        """Whole values with parts: copies, assignments and patterns that take them apart."""
        places = [v for v in self.scan() if not v.hidden and not v.ref and isinstance(v.ty, (TupT, ArrT, StructT))]
        if not places:
            return self.st_let_agg(d)
        var = self.r.pick(places)
        var.used = True
        k = self.r.below(6)
        if k == 0 and var.mut and not var.frozen:
            self.e("%s = %s;" % (var.name, self.value(var.ty, 2).c))
        elif k < 3:
            # A copy that is then changed leaves the first as it was.
            copy = self.name()
            self.e("let mut %s: %s = %s;" % (copy, var.ty.name, var.name))
            self.declare(copy, var.ty, True)
            self.st_assign(d)
            self.trace_var(var)
        else:
            self.scopes.append([])
            pattern = self.pattern(var.ty, 2, False)
            self.scopes.pop()
            self.e("let %s = %s;" % (pattern, var.name))
            self.bind_pattern()

    # Functions.

    @forked
    def make_fn(self):
        """A function of the section. It calls only those made before it, so every chain of calls ends."""
        name = "f%d_%d" % (self.k, len(self.fns))
        params, words = [], []
        ret = self.ity()
        with self.item():
            for _ in range(self.r.between(0, 3)):
                kind = self.r.pick(["val", "val", "val", "ref", "mut"])
                if kind != "val" and not self.on("refs"):
                    kind = "val"
                ty = self.scalar_ty() if self.r.chance(65) else self.agg_ty()
                pname = self.name("a")
                params.append((kind, ty))
                words.append("%s: %s%s" % (pname, {"val": "", "ref": "&", "mut": "&mut "}[kind], ty.name))
                self.declare(pname, ty, ref={"val": 0, "ref": 1, "mut": 2}[kind])
            self.e("fn %s(%s) -> %s {" % (name, ", ".join(words), ret.name))
            self.ind += 1
            self.stmts(self.r.between(1, 5), 2)
            result = self.int(ret, 3)
            self.flush_scope()
            self.e(result.c)
            self.ind -= 1
            self.e("}")
        self.fns.append(Fn(name, params, ret, self.item_cost + 1))
