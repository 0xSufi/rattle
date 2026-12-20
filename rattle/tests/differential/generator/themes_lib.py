# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Themes about the library: iterator chains, `Vec`, `String`, `Box`, `VecDeque`, the ordered maps, cells and
formatting.

A closure that prints is passed only where the library fixes when it runs: not under `zip`, `skip`,
`step_by`, `nth`, `last`, `count` or `cycle`, and never to a sort or a map's order.
"""

from .core import BOOL, CHAR, I8, I16, I32, I64, U8, U16, U32, U64, USIZE, OptT, P
from .rng import forked

WORDS = ["ab", "x", "hello", "Zq", "42", "a,b", "  pad ", "k9", "-", "ok_ok", "A", "7,8,9", "e\\u{e9}", "t:u"]


class LibThemes:
    # Iterators.

    @forked
    def th_iterators(self):
        ty = self.ity()
        n = self.r.between(3, 7)
        xs = self.name("xs")
        self.e("let %s: [%s; %d] = [%s];" % (xs, ty.name, n, ", ".join(self.x(ty, 1) for _ in range(n))))
        self.it = (ty, n, xs)
        self.several([self.it_chain, self.it_chain, self.it_chain, self.it_peekable, self.it_custom, self.it_traced, self.it_ranges, self.it_compare], 2, 5)

    def it_source(self):
        """A source of values of the theme's type: its text, a bound on its length, and whether it has two ends."""
        ty, n, xs = self.it
        k = self.r.below(11)
        if k < 2:
            return "%s.iter().copied()" % xs, n, True
        if k == 2:
            return "%s.into_iter()" % xs, n, True
        if k == 3:
            return "%s.iter().map(|w| *w)" % xs, n, True
        if k == 4:
            low = self.r.between(0, n)
            high = self.r.between(low, n)
            return "%s[%d..%d].iter().cloned()" % (xs, low, high), high - low, True
        if k < 7 and ty.bits <= 64:
            count = self.r.between(0, 8)
            low = self.r.pick([0, 1, ty.lo, ty.hi - count, self.r.between(0, 100)])
            dots = self.r.pick(["..", "..="])
            high = low + count if dots == ".." else low + count - 1
            if dots == "..=" and count == 0:
                dots, high = "..", low
            return "(%s%s%s)" % (self.lit(ty, low), dots, self.lit(ty, high)), count, True
        if k == 7:
            count = self.r.between(0, 6)
            return "std::iter::repeat(%s).take(%d)" % (self.x(ty, 1), count), count, False
        if k == 8:
            count = self.r.between(1, 6)
            return "std::iter::successors(Some(%s), |w| w.checked_mul(%s)).take(%d)" % (self.x(ty, 1), self.lit(ty, 3), count), count, False
        if k == 9:
            count = self.r.between(0, 6)
            return "(0u8..%d).map(|i| %s.wrapping_add(i as %s))" % (count, P(self.value(ty, 1)), ty.name), count, True
        return "std::iter::once(%s).chain(%s.iter().copied())" % (self.x(ty, 1), xs), n + 1, True

    def it_adaptors(self, text, count, ends):
        ty = self.it[0]
        for _ in range(self.r.between(0, 4)):
            k = self.r.below(17)
            c = self.x(ty, 1)
            if k == 0:
                text += ".map(|w| w.%s(%s))" % (self.r.pick(["wrapping_add", "wrapping_mul", "wrapping_sub"]), c)
            elif k == 1:
                text += ".map(|w| %s)" % self.r.pick(["w ^ %s" % c, "!w", "w.rotate_left(3)", "w.swap_bytes()"])
            elif k == 2:
                text += ".filter(|w| *w %s %s)" % (self.r.pick([">", "<", "!="]), c)
            elif k == 3:
                text += ".filter(|&w| w & 1 == 0)"
            elif k == 4:
                text += ".enumerate().map(|(i, w)| w.wrapping_add(i as %s))" % ty.name
                ends = False
            elif k == 5:
                other, length, _ = self.it_source()
                text += ".zip(%s).map(|(a, b)| a ^ b)" % other
                count, ends = min(count, length), False
            elif k == 6 and ends:
                text += ".rev()"
            elif k == 7:
                by = self.r.between(0, 4)
                text += ".skip(%d)" % by
                count, ends = max(count - by, 0), False
            elif k == 8:
                by = self.r.between(0, 6)
                text += ".take(%d)" % by
                count, ends = min(count, by), False
            elif k == 9:
                text += ".step_by(%d)" % self.r.between(1, 3)
                ends = False
            elif k == 10 and count <= 12:
                other, length, both = self.it_source()
                text += ".chain(%s)" % other
                count, ends = count + length, ends and both
            elif k == 11:
                text += ".%s(|w| *w %s %s)" % (self.r.pick(["take_while", "skip_while"]), self.r.pick(["<", ">=", "!="]), c)
                ends = False
            elif k == 12:
                text += ".scan(%s, |st, w| { *st = st.wrapping_add(w); Some(*st) })" % c
                ends = False
            elif k == 13 and count <= 8:
                text += ".flat_map(|w| [w, w.wrapping_add(1)])"
                count, ends = count * 2, False
            elif k == 14:
                text += ".%s" % self.r.pick(["filter_map(|w| w.checked_add(%s))" % c, "map_while(|w| w.checked_sub(%s))" % c])
                ends = False
            elif k == 15:
                by = self.r.between(0, 9)
                text += ".cycle().take(%d)" % by
                count, ends = by, False
            else:
                text += ".fuse()"
        return text, count, ends

    def it_chain(self):
        ty, n, xs = self.it
        text, count, ends = self.it_adaptors(*self.it_source())
        k = self.r.below(20)
        c = self.x(ty, 1)
        opt = OptT(ty)
        if k < 3:
            if self.r.chance(30):
                text += ".inspect(|w| { %s })" % self.tx(ty, "(*w)")
            with self.loop("for", count):
                self.e("for w in %s { %s }" % (text, self.tx(ty, "w")))
        elif k == 3:
            self.trx(ty, "%s.fold(%s, |acc, w| acc.wrapping_mul(31).wrapping_add(w))" % (text, c))
        elif k == 4:
            self.e("t(%d, %s.map(|w| (w as u64) & 0xff).sum::<u64>());" % (self.tag(), text))
        elif k == 5 and count <= 18:
            self.trx(ty, "%s.map(|w| w & 7).sum::<%s>()" % (text, ty.name))
        elif k == 6:
            self.e("t(%d, %s.count() as u64);" % (self.tag(), text))
        elif k == 7:
            self.trx(opt, "%s.last()" % text)
        elif k == 8:
            self.trx(opt, "%s.nth(%d)" % (text, self.r.between(0, 6)))
        elif k == 9:
            self.trx(opt, "%s.%s()" % (text, self.r.pick(["min", "max"])))
        elif k == 10:
            self.trx(opt, "%s.%s(|w| *w & %s)" % (text, self.r.pick(["min_by_key", "max_by_key"]), self.lit(ty, 7)))
        elif k == 11:
            self.e("t(%d, %s.position(|w| w %s %s).map_or(99, |i| i) as u64);" % (self.tag(), text, self.r.pick(["==", ">", "<"]), c))
        elif k == 12:
            self.e("t(%d, %s.%s(|w| w %s %s) as u64);" % (self.tag(), text, self.r.pick(["any", "all"]), self.r.pick(["==", ">", "<"]), c))
        elif k == 13:
            self.trx(opt, "%s.find(|w| *w %s %s)" % (text, self.r.pick([">", "<", "!="]), c))
        elif k == 14 and self.on("vecs"):
            v = self.name()
            self.e("let %s: Vec<%s> = %s.collect();" % (v, ty.name, text))
            self.e("t(%d, %s.len() as u64);" % (self.tag(), v))
            with self.loop("for", count):
                self.e("for w in %s.iter().rev() { %s }" % (v, self.tx(ty, "(*w)")))
        elif k == 15:
            self.trx(opt, "%s.try_fold(%s, |acc: %s, w| acc.checked_add(w))" % (text, self.lit(ty, 0), ty.name))
        elif k == 16:
            self.trx(opt, "%s.reduce(|a, b| a ^ b.rotate_left(1))" % text)
        elif k == 17 and self.on("vecs"):
            self.e("{ let (yes, no): (Vec<%s>, Vec<%s>) = %s.partition(|w| *w > %s); t(%d, (yes.len() * 100 + no.len()) as u64); }" % (ty.name, ty.name, text, c, self.tag()))
        elif k == 18:
            self.trx(opt, "%s.max_by(|a, b| (a & %s).cmp(&(b & %s)))" % (text, self.lit(ty, 15), self.lit(ty, 15)))
        else:
            self.trx(ty, "%s.fold(%s, |acc, w| acc ^ w)" % (text, c))

    def it_peekable(self):
        ty, n, xs = self.it
        text, count, _ = self.it_adaptors(*self.it_source())
        it = self.name("it")
        self.e("let mut %s = %s.peekable();" % (it, text))
        with self.loop("while", count), self.blk("while let Some(w) = %s.next() {" % it, flush=False):
            self.e("if let Some(next) = %s.peek() { t(%d, (*next > w) as u64); }" % (it, self.tag()))
            self.e("if %s.next_if(|next| *next == w || *next & 1 == 1).is_some() { t(%d, 9); }" % (it, self.tag()))
            self.e(self.tx(ty, "w"))

    def it_custom(self):
        """An iterator of the program's own, under the library's adaptors."""
        ty, n, xs = self.it
        name = self.u("Countdown")
        self.top(
            """
            #[derive(Clone)]
            struct $name {
                left: u8,
                value: $T,
            }
            impl Iterator for $name {
                type Item = $T;
                fn next(&mut self) -> Option<$T> {
                    if self.left == 0 {
                        None
                    } else {
                        self.left -= 1;
                        self.value = self.value.wrapping_mul(5).wrapping_add(1);
                        Some(self.value)
                    }
                }
            }
            """,
            name=name,
            T=ty.name,
        )
        make = lambda: "%s { left: %d, value: %s }" % (name, self.r.between(0, 7), self.x(ty, 1))
        for _ in range(self.r.between(1, 3)):
            k = self.r.below(6)
            if k == 0:
                with self.loop("for", 7):
                    self.e("for w in (%s) { %s }" % (make(), self.tx(ty, "w")))
            elif k == 1:
                text, _, _ = self.it_adaptors("(%s)" % make(), 7, False)
                self.trx(ty, "%s.fold(%s, |acc, w| acc.wrapping_mul(31) ^ w)" % (text, self.lit(ty, 0)))
            elif k == 2:
                c = self.name("it")
                self.e("let mut %s = %s;" % (c, make()))
                self.trx(ty, "%s.by_ref().take(%d).fold(%s, |acc, w| acc ^ w)" % (c, self.r.between(0, 4), self.lit(ty, 0)))
                self.trx(OptT(ty), "%s.next()" % c)
                self.e("t(%d, %s.count() as u64);" % (self.tag(), c))
            elif k == 3:
                self.e("t(%d, (%s).zip(0u8..).map(|(w, i)| (w as u64 & 0xff) + i as u64).sum::<u64>());" % (self.tag(), make()))
            elif k == 4:
                # `zip` asks its first iterator before its second, so the first can lose one more value.
                a, b = self.name("it"), self.name("it")
                self.e("let mut %s = %s;" % (a, make()))
                self.e("let mut %s = %s[..%d].iter();" % (b, xs, self.r.between(0, min(n, 3))))
                self.e("t(%d, %s.by_ref().zip(%s.by_ref()).count() as u64);" % (self.tag(), a, b))
                self.trx(OptT(ty), "%s.next()" % a)
                self.e("t(%d, %s.next().is_some() as u64);" % (self.tag(), b))
            else:
                self.trx(OptT(ty), "(%s).%s" % (make(), self.r.pick(["last()", "nth(2)", "max()", "skip(1).step_by(2).last()", "min_by_key(|w| *w & %s)" % self.lit(ty, 3)])))

    def it_traced(self):
        """Closures that print, where the order of their calls is fixed."""
        ty, n, xs = self.it
        c = self.x(ty, 1)
        text = "%s.iter()" % xs
        if self.r.chance(30):
            text += ".rev()"
        text += ".map(|w| { %s w.wrapping_add(%s) })" % (self.tx(ty, "(*w)"), c)
        k = self.r.below(5)
        if k == 0:
            text += ".filter(|w| { t(%d, 1); *w %s %s })" % (self.tag(), self.r.pick([">", "<"]), self.x(ty, 1))
        elif k == 1:
            text += ".take(%d)" % self.r.between(0, n)
        elif k == 2:
            text += ".take_while(|w| { t(%d, 2); *w != %s })" % (self.tag(), self.x(ty, 1))
        elif k == 3:
            text += ".chain(%s.iter().map(|w| { t(%d, 3); *w }))" % (xs, self.tag())
        self.cost += 4 * n * self.mult
        end = self.r.below(5)
        if end == 0:
            self.trx(ty, "%s.fold(%s, |acc, w| acc ^ w)" % (text, self.lit(ty, 0)))
        elif end == 1:
            self.trx(OptT(ty), "%s.find(|w| *w %s %s)" % (text, self.r.pick([">", "<"]), self.x(ty, 1)))
        elif end == 2:
            self.e("t(%d, %s.any(|w| w & 1 == 1) as u64);" % (self.tag(), text))
        elif end == 3:
            self.e("%s.for_each(|w| { %s });" % (text, self.tx(ty, "w")))
        else:
            self.e("for w in %s { %s }" % (text, self.tx(ty, "w")))

    def it_ranges(self):
        ty = self.r.pick([U8, I8, U16, I16, U32, I32, USIZE])
        low = self.r.between(0, 20)
        high = low + self.r.between(0, 9)
        r = self.name("r")
        self.e("let %s = %s..%s;" % (r, self.lit(ty, low), self.lit(ty, high)))
        self.e("t(%d, %s.len() as u64 * 1000 + %s.start as u64 * 10 + %s.is_empty() as u64);" % (self.tag(), r, r, r))
        self.e("t(%d, %s.contains(&%s) as u64 + ((%s.clone().rev().step_by(2).count() as u64) << 4));" % (self.tag(), r, P(self.value(ty, 1)), r))
        self.e("t(%d, %s.clone().map(|w| w as u64).sum::<u64>());" % (self.tag(), r))
        self.trx(OptT(ty), "(%s..=%s).nth(%d)" % (self.lit(ty, low), self.lit(ty, high), self.r.between(0, 10)))
        if self.on("chars"):
            self.e("t(%d, ('a'..='%s').rev().map(|c| c as u64).fold(0, |a, c| a * 3 + c));" % (self.tag(), self.r.pick("cdefg")))
            self.e("t(%d, (b'a'..=b'z').step_by(%d).map(|b| b as char).filter(|c| c.is_ascii_lowercase()).count() as u64);" % (self.tag(), self.r.between(1, 9)))

    def it_compare(self):
        ty, n, xs = self.it
        a, _, _ = self.it_adaptors(*self.it_source())
        b, _, _ = self.it_source()
        self.e("t(%d, %s.%s(%s) as u64);" % (self.tag(), a, self.r.pick(["eq", "ne", "lt", "ge"]), b))
        self.e("t(%d, %s.cmp(%s) as i8 as u64);" % (self.tag(), self.it_source()[0], self.it_source()[0]))

    # `Vec`. The generator follows the vector's length, so every index and range is in bounds.

    @forked
    def th_vecs(self):
        ty = self.ity()
        v = self.name("v")
        length = self.r.between(0, 5)
        k = self.r.below(5)
        if k == 0:
            self.e("let mut %s: Vec<%s> = Vec::new();" % (v, ty.name))
            length = 0
        elif k == 1:
            self.e("let mut %s: Vec<%s> = vec![%s; %d];" % (v, ty.name, self.x(ty, 1), length))
        elif k == 2:
            self.e("let mut %s: Vec<%s> = Vec::with_capacity(%d);" % (v, ty.name, self.r.between(0, 9)))
            length = 0
        else:
            self.e("let mut %s: Vec<%s> = vec![%s];" % (v, ty.name, ", ".join(self.x(ty, 1) for _ in range(length))))
        opt = OptT(ty)
        c = lambda: self.x(ty, 1)
        at = lambda bound: self.r.below(bound)
        for _ in range(self.r.between(5, 12)):
            k = self.r.below(34)
            if k < 4 and length < 12:
                self.e("%s.push(%s);" % (v, c()))
                length += 1
            elif k == 4:
                self.trx(opt, "%s.pop()" % v)
                length = max(length - 1, 0)
            elif k == 5 and length < 12:
                self.e("%s.insert(%d, %s);" % (v, at(length + 1), c()))
                length += 1
            elif k == 6 and length:
                self.trx(ty, "%s.%s(%d)" % (v, self.r.pick(["remove", "swap_remove"]), at(length)))
                length -= 1
            elif k == 7 and length:
                self.e("%s[%d] %s %s;" % (v, at(length), self.r.pick(["=", "^=", "|="]), c()))
            elif k == 8 and length:
                self.e("%s.swap(%d, %d);" % (v, at(length), at(length)))
            elif k == 9 and length:
                self.trx(ty, "%s[%d]" % (v, at(length)))
            elif k == 10:
                self.e("%s.%s(%d);" % (v, self.r.pick(["rotate_left", "rotate_right"]), at(length + 1)))
            elif k == 11:
                by = self.r.between(0, 6)
                self.e("%s.truncate(%d);" % (v, by))
                length = min(length, by)
            elif k == 12 and length < 10:
                self.e("%s.extend_from_slice(&[%s, %s]);" % (v, c(), c()))
                length += 2
            elif k == 13 and length < 10:
                self.e("{ let mut other = vec![%s]; %s.append(&mut other); t(%d, other.len() as u64); }" % (c(), v, self.tag()))
                length += 1
            elif k == 14:
                self.e("%s.%s;" % (v, self.r.pick(["reverse()", "sort()", "sort_unstable()", "sort_by(|a, b| b.cmp(a))"])))
            elif k == 15:
                by = at(length + 1)
                self.e("{ let tail = %s.split_off(%d); t(%d, tail.len() as u64); for w in tail { %s } }" % (v, by, self.tag(), self.tx(ty, "w")))
                self.cost += (length - by) * self.mult
                length = by
            elif k == 16:
                low = at(length + 1)
                high = self.r.between(low, length)
                self.e("{ let cut: Vec<%s> = %s.drain(%d..%d).collect(); for w in cut.iter() { %s } }" % (ty.name, v, low, high, self.tx(ty, "(*w)")))
                self.cost += (high - low) * self.mult
                length -= high - low
            elif k == 17:
                length = self.r.between(0, 8)
                self.e("%s.resize(%d, %s);" % (v, length, c()))
            elif k == 18:
                self.e("t(%d, (%s.len() as u64) << 1 | %s.is_empty() as u64);" % (self.tag(), v, v))
            elif k == 19:
                call = self.r.pick(["first()", "last()", "get(%d)" % at(length + 2), "iter().max()", "iter().rev().nth(1)"])
                self.e("match %s.%s { Some(w) => { %s } None => { t(%d, 0); } }" % (v, call, self.tx(ty, "(*w)"), self.tag()))
            elif k == 20:
                self.e("t(%d, %s.contains(&%s) as u64 | (%s.iter().position(|w| *w == %s).map_or(99, |i| i) as u64) << 1);" % (self.tag(), v, P(self.value(ty, 1)), v, c()))
            elif k == 21:
                self.e("{ let mut kept = %s.clone(); kept.retain(|w| *w %s %s); t(%d, kept.len() as u64); t(%d, (kept <= %s) as u64); }" % (v, self.r.pick([">", "<", "!="]), c(), self.tag(), self.tag(), v))
            elif k == 22:
                self.e("{ let mut once = %s.clone(); once.sort(); once.dedup(); t(%d, once.len() as u64); }" % (v, self.tag()))
            elif k == 23 and length:
                self.e("%s.push(%s[%d]);" % (v, v, at(length)))
                length += 1
            elif k == 24:
                self.e("%s.push(%s.len() as %s);" % (v, v, ty.name))
                length += 1
            elif k == 25:
                self.e("for w in %s.iter_mut() { *w = w.wrapping_mul(%s); }" % (v, self.lit(ty, 3)))
            elif k == 26:
                self.e("for (i, w) in %s.iter_mut().enumerate() { *w ^= i as %s; }" % (v, ty.name))
            elif k == 27:
                self.e("if let Some(w) = %s.%s { *w = %s; }" % (v, self.r.pick(["last_mut()", "first_mut()", "get_mut(%d)" % at(length + 2)]), c()))
            elif k == 28 and length >= 2:
                low = at(length - 1)
                high = self.r.between(low + 1, length)
                self.e("{ let s = &%s[%d..%d]; t(%d, s.len() as u64); %s }" % (v, low, high, self.tag(), self.tx(ty, "s[%d]" % at(high - low))))
            elif k == 29:
                self.e("{ let taken = std::mem::take(&mut %s); t(%d, taken.len() as u64); %s = taken.into_iter().rev().collect(); }" % (v, self.tag(), v))
            elif k == 30:
                self.e("{ let nested = vec![%s.clone(), vec![%s], Vec::new()]; t(%d, nested.concat().len() as u64 + nested[1][0] as u64 %% 7); }" % (v, c(), self.tag()))
            elif k == 31 and length < 10:
                count = self.r.between(0, 3)
                self.e("%s.extend((0u8..%d).map(|i| %s.wrapping_add(i as %s)));" % (v, count, P(self.value(ty, 1)), ty.name))
                length += count
            elif k == 32:
                self.e("%s.clear();" % v)
                length = 0
            else:
                self.e("t(%d, %s.windows(2).filter(|w| w[0] <= w[1]).count() as u64 + %s.chunks(3).count() as u64 * 100);" % (self.tag(), v, v))
        k = self.r.below(3)
        with self.loop("for", length):
            if k == 0:
                self.e("for w in &%s { %s }" % (v, self.tx(ty, "(*w)")))
            elif k == 1:
                self.e("while let Some(w) = %s.pop() { %s }" % (v, self.tx(ty, "w")))
            else:
                self.e("for w in %s { %s }" % (v, self.tx(ty, "w")))

    # Text.

    @forked
    def th_strings(self):
        self.p.text_trace = True
        s = self.name("s")
        self.str_name = s
        k = self.r.below(4)
        ty = self.ity()
        if k == 0:
            self.e("let mut %s = String::new();" % s)
        elif k == 1:
            self.e("let mut %s = String::from(\"%s\");" % (s, self.r.pick(WORDS)))
        elif k == 2:
            self.e("let mut %s = format!(\"{}%s{}\", %s, %s);" % (s, self.r.pick(["-", ",", " ", ":", ""]), self.x(ty, 1), self.x(self.ity(), 1)))
        else:
            self.e("let mut %s = %s.to_string();" % (s, P(self.value(ty, 1))))
        self.several([self.st_grow, self.st_grow, self.st_query, self.st_query, self.st_pieces, self.st_parse, self.st_chars, self.st_function], 4, 9)
        self.e("ts(%d, &%s);" % (self.tag(), s))

    def st_grow(self):
        s = self.str_name
        k = self.r.below(10)
        if k == 0:
            self.e("%s.push(%s);" % (s, self.r.pick(["'a'", "'Z'", "'7'", "' '", "'_'", "'\\u{e9}'", "','"])))
        elif k == 1:
            self.e("%s.push_str(\"%s\");" % (s, self.r.pick(WORDS)))
        elif k == 2:
            self.e("%s += \"%s\";" % (s, self.r.pick(WORDS)))
        elif k == 3:
            self.e("%s += &%s.to_string();" % (s, P(self.value(self.ity(), 1))))
        elif k == 4:
            self.e("%s.insert(0, '%s');" % (s, self.r.pick("qQ9 ")))
        elif k == 5:
            self.e("%s.insert_str(0, \"%s\");" % (s, self.r.pick(WORDS)))
        elif k == 6:
            self.e("t(%d, %s.pop().map_or(0, |c| c as u64));" % (self.tag(), s))
        elif k == 7:
            self.e("{ let at = %d; if %s.is_char_boundary(at) { %s.truncate(at); } }" % (self.r.between(0, 9), s, s))
        elif k == 8:
            self.e("if !%s.is_empty() { t(%d, %s.remove(0) as u64); }" % (s, self.tag(), s))
        else:
            self.e("%s = %s.%s;" % (s, s, self.r.pick(["to_ascii_uppercase()", "to_ascii_lowercase()", "replace(\"a\", \"bb\")", "trim().to_string()", "repeat(2)", "chars().rev().collect::<String>()", "to_uppercase()"])))
            self.e("if %s.len() > 40 { %s.clear(); }" % (s, s))

    def st_query(self):
        s = self.str_name
        k = self.r.below(9)
        word = self.r.pick(WORDS)
        if k == 0:
            self.e("t(%d, (%s.len() as u64) << 8 | %s.chars().count() as u64);" % (self.tag(), s, s))
        elif k == 1:
            self.e("t(%d, %s.contains(\"%s\") as u64 | (%s.starts_with('%s') as u64) << 1 | (%s.ends_with(\"%s\") as u64) << 2);" % (self.tag(), s, word, s, self.r.pick("aqZ4-"), s, self.r.pick(WORDS)))
        elif k == 2:
            self.e("t(%d, %s.find('%s').map_or(999, |i| i) as u64 * 1000 + %s.rfind(\"%s\").map_or(999, |i| i) as u64);" % (self.tag(), s, self.r.pick("a,k _"), s, word))
        elif k == 3:
            self.e("t(%d, %s.bytes().map(|b| b as u64).sum::<u64>());" % (self.tag(), s))
        elif k == 4:
            self.e("ts(%d, %s.get(%d..%d).unwrap_or(\"?\"));" % (self.tag(), s, self.r.between(0, 3), self.r.between(3, 8)))
        elif k == 5:
            self.e("t(%d, (%s.as_str() < \"%s\") as u64 | ((%s == \"%s\") as u64) << 1 | ((%s.cmp(&String::from(\"%s\")) as i8 as u8 as u64) << 8));" % (self.tag(), s, word, s, word, s, self.r.pick(WORDS)))
        elif k == 6:
            self.e("t(%d, %s.chars().filter(|c| c.is_ascii_digit()).count() as u64 + %s.chars().filter(|c| c.is_alphabetic()).count() as u64 * 100);" % (self.tag(), s, s))
        elif k == 7:
            self.e("t(%d, %s.eq_ignore_ascii_case(\"%s\") as u64 + %s.trim_start().len() as u64 * 2);" % (self.tag(), s, word, s))
        else:
            self.e("ts(%d, &%s.char_indices().filter(|(i, _)| i %% 2 == 0).map(|(_, c)| c).collect::<String>());" % (self.tag(), s))

    def st_pieces(self):
        s = self.str_name
        k = self.r.below(4)
        self.cost += 6 * self.mult
        if k == 0:
            self.e("for part in %s.split(',') { ts(%d, part); }" % (s, self.tag()))
        elif k == 1:
            self.e("t(%d, %s.split_whitespace().map(|w| w.len() as u64).fold(0u64, |a, n| a.wrapping_mul(10).wrapping_add(n)));" % (self.tag(), s))
        elif k == 2:
            self.e("if let Some((head, tail)) = %s.split_once('%s') { ts(%d, head); ts(%d, tail); } else { t(%d, 0); }" % (s, self.r.pick(",-_ :"), self.tag(), self.tag(), self.tag()))
        else:
            self.e("ts(%d, &%s.split('%s').rev().collect::<Vec<&str>>().join(\"+\"));" % (self.tag(), s, self.r.pick(",-_ ")) if self.on("vecs") else "t(%d, %s.split('-').count() as u64);" % (self.tag(), s))

    def st_parse(self):
        ty = self.ity()
        k = self.r.below(5)
        show = "{ Ok(w) => { %s } Err(_) => { t(%d, 77); } }" % (self.tx(ty, "w"), self.tag())
        if k == 0:
            text = self.r.pick(["42", "-7", "+5", "", "abc", "256", " 1", "0x10", "007", "-0", "127", "128", "-129", "65536", "4294967296", "1_0", "9999999999999999999999999999999999999999"])
            self.e("match \"%s\".parse::<%s>() %s" % (text, ty.name, show))
        elif k == 1:
            self.e("match %s.to_string().parse::<%s>() %s" % (P(self.value(ty, 1)), ty.name, show))
        elif k == 2:
            other = self.ity()
            self.e("match format!(\"{}\", %s).parse::<%s>() %s" % (self.x(other, 1), ty.name, show))
        elif k == 3:
            text, radix = self.r.pick([("ff", 16), ("-zz", 36), ("101", 2), ("777", 8), ("G", 16), ("7f", 16), ("-80", 16), ("", 10)])
            self.e("match %s::from_str_radix(\"%s\", %d) %s" % (ty.name, text, radix, show))
        else:
            self.e("t(%d, \"%s\".parse::<bool>().map_or(2, |b| b as u64) + \"%s\".parse::<char>().map_or(0, |c| c as u64) * 4);" % (self.tag(), self.r.pick(["true", "false", "True", ""]), self.r.pick(["x", "xy", "", "7"])))

    def st_chars(self):
        s = self.str_name
        k = self.r.below(4)
        if k == 0:
            self.cost += 20 * self.mult
            self.e("for c in %s.chars().take(20) { t(%d, c as u64); }" % (s, self.tag()))
        elif k == 1:
            self.e("t(%d, %s.chars().nth(%d).map_or(0, |c| c as u64) + %s.chars().last().map_or(0, |c| c.len_utf8() as u64) * 1000000);" % (self.tag(), s, self.r.between(0, 6), s))
        elif k == 2:
            self.e("t(%d, %s.chars().filter_map(|c| c.to_digit(%d)).fold(0u64, |a, d| a.wrapping_mul(10).wrapping_add(d as u64)));" % (self.tag(), s, self.r.pick([10, 16, 36])))
        else:
            self.e("t(%d, String::from_utf8(vec![%s]).map_or(99, |text| text.len() as u64) + std::str::from_utf8(&[%s]).is_err() as u64 * 1000);" % (self.tag(), self.r.pick(["104, 105", "0xff, 104", "0xc3, 0xa9", "0xc3"]), self.r.pick(["0xff, 0xfe", "97", "0xe2, 0x82, 0xac", "0xe2, 0x82"])))

    def st_function(self):
        s = self.str_name
        name = self.u("first_word")
        self.top(
            """
            fn $name(text: &str) -> &str {
                match text.find(' ') {
                    Some(at) => &text[..at],
                    None => text,
                }
            }
            """,
            name=name,
        )
        self.e("ts(%d, %s(&%s));" % (self.tag(), name, s))
        self.e("ts(%d, %s(\"%s %s\"));" % (self.tag(), name, self.r.pick(WORDS), self.r.pick(WORDS)))

    # `Box`.

    @forked
    def th_boxes(self):
        self.several([self.bx_value, self.bx_parts, self.bx_calls, self.bx_slice, self.bx_option], 2, 4)

    def bx_value(self):
        ty = self.ity()
        b, bb = self.name("b"), self.name("b")
        self.e("let mut %s: Box<%s> = Box::new(%s);" % (b, ty.name, self.x(ty)))
        self.e("*%s = (*%s).wrapping_add(%s);" % (b, b, self.x(ty, 1)))
        self.e("*%s ^= %s;" % (b, self.x(ty, 1)))
        self.trx(ty, "%s.rotate_left(3)" % b)
        self.e("let %s: Box<Box<%s>> = Box::new(%s.clone());" % (bb, ty.name, b))
        self.e("t(%d, (**%s == *%s) as u64 | ((%s < Box::new(%s)) as u64) << 1);" % (self.tag(), bb, b, b, self.x(ty, 1)))
        self.e("let moved: %s = *%s;" % (ty.name, b))
        self.trx(ty, "moved.wrapping_sub(**%s)" % bb)

    def bx_parts(self):
        a, b = self.ity(), self.ity()
        bx = self.name("b")
        self.e("let mut %s: Box<(%s, [%s; 2])> = Box::new((%s, [%s, %s]));" % (bx, a.name, b.name, self.x(a), self.x(b, 1), self.x(b, 1)))
        self.e("%s.0 = %s.0.wrapping_mul(%s);" % (bx, bx, self.lit(a, 3)))
        self.e("%s.1[%s] = %s;" % (bx, self.index(2).c, self.x(b, 1)))
        self.e("{ let inner = &mut *%s; inner.1.swap(0, 1); }" % bx)
        self.e("let (first, rest) = *%s;" % bx)
        self.e("%s %s %s" % (self.tx(a, "first"), self.tx(b, "rest[0]"), self.tx(b, "rest[1]")))

    def bx_calls(self):
        ty = self.ity()
        n = dict((x, self.u(x)) for x in ["open", "peek", "grow"])
        self.top(
            """
            fn $open(b: Box<$T>) -> $T {
                *b
            }
            fn $peek(b: &Box<$T>) -> $T {
                b.wrapping_add(**b)
            }
            fn $grow(mut b: Box<$T>, by: $T) -> Box<$T> {
                *b = b.wrapping_mul(by);
                b
            }
            """,
            T=ty.name,
            **n,
        )
        b = self.name("b")
        self.e("let %s = %s(Box::new(%s), %s);" % (b, n["grow"], self.x(ty), self.x(ty, 1)))
        self.trx(ty, "%s(&%s)" % (n["peek"], b))
        self.trx(ty, "%s(%s(%s, %s))" % (n["open"], n["grow"], b, self.x(ty, 1)))

    def bx_slice(self):
        ty = self.ity()
        n = self.r.between(1, 5)
        b = self.name("b")
        self.e("let mut %s: Box<[%s]> = Box::new([%s]);" % (b, ty.name, ", ".join(self.x(ty, 1) for _ in range(n))))
        self.e("%s[%d] = %s;" % (b, self.r.below(n), self.x(ty, 1)))
        self.e("%s.reverse();" % b)
        self.e("t(%d, %s.len() as u64);" % (self.tag(), b))
        with self.loop("for", n):
            self.e("for w in %s.iter() { %s }" % (b, self.tx(ty, "(*w)")))

    def bx_option(self):
        ty = self.ity()
        o = self.name("o")
        self.e("let mut %s: Option<Box<%s>> = %s;" % (o, ty.name, self.r.pick(["Some(Box::new(%s))" % self.x(ty), "None"])))
        self.e("if let Some(b) = %s.as_mut() { **b = b.wrapping_add(%s); }" % (o, self.x(ty, 1)))
        self.e("t(%d, %s.as_deref().map_or(0, |w| %s));" % (self.tag(), o, self.fold(ty, "(*w)")))
        self.e("match %s.take() { Some(b) => { %s } None => { t(%d, 0); } }" % (o, self.tx(ty, "(*b)"), self.tag()))
        self.e("t(%d, %s.is_none() as u64);" % (self.tag(), o))

    # `VecDeque`.

    @forked
    def th_deques(self):
        ty = self.ity()
        d = self.name("d")
        self.e("let mut %s: std::collections::VecDeque<%s> = std::collections::VecDeque::new();" % (d, ty.name))
        length = 0
        opt = OptT(ty)
        for _ in range(self.r.between(5, 12)):
            k = self.r.below(16)
            if k < 5 and length < 10:
                self.e("%s.%s(%s);" % (d, self.r.pick(["push_back", "push_front"]), self.x(ty, 1)))
                length += 1
            elif k < 7:
                self.trx(opt, "%s.%s()" % (d, self.r.pick(["pop_front", "pop_back"])))
                length = max(length - 1, 0)
            elif k == 7:
                self.e("match %s.%s { Some(w) => { %s } None => { t(%d, 0); } }" % (d, self.r.pick(["front()", "back()", "get(%d)" % self.r.below(length + 2)]), self.tx(ty, "(*w)"), self.tag()))
            elif k == 8 and length:
                self.e("%s[%d] = %s;" % (d, self.r.below(length), self.x(ty, 1)))
            elif k == 9:
                self.e("%s.%s(%d);" % (d, self.r.pick(["rotate_left", "rotate_right"]), self.r.below(length + 1)))
            elif k == 10 and length < 10:
                self.e("%s.insert(%d, %s);" % (d, self.r.below(length + 1), self.x(ty, 1)))
                length += 1
            elif k == 11:
                # An index past the end removes nothing.
                at = self.r.below(length + 2)
                self.trx(opt, "%s.remove(%d)" % (d, at))
                if at < length:
                    length -= 1
            elif k == 12 and length:
                self.e("%s.swap(%d, %d);" % (d, self.r.below(length), self.r.below(length)))
            elif k == 13:
                self.e("t(%d, %s.len() as u64 * 2 + %s.contains(&%s) as u64);" % (self.tag(), d, d, P(self.value(ty, 1))))
            elif k == 14 and length < 9:
                self.e("%s.extend([%s, %s]);" % (d, self.x(ty, 1), self.x(ty, 1)))
                length += 2
            else:
                self.e("%s.make_contiguous().sort();" % d)
        with self.loop("for", length + 1):
            self.e("for w in %s.iter().rev() { %s }" % (d, self.tx(ty, "(*w)")))
            self.e("for w in %s { %s }" % (d, self.tx(ty, "w")))

    # `BTreeMap` and `BTreeSet`.

    @forked
    def th_btrees(self):
        key, value = self.r.pick([U8, I16, U32, I64] + ([CHAR] if self.on("chars") else [])), self.ity()
        m = self.name("m")
        self.e("let mut %s: std::collections::BTreeMap<%s, %s> = std::collections::BTreeMap::new();" % (m, key.name, value.name))
        pool = [self.x(key, 1) for _ in range(3)] + ([self.lit(key, v) for v in (0, 1, 2, 3, 100)] if key != CHAR else ["'a'", "'b'", "'z'"])
        k_ = lambda: self.r.pick(pool)
        v_ = lambda: self.x(value, 1)
        opt = OptT(value)
        kcode = lambda code: "(%s as u64)" % code
        size = 0
        for _ in range(self.r.between(5, 12)):
            k = self.r.below(15)
            if k < 4:
                self.trx(opt, "%s.insert(%s, %s)" % (m, k_(), v_()))
                size += 1
            elif k == 4:
                self.trx(opt, "%s.remove(&%s)" % (m, k_()))
            elif k == 5:
                self.trx(opt, "%s.get(&%s).copied()" % (m, k_()))
            elif k == 6:
                self.e("t(%d, %s.len() as u64 * 2 + %s.contains_key(&%s) as u64);" % (self.tag(), m, m, k_()))
            elif k == 7:
                self.e("{ let slot = %s.entry(%s).or_insert(%s); *slot = slot.wrapping_add(%s); }" % (m, k_(), v_(), v_()))
                size += 1
            elif k == 8:
                self.e("if let Some(w) = %s.get_mut(&%s) { *w = w.wrapping_mul(%s); }" % (m, k_(), self.lit(value, 3)))
            elif k == 9:
                self.e("match %s.%s { Some((k, w)) => { t(%d, %s); %s } None => { t(%d, 0); } }" % (m, self.r.pick(["first_key_value()", "last_key_value()", "iter().next_back()", "iter().nth(1)"]), self.tag(), kcode("*k"), self.tx(value, "(*w)"), self.tag()))
            elif k == 10:
                self.trx(opt, "%s.pop_first().map(|(_, w)| w)" % m)
            elif k == 11 and key != CHAR:
                low, high = sorted([self.r.between(0, 50), self.r.between(0, 200)])
                high = min(high, key.hi)
                self.e("t(%d, %s.range(%s..%s).count() as u64);" % (self.tag(), m, self.lit(key, low), self.lit(key, max(high, low))))
            elif k == 12:
                self.e("%s.retain(|k, _| %s & 1 == 0);" % (m, kcode("*k")))
            elif k == 13:
                self.e("for w in %s.values_mut() { *w = !*w; }" % m)
            else:
                self.e("*%s.entry(%s).or_default() ^= %s;" % (m, k_(), v_()))
                size += 1
        with self.loop("for", min(size, 8) + 1):
            self.e("for (k, w) in %s.iter() { t(%d, %s); %s }" % (m, self.tag(), kcode("*k"), self.tx(value, "(*w)")))
        if self.r.chance(60):
            a, b = self.name("a"), self.name("b")
            self.e("let %s: std::collections::BTreeSet<%s> = %s.keys().copied().collect();" % (a, key.name, m))
            self.e("let mut %s: std::collections::BTreeSet<%s> = [%s, %s].into_iter().collect();" % (b, key.name, k_(), k_()))
            self.e("t(%d, %s.insert(%s) as u64 | (%s.remove(&%s) as u64) << 1 | (%s.contains(&%s) as u64) << 2 | (%s.is_subset(&%s) as u64) << 3);" % (self.tag(), b, k_(), b, k_(), a, k_(), b, a))
            self.e("t(%d, %s.union(&%s).count() as u64 * 100 + %s.intersection(&%s).count() as u64 * 10 + %s.difference(&%s).count() as u64);" % (self.tag(), a, b, a, b, a, b))
            self.e("t(%d, %s.first().map_or(7, |k| %s) ^ %s.iter().rev().map(|k| %s).fold(0u64, |x, y| x.wrapping_mul(31).wrapping_add(y)));" % (self.tag(), b, kcode("*k"), a, kcode("*k")))

    # Cells and shared pointers.

    @forked
    def th_cells(self):
        self.several([self.ce_cell, self.ce_ref_cell, self.ce_rc, self.ce_shared, self.ce_weak], 2, 4)

    def ce_cell(self):
        ty = self.ity()
        c = self.name("c")
        self.e("let %s = std::cell::Cell::new(%s);" % (c, self.x(ty)))
        self.e("%s.set(%s.get().wrapping_add(%s));" % (c, c, self.x(ty, 1)))
        self.trx(ty, "%s.replace(%s)" % (c, self.x(ty, 1)))
        if self.on("closures"):
            f = self.name("f")
            self.e("let %s = |by: %s| %s.set(%s.get().wrapping_mul(3) ^ by);" % (f, ty.name, c, c))
            self.e("%s(%s);" % (f, self.x(ty, 1)))
            self.trx(ty, "%s.get()" % c)
            self.e("%s(%s);" % (f, self.x(ty, 1)))
        self.trx(ty, "%s.take()" % c)
        self.trx(ty, "%s.into_inner()" % c)

    def ce_ref_cell(self):
        """Each statement has one borrow, so no two overlap but where `try_borrow` is asked."""
        a, b = self.ity(), self.ity()
        r = self.name("r")
        self.e("let %s = std::cell::RefCell::new((%s, [%s; 2]));" % (r, self.x(a), self.x(b, 1)))
        for _ in range(self.r.between(2, 5)):
            k = self.r.below(7)
            if k == 0:
                self.e("%s.borrow_mut().0 = %s;" % (r, self.x(a, 1)))
            elif k == 1:
                self.e("{ let mut m = %s.borrow_mut(); m.1[%d] = m.1[%d].wrapping_add(%s); }" % (r, self.r.below(2), self.r.below(2), self.x(b, 1)))
            elif k == 2:
                self.e("{ let first = %s.borrow().0; %s }" % (r, self.tx(a, "first")))
            elif k == 3:
                self.e("{ let old = %s.replace((%s, [%s; 2])); %s }" % (r, self.x(a, 1), self.x(b, 1), self.tx(b, "old.1[1]")))
            elif k == 4:
                self.e("{ let held = %s.borrow(); t(%d, %s.try_borrow_mut().is_err() as u64 | (%s.try_borrow().is_ok() as u64) << 1); %s }" % (r, self.tag(), r, r, self.tx(a, "held.0")))
            elif k == 5:
                self.e("{ let held = %s.borrow_mut(); t(%d, %s.try_borrow().is_err() as u64); drop(held); t(%d, %s.try_borrow_mut().is_ok() as u64); }" % (r, self.tag(), r, self.tag(), r))
            else:
                self.e("{ let mut m = %s.borrow_mut(); let (x, ys) = &mut *m; *x = x.wrapping_add(%s); ys.swap(0, 1); }" % (r, self.cast_of(b, a, "ys[0]")))
        self.e("let (x, ys) = %s.into_inner();" % r)
        self.e("%s %s %s" % (self.tx(a, "x"), self.tx(b, "ys[0]"), self.tx(b, "ys[1]")))

    def ce_rc(self):
        ty = self.ity()
        a, b = self.name("rc"), self.name("rc")
        self.e("let mut %s = std::rc::Rc::new(%s);" % (a, self.x(ty)))
        self.e("let %s = std::rc::Rc::clone(&%s);" % (b, a))
        self.e("t(%d, std::rc::Rc::strong_count(&%s) as u64 * 10 + std::rc::Rc::ptr_eq(&%s, &%s) as u64);" % (self.tag(), a, a, b))
        self.e("t(%d, std::rc::Rc::get_mut(&mut %s).is_some() as u64 | (std::rc::Rc::ptr_eq(&%s, &std::rc::Rc::new(*%s)) as u64) << 1);" % (self.tag(), a, a, a))
        self.e("*std::rc::Rc::make_mut(&mut %s) ^= %s;" % (a, self.x(ty, 1)))
        self.e("%s %s" % (self.tx(ty, "(*%s)" % a), self.tx(ty, "(*%s)" % b)))
        self.e("drop(%s);" % b)
        self.e("t(%d, std::rc::Rc::strong_count(&%s) as u64);" % (self.tag(), a))
        self.e("match std::rc::Rc::try_unwrap(%s) { Ok(w) => { %s } Err(_) => { t(%d, 0); } }" % (a, self.tx(ty, "w"), self.tag()))

    def ce_shared(self):
        ty = self.ity()
        a, b = self.name("rc"), self.name("rc")
        self.e("let %s = std::rc::Rc::new(std::cell::RefCell::new(%s));" % (a, self.x(ty)))
        self.e("let %s = %s.clone();" % (b, a))
        self.e("*%s.borrow_mut() = %s;" % (b, self.x(ty, 1)))
        self.e("{ let now = *%s.borrow(); %s }" % (a, self.tx(ty, "now")))
        if self.on("closures"):
            f = self.name("f")
            self.e("let %s = { let inner = %s.clone(); move |by: %s| { let mut slot = inner.borrow_mut(); *slot = slot.wrapping_add(by); } };" % (f, a, ty.name))
            self.e("%s(%s);" % (f, self.x(ty, 1)))
            self.e("t(%d, std::rc::Rc::strong_count(&%s) as u64);" % (self.tag(), a))
            self.e("drop(%s);" % f)
        self.e("{ let now = *%s.borrow(); %s t(%d, std::rc::Rc::strong_count(&%s) as u64); }" % (b, self.tx(ty, "now"), self.tag(), a))

    def ce_weak(self):
        ty = self.ity()
        a, w = self.name("rc"), self.name("weak")
        self.e("let %s = std::rc::Rc::new(%s);" % (a, self.x(ty)))
        self.e("let %s = std::rc::Rc::downgrade(&%s);" % (w, a))
        self.e("t(%d, %s.upgrade().is_some() as u64 | (std::rc::Rc::weak_count(&%s) as u64) << 1 | (std::rc::Rc::strong_count(&%s) as u64) << 4);" % (self.tag(), w, a, a))
        self.e("if let Some(strong) = %s.upgrade() { %s t(%d, std::rc::Rc::strong_count(&strong) as u64); }" % (w, self.tx(ty, "(*strong)"), self.tag()))
        self.e("drop(%s);" % a)
        self.e("t(%d, %s.upgrade().is_none() as u64 | (%s.strong_count() as u64) << 1);" % (self.tag(), w, w))

    # Formatting.

    @forked
    def th_fmt(self):
        self.p.text_trace = True
        self.several([self.fm_int, self.fm_int, self.fm_int, self.fm_args, self.fm_other, self.fm_display, self.fm_write], 3, 7)

    def fm_int(self):
        ty = self.ity()
        spec = self.r.pick(["", ":5", ":<5", ":>7", ":^6", ":05", ":+", ":x", ":X", ":#x", ":#b", ":o", ":#010b", ":08x", ":*^9", ":-<6", ":#06x", ":+05", ":#o", ":<+4", ":>+8", ":b", ":3", ":#X"])
        self.e("ts(%d, &format!(\"[{%s}]\", %s));" % (self.tag(), spec, self.x(ty, 1)))

    def fm_args(self):
        a, b = self.ity(), self.ity()
        k = self.r.below(5)
        x, y = self.name(), self.name()
        self.e("let %s: %s = %s;" % (x, a.name, self.x(a, 1)))
        self.e("let %s: %s = %s;" % (y, b.name, self.x(b, 1)))
        if k == 0:
            self.e("ts(%d, &format!(\"{0} {1} {0} {{}}\", %s, %s));" % (self.tag(), x, y))
        elif k == 1:
            self.e("ts(%d, &format!(\"{%s}/{%s:>4}/{%s:x}\"));" % (self.tag(), x, y, x))
        elif k == 2:
            self.e("ts(%d, &format!(\"{:>width$}|{:<1$}|\", %s, %d, width = %d));" % (self.tag(), x, self.r.between(0, 9), self.r.between(0, 9)))
        elif k == 3:
            self.e("ts(%d, &format!(\"{first}-{second:03}-{first:+}\", second = %s, first = %s));" % (self.tag(), y, x))
        else:
            self.e("ts(%d, &(%s.to_string() + \"_\" + &%s.to_string()));" % (self.tag(), x, y))

    def fm_other(self):
        k = self.r.below(5)
        if k == 0:
            self.e("ts(%d, &format!(\"[{}] [{:6}] [{:<7}]\", %s, %s, %s));" % (self.tag(), self.x(BOOL, 1), self.x(BOOL, 1), self.x(BOOL, 1)))
        elif k == 1 and self.on("chars"):
            self.e("ts(%d, &format!(\"[{}] [{:3}] [{:>4}]\", %s, 'x', '\\u{e9}'));" % (self.tag(), self.r.pick(["'a'", "'Z'", "'9'"])))
        elif k == 2:
            self.e("ts(%d, &format!(\"[{:>8}] [{:.2}] [{:6.3}] [{:-^7}]\", \"%s\", \"%s\", \"%s\", \"%s\"));" % (self.tag(), self.r.pick(WORDS[:6]), self.r.pick(WORDS[:6]), self.r.pick(WORDS[:6]), self.r.pick(WORDS[:6])))
        elif k == 3:
            ty = self.ity()
            self.e("ts(%d, &format!(\"{} {} {}\", %s::MIN, %s::MAX, %s::BITS));" % (self.tag(), ty.name, ty.name, ty.name))
        else:
            self.e("ts(%d, &format!(\"{}{}{}\", (%s, %s).0, [%s; 2][1], %s));" % (self.tag(), self.x(U8, 1), self.x(I8, 1), self.x(I64, 1), self.x(U16, 1)))

    def fm_display(self):
        """A `Display` of the program's own, and what the flags of `{}` do to it."""
        a = self.ity()
        n = dict((x, self.u(x)) for x in ["Point", "Padded"])
        self.top(
            """
            struct $Point($T, u8);
            impl std::fmt::Display for $Point {
                fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                    if f.alternate() {
                        write!(f, "<{}|{}>", self.0, self.1)
                    } else {
                        write!(f, "({}, {})", self.0, self.1)
                    }
                }
            }
            struct $Padded(u8);
            impl std::fmt::Display for $Padded {
                fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                    let width = f.width().unwrap_or(0);
                    f.pad(if self.0 % 2 == 0 { "even" } else { "odd" })?;
                    write!(f, "{}", width)
                }
            }
            """,
            T=a.name,
            **n,
        )
        p = "%s(%s, %s)" % (n["Point"], self.x(a, 1), self.x(U8, 1))
        k = self.r.below(4)
        if k == 0:
            self.e("ts(%d, &format!(\"{} {:#} {:>12}\", %s, %s, %s));" % (self.tag(), p, p, p))
        elif k == 1:
            self.e("ts(%d, &%s.to_string());" % (self.tag(), p))
        elif k == 2:
            self.e("ts(%d, &format!(\"[{}] [{:>7}] [{:<6}] [{:*^8}]\", %s(%s), %s(1), %s(2), %s(3)));" % (self.tag(), n["Padded"], self.x(U8, 1), n["Padded"], n["Padded"], n["Padded"]))
        else:
            self.e("ts(%d, &format!(\"{}\", [%s, %s].iter().map(|p| p.to_string()).collect::<String>()));" % (self.tag(), p, p))

    def fm_write(self):
        a = self.ity()
        s = self.name("s")
        with self.blk("{", flush=False):
            self.e("use std::fmt::Write;")
            self.e("let mut %s = String::new();" % s)
            self.e("let _ = write!(%s, \"{}:{:02x}\", %s, %s);" % (s, self.x(a, 1), self.x(U8, 1)))
            self.e("let _ = write!(&mut %s, \"/{:>3}\", %s);" % (s, self.x(BOOL, 1)))
            self.e("let _ = %s.write_char('!');" % s)
            self.e("let _ = %s.write_str(\"end\");" % s)
            self.e("ts(%d, &%s);" % (self.tag(), s))
