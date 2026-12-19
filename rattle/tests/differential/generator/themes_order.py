# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Themes about when things happen and where names lead: destructors, temporaries, the order of evaluation,
constants, macros, modules, recursion and floats."""

from .core import BOOL, I8, I16, I32, I64, U8, U16, U32, U64, USIZE, H, P, PlainT
from .rng import forked


class OrderThemes:
    def drop_type(self):
        """A type whose destructor prints, with a function that makes one and one that takes one."""
        if getattr(self, "dname", None):
            return
        self.dname, self.mk, self.eat = self.u("D"), self.u("mk"), self.u("eat")
        self.top(
            """
            struct $D(u32);
            impl Drop for $D {
                fn drop(&mut self) {
                    t($gone, self.0 as u64);
                }
            }
            impl $D {
                fn val(&self) -> u32 {
                    self.0
                }
            }
            impl $D {
                fn odd(&self) -> Option<u32> {
                    if self.0 % 2 == 1 { Some(self.0) } else { None }
                }
            }
            impl $D {
                fn next(&self) -> $D {
                    $D(self.0.wrapping_add(100))
                }
            }
            impl $D {
                fn pair(&self) -> [u32; 2] {
                    [self.0, self.0 ^ 1]
                }
            }
            fn $mk(n: u32) -> $D {
                t($made, n as u64);
                $D(n)
            }
            fn $eat(d: $D) -> u32 {
                t($eaten, d.0 as u64);
                d.0
            }
            """,
            D=self.dname,
            mk=self.mk,
            eat=self.eat,
            gone=self.tag(),
            made=self.tag(),
            eaten=self.tag(),
        )
        self.dn = self.r.between(1, 5) * 10

    def d(self):
        """A fresh value of the type whose destructor prints. Its making and its end are both traced."""
        self.dn += 1
        self.cost += 2 * self.mult
        return "%s(%d)" % (self.dname, self.dn)

    def m(self):
        self.dn += 1
        self.cost += 3 * self.mult
        return "%s(%d)" % (self.mk, self.dn)

    def mark(self):
        self.cost += self.mult
        self.e("t(%d, %d);" % (self.tag(), self.r.below(10)))

    # Destructors.

    @forked
    def th_drops(self):
        self.drop_type()
        self.several([self.dr_random, self.dr_random, self.dr_parts, self.dr_patterns, self.dr_flow, self.dr_holders, self.dr_vec, self.dr_closures, self.dr_own_drop], 2, 4)

    def dr_random(self):
        with self.blk("{", flush=False):
            self.dr_block(2, [])
            self.mark()
        self.mark()

    def dr_block(self, depth, outer):
        """Statements that make, move, replace and end values. The generator follows which names still hold one."""
        mine = []
        for _ in range(self.r.between(2, 6)):
            k = self.r.below(14)
            held = [v for v in outer + mine if v["held"] and not v["shadowed"]]
            assignable = [v for v in outer + mine if v["mut"] and not v["shadowed"]]
            if k < 3:
                var = {"name": self.name("_d"), "mut": self.r.chance(50), "held": True, "shadowed": False}
                self.e("let %s%s = %s;" % ("mut " if var["mut"] else "", var["name"], self.d()))
                mine.append(var)
            elif k == 3:
                self.e("%s = %s;" % (self.r.pick(["let _", "_"]), self.d()))
            elif k == 4 and held:
                var = self.r.pick(held)
                self.e("drop(%s);" % var["name"])
                var["held"] = False
            elif k == 5 and held:
                var = self.r.pick(held)
                self.e("t(%d, %s(%s) as u64);" % (self.tag(), self.eat, var["name"]))
                self.cost += 2 * self.mult
                var["held"] = False
            elif k == 6 and depth > 0:
                with self.blk("{", flush=False):
                    self.dr_block(depth - 1, outer + mine)
            elif k == 7 and assignable:
                # An assignment ends the old value, if the name still holds one.
                var = self.r.pick(assignable)
                self.e("%s = %s;" % (var["name"], self.d()))
                var["held"] = True
            elif k == 8 and mine:
                old = self.r.pick(mine)
                if not old["shadowed"]:
                    # The shadowed value lives to the end of its block.
                    old["shadowed"] = True
                    var = {"name": old["name"], "mut": False, "held": True, "shadowed": False}
                    self.e("let %s = %s;" % (var["name"], self.d()))
                    mine.append(var)
            elif k == 9 and held:
                var = self.r.pick(held)
                self.e("if %s { drop(%s); }" % (H(self.boolean(1)), var["name"]))
                var["held"] = False
            elif k == 10 and [v for v in held if v["mut"]]:
                var = self.r.pick([v for v in held if v["mut"]])
                new = {"name": self.name("_d"), "mut": False, "held": True, "shadowed": False}
                self.e("let %s = std::mem::replace(&mut %s, %s);" % (new["name"], var["name"], self.d()))
                mine.append(new)
            elif k == 11 and len([v for v in held if v["mut"]]) >= 2:
                a, b = self.r.sample([v for v in held if v["mut"]], 2)
                self.e("std::mem::swap(&mut %s, &mut %s);" % (a["name"], b["name"]))
            elif k == 12:
                self.e("%s;" % self.d())
            else:
                self.mark()

    def dr_parts(self):
        """Fields end in the order of their declaration, whatever the order they were written in."""
        n = dict((x, self.u(x)) for x in ["Pair", "Deep"])
        self.top(
            """
            struct $Pair {
                second: $D,
                first: $D,
            }
            struct $Deep {
                tuple: ($D, $D),
                pair: $Pair,
                boxed: Box<$D>,
                array: [$D; 2],
                maybe: Option<$D>,
            }
            """,
            D=self.dname,
            **n,
        )
        k = self.r.below(5)
        with self.blk("{", flush=False):
            if k == 0:
                self.e("let _p = %s { first: %s, second: %s };" % (n["Pair"], self.d(), self.d()))
                self.e("let _q = (%s, %s, %s);" % (self.d(), self.d(), self.d()))
            elif k == 1:
                self.e("let _deep = %s { boxed: Box::new(%s), maybe: %s, array: [%s, %s], pair: %s { second: %s, first: %s }, tuple: (%s, %s) };" % (n["Deep"], self.d(), self.r.pick(["Some(%s)" % self.d(), "None"]), self.d(), self.d(), n["Pair"], self.d(), self.d(), self.d(), self.d()))
            elif k == 2:
                # What is left of a value that was moved from ends when the whole would have.
                self.e("let p = %s { first: %s, second: %s };" % (n["Pair"], self.d(), self.d()))
                self.e("let _last = %s;" % self.d())
                self.e("let _moved = p.%s;" % self.r.pick(["first", "second"]))
            elif k == 3:
                self.e("let pair = (%s, %s);" % (self.d(), self.d()))
                self.e("let _other = %s;" % self.d())
                self.e("drop(pair.%d);" % self.r.below(2))
            else:
                self.e("let mut p = %s { first: %s, second: %s };" % (n["Pair"], self.d(), self.d()))
                self.e("p.%s = %s;" % (self.r.pick(["first", "second"]), self.d()))
                self.mark()
                self.e("p = %s { second: %s, first: %s };" % (n["Pair"], self.d(), self.d()))
            self.mark()
        self.mark()

    def dr_patterns(self):
        """What a pattern binds lives on, and what it doesn't bind ends with the statement or with the value."""
        k = self.r.below(8)
        with self.blk("{", flush=False):
            if k == 0:
                self.e("let (_a, _) = (%s, %s);" % (self.d(), self.d()))
            elif k == 1:
                self.e("let [_x, _, _z] = [%s, %s, %s];" % (self.d(), self.d(), self.d()))
            elif k == 2:
                self.e("let [_first, ..] = [%s, %s, %s];" % (self.d(), self.d(), self.d()))
            elif k == 3:
                self.e("let (_b, _a) = (%s, %s);" % (self.d(), self.d()))
                self.e("let (_c, (_d, _e)) = (%s, (%s, %s));" % (self.d(), self.d(), self.d()))
            elif k == 4:
                self.e("let whole = (%s, %s);" % (self.d(), self.d()))
                self.e("let (_, _kept) = whole;")
            elif k == 5:
                self.e("let whole = [%s, %s, %s];" % (self.d(), self.d(), self.d()))
                self.e("let [_, _middle, _] = whole;")
            elif k == 6:
                self.e("let found = Some((%s, %s));" % (self.d(), self.d()))
                self.e("match found { Some((first, _)) => { t(%d, first.val() as u64); } None => { t(%d, 0); } }" % (self.tag(), self.tag()))
                self.cost += 1
            else:
                self.e("let found = Some(%s);" % self.d())
                self.e("if let Some(ref inner) = found { t(%d, inner.val() as u64); }" % self.tag())
                self.e("if let Some(inner) = found { t(%d, inner.val() as u64); }" % self.tag())
                self.cost += 2
            self.mark()
        self.mark()

    def dr_flow(self):
        """Leaving a block early ends what it holds."""
        n = dict((x, self.u(x)) for x in ["early", "tried"])
        self.top(
            """
            fn $early(stop: u8) -> u32 {
                let _a = $D(1);
                if stop == 0 {
                    return 10;
                }
                let _b = $D(2);
                for i in 0..3u8 {
                    let _c = $D(3 + i as u32);
                    if i + 1 == stop {
                        return 20 + i as u32;
                    }
                }
                let _e = $D(9);
                30
            }
            fn $tried(input: Option<u32>) -> Option<u32> {
                let _a = $D(11);
                let v = input?;
                let _b = $D(12);
                Some(v.wrapping_add(1))
            }
            """,
            D=self.dname,
            **n,
        )
        k = self.r.below(5)
        if k == 0:
            self.e("t(%d, %s(%d) as u64);" % (self.tag(), n["early"], self.r.below(5)))
            self.cost += 8 * self.mult
        elif k == 1:
            self.e("t(%d, %s(%s).map_or(0, |v| v as u64));" % (self.tag(), n["tried"], self.r.pick(["None", "Some(%s)" % self.x(U32, 1)])))
            self.cost += 3 * self.mult
        elif k == 2:
            stop = self.r.between(0, 3)
            with self.loop("for", 3), self.blk("for i in 0..3u32 {", flush=False):
                self.e("let _each = %s(i);" % self.dname)
                self.e("if i == %d { continue; }" % self.r.between(0, 3))
                self.e("let _late = %s(i + 10);" % self.dname)
                self.e("if i == %d { break; }" % stop)
                self.e("t(%d, i as u64);" % self.tag())
            self.cost += 15
        elif k == 3 and self.on("labels"):
            v = self.name()
            with self.blk("let %s = 'found: {" % v, "};", flush=False):
                self.e("let _a = %s;" % self.d())
                self.e("if %s { break 'found 1u8; }" % H(self.boolean(1)))
                self.e("let _b = %s;" % self.d())
                self.e("2u8")
            self.e("t(%d, %s as u64);" % (self.tag(), v))
        else:
            v = self.name()
            self.e("let mut held = %s;" % self.d())
            with self.loop("for", 3), self.blk("let %s = loop {" % v, "};", flush=False):
                self.e("let next = %s(held.val() + 1);" % self.dname)
                self.e("if next.val() % 3 == 0 { break next.val(); }")
                self.e("held = next;")
            self.cost += 6
            self.e("t(%d, %s as u64 ^ held.val() as u64);" % (self.tag(), v))
        self.mark()

    def dr_holders(self):
        """Values inside `Option`, `Box`, `Rc` and a trait object."""
        k = self.r.below(6)
        with self.blk("{", flush=False):
            if k == 0:
                self.e("let mut slot = Some(%s);" % self.d())
                self.e("let _taken = slot.take();")
                self.e("slot = Some(%s);" % self.d())
                self.e("slot.replace(%s);" % self.d())
                self.mark()
                self.e("slot = None;")
            elif k == 1 and self.on("boxes"):
                self.e("let outer = Box::new((%s, Box::new(%s)));" % (self.d(), self.d()))
                self.e("let (_first, inner) = *outer;")
                self.e("let _plain = *inner;")
            elif k == 2 and self.on("cells"):
                self.e("let a = std::rc::Rc::new(%s);" % self.d())
                self.e("let b = a.clone();")
                self.e("drop(a);")
                self.mark()
                self.e("let _c = b.clone();")
                self.e("drop(b);")
            elif k == 3 and self.on("dyn") and self.on("boxes"):
                self.e("let any: Box<dyn Fn() -> u32> = { let held = %s; Box::new(move || held.val()) };" % self.d())
                self.e("t(%d, any() as u64);" % self.tag())
                self.e("let _late = %s;" % self.d())
            elif k == 4:
                self.e("std::mem::forget(%s);" % self.d())
                self.e("let kept = std::mem::ManuallyDrop::new(%s);" % self.d())
                self.e("t(%d, kept.val() as u64);" % self.tag())
            else:
                self.e("let mut a = %s;" % self.d())
                self.e("let mut b = Some(%s);" % self.d())
                self.e("if let Some(inner) = b.as_mut() { std::mem::swap(&mut a, inner); }")
                self.e("b = None;")
                self.mark()
                self.e("let _ = &a;")
            self.mark()
        self.mark()

    def dr_vec(self):
        if not self.on("vecs"):
            return self.dr_random()
        with self.blk("{", flush=False):
            self.e("let mut v = vec![%s, %s, %s];" % (self.d(), self.d(), self.d()))
            for _ in range(self.r.between(1, 4)):
                k = self.r.below(6)
                if k == 0:
                    self.e("v.push(%s);" % self.d())
                elif k == 1:
                    self.e("v.pop();")
                elif k == 2:
                    self.e("let _kept = v.pop();")
                elif k == 3:
                    self.e("if !v.is_empty() { v.remove(0); }")
                elif k == 4:
                    self.e("if !v.is_empty() { v[0] = %s; }" % self.d())
                else:
                    self.e("if v.len() > 1 { v.swap(0, 1); }")
                self.mark()
            if self.r.chance(40):
                self.e("for each in v { t(%d, each.val() as u64); }" % self.tag())
                self.cost += 6
            self.mark()
        self.mark()

    def dr_closures(self):
        if not self.on("closures"):
            return self.dr_random()
        k = self.r.below(4)
        with self.blk("{", flush=False):
            self.e("let held = %s;" % self.d())
            if k == 0:
                self.e("let f = move || held.val();")
                self.e("let _late = %s;" % self.d())
                self.e("t(%d, f() as u64);" % self.tag())
            elif k == 1:
                self.e("let f = move || { let inner = held; inner.val() };")
                self.e("let _late = %s;" % self.d())
                self.e("t(%d, f() as u64);" % self.tag())
            elif k == 2:
                self.e("let f = || held.val();")
                self.e("t(%d, f() as u64);" % self.tag())
                self.e("drop(held);")
            else:
                self.e("let f = move || { let _ = &held; };")
                self.e("drop(f);")
            self.mark()
        self.mark()

    def dr_own_drop(self):
        """A type's own destructor runs before those of its fields."""
        name = self.u("Outer")
        self.top(
            """
            struct $Outer {
                id: u32,
                inner: $D,
            }
            impl Drop for $Outer {
                fn drop(&mut self) {
                    t($tag, (self.id ^ self.inner.val()) as u64);
                }
            }
            """,
            Outer=name,
            D=self.dname,
            tag=self.tag(),
        )
        with self.blk("{", flush=False):
            self.e("let _a = %s { inner: %s, id: %s };" % (name, self.d(), self.x(U32, 1)))
            self.e("let _b = [%s { id: 1, inner: %s }, %s { id: 2, inner: %s }];" % (name, self.d(), name, self.d()))
            self.cost += 3
            self.mark()
        self.mark()

    # Temporaries.

    @forked
    def th_temporaries(self):
        self.drop_type()
        self.several([getattr(self, name) for name in sorted(dir(self)) if name.startswith("tm_")], 3, 6)

    def tm_statement(self):
        self.e("t(%d, (%s.val() ^ %s.val().rotate_left(8)) as u64);" % (self.tag(), self.m(), self.m()))
        self.mark()

    def tm_let(self):
        v = self.name()
        self.e("let %s = %s.val().wrapping_add(%s.val());" % (v, self.m(), self.m()))
        self.e("t(%d, %s as u64);" % (self.tag(), v))

    def tm_extended(self):
        """A temporary that a `let` takes a reference to lives as long as the variable."""
        with self.blk("{", flush=False):
            k = self.r.below(4)
            if k == 0:
                self.e("let r = &%s;" % self.m())
                self.e("let _s = %s;" % self.m())
                self.e("t(%d, r.val() as u64);" % self.tag())
            elif k == 1:
                self.e("let pair = (&%s, %s.val());" % (self.m(), self.m()))
                self.mark()
                self.e("t(%d, (pair.0.val() ^ pair.1) as u64);" % self.tag())
            elif k == 2:
                self.e("let ref r = %s;" % self.m())
                self.mark()
                self.e("t(%d, r.val() as u64);" % self.tag())
            else:
                self.e("let both = [&%s, &%s];" % (self.m(), self.m()))
                self.mark()
                self.e("t(%d, (both[0].val() ^ both[1].val()) as u64);" % self.tag())
        self.mark()

    def tm_match(self):
        """The scrutinee's temporaries live to the end of the `match`."""
        self.e("match %s.val() %% 3 { 0 => { t(%d, 0); } 1 => { t(%d, 1); } _ => { t(%d, 2); } }" % (self.m(), self.tag(), self.tag(), self.tag()))
        self.mark()

    def tm_if_let(self):
        """In this edition the scrutinee's temporaries of an `if let` end before its `else`."""
        self.e("if let Some(v) = %s.odd() { t(%d, v as u64); } else { t(%d, 0); }" % (self.m(), self.tag(), self.tag()))
        self.mark()

    def tm_tail(self):
        """In this edition the temporaries of a block's last expression end before the block's variables."""
        v = self.name()
        self.e("let %s = { let _held = %s; %s.val() };" % (v, self.m(), self.m()))
        self.e("t(%d, %s as u64);" % (self.tag(), v))

    def tm_tail_fn(self):
        name = self.u("tail")
        self.top(
            """
            fn $tail(n: u32) -> u32 {
                let held = $mk(n);
                $mk(n + 1).val().wrapping_add(held.val())
            }
            """,
            tail=name,
            mk=self.mk,
        )
        self.e("t(%d, %s(%d) as u64);" % (self.tag(), name, self.r.between(1, 90)))
        self.cost += 4 * self.mult

    def tm_condition(self):
        """A condition's temporaries end before the branch runs."""
        self.e("if %s.val() %% 2 == %d { t(%d, 1); } else { t(%d, 0); }" % (self.m(), self.r.below(2), self.tag(), self.tag()))
        if self.r.chance(50):
            i = self.name("i")
            self.e("let mut %s = 0u32;" % i)
            with self.loop("while", 3):
                self.e("while %s(%s).val() < 2 { %s += 1; t(%d, %s as u64); }" % (self.mk, i, i, self.tag(), i))
            self.cost += 12

    def tm_arguments(self):
        name = self.u("take")
        self.top(
            """
            fn $take(a: u32, b: &$D, c: $D) -> u32 {
                t($tag, a as u64);
                a ^ b.val().rotate_left(4) ^ c.val().rotate_left(9)
            }
            """,
            take=name,
            D=self.dname,
            tag=self.tag(),
        )
        self.e("t(%d, %s(%s.val(), &%s, %s) as u64);" % (self.tag(), name, self.m(), self.m(), self.m()))
        self.cost += 1
        self.mark()

    def tm_chain(self):
        self.e("t(%d, %s.next().next().val() as u64);" % (self.tag(), self.m()))
        self.cost += 2
        self.mark()

    def tm_discard(self):
        self.e("let _ = %s;" % self.m())
        self.mark()
        self.e("let _kept = %s;" % self.m())
        self.e("%s;" % self.m())
        self.e("_ = %s.val();" % self.m())
        self.mark()

    def tm_arm(self):
        """An arm's temporaries end with the arm."""
        v = self.name()
        self.e("let %s = match %s { 0 => %s.val(), 1 => %s.next().val(), _ => 7 };" % (v, H(self.bounded(U8, 0, 2, 1)), self.m(), self.m()))
        self.cost += 1
        self.e("t(%d, %s as u64);" % (self.tag(), v))

    def tm_closure(self):
        if not self.on("closures"):
            return self.tm_statement()
        f = self.name("f")
        self.e("let %s = |n: u32| %s(n).val().wrapping_add(%s(n + 1).val());" % (f, self.mk, self.mk))
        self.e("t(%d, %s(%d) as u64);" % (self.tag(), f, self.r.between(1, 90)))
        self.cost += 6
        self.mark()

    def tm_for(self):
        """The temporaries of what a `for` loops over live through the loop."""
        with self.loop("for", 2):
            self.e("for w in %s.pair() { t(%d, w as u64); }" % (self.m(), self.tag()))
        self.cost += 2
        self.mark()

    def tm_assign(self):
        arr = self.name("arr")
        self.e("let mut %s = [0u32; 2];" % arr)
        self.e("%s[%s.val() as usize %% 2] = %s.val();" % (arr, self.m(), self.m()))
        self.e("t(%d, (%s[0] ^ %s[1].rotate_left(16)) as u64);" % (self.tag(), arr, arr))

    def tm_field(self):
        """A struct that holds a reference to a temporary keeps it; its other fields' temporaries end."""
        name = self.u("Holder")
        self.top(
            """
            struct $Holder<'a> {
                r: &'a $D,
                n: u32,
            }
            """,
            Holder=name,
            D=self.dname,
        )
        with self.blk("{", flush=False):
            self.e("let h = %s { n: %s.val(), r: &%s };" % (name, self.m(), self.m()))
            self.mark()
            self.e("t(%d, (h.r.val() ^ h.n) as u64);" % self.tag())
        self.mark()

    # The order of evaluation.

    def ev(self, value=None):
        self.cost += self.mult
        return "%s(%d, %s)" % (self.evn["ev"], self.tag(), value if value is not None else self.r.below(90))

    def ei(self, value=None):
        self.cost += self.mult
        return "%s(%d, %s)" % (self.evn["ei"], self.tag(), value if value is not None else self.r.below(90))

    def eb(self):
        self.cost += self.mult
        return "%s(%d, %s)" % (self.evn["eb"], self.tag(), self.r.pick(["true", "false"]))

    @forked
    def th_eval_order(self):
        self.evn = dict((x, self.u(x)) for x in ["ev", "ei", "eb", "f3", "Obj", "S3", "W", "slot"])
        self.top(
            """
            fn $ev(tag: u32, v: u32) -> u32 {
                t(tag, v as u64);
                v
            }
            fn $ei(tag: u32, v: usize) -> usize {
                t(tag, v as u64);
                v
            }
            fn $eb(tag: u32, v: bool) -> bool {
                t(tag, v as u64);
                v
            }
            fn $f3(a: u32, b: u32, c: u32) -> u32 {
                a.wrapping_mul(3) ^ b.rotate_left(5) ^ c.rotate_left(11)
            }
            struct $Obj(u32);
            impl $Obj {
                fn mix(&self, a: u32, b: u32) -> u32 {
                    self.0.wrapping_mul(7) ^ a.rotate_left(3) ^ b.rotate_left(17)
                }
                fn with(mut self, a: u32) -> $Obj {
                    self.0 = self.0.wrapping_mul(31).wrapping_add(a);
                    self
                }
            }
            struct $S3 {
                a: u32,
                b: u32,
                c: u32,
            }
            struct $W(u32);
            impl std::ops::AddAssign<u32> for $W {
                fn add_assign(&mut self, by: u32) {
                    self.0 = self.0.wrapping_add(by);
                }
            }
            impl std::ops::Add for $W {
                type Output = $W;
                fn add(self, o: $W) -> $W {
                    t($tag, (self.0 ^ o.0) as u64);
                    $W(self.0.wrapping_mul(3).wrapping_add(o.0))
                }
            }
            fn $slot(tag: u32, xs: &mut [u32; 4], at: usize) -> &mut u32 {
                t(tag, at as u64);
                &mut xs[at % 4]
            }
            """,
            tag=self.tag(),
            **self.evn,
        )
        self.several([getattr(self, name) for name in sorted(dir(self)) if name.startswith("eo_")], 4, 8)

    def eo_binary(self):
        k = self.r.below(4)
        if k == 0:
            self.e("t(%d, (%s.wrapping_sub(%s) ^ %s.rotate_left(%s %% 8)) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))
        elif k == 1:
            self.e("t(%d, (%s + %s * %s) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev()))
        elif k == 2:
            self.e("t(%d, ((%s < %s) == (%s >= %s)) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))
        else:
            self.e("t(%d, (%s | %s & %s ^ %s << 2) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))

    def eo_call(self):
        n = self.evn
        k = self.r.below(4)
        if k == 0:
            self.e("t(%d, %s(%s, %s, %s) as u64);" % (self.tag(), n["f3"], self.ev(), self.ev(), self.ev()))
        elif k == 1:
            self.e("t(%d, %s(%s).mix(%s, %s) as u64);" % (self.tag(), n["Obj"], self.ev(), self.ev(), self.ev()))
        elif k == 2:
            self.e("t(%d, %s(%s).with(%s).with(%s).mix(%s, %s(%s, 1, 2)) as u64);" % (self.tag(), n["Obj"], self.ev(), self.ev(), self.ev(), self.ev(), n["f3"], self.ev()))
        else:
            self.e("t(%d, %s.max(%s).min(%s).wrapping_add(%s) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))

    def eo_struct(self):
        """Fields are evaluated in the order they are written, and the base of an update after them."""
        n = self.evn
        order = self.r.shuffled(["a", "b", "c"])
        s = self.name("s")
        self.e("let %s = %s { %s };" % (s, n["S3"], ", ".join("%s: %s" % (f, self.ev()) for f in order)))
        self.e("t(%d, %s(%s.a, %s.b, %s.c) as u64);" % (self.tag(), n["f3"], s, s, s))
        if self.r.chance(60):
            u = self.name("s")
            kept = self.r.sample(["a", "b", "c"], self.r.between(1, 2))
            self.e("let %s = %s { %s, ..%s { a: %s, b: %s, c: %s } };" % (u, n["S3"], ", ".join("%s: %s" % (f, self.ev()) for f in kept), n["S3"], self.ev(), self.ev(), self.ev()))
            self.e("t(%d, %s(%s.a, %s.b, %s.c) as u64);" % (self.tag(), n["f3"], u, u, u))

    def eo_parts(self):
        v = self.name()
        self.e("let %s = (%s, [%s, %s], (%s, %s));" % (v, self.ev(), self.ev(), self.ev(), self.ev(), self.ev()))
        self.e("t(%d, (%s.0 ^ %s.1[0] ^ %s.1[1] ^ %s.2.0 ^ %s.2.1) as u64);" % (self.tag(), v, v, v, v, v))

    def eo_assign(self):
        """An assignment evaluates its value before its place."""
        n = self.evn
        arr = self.name("arr")
        self.e("let mut %s = [%d, 0, 0, 0u32];" % (arr, self.r.below(9)))
        for _ in range(self.r.between(1, 3)):
            k = self.r.below(6)
            if k == 0:
                self.e("%s[%s %% 4] = %s;" % (arr, self.ei(), self.ev()))
            elif k == 1:
                self.e("%s[%s %% 4] ^= %s;" % (arr, self.ei(), self.ev()))
            elif k == 2:
                self.e("*%s(%d, &mut %s, %s) = %s;" % (n["slot"], self.tag(), arr, self.ei(), self.ev()))
                self.cost += 1
            elif k == 3:
                self.e("*%s(%d, &mut %s, %s) |= %s;" % (n["slot"], self.tag(), arr, self.ei(), self.ev()))
                self.cost += 1
            elif k == 4:
                self.e("%s[%s %% 4] = %s[%s %% 4].wrapping_add(%s);" % (arr, self.ei(), arr, self.ei(), self.ev()))
            else:
                self.e("(%s[%s %% 2], %s[2 + %s %% 2]) = (%s, %s);" % (arr, self.ei(), arr, self.ei(), self.ev(), self.ev()))
        self.e("t(%d, %s(%s[0], %s[1], %s[2] ^ %s[3]) as u64);" % (self.tag(), n["f3"], arr, arr, arr, arr))

    def eo_compound_trait(self):
        """A compound assignment through a trait evaluates its place first, since it is a call."""
        n = self.evn
        ws = self.name("ws")
        self.e("let mut %s = [%s(1), %s(2)];" % (ws, n["W"], n["W"]))
        self.e("%s[%s %% 2] += %s;" % (ws, self.ei(), self.ev()))
        self.e("t(%d, (%s[0].0 ^ %s[1].0.rotate_left(8)) as u64);" % (self.tag(), ws, ws))
        self.e("t(%d, (%s(%s) + %s(%s) + %s(%s)).0 as u64);" % (self.tag(), n["W"], self.ev(), n["W"], self.ev(), n["W"], self.ev()))
        self.cost += 2

    def eo_lazy(self):
        k = self.r.below(4)
        if k == 0:
            self.e("t(%d, (%s && %s || %s) as u64);" % (self.tag(), self.eb(), self.eb(), self.eb()))
        elif k == 1:
            self.e("t(%d, (%s || %s && %s) as u64);" % (self.tag(), self.eb(), self.eb(), self.eb()))
        elif k == 2:
            self.e("t(%d, ((%s | %s) & (%s ^ %s)) as u64);" % (self.tag(), self.eb(), self.eb(), self.eb(), self.eb()))
        else:
            self.e("if %s && (%s || %s) { t(%d, 1); } else if %s { t(%d, 2); } else { t(%d, 3); }" % (self.eb(), self.eb(), self.eb(), self.tag(), self.eb(), self.tag(), self.tag()))

    def eo_guards(self):
        """Guards run in the order of their arms, up to the first that holds."""
        self.e("match %s %% 3 { 0 if %s => { t(%d, 0); } w if %s => { t(%d, w as u64); } 1 | 2 if %s => { t(%d, 5); } _ => { t(%d, 9); } }" % (self.ev(), self.eb(), self.tag(), self.eb(), self.tag(), self.eb(), self.tag(), self.tag()))

    def eo_index(self):
        grid = self.name("grid")
        self.e("let %s = [[1u32, 2, 3], [4, 5, 6]];" % grid)
        self.e("t(%d, (%s[%s %% 2][%s %% 3] + %s[%s %% 2][%s %% 3]) as u64);" % (self.tag(), grid, self.ei(), self.ei(), grid, self.ei(), self.ei()))

    def eo_two_phase(self):
        if not self.on("vecs"):
            return self.eo_binary()
        v = self.name()
        self.e("let mut %s = vec![%s, %s];" % (v, self.ev(), self.ev()))
        self.e("%s.push(%s.len() as u32);" % (v, v))
        self.e("%s.push(%s[0].wrapping_add(%s));" % (v, v, self.ev()))
        self.e("%s.insert(%s.len() / 2, %s);" % (v, v, self.ev()))
        self.e("%s.truncate(%s %% 6);" % (v, self.ei()))
        self.e("t(%d, %s.iter().fold(0u64, |acc, w| acc.wrapping_mul(31).wrapping_add(*w as u64)));" % (self.tag(), v))

    def eo_closure(self):
        if not self.on("closures"):
            return self.eo_call()
        self.e("t(%d, (|a: u32, b: u32| a.wrapping_sub(b))(%s, %s) as u64);" % (self.tag(), self.ev(), self.ev()))
        f = self.name("f")
        self.e("let %s = |a: u32| %s.wrapping_mul(a);" % (f, self.ev()))
        self.e("t(%d, %s(%s).wrapping_add(%s(%s)) as u64);" % (self.tag(), f, self.ev(), f, self.ev()))
        self.cost += 1

    def eo_range(self):
        low = self.r.below(3)
        with self.loop("for", 4):
            self.e("for i in %s..%s { t(%d, i as u64); }" % (self.ev(low), self.ev(low + self.r.below(4)), self.tag()))
        self.cost += 4
        self.e("t(%d, [10u32, 20, 30, 40][%s..%s].len() as u64);" % (self.tag(), self.ei(self.r.below(2)), self.ei(self.r.between(2, 4))))

    def eo_break(self):
        v = self.name()
        self.e("let %s = loop { if %s { break %s.wrapping_add(%s); } break %s; };" % (v, self.eb(), self.ev(), self.ev(), self.ev()))
        self.e("t(%d, %s as u64);" % (self.tag(), v))

    def eo_compare(self):
        self.e("t(%d, ((%s, %s) < (%s, %s)) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))
        self.e("t(%d, ([%s, %s] == [%s, %s]) as u64);" % (self.tag(), self.ev(), self.ev(), self.ev(), self.ev()))

    def eo_nested_calls(self):
        n = self.evn
        self.e("t(%d, %s(%s(%s, %s, 0), %s, %s(1, %s, %s)) as u64);" % (self.tag(), n["f3"], n["f3"], self.ev(), self.ev(), self.ev(), n["f3"], self.ev(), self.ev()))

    def eo_block_operand(self):
        """A block as an operand can change what the operands after it read, but not those before."""
        x = self.name()
        self.e("let mut %s = %s;" % (x, self.ev()))
        self.e("t(%d, (%s.wrapping_mul(1000) ^ { %s = %s.wrapping_add(%s); %s } ^ %s.rotate_left(16)) as u64);" % (self.tag(), x, x, x, self.ev(), x, x))

    # Constants.

    @forked
    def th_consts(self):
        ty, other = self.ity(), self.narrow_ity()
        n = dict((x, self.u(x)) for x in ["A", "B", "C", "TABLE", "LEN", "ARR", "TUP", "CFG", "Cfg", "NAME", "step", "pow", "COUNT", "WIDE"])
        a = self.pick_val(ty)
        length = self.r.between(1, 6)
        self.top(
            """
            const $A: $T = $a;
            const $B: $T = $A.wrapping_mul($three) ^ $b;
            const fn $step(x: $T, n: u32) -> $T {
                let mut v = x;
                let mut i = 0;
                while i < n {
                    v = v.wrapping_mul($three).wrapping_add($one);
                    i += 1;
                }
                v
            }
            const fn $pow(base: u64, e: u32) -> u64 {
                if e == 0 { 1 } else { base.wrapping_mul($pow(base, e - 1)) }
            }
            const $C: $T = $step($B, $n);
            static $TABLE: [$T; 3] = [$A, $B, $C];
            const $LEN: usize = $len;
            const $ARR: [$O; $LEN] = [$fill; $LEN];
            const $TUP: (u8, bool, char, [u16; 2]) = (b'x', $LEN > 3, 'q', [$LEN as u16, 0xffff]);
            struct $Cfg {
                scale: $O,
                bits: u32,
            }
            const $CFG: $Cfg = $Cfg { bits: <$T>::BITS, scale: <$O>::MAX };
            static $NAME: &str = "$word";
            static $COUNT: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new($start);
            const $WIDE: u64 = $pow(3, $e) ^ ($LEN as u64) << 40;
            """,
            T=ty.name,
            O=other.name,
            a=self.lit(ty, a),
            b=self.lit(ty, self.pick_val(ty)),
            three=self.lit(ty, 3),
            one=self.lit(ty, 1),
            n=self.r.between(0, 6),
            len=length,
            fill=self.lit(other, self.pick_val(other)),
            word=self.r.pick(["alpha", "be ta", "", "x"]),
            start=self.r.below(50),
            e=self.r.between(0, 45),
            **n,
        )
        self.consts.append((n["A"], ty, a))
        self.cn, self.cty, self.coth, self.clen = n, ty, other, length
        self.several([self.co_values, self.co_table, self.co_lengths, self.co_inline, self.co_local, self.co_static, self.co_limits], 3, 6)

    def co_values(self):
        n, ty = self.cn, self.cty
        self.e("%s %s %s" % (self.tx(ty, n["A"]), self.tx(ty, n["B"]), self.tx(ty, n["C"])))
        self.e("t(%d, %s);" % (self.tag(), n["WIDE"]))

    def co_table(self):
        n, ty = self.cn, self.cty
        self.trx(ty, "%s[%s]" % (n["TABLE"], self.index(3).c))
        self.e("t(%d, %s.iter().fold(0u64, |acc, w| acc.rotate_left(7) ^ %s));" % (self.tag(), n["TABLE"], self.fold(ty, "(*w)")))
        self.e("t(%d, %s.0 as u64 ^ (%s.1 as u64) << 8 ^ (%s.2 as u64) << 16 ^ (%s.3[0] as u64) << 32 ^ (%s.3[1] as u64) << 40);" % (self.tag(), n["TUP"], n["TUP"], n["TUP"], n["TUP"], n["TUP"]))

    def co_lengths(self):
        n, other = self.cn, self.coth
        v = self.name("arr")
        self.e("let %s: [%s; %s] = %s;" % (v, other.name, n["LEN"], n["ARR"]))
        self.e("t(%d, (%s.len() * 100 + [0u8; %s * 2].len() + [(); %s + 1].len()) as u64);" % (self.tag(), v, n["LEN"], n["LEN"]))
        self.trx(other, "%s[%s - 1]" % (v, n["LEN"]))
        self.trx(other, "%s[%d]" % (n["ARR"], self.r.below(self.clen)))

    def co_inline(self):
        n, ty = self.cn, self.cty
        self.trx(ty, "const { %s(%s, 2) }" % (n["step"], self.lit(ty, self.pick_val(ty))))
        self.trx(ty, "%s(%s, %d)" % (n["step"], self.x(ty), self.r.between(0, 5)))
        self.e("t(%d, const { %s(2, %d) });" % (self.tag(), n["pow"], self.r.between(0, 70)))
        self.e("t(%d, %s(%s, %d));" % (self.tag(), n["pow"], self.x(U64, 1), self.r.between(0, 9)))

    def co_local(self):
        """An item in a block hides one of the same name outside it."""
        n, ty = self.cn, self.cty
        with self.blk("{", flush=False):
            self.e("const %s: %s = %s;" % (n["A"], ty.name, self.lit(ty, self.pick_val(ty))))
            self.e("const LOCAL: %s = %s.wrapping_add(%s);" % (ty.name, n["A"], n["B"]))
            self.e("%s %s" % (self.tx(ty, n["A"]), self.tx(ty, "LOCAL")))
        self.trx(ty, n["A"])

    def co_static(self):
        n = self.cn
        self.e("t(%d, %s.fetch_add(%d, std::sync::atomic::Ordering::Relaxed) as u64);" % (self.tag(), n["COUNT"], self.r.between(1, 9)))
        self.e("t(%d, %s.load(std::sync::atomic::Ordering::Relaxed) as u64 * 100 + %s.len() as u64);" % (self.tag(), n["COUNT"], n["NAME"]))
        self.e("t(%d, (%s.bits as u64) << 32 | %s);" % (self.tag(), n["CFG"], self.fold(self.coth, "%s.scale" % n["CFG"])))

    def co_limits(self):
        ty = self.ity()
        self.e("%s %s" % (self.tx(ty, "%s::MIN" % ty.name), self.tx(ty, "%s::MAX" % ty.name)))
        self.e("t(%d, (%s::BITS + u8::MAX as u32 + i16::MIN.unsigned_abs() as u32) as u64 ^ usize::MAX as u64 ^ (isize::MIN as u64).rotate_left(1));" % (self.tag(), ty.name))
        self.e("t(%d, (char::MAX as u64) << 8 | (std::mem::size_of::<%s>() as u64));" % (self.tag(), ty.name))

    # Macros by example.

    @forked
    def th_macros(self):
        names = ["sq", "sum", "count", "most", "make_fn", "widths", "Width", "hit", "after", "fields", "swap", "matrix", "rev", "hyg", "lit"]
        self.mn = dict((x, self.u(x)) for x in names)
        self.top(
            """
            macro_rules! $sq {
                ($$e:expr) => {
                    $$e.wrapping_mul($$e)
                };
            }
            macro_rules! $sum {
                () => {
                    0u32
                };
                ($$h:expr $$(, $$t:expr)*) => {
                    $$h.wrapping_add($sum!($$($$t),*))
                };
            }
            macro_rules! $count {
                () => {
                    0usize
                };
                ($$h:tt $$($$t:tt)*) => {
                    1usize + $count!($$($$t)*)
                };
            }
            macro_rules! $most {
                ($$a:expr) => {
                    $$a
                };
                ($$a:expr, $$($$r:expr),+) => {
                    {
                        let a = $$a;
                        let b = $most!($$($$r),+);
                        if a > b { a } else { b }
                    }
                };
            }
            macro_rules! $make_fn {
                ($$name:ident, $$t:ty, $$k:expr) => {
                    fn $$name(x: $$t) -> $$t {
                        x.wrapping_mul($$k)
                    }
                };
            }
            trait $Width {
                fn width(&self) -> u32;
            }
            macro_rules! $widths {
                ($$($$t:ty),*) => {
                    $$(
                        impl $Width for $$t {
                            fn width(&self) -> u32 {
                                <$$t>::BITS
                            }
                        }
                    )*
                };
            }
            $widths!(u8, i16, u32, i64, u128);
            macro_rules! $hit {
                ($$v:expr, $$p:pat) => {
                    match $$v {
                        $$p => 1u64,
                        _ => 0u64,
                    }
                };
            }
            macro_rules! $after {
                ($$b:block) => {
                    {
                        let before = 1000u32;
                        before.wrapping_add($$b)
                    }
                };
            }
            macro_rules! $fields {
                ($$($$k:ident = $$v:expr);* $$(;)?) => {
                    {
                        let mut acc = 0u64;
                        $$(
                            let $$k = $$v as u64;
                            acc = acc.wrapping_mul(31).wrapping_add($$k);
                        )*
                        acc
                    }
                };
            }
            macro_rules! $swap {
                ($$a:ident, $$b:ident) => {
                    let tmp = $$a;
                    $$a = $$b;
                    $$b = tmp;
                };
            }
            macro_rules! $matrix {
                ($$([$$($$x:expr),*]),*) => {
                    [$$([$$($$x),*]),*]
                };
            }
            macro_rules! $rev {
                (@acc [$$($$acc:expr),*]) => {
                    [$$($$acc),*]
                };
                (@acc [$$($$acc:expr),*] $$h:expr $$(, $$t:expr)*) => {
                    $rev!(@acc [$$h $$(, $$acc)*] $$($$t),*)
                };
                ($$($$x:expr),*) => {
                    $rev!(@acc [] $$($$x),*)
                };
            }
            macro_rules! $hyg {
                ($$e:expr) => {
                    {
                        let x: u32 = 1000;
                        $$e.wrapping_add(x)
                    }
                };
            }
            macro_rules! $lit {
                (neg $$l:literal) => {
                    -$$l
                };
                ($$l:literal) => {
                    $$l
                };
            }
            """,
            **self.mn,
        )
        self.several([getattr(self, name) for name in sorted(dir(self)) if name.startswith("ma_")], 3, 7)

    def ma_expr(self):
        """A fragment keeps its own precedence, and is evaluated as often as it is written."""
        n = self.mn
        a = self.name()
        self.e("let %s: u32 = %d;" % (a, self.r.below(50)))
        self.e("t(%d, %s!(%s + %d) as u64);" % (self.tag(), n["sq"], a, self.r.between(1, 9)))
        if self.on("eval_order"):
            c = self.name("c")
            self.e("let mut %s = 0u32;" % c)
            self.e("t(%d, %s!({ %s += 1; %s + %d }) as u64);" % (self.tag(), n["sq"], c, c, self.r.between(1, 9)))
            self.e("t(%d, %s as u64);" % (self.tag(), c))

    def ma_repeat(self):
        n = self.mn
        count = self.r.between(0, 5)
        self.e("t(%d, %s!(%s) as u64);" % (self.tag(), n["sum"], ", ".join(self.x(U32, 1) for _ in range(count))))
        self.e("t(%d, %s!(%s) as u64);" % (self.tag(), n["count"], " ".join(self.r.pick(["a", "1", "(x y)", "+", "[1, 2]", "'c'", "\"s\"", "{ }"]) for _ in range(self.r.between(0, 6)))))
        ty = self.ity()
        self.trx(ty, "%s!(%s)" % (n["most"], ", ".join(self.x(ty, 1) for _ in range(self.r.between(1, 4)))))

    def ma_items(self):
        n = self.mn
        name = self.u("times")
        ty = self.ity()
        with self.item():
            self.e("%s!(%s, %s, %s);" % (n["make_fn"], name, ty.name, self.lit(ty, self.r.between(2, 9))))
        self.trx(ty, "%s(%s)" % (name, self.x(ty)))
        self.e("t(%d, (%s.width() + %s.width() * 2 + 0u128.width() * 3 + %s::width(&0i64)) as u64);" % (self.tag(), P(self.value(U8, 1)), P(self.value(I16, 1)), n["Width"]))

    def ma_pattern(self):
        n = self.mn
        ty = self.narrow_ity()
        low = self.r.between(0, 50)
        patterns = ["%s | %s" % (self.lit(ty, low), self.lit(ty, low + 3)), "%s..=%s" % (self.lit(ty, low), self.lit(ty, low + 20)), "w @ %s.. if w %% 2 == 0" % self.lit(ty, low), "_"]
        if ty.signed:
            patterns.append("..%s" % self.lit(ty, 0))
        pattern = self.r.pick(patterns)
        if " if " in pattern:
            self.e("t(%d, match %s { %s => 1u64, _ => 0u64 });" % (self.tag(), self.x(ty), pattern))
        else:
            self.e("t(%d, %s!(%s, %s));" % (self.tag(), n["hit"], self.x(ty), pattern))
        self.e("t(%d, matches!(%s, Some(w) if w > %s) as u64);" % (self.tag(), "Some(%s)" % self.x(ty, 1), self.x(ty, 1)))

    def ma_block(self):
        n = self.mn
        self.e("t(%d, %s!({ let before = %s; before ^ 1 }) as u64);" % (self.tag(), n["after"], self.x(U32, 1)))
        self.e("t(%d, %s!(first = %s; second = %s; third = first ^ second;));" % (self.tag(), n["fields"], self.x(U8, 1), self.x(U16, 1)))

    def ma_hygiene(self):
        """A name that a macro makes is not the caller's name, though they are spelled alike."""
        n = self.mn
        with self.blk("{", flush=False):
            self.e("let x: u32 = %d;" % self.r.below(100))
            self.e("t(%d, %s!(x.wrapping_mul(2)) as u64);" % (self.tag(), n["hyg"]))
            self.e("let mut tmp: u32 = %d;" % self.r.below(100))
            self.e("let mut other: u32 = %d;" % self.r.below(100))
            self.e("%s!(tmp, other);" % n["swap"])
            self.e("t(%d, (tmp as u64) << 32 | other as u64);" % self.tag())

    def ma_nested(self):
        n = self.mn
        m = self.name("m")
        self.e("let %s: [[u8; 2]; 3] = %s!([%s, 2], [3, %s], [5, 6]);" % (m, n["matrix"], self.x(U8, 1), self.x(U8, 1)))
        self.e("t(%d, %s.iter().flatten().fold(0u64, |acc, w| acc * 7 + *w as u64));" % (self.tag(), m))
        r = self.name("r")
        self.e("let %s: [u16; 4] = %s!(1, %s, 3, %s);" % (r, n["rev"], self.x(U16, 1), self.x(U16, 1)))
        self.e("t(%d, %s.iter().fold(0u64, |acc, w| acc.wrapping_mul(65537).wrapping_add(*w as u64)));" % (self.tag(), r))

    def ma_literal(self):
        n = self.mn
        ty = self.r.pick([I8, I16, I32, I64])
        self.trx(ty, "{ let w: %s = %s!(neg %d); w }" % (ty.name, n["lit"], self.r.between(0, 127)))
        self.e("t(%d, %s!(%d) as u64 + %s!('c') as u64 + %s!(true) as u64 + %s!(\"four\").len() as u64 + %s!(b'x') as u64);" % (self.tag(), n["lit"], self.r.below(1000), n["lit"], n["lit"], n["lit"], n["lit"]))

    def ma_local(self):
        """A macro in a block, and a later one of the same name that takes its place."""
        with self.blk("{", flush=False):
            self.e("macro_rules! pick { ($a:expr, $b:expr) => { $a }; }")
            self.e("t(%d, pick!(%d, %d));" % (self.tag(), self.r.below(100), self.r.below(100)))
            self.e("macro_rules! pick { ($a:expr, $b:expr) => { $b }; }")
            self.e("t(%d, pick!(%d, %d));" % (self.tag(), self.r.below(100), self.r.below(100)))

    def ma_library(self):
        ty = self.ity()
        v = self.name()
        self.e("let %s: %s = %s;" % (v, ty.name, self.x(ty)))
        self.e("assert!(%s == %s);" % (v, v))
        self.e("assert_eq!(%s.wrapping_add(%s), %s.wrapping_add(%s), \"sums of {} differ\", %s);" % (v, self.lit(ty, 1), v, self.lit(ty, 1), v))
        self.e("debug_assert!(%s <= %s::MAX);" % (v, ty.name))
        self.e("assert_ne!(%s.wrapping_add(%s), %s);" % (v, self.lit(ty, 1), v))
        self.e("t(%d, cfg!(debug_assertions) as u64 | (matches!(%s, %s..) as u64) << 1 | (concat!(\"a\", 1, true, 'c').len() as u64) << 4);" % (self.tag(), v, self.pattern_literal(ty, self.pick_val(ty))))
        self.e("let w = if %s == %s { %s } else if false { unreachable!() } else { %s };" % (v, self.x(ty, 1), self.fold(ty, v), self.lit(U64, 3)))
        self.e("t(%d, w);" % self.tag())

    # Modules and names.

    @forked
    def th_modules(self):
        n = dict((x, self.u(x)) for x in ["m", "n"])
        self.top(
            """
            mod $m {
                pub const BASE: u32 = $base;
                pub fn get() -> u32 {
                    BASE.wrapping_mul(3)
                }
                fn hidden() -> u32 {
                    7
                }
                pub fn through() -> u32 {
                    hidden() + inner::deep()
                }
                pub mod inner {
                    pub fn deep() -> u32 {
                        super::BASE ^ 0x55
                    }
                    pub fn up() -> u32 {
                        super::hidden().wrapping_add(self::deep())
                    }
                    pub struct Point {
                        pub x: u32,
                        pub(super) y: u32,
                    }
                    impl Point {
                        pub fn new(x: u32) -> Point {
                            Point { x, y: x.rotate_left(3) }
                        }
                        pub fn y(&self) -> u32 {
                            self.y
                        }
                    }
                }
                pub use self::inner::deep as renamed;
                pub fn peek(p: &inner::Point) -> u32 {
                    p.y ^ p.x
                }
                pub enum Kind {
                    A,
                    B(u8),
                }
                pub trait Scale {
                    fn scale(&self) -> u64;
                }
                impl Scale for u8 {
                    fn scale(&self) -> u64 {
                        *self as u64 * 2
                    }
                }
            }
            mod $n {
                pub const BASE: u32 = 5;
                pub fn get() -> u32 {
                    2
                }
                pub fn across() -> u32 {
                    super::$m::get() ^ $home::$m::inner::up() ^ BASE ^ super::$m::renamed().rotate_left(9)
                }
                pub fn kind(k: u8) -> super::$m::Kind {
                    use super::$m::Kind::*;
                    if k % 2 == 0 { A } else { B(k) }
                }
            }
            """,
            base=self.r.below(1000),
            home="crate::sec_%d" % self.k,
            **n,
        )
        self.modn = n
        self.several([getattr(self, name) for name in sorted(dir(self)) if name.startswith("mo_")], 3, 6)
        self.e("t(%d, %s::across() as u64);" % (self.tag(), n["n"]))

    def mo_paths(self):
        m, n = self.modn["m"], self.modn["n"]
        calls = ["%s::get()" % m, "%s::inner::deep()" % m, "%s::renamed()" % m, "crate::sec_%d::%s::through()" % (self.k, m), "self::%s::get()" % n, "%s::across()" % n, "%s::BASE" % m, "%s::inner::up()" % m]
        for call in self.r.sample(calls, self.r.between(2, 4)):
            self.e("t(%d, %s as u64);" % (self.tag(), call))

    def mo_glob(self):
        """An item of the block and a `use` by name both hide what a glob brings in."""
        m, n = self.modn["m"], self.modn["n"]
        k = self.r.below(4)
        with self.blk("{", flush=False):
            if k == 0:
                self.e("use %s::*;" % m)
                self.e("t(%d, (get() ^ BASE.rotate_left(8) ^ inner::deep().rotate_left(16)) as u64);" % self.tag())
            elif k == 1:
                self.e("use %s::*;" % m)
                self.e("fn get() -> u32 { 99 }")
                self.e("t(%d, (get() + BASE) as u64);" % self.tag())
            elif k == 2:
                self.e("use %s::*;" % m)
                self.e("use %s::get;" % n)
                self.e("t(%d, (get() + BASE) as u64);" % self.tag())
            else:
                self.e("use %s::get;" % m)
                self.e("use %s::get as other;" % n)
                self.e("const BASE: u32 = 1;")
                self.e("t(%d, (get() ^ other().rotate_left(8) ^ BASE.rotate_left(16)) as u64);" % self.tag())

    def mo_trait(self):
        m = self.modn["m"]
        with self.blk("{", flush=False):
            self.e("use %s::Scale;" % m)
            self.e("t(%d, %s.scale());" % (self.tag(), P(self.value(U8, 1))))
        self.e("t(%d, %s::Scale::scale(&%s));" % (self.tag(), m, P(self.value(U8, 1))))

    def mo_enum(self):
        m, n = self.modn["m"], self.modn["n"]
        with self.blk("{", flush=False):
            self.e("use %s::Kind::{self, A, B};" % m)
            self.e("let k: Kind = %s::kind(%s);" % (n, self.x(U8)))
            self.e("t(%d, match k { A => 0, B(w) => 1 + w as u64 });" % self.tag())
            self.e("t(%d, match Kind::B(3) { %s::Kind::A => 0, Kind::B(w) => w as u64 });" % (self.tag(), m))

    def mo_late(self):
        """An item is in scope in the whole block, before the line it is on too."""
        with self.blk("{", flush=False):
            self.e("t(%d, late(%s) as u64);" % (self.tag(), self.x(U32, 1)))
            self.e("fn late(w: u32) -> u32 { w.rotate_left(SHIFT) }")
            self.e("const SHIFT: u32 = %d;" % self.r.below(32))

    def mo_fields(self):
        m = self.modn["m"]
        p = self.name("p")
        self.e("let %s = %s::inner::Point::new(%s);" % (p, m, self.x(U32)))
        self.e("t(%d, (%s.x ^ %s.y().rotate_left(1) ^ %s::peek(&%s).rotate_left(2)) as u64);" % (self.tag(), p, p, m, p))

    def mo_local_names(self):
        """A variable hides a function of the same name, and an inner function doesn't see variables."""
        m = self.modn["m"]
        with self.blk("{", flush=False):
            self.e("fn get() -> u32 { 41 }")
            self.e("let first = get();")
            self.e("let get = %s;" % self.x(U32, 1))
            self.e("t(%d, (first ^ get.rotate_left(8) ^ %s::get().rotate_left(16)) as u64);" % (self.tag(), m))

    # Recursion.

    @forked
    def th_recursion(self):
        names = ["fact", "fib", "gcd", "even", "odd", "ack", "total", "find", "steps", "pow", "List", "Node", "insert", "walk", "Expr", "eval", "depth"]
        n = self.rn = dict((x, self.u(x)) for x in names)
        self.top(
            """
            fn $fact(n: u32) -> u64 {
                if n == 0 { 1 } else { (n as u64).wrapping_mul($fact(n - 1)) }
            }
            fn $fib(n: u32) -> u64 {
                if n < 2 { n as u64 } else { $fib(n - 1).wrapping_add($fib(n - 2)) }
            }
            fn $gcd(a: u64, b: u64) -> u64 {
                if b == 0 { a } else { $gcd(b, a % b) }
            }
            fn $even(n: u32) -> bool {
                if n == 0 { true } else { $odd(n - 1) }
            }
            fn $odd(n: u32) -> bool {
                if n == 0 { false } else { $even(n - 1) }
            }
            fn $ack(m: u32, n: u32) -> u32 {
                if m == 0 {
                    n + 1
                }
                else if n == 0 {
                    $ack(m - 1, 1)
                }
                else {
                    $ack(m - 1, $ack(m, n - 1))
                }
            }
            fn $total(xs: &[u32]) -> u32 {
                match xs {
                    [] => 0,
                    [head, rest @ ..] => head.wrapping_add($total(rest)).rotate_left(1),
                }
            }
            fn $find(xs: &[u32], want: u32, base: usize) -> Option<usize> {
                if xs.is_empty() {
                    return None;
                }
                let mid = xs.len() / 2;
                if xs[mid] == want {
                    Some(base + mid)
                }
                else if xs[mid] < want {
                    $find(&xs[mid + 1..], want, base + mid + 1)
                }
                else {
                    $find(&xs[..mid], want, base)
                }
            }
            fn $steps(n: u64, depth: u32) -> u32 {
                if n <= 1 || depth >= 60 {
                    depth
                }
                else if n % 2 == 0 {
                    $steps(n / 2, depth + 1)
                }
                else {
                    $steps(n.wrapping_mul(3).wrapping_add(1), depth + 1)
                }
            }
            fn $pow(base: u64, e: u32) -> u64 {
                if e == 0 {
                    return 1;
                }
                let half = $pow(base, e / 2);
                let square = half.wrapping_mul(half);
                if e % 2 == 1 { square.wrapping_mul(base) } else { square }
            }
            enum $List {
                Nil,
                Cons(u32, Box<$List>),
            }
            impl $List {
                fn push(self, v: u32) -> $List {
                    $List::Cons(v, Box::new(self))
                }
                fn sum(&self) -> u32 {
                    match self {
                        $List::Nil => 0,
                        $List::Cons(v, rest) => v.wrapping_add(rest.sum().wrapping_mul(3)),
                    }
                }
                fn len(&self) -> u32 {
                    match *self {
                        $List::Nil => 0,
                        $List::Cons(_, ref rest) => 1 + rest.len(),
                    }
                }
                fn rev(self, acc: $List) -> $List {
                    match self {
                        $List::Nil => acc,
                        $List::Cons(v, rest) => rest.rev(acc.push(v)),
                    }
                }
            }
            struct $Node {
                v: i32,
                l: Option<Box<$Node>>,
                r: Option<Box<$Node>>,
            }
            fn $insert(node: Option<Box<$Node>>, v: i32) -> Option<Box<$Node>> {
                match node {
                    None => Some(Box::new($Node { v, l: None, r: None })),
                    Some(mut n) => {
                        if v < n.v {
                            n.l = $insert(n.l.take(), v);
                        }
                        else {
                            n.r = $insert(n.r.take(), v);
                        }
                        Some(n)
                    }
                }
            }
            fn $walk(node: &Option<Box<$Node>>, out: &mut u64) {
                if let Some(n) = node {
                    $walk(&n.l, out);
                    *out = out.wrapping_mul(1000003).wrapping_add(n.v as u64);
                    $walk(&n.r, out);
                }
            }
            fn $depth(node: &Option<Box<$Node>>) -> u32 {
                match node {
                    None => 0,
                    Some(n) => 1 + $depth(&n.l).max($depth(&n.r)),
                }
            }
            enum $Expr {
                Num(i64),
                Add(Box<$Expr>, Box<$Expr>),
                Mul(Box<$Expr>, Box<$Expr>),
                Neg(Box<$Expr>),
                If(Box<$Expr>, Box<$Expr>, Box<$Expr>),
            }
            fn $eval(e: &$Expr) -> i64 {
                match e {
                    $Expr::Num(v) => *v,
                    $Expr::Add(a, b) => $eval(a).wrapping_add($eval(b)),
                    $Expr::Mul(a, b) => $eval(a).wrapping_mul($eval(b)),
                    $Expr::Neg(a) => $eval(a).wrapping_neg(),
                    $Expr::If(c, a, b) => if $eval(c) > 0 { $eval(a) } else { $eval(b) },
                }
            }
            """,
            **n,
        )
        self.several([self.re_numbers, self.re_numbers, self.re_slices, self.re_list, self.re_tree, self.re_expr], 2, 5)

    def re_numbers(self):
        n = self.rn
        calls = [
            "%s(%d)" % (n["fact"], self.r.between(0, 25)),
            "%s(%d)" % (n["fib"], self.r.between(0, 15)),
            "%s(%s, %s)" % (n["gcd"], self.x(U64, 1), self.x(U64, 1)),
            "%s(%d) as u64 | (%s(%d) as u64) << 1" % (n["even"], self.r.between(0, 60), n["odd"], self.r.between(0, 60)),
            "%s(%d, %d) as u64" % (n["ack"], self.r.between(0, 2), self.r.between(0, 3)),
            "%s(%s, 0) as u64" % (n["steps"], self.x(U64, 1)),
            "%s(%s, %d)" % (n["pow"], self.x(U64, 1), self.r.between(0, 70)),
            "%s(%s(%d, 2) as u64, %d)" % (n["pow"], n["ack"], self.r.between(0, 2), self.r.between(0, 9)),
        ]
        for call in self.r.sample(calls, self.r.between(2, 4)):
            self.e("t(%d, %s);" % (self.tag(), call))

    def re_slices(self):
        n = self.rn
        count = self.r.between(0, 7)
        values = sorted(self.r.below(60) for _ in range(count))
        xs = self.name("xs")
        self.e("let %s: [u32; %d] = [%s];" % (xs, count, ", ".join(str(v) for v in values)))
        self.e("t(%d, %s(&%s) as u64);" % (self.tag(), n["total"], xs))
        want = self.r.pick(values) if values and self.r.chance(60) else self.r.below(60)
        self.e("t(%d, %s(&%s, %d, 0).map_or(99, |at| at as u64));" % (self.tag(), n["find"], xs, want))

    def re_list(self):
        n = self.rn
        l = self.name("list")
        self.e("let %s = %s::Nil%s;" % (l, n["List"], "".join(".push(%s)" % self.x(U32, 1) for _ in range(self.r.between(0, 5)))))
        self.e("t(%d, (%s.len() as u64) << 32 | %s.sum() as u64);" % (self.tag(), l, l))
        self.e("t(%d, %s.rev(%s::Nil).push(1).sum() as u64);" % (self.tag(), l, n["List"]))

    def re_tree(self):
        n = self.rn
        root, out = self.name("root"), self.name("out")
        self.e("let mut %s: Option<Box<%s>> = None;" % (root, n["Node"]))
        with self.loop("for", 1):
            self.e("for v in [%s] { %s = %s(%s, v); }" % (", ".join(self.x(I32, 1) for _ in range(self.r.between(1, 7))), root, n["insert"], root))
        self.e("let mut %s = 0u64;" % out)
        self.e("%s(&%s, &mut %s);" % (n["walk"], root, out))
        self.e("t(%d, %s ^ (%s(&%s) as u64) << 56);" % (self.tag(), out, n["depth"], root))

    def re_tree_text(self, depth):
        n = self.rn["Expr"]
        k = self.r.below(7)
        if depth <= 0 or k < 2:
            return "%s::Num(%s)" % (n, self.x(I64, 1))
        sub = lambda: "Box::new(%s)" % self.re_tree_text(depth - 1)
        if k < 4:
            return "%s::Add(%s, %s)" % (n, sub(), sub())
        if k == 4:
            return "%s::Mul(%s, %s)" % (n, sub(), sub())
        if k == 5:
            return "%s::Neg(%s)" % (n, sub())
        return "%s::If(%s, %s, %s)" % (n, sub(), sub(), sub())

    def re_expr(self):
        self.e("t(%d, %s(&%s) as u64);" % (self.tag(), self.rn["eval"], self.re_tree_text(3)))

    # Floats.

    @forked
    def th_floats(self):
        """Arithmetic that IEEE 754 fixes. A value that may be a NaN is traced as one fixed number, since the
        sign and the payload of a NaN are not fixed."""
        self.several([self.fl_table, self.fl_casts, self.fl_compare, self.fl_methods, self.fl_random, self.fl_random], 2, 5)

    def fl_values(self, kind):
        pool = ["0.0", "-0.0", "1.0", "-1.5", "0.1", "2.5", "3.5", "-2.5", "1e10", "1e-10", "255.0", "256.0", "-129.0", "65535.5", "4294967296.0", "1e30", "-1e30", "16777216.0", "0.3", "%s::MAX" % kind, "%s::MIN_POSITIVE" % kind, "%s::INFINITY" % kind, "%s::NEG_INFINITY" % kind, "%s::NAN" % kind, "%s::EPSILON" % kind]
        return [("(%s%s)" if v[0] == "-" else "%s%s") % (v, kind) if v[0] in "-0123456789" else v for v in self.r.sample(pool, self.r.between(3, 5))]

    def fl_trace(self, kind, code):
        self.cost += self.mult
        return "t(%d, { let w: %s = %s; if w.is_nan() { 1 } else { w.to_bits() as u64 } });" % (self.tag(), kind, code)

    def fl_table(self):
        kind = self.r.pick(["f32", "f64"])
        values = self.fl_values(kind)
        op = self.r.pick(["a + b", "a - b", "a * b", "a / b", "a % b", "(a + b) * (a - b)", "a * b + a"])
        with self.loop("for", len(values) ** 2):
            self.e("for a in [%s] { for b in [%s] { %s } }" % (", ".join(values), ", ".join(values), self.fl_trace(kind, op)))

    def fl_casts(self):
        kind = self.r.pick(["f32", "f64"])
        values = self.fl_values(kind)
        target = self.ity()
        with self.loop("for", len(values)):
            self.e("for a in [%s] { %s }" % (", ".join(values), self.tx(target, "(a as %s)" % target.name)))
        source = self.ity()
        ints = [self.lit(source, v) for v in self.vals(source, 4)]
        with self.loop("for", 4):
            self.e("for a in [%s] { %s }" % (", ".join(ints), self.fl_trace(kind, "a as %s" % kind)))
        other = "f64" if kind == "f32" else "f32"
        with self.loop("for", len(values)):
            self.e("for a in [%s] { %s }" % (", ".join(values), self.fl_trace(other, "a as %s" % other)))

    def fl_compare(self):
        kind = self.r.pick(["f32", "f64"])
        values = self.fl_values(kind)
        with self.loop("for", len(values) ** 2):
            self.e("for a in [%s] { for b in [%s] { t(%d, (a < b) as u64 | ((a <= b) as u64) << 1 | ((a == b) as u64) << 2 | ((a != b) as u64) << 3 | ((a > b) as u64) << 4 | (a.partial_cmp(&b).map_or(7, |o| o as i8 as u8 as u64 & 3)) << 8); } }" % (", ".join(values), ", ".join(values), self.tag()))
        self.cost += len(values) ** 2

    def fl_methods(self):
        kind = self.r.pick(["f32", "f64"])
        values = self.fl_values(kind)
        op = self.r.pick(["a.floor()", "a.ceil()", "a.round()", "a.trunc()", "a.abs()", "a.sqrt()", "-a", "a.fract()", "a.recip()", "a.clamp(-1.0, 1.0)", "a.round_ties_even()"])
        with self.loop("for", len(values)):
            self.e("for a in [%s] { %s }" % (", ".join(values), self.fl_trace(kind, op)))
        with self.loop("for", len(values)):
            self.e("for a in [%s] { t(%d, a.is_nan() as u64 | (a.is_infinite() as u64) << 1 | (a.is_finite() as u64) << 2 | ((a == 0.0) as u64) << 3 | (a.is_normal() as u64) << 4); }" % (", ".join(values), self.tag()))
        self.cost += len(values)
        bits = self.x(U32 if kind == "f32" else U64)
        self.e(self.fl_trace(kind, "%s::from_bits(%s)" % (kind, bits)))

    def fl_random(self):
        ex = self.float(3)
        self.e(self.fl_trace(ex.ty.name, ex.c))
