# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Puts a program together: the helpers that trace, the sections, and `main`.

A program is a list of sections that share nothing but the helpers. Section `k` is made from the seed and `k`
alone, so the same section comes out whatever the other sections are, and a failing program can be cut down
to the sections that matter. A section whose theme is switched off is left out.
"""

import re

from .core import Core, Prog
from .features import FEATURES
from .rng import Rng, forked
from .themes_code import CodeThemes
from .themes_data import DataThemes
from .themes_lib import LibThemes
from .themes_order import OrderThemes

# Each theme, the feature that switches it, and how often it is picked.
THEMES = [
    ("core", None, 40),
    ("int_tables", None, 8),
    ("literals", "literals", 5),
    ("slices", "slices", 5),
    ("enums", "enums", 5),
    ("patterns", "matches", 6),
    ("options", "options", 5),
    ("try", "try", 3),
    ("refs", "refs", 6),
    ("closures", "closures", 6),
    ("fn_pointers", "fn_pointers", 3),
    ("traits", "traits", 5),
    ("generics", "generics", 5),
    ("assoc", "assoc", 4),
    ("ref_impls", "ref_impls", 4),
    ("lookup", "lookup", 5),
    ("operators", "operators", 4),
    ("dyn", "dyn", 4),
    ("derives", "derives", 5),
    ("iterators", "iterators", 7),
    ("vecs", "vecs", 5),
    ("strings", "strings", 5),
    ("boxes", "boxes", 3),
    ("deques", "deques", 3),
    ("btrees", "btrees", 4),
    ("cells", "cells", 4),
    ("fmt", "fmt", 4),
    ("drops", "drops", 7),
    ("temporaries", "temporaries", 6),
    ("eval_order", "eval_order", 6),
    ("consts", "consts", 4),
    ("macros", "macros", 5),
    ("modules", "modules", 4),
    ("recursion", "recursion", 4),
    ("floats", "floats", 4),
]

# A theme's templates use more than the theme's own feature. So that a switch that is off means what it says,
# a section whose text has one of these words of a feature that is off is left out as a whole.
WORDS = {
    "wide": ["i128", "u128"],
    "floats": ["f32", "f64"],
    "chars": [" as char", "char::"],
    "dyn": ["dyn "],
    "vecs": ["Vec<", "Vec::", "vec!["],
    "strings": ["String", "&str", "to_string()"],
    "boxes": ["Box<", "Box::"],
    "deques": ["VecDeque"],
    "btrees": ["BTreeMap", "BTreeSet"],
    "cells": ["Cell<", "Cell::", "Rc<", "Rc::"],
    "fmt": ["format!(", "write!("],
    "macros": ["macro_rules!"],
    "debug_fmt": ["{:?}", "Debug"],
}


class Section(Core, DataThemes, CodeThemes, LibThemes, OrderThemes):
    def __init__(self, prog, k, rng, module):
        Core.__init__(self, prog, k, rng)
        self.tags = 0
        self.module = module

    def tag(self):
        """Tags are numbered within the section, so that they stay when another section goes."""
        self.tags += 1
        return self.k * 10000 + self.tags

    @forked
    def th_core(self):
        """Random typed statements over the section's own types and functions."""
        if self.on("structs") and self.r.chance(60):
            self.make_struct()
        if self.on("enums") and self.r.chance(45):
            self.make_enum()
        if self.on("structs") and self.r.chance(25):
            self.make_struct()
        for _ in range(self.r.between(0, 3)):
            self.scenario(self.make_fn)
        self.scenario(self.first_values)
        self.stmts(self.r.between(4, 10), 3)
        self.scenario(self.last_calls)

    def first_values(self):
        """A variable of each of the section's types, so that each type has a value."""
        for ty in self.types:
            self.fresh(ty, self.r.chance(50), 2)

    def last_calls(self):
        for f in self.fns:
            if not f.called:
                self.call_once(f)

    @forked
    def locals(self):
        """A few variables for a theme's expressions to read."""
        for _ in range(self.r.between(0, 2)):
            self.fresh(self.ity(), False, 2)

    def build(self, theme):
        if theme != "core":
            self.locals()
        getattr(self, "th_" + theme)()
        self.flush_scope()

    def text(self):
        """The section's lines. Its items are inside its module or its function, so that a trait of one section
        gives no methods to the code of another."""
        inside = []
        for item in live_items(self.items, self.buf):
            inside.extend("    " + line for line in item)
            inside.append("")
        if not self.module:
            return ["fn sec_%d() {" % self.k] + inside + self.buf + ["}"]
        everything = "\n".join(inside + self.buf)
        out = ["mod sec_%d {" % self.k]
        out.extend("    use super::%s;" % helper for helper in ("t", "tw", "ts") if re.search(r"\b%s\(" % helper, everything))
        out.append("")
        out.extend(inside)
        out.append("    pub fn run() {")
        out.extend("    " + line for line in self.buf)
        out.append("    }")
        out.append("}")
        return out


