# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Themes about functions and traits: closures, function pointers, traits, generics, associated items,
impls for references, method lookup, operator traits, `dyn` and the derives."""

from .core import BOOL, CHAR, I8, I16, I32, I64, U8, U16, U32, U64, USIZE, H, OptT, P
from .rng import forked


class CodeThemes:
    def narrow(self):
        return self.narrow_ity()

    def x(self, ty, d=2):
        """The text of a random expression of this type, which can stand as an operand or a receiver."""
        return P(self.value(ty, d))

    def trx(self, ty, code):
        self.e(self.tx(ty, code))

    def copy_impl(self, name, generics=""):
        return "impl%s Clone for %s { fn clone(&self) -> Self { *self } }\nimpl%s Copy for %s {}" % (generics, name, generics, name)

    # Closures.

    @forked
    def th_closures(self):
        self.several([self.cl_by_ref, self.cl_fn_mut, self.cl_move, self.cl_callers, self.cl_returned, self.cl_fields, self.cl_once, self.cl_stored, self.cl_nested, self.cl_inferred], 2, 5)

    def cl_by_ref(self):
        ty = self.ity()
        k, f = self.name("k"), self.name("f")
        self.e("let %s: %s = %s;" % (k, ty.name, self.x(ty)))
        self.e("let %s = |x: %s| x.wrapping_add(%s) ^ %s;" % (f, ty.name, k, self.x(ty, 1)))
        self.trx(ty, "%s(%s)" % (f, self.x(ty)))
        self.trx(ty, "%s(%s(%s))" % (f, f, k))

    def cl_fn_mut(self):
        ty = self.ity()
        count, inc = self.name("n"), self.name("f")
        self.e("let mut %s: %s = %s;" % (count, ty.name, self.x(ty)))
        with self.blk("{", flush=False):
            self.e("let mut %s = |by: %s| { %s = %s.wrapping_mul(3).wrapping_add(by); %s };" % (inc, ty.name, count, count, count))
            self.trx(ty, "%s(%s)" % (inc, self.x(ty)))
            self.trx(ty, "%s(%s)" % (inc, self.x(ty)))
        self.trx(ty, count)

    def cl_move(self):
        """A `move` closure has its own copy, so a later change of the variable doesn't reach it."""
        ty = self.ity()
        k, snap, own = self.name("k"), self.name("f"), self.name("f")
        self.e("let mut %s: %s = %s;" % (k, ty.name, self.x(ty)))
        self.e("let %s = move || %s;" % (snap, k))
        self.e("let mut %s = move |by: %s| { %s = %s.wrapping_add(by); %s };" % (own, ty.name, k, k, k))
        self.e("%s = %s.wrapping_mul(%s);" % (k, k, self.lit(ty, 3)))
        self.trx(ty, "%s()" % snap)
        self.trx(ty, "%s(%s)" % (own, self.x(ty, 1)))
        self.trx(ty, "%s(%s)" % (own, self.x(ty, 1)))
        self.trx(ty, k)

    def cl_callers(self):
        ty = self.ity()
        names = dict((n, self.u(n)) for n in ["apply", "apply_mut", "apply_once", "by_ref", "by_impl"])
        self.top(
            """
            fn $apply<F: Fn($T) -> $T>(f: F, x: $T) -> $T {
                f(f(x))
            }
            fn $apply_mut<F: FnMut($T)>(mut f: F, n: u8) {
                for i in 0..n {
                    f(i as $T);
                }
            }
            fn $apply_once<F: FnOnce() -> $T>(f: F) -> $T {
                f()
            }
            fn $by_ref(f: &dyn Fn($T) -> $T, x: $T) -> $T {
                f(x)
            }
            fn $by_impl(f: impl Fn($T, $T) -> $T, x: $T) -> $T {
                f(x, x.wrapping_add(1))
            }
            """,
            T=ty.name,
            **names,
        )
        k = self.name("k")
        self.e("let %s: %s = %s;" % (k, ty.name, self.x(ty)))
        for _ in range(self.r.between(2, 4)):
            pick = self.r.below(5)
            if pick == 0:
                self.trx(ty, "%s(|x| x %s %s, %s)" % (names["apply"], self.r.pick("^|&"), k, self.x(ty)))
            elif pick == 1:
                acc = self.name("acc")
                self.e("let mut %s: %s = %s;" % (acc, ty.name, self.x(ty, 1)))
                self.e("%s(|x| %s = %s.wrapping_mul(31).wrapping_add(x ^ %s), %d);" % (names["apply_mut"], acc, acc, k, self.r.between(1, 4)))
                self.trx(ty, acc)
            elif pick == 2:
                self.trx(ty, "%s(move || %s.wrapping_neg())" % (names["apply_once"], k))
            elif pick == 3 and self.on("dyn"):
                self.trx(ty, "%s(&|x| x.rotate_left(%d) ^ %s, %s)" % (names["by_ref"], self.r.between(1, 7), k, self.x(ty)))
            else:
                self.trx(ty, "%s(|x, y| x.wrapping_sub(y).wrapping_mul(%s), %s)" % (names["by_impl"], k, self.x(ty)))

    def cl_returned(self):
        ty, other = self.ity(), self.narrow()
        names = dict((n, self.u(n)) for n in ["adder", "counter", "compose"])
        self.top(
            """
            fn $adder(k: $T) -> impl Fn($T) -> $T {
                move |x| x.wrapping_add(k)
            }
            fn $counter(start: $T) -> impl FnMut() -> $T {
                let mut c = start;
                move || {
                    c = c.wrapping_add(1);
                    c
                }
            }
            fn $compose<A, B, C>(f: impl Fn(A) -> B, g: impl Fn(B) -> C) -> impl Fn(A) -> C {
                move |x| g(f(x))
            }
            """,
            T=ty.name,
            **names,
        )
        add, nxt, both, conv = (self.name("f") for _ in range(4))
        self.e("let %s = %s(%s);" % (add, names["adder"], self.x(ty)))
        self.trx(ty, "%s(%s)" % (add, self.x(ty)))
        self.e("let mut %s = %s(%s);" % (nxt, names["counter"], self.x(ty)))
        self.trx(ty, "%s()" % nxt)
        self.trx(ty, "%s()" % nxt)
        self.e("let %s = %s(%s(%s), |x: %s| x.rotate_right(3));" % (both, names["compose"], names["adder"], self.x(ty, 1), ty.name))
        self.trx(ty, "%s(%s)" % (both, self.x(ty)))
        self.e("let %s = %s(|x: %s| x as %s, |y: %s| y.count_ones());" % (conv, names["compose"], ty.name, other.name, other.name))
        self.e("t(%d, %s(%s) as u64);" % (self.tag(), conv, self.x(ty)))

    def cl_fields(self):
        """A closure captures only the field that it uses, so the other can be read while it lives."""
        a, b = self.ity(), self.ity()
        pair, bump = self.name(), self.name("f")
        self.e("let mut %s: (%s, %s) = (%s, %s);" % (pair, a.name, b.name, self.x(a), self.x(b)))
        self.e("let mut %s = || { %s.0 = %s.0.wrapping_add(1); %s.0 };" % (bump, pair, pair, pair))
        self.trx(b, "%s.1" % pair)
        self.trx(a, "%s()" % bump)
        self.e("%s.1 = %s.1.wrapping_mul(%s);" % (pair, pair, self.lit(b, 3)))
        self.trx(a, "%s()" % bump)
        self.e("%s %s" % (self.tx(a, "%s.0" % pair), self.tx(b, "%s.1" % pair)))

    def cl_once(self):
        ty = self.ity()
        own = self.u("Own")
        self.top("struct $own($T, u8);", own=own, T=ty.name)
        v, f, back = self.name(), self.name("f"), self.name()
        self.e("let %s = %s(%s, %s);" % (v, own, self.x(ty), self.x(U8)))
        self.e("let %s = move |by: u8| { let mut inner = %s; inner.1 = inner.1.wrapping_add(by); inner };" % (f, v))
        self.e("let %s = %s(%s);" % (back, f, self.x(U8, 1)))
        self.e("%s t(%d, %s.1 as u64);" % (self.tx(ty, "%s.0" % back), self.tag(), back))

    def cl_stored(self):
        ty = self.ity()
        holder = self.u("Holder")
        self.top(
            """
            struct $holder<F: Fn($T) -> $T> {
                f: F,
                calls: u32,
            }
            impl<F: Fn($T) -> $T> $holder<F> {
                fn call(&mut self, x: $T) -> $T {
                    self.calls += 1;
                    (self.f)(x)
                }
            }
            """,
            holder=holder,
            T=ty.name,
        )
        k, h = self.name("k"), self.name("h")
        self.e("let %s: %s = %s;" % (k, ty.name, self.x(ty)))
        self.e("let mut %s = %s { f: |x: %s| x.wrapping_mul(%s) ^ %s, calls: 0 };" % (h, holder, ty.name, k, self.x(ty, 1)))
        self.trx(ty, "%s.call(%s)" % (h, self.x(ty)))
        self.trx(ty, "%s.call(%s)" % (h, self.x(ty)))
        self.e("t(%d, %s.calls as u64);" % (self.tag(), h))
        if self.on("dyn") and self.on("boxes"):
            fs = self.name("fs")
            self.e("let %s: [Box<dyn Fn(%s) -> %s>; 3] = [Box::new(|x| x.wrapping_add(1)), Box::new(move |x| x ^ %s), Box::new(|x| x.swap_bytes())];" % (fs, ty.name, ty.name, k))
            with self.loop("for", 3):
                self.e("for f in %s.iter() { %s }" % (fs, self.tx(ty, "f(%s)" % self.x(ty, 1))))

    def cl_nested(self):
        ty = self.ity()
        k, a, b, outer = self.name("k"), self.name("f"), self.name("f"), self.name("f")
        self.e("let %s: %s = %s;" % (k, ty.name, self.x(ty)))
        self.e("let %s = |x: %s| x.wrapping_sub(%s);" % (a, ty.name, k))
        self.e("let %s = |y: %s| %s(y).wrapping_mul(%s(%s));" % (b, ty.name, a, a, self.x(ty, 1)))
        self.e("let %s = |x: %s| { let inner = |y: %s| x ^ y.rotate_left(1); inner(%s).wrapping_add(inner(x)) };" % (outer, ty.name, ty.name, k))
        self.trx(ty, "%s(%s)" % (b, self.x(ty)))
        self.trx(ty, "%s(%s)" % (outer, self.x(ty)))
        self.trx(ty, "(|%s: %s| %s.wrapping_add(1))(%s)" % (k, ty.name, k, self.x(ty)))

    def cl_inferred(self):
        """Closures whose parameters get their types from the first call."""
        a = self.ity()
        less, pick, first = self.name("f"), self.name("f"), self.name("f")
        self.e("let %s = |x, y| x < y;" % less)
        self.e("t(%d, %s(%s, %s) as u64);" % (self.tag(), less, self.x(a), self.x(a)))
        self.e("let %s = |c, x, y| if c { x } else { y };" % pick)
        self.trx(a, "%s(%s, %s, %s)" % (pick, self.x(BOOL, 1), self.x(a), self.x(a)))
        self.e("let %s = |pair: (%s, u8)| pair.0;" % (first, a.name))
        self.trx(a, "%s((%s, 0))" % (first, self.x(a)))

    # Function pointers.

    @forked
    def th_fn_pointers(self):
        ty = self.ity()
        names = dict((n, self.u(n)) for n in ["inc", "dbl", "neg", "run", "choose", "apply", "TABLE"])
        self.top(
            """
            fn $inc(x: $T) -> $T {
                x.wrapping_add(1)
            }
            fn $dbl(x: $T) -> $T {
                x.wrapping_mul(2)
            }
            fn $neg(x: $T) -> $T {
                x.wrapping_neg()
            }
            fn $run(f: fn($T) -> $T, x: $T, n: u8) -> $T {
                let mut v = x;
                for _ in 0..n {
                    v = f(v);
                }
                v
            }
            fn $choose(k: u8) -> fn($T) -> $T {
                match k % 3 {
                    0 => $inc,
                    1 => $dbl,
                    _ => $neg,
                }
            }
            fn $apply<F: Fn($T) -> $T>(f: F, x: $T) -> $T {
                f(x)
            }
            const $TABLE: [fn($T) -> $T; 3] = [$neg, $inc, $dbl];
            """,
            T=ty.name,
            **names,
        )
        table = self.name("table")
        self.e("let %s: [fn(%s) -> %s; 4] = [%s, %s, %s, |x| x ^ 1];" % (table, ty.name, ty.name, names["inc"], names["dbl"], names["neg"]))
        for _ in range(self.r.between(3, 6)):
            k = self.r.below(9)
            if k == 0:
                with self.loop("for", 4):
                    self.e("for f in %s.iter() { %s }" % (table, self.tx(ty, "f(%s)" % self.x(ty, 1))))
            elif k == 1:
                self.trx(ty, "%s(%s, %s, %d)" % (names["run"], self.r.pick([names["dbl"], names["inc"], "%s[%d]" % (table, self.r.below(4))]), self.x(ty), self.r.between(0, 5)))
            elif k == 2:
                self.trx(ty, "%s(%s)(%s)" % (names["choose"], self.x(U8), self.x(ty)))
            elif k == 3:
                p = self.name("p")
                self.e("let %s: fn(%s, %s) -> %s = %s::%s;" % (p, ty.name, ty.name, ty.name, ty.name, self.r.pick(["wrapping_add", "wrapping_mul", "wrapping_sub", "min", "max"])))
                self.trx(ty, "%s(%s, %s)" % (p, self.x(ty), self.x(ty)))
            elif k == 4:
                q = self.name("p")
                self.e("let %s: fn(%s) -> u32 = %s::%s;" % (q, ty.name, ty.name, self.r.pick(["count_ones", "leading_zeros", "trailing_zeros"])))
                self.e("t(%d, %s(%s) as u64);" % (self.tag(), q, self.x(ty)))
            elif k == 5:
                self.trx(ty, "%s(%s, %s)" % (names["apply"], self.r.pick([names["inc"], "%s[%s]" % (table, self.index(4).c), names["neg"]]), self.x(ty)))
            elif k == 6:
                self.trx(ty, "%s.iter().fold(%s, |acc, f| f(acc))" % (table, self.x(ty)))
            elif k == 7:
                self.trx(OptT(ty), "%s.map(%s)" % (self.x(OptT(ty), 1), names["dbl"]))
            else:
                self.trx(ty, "%s[%s](%s)" % (names["TABLE"], self.index(3).c, self.x(ty)))

    # Traits.

    @forked
    def th_traits(self):
        self.several([self.tr_shapes, self.tr_super, self.tr_static, self.tr_generic_method, self.tr_parameter], 1, 3)

    def tr_shapes(self):
        a, b = self.narrow(), self.narrow()
        n = dict((x, self.u(x)) for x in ["Shape", "Sq", "Rect", "Tri", "total", "both"])
        self.top(
            """
            trait $Shape {
                fn area(&self) -> u64;
                fn sides(&self) -> u32 {
                    4
                }
                fn score(&self) -> u64 {
                    self.area().wrapping_mul(self.sides() as u64)
                }
            }
            struct $Sq($A);
            struct $Rect {
                w: $B,
                h: $B,
            }
            struct $Tri($A, $A, $B);
            impl $Shape for $Sq {
                fn area(&self) -> u64 {
                    (self.0 as u64).wrapping_mul(self.0 as u64)
                }
            }
            impl $Shape for $Rect {
                fn area(&self) -> u64 {
                    (self.w as u64).wrapping_mul(self.h as u64)
                }
                fn score(&self) -> u64 {
                    self.area() ^ 0xff
                }
            }
            impl $Shape for $Tri {
                fn area(&self) -> u64 {
                    (self.0 as u64) ^ (self.1 as u64).rotate_left(9) ^ (self.2 as u64)
                }
                fn sides(&self) -> u32 {
                    3
                }
            }
            fn $total<S: $Shape>(s: &S) -> u64 {
                s.area().wrapping_add(s.score())
            }
            fn $both(a: &impl $Shape, b: &impl $Shape) -> u64 {
                a.score() ^ b.score().rotate_left(7)
            }
            """,
            A=a.name,
            B=b.name,
            **n,
        )
        sq, rect, tri = self.name(), self.name(), self.name()
        self.e("let %s = %s(%s);" % (sq, n["Sq"], self.x(a)))
        self.e("let %s = %s { h: %s, w: %s };" % (rect, n["Rect"], self.x(b), self.x(b)))
        self.e("let %s = %s(%s, %s, %s);" % (tri, n["Tri"], self.x(a), self.x(a), self.x(b)))
        calls = [
            "%s(&%s)" % (n["total"], sq),
            "%s(&%s)" % (n["total"], rect),
            "%s(&%s, &%s)" % (n["both"], sq, tri),
            "%s(&%s, &%s)" % (n["both"], tri, rect),
            "<%s as %s>::sides(&%s) as u64" % (n["Sq"], n["Shape"], sq),
            "%s::area(&%s)" % (n["Shape"], tri),
            "%s.score()" % rect,
            "%s.sides() as u64 + %s.sides() as u64" % (tri, rect),
        ]
        for call in self.r.sample(calls, self.r.between(3, 6)):
            self.e("t(%d, %s);" % (self.tag(), call))

    def tr_super(self):
        n = dict((x, self.u(x)) for x in ["Named", "Scored", "Player", "best", "ids"])
        self.top(
            """
            trait $Named {
                fn id(&self) -> u32;
            }
            trait $Scored: $Named {
                fn points(&self) -> u32;
                fn tagged(&self) -> u64 {
                    ((self.id() as u64) << 32) | self.points() as u64
                }
            }
            struct $Player(u32, u32);
            impl $Named for $Player {
                fn id(&self) -> u32 {
                    self.0 & 0xff
                }
            }
            impl $Scored for $Player {
                fn points(&self) -> u32 {
                    self.1.wrapping_mul(3)
                }
            }
            fn $best<X: $Scored>(xs: &[X]) -> u64 {
                let mut top = 0u64;
                for x in xs {
                    if x.tagged() > top {
                        top = x.tagged();
                    }
                }
                top
            }
            fn $ids<X: $Named>(xs: &[X]) -> u32 {
                let mut all = 0u32;
                for x in xs {
                    all = all.rotate_left(5) ^ x.id();
                }
                all
            }
            """,
            **n,
        )
        team = self.name()
        count = self.r.between(1, 4)
        self.e("let %s = [%s];" % (team, ", ".join("%s(%s, %s)" % (n["Player"], self.x(U32), self.x(U32)) for _ in range(count))))
        self.e("t(%d, %s(&%s));" % (self.tag(), n["best"], team))
        self.e("t(%d, %s(&%s[..%d]) as u64);" % (self.tag(), n["ids"], team, self.r.between(0, count)))
        self.e("t(%d, %s[0].tagged() ^ %s::id(&%s[%d]) as u64);" % (self.tag(), team, n["Named"], team, count - 1))

    def tr_static(self):
        n = dict((x, self.u(x)) for x in ["Make", "build"])
        self.top(
            """
            trait $Make {
                fn make(seed: u32) -> Self;
                fn zero() -> Self
                where
                    Self: Sized,
                {
                    Self::make(0)
                }
            }
            impl $Make for u8 {
                fn make(seed: u32) -> u8 {
                    seed as u8
                }
            }
            impl $Make for (u16, bool) {
                fn make(seed: u32) -> (u16, bool) {
                    ((seed >> 3) as u16, seed & 1 == 1)
                }
            }
            impl $Make for [u8; 3] {
                fn make(seed: u32) -> [u8; 3] {
                    [seed as u8, (seed >> 8) as u8, 7]
                }
                fn zero() -> [u8; 3] {
                    [9; 3]
                }
            }
            fn $build<X: $Make>(seed: u32) -> X {
                X::make(seed.wrapping_mul(7))
            }
            """,
            **n,
        )
        a, b, c, z = (self.name() for _ in range(4))
        self.e("let %s: u8 = %s(%s);" % (a, n["build"], self.x(U32)))
        self.e("let %s = %s::<(u16, bool)>(%s);" % (b, n["build"], self.x(U32)))
        self.e("let %s = <[u8; 3] as %s>::make(%s);" % (c, n["Make"], self.x(U32)))
        self.e("let %s: (u8, [u8; 3], (u16, bool)) = (%s::zero(), %s::zero(), <(u16, bool)>::zero());" % (z, n["Make"], n["Make"]))
        self.e("t(%d, %s as u64 ^ (%s.0 as u64) << 8 ^ (%s.1 as u64) << 30);" % (self.tag(), a, b, b))
        self.e("t(%d, (%s[0] as u64) << 16 | (%s[1] as u64) << 8 | %s[2] as u64);" % (self.tag(), c, c, c))
        self.e("t(%d, %s.0 as u64 + %s.1[1] as u64 + %s.2.0 as u64);" % (self.tag(), z, z, z))

    def tr_generic_method(self):
        n = dict((x, self.u(x)) for x in ["Visit", "Two", "Run"])
        self.top(
            """
            trait $Visit {
                fn each<F: FnMut(u32)>(&self, f: F);
                fn sum(&self) -> u32 {
                    let mut s = 0u32;
                    self.each(|x| s = s.wrapping_mul(31).wrapping_add(x));
                    s
                }
            }
            struct $Two(u32, u32);
            struct $Run(u32, u8);
            impl $Visit for $Two {
                fn each<F: FnMut(u32)>(&self, mut f: F) {
                    f(self.0);
                    f(self.1);
                }
            }
            impl $Visit for $Run {
                fn each<F: FnMut(u32)>(&self, mut f: F) {
                    for i in 0..(self.1 % 5) {
                        f(self.0.wrapping_add(i as u32));
                    }
                }
            }
            """,
            **n,
        )
        two, run = self.name(), self.name()
        self.e("let %s = %s(%s, %s);" % (two, n["Two"], self.x(U32), self.x(U32)))
        self.e("let %s = %s(%s, %s);" % (run, n["Run"], self.x(U32), self.x(U8)))
        self.e("t(%d, (%s.sum() ^ %s.sum()) as u64);" % (self.tag(), two, run))
        with self.loop("for", 5):
            self.e("%s.each(|x| t(%d, x as u64));" % (run, self.tag()))

    def tr_parameter(self):
        """One type with several impls of a trait that takes a type."""
        n = dict((x, self.u(x)) for x in ["Conv", "W", "generic"])
        self.top(
            """
            trait $Conv<X> {
                fn conv(&self) -> X;
            }
            struct $W(u32);
            impl $Conv<u8> for $W {
                fn conv(&self) -> u8 {
                    self.0 as u8
                }
            }
            impl $Conv<u64> for $W {
                fn conv(&self) -> u64 {
                    (self.0 as u64) << 20
                }
            }
            impl $Conv<bool> for $W {
                fn conv(&self) -> bool {
                    self.0 & 1 == 1
                }
            }
            fn $generic<X>(w: &$W) -> X
            where
                $W: $Conv<X>,
            {
                w.conv()
            }
            """,
            **n,
        )
        w, a, b = self.name(), self.name(), self.name()
        self.e("let %s = %s(%s);" % (w, n["W"], self.x(U32)))
        self.e("let %s: u8 = %s.conv();" % (a, w))
        self.e("let %s: u64 = %s.conv();" % (b, w))
        self.e("t(%d, %s as u64 ^ %s);" % (self.tag(), a, b))
        self.e("t(%d, <%s as %s<bool>>::conv(&%s) as u64);" % (self.tag(), n["W"], n["Conv"], w))
        self.e("t(%d, %s::<u64>(&%s) ^ %s::<u8>(&%s) as u64);" % (self.tag(), n["generic"], w, n["generic"], w))

    # Generics.

    @forked
    def th_generics(self):
        self.several([self.ge_struct, self.ge_functions, self.ge_const, self.ge_either], 1, 3)

    def ge_struct(self):
        a, b = self.ity(), self.ity()
        pair = self.u("Pair")
        self.top(
            """
            struct $Pair<A, B> {
                a: A,
                b: B,
            }
            impl<A: Copy, B: Copy> $Pair<A, B> {
                fn swap(&self) -> $Pair<B, A> {
                    $Pair { a: self.b, b: self.a }
                }
                fn first(&self) -> A {
                    self.a
                }
            }
            impl<A: Copy + PartialOrd> $Pair<A, A> {
                fn larger(&self) -> A {
                    if self.a > self.b { self.a } else { self.b }
                }
            }
            impl $Pair<u8, u8> {
                fn sum(&self) -> u16 {
                    self.a as u16 + self.b as u16
                }
            }
            """,
            Pair=pair,
        )
        p, q, r = self.name(), self.name(), self.name()
        self.e("let %s = %s { a: %s, b: %s };" % (p, pair, self.x(a), self.x(b)))
        self.e("let %s = %s.swap();" % (q, p))
        self.e("%s %s" % (self.tx(b, "%s.first()" % q), self.tx(a, "%s.swap().first()" % q)))
        self.e("let %s = %s { b: %s, a: %s };" % (r, pair, self.x(a), self.x(a)))
        self.trx(a, "%s.larger()" % r)
        self.e("t(%d, %s { a: %s, b: %s }.sum() as u64);" % (self.tag(), pair, self.x(U8), self.x(U8)))
        self.e("t(%d, %s { a: %s, b: %s }.larger() as u64);" % (self.tag(), pair, self.x(BOOL, 1), self.x(BOOL, 1)))

    def ge_functions(self):
        n = dict((x, self.u(x)) for x in ["largest", "count", "pick", "conv", "is_default", "twice", "size"])
        self.top(
            """
            fn $largest<X: PartialOrd + Copy>(xs: &[X]) -> X {
                let mut m = xs[0];
                for &x in xs {
                    if x > m {
                        m = x;
                    }
                }
                m
            }
            fn $count<X: PartialEq>(xs: &[X], v: &X) -> usize {
                let mut n = 0;
                for x in xs {
                    if x == v {
                        n += 1;
                    }
                }
                n
            }
            fn $pick<X>(first: bool, a: X, b: X) -> X {
                if first { a } else { b }
            }
            fn $conv<A: Into<u64>, B: Into<u64>>(a: A, b: B) -> u64 {
                a.into() ^ b.into().rotate_left(13)
            }
            fn $is_default<X: Default + PartialEq>(x: X) -> bool {
                x == X::default()
            }
            fn $twice<X, F: Fn(X) -> X>(f: F, x: X) -> X {
                f(f(x))
            }
            fn $size<X>(_: &X) -> usize {
                std::mem::size_of::<X>()
            }
            """,
            **n,
        )
        for _ in range(self.r.between(3, 6)):
            k = self.r.below(8)
            ty = self.ity()
            if k == 0:
                self.trx(ty, "%s(&[%s])" % (n["largest"], ", ".join(self.x(ty, 1) for _ in range(self.r.between(1, 4)))))
            elif k == 1:
                self.e("t(%d, %s(&[%s], &%s) as u64);" % (self.tag(), n["count"], ", ".join(self.x(ty, 1) for _ in range(self.r.between(0, 4))), P(self.value(ty, 1))))
            elif k == 2:
                self.trx(ty, "%s(%s, %s, %s)" % (n["pick"], self.x(BOOL), self.x(ty), self.x(ty)))
                self.e("t(%d, %s(%s, (%s, 1u8), (%s, 2u8)).1 as u64);" % (self.tag(), n["pick"], self.x(BOOL), self.x(ty, 1), self.x(ty, 1)))
            elif k == 3:
                source, other = self.r.pick([U8, U16, U32, U64, BOOL]), self.r.pick([U8, U16, U32, U64, BOOL] + ([CHAR] if self.on("chars") else []))
                self.e("t(%d, %s(%s, %s));" % (self.tag(), n["conv"], self.x(source), self.x(other)))
            elif k == 4:
                self.e("t(%d, %s(%s) as u64 | (%s((%s, %s)) as u64) << 1 | (%s([0u8; 4]) as u64) << 2);" % (self.tag(), n["is_default"], self.x(ty), n["is_default"], self.x(BOOL, 1), self.x(U8, 1), n["is_default"]))
            elif k == 5 and self.on("closures"):
                self.trx(ty, "%s(|x| x.wrapping_mul(%s), %s)" % (n["twice"], self.lit(ty, 3), self.x(ty)))
                self.trx(BOOL, "%s(|x: bool| !x, %s)" % (n["twice"], self.x(BOOL)))
            elif k == 6:
                self.e("t(%d, (%s(&%s) * 100 + %s(&[%s; 3]) + %s(&[0u16; 2])) as u64);" % (self.tag(), n["size"], P(self.value(ty, 1)), n["size"], self.lit(ty, 0), n["size"]))
            else:
                self.trx(ty, "%s::<%s>(%s, %s, %s)" % (n["pick"], ty.name, self.x(BOOL), self.x(ty), self.x(ty)))

    def ge_const(self):
        n = dict((x, self.u(x)) for x in ["sum_n", "Buf"])
        self.top(
            """
            fn $sum_n<const N: usize>(xs: [u32; N]) -> u64 {
                let mut s = 0u64;
                for x in xs {
                    s = s.wrapping_mul(33).wrapping_add(x as u64);
                }
                s.wrapping_mul(N as u64)
            }
            struct $Buf<const N: usize> {
                data: [u8; N],
            }
            impl<const N: usize> $Buf<N> {
                fn len(&self) -> usize {
                    N
                }
                fn first_last(&self) -> u16 {
                    self.data[0] as u16 * 256 + self.data[N - 1] as u16
                }
            }
            """,
            **n,
        )
        count = self.r.between(1, 5)
        self.e("t(%d, %s([%s]));" % (self.tag(), n["sum_n"], ", ".join(self.x(U32, 1) for _ in range(count))))
        self.e("t(%d, %s::<2>([%s, %s]));" % (self.tag(), n["sum_n"], self.x(U32, 1), self.x(U32, 1)))
        buf = self.name()
        count = self.r.between(1, 5)
        self.e("let %s = %s { data: [%s] };" % (buf, n["Buf"], ", ".join(self.x(U8, 1) for _ in range(count))))
        self.e("t(%d, %s.len() as u64 * 100000 + %s.first_last() as u64);" % (self.tag(), buf, buf))

    def ge_either(self):
        a, b = self.ity(), self.ity()
        either = self.u("Either")
        self.top(
            """
            enum $Either<L, R> {
                Left(L),
                Right(R),
            }
            impl<L, R> $Either<L, R> {
                fn left(self) -> Option<L> {
                    match self {
                        $Either::Left(l) => Some(l),
                        $Either::Right(_) => None,
                    }
                }
                fn flip(self) -> $Either<R, L> {
                    match self {
                        $Either::Left(l) => $Either::Right(l),
                        $Either::Right(r) => $Either::Left(r),
                    }
                }
                fn map_right<X, F: FnOnce(R) -> X>(self, f: F) -> $Either<L, X> {
                    match self {
                        $Either::Left(l) => $Either::Left(l),
                        $Either::Right(r) => $Either::Right(f(r)),
                    }
                }
            }
            """,
            Either=either,
        )
        v = self.name()
        self.e("let %s: %s<%s, %s> = if %s { %s::Left(%s) } else { %s::Right(%s) };" % (v, either, a.name, b.name, H(self.boolean(2)), either, self.x(a), either, self.x(b)))
        self.trx(OptT(b), "%s.flip().left()" % v)
        w = self.name()
        self.e("let %s: %s<%s, %s> = %s::Right(%s);" % (w, either, a.name, b.name, either, self.x(b)))
        if self.on("closures"):
            self.trx(OptT(BOOL), "%s.map_right(|r| r > %s).flip().left()" % (w, self.x(b, 1)))
        else:
            self.trx(OptT(a), "%s.left()" % w)

    # Associated types and constants.

    @forked
    def th_assoc(self):
        self.several([self.as_widen, self.as_limit, self.as_source], 1, 2)

    def as_widen(self):
        n = dict((x, self.u(x)) for x in ["Widen", "go", "bits", "chain"])
        self.top(
            """
            trait $Widen {
                type Out;
                const BITS: u32;
                fn stretch(self) -> Self::Out;
            }
            impl $Widen for u8 {
                type Out = u16;
                const BITS: u32 = 8;
                fn stretch(self) -> u16 {
                    self as u16 * 2
                }
            }
            impl $Widen for u16 {
                type Out = i64;
                const BITS: u32 = 16;
                fn stretch(self) -> i64 {
                    self as i64 - 70000
                }
            }
            impl $Widen for i16 {
                type Out = i64;
                const BITS: u32 = u16::BITS;
                fn stretch(self) -> i64 {
                    self as i64 - 1
                }
            }
            impl $Widen for bool {
                type Out = u8;
                const BITS: u32 = 1;
                fn stretch(self) -> u8 {
                    self as u8 + 4
                }
            }
            fn $go<X: $Widen>(x: X) -> X::Out {
                x.stretch()
            }
            fn $bits<X: $Widen>(_: &X) -> u32 {
                X::BITS.wrapping_mul(3) + <X as $Widen>::BITS
            }
            fn $chain<X: $Widen>(x: X) -> <X::Out as $Widen>::Out
            where
                X::Out: $Widen,
            {
                x.stretch().stretch()
            }
            """,
            **n,
        )
        calls = [
            "%s(%s) as u64" % (n["go"], self.x(U8)),
            "%s(%s) as u64" % (n["go"], self.x(I16)),
            "%s(%s) as u64" % (n["go"], self.x(U16)),
            "%s(%s) as u64" % (n["chain"], self.x(U8)),
            "%s(%s) as u64" % (n["chain"], self.x(BOOL)),
            "%s(&%s) as u64" % (n["bits"], P(self.value(I16, 1))),
            "(<bool as %s>::BITS + <u8 as %s>::BITS) as u64" % (n["Widen"], n["Widen"]),
            "%s::stretch(%s).stretch() as u64" % (n["Widen"], self.x(BOOL, 1)),
        ]
        for call in self.r.sample(calls, self.r.between(3, 6)):
            self.e("t(%d, %s);" % (self.tag(), call))

    def as_limit(self):
        n = dict((x, self.u(x)) for x in ["Limit", "Loose", "Tight", "S"])
        ty = self.ity()
        self.top(
            """
            trait $Limit {
                const MAX: u32 = 100;
                const NAME: (u8, char) = (1, 'd');
                fn cap(x: u32) -> u32 {
                    if x > Self::MAX { Self::MAX } else { x }
                }
            }
            struct $Loose;
            struct $Tight;
            impl $Limit for $Loose {}
            impl $Limit for $Tight {
                const MAX: u32 = $max;
                const NAME: (u8, char) = (2, 't');
            }
            struct $S;
            impl $S {
                const K: $T = $k;
                const TABLE: [u8; 3] = [1, 2, 3];
                const TWICE: $T = Self::K.wrapping_mul(2);
            }
            """,
            max=self.r.between(0, 99),
            T=ty.name,
            k=self.lit(ty, self.pick_val(ty)),
            **n,
        )
        v = self.x(U32)
        self.e("t(%d, (%s::cap(%s) as u64) << 32 | %s::cap(%s) as u64);" % (self.tag(), n["Loose"], v, n["Tight"], v))
        self.e("t(%d, <%s as %s>::NAME.1 as u64 + %s::NAME.0 as u64 + %s::MAX as u64);" % (self.tag(), n["Tight"], n["Limit"], n["Loose"], n["Tight"]))
        self.e("%s %s" % (self.tx(ty, "%s::K" % n["S"]), self.tx(ty, "%s::TWICE" % n["S"])))
        self.e("t(%d, %s::TABLE[%s] as u64);" % (self.tag(), n["S"], self.index(3).c))

    def as_source(self):
        n = dict((x, self.u(x)) for x in ["Source", "Count", "Bits", "drain", "total"])
        self.top(
            """
            trait $Source {
                type Item;
                fn pull(&mut self) -> Option<Self::Item>;
            }
            struct $Count(u32, u32);
            struct $Bits(u8);
            impl $Source for $Count {
                type Item = u32;
                fn pull(&mut self) -> Option<u32> {
                    if self.0 >= self.1 {
                        None
                    } else {
                        self.0 += 1;
                        Some(self.0.wrapping_mul(2654435761))
                    }
                }
            }
            impl $Source for $Bits {
                type Item = bool;
                fn pull(&mut self) -> Option<bool> {
                    if self.0 == 0 {
                        None
                    } else {
                        let low = self.0 & 1 == 1;
                        self.0 >>= 1;
                        Some(low)
                    }
                }
            }
            fn $drain<S: $Source>(s: &mut S, most: u8) -> u8 {
                let mut n = 0u8;
                while n < most {
                    if s.pull().is_none() {
                        break;
                    }
                    n += 1;
                }
                n
            }
            fn $total<S: $Source<Item = u32>>(mut s: S) -> u64 {
                let mut sum = 0u64;
                while let Some(x) = s.pull() {
                    sum = sum.wrapping_mul(31).wrapping_add(x as u64);
                }
                sum
            }
            """,
            **n,
        )
        low = self.r.between(0, 5)
        self.e("t(%d, %s(%s(%d, %d)));" % (self.tag(), n["total"], n["Count"], low, low + self.r.between(0, 6)))
        bits = self.name()
        self.e("let mut %s = %s(%s);" % (bits, n["Bits"], self.x(U8)))
        self.e("t(%d, %s(&mut %s, %d) as u64);" % (self.tag(), n["drain"], bits, self.r.between(0, 9)))
        self.e("t(%d, %s.pull().map_or(2, |b| b as u64) + %s.0 as u64 * 4);" % (self.tag(), bits, bits))

    # Impls for references and for every type.

    @forked
    def th_ref_impls(self):
        self.several([self.ri_depth, self.ri_take, self.ri_structural], 1, 2)

    def ri_depth(self):
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["Depth", "Describe", "of"])
        self.top(
            """
            trait $Depth {
                fn depth(&self) -> u32;
            }
            impl $Depth for $T {
                fn depth(&self) -> u32 {
                    1
                }
            }
            impl $Depth for &$T {
                fn depth(&self) -> u32 {
                    2
                }
            }
            impl $Depth for &&$T {
                fn depth(&self) -> u32 {
                    3
                }
            }
            impl $Depth for &mut $T {
                fn depth(&self) -> u32 {
                    10
                }
            }
            trait $Describe {
                fn describe(&self) -> u64;
            }
            impl<X: $Depth> $Describe for X {
                fn describe(&self) -> u64 {
                    self.depth() as u64 * 100
                }
            }
            fn $of<X: $Depth>(x: X) -> u32 {
                x.depth()
            }
            """,
            T=ty.name,
            **n,
        )
        x, y = self.name(), self.name()
        self.e("let %s: %s = %s;" % (x, ty.name, self.x(ty)))
        self.e("let mut %s: %s = %s;" % (y, ty.name, x))
        calls = [
            "%s.depth()" % x,
            "(&%s).depth()" % x,
            "(&&%s).depth()" % x,
            "(&&&%s).depth()" % x,
            "(&mut %s).depth()" % y,
            "%s::depth(&%s)" % (n["Depth"], x),
            "%s::depth(&&%s)" % (n["Depth"], x),
            "<&%s as %s>::depth(&&%s)" % (ty.name, n["Depth"], x),
            "%s(%s)" % (n["of"], x),
            "%s(&%s)" % (n["of"], x),
            "%s(&&%s)" % (n["of"], x),
            "%s(&mut %s)" % (n["of"], y),
            "%s.describe()" % x,
            "(&%s).describe()" % x,
            "(&&%s).describe()" % x,
            "%s::describe(&&%s)" % (n["Describe"], x),
        ]
        for call in self.r.sample(calls, self.r.between(4, 9)):
            self.e("t(%d, %s as u64);" % (self.tag(), call))

    def ri_take(self):
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["Take", "S", "go"])
        self.top(
            """
            trait $Take {
                fn take(self) -> u32;
            }
            struct $S($T);
            $copy
            impl $Take for $S {
                fn take(self) -> u32 {
                    1
                }
            }
            impl $Take for &$S {
                fn take(self) -> u32 {
                    2
                }
            }
            impl $Take for &mut $S {
                fn take(self) -> u32 {
                    self.0 = self.0.wrapping_add(1);
                    3
                }
            }
            fn $go<X: $Take>(x: X) -> u32 {
                x.take() * 10
            }
            """,
            T=ty.name,
            copy=self.copy_impl(n["S"]),
            **n,
        )
        s = self.name()
        self.e("let mut %s = %s(%s);" % (s, n["S"], self.x(ty)))
        calls = ["%s.take()" % s, "(&%s).take()" % s, "(&mut %s).take()" % s, "{ let r = &%s; r.take() }" % s, "{ let m = &mut %s; m.take() }" % s, "%s(%s)" % (n["go"], s), "%s(&%s)" % (n["go"], s), "%s(&mut %s)" % (n["go"], s), "(&&%s).take()" % s]
        for call in self.r.sample(calls, self.r.between(3, 7)):
            self.e("t(%d, %s as u64);" % (self.tag(), call))
        self.trx(ty, "%s.0" % s)

    def ri_structural(self):
        """Impls that are built from the impls of a type's parts."""
        n = dict((x, self.u(x)) for x in ["Sum"])
        self.top(
            """
            trait $Sum {
                fn total(&self) -> u64;
            }
            impl $Sum for u8 {
                fn total(&self) -> u64 {
                    *self as u64
                }
            }
            impl $Sum for i32 {
                fn total(&self) -> u64 {
                    *self as u64 ^ 0x5555
                }
            }
            impl<X: $Sum> $Sum for [X; 3] {
                fn total(&self) -> u64 {
                    self[0].total().wrapping_mul(3) ^ self[1].total().wrapping_mul(5) ^ self[2].total()
                }
            }
            impl<X: $Sum, Y: $Sum> $Sum for (X, Y) {
                fn total(&self) -> u64 {
                    self.0.total().rotate_left(17) ^ self.1.total()
                }
            }
            impl<X: $Sum> $Sum for Option<X> {
                fn total(&self) -> u64 {
                    match self {
                        Some(x) => x.total().wrapping_add(1),
                        None => 0,
                    }
                }
            }
            impl<X: $Sum> $Sum for &X {
                fn total(&self) -> u64 {
                    (**self).total() ^ 0xf000
                }
            }
            """,
            **n,
        )
        a, b = self.x(U8), self.x(I32)
        calls = [
            "[%s, %s, 3u8].total()" % (a, self.x(U8, 1)),
            "(%s, %s).total()" % (a, b),
            "(Some(%s), [%s; 3]).total()" % (b, a),
            "(&%s).total()" % P(self.value(U8, 1)),
            "(&&(%s, None::<u8>)).total()" % b,
            "%s::total(&&%s)" % (n["Sum"], P(self.value(I32, 1))),
            "Some((%s, &%s)).total()" % (a, P(self.value(I32, 1))),
        ]
        for call in self.r.sample(calls, self.r.between(3, 6)):
            self.e("t(%d, %s);" % (self.tag(), call))

    # Method lookup.

    @forked
    def th_lookup(self):
        self.several([self.lk_inherent, self.lk_deref, self.lk_levels, self.lk_near_far, self.lk_std_names], 1, 3)

    def lk_inherent(self):
        """A method with one name in the type's own impl and in a trait's."""
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["W", "G"])
        self.top(
            """
            struct $W($T);
            $copy
            impl $W {
                fn get(&self) -> u32 {
                    1
                }
                fn both(&self) -> u32 {
                    10
                }
                fn owned(self) -> u32 {
                    100
                }
            }
            trait $G {
                fn get(self) -> u32;
                fn both(&self) -> u32;
                fn owned(&self) -> u32 {
                    200
                }
                fn only(&self) -> u32 {
                    1000
                }
            }
            impl $G for $W {
                fn get(self) -> u32 {
                    2
                }
                fn both(&self) -> u32 {
                    20
                }
            }
            """,
            T=ty.name,
            copy=self.copy_impl(n["W"]),
            **n,
        )
        w = self.name()
        self.e("let %s = %s(%s);" % (w, n["W"], self.x(ty)))
        calls = [
            "%s.get()" % w,
            "(&%s).get()" % w,
            "(&&%s).get()" % w,
            "%s.both()" % w,
            "%s.owned()" % w,
            "(&%s).owned()" % w,
            "%s.only()" % w,
            "%s::both(&%s)" % (n["G"], w),
            "<%s as %s>::get(%s)" % (n["W"], n["G"], w),
            "%s::get(&%s)" % (n["W"], w),
            "%s::owned(&%s)" % (n["G"], w),
        ]
        for call in self.r.sample(calls, self.r.between(4, 8)):
            self.e("t(%d, %s as u64);" % (self.tag(), call))

    def lk_deref(self):
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["Inner", "Outer"])
        self.top(
            """
            struct $Inner {
                v: $T,
            }
            impl $Inner {
                fn val(&self) -> $T {
                    self.v
                }
                fn set(&mut self, v: $T) {
                    self.v = v;
                }
                fn name(&self) -> u32 {
                    1
                }
            }
            struct $Outer {
                inner: $Inner,
                reads: u32,
                writes: u32,
            }
            impl std::ops::Deref for $Outer {
                type Target = $Inner;
                fn deref(&self) -> &$Inner {
                    &self.inner
                }
            }
            impl std::ops::DerefMut for $Outer {
                fn deref_mut(&mut self) -> &mut $Inner {
                    self.writes += 1;
                    &mut self.inner
                }
            }
            impl $Outer {
                fn name(&self) -> u32 {
                    self.reads + 2
                }
            }
            """,
            T=ty.name,
            **n,
        )
        o = self.name()
        self.e("let mut %s = %s { inner: %s { v: %s }, reads: 0, writes: 0 };" % (o, n["Outer"], n["Inner"], self.x(ty)))
        for _ in range(self.r.between(3, 6)):
            k = self.r.below(8)
            if k == 0:
                self.trx(ty, "%s.val()" % o)
            elif k == 1:
                self.e("%s.set(%s);" % (o, self.x(ty)))
            elif k == 2:
                self.e("%s.v = %s;" % (o, self.x(ty)))
            elif k == 3:
                self.e("t(%d, (%s.name() * 10 + %s.inner.name() + (*%s).name() * 100) as u64);" % (self.tag(), o, o, o))
            elif k == 4:
                self.trx(ty, "{ let r = &%s; r.val().wrapping_add(r.v) }" % o)
            elif k == 5:
                self.e("{ let m = &mut %s; m.set(%s); m.v = m.v.wrapping_mul(%s); }" % (o, self.x(ty, 1), self.lit(ty, 3)))
            elif k == 6:
                self.e("%s.v ^= %s;" % (o, self.x(ty, 1)))
            else:
                self.trx(ty, "(&&%s).val()" % o)
        self.e("t(%d, %s.writes as u64);" % (self.tag(), o))
        self.trx(ty, "%s.inner.v" % o)

    def lk_levels(self):
        """Methods that take `self`, `&self` and `&mut self`, called through references."""
        ty = self.ity()
        name = self.u("C")
        self.top(
            """
            struct $C($T);
            $copy
            impl $C {
                fn by_val(self) -> $T {
                    self.0
                }
                fn by_ref(&self) -> $T {
                    self.0.wrapping_add(1)
                }
                fn by_mut(&mut self) -> $T {
                    self.0 = self.0.wrapping_mul(3);
                    self.0
                }
            }
            """,
            C=name,
            T=ty.name,
            copy=self.copy_impl(name),
        )
        c = self.name()
        self.e("let mut %s = %s(%s);" % (c, name, self.x(ty)))
        calls = [
            "{ let r = &%s; r.by_val() ^ r.by_ref() }" % c,
            "{ let m = &mut %s; m.by_mut().wrapping_add(m.by_ref()).wrapping_add(m.by_val()) }" % c,
            "{ let rr = &&%s; rr.by_ref().wrapping_sub(rr.by_val()) }" % c,
            "%s.by_mut()" % c,
            "{ let mut m = &mut %s; let mm = &mut m; mm.by_mut() }" % c,
            "%s::by_ref(&%s)" % (name, c),
            "%s.clone().by_mut()" % c,
        ]
        for call in self.r.sample(calls, self.r.between(3, 6)):
            self.trx(ty, call)
        self.trx(ty, "%s.0" % c)

    def lk_near_far(self):
        """Two traits with one method name, of which one is for the type and one for references."""
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["Near", "Far"])
        self.top(
            """
            trait $Near {
                fn which(&self) -> u32 {
                    1
                }
            }
            trait $Far {
                fn which(&self) -> u32 {
                    2
                }
            }
            impl $Near for $T {}
            impl<X> $Far for &X {}
            """,
            T=ty.name,
            **n,
        )
        x = self.name()
        self.e("let %s: %s = %s;" % (x, ty.name, self.x(ty)))
        self.e("t(%d, (%s.which() + (&%s).which() * 10 + (&&%s).which() * 100 + (&&&%s).which() * 1000) as u64);" % (self.tag(), x, x, x, x))

    def lk_std_names(self):
        """A trait whose method has the name of one of the library's."""
        n = dict((x, self.u(x)) for x in ["Ext", "Len"])
        self.top(
            """
            trait $Ext {
                fn count_ones(&self) -> u32 {
                    999
                }
                fn swap_bytes(&self) -> u32 {
                    888
                }
                fn is_some(&self) -> bool {
                    false
                }
            }
            impl $Ext for u32 {}
            impl<X> $Ext for Option<X> {}
            trait $Len {
                fn len(&self) -> usize;
            }
            impl<X> $Len for [X; 3] {
                fn len(&self) -> usize {
                    99
                }
            }
            """,
            **n,
        )
        x, arr = self.name(), self.name()
        self.e("let %s: u32 = %s;" % (x, self.x(U32)))
        self.e("let %s: [u8; 3] = [%s; 3];" % (arr, self.x(U8, 1)))
        calls = [
            "%s.count_ones()" % x,
            "%s::count_ones(&%s)" % (n["Ext"], x),
            "(&%s).count_ones()" % x,
            "%s.swap_bytes()" % x,
            "Some(%s).is_some() as u32" % x,
            "%s::is_some(&Some(%s)) as u32" % (n["Ext"], x),
            "%s.len() as u32" % arr,
            "%s[..].len() as u32" % arr,
            "(&%s).len() as u32" % arr,
            "%s::len(&%s) as u32" % (n["Len"], arr),
        ]
        for call in self.r.sample(calls, self.r.between(4, 8)):
            self.e("t(%d, %s as u64);" % (self.tag(), call))

    # Operator traits.

    @forked
    def th_operators(self):
        ty = self.ity()
        v = self.u("V")
        self.top(
            """
            struct $V {
                x: $T,
                y: $T,
            }
            $copy
            impl std::ops::Add for $V {
                type Output = $V;
                fn add(self, o: $V) -> $V {
                    $V { x: self.x.wrapping_add(o.x), y: self.y.wrapping_add(o.y) }
                }
            }
            impl std::ops::Sub for $V {
                type Output = $V;
                fn sub(self, o: $V) -> $V {
                    $V { x: self.x.wrapping_sub(o.x), y: self.y.wrapping_sub(o.y) }
                }
            }
            impl std::ops::Mul<$T> for $V {
                type Output = $V;
                fn mul(self, k: $T) -> $V {
                    $V { x: self.x.wrapping_mul(k), y: self.y.wrapping_mul(k) }
                }
            }
            impl std::ops::Mul<$V> for $T {
                type Output = $V;
                fn mul(self, v: $V) -> $V {
                    $V { x: v.y.wrapping_mul(self), y: v.x.wrapping_mul(self) }
                }
            }
            impl std::ops::Neg for $V {
                type Output = $V;
                fn neg(self) -> $V {
                    $V { x: self.x.wrapping_neg(), y: self.y.wrapping_neg() }
                }
            }
            impl std::ops::Not for $V {
                type Output = $T;
                fn not(self) -> $T {
                    !(self.x ^ self.y)
                }
            }
            impl std::ops::AddAssign for $V {
                fn add_assign(&mut self, o: $V) {
                    self.x = self.x.wrapping_add(o.y);
                    self.y = self.y.wrapping_add(o.x);
                }
            }
            impl std::ops::BitXorAssign<$T> for $V {
                fn bitxor_assign(&mut self, k: $T) {
                    self.x ^= k;
                }
            }
            impl std::ops::Shl<u32> for $V {
                type Output = $V;
                fn shl(self, by: u32) -> $V {
                    $V { x: self.x.wrapping_shl(by), y: self.y.rotate_left(by) }
                }
            }
            impl std::ops::Index<usize> for $V {
                type Output = $T;
                fn index(&self, i: usize) -> &$T {
                    if i % 2 == 0 { &self.x } else { &self.y }
                }
            }
            impl std::ops::IndexMut<usize> for $V {
                fn index_mut(&mut self, i: usize) -> &mut $T {
                    if i % 2 == 0 { &mut self.x } else { &mut self.y }
                }
            }
            impl<'a> std::ops::Add<&'a $V> for &'a $V {
                type Output = $T;
                fn add(self, o: &$V) -> $T {
                    self.x.wrapping_add(o.y)
                }
            }
            impl PartialEq for $V {
                fn eq(&self, o: &$V) -> bool {
                    self.x == o.x
                }
            }
            impl PartialOrd for $V {
                fn partial_cmp(&self, o: &$V) -> Option<std::cmp::Ordering> {
                    self.x.partial_cmp(&o.x)
                }
            }
            impl PartialEq<$T> for $V {
                fn eq(&self, o: &$T) -> bool {
                    self.y == *o
                }
            }
            """,
            V=v,
            T=ty.name,
            copy=self.copy_impl(v),
        )
        a, b, m = self.name(), self.name(), self.name()
        make = lambda: "%s { x: %s, y: %s }" % (v, self.x(ty), self.x(ty))
        self.e("let %s = %s;" % (a, make()))
        self.e("let %s = %s;" % (b, make()))
        self.e("let mut %s = %s;" % (m, a))
        k = lambda: P(self.value(ty, 1))
        for _ in range(self.r.between(4, 8)):
            pick = self.r.below(12)
            if pick == 0:
                self.e("%s = %s + %s * %s - %s;" % (m, a, b, k(), m))
            elif pick == 1:
                self.e("%s = -(%s - %s) + %s * %s;" % (m, m, b, k(), a))
            elif pick == 2:
                self.trx(ty, "(!%s)" % self.r.pick([a, b, m]))
            elif pick == 3:
                self.e("%s += %s;" % (m, self.r.pick([a, b, "%s + %s" % (a, b)])))
            elif pick == 4:
                self.e("%s ^= %s;" % (m, k()))
            elif pick == 5:
                self.e("%s[%s] = %s;" % (m, self.index(4).c, self.x(ty)))
            elif pick == 6:
                self.e("%s[%s] ^= %s[%s];" % (m, self.index(4).c, a, self.index(4).c))
            elif pick == 7:
                self.e("t(%d, (%s == %s) as u64 | ((%s < %s) as u64) << 1 | ((%s >= %s) as u64) << 2 | ((%s != %s) as u64) << 3);" % (self.tag(), m, a, m, b, a, b, m, k()))
            elif pick == 8:
                self.trx(ty, "(&%s + &%s)" % (m, b))
            elif pick == 9:
                self.e("%s = %s << %s;" % (m, m, self.x(U32, 1)))
            elif pick == 10:
                self.trx(ty, "%s[%s]" % (m, self.index(6).c))
            else:
                self.e("%s = %s * %s * %s;" % (m, k(), m, k()))
        self.e("%s %s" % (self.tx(ty, "%s.x" % m), self.tx(ty, "%s.y" % m)))

    # `dyn`.

    @forked
    def th_dyn(self):
        ty = self.narrow()
        n = dict((x, self.u(x)) for x in ["Animal", "Pet", "Dog", "Bird", "Fish", "sum", "make", "feed_all"])
        self.top(
            """
            trait $Animal {
                fn legs(&self) -> u32;
                fn noise(&self, times: u8) -> u64;
                fn feed(&mut self, _by: u8) {}
                fn describe(&self) -> u64 {
                    (self.legs() as u64) << 8 | self.noise(2) & 0xff
                }
            }
            trait $Pet: $Animal {
                fn owner(&self) -> u8;
            }
            struct $Dog($T);
            struct $Bird {
                wings: u8,
            }
            struct $Fish;
            impl $Animal for $Dog {
                fn legs(&self) -> u32 {
                    4
                }
                fn noise(&self, times: u8) -> u64 {
                    (self.0 as u64).wrapping_mul(times as u64)
                }
                fn feed(&mut self, by: u8) {
                    self.0 = self.0.wrapping_add(by as $T);
                }
            }
            impl $Animal for $Bird {
                fn legs(&self) -> u32 {
                    2
                }
                fn noise(&self, times: u8) -> u64 {
                    (self.wings as u64) << (times % 8)
                }
                fn describe(&self) -> u64 {
                    self.wings as u64 ^ 0xb1d
                }
            }
            impl $Animal for $Fish {
                fn legs(&self) -> u32 {
                    0
                }
                fn noise(&self, _times: u8) -> u64 {
                    0
                }
            }
            impl $Pet for $Dog {
                fn owner(&self) -> u8 {
                    self.0 as u8
                }
            }
            fn $sum(xs: &[&dyn $Animal]) -> u64 {
                let mut s = 0u64;
                for x in xs {
                    s = s.wrapping_mul(31).wrapping_add(x.describe());
                }
                s
            }
            fn $make(k: u8) -> Box<dyn $Animal> {
                match k % 3 {
                    0 => Box::new($Dog(k as $T)),
                    1 => Box::new($Bird { wings: k }),
                    _ => Box::new($Fish),
                }
            }
            fn $feed_all(xs: &mut [&mut dyn $Animal], by: u8) {
                for x in xs.iter_mut() {
                    x.feed(by);
                }
            }
            """,
            T=ty.name,
            **n,
        )
        dog, bird = self.name(), self.name()
        self.e("let mut %s = %s(%s);" % (dog, n["Dog"], self.x(ty)))
        self.e("let mut %s = %s { wings: %s };" % (bird, n["Bird"], self.x(U8)))
        for _ in range(self.r.between(3, 6)):
            k = self.r.below(7)
            if k == 0:
                self.e("t(%d, %s(&[&%s, &%s, &%s]));" % (self.tag(), n["sum"], dog, bird, n["Fish"]))
            elif k == 1:
                self.e("for a in [&%s as &dyn %s, &%s, &%s] { t(%d, a.legs() as u64 ^ a.noise(%s)); }" % (bird, n["Animal"], n["Fish"], dog, self.tag(), self.x(U8, 1)))
                self.cost += 3 * self.mult
            elif k == 2 and self.on("boxes"):
                self.e("{ let b: Box<dyn %s> = %s(%s); t(%d, b.noise(3) ^ b.describe()); }" % (n["Animal"], n["make"], self.x(U8), self.tag()))
            elif k == 3:
                self.e("%s(&mut [&mut %s, &mut %s], %s);" % (n["feed_all"], dog, bird, self.x(U8, 1)))
            elif k == 4:
                self.e("{ let m: &mut dyn %s = &mut %s; m.feed(%s); t(%d, m.noise(1)); }" % (n["Animal"], dog, self.x(U8, 1), self.tag()))
            elif k == 5:
                self.e("{ let pet: &dyn %s = &%s; t(%d, pet.owner() as u64 ^ (pet.legs() as u64) << 12 ^ pet.describe()); }" % (n["Pet"], dog, self.tag()))
            else:
                self.e("{ let pet: &dyn %s = &%s; let plain: &dyn %s = pet; t(%d, plain.describe()); }" % (n["Pet"], dog, n["Animal"], self.tag()))
        self.e("t(%d, %s.0 as u64);" % (self.tag(), dog))

    # Derives.

    @forked
    def th_derives(self):
        a, b = self.narrow(), self.narrow()
        n = dict((x, self.u(x)) for x in ["P", "K", "N", "G"])
        split = self.r.chance(40)
        debug = ", Debug" if self.on("debug_fmt") else ""
        self.top(
            """
            $first
            struct $P {
                a: $A,
                b: $B,
                c: ($A, bool),
            }
            #[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Default$debug)]
            enum $K {
                #[default]
                Low,
                Mid($A),
                High { v: $B, w: u8 },
            }
            #[derive(Clone, PartialEq, Eq, PartialOrd, Ord, Default$debug)]
            struct $N {
                k: $K,
                p: $P,
                tag: u8,
            }
            #[derive(Clone, Copy, PartialEq, PartialOrd, Default$debug)]
            struct $G<X> {
                v: X,
                n: u8,
            }
            """,
            first="#[derive(Clone, Copy, PartialEq, Eq)]\n#[derive(PartialOrd, Ord, Default%s)]" % debug if split else "#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Default%s)]" % debug,
            A=a.name,
            B=b.name,
            debug=debug,
            **n,
        )
        mk_p = lambda: "%s { a: %s, b: %s, c: (%s, %s) }" % (n["P"], self.x(a, 1), self.x(b, 1), self.x(a, 1), self.x(BOOL, 1))
        mk_k = lambda: self.r.pick(["%s::Low" % n["K"], "%s::Mid(%s)" % (n["K"], self.x(a, 1)), "%s::High { v: %s, w: %s }" % (n["K"], self.x(b, 1), self.x(U8, 1))])
        count = self.r.between(2, 4)
        ps, ks = self.name("ps"), self.name("ks")
        self.e("let %s = [%s];" % (ps, ", ".join(mk_p() for _ in range(count))))
        self.e("let %s = [%s];" % (ks, ", ".join(mk_k() for _ in range(count))))
        trace_p = lambda code: "%s %s %s t(%d, %s.c.1 as u64);" % (self.tx(a, code + ".a"), self.tx(b, code + ".b"), self.tx(a, code + ".c.0"), self.tag(), code)
        code_k = lambda code: "match %s { %s::Low => 0, %s::Mid(v) => (v as u64).wrapping_add(1000), %s::High { v, w } => (v as u64 ^ w as u64).wrapping_add(2000) }" % (code, n["K"], n["K"], n["K"])
        for _ in range(self.r.between(3, 6)):
            k = self.r.below(10)
            which = self.r.pick([ps, ks])
            if k == 0:
                with self.loop("for", count * count):
                    self.e("for x in %s { for y in %s { t(%d, (x < y) as u64 | ((x == y) as u64) << 1 | ((x >= y) as u64) << 2 | ((x.cmp(&y) as i8 as u8 as u64) << 8)); } }" % (which, which, self.tag()))
            elif k == 1:
                self.e("if let Some(x) = %s.iter().max() { %s }" % (ps, trace_p("x")))
                self.e("if let Some(x) = %s.iter().min() { t(%d, %s); }" % (ks, self.tag(), code_k("*x")))
            elif k == 2:
                self.e("{ let mut s = %s; s.sort(); for x in s { %s } }" % (ps, trace_p("x")))
                self.cost += count * 4 * self.mult
            elif k == 3:
                self.e("{ let mut s = %s; s.sort(); for x in s { t(%d, %s); } }" % (ks, self.tag(), code_k("x")))
                self.cost += count * self.mult
            elif k == 4:
                self.e("{ let d = %s::default(); %s t(%d, (d == %s[0]) as u64); }" % (n["P"], trace_p("d"), self.tag(), ps))
                self.e("t(%d, %s);" % (self.tag(), code_k("%s::default()" % n["K"])))
            elif k == 5:
                self.e("{ let n1 = %s { k: %s[0], p: %s[%d], tag: %s }; let n2 = n1.clone(); let n3 = %s { tag: %s, ..n1.clone() }; t(%d, (n1 == n2) as u64 | ((n1 < n3) as u64) << 1 | ((n3.clone().max(n2) == n1) as u64) << 2 | ((%s::default() <= n1) as u64) << 3); }" % (n["N"], ks, ps, count - 1, self.x(U8, 1), n["N"], self.x(U8, 1), self.tag(), n["N"]))
            elif k == 6:
                self.e("t(%d, %s[0].partial_cmp(&%s[%d]).map_or(9, |o| o as i8 as u8 as u64) | (%s[0].cmp(&%s[%d]).reverse().then(%s[0].cmp(&%s[0])) as i8 as u8 as u64) << 8);" % (self.tag(), ps, ps, count - 1, ks, ks, count - 1, ps, ps))
            elif k == 7:
                self.e("t(%d, ((%s[0], %s[0]) < (%s[%d], %s[0])) as u64 | ((Some(%s[0]) > None) as u64) << 1 | (([%s[0]; 2] <= [%s[%d]; 2]) as u64) << 2);" % (self.tag(), ps, ks, ps, count - 1, ks, ks, ps, ps, count - 1))
            elif k == 8:
                self.e("{ let g = %s { v: %s, n: %s }; let h = %s { n: %s, ..g }; t(%d, (g == h) as u64 | ((g < h) as u64) << 1 | ((%s::<u8>::default() == %s { v: 0u8, n: 0 }) as u64) << 2 | (g.partial_cmp(&h).map_or(9, |o| o as i8 as u8 as u64)) << 4); }" % (n["G"], self.x(a, 1), self.x(U8, 1), n["G"], self.x(U8, 1), self.tag(), n["G"], n["G"]))
            elif self.on("debug_fmt"):
                self.p.text_trace = True
                self.e("ts(%d, &format!(\"{:?} {:?}\", %s[0], %s[0]));" % (self.tag(), ps, ks))
            else:
                self.e("t(%d, (%s[0].max(%s[%d]) == %s[0]) as u64 | ((%s[0].min(%s[%d]) == %s[0]) as u64) << 1);" % (self.tag(), ps, ps, count - 1, ps, ks, ks, count - 1, ks))
