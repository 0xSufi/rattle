// SPDX-License-Identifier: Apache-2.0

//! The mutations. Each takes a text as `syntax.rs` reads it and gives another text, or nothing where it finds no place
//! to work at. Most replace the text of a whole term, argument, face or declaration, so that the mutant still parses
//! and its names still mean something: a mutant that the front end refuses reaches no kernel.

use crate::corpus::Corpus;
use crate::rng::Rng;
use crate::syntax::{Class, Kind, NONE, Part, Sep, Shape, Site, Text};
use antt_text::lexer::Tok;
use antt_text::names::text_name;
use std::collections::BTreeMap;

pub struct Mutant {
    /// the file of the corpus that it was made of
    pub file: usize,
    pub text: String,
    /// the mutations, in the order in which they were made
    pub ops: Vec<&'static str>,
}

/// Replacements of the text at `from..to`, which do not overlap.
type Edits = Vec<(usize, usize, String)>;

fn edited(src: &str, mut edits: Edits) -> String {
    edits.sort_by_key(|it| std::cmp::Reverse(it.0));
    let mut out = src.to_string();
    for (from, to, with) in edits {
        out.replace_range(from..to, &with);
    }
    out
}

/// `text` as an argument: in parentheses, unless it is one word.
fn atom(text: &str) -> String {
    let text = text.trim();
    let one_word = !text.is_empty()
        && !text.contains(|c: char| c.is_whitespace() || "(){}:;,=→λ×⊔|[]↦∧∨⟨⟩\\".contains(c))
        && text != "Type";
    match one_word {
        true => text.to_string(),
        false => format!("({text})"),
    }
}

struct Work<'a> {
    rng: &'a mut Rng,
    corpus: &'a Corpus,
    /// the text as it is now, after the mutations made so far
    text: &'a Text,
}

/// The names that the kernel has for every text.
const BUILT_IN: [&str; 4] = ["Fiber", "IsContr", "Equiv", "Prim"];

const TERMS: [&str; 20] = [
    "Type 0",
    "Type 0",
    "Type 0",
    "Type 1",
    "Type 1",
    "{}",
    "{}",
    "record {}",
    "record {}",
    "*",
    "*",
    "[]",
    "[]",
    "𝕀",
    "𝔽",
    "[ ⊤ ]",
    "[ ⊥ ]",
    "λ x'. x'",
    "⟨_⟩ Type 0",
    "?",
];

impl<'a> Work<'a> {
    fn node_of(&mut self, fits: impl Fn(&Text, u32) -> bool) -> Option<u32> {
        let count = self.text.nodes.len();
        if count == 0 {
            return None;
        }
        // (a few tries at random, then the first that fits from a random place on)
        for _ in 0..8 {
            let n = self.rng.below(count) as u32;
            if fits(self.text, n) {
                return Some(n);
            }
        }
        let from = self.rng.below(count);
        (0..count)
            .map(|k| ((from + k) % count) as u32)
            .find(|n| fits(self.text, *n))
    }

