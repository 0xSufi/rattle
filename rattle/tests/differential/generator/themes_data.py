# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Themes about numbers and data: tables of integer operations, literals, slices, enums, patterns, `Option`,
`Result` and `?`, and references."""

import re
import textwrap

from .core import BOOL, I8, I16, I32, I64, INTS, NARROW, U8, U16, U32, U64, USIZE, ArrT, H, IntT, OptT, P, TupT
from .rng import forked


class Templates:
    """Helpers for themes that write Rust from templates.

    In a template, `$name` stands for an argument and `@@` for a fresh tag. A line holds one statement, a
    line that opens a block ends with `{`, and one that closes it starts with `}`: the reducer cuts along
    those lines.
    """

    def u(self, name):
        """A name for an item that no other section has."""
        self.names += 1
        return "%s%d_%d" % (name, self.k, self.names)

    def fill(self, text, named):
        for key in sorted(named, key=len, reverse=True):
            text = text.replace("$" + key, str(named[key]))
        assert "$" not in text.replace("$$", ""), text
        text = text.replace("$$", "$")
        while "@@" in text:
            text = text.replace("@@", str(self.tag()), 1)
            self.cost += self.mult
        return text

    def lines(self, text, **named):
        """Writes a template into the section's body."""
        base = self.ind
        for line in self.fill(textwrap.dedent(text), named).strip("\n").split("\n"):
            if not line.strip():
                continue
            depth = (len(line) - len(line.lstrip())) // 4
            line = line.strip()
            match = re.match(r"^\}\s*(else\b.*)$", line)
            self.ind = base + depth
            if match:
                self.e("}")
                self.e(match.group(1))
            else:
                self.e(line)
        self.ind = base

    def top(self, text, **named):
        """Writes a template as items at the top level."""
        with self.item():
            self.lines(text, **named)

    def fold(self, ty, code):
        """A `u64` made from all the bits of an integer, a `bool` or a `char` in a place."""
        if isinstance(ty, IntT) and ty.bits == 128:
            return "((%s ^ (%s >> 64)) as u64)" % (code, code)
        return "(%s as u64)" % code

    def tx(self, ty, code):
        """A statement that traces a place of this type."""
        self.cost += self.mult * self.leaves_of(ty)
        return self.trace_code(ty, code, self.tag(), 0)

    def fresh(self, ty, mut=False, d=2):
        """A new local of this type, from a random expression."""
        return self.let(ty, self.value(ty, d), mut)

    def vals(self, ty, count):
        """Distinct values of an integer type, with its corners first."""
        out = [ty.lo, ty.hi, 1] + ([0, -1] if ty.signed else [])
        while len(out) < count + 3:
            value = self.pick_val(ty)
            if value not in out:
                out.append(value)
        return self.r.shuffled(out[:3] + self.r.sample(out[3:], len(out) - 3))[:count]

    def several(self, scenarios, low, high):
        """Runs some of a theme's scenarios, each on a fork, and none twice: two copies of a scenario's trait would
        give one type two methods of one name."""
        for method in self.r.sample(scenarios, self.r.between(low, min(high, len(scenarios)))):
            self.scenario(method)

    @forked
    def scenario(self, method):
        method()