NAMED = re.compile(r"^(?:pub )?(?:const fn|fn|struct|enum|trait|mod|const|static|macro_rules!)\s+([A-Za-z_0-9]+)")
WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
OWN = re.compile(r"[A-Za-z_]+[0-9]+_[0-9]+$")  # A name that a section gave to one of its items.


def split_items(chunks):
    """The items of a section, each as its lines. An item ends where its braces close, or at a `;` outside them."""
    items = []
    for chunk in chunks:
        current, depth = [], 0
        for line in chunk:
            current.append(line)
            word = line.strip()
            if word.startswith("}"):
                depth -= 1
            if word.endswith("{"):
                depth += 1
            if depth == 0 and (word.endswith(";") or word.endswith("}")):
                items.append(current)
                current = []
        if current:
            items.append(current)
    return items


def live_items(chunks, body):
    """The items that the section's statements reach.

    A theme writes more items than one program uses, and what nothing uses is left out, so that a program has
    no dead code to hide a difference in. An item with a name is reached by its name, and a trait by the name of a method too. An impl is reached when
    every item that its first line names is, and an impl of a type's own methods also needs one of them to be
    named. A macro's call at the top level is reached by a name among its arguments, or when its macro names
    something that is reached.
    """
    items = split_items(chunks)
    heads, names = [], {}
    for at, item in enumerate(items):
        head = next((line for line in item if not line.startswith("#[")), item[0])
        heads.append(head)
        found = NAMED.match(head)
        if found:
            names[found.group(1)] = at
    words = [set(WORD.findall("\n".join(item))) for item in items]
    reached = set(WORD.findall("\n".join(body)))
    live = [False] * len(items)
    changed = True
    while changed:
        changed = False
        for at, item in enumerate(items):
            if live[at]:
                continue
            head = heads[at]
            found = NAMED.match(head)
            if found:
                now = found.group(1) in reached
                if not now and "trait " in head:
                    # A trait's methods are called without its name.
                    now = bool(set(re.findall(r"fn ([A-Za-z_0-9]+)", "\n".join(item))) & reached)
            elif head.startswith("impl"):
                first = set(WORD.findall(head)) & set(names)
                now = first <= reached
                if now and " for " not in head:
                    methods = set(re.findall(r"fn ([A-Za-z_0-9]+)", "\n".join(item)))
                    now = bool(methods & reached) or not methods
            else:
                called = WORD.match(head)
                macro = names.get(called.group(0)) if called else None
                if macro is None:
                    now = True
                else:
                    made = {word for word in words[at] if OWN.match(word)} - {called.group(0)}
                    named = (words[macro] & set(names)) - {called.group(0)}
                    now = bool(made & reached) or bool(named & reached)
            if now:
                live[at] = True
                reached |= words[at]
                changed = True
    return [item for at, item in enumerate(items) if live[at]]


def section_rng(seed, k):
    return Rng(Rng(seed).fork().next() ^ (k * 0x9E3779B97F4A7C15 + 0x632BE59BD9B4E019))


def forbidden(lines, feats):
    """The first feature that is off and that the text uses all the same, if any."""
    text = "\n".join(lines)
    for feature, words in WORDS.items():
        if feature not in feats and any(word in text for word in words):
            return feature
    return None


HELPERS = """\
static CK: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0xcbf29ce484222325);

fn mix(v: u64) {
    let old = CK.load(std::sync::atomic::Ordering::Relaxed);
    CK.store((old ^ v).wrapping_mul(0x100000001b3).rotate_left(23), std::sync::atomic::Ordering::Relaxed);
}

fn t(tag: u32, v: u64) {
    mix(tag as u64);
    mix(v);
    println!("{} {}", tag, v);
}
"""

HELPER_WIDE = """\
fn tw(tag: u32, v: u128) {
    mix(tag as u64);
    mix(v as u64);
    mix((v >> 64) as u64);
    println!("{} {}", tag, v);
}
"""

HELPER_TEXT = """\
fn ts(tag: u32, s: &str) {
    mix(tag as u64);
    for b in s.bytes() {
        mix(b as u64);
    }
    println!("{} {}", tag, s);
}
"""