    fn site_of(&mut self, fits: impl Fn(&Site) -> bool) -> Option<&'a Site> {
        let text = self.text;
        let count = text.sites.len();
        if count == 0 {
            return None;
        }
        let from = self.rng.below(count);
        (0..count)
            .map(|k| &text.sites[(from + k) % count])
            .find(|it| fits(it))
    }

    /// The text with `with` where node `n` stands. `with` gets parentheses where it may need them: not where it
    /// is the whole type or body of a declaration, which the reader wants bare in some places.
    fn replaced(&self, n: u32, with: &str) -> String {
        let (text, node) = (self.text, &self.text.nodes[n as usize]);
        let (from, to) = text.whole(n);
        let bare = node.parent == NONE && (from, to) == (node.from, node.to);
        let before = text.tok_from(from).and_then(|at| at.checked_sub(1));
        let after_a_binder = before.is_some_and(|at| text.toks[at].0 == Tok::RParen);
        let with = match (bare, node.shape == Shape::Telescope && after_a_binder) {
            (true, _) => with.trim().to_string(),
            (false, true) => format!("→ {}", atom(with)),
            (false, false) => atom(with),
        };
        edited(&text.src, vec![(from, to, with)])
    }

    fn kind_of(&self, name: &str) -> Option<Kind> {
        self.text
            .names
            .iter()
            .find(|it| it.0 == name)
            .map(|it| it.1)
    }

    /// The names of the file that are declared before the declaration of node `n`.
    fn declared_before(&self, text: &Text, n: u32) -> usize {
        let block = &text.blocks[text.nodes[n as usize].clause as usize];
        text.items[block.item as usize].names_before
    }

    /// The text of node `b` of `from`, to stand at node `a` of the text in hand. A name that is free in it stays if it
    /// means something at `a`, and else gives way to a name that does; so do the levels.
    fn moved(&mut self, a: u32, from: &Text, b: u32, same_text: bool) -> Option<String> {
        let (to, node) = (self.text, &from.nodes[b as usize]);
        let (i, j) = (from.tok_from(node.from)?, from.tok_to(node.to)?);
        let here = to.in_scope(a);
        let declared = &to.names[..self.declared_before(to, a)];
        let from_levels = &from.blocks[node.clause as usize].levels;
        let to_block = &to.blocks[to.nodes[a as usize].clause as usize];
        let same_levels = same_text && node.clause == to.nodes[a as usize].clause
            || *from_levels == to_block.levels;
        // each token that is a name used: what binds it, and what it names
        let mut uses = BTreeMap::new();
        for n in b..node.end {
            let it = &from.nodes[n as usize];
            let at = match it.shape {
                Shape::Var => from.tok_from(it.from),
                Shape::Elim | Shape::Symbol => from.tok_from(it.from).map(|at| at + 1),
                _ => None,
            };
            if let Some(at) = at {
                uses.insert(at, (it.binder, it.class, it.shape));
            }
        }
        let (mut stands, mut edits) = (BTreeMap::<String, String>::new(), Edits::new());
        for k in i..=j {
            let (Tok::Ident(name), at, end) = &from.toks[k] else {
                continue;
            };
            let Some(&(binder, class, shape)) = uses.get(&k) else {
                // a level, if it is spelled as one of the declaration's
                if !same_levels && from_levels.contains(name) {
                    let with = stands
                        .entry(format!("level {name}"))
                        .or_insert_with(|| match self.rng.pick(&to_block.levels) {
                            Some(it) if self.rng.chance(4, 5) => it.clone(),
                            _ => self.rng.below(2).to_string(),
                        });
                    edits.push((at - node.from, end - node.from, with.clone()));
                }
                continue;
            };
            let bound_inside = binder != NONE && binder >= node.bound;
            let is_declared = || match shape {
                Shape::Symbol => declared.iter().any(|it| it.0 == *name),
                _ => BUILT_IN.contains(&&**name) || declared.iter().any(|it| it.0 == *name),
            };
            let means_something =
                here.iter().any(|it| it.0 == name) || (binder == NONE && is_declared());
            if bound_inside || means_something {
                continue;
            }
            if !stands.contains_key(name) {
                let locals = Vec::from_iter(here.iter().filter(|it| it.1 == class));
                // (a name that the reader counts the arguments of fits few places)
                let fits = |it: &&(String, Kind)| match shape {
                    Shape::Symbol => it.1 == Kind::Symbol,
                    _ => it.1 == Kind::Term,
                };
                let names = Vec::from_iter(declared.iter().filter(fits));
                let with: String = match (binder != NONE || names.is_empty(), class) {
                    (true, _) if !locals.is_empty() => text_name(self.rng.pick(&locals)?.0).into(),
                    (_, Class::Term) if !names.is_empty() => {
                        text_name(&self.rng.pick(&names)?.0).into()
                    }
                    (_, Class::Dim) => self.rng.below(2).to_string(),
                    (_, Class::Cof) => ["⊤", "⊥"][self.rng.below(2)].to_string(),
                    _ => return None,
                };
                stands.insert(name.clone(), with);
            }
            edits.push((at - node.from, end - node.from, stands[name].clone()));
        }
        Some(edited(from.text_of(b), edits))
    }

    // ---- at a term

    /// A term gives way to another term of the same text.
    fn subterm(&mut self) -> Option<String> {
        let a = self.node_of(|_, _| true)?;
        let class = self.text.nodes[a as usize].class;
        let b = self.node_of(|text, b| {
            let it = &text.nodes[b as usize];
            b != a && it.class == class && it.to - it.from <= 400
        })?;
        let with = self.moved(a, self.text, b, true)?;
        Some(self.replaced(a, &with))
    }

    /// A term gives way to a term of another file of the corpus.
    fn foreign(&mut self) -> Option<String> {
        let a = self.node_of(|_, _| true)?;
        let class = self.text.nodes[a as usize].class;
        let other = self.corpus.read(self.rng.below(self.corpus.files.len()));
        let count = other.nodes.len();
        if count == 0 {
            return None;
        }
        let from = self.rng.below(count);
        let b = (0..count).map(|k| ((from + k) % count) as u32).find(|b| {
            let it = &other.nodes[*b as usize];
            it.class == class && it.to - it.from <= 400 && it.to - it.from >= 3
        })?;
        let with = self.moved(a, other, b, false)?;
        Some(self.replaced(a, &with))
    }

    /// What is in scope at node `n`, of one class.
    fn in_scope(&self, n: u32, class: Class) -> Vec<String> {
        let here = self.text.in_scope(n);
        let fits = here.iter().filter(|it| it.1 == class && it.0 != "_");
        Vec::from_iter(fits.map(|it| text_name(it.0).into_owned()))
    }

    fn constant_of(&mut self, n: u32, class: Class) -> String {
        match class {
            Class::Term => TERMS[self.rng.below(TERMS.len())].to_string(),
            Class::Dim => {
                let mut all = self.in_scope(n, Class::Dim);
                all.extend(["0".to_string(), "1".to_string()]);
                all[self.rng.below(all.len())].clone()
            }
            Class::Cof => {
                let mut all = vec![
                    "⊤".to_string(),
                    "⊥".to_string(),
                    "0 = 0".into(),
                    "0 = 1".into(),
                ];
                for i in self.in_scope(n, Class::Dim) {
                    all.extend([format!("{i} = 0"), format!("{i} = 1")]);
                }
                all.extend(self.in_scope(n, Class::Cof));
                all[self.rng.below(all.len())].clone()
            }
        }
    }

    /// A term gives way to a small closed one: mostly one that can stand there, sometimes one that cannot.
    fn constant(&mut self) -> Option<String> {
        let n = self.node_of(|_, _| true)?;
        let class = match self.rng.below(7) {
            0 => [Class::Term, Class::Dim, Class::Cof][self.rng.below(3)],
            _ => self.text.nodes[n as usize].class,
        };
        let with = self.constant_of(n, class);
        Some(self.replaced(n, &with))
    }

    /// A term gives way to one of its own parts: a binder, an argument or a projection is dropped.
    fn hoist(&mut self) -> Option<String> {
        let n = self.node_of(|text, n| text.nodes[n as usize].end > n + 1)?;
        let class = self.text.nodes[n as usize].class;
        let parts = self.text.children(n);
        let same = Vec::from_iter(
            (parts.iter().copied()).filter(|it| self.text.nodes[*it as usize].class == class),
        );
        let part = *self.rng.pick(&same)?;
        let with = self.moved(n, self.text, part, true)?;
        Some(self.replaced(n, &with))
    }

    /// A term gets a binder, a projection, an argument or another form around it.
    fn wrap(&mut self) -> Option<String> {
        let n = self.node_of(|_, _| true)?;
        let t = atom(self.text.text_of(n));
        let with = match self.text.nodes[n as usize].class {
            Class::Term => match self.rng.below(24) {
                0 | 1 => format!("λ x'. {t}"),
                2 => format!("λ (i' : 𝕀). {t}"),
                3 | 4 => format!("⟨i'⟩ {t}"),
                5 => format!("in_s {t}"),
                6 => format!("out_s {t}"),
                7 => format!("{t}.0"),
                8 => format!("{t}.1"),
                9 => format!("{t} @ 0"),
                10 => format!("{t} @ 1"),
                11 => format!("{t} {t}"),
                12 => format!("[ ⊤ ↦ {t} ]"),
                13 => format!("[ ⊥ ↦ {t} ]"),
                14 => format!("the (Type 0) {t}"),
                15 => format!("let x' : Type 0 = Type 0 in {t}"),
                16 => format!("λ [⊤]. {t}"),
                17 => format!("{t} *"),
                18 => format!("record {{0 = {t}; 1 = {t}}}"),
                19 => format!("{t} × {t}"),
                20 => format!("{t} → {t}"),
                21 => format!("coe 0 1 (i'. Type 0) {t}"),
                22 => format!("hcom 0 1 {t} [] {t}"),
                _ => format!("Path {t} {t} {t}"),
            },
            Class::Dim => return None,
            Class::Cof => match self.rng.below(4) {
                0 => format!("{t} ∧ {t}"),
                1 => format!("{t} ∨ ⊥"),
                2 => format!("{t} ∧ ⊥"),
                _ => format!("{t} ∨ ⊤"),
            },
        };
        Some(self.replaced(n, &with))
    }

    /// A name gives way to another name in scope.
    fn rename(&mut self) -> Option<String> {
        let n = self.node_of(|text, n| text.nodes[n as usize].shape == Shape::Var)?;
        let node = &self.text.nodes[n as usize];
        let at = self.text.tok_from(node.from)?;
        let (Tok::Ident(old), from, to) = &self.text.toks[at] else {
            return None;
        };
        let mut all = self.in_scope(n, node.class);
        if self.rng.chance(1, 5) {
            let others = [Class::Term, Class::Dim, Class::Cof];
            all.extend(others.iter().flat_map(|it| self.in_scope(n, *it)));
        }
        if node.class == Class::Term {
            let declared = &self.text.names[..self.declared_before(self.text, n)];
            let rigid = self.kind_of(old) == Some(Kind::Rigid);
            let names = declared.iter().filter(|it| match it.1 {
                Kind::Term => true,
                Kind::Rigid => rigid,
                Kind::Symbol => false,
            });
            all.extend(names.map(|it| text_name(&it.0).into_owned()));
        }
        all.retain(|it| it != &*text_name(old));
        let with = self.rng.pick(&all)?.clone();
        Some(edited(&self.text.src, vec![(*from, *to, with)]))
    }

    /// A dimension gives way to an end or to another dimension.
    fn endpoint(&mut self) -> Option<String> {
        let n = self.node_of(|text, n| text.nodes[n as usize].class == Class::Dim)?;
        let old = self.text.text_of(n).to_string();
        let mut all = self.in_scope(n, Class::Dim);
        all.extend(["0".to_string(), "1".to_string(), "0".into(), "1".into()]);
        all.retain(|it| *it != old);
        let with = self.rng.pick(&all)?.clone();
        Some(self.replaced(n, &with))
    }

    /// A level, one higher or one lower, or another level in its place.
    fn level(&mut self, old: &str, levels: &[String]) -> String {
        let old = old.trim();
        let digits = |it: &str| !it.is_empty() && it.bytes().all(|b| b.is_ascii_digit());
        if self.rng.chance(1, 4) {
            return match self.rng.pick(levels) {
                Some(it) if self.rng.chance(2, 3) && it != old => it.clone(),
                _ => self.rng.below(3).to_string(),
            };
        }
        let lower = self.rng.chance(1, 3);
        if digits(old) {
            let n: u64 = old.parse().unwrap_or(0);
            return match lower && n > 0 {
                true => (n - 1).to_string(),
                false => (n + 1).to_string(),
            };
        }
        if let Some((base, n)) = old.rsplit_once(" + ")
            && digits(n.trim())
            && !base.contains('⊔')
        {
            let n: u64 = n.trim().parse().unwrap_or(0);
            return match lower {
                true if n <= 1 => base.trim().to_string(),
                true => format!("{} + {}", base.trim(), n - 1),
                false => format!("{} + {}", base.trim(), n + 1),
            };
        }
        match old.contains(|c: char| c.is_whitespace() || c == '(') {
            true => format!("({old}) + 1"),
            false => format!("{old} + 1"),
        }
    }

    /// A universe, or a level argument, goes up or down by one, or gives way to another level.
    fn universe(&mut self) -> Option<String> {
        let lists = |it: &Site| matches!(it, Site::List { levels: true, .. });
        let in_a_list = self.text.sites.iter().any(lists) && self.rng.chance(1, 2);
        if in_a_list {
            let Some(&Site::List {
                first, last, sep, ..
            }) = self.site_of(lists)
            else {
                return None;
            };
            let entries = self.text.entries(first, last, sep);
            let &(from, to) = self.rng.pick(&entries)?;
            let text = self.text;
            let block = text.blocks.iter().find(|it| it.to >= to)?;
            let with = self.level(&text.src[from..to], &block.levels);
            return Some(edited(&text.src, vec![(from, to, with)]));
        }
        let n = self.node_of(|text, n| text.nodes[n as usize].shape == Shape::Universe)?;
        let text = self.text;
        let old = text.text_of(n).strip_prefix("Type")?.trim();
        let old = (old.strip_prefix('(').and_then(|it| it.strip_suffix(')'))).unwrap_or(old);
        let node = &text.nodes[n as usize];
        let with = self.level(old, &text.blocks[node.clause as usize].levels);
        let with = format!("Type {}", atom(&with));
        Some(edited(&text.src, vec![(node.from, node.to, with)]))
    }

    // ---- at a place where parts stand in a row

    /// Two arguments change places, or one is dropped or written twice.
    fn parts(&mut self) -> Option<String> {
        let Some(Site::Parts(parts)) =
            self.site_of(|it| matches!(it, Site::Parts(parts) if parts.len() >= 2))
        else {
            return None;
        };
        let mut parts = parts.clone();
        let place = |n: u32| self.text.whole(n);
        // (the reader counts the arguments of a constructor: they can change places, and that is all)
        let head = &self.text.nodes[parts[0] as usize];
        let rigid = head.shape == Shape::Var
            && head.binder == NONE
            && self.kind_of(self.text.text_of(parts[0])) == Some(Kind::Rigid);
        if rigid {
            parts.remove(0);
        }
        if parts.len() < 2 {
            return None;
        }
        let (k, src) = (self.rng.below(parts.len()), &self.text.src);
        let (from, to) = place(parts[k]);
        let edits = match self.rng.below(if rigid { 2 } else { 4 }) {
            0 | 1 => {
                let other = (k + 1 + self.rng.below(parts.len() - 1)) % parts.len();
                let (from2, to2) = place(parts[other]);
                if from2 < to && from < to2 {
                    return None;
                }
                vec![
                    (from, to, src[from2..to2].to_string()),
                    (from2, to2, src[from..to].to_string()),
                ]
            }
            2 => vec![(from, to, String::new())],
            _ => vec![(to, to, format!(" {}", &src[from..to]))],
        };
        Some(edited(src, edits))
    }

    /// The two ends of a `coe` or an `hcom`, the two sides of an equation, the two types of a `V`: they change places,
    /// or one is written for both.
    fn pair(&mut self) -> Option<String> {
        let Some(&Site::Pair(a, b)) = self.site_of(|it| matches!(it, Site::Pair(..))) else {
            return None;
        };
        let (a_text, b_text) = (atom(self.text.text_of(a)), atom(self.text.text_of(b)));
        let ((from, to), (from2, to2)) = (self.text.whole(a), self.text.whole(b));
        let edits = match self.rng.below(4) {
            0 | 1 => vec![(from, to, b_text), (from2, to2, a_text)],
            2 => vec![(from2, to2, a_text)],
            _ => vec![(from, to, b_text)],
        };
        Some(edited(&self.text.src, edits))
    }

    /// The faces of a system, the fields of a record, the components of a product, the level arguments: two change
    /// places, or one is dropped or written twice.
    fn list(&mut self) -> Option<String> {
        let Some(&Site::List {
            first,
            last,
            sep,
            levels,
        }) = self.site_of(|it| matches!(it, Site::List { .. }))
        else {
            return None;
        };
        let (src, places) = (&self.text.src, self.text.entries(first, last, sep));
        let mut entries = Vec::from_iter(places.iter().map(|it| src[it.0..it.1].to_string()));
        let k = self.rng.below(entries.len().max(1));
        match self.rng.below(4) {
            0 | 1 if entries.len() >= 2 => {
                let other = (k + 1 + self.rng.below(entries.len() - 1)) % entries.len();
                entries.swap(k, other);
            }
            // (the braces of levels do not stand empty)
            2 if entries.len() >= 2 || (!levels && !entries.is_empty()) => _ = entries.remove(k),
            _ if !entries.is_empty() => entries.insert(k, entries[k].clone()),
            _ => return None,
        }
        let between = match sep {
            Sep::Bar => " | ",
            Sep::Semi => "; ",
            Sep::Comma => ", ",
            Sep::Times => " × ",
        };
        let (from, to) = (self.text.toks[first].1, self.text.toks[last].2);
        Some(edited(src, vec![(from, to, entries.join(between))]))
    }

    /// The names after a `λ`, in `⟨⟩`, in a binder `(x y : A)` or among a declaration's levels: one is dropped or
    /// written twice, or two change places.
    fn binders(&mut self) -> Option<String> {
        let Some(&Site::Binders(open)) = self.site_of(|it| matches!(it, Site::Binders(_))) else {
            return None;
        };
        let toks = &self.text.toks;
        let (mut names, mut k) = (Vec::new(), open + 1);
        let lambda = toks[open].0 == Tok::Lambda;
        loop {
            match toks.get(k)?.0 {
                Tok::Ident(_) => names.push(k),
                Tok::LParen if lambda => {}
                // (the sort of a group of a λ, and then the group's end)
                Tok::Colon if lambda => k += 2,
                _ => break,
            }
            k += 1;
        }
        let ends = match toks[open].0 {
            Tok::Lambda => Tok::Dot,
            Tok::LAngle => Tok::RAngle,
            Tok::LBrace => Tok::RBrace,
            _ => Tok::Colon,
        };
        if toks.get(k)?.0 != ends || names.is_empty() {
            return None;
        }
        let place = |k: usize| (toks[k].1, toks[k].2);
        let (chosen, src) = (self.rng.below(names.len()), &self.text.src);
        let at = names[chosen];
        let (from, to) = place(at);
        // (a name that stands alone in its brackets stays)
        let alone = !matches!(toks[at - 1].0, Tok::Ident(_))
            && !matches!(toks[at + 1].0, Tok::Ident(_))
            && toks[at - 1].0 != Tok::Lambda;
        let edits = match self.rng.below(3) {
            0 if names.len() >= 2 && !alone => vec![(from, to, String::new())],
            1 if names.len() >= 2 => {
                let other = (chosen + 1 + self.rng.below(names.len() - 1)) % names.len();
                let (from2, to2) = place(names[other]);
                vec![
                    (from, to, src[from2..to2].to_string()),
                    (from2, to2, src[from..to].to_string()),
                ]
            }
            // (one more binder, under a name of its own: a name may not be bound twice in one group)
            _ => vec![(to, to, format!(" {}'", &src[from..to]))],
        };
        Some(edited(src, edits))
    }

    /// `∧` for `∨`, or the other way.
    fn connective(&mut self) -> Option<String> {
        let Some(&Site::Connective(at)) = self.site_of(|it| matches!(it, Site::Connective(_)))
        else {
            return None;
        };
        let (t, from, to) = &self.text.toks[at];
        let with = match t {
            Tok::And => "∨",
            _ => "∧",
        };
        Some(edited(&self.text.src, vec![(*from, *to, with.into())]))
    }

    // ---- at a declaration

    /// The blocks that have a type or a term to give or take.
    fn rooted(&self, text: &Text, bodies_only: bool) -> Vec<usize> {
        let fits = |it: &&crate::syntax::Block| {
            it.root != NONE
                && match bodies_only {
                    true => it.part == Part::Body,
                    false => matches!(it.part, Part::Body | Part::Signature),
                }
        };
        let all = text.blocks.iter().enumerate().filter(|it| fits(&it.1));
        Vec::from_iter(all.map(|it| it.0))
    }

    /// A definition's type or body gives way to the type or the body of another.
    fn splice(&mut self) -> Option<String> {
        let all = self.rooted(self.text, false);
        let (&x, &y) = (self.rng.pick(&all)?, self.rng.pick(&all)?);
        if x == y {
            return None;
        }
        let (a, b) = (self.text.blocks[x].root, self.text.blocks[y].root);
        let with = self.moved(a, self.text, b, true)?;
        Some(self.replaced(a, &with))
    }

    /// What tells one signature from another at a glance: how many arrows it has outside every bracket, and what
    /// its last part begins with.
    fn outline(text: &Text, block: usize) -> (usize, std::mem::Discriminant<Tok>) {
        let it = &text.blocks[block];
        let (mut depth, mut arrows) = (0usize, 0);
        let from = text.toks.partition_point(|t| t.1 < it.from);
        let mut head = from;
        for k in from..text.toks.len() {
            let t = &text.toks[k];
            if t.1 >= it.to {
                break;
            }
            match t.0 {
                Tok::LParen | Tok::LBrace | Tok::LBrack | Tok::LAngle => depth += 1,
                Tok::RParen | Tok::RBrace | Tok::RBrack | Tok::RAngle => {
                    depth = depth.saturating_sub(1)
                }
                Tok::Arrow if depth == 0 => (arrows, head) = (arrows + 1, k + 1),
                Tok::Colon if depth == 0 && arrows == 0 => head = k + 1,
                _ => {}
            }
        }
        let head = text.toks.get(head).map_or(Tok::Hole, |it| it.0.clone());
        (arrows, std::mem::discriminant(&head))
    }

    /// A definition's body gives way to the body of another whose type has the same outline: in this file, or in
    /// another file of the corpus.
    fn body_of_a_like_type(&mut self) -> Option<String> {
        let bodies = self.rooted(self.text, true);
        let &x = self.rng.pick(&bodies)?;
        if x == 0 || self.text.blocks[x - 1].part != Part::Signature {
            return None;
        }
        let wanted = Work::outline(self.text, x - 1);
        let abroad = self.rng.chance(1, 3);
        let other = match abroad {
            true => self.corpus.read(self.rng.below(self.corpus.files.len())),
            false => self.text,
        };
        let unfit = |y: &usize| {
            (!abroad && *y == x) || *y == 0 || other.blocks[*y - 1].part != Part::Signature
        };
        let mut all = self.rooted(other, true);
        all.retain(|y| !unfit(y) && Work::outline(other, *y - 1) == wanted);
        let &y = self.rng.pick(&all)?;
        let a = self.text.blocks[x].root;
        let with = self.moved(a, other, other.blocks[y].root, !abroad)?;
        Some(self.replaced(a, &with))
    }

    /// Two declarations change places, or one moves to the end, is dropped, or is made twice under two names.
    fn items(&mut self) -> Option<String> {
        let (text, src) = (self.text, &self.text.src);
        if text.items.len() < 2 {
            return None;
        }
        let place = |k: usize| {
            let it = &text.items[k];
            (
                text.blocks[it.first].from,
                text.blocks[it.first + it.count - 1].to,
            )
        };
        let mut all = Vec::from_iter((0..text.items.len()).map(|k| {
            let (from, to) = place(k);
            let mut it = src[from..to].to_string();
            if !it.ends_with('\n') {
                it.push('\n');
            }
            it
        }));
        let k = self.rng.below(all.len());
        match self.rng.below(10) {
            0..=4 => {
                let other = match k + 1 < all.len() && self.rng.chance(3, 4) {
                    true => k + 1,
                    false => self.rng.below(all.len()),
                };
                all.swap(k, other);
            }
            5 => {
                let it = all.remove(k);
                all.push(it);
            }
            6 | 7 => _ = all.remove(k),
            _ => {
                // (the name begins each of its blocks)
                let it = &text.items[k];
                let blocks = &text.blocks[it.first..it.first + it.count];
                if blocks
                    .iter()
                    .any(|it| it.part == Part::Whole || it.part == Part::Unread)
                {
                    return None;
                }
                let mut edits = Edits::new();
                let (from, _) = place(k);
                for block in blocks {
                    let at = text.tok_from(block.from)?;
                    let (Tok::Ident(name), at, end) = &text.toks[at] else {
                        return None;
                    };
                    let again = text_name(&format!("{name}′")).into_owned();
                    edits.push((at - from, end - from, again));
                }
                let again = edited(&all[k], edits);
                all.insert(k + 1, again);
            }
        }
        Some(format!("{}{}", &src[..text.blocks[0].from], all.concat()))
    }

    // ---- at a token or a character

    /// A token is dropped or written twice, changes places with the next, or gives way to another token of the text
    /// that is of its kind.
    fn token(&mut self) -> Option<String> {
        let (toks, src) = (&self.text.toks, &self.text.src);
        if toks.len() < 2 {
            return None;
        }
        let k = self.rng.below(toks.len() - 1);
        let ((_, from, to), (_, from2, to2)) = (&toks[k], &toks[k + 1]);
        let edits = match self.rng.below(4) {
            0 => vec![(*from, *to, String::new())],
            1 => vec![(*to, *to, format!(" {}", &src[*from..*to]))],
            2 => vec![
                (*from, *to, src[*from2..*to2].to_string()),
                (*from2, *to2, src[*from..*to].to_string()),
            ],
            _ => {
                let kind = std::mem::discriminant(&toks[k].0);
                let start = self.rng.below(toks.len());
                let other = (0..toks.len())
                    .map(|n| &toks[(start + n) % toks.len()])
                    .find(|it| std::mem::discriminant(&it.0) == kind && it.1 != *from)?;
                vec![(*from, *to, src[other.1..other.2].to_string())]
            }
        };
        Some(edited(src, edits))
    }

    /// A character of a declaration is dropped or written twice, or gives way to another character of the text.
    fn character(&mut self) -> Option<String> {
        let (toks, src) = (&self.text.toks, &self.text.src);
        let (_, from, to) = self.rng.pick(toks)?;
        let at = from + self.rng.below(to - from);
        let at = (at..=*to).find(|at| src.is_char_boundary(*at))?;
        let len = src[at..].chars().next()?.len_utf8();
        let other = self.rng.below(src.len());
        let other = (other..src.len()).find(|at| src.is_char_boundary(*at))?;
        let other = src[other..].chars().next()?;
        let edits = match self.rng.below(3) {
            0 => vec![(at, at + len, String::new())],
            1 => vec![(at, at, src[at..at + len].to_string())],
            _ => vec![(at, at + len, other.to_string())],
        };
        Some(edited(src, edits))
    }
}