class DataThemes(Templates):
    # Tables of what each integer operation gives at the corners of its type.

    @forked
    def th_int_tables(self):
        ty = self.ity()
        n = self.r.between(3, 5)
        xs = self.name("xs")
        self.e("let %s: [%s; %d] = [%s];" % (xs, ty.name, n, ", ".join(self.lit(ty, v) for v in self.vals(ty, n))))
        kind = self.r.below(4)
        tr = lambda code: self.e(self.tx(ty, code))
        if kind == 0:
            with self.loop("for", n * n), self.blk("for a in %s {" % xs, flush=False), self.blk("for b in %s {" % xs, flush=False):
                for _ in range(self.r.between(2, 4)):
                    k = self.r.below(9)
                    op = self.r.pick(["add", "sub", "mul"])
                    if k == 0 and self.on("wrapping"):
                        tr("a.wrapping_%s(b)" % op)
                    elif k == 1 and self.on("checked"):
                        op = self.r.pick(["add", "sub", "mul", "div", "rem", "div_euclid", "rem_euclid"])
                        self.e("match a.checked_%s(b) { Some(w) => { %s } None => { t(%d, 77); } }" % (op, self.tx(ty, "w"), self.tag()))
                    elif k == 2 and self.on("saturating"):
                        tr("a.saturating_%s(b)" % op)
                    elif k == 3 and self.on("saturating"):
                        self.e("{ let (w, o) = a.overflowing_%s(b); %s t(%d, o as u64); }" % (op, self.tx(ty, "w"), self.tag()))
                    elif k == 4 and self.on("divs"):
                        op = self.euclid(self.r.pick(["wrapping_div", "wrapping_rem", "wrapping_div_euclid", "wrapping_rem_euclid"]))
                        self.e("if b != 0 { %s }" % self.tx(ty, "a.%s(b)" % op))
                    elif k == 5 and self.on("bitops"):
                        tr("(a %s b)" % self.r.pick("&|^"))
                    elif k == 6 and self.on("int_methods"):
                        tr("a.%s(b)" % self.r.pick(["min", "max"]))
                    elif k == 7 and self.on("int_methods"):
                        self.e("t(%d, a.abs_diff(b) as u64);" % self.tag())
                    else:
                        self.e("t(%d, (a %s b) as u64);" % (self.tag(), self.r.pick(["<", "<=", "==", ">"])))
        elif kind == 1 and self.on("shifts"):
            amounts = [0, 1, ty.bits - 1, ty.bits, ty.bits + 1, 2 * ty.bits + 3, 4294967295]
            amounts = self.r.sample(amounts, self.r.between(3, 5))
            with self.loop("for", n * len(amounts)), self.blk("for a in %s {" % xs, flush=False), self.blk("for s in [%s] {" % ", ".join("%du32" % s for s in amounts), flush=False):
                for _ in range(self.r.between(2, 4)):
                    k = self.r.below(6)
                    if k == 0:
                        tr("a.%s(s)" % self.r.pick(["wrapping_shl", "wrapping_shr"]))
                    elif k == 1:
                        tr("a.%s(s)" % self.r.pick(["rotate_left", "rotate_right"]))
                    elif k == 2 and self.on("checked"):
                        self.e("match a.%s(s) { Some(w) => { %s } None => { t(%d, 77); } }" % (self.r.pick(["checked_shl", "checked_shr"]), self.tx(ty, "w"), self.tag()))
                    elif k == 3 and self.on("saturating"):
                        self.e("{ let (w, o) = a.%s(s); %s t(%d, o as u64); }" % (self.r.pick(["overflowing_shl", "overflowing_shr"]), self.tx(ty, "w"), self.tag()))
                    else:
                        self.e("if s < %du32 { %s %s }" % (ty.bits, self.tx(ty, "(a << s)"), self.tx(ty, "(a >> s)")))
        elif kind == 2 and self.on("casts"):
            targets = self.r.sample([t for t in INTS if t != ty and (t.bits < 128 or self.on("wide"))], self.r.between(3, 6))
            with self.loop("for", n), self.blk("for a in %s {" % xs, flush=False):
                for target in targets:
                    self.e(self.tx(target, "(a as %s)" % target.name))
                if self.on("floats"):
                    self.e("t(%d, (a as f64).to_bits());" % self.tag())
                    self.e("t(%d, (a as f32).to_bits() as u64);" % self.tag())
                    self.e("t(%d, (a as f32 as %s) as u64);" % (self.tag(), self.r.pick(NARROW).name))
                if self.on("chars"):
                    self.e("t(%d, (a as u8 as char) as u64);" % self.tag())
        else:
            with self.loop("for", n), self.blk("for a in %s {" % xs, flush=False):
                for _ in range(self.r.between(3, 6)):
                    k = self.r.below(12)
                    if k == 0 and self.on("wrapping"):
                        tr("a.wrapping_neg()")
                    elif k == 1 and self.on("checked"):
                        op = self.r.pick(["checked_neg()", "checked_pow(2)", "checked_pow(3)"] + (["checked_abs()"] if ty.signed else ["checked_next_power_of_two()"]))
                        self.e("match a.%s { Some(w) => { %s } None => { t(%d, 77); } }" % (op, self.tx(ty, "w"), self.tag()))
                    elif k == 2 and ty.signed and self.on("wrapping"):
                        tr("a.wrapping_abs()")
                    elif k == 3 and ty.signed:
                        tr("a.signum()")
                    elif k == 4 and self.on("int_methods"):
                        self.e("t(%d, a.%s() as u64);" % (self.tag(), self.r.pick(["count_ones", "leading_zeros", "trailing_zeros", "count_zeros", "leading_ones", "trailing_ones"])))
                    elif k == 5 and self.on("int_methods"):
                        tr("a.%s()" % self.r.pick(["swap_bytes", "reverse_bits", "to_be", "to_le"]))
                    elif k == 6 and self.on("wrapping"):
                        tr("a.wrapping_pow(%d)" % self.r.between(0, 5))
                    elif k == 7 and self.on("saturating"):
                        tr("a.saturating_pow(%d)" % self.r.between(0, 4))
                    elif k == 8 and self.on("bitops"):
                        tr("(!a)")
                    elif k == 9 and not ty.signed and self.on("int_methods"):
                        self.e("t(%d, a.is_power_of_two() as u64);" % self.tag())
                    elif k == 10 and self.on("int_methods"):
                        self.e("for w in a.to_be_bytes() { t(%d, w as u64); }" % self.tag())
                        self.cost += self.mult * ty.bits // 8
                    elif ty.signed and self.on("int_methods"):
                        self.e("t(%d, %s);" % (self.tag(), self.fold(ty, "a.unsigned_abs()")))
                    else:
                        tr("a")

    # Literals whose type isn't written.

    @forked
    def th_literals(self):
        self.several(
            [self.lit_default, self.lit_later_use, self.lit_arithmetic, self.lit_array, self.lit_branch, self.lit_chain, self.lit_forms, self.lit_shift, self.lit_negative, self.lit_generic],
            3,
            6,
        )

    def size_of(self, name):
        self.e("t(%d, std::mem::size_of_val(&%s) as u64);" % (self.tag(), name))

    def lit_default(self):
        a = self.name()
        value = self.r.pick([0, 1, 7, 255, 256, 65535, 65536, 2147483647, -1, -128, -2147483648, 1000000])
        self.e("let %s = %d;" % (a, value))
        self.e("t(%d, %s as u64);" % (self.tag(), a))
        self.size_of(a)
        if self.on("wrapping"):
            b = self.name()
            self.e("let %s: i32 = %s;" % (b, a))
            self.e("t(%d, %s.wrapping_add(i32::MAX) as u64);" % (self.tag(), b))

    def lit_later_use(self):
        ty = self.ity()
        a, b = self.name(), self.name()
        value = self.pick_val(ty)
        self.e("let %s = %s;" % (a, value if value >= 0 else "(%d)" % value))
        self.size_of(a)
        self.e("let %s: %s = %s;" % (b, ty.name, a))
        self.e(self.tx(ty, b))

    def lit_arithmetic(self):
        ty = self.ity()
        x, a, b = self.name(), self.name(), self.name()
        self.e("let %s: %s = %s;" % (x, ty.name, self.lit(ty, self.r.between(0, 9))))
        self.e("let %s = %d;" % (a, self.r.between(0, 9)))
        self.e("let %s = %s * %s + %d;" % (b, a, x, self.r.between(0, 20)))
        self.size_of(a)
        self.e(self.tx(ty, b))

    def lit_array(self):
        ty = self.ity()
        a, b = self.name(), self.name()
        values = [self.r.between(0, 100) for _ in range(self.r.between(2, 4))]
        self.e("let %s = [%s];" % (a, ", ".join(str(v) for v in values)))
        self.e("let %s: %s = %s[0] ^ %s[%d];" % (b, ty.name, a, a, len(values) - 1))
        self.size_of(a)
        self.e(self.tx(ty, b))
        c = self.name()
        self.e("let %s = (%d, %s);" % (c, self.r.between(0, 100), self.lit(ty, self.pick_val(ty))))
        self.size_of("%s.0" % c)
        self.e("t(%d, %s.0 as u64);" % (self.tag(), c))

    def lit_branch(self):
        ty = self.ity()
        a = self.name()
        self.e("let %s = if %s { %d } else { %s };" % (a, H(self.boolean(1)), self.r.between(0, 100), self.lit(ty, self.pick_val(ty))))
        self.size_of(a)
        self.e(self.tx(ty, a))

    def lit_chain(self):
        """A chain of casts from one literal."""
        ty = self.ity()
        text = self.lit(ty, self.pick_val(ty))
        for _ in range(self.r.between(2, 4)):
            ty = self.ity()
            text = "%s as %s" % (text, ty.name)
        self.e(self.tx(ty, "(%s)" % text))

    def lit_forms(self):
        k = self.r.below(6)
        if k == 0:
            self.e("t(%d, %s as u64);" % (self.tag(), self.r.pick(["0o777", "0b1010_1010", "1_000_000", "0xdead_beefu32", "0xFFu8", "0x7Fi8", "0o17u8", "0b1u64", "0x_ff"])))
        elif k == 1:
            self.e("t(%d, %s as u64);" % (self.tag(), self.r.pick(["b'a'", "b'\\n'", "b'\\x7f'", "b'\\\\'", "'\\x41'", "'\\u{3b1}'", "'\\''", "(b'0' + 9)"])))
        elif k == 2:
            a = self.name()
            self.e("let %s = b\"%s\";" % (a, self.r.pick(["hey", "a\\x00b", "0123456789", "\\n\\t"])))
            self.e("t(%d, %s[1] as u64);" % (self.tag(), a))
            self.e("t(%d, %s.len() as u64);" % (self.tag(), a))
        elif k == 3:
            self.e("t(%d, (255u8 as u32 + 1) as u64);" % self.tag())
            self.e("t(%d, (0x80u8 as i8) as u64);" % self.tag())
        elif k == 4:
            a = self.name()
            self.e("let %s = ((%du8, %du16), %du32);" % (a, self.r.below(200), self.r.below(60000), self.r.below(1 << 30)))
            self.e("t(%d, %s.0.1 as u64);" % (self.tag(), a))
            self.e("t(%d, %s.0.0 as u64 + %s.1 as u64);" % (self.tag(), a, a))
        else:
            a = self.name()
            self.e("let %s = %s;" % (a, self.r.pick(["2.5", "1e3", "0.1 + 0.2", "7.0 / 2.0"])) if self.on("floats") else "let %s = 9;" % a)
            self.size_of(a)

    def lit_shift(self):
        a, b = self.name(), self.name()
        self.e("let %s = 1 << %d;" % (a, self.r.between(0, 30)))
        self.e("let %s: u64 = 1 << %d;" % (b, self.r.between(32, 63)))
        self.size_of(a)
        self.e("t(%d, %s as u64 ^ %s);" % (self.tag(), a, b))
        self.e("t(%d, (1 << %du8) as u64);" % (self.tag(), self.r.between(0, 30)))

    def lit_negative(self):
        """A method call binds tighter than the sign before a literal."""
        self.e("t(%d, (-%di32.pow(2)) as u64);" % (self.tag(), self.r.between(1, 9)))
        self.e("t(%d, (-%di8).abs() as u64);" % (self.tag(), self.r.between(1, 9)))
        self.e("t(%d, (-%di64.wrapping_abs()) as u64);" % (self.tag(), self.r.between(1, 9)))
        self.e("t(%d, (- -%di16) as u64);" % (self.tag(), self.r.between(1, 9)))
        self.e("t(%d, (!%du8) as u64);" % (self.tag(), self.r.between(0, 255)))

    def lit_generic(self):
        name = self.u("same")
        self.top("fn $name<X>(x: X) -> X {\n    x\n}", name=name)
        a = self.name()
        self.e("let %s = %s(%d);" % (a, name, self.r.between(0, 1000)))
        self.size_of(a)
        self.e("t(%d, %s as u64);" % (self.tag(), a))
        ty = self.ity()
        b = self.name()
        self.e("let %s: %s = %s(%d);" % (b, ty.name, name, self.r.between(0, 100)))
        self.e(self.tx(ty, b))

    # Slices.

    @forked
    def th_slices(self):
        ty = self.ity()
        n = self.r.between(4, 7)
        xs = self.name("xs")
        self.e("let %s: [%s; %d] = [%s];" % (xs, ty.name, n, ", ".join(self.int(ty, 1).c for _ in range(n))))
        self.slice_of = (ty, n, xs)
        self.several([self.sl_range, self.sl_ends, self.sl_split, self.sl_search, self.sl_change, self.sl_pattern, self.sl_function, self.sl_chunks, self.sl_grid, self.sl_compare], 3, 5)

    def a_range(self, n):
        low = self.r.between(0, n)
        high = self.r.between(low, n)
        k = self.r.below(5)
        if k == 0 or (k == 3 and high == n):
            return "%d..%d" % (low, high), low, high
        if k == 1:
            return "..%d" % high, 0, high
        if k == 2:
            return "%d.." % low, low, n
        if k == 3:
            return "%d..=%d" % (low, high), low, high + 1
        return "..", 0, n

    def sl_range(self):
        ty, n, xs = self.slice_of
        text, low, high = self.a_range(n)
        s = self.name("s")
        self.e("let %s = &%s[%s];" % (s, xs, text))
        self.e("t(%d, %s.len() as u64);" % (self.tag(), s))
        with self.loop("for", high - low):
            self.e("for w in %s { %s }" % (s, self.tx(ty, "(*w)")))
        if high > low:
            self.e(self.tx(ty, "%s[%d]" % (s, self.r.below(high - low))))

    def sl_ends(self):
        ty, n, xs = self.slice_of
        text, low, high = self.a_range(n)
        s = self.name("s")
        self.e("let %s = &%s[%s];" % (s, xs, text))
        call = self.r.pick(["first()", "last()", "get(%d)" % self.r.below(n + 2), "iter().max()", "iter().min()", "iter().nth(%d)" % self.r.below(n), "iter().rev().next()"])
        self.e("match %s.%s { Some(w) => { %s } None => { t(%d, 0); } }" % (s, call, self.tx(ty, "(*w)"), self.tag()))
        self.e("t(%d, %s.is_empty() as u64);" % (self.tag(), s))
        self.e("t(%d, %s.get(%s).map_or(99, |w| w.len()) as u64);" % (self.tag(), s, self.r.pick(["1..3", "0..1", "2..", "..9", "5..5"])))

    def sl_split(self):
        ty, n, xs = self.slice_of
        at = self.r.between(0, n)
        k = self.r.below(3)
        if k == 0:
            self.e("let (l, r) = %s.split_at(%d);" % (xs, at))
            self.e("t(%d, (l.len() * 10 + r.len()) as u64);" % self.tag())
            self.e("if let Some(w) = r.first() { %s }" % self.tx(ty, "(*w)"))
        elif k == 1:
            self.e("if let Some((head, rest)) = %s.split_first() { %s t(%d, rest.len() as u64); }" % (xs, self.tx(ty, "(*head)"), self.tag()))
        else:
            self.e("if let Some((last, rest)) = %s[..%d].split_last() { %s t(%d, rest.len() as u64); } else { t(%d, 0); }" % (xs, at, self.tx(ty, "(*last)"), self.tag(), self.tag()))

    def sl_search(self):
        ty, n, xs = self.slice_of
        v = self.int(ty, 1).c
        k = self.r.below(6)
        if k == 0:
            self.e("t(%d, %s.contains(&%s) as u64);" % (self.tag(), xs, P(self.int(ty, 1))))
        elif k == 1:
            self.e("t(%d, %s.iter().position(|&w| w == %s).map_or(99, |i| i) as u64);" % (self.tag(), xs, v))
        elif k == 2:
            self.e("t(%d, %s.iter().rposition(|&w| w >= %s).map_or(99, |i| i) as u64);" % (self.tag(), xs, v))
        elif k == 3:
            self.e("t(%d, %s.starts_with(&%s[..%d]) as u64);" % (self.tag(), xs, xs, self.r.between(0, n)))
            self.e("t(%d, %s.ends_with(&[%s]) as u64);" % (self.tag(), xs, v))
        elif k == 4:
            ys = self.name("ys")
            self.e("let mut %s = %s;" % (ys, xs))
            self.e("%s.sort();" % ys)
            self.e("t(%d, %s.partition_point(|&w| w < %s) as u64);" % (self.tag(), ys, v))
        else:
            self.e("for part in %s.split(|w| *w == %s) { t(%d, part.len() as u64); }" % (xs, v, self.tag()))
            self.cost += self.mult * n

    def sl_change(self):
        ty, n, xs = self.slice_of
        ys = self.name("ys")
        self.e("let mut %s = %s;" % (ys, xs))
        low = self.r.between(0, n - 1)
        high = self.r.between(low + 1, n)
        width = high - low
        with self.blk("{", flush=False):
            self.e("let m = &mut %s[%d..%d];" % (ys, low, high))
            for _ in range(self.r.between(1, 3)):
                k = self.r.below(9)
                if k == 0:
                    self.e("m.reverse();")
                elif k == 1:
                    self.e("m.%s();" % self.r.pick(["sort", "sort_unstable"]))
                elif k == 2:
                    self.e("m.%s(%d);" % (self.r.pick(["rotate_left", "rotate_right"]), self.r.between(0, width)))
                elif k == 3:
                    self.e("m.fill(%s);" % self.int(ty, 1).c)
                elif k == 4:
                    self.e("m.swap(%d, %d);" % (self.r.below(width), self.r.below(width)))
                elif k == 5:
                    self.e("m[%d] = %s;" % (self.r.below(width), self.int(ty, 1).c))
                elif k == 6:
                    self.e("m.sort_by(|a, b| b.cmp(a));")
                elif k == 7:
                    self.e("for w in m.iter_mut() { *w = w.wrapping_mul(%s); }" % self.lit(ty, self.r.between(2, 5)))
                else:
                    self.e("if let Some(w) = m.%s() { *w = %s; }" % (self.r.pick(["first_mut", "last_mut"]), self.int(ty, 1).c))
        k = self.r.below(4)
        if k == 0 and n >= 2:
            at = self.r.between(1, n - 1)
            self.e("{ let (l, r) = %s.split_at_mut(%d); std::mem::swap(&mut l[0], &mut r[0]); }" % (ys, at))
        elif k == 1:
            start = self.r.between(0, n - width)
            self.e("%s[%d..%d].copy_from_slice(&%s[%d..%d]);" % (ys, low, high, xs, start, start + width))
        elif k == 2:
            self.e("%s.sort_by_key(|w| *w & %s);" % (ys, self.lit(ty, 3)))
        with self.loop("for", n):
            self.e("for w in %s { %s }" % (ys, self.tx(ty, "w")))

    def sl_pattern(self):
        ty, n, xs = self.slice_of
        text, low, high = self.a_range(n)
        k = self.r.below(4)
        if k == 0:
            with self.blk("match &%s[%s] {" % (xs, text), flush=False):
                self.e("[] => { t(%d, 0); }" % self.tag())
                self.e("[a] => { %s }" % self.tx(ty, "(*a)"))
                self.e("[a, b] => { %s %s }" % (self.tx(ty, "(*a)"), self.tx(ty, "(*b)")))
                self.e("[a, .., b] => { %s %s }" % (self.tx(ty, "(*b)"), self.tx(ty, "(*a)")))
        elif k == 1:
            self.e("if let [first, rest @ ..] = &%s[%s] { %s t(%d, rest.len() as u64); } else { t(%d, 0); }" % (xs, text, self.tx(ty, "(*first)"), self.tag(), self.tag()))
        elif k == 2:
            self.e("let [a, b, rest @ ..] = %s;" % xs)
            self.e("%s %s t(%d, rest.len() as u64);" % (self.tx(ty, "a"), self.tx(ty, "b"), self.tag()))
        else:
            s = self.name("s")
            self.e("let mut %s = &%s[%s];" % (s, xs, text))
            with self.loop("while", high - low), self.blk("while let [first, rest @ ..] = %s {" % s, flush=False):
                self.e(self.tx(ty, "(*first)"))
                self.e("%s = rest;" % s)
            self.e("if let [.., last] = &%s[..] { %s }" % (xs, self.tx(ty, "(*last)")))
            self.e("if let [first, middle @ .., last] = &%s[%s] { t(%d, middle.len() as u64); t(%d, (first == last) as u64); }" % (xs, text, self.tag(), self.tag()))

    def sl_function(self):
        ty, n, xs = self.slice_of
        total, bump = self.u("total"), self.u("bump")
        self.top(
            """
            fn $total(s: &[$T]) -> $T {
                let mut acc: $T = 0;
                for w in s {
                    acc = acc.wrapping_mul(31).wrapping_add(*w);
                }
                acc
            }
            fn $bump(s: &mut [$T], by: $T) -> usize {
                for w in s.iter_mut() {
                    *w = w.wrapping_add(by);
                }
                s.len()
            }
            """,
            total=total,
            bump=bump,
            T=ty.name,
        )
        ys = self.name("ys")
        self.e("let mut %s = %s;" % (ys, xs))
        self.e(self.tx(ty, "%s(&%s)" % (total, xs)))
        self.e(self.tx(ty, "%s(&%s[%s])" % (total, xs, self.a_range(n)[0])))
        self.e(self.tx(ty, "%s(&[])" % total))
        self.e("t(%d, %s(&mut %s[%s], %s) as u64);" % (self.tag(), bump, ys, self.a_range(n)[0], self.int(ty, 1).c))
        self.e("t(%d, %s(&mut %s, %s) as u64);" % (self.tag(), bump, ys, self.int(ty, 1).c))
        self.e(self.tx(ty, "%s(&%s)" % (total, ys)))

    def sl_chunks(self):
        ty, n, xs = self.slice_of
        size = self.r.between(1, 3)
        k = self.r.below(4)
        with self.loop("for", n):
            if k == 0:
                self.e("for c in %s.chunks(%d) { t(%d, c.len() as u64); %s }" % (xs, size, self.tag(), self.tx(ty, "c[0]")))
            elif k == 1:
                self.e("for w in %s.windows(2) { t(%d, (w[0] < w[1]) as u64); }" % (xs, self.tag()))
            elif k == 2:
                self.e("for c in %s.rchunks(%d) { %s }" % (xs, size, self.tx(ty, "c[c.len() - 1]")))
            else:
                self.e("for c in %s.chunks_exact(%d) { %s }" % (xs, size, self.tx(ty, "c[%d]" % (size - 1))))

    def sl_grid(self):
        ty, n, xs = self.slice_of
        g = self.name("g")
        rows, columns = self.r.between(2, 3), self.r.between(2, 3)
        self.e("let mut %s: [[%s; %d]; %d] = [[%s; %d]; %d];" % (g, ty.name, columns, rows, self.int(ty, 1).c, columns, rows))
        for _ in range(self.r.between(1, 3)):
            self.e("%s[%s][%s] = %s;" % (g, self.index(rows).c, self.index(columns).c, self.int(ty, 1).c))
        self.e("%s[%d].swap(0, %d);" % (g, self.r.below(rows), columns - 1))
        self.e("t(%d, (%s.len() * 10 + %s[0].len()) as u64);" % (self.tag(), g, g))
        with self.loop("for", rows * columns):
            self.e("for row in %s.iter() { for w in row { %s } }" % (g, self.tx(ty, "(*w)")))

    def sl_compare(self):
        ty, n, xs = self.slice_of
        ys = self.name("ys")
        self.e("let mut %s = %s;" % (ys, xs))
        self.e("%s[%d] = %s;" % (ys, self.r.below(n), self.int(ty, 1).c))
        at = self.r.between(0, n)
        self.e("t(%d, (%s[..%d] == %s[..%d]) as u64);" % (self.tag(), xs, at, ys, at))
        self.e("t(%d, (%s[..] < %s[..]) as u64);" % (self.tag(), xs, ys))
        self.e("t(%d, (%s == %s) as u64);" % (self.tag(), xs, ys))
        self.e("t(%d, %s[%d..].cmp(&%s[..%d]) as i8 as u64);" % (self.tag(), xs, self.r.between(0, n), ys, self.r.between(0, n)))

    # Enums.

    @forked
    def th_enums(self):
        self.several([self.en_discriminants, self.en_machine, self.en_stack, self.en_nested, self.en_imports], 1, 3)

    def en_discriminants(self):
        name = self.u("Code")
        rep = self.r.pick(["", "#[repr(u8)]", "#[repr(i8)]", "#[repr(u16)]", "#[repr(i64)]"])
        if rep in ("#[repr(u8)]", "#[repr(u16)]"):
            first, third = self.r.between(0, 100), self.r.between(102, 250)
        else:
            first, third = self.r.between(-100, 20), self.r.between(22, 120)
        self.top(
            """
            $rep
            enum $name {
                A = $first,
                B,
                C = $third,
                D,
            }
            impl Clone for $name { fn clone(&self) -> $name { *self } }
            impl Copy for $name {}
            """,
            rep=rep or "// With no repr, the tag is an isize.",
            name=name,
            first=first,
            third=third,
        )
        target = self.ity()
        with self.loop("for", 4):
            self.e("for c in [%s::D, %s::A, %s::C, %s::B] { %s t(%d, c as i64 as u64); }" % (name, name, name, name, self.tx(target, "(c as %s)" % target.name), self.tag()))

    def en_machine(self):
        name = self.u("State")
        ty = self.narrow_ity()
        self.top(
            """
            enum $name {
                Idle,
                Run($T),
                Done { code: u8, ok: bool },
            }
            impl Clone for $name { fn clone(&self) -> $name { *self } }
            impl Copy for $name {}
            impl $name {
                fn code(&self) -> u64 {
                    match self {
                        $name::Idle => 1,
                        $name::Run(n) => (*n as u64) ^ 2,
                        $name::Done { code, ok: true } => *code as u64,
                        $name::Done { code, .. } => 1000 + *code as u64,
                    }
                }
                fn step(self, by: $T) -> $name {
                    match self {
                        $name::Idle => $name::Run(by),
                        $name::Run(n) if n & 1 == 0 => $name::Done { code: n as u8, ok: by & 2 == 0 },
                        $name::Run(n) => $name::Run(n.wrapping_mul(3) ^ by),
                        $name::Done { ok: true, .. } => $name::Idle,
                        done @ $name::Done { .. } => done,
                    }
                }
            }
            """,
            name=name,
            T=ty.name,
        )
        st = self.name("st")
        n = self.r.between(3, 6)
        self.e("let mut %s = %s::Idle;" % (st, name))
        with self.loop("for", n), self.blk("for i in 0..%d%s {" % (n, ty.name), flush=False):
            self.declare("i", ty, False, 0, n - 1)
            self.e("%s = %s.step(%s);" % (st, st, self.int(ty, 2).c))
            self.e("t(%d, %s.code());" % (self.tag(), st))
            k = self.r.below(4)
            if k == 0:
                self.e("if let %s::Run(n) = %s { %s } else if let %s::Done { code, .. } = %s { t(%d, code as u64); } else { t(%d, 0); }" % (name, st, self.tx(ty, "n"), name, st, self.tag(), self.tag()))
            elif k == 1:
                self.e("t(%d, matches!(%s, %s::Run(n) if n > %s) as u64);" % (self.tag(), st, name, self.lit(ty, self.r.between(0, 50))))
            elif k == 2:
                self.e("let old = std::mem::replace(&mut %s, %s::Run(%s));" % (st, name, self.int(ty, 1).c))
                self.e("t(%d, old.code());" % self.tag())
            else:
                self.e("let %s::Run(n) = %s else { t(%d, 5); continue; };" % (name, st, self.tag()))
                self.e(self.tx(ty, "n"))

    def en_stack(self):
        """A small machine with a stack. Its guards keep each index and the stack pointer in range."""
        name = self.u("Op")
        ty = self.ity()
        self.top(
            """
            enum $name {
                Push($T),
                Add,
                Mul,
                Neg,
                Dup,
                Swap,
                Drop,
            }
            impl Clone for $name { fn clone(&self) -> $name { *self } }
            impl Copy for $name {}
            """,
            name=name,
            T=ty.name,
        )
        ops = ["%s::Push(%s)" % (name, self.int(ty, 1).c) for _ in range(2)]
        for _ in range(self.r.between(3, 7)):
            op = self.r.pick(["Push", "Add", "Mul", "Neg", "Dup", "Swap", "Drop", "Add"])
            ops.append("%s::Push(%s)" % (name, self.int(ty, 1).c) if op == "Push" else "%s::%s" % (name, op))
        self.e("let program = [%s];" % ", ".join(ops))
        self.e("let mut stack: [%s; 8] = [0; 8];" % ty.name)
        self.e("let mut sp = 0usize;")
        with self.loop("for", len(ops)), self.blk("for op in program {", flush=False):
            self.lines(
                """
                match op {
                    $name::Push(v) if sp < 8 => {
                        stack[sp] = v;
                        sp += 1;
                    }
                    $name::Add | $name::Mul if sp >= 2 => {
                        let (a, b) = (stack[sp - 2], stack[sp - 1]);
                        stack[sp - 2] = if let $name::Add = op { a.wrapping_add(b) } else { a.wrapping_mul(b) };
                        sp -= 1;
                    }
                    $name::Neg if sp >= 1 => {
                        stack[sp - 1] = stack[sp - 1].wrapping_neg();
                    }
                    $name::Dup if sp >= 1 && sp < 8 => {
                        stack[sp] = stack[sp - 1];
                        sp += 1;
                    }
                    $name::Swap if sp >= 2 => {
                        stack.swap(sp - 1, sp - 2);
                    }
                    $name::Drop if sp >= 1 => {
                        sp -= 1;
                    }
                    _ => {
                        t(@@, 99);
                    }
                }
                t(@@, sp as u64);
                """,
                name=name,
            )
        with self.loop("for", 8):
            self.e("for w in stack { %s }" % self.tx(ty, "w"))

    def en_nested(self):
        inner, outer = self.u("In"), self.u("Out")
        a, b = self.narrow_ity(), self.narrow_ity()
        self.top(
            """
            enum $inner {
                A($A),
                B($A, $B),
                N,
            }
            enum $outer {
                L($inner),
                R($inner, u8),
                Z,
            }
            impl Clone for $inner { fn clone(&self) -> $inner { *self } }
            impl Copy for $inner {}
            impl Clone for $outer { fn clone(&self) -> $outer { *self } }
            impl Copy for $outer {}
            """,
            inner=inner,
            outer=outer,
            A=a.name,
            B=b.name,
        )
        make_inner = lambda: self.r.pick(["%s::A(%s)" % (inner, self.int(a, 1).c), "%s::B(%s, %s)" % (inner, self.int(a, 1).c, self.int(b, 1).c), "%s::N" % inner])
        values = [self.r.pick(["%s::L(%s)" % (outer, make_inner()), "%s::R(%s, %s)" % (outer, make_inner(), self.int(U8, 1).c), "%s::Z" % outer]) for _ in range(self.r.between(3, 5))]
        with self.loop("for", len(values)), self.blk("for v in [%s] {" % ", ".join(values), flush=False):
            self.lines(
                """
                match v {
                    $outer::L($inner::A(x)) | $outer::R($inner::A(x), _) => {
                        $TX
                    }
                    $outer::R($inner::B(x, y), k @ 0..=$cut) => {
                        $TX
                        $TY
                        t(@@, k as u64);
                    }
                    $outer::L($inner::B(_, y)) | $outer::R($inner::B(_, y), _) => {
                        $TY
                    }
                    $outer::L(inner) | $outer::R(inner, _) => {
                        t(@@, matches!(inner, $inner::N) as u64);
                    }
                    $outer::Z => {
                        t(@@, 0);
                    }
                }
                """,
                inner=inner,
                outer=outer,
                cut=self.r.below(255),
                TX=self.tx(a, "x"),
                TY=self.tx(b, "y"),
            )

    def en_imports(self):
        """Variants that are imported by a glob, so that a pattern's name is a variant and not a variable."""
        name = self.u("Dir")
        self.top(
            """
            enum $name {
                North,
                East(u8),
                South,
                West { far: bool },
            }
            impl Clone for $name { fn clone(&self) -> $name { *self } }
            impl Copy for $name {}
            """,
            name=name,
        )
        values = [self.r.pick(["North", "East(%s)" % self.int(U8, 1).c, "South", "West { far: %s }" % self.boolean(1).c]) for _ in range(self.r.between(2, 4))]
        with self.blk("{", flush=False):
            self.e("use %s::*;" % name)
            with self.loop("for", len(values)), self.blk("for d in [%s] {" % ", ".join(values), flush=False):
                self.lines(
                    """
                    let turned = match d {
                        North => East(1),
                        East(n) if n > $cut => South,
                        East(n) => East(n.wrapping_add(1)),
                        South => West { far: false },
                        West { far } => if far { North } else { West { far: true } },
                    };
                    t(@@, match turned { North => 0, East(n) => 100 + n as u64, South => 2, West { far } => 3 + far as u64 });
                    """,
                    cut=self.r.below(255),
                )

    # Patterns.

    @forked
    def th_patterns(self):
        self.several([self.pa_if_let, self.pa_modes, self.pa_at, self.pa_or, self.pa_ranges, self.pa_guards, self.pa_consts, self.pa_let_else, self.pa_params, self.pa_exhaustive, self.pa_while_let], 2, 5)

    def pa_if_let(self):
        """A random pattern for a random type, in `if let` and in `matches!`."""
        ty = self.agg_ty()
        if isinstance(ty, IntT):
            ty = TupT([self.small_ity(), OptT(self.small_ity())])
        var = self.fresh(ty)
        self.scopes.append([])
        pattern = self.pattern(ty, 2, True)
        self.scopes.pop()
        bound = self.bound
        with self.blk("if let %s = %s {" % (pattern, var.name)):
            self.bind_pattern()
            self.e("t(%d, 1);" % self.tag())
            for name, t, _, _ in bound:
                self.e(self.tx(t, name))
        with self.blk("else {"):
            self.e("t(%d, 0);" % self.tag())
        self.scopes.append([])
        pattern = self.pattern(ty, 2, True)
        self.scopes.pop()
        self.bound = []
        self.e("t(%d, matches!(%s, %s) as u64);" % (self.tag(), var.name, re.sub(r"\bp\d+ @ ", "", re.sub(r"\bp\d+\b(?! @)", "_", pattern))))
        var.used = True

    def pa_modes(self):
        """How a pattern binds when it matches through a reference."""
        a, b = self.narrow_ity(), self.narrow_ity()
        pair, opt = self.name(), self.name()
        self.e("let mut %s: (%s, %s) = (%s, %s);" % (pair, a.name, b.name, self.int(a, 1).c, self.int(b, 1).c))
        self.e("let mut %s: Option<%s> = %s;" % (opt, a.name, self.value(OptT(a), 1).c))
        for _ in range(self.r.between(2, 4)):
            k = self.r.below(9)
            if k == 0:
                self.e("match &%s { (x, y) => { %s %s } }" % (pair, self.tx(a, "(*x)"), self.tx(b, "(*y)")))
            elif k == 1:
                self.e("match &mut %s { (x, _) => { *x = x.wrapping_add(%s); } }" % (pair, self.lit(a, self.r.between(1, 9))))
            elif k == 2:
                self.e("{ let (ref x, ref mut y) = %s; *y = y.wrapping_mul(3); %s %s }" % (pair, self.tx(a, "(*x)"), self.tx(b, "(*y)")))
            elif k == 3:
                self.e("{ let &(x, y) = &%s; %s %s }" % (pair, self.tx(a, "x"), self.tx(b, "y")))
            elif k == 4:
                self.e("match &%s { Some(w) if *w > %s => { %s } Some(w) => { %s } None => { t(%d, 0); } }" % (opt, self.int(a, 1).c, self.tx(a, "(*w)"), self.tx(a, "w.wrapping_neg()"), self.tag()))
            elif k == 5:
                self.e("if let Some(w) = &mut %s { *w = w.wrapping_sub(%s); }" % (opt, self.lit(a, self.r.between(1, 9))))
            elif k == 6:
                self.e("if let (x, Some(w)) = (&mut %s.0, %s.as_ref()) { *x = x.wrapping_add(*w); }" % (pair, opt))
            elif k == 7:
                self.e("for &(x, y) in [%s, (%s, %s)].iter() { %s %s }" % (pair, self.int(a, 1).c, self.int(b, 1).c, self.tx(a, "x"), self.tx(b, "y")))
            else:
                self.e("{ let (x, y) = &mut %s; std::mem::swap(x, &mut %s); %s }" % (pair, self.fresh(a, True).name, self.tx(b, "(*y)")))
        self.e("%s %s" % (self.tx(a, "%s.0" % pair), self.tx(b, "%s.1" % pair)))
        self.e(self.tx(OptT(a), opt))

    def pa_at(self):
        ty = self.small_ity()
        low, high = sorted([self.pick_val(ty), self.pick_val(ty)])
        values = ", ".join(self.int(ty, 1).c for _ in range(self.r.between(2, 4)))
        lit = self.pattern_literal
        with self.loop("for", 4), self.blk("for v in [%s] {" % values, flush=False):
            k = self.r.below(3)
            if k == 0:
                self.e("match v { n @ %s..=%s => { %s } n @ (%s | %s) => { t(%d, n as u64 ^ 1); } n => { t(%d, n as u64 ^ 2); } }" % (lit(ty, low), lit(ty, high), self.tx(ty, "n"), lit(ty, ty.lo), lit(ty, ty.hi), self.tag(), self.tag()))
            elif k == 1:
                self.e("match Some(v) { whole @ Some(%s..=%s) => { t(%d, whole.is_some() as u64); } Some(n @ %s..) => { %s } other => { t(%d, other.map_or(0, |n| n as u64)); } }" % (lit(ty, low), lit(ty, high), self.tag(), lit(ty, 0), self.tx(ty, "n"), self.tag()))
            else:
                self.e("match (v, v.wrapping_add(1)) { p @ (%s, _) => { t(%d, p.1 as u64); } (a @ %s..=%s, b) | (b, a @ %s) => { %s %s } p => { t(%d, p.0 as u64); } }" % (lit(ty, low), self.tag(), lit(ty, low), lit(ty, high), lit(ty, ty.hi), self.tx(ty, "a"), self.tx(ty, "b"), self.tag()))

    def pa_or(self):
        a = self.small_ity()
        values = ", ".join("(%s, %s)" % (self.int(a, 1).c, self.int(a, 1).c) for _ in range(self.r.between(2, 4)))
        lit = self.pattern_literal
        c1, c2, c3 = (lit(a, self.r.between(0, 9)) for _ in range(3))
        with self.loop("for", 4), self.blk("for v in [%s] {" % values, flush=False):
            k = self.r.below(3)
            if k == 0:
                self.e("match v { (x, %s) | (%s, x) => { %s } (%s | %s, y) | (y, %s) => { t(%d, y as u64 ^ 3); } (x, y) => { t(%d, (x ^ y) as u64); } }" % (c1, c1, self.tx(a, "x"), c2, c3, c2, self.tag(), self.tag()))
            elif k == 1:
                self.e("match (Some(v.0), v.1) { (Some(%s | %s | %s), _) => { t(%d, 1); } (Some(_), %s | %s) | (None, _) => { t(%d, 2); } _ => { t(%d, 3); } }" % (c1, c2, c3, self.tag(), c1, c2, self.tag(), self.tag()))
            else:
                self.e("if let ((%s | %s), w) | (w, (%s | %s)) = v { %s } else { t(%d, 0); }" % (c1, c2, c1, c3, self.tx(a, "w"), self.tag()))

    def pa_ranges(self):
        k = self.r.below(3)
        if k == 0 and self.on("chars"):
            values = ", ".join(self.char(1).c for _ in range(self.r.between(2, 5)))
            with self.loop("for", 5):
                self.e("for c in [%s] { t(%d, match c { 'a'..='f' => 1, 'g'..='z' | 'A'..='Z' => 2, '0'..='9' => 3, ' ' | '_' | '\\n' => 4, '\\u{80}'.. => 5, _ => 6 }); }" % (values, self.tag()))
        elif k == 1:
            ty = self.r.pick([I8, I16, I32, I64])
            values = ", ".join(self.int(ty, 1).c for _ in range(self.r.between(2, 5)))
            with self.loop("for", 5):
                self.e("for v in [%s] { t(%d, match v { %s::MIN..=-100 => 1, -99..=-1 => 2, 0 => 3, 1..100 => 4, 100.. => 5 }); }" % (values, self.tag(), ty.name))
        else:
            ty = self.r.pick([U8, U16, U32, U64, USIZE])
            cut = self.r.between(2, 200)
            values = ", ".join(self.int(ty, 1).c for _ in range(self.r.between(2, 5)))
            with self.loop("for", 5):
                self.e("for v in [%s] { t(%d, match v { 0 => 1, 1..%d => 2, %d..=%s => 3, _ => 4 }); }" % (values, self.tag(), cut, cut, self.r.pick(["250", "%s::MAX" % ty.name])))

    def pa_guards(self):
        """Guards that print, so the order in which arms are tried shows."""
        check = self.u("check")
        self.top("fn $check(tag: u32, result: bool) -> bool {\n    t(tag, result as u64);\n    result\n}", check=check)
        ty = self.small_ity()
        values = ", ".join(self.int(ty, 1).c for _ in range(self.r.between(2, 4)))
        with self.loop("for", 12), self.blk("for v in [%s] {" % values, flush=False):
            self.lines(
                """
                match v {
                    n if $check(@@, n > $a) && $check(@@, n < $b) => {
                        t(@@, 1);
                    }
                    $c => {
                        t(@@, 2);
                    }
                    n if $check(@@, n & 1 == 0) || $check(@@, n == $a) => {
                        t(@@, 3);
                    }
                    _ => {
                        t(@@, 4);
                    }
                }
                """,
                check=check,
                a=self.lit(ty, self.pick_val(ty)),
                b=self.lit(ty, self.pick_val(ty)),
                c=self.pattern_literal(ty, self.pick_val(ty)),
            )

    def pa_consts(self):
        ty = self.small_ity()
        first, pair = self.u("FIRST"), self.u("PAIR")
        a, b = self.pick_val(ty), self.pick_val(ty)
        self.top("const $first: $T = $a;\nconst $pair: ($T, bool) = ($b, true);", first=first, pair=pair, T=ty.name, a=self.lit(ty, a), b=self.lit(ty, b))
        values = ", ".join(self.r.pick([self.lit(ty, a), self.lit(ty, b), self.int(ty, 1).c]) for _ in range(self.r.between(3, 5)))
        with self.loop("for", 5):
            self.e("for v in [%s] { t(%d, match (v, v & 1 == 0) { (%s, _) => 1, %s => 2, (_, true) => 3, (%s::MAX, false) => 4, _ => 5 }); }" % (values, self.tag(), first, pair, ty.name))

    def pa_let_else(self):
        ty = self.narrow_ity()
        values = ", ".join(self.value(OptT(ty), 1).c for _ in range(self.r.between(2, 4)))
        with self.loop("for", 4), self.blk("for v in [%s] {" % values, flush=False):
            self.e("let Some(w) = v else { t(%d, 0); continue; };" % self.tag())
            self.e("let (low, rest) = (w & 1, w >> 1);")
            self.e("%s %s" % (self.tx(ty, "low"), self.tx(ty, "rest")))
        label = "'%s" % self.name("b")
        opt = self.fresh(OptT(ty))
        opt.used = True
        with self.blk("%s: {" % label, flush=False):
            self.e("let Some(w) = %s else { t(%d, 0); break %s; };" % (opt.name, self.tag(), label))
            self.e(self.tx(ty, "w"))

    def pa_params(self):
        """Patterns in the parameters of a function and of a closure."""
        a, b = self.narrow_ity(), self.narrow_ity()
        name = self.u("apart")
        self.top(
            """
            fn $name((x, y): ($A, $B), [p, q]: [$A; 2], &last: &$B) -> u64 {
                (x ^ p) as u64 ^ ((y as u64) << 8) ^ ((q as u64) << 16) ^ ((last as u64) << 24)
            }
            """,
            name=name,
            A=a.name,
            B=b.name,
        )
        self.e("t(%d, %s((%s, %s), [%s, %s], &%s));" % (self.tag(), name, self.int(a, 1).c, self.int(b, 1).c, self.int(a, 1).c, self.int(a, 1).c, P(self.int(b, 1))))
        if self.on("closures"):
            f = self.name("f")
            self.e("let %s = |(x, y): (%s, %s), &z: &%s| (x as u64) ^ ((y as u64) << 7) ^ (z as u64);" % (f, a.name, b.name, a.name))
            self.e("t(%d, %s((%s, %s), &%s));" % (self.tag(), f, self.int(a, 1).c, self.int(b, 1).c, P(self.int(a, 1))))

    def pa_exhaustive(self):
        """Matches that are complete with no `_`."""
        k = self.r.below(3)
        if k == 0:
            self.e("t(%d, match (%s, %s) { (true, true) => 1, (true, false) => 2, (false, _) => 3 });" % (self.tag(), self.boolean(2).c, self.boolean(2).c))
        elif k == 1:
            cut1, cut2 = sorted([self.r.between(1, 120), self.r.between(121, 254)])
            self.e("t(%d, match (%s) { 0..=%d => 1, %d..=%d => 2, %d..=255 => 3 });" % (self.tag(), self.int(U8, 2).c, cut1 - 1, cut1, cut2, cut2 + 1))
        else:
            self.e("t(%d, match (%s) { i8::MIN..=-1 | 1..=i8::MAX => 1, 0 => 2 });" % (self.tag(), self.int(I8, 2).c))
            self.e("t(%d, match %s { Some(true) => 1, Some(false) => 2, None => 3 });" % (self.tag(), self.r.pick(["Some(%s)" % self.boolean(1).c, "None::<bool>"])))

    def pa_while_let(self):
        ty = self.narrow_ity()
        n = self.r.between(2, 5)
        it = self.name("it")
        self.e("let mut %s = [%s].into_iter();" % (it, ", ".join(self.int(ty, 1).c for _ in range(n))))
        with self.loop("while", n), self.blk("while let Some(w) = %s.next() {" % it, flush=False):
            self.e(self.tx(ty, "w"))
            self.e("if let Some(peeked) = %s.clone().next() { %s }" % (it, self.tx(ty, "peeked")))

    # `Option` and `Result`.

    @forked
    def th_options(self):
        ty = self.narrow_ity()
        self.opt_ty = ty
        names = [self.fresh(OptT(ty), d=1).name for _ in range(2)]
        for name in names:
            self.e(self.tx(OptT(ty), name))
        self.opts = names
        self.several([self.op_map, self.op_logic, self.op_unwrap, self.op_tests, self.op_change, self.op_result, self.op_compare], 3, 6)
        for var in self.scopes[-1]:
            var.used = True

    def op_map(self):
        ty, o, c = self.opt_ty, self.r.pick(self.opts), self.int(self.opt_ty, 1).c
        k = self.r.below(7)
        call = [
            "%s.map(|w| w.wrapping_add(%s))" % (o, c),
            "%s.and_then(|w| w.checked_mul(%s))" % (o, c),
            "%s.filter(|w| *w > %s)" % (o, c),
            "%s.zip(%s).map(|(a, b)| a ^ b)" % (o, self.r.pick(self.opts)),
            "%s.map(Some).flatten()" % o,
            "Some(%s).flatten()" % o,
            "%s.and_then(|w| if w & 1 == 0 { Some(w >> 1) } else { None })" % o,
        ][k]
        self.e(self.tx(OptT(ty), call))

    def op_logic(self):
        ty, o, p = self.opt_ty, self.r.pick(self.opts), self.r.pick(self.opts)
        call = self.r.pick(["%s.or(%s)", "%s.and(%s)", "%s.xor(%s)", "%s.or_else(|| %s)", "%s.max(%s)", "%s.min(%s)"]) % (o, p)
        self.e(self.tx(OptT(ty), call))

    def op_unwrap(self):
        ty, o, c = self.opt_ty, self.r.pick(self.opts), self.int(self.opt_ty, 1).c
        call = self.r.pick(
            [
                "%s.unwrap_or(%s)" % (o, c),
                "%s.unwrap_or_else(|| %s)" % (o, c),
                "%s.unwrap_or_default()" % o,
                "%s.map_or(%s, |w| !w)" % (o, c),
                "%s.map_or_else(|| %s, |w| w.wrapping_neg())" % (o, c),
                "%s.into_iter().chain(Some(%s)).fold(0, |a, w| a ^ w)" % (o, c),
            ]
        )
        self.e(self.tx(ty, call))

    def op_tests(self):
        ty, o, c = self.opt_ty, self.r.pick(self.opts), self.int(self.opt_ty, 1).c
        call = self.r.pick(["%s.is_some()" % o, "%s.is_none()" % o, "%s.is_some_and(|w| w < %s)" % (o, c), "%s == Some(%s)" % (o, c), "%s.iter().count() == 1" % o, "matches!(%s, Some(w) if w != %s)" % (o, c)])
        self.e("t(%d, (%s) as u64);" % (self.tag(), call))

    def op_change(self):
        ty = self.opt_ty
        m = self.name("m")
        c = lambda: self.int(ty, 1).c
        self.e("let mut %s: Option<%s> = %s;" % (m, ty.name, self.r.pick(self.opts)))
        for _ in range(self.r.between(1, 3)):
            k = self.r.below(7)
            if k == 0:
                self.e(self.tx(OptT(ty), "%s.take()" % m))
            elif k == 1:
                self.e(self.tx(OptT(ty), "%s.replace(%s)" % (m, c())))
            elif k == 2:
                self.e("*%s.get_or_insert(%s) ^= %s;" % (m, c(), self.lit(ty, self.r.between(1, 9))))
            elif k == 3:
                self.e("if let Some(w) = %s.as_mut() { *w = w.wrapping_add(%s); }" % (m, c()))
            elif k == 4:
                self.e("*%s.insert(%s) |= %s;" % (m, c(), self.lit(ty, 1)))
            elif k == 5:
                self.e(self.tx(ty, "(*%s.get_or_insert_with(|| %s))" % (m, c())))
            else:
                self.e("%s = %s.map(|w| w.rotate_left(%d));" % (m, m, self.r.between(1, 7)))
        self.e(self.tx(OptT(ty), m))

    def op_result(self):
        ty, o = self.opt_ty, self.r.pick(self.opts)
        res = self.name("res")
        self.e("let %s: Result<%s, u8> = %s.ok_or(%s);" % (res, ty.name, o, self.int(U8, 1).c))
        c = self.int(ty, 1).c
        for _ in range(self.r.between(2, 4)):
            k = self.r.below(9)
            if k == 0:
                self.e("match %s { Ok(w) => { %s } Err(e) => { t(%d, e as u64); } }" % (res, self.tx(ty, "w"), self.tag()))
            elif k == 1:
                self.e(self.tx(OptT(ty), "%s.ok()" % res))
            elif k == 2:
                self.e(self.tx(OptT(U8), "%s.err()" % res))
            elif k == 3:
                self.e(self.tx(ty, "%s.unwrap_or(%s)" % (res, c)))
            elif k == 4:
                self.e(self.tx(ty, "%s.map(|w| w.wrapping_mul(3)).unwrap_or_else(|e| e as %s)" % (res, ty.name)))
            elif k == 5:
                self.e("t(%d, %s.map_err(|e| e as u32 + 1000).err().unwrap_or(7) as u64);" % (self.tag(), res))
            elif k == 6:
                self.e(self.tx(OptT(ty), "%s.and_then(|w| if w > %s { Ok(w) } else { Err(3u8) }).ok()" % (res, c)))
            elif k == 7:
                self.e("t(%d, (%s.is_ok() as u64) << 1 | %s.is_err() as u64);" % (self.tag(), res, res))
            else:
                self.e("t(%d, (%s == Ok(%s)) as u64 + (%s < Err(9)) as u64);" % (self.tag(), res, c, res))

    def op_compare(self):
        ty = self.opt_ty
        o, p = self.r.pick(self.opts), self.r.pick(self.opts)
        self.e("t(%d, (%s < %s) as u64 | ((%s == %s) as u64) << 1 | ((None < %s) as u64) << 2);" % (self.tag(), o, p, o, p, o))
        self.e("t(%d, %s.cmp(&%s) as i8 as u64);" % (self.tag(), o, p))
        if self.on("vecs"):
            self.e("t(%d, [%s, %s, Some(%s)].into_iter().collect::<Option<Vec<%s>>>().map_or(99, |v| v.len()) as u64);" % (self.tag(), o, p, self.int(ty, 1).c, ty.name))

    # `?`.

    @forked
    def th_try(self):
        ty = self.narrow_ity()
        small, large, step, chain, opt, total = (self.u(n) for n in ["Small", "Large", "step", "chain", "opt", "total"])
        self.top(
            """
            enum $small {
                Zero(u8),
                Big($T),
            }
            enum $large {
                From($small),
                Odd,
            }
            impl From<$small> for $large {
                fn from(e: $small) -> $large {
                    t(@@, 0);
                    $large::From(e)
                }
            }
            impl $large {
                fn code(&self) -> u64 {
                    match self {
                        $large::From($small::Zero(n)) => *n as u64,
                        $large::From($small::Big(n)) => 1000 ^ (*n as u64),
                        $large::Odd => 7,
                    }
                }
            }
            fn $step(x: $T) -> Result<$T, $small> {
                if x == $c1 {
                    Err($small::Zero(x as u8))
                } else if x > $c2 {
                    Err($small::Big(x))
                } else {
                    Ok(x.wrapping_mul(3).wrapping_add(1))
                }
            }
            fn $chain(a: $T, b: $T) -> Result<$T, $large> {
                let x = $step(a)?;
                t(@@, x as u64);
                let y = $step(b ^ x)?;
                if y & 1 == 1 {
                    return Err($large::Odd);
                }
                Ok(x.wrapping_add($step(y)?))
            }
            fn $opt(a: $T, b: $T) -> Option<$T> {
                let x = a.checked_add(b)?;
                t(@@, x as u64);
                let y = x.checked_mul($c3)?.checked_sub(b)?;
                Some(y ^ 1)
            }
            fn $total(xs: &[$T]) -> Option<$T> {
                let mut acc: $T = 0;
                for w in xs {
                    acc = acc.checked_add(*w)?;
                }
                Some(acc)
            }
            """,
            small=small,
            large=large,
            step=step,
            chain=chain,
            opt=opt,
            total=total,
            T=ty.name,
            c1=self.lit(ty, self.pick_val(ty)),
            c2=self.lit(ty, self.pick_val(ty)),
            c3=self.lit(ty, self.r.between(2, 7)),
        )
        for _ in range(self.r.between(2, 5)):
            k = self.r.below(4)
            a, b = self.int(ty, 2).c, self.int(ty, 2).c
            if k == 0:
                self.e("match %s(%s, %s) { Ok(w) => { %s } Err(e) => { t(%d, e.code()); } }" % (chain, a, b, self.tx(ty, "w"), self.tag()))
            elif k == 1:
                self.e(self.tx(OptT(ty), "%s(%s, %s)" % (opt, a, b)))
            elif k == 2:
                self.e(self.tx(OptT(ty), "%s(&[%s, %s, %s])" % (total, a, b, self.int(ty, 1).c)))
            elif self.on("closures"):
                f = self.name("f")
                self.e("let %s = |w: %s| -> Option<%s> { let v = w.checked_sub(%s)?; Some(v.wrapping_mul(2)) };" % (f, ty.name, ty.name, b))
                self.e(self.tx(OptT(ty), "%s(%s)" % (f, a)))

    # References.

    @forked
    def th_refs(self):
        self.several([self.rf_reborrow, self.rf_places, self.rf_pick, self.rf_fields, self.rf_layers, self.rf_struct, self.rf_iter_mut, self.rf_replace], 2, 5)

    def bump_fn(self, ty):
        name = self.u("bump")
        self.top(
            """
            fn $name(x: &mut $T, by: $T) -> $T {
                let old = *x;
                *x = old.wrapping_add(by);
                old
            }
            """,
            name=name,
            T=ty.name,
        )
        return name

    def rf_reborrow(self):
        ty = self.ity()
        a = self.fresh(ty, True)
        a.hidden = True
        with self.blk("{", flush=False):
            self.e("let r = &mut %s;" % a.name)
            self.e("*r = (*r).wrapping_add(%s);" % self.int(ty, 2).c)
            self.e("let r2 = &mut *r;")
            self.e("*r2 ^= %s;" % self.int(ty, 1).c)
            self.e("let r3 = &*r2;")
            self.e(self.tx(ty, "(*r3)"))
            self.e("*r = r.rotate_left(%d);" % self.r.between(1, 7))
        a.hidden = False
        self.trace_var(a)

    def rf_places(self):
        """A `&mut` to a field, to an element and to an element of a field."""
        ty = self.ity()
        bump = self.bump_fn(ty)
        n = self.r.between(2, 4)
        tup, arr = self.name(), self.name()
        self.e("let mut %s: (%s, [%s; %d]) = (%s, [%s; %d]);" % (tup, ty.name, ty.name, n, self.int(ty, 1).c, self.int(ty, 1).c, n))
        self.e("let mut %s: [(%s, bool); %d] = [(%s, %s); %d];" % (arr, ty.name, n, self.int(ty, 1).c, self.boolean(1).c, n))
        for _ in range(self.r.between(2, 4)):
            place = self.r.pick(["%s.0" % tup, "%s.1[%s]" % (tup, self.index(n).c), "%s[%s].0" % (arr, self.index(n).c)])
            self.e(self.tx(ty, "%s(&mut %s, %s)" % (bump, place, self.int(ty, 1).c)))
        self.e("{ let (p, q) = (&mut %s.0, &mut %s.1[%d]); std::mem::swap(p, q); }" % (tup, tup, self.r.below(n)))
        self.e("{ let slot = &mut %s[%d]; slot.0 = slot.0.wrapping_mul(5); slot.1 = !slot.1; }" % (arr, self.r.below(n)))
        self.e(self.tx(ty, "%s.0" % tup))
        with self.loop("for", n):
            self.e("for w in %s.1 { %s }" % (tup, self.tx(ty, "w")))
            self.e("for w in %s { %s t(%d, w.1 as u64); }" % (arr, self.tx(ty, "w.0"), self.tag()))

    def rf_pick(self):
        ty = self.ity()
        pick, pick_mut = self.u("pick"), self.u("pick_mut")
        self.top(
            """
            fn $pick<'a>(first: bool, x: &'a $T, y: &'a $T) -> &'a $T {
                if first { x } else { y }
            }
            fn $pick_mut<'a>(first: bool, x: &'a mut $T, y: &'a mut $T) -> &'a mut $T {
                if first { x } else { y }
            }
            """,
            pick=pick,
            pick_mut=pick_mut,
            T=ty.name,
        )
        a, b = self.fresh(ty, True), self.fresh(ty, True)
        self.e(self.tx(ty, "(*%s(%s, &%s, &%s))" % (pick, self.boolean(2).c, a.name, b.name)))
        cond = self.boolean(2).c
        value = self.int(ty, 2).c
        self.e("*%s(%s, &mut %s, &mut %s) = %s;" % (pick_mut, cond, a.name, b.name, value))
        self.e("{ let chosen = %s(%s, &mut %s, &mut %s); *chosen = chosen.wrapping_sub(1); }" % (pick_mut, self.boolean(1).c, b.name, a.name))
        self.trace_var(a)
        self.trace_var(b)

    def rf_fields(self):
        """Borrows of separate fields that are alive at once."""
        a, b = self.ity(), self.ity()
        pair = self.name()
        self.e("let mut %s: (%s, %s, %s) = (%s, %s, %s);" % (pair, a.name, b.name, a.name, self.int(a, 1).c, self.int(b, 1).c, self.int(a, 1).c))
        with self.blk("{", flush=False):
            self.e("let first = &%s.0;" % pair)
            self.e("let second = &mut %s.1;" % pair)
            self.e("*second = second.wrapping_add(%s);" % self.cast_of(a, b, "*first"))
            self.e("%s.2 = first.wrapping_mul(3);" % pair)
            self.e(self.tx(a, "(*first)"))
        self.e("%s %s %s" % (self.tx(a, "%s.0" % pair), self.tx(b, "%s.1" % pair), self.tx(a, "%s.2" % pair)))

    def cast_of(self, source, target, code):
        return code if source == target else "(%s as %s)" % (code, target.name)

    def rf_layers(self):
        """Methods and operators through several layers of `&`."""
        ty = self.ity()
        a = self.fresh(ty)
        a.used = True
        with self.blk("{", flush=False):
            self.e("let r = &%s;" % a.name)
            self.e("let rr = &r;")
            self.e("let rrr = &rr;")
            self.e(self.tx(ty, "(***rrr)"))
            self.e(self.tx(ty, "rr.wrapping_add(%s)" % self.int(ty, 1).c))
            self.e("t(%d, rrr.count_ones() as u64);" % self.tag())
            self.e("t(%d, (**rr == %s) as u64 | ((r < &%s) as u64) << 1);" % (self.tag(), a.name, P(self.int(ty, 1))))
            self.e("let copy: %s = **rr;" % ty.name)
            self.e(self.tx(ty, "copy.max(*r)"))

    def rf_struct(self):
        """A struct that holds a `&mut`."""
        ty = self.ity()
        name = self.u("Acc")
        self.top(
            """
            struct $name<'a> {
                total: &'a mut $T,
                calls: u32,
            }
            impl<'a> $name<'a> {
                fn add(&mut self, by: $T) -> &mut Self {
                    *self.total = self.total.wrapping_add(by);
                    self.calls += 1;
                    self
                }
                fn finish(self) -> u32 {
                    *self.total = !*self.total;
                    self.calls
                }
            }
            """,
            name=name,
            T=ty.name,
        )
        a = self.fresh(ty, True)
        a.hidden = True
        with self.blk("{", flush=False):
            self.e("let mut acc = %s { total: &mut %s, calls: 0 };" % (name, a.name))
            self.e("acc.add(%s).add(%s);" % (self.int(ty, 1).c, self.int(ty, 1).c))
            self.e("*acc.total ^= %s;" % self.int(ty, 1).c)
            self.e("{ let inner = &mut *acc.total; *inner = inner.wrapping_mul(7); }")
            self.e("acc.add(%s);" % self.int(ty, 1).c)
            self.e("t(%d, acc.finish() as u64);" % self.tag())
        a.hidden = False
        self.trace_var(a)

    def rf_iter_mut(self):
        ty = self.ity()
        n = self.r.between(2, 5)
        xs = self.name("xs")
        self.e("let mut %s: [%s; %d] = [%s];" % (xs, ty.name, n, ", ".join(self.int(ty, 1).c for _ in range(n))))
        k = self.r.below(4)
        if k == 0:
            self.e("for (i, w) in %s.iter_mut().enumerate() { *w = w.wrapping_add(i as %s); }" % (xs, ty.name))
        elif k == 1:
            self.e("if let Some(w) = %s.get_mut(%d) { *w = %s; }" % (xs, self.r.below(n + 2), self.int(ty, 1).c))
        elif k == 2:
            self.e("{ let last = %s.last_mut(); if let Some(w) = last { *w = w.wrapping_neg(); } }" % xs)
        else:
            self.e("{ let mut it = %s.iter_mut(); if let (Some(a), Some(b)) = (it.next(), it.next_back()) { std::mem::swap(a, b); } }" % xs)
        with self.loop("for", n):
            self.e("for w in %s.iter() { %s }" % (xs, self.tx(ty, "(*w)")))

    def rf_replace(self):
        ty = self.ity()
        a, b = self.fresh(ty, True), self.fresh(ty, True)
        self.e(self.tx(ty, "std::mem::replace(&mut %s, %s)" % (a.name, self.lit(ty, self.pick_val(ty)))))
        self.e(self.tx(ty, "std::mem::take(&mut %s)" % b.name))
        self.e("std::mem::swap(&mut %s, &mut %s);" % (a.name, b.name))
        self.trace_var(a)
        self.trace_var(b)