# How a program with the `panics` feature ends. Each of these panics in both compilers.
PANICS = [
    'panic!("the end");',
    'let none: Option<u8> = if ck == 1 { Some(1) } else { None }; t(1, none.unwrap() as u64);',
    'let xs = [1u8, 2, 3]; t(1, xs[(ck | 4) as usize % 8 + 3] as u64);',
    'let small = (ck | 1) as u8 | 0x80; t(1, (small + small) as u64);',
    'let zero = (ck ^ ck) as u32; t(1, (7 / zero) as u64);',
    'let by = (ck | 64) as u32 & 127; t(1, 1u64 << by);',
    'let lowest = i32::MIN.wrapping_add((ck ^ ck) as i32); t(1, (-lowest) as u64);',
    'let r: Result<u8, u8> = Err((ck & 1) as u8); t(1, r.expect("no value") as u64);',
    'assert!(ck == 1 && ck == 2);',
    'let text = "x".repeat((ck & 1) as usize); t(1, text[2..].len() as u64);',
]


def default_size(seed):
    return Rng(seed ^ 0x5DEECE66D).between(2, 6)


def generate(seed, size=None, feats=None, sections=None):
    """Makes the program of a seed.

    `size` is the number of sections, `feats` the set of features that are on, and `sections` the numbers of
    those to keep. Returns the text and a description: the themes, the features used and what was left out.
    """
    if feats is None:
        feats = {name for name, (default, _) in FEATURES.items() if default}
    if size is None:
        size = default_size(seed)
    prog = Prog(feats)
    main_rng = Rng(seed ^ 0xA5A5A5A5A5A5A5A5)
    exits = main_rng.chance(50)
    panic = main_rng.pick(PANICS)
    kept, themes, left_out = [], [], []
    for k in range(size):
        rng = section_rng(seed, k)
        theme = rng.weighted(THEMES)
        # A section is a module with a function in it, or one function with its items inside.
        module = theme == "modules" or (rng.chance(50) and "modules" in feats)
        feature = next(f for name, f, _ in THEMES if name == theme)
        if sections is not None and k not in sections:
            continue
        if feature and feature not in feats:
            left_out.append((k, theme, feature))
            continue
        used_before = set(prog.used)
        wide, text = prog.wide_trace, prog.text_trace
        section = Section(prog, k, rng, module)
        if feature:
            section.on(feature)
        if module:
            section.on("modules")
        section.build(theme)
        lines = section.text()
        bad = forbidden(lines, feats)
        if bad:
            prog.used, prog.wide_trace, prog.text_trace = used_before, wide, text
            left_out.append((k, theme, bad))
            continue
        kept.append((k, lines, module))
        themes.append((k, theme))
    out = []
    switched = sorted(name for name, (default, _) in FEATURES.items() if (name in feats) != default)
    flags = ",".join(("+" if name in feats else "-") + name for name in switched) or "defaults"
    out.append("// Made by tests/differential/generate.py --seed %d --size %d --features=%s%s" % (seed, size, flags, "" if sections is None else " --sections " + ",".join(str(k) for k in sorted(sections))))
    out.append("// Sections: %s" % (", ".join("%d %s" % pair for pair in themes) or "none"))
    out.append("")
    out.append(HELPERS)
    if prog.wide_trace:
        out.append(HELPER_WIDE)
    if prog.text_trace:
        out.append(HELPER_TEXT)
    for _, lines, _ in kept:
        out.extend(lines)
        out.append("")
    out.append("fn main() {")
    for k, _, module in kept:
        out.append("    sec_%d%s();" % (k, "::run" if module else ""))
    out.append("    let ck = CK.load(std::sync::atomic::Ordering::Relaxed);")
    out.append('    println!("checksum {}", ck);')
    if "panics" in feats:
        prog.used.add("panics")
        out.append("    " + panic)
    elif "exit_status" in feats and exits:
        prog.used.add("exit_status")
        out.append("    std::process::exit((ck % 61) as i32);")
    out.append("}")
    text = "\n".join(out) + "\n"
    about = {
        "seed": seed,
        "size": size,
        "themes": [theme for _, theme in themes],
        "sections": [k for k, _ in themes],
        "left_out": [list(entry) for entry in left_out],
        "used": sorted(prog.used),
        "lines": text.count("\n"),
        "statements": sum(1 for line in text.split("\n") if line.rstrip().endswith(";")),
    }
    return text, about