/// Each mutation with its name in the log and how often it is tried, in parts of the sum.
const MUTATIONS: [(&str, usize); 17] = [
    ("subterm", 14),
    ("foreign", 8),
    ("constant", 9),
    ("hoist", 6),
    ("wrap", 6),
    ("rename", 10),
    ("endpoint", 6),
    ("universe", 8),
    ("parts", 10),
    ("pair", 6),
    ("list", 8),
    ("binders", 6),
    ("connective", 2),
    ("splice", 6),
    ("like-body", 5),
    ("items", 5),
    ("token", 3),
];

impl Work<'_> {
    /// The mutation of that name.
    fn made_by(&mut self, name: &str) -> Option<String> {
        match name {
            "subterm" => self.subterm(),
            "foreign" => self.foreign(),
            "constant" => self.constant(),
            "hoist" => self.hoist(),
            "wrap" => self.wrap(),
            "rename" => self.rename(),
            "endpoint" => self.endpoint(),
            "universe" => self.universe(),
            "parts" => self.parts(),
            "pair" => self.pair(),
            "list" => self.list(),
            "binders" => self.binders(),
            "connective" => self.connective(),
            "splice" => self.splice(),
            "like-body" => self.body_of_a_like_type(),
            "items" => self.items(),
            "token" => self.token(),
            _ => self.character(),
        }
    }
}

/// What `character` is to the list above: it is tried once in so many.
const CHARACTER: usize = 80;

/// The names of all mutations.
pub fn names() -> Vec<&'static str> {
    let mut all = Vec::from_iter(MUTATIONS.iter().map(|it| it.0));
    all.push("character");
    all
}

/// The file of the corpus that mutant `n` under `seed` is made of.
pub fn file_of(corpus: &Corpus, seed: u64, n: u64) -> usize {
    corpus.chosen(&mut Rng::of(seed, n))
}

/// Mutant `n` under `seed`: a file of the corpus, chosen by the same numbers, after one mutation or a few.
pub fn mutant(corpus: &Corpus, seed: u64, n: u64) -> Mutant {
    let mut rng = Rng::of(seed, n);
    let file = corpus.chosen(&mut rng);
    let wanted = match rng.below(20) {
        0..=11 => 1,
        12..=16 => 2,
        17..=18 => 3,
        _ => 4,
    };
    let first = &corpus.files[file].text;
    let most = first.len() * 4 + 4096;
    let (mut text, mut ops, mut read) = (first.clone(), Vec::new(), None::<Text>);
    let sum: usize = MUTATIONS.iter().map(|it| it.1).sum();
    for _ in 0..40 {
        if ops.len() == wanted {
            break;
        }
        let now = read.as_ref().unwrap_or_else(|| corpus.read(file));
        let mut work = Work {
            rng: &mut rng,
            corpus,
            text: now,
        };
        let (name, made) = match work.rng.below(CHARACTER) {
            0 => ("character", work.made_by("character")),
            _ => {
                let mut at = work.rng.below(sum);
                let it = MUTATIONS.iter().find(|it| {
                    let here = at < it.1;
                    at = at.saturating_sub(it.1);
                    here
                });
                let it = it.expect("below the sum");
                (it.0, work.made_by(it.0))
            }
        };
        if let Some(made) = made.filter(|it| *it != text && it.len() <= most) {
            read = Some(Text::read(&made, corpus.stack()));
            text = made;
            ops.push(name);
        }
    }
    Mutant { file, text, ops }
}
