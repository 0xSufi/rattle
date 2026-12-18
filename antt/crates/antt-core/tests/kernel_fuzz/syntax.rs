// SPDX-License-Identifier: Apache-2.0

//! What a core text holds, as antt-text's own lexer and parser read it: its declarations, each term in them with its
//! place and what is in scope there, and the places where a list can be edited. A mutant is made by replacing text at
//! these places, so it is still core text as a rule. Nothing here decides anything: a text that this file misreads
//! gives a mutant that the front end refuses, and such a mutant is counted as wasted.

use antt_terms::StackBudget;
use antt_text::ast::{BinderSort, Clause, DataClause, Raw};
use antt_text::lexer::{LineMap, Tok, blocks, lex};
use antt_text::parser::Parser;

pub const NONE: u32 = u32::MAX;

/// What may stand at a place, as far as the grammar tells.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Class {
    Term,
    Dim,
    Cof,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Shape {
    /// a name, alone or with level arguments
    Var,
    /// `elim X`: the token after the first is a sort's name
    Elim,
    /// `Υ c`: the token after the first is a definition's name
    Symbol,
    /// `Type ℓ`
    Universe,
    /// `0` or `1`
    Endpoint,
    /// `(x : A) → B` with its argument named: after another such binder it stands without an arrow
    Telescope,
    Other,
}

/// What a name that a text declares is.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    /// a definition, an axiom, a record: it stands alone or with arguments
    Term,
    /// `symbol`: it stands after `Υ` alone
    Symbol,
    /// a sort or a constructor of a `data`: the reader counts its arguments
    Rigid,
}

pub struct Node {
    /// its own text, without parentheses around it
    pub from: usize,
    pub to: usize,
    pub class: Class,
    pub shape: Shape,
    pub clause: u32,
    pub depth: u32,
    pub parent: u32,
    /// one past its last descendant: the nodes are in the order of the text
    pub end: u32,
    /// the nearest binding in scope here
    pub scope: u32,
    /// how many bindings the text had made when this node was met: a binding of that number or more is inside it
    pub bound: u32,
    /// of a name: its binding. `NONE`: it is a name of the file's or of the kernel's
    pub binder: u32,
}

pub struct Binding {
    pub name: String,
    pub class: Class,
    pub outer: u32,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Sep {
    Bar,
    Semi,
    Comma,
    Times,
}

pub enum Site {
    /// Parts that stand side by side: the head and the arguments of an application, the dimensions after `@`.
    Parts(Vec<u32>),
    /// Two parts of one kind that a form takes: the ends of a `coe`, the two sides of an equation.
    Pair(u32, u32),
    /// The tokens `first..=last` hold entries with `sep` between them. `levels`: each is a universe level.
    List {
        first: usize,
        last: usize,
        sep: Sep,
        levels: bool,
    },
    /// The token `open` begins the names that a `λ`, a `⟨⟩`, a binder `(x y : A)` or a declaration's `{α β}` binds.
    Binders(usize),
    /// The token is `∧` or `∨`.
    Connective(usize),
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Part {
    Signature,
    Body,
    /// `sealed`, `axiom`, `symbol`, `data` and `record`: a declaration in one block
    Whole,
    /// it does not parse
    Unread,
}

pub struct Block {
    pub from: usize,
    pub to: usize,
    pub part: Part,
    pub name: String,
    pub levels: Vec<String>,
    /// the type of a signature, the term of a body
    pub root: u32,
    pub item: u32,
}

pub struct Item {
    pub first: usize,
    pub count: usize,
    /// how many of the text's names are declared before it
    pub names_before: usize,
}

pub struct Text {
    pub src: String,
    /// each token with its place
    pub toks: Vec<(Tok, usize, usize)>,
    pub blocks: Vec<Block>,
    pub items: Vec<Item>,
    pub nodes: Vec<Node>,
    pub bindings: Vec<Binding>,
    pub sites: Vec<Site>,
    /// the names that the text declares, in order
    pub names: Vec<(String, Kind)>,
}

fn opens(t: &Tok) -> bool {
    matches!(t, Tok::LParen | Tok::LBrace | Tok::LBrack | Tok::LAngle)
}

fn closes(t: &Tok) -> bool {
    matches!(t, Tok::RParen | Tok::RBrace | Tok::RBrack | Tok::RAngle)
}

struct Reader<'a> {
    text: &'a mut Text,
    top: u32,
    block: u32,
}

impl Text {
    pub fn read(src: &str, stack: StackBudget) -> Text {
        let mut text = Text {
            src: src.to_string(),
            toks: Vec::new(),
            blocks: Vec::new(),
            items: Vec::new(),
            nodes: Vec::new(),
            bindings: Vec::new(),
            sites: Vec::new(),
            names: Vec::new(),
        };
        let lines = LineMap::new(src);
        for (from, part) in blocks(src) {
            let to = from + part.len();
            let Ok(toks) = lex(src, from, to) else {
                text.unread(from, to);
                continue;
            };
            let first = text.toks.len();
            (text.toks).extend(toks.into_iter().map(|(t, s)| (t, s.start, s.end)));
            match Parser::clause(src, &lines, from, to, stack) {
                Ok(clause) => text.clause(clause, (from, to), first),
                Err(_) => text.unread(from, to),
            }
        }
        text
    }

    fn unread(&mut self, from: usize, to: usize) {
        self.items.push(Item {
            first: self.blocks.len(),
            count: 1,
            names_before: self.names.len(),
        });
        self.blocks.push(Block {
            from,
            to,
            part: Part::Unread,
            name: String::new(),
            levels: Vec::new(),
            root: NONE,
            item: self.items.len() as u32 - 1,
        });
    }

    fn clause(&mut self, clause: Clause, (from, to): (usize, usize), first_tok: usize) {
        let block = self.blocks.len();
        // (a body goes with the signature right above it)
        let joins = matches!(&clause, Clause::Def { name, .. }
            if self.blocks.last().is_some_and(|it| it.part == Part::Signature && it.name == *name));
        if joins {
            self.items.last_mut().expect("its signature").count += 1;
        } else {
            self.items.push(Item {
                first: block,
                count: 1,
                names_before: self.names.len(),
            });
        }
        let item = self.items.len() as u32 - 1;
        let (part, name, levels) = match &clause {
            Clause::Sig {
                name, level_params, ..
            } => (Part::Signature, name.clone(), level_params.clone()),
            Clause::Def { name, .. } => {
                let levels = match joins {
                    true => self.blocks[block - 1].levels.clone(),
                    false => Vec::new(),
                };
                (Part::Body, name.clone(), levels)
            }
            Clause::Sealed {
                name, level_params, ..
            }
            | Clause::Axiom {
                name, level_params, ..
            } => (Part::Whole, name.clone(), level_params.clone()),
            Clause::Symbol { name, .. } => (Part::Whole, name.clone(), Vec::new()),
            Clause::Data(it) | Clause::Record(it) => {
                (Part::Whole, it.names[0].0.clone(), it.level_params.clone())
            }
        };
        self.blocks.push(Block {
            from,
            to,
            part,
            name,
            levels,
            root: NONE,
            item,
        });
        // (the names that a declaration binds for its levels stand before its first colon)
        let head = self.toks[first_tok..]
            .iter()
            .position(|it| matches!(it.0, Tok::Colon | Tok::Eq));
        let brace = self.toks[first_tok..first_tok + head.unwrap_or(0)]
            .iter()
            .position(|it| it.0 == Tok::LBrace);
        if let Some(at) = brace {
            self.sites.push(Site::Binders(first_tok + at));
        }
        let mut reader = Reader {
            text: self,
            top: NONE,
            block: block as u32,
        };
        let root = match &clause {
            Clause::Sig { ty, .. } | Clause::Sealed { ty, .. } | Clause::Axiom { ty, .. } => {
                reader.walk(ty, Class::Term, NONE, 0)
            }
            Clause::Def { body, .. } => reader.walk(body, Class::Term, NONE, 0),
            Clause::Symbol { bound, .. } => match bound {
                Some(bound) => reader.walk(bound, Class::Cof, NONE, 0),
                None => NONE,
            },
            Clause::Data(it) => reader.declaration(it, true),
            Clause::Record(it) => reader.declaration(it, false),
        };
        self.blocks[block].root = root;
        match &clause {
            Clause::Sig { name, .. } | Clause::Sealed { name, .. } | Clause::Axiom { name, .. } => {
                self.names.push((name.clone(), Kind::Term));
            }
            Clause::Symbol { name, .. } => self.names.push((name.clone(), Kind::Symbol)),
            Clause::Def { .. } => {}
            Clause::Data(it) => {
                (self.names).extend(it.cons.iter().map(|it| (it.0.clone(), Kind::Rigid)));
            }
            Clause::Record(it) => self.names.push((it.names[0].0.clone(), Kind::Term)),
        }
    }

    /// The token that begins at `at`.
    pub fn tok_from(&self, at: usize) -> Option<usize> {
        let k = self.toks.partition_point(|it| it.1 < at);
        (self.toks.get(k)?.1 == at).then_some(k)
    }

    /// The token that ends at `at`.
    pub fn tok_to(&self, at: usize) -> Option<usize> {
        let k = self.toks.partition_point(|it| it.2 < at);
        (self.toks.get(k)?.2 == at).then_some(k)
    }

    /// Whether the brackets among the tokens `i..=j` close each other.
    fn balanced(&self, i: usize, j: usize) -> bool {
        let mut open = Vec::new();
        for (t, ..) in &self.toks[i..=j] {
            if opens(t) {
                open.push(t.clone());
            } else if closes(t) {
                let fits = matches!(
                    (open.pop(), t),
                    (Some(Tok::LParen), Tok::RParen)
                        | (Some(Tok::LBrace), Tok::RBrace)
                        | (Some(Tok::LBrack), Tok::RBrack)
                        | (Some(Tok::LAngle), Tok::RAngle)
                );
                if !fits {
                    return false;
                }
            }
        }
        open.is_empty()
    }

    /// The token that closes the bracket at token `open`.
    pub fn closing(&self, open: usize) -> Option<usize> {
        let mut depth = 0usize;
        for (k, (t, ..)) in self.toks.iter().enumerate().skip(open) {
            if opens(t) {
                depth += 1;
            } else if closes(t) {
                depth = depth.checked_sub(1)?;
                if depth == 0 {
                    return Some(k);
                }
            }
        }
        None
    }

    /// The text of node `n` with the parentheses that stand right around it.
    pub fn whole(&self, n: u32) -> (usize, usize) {
        let node = &self.nodes[n as usize];
        let (Some(mut i), Some(mut j)) = (self.tok_from(node.from), self.tok_to(node.to)) else {
            return (node.from, node.to);
        };
        while i > 0
            && self.toks[i - 1].0 == Tok::LParen
            && self.toks.get(j + 1).is_some_and(|it| it.0 == Tok::RParen)
            // (within its own declaration)
            && self.toks[i - 1].1 >= self.blocks[node.clause as usize].from
            && self.toks[j + 1].2 <= self.blocks[node.clause as usize].to
        {
            (i, j) = (i - 1, j + 1);
        }
        (self.toks[i].1, self.toks[j].2)
    }

    pub fn text_of(&self, n: u32) -> &str {
        let node = &self.nodes[n as usize];
        &self.src[node.from..node.to]
    }

    /// The names in scope at node `n`, nearest first.
    pub fn in_scope(&self, n: u32) -> Vec<(&str, Class)> {
        let (mut all, mut at) = (Vec::new(), self.nodes[n as usize].scope);
        while at != NONE {
            let it = &self.bindings[at as usize];
            all.push((&*it.name, it.class));
            at = it.outer;
        }
        all
    }

    /// The nodes right below node `n`.
    pub fn children(&self, n: u32) -> Vec<u32> {
        let (mut all, mut k) = (Vec::new(), n + 1);
        while k < self.nodes[n as usize].end {
            all.push(k);
            k = self.nodes[k as usize].end;
        }
        all
    }

    /// The entries of a list: the place of each.
    pub fn entries(&self, first: usize, last: usize, sep: Sep) -> Vec<(usize, usize)> {
        let is_sep = |t: &Tok| match sep {
            Sep::Bar => *t == Tok::Bar,
            Sep::Semi => *t == Tok::Semi,
            Sep::Comma => *t == Tok::Comma,
            Sep::Times => *t == Tok::Times,
        };
        let (mut all, mut depth, mut from) = (Vec::new(), 0usize, first);
        for k in first..=last {
            let t = &self.toks[k].0;
            if opens(t) {
                depth += 1;
            } else if closes(t) {
                depth = depth.saturating_sub(1);
            } else if depth == 0 && is_sep(t) {
                if k > from {
                    all.push((self.toks[from].1, self.toks[k - 1].2));
                }
                from = k + 1;
            }
        }
        if last >= from {
            all.push((self.toks[from].1, self.toks[last].2));
        }
        all
    }
}

impl Reader<'_> {
    fn bind(&mut self, name: &str, class: Class) {
        self.text.bindings.push(Binding {
            name: name.to_string(),
            class,
            outer: self.top,
        });
        self.top = self.text.bindings.len() as u32 - 1;
    }

    /// The binding that `name` means, past `mark` nearer ones of its spelling.
    fn lookup(&self, name: &str, mut mark: u32) -> u32 {
        let mut at = self.top;
        while at != NONE {
            let it = &self.text.bindings[at as usize];
            if it.name == name {
                if mark == 0 {
                    return at;
                }
                mark -= 1;
            }
            at = it.outer;
        }
        NONE
    }

    /// What a variable of the type `a` stands for.
    fn class_of(a: &Raw) -> Class {
        match a {
            Raw::I(_) => Class::Dim,
            Raw::CofTy(_) => Class::Cof,
            _ => Class::Term,
        }
    }

    /// The parameters, the declared types, and the constructors or fields. The result is the first node.
    fn declaration(&mut self, it: &DataClause, data: bool) -> u32 {
        let first = self.text.nodes.len() as u32;
        for (x, a) in &it.params {
            self.walk(a, Class::Term, NONE, 0);
            self.bind(x, Reader::class_of(a));
        }
        for ty in &it.sort_tys {
            self.walk(ty, Class::Term, NONE, 0);
        }
        if data {
            // (its sorts are in scope in its constructors, as the names of the file are)
            (self.text.names).extend(it.names.iter().map(|it| (it.0.clone(), Kind::Rigid)));
        }
        for (name, _, ty) in &it.cons {
            self.walk(ty, Class::Term, NONE, 0);
            if !data {
                self.bind(name, Class::Term);
            }
        }
        match first == self.text.nodes.len() as u32 {
            true => NONE,
            false => first,
        }
    }

    /// Where the text of `r` begins and ends. `None`: `r` is the rest of a `λ x y.` or a `⟨i j⟩` after its first name,
    /// which is no term of the text.
    fn place(&self, r: &Raw) -> Option<(usize, usize)> {
        let (text, span) = (&*self.text, r.span());
        let (mut from, to) = (span.start, span.end);
        let at = text.tok_from(from);
        let before = |k: usize| at.and_then(|at| at.checked_sub(k)).map(|at| &text.toks[at]);
        match r {
            Raw::Pi(..) | Raw::Pis(..) => {
                // `(x y : A) → B` begins at its first name
                let mut k = at?;
                while matches!(text.toks.get(k)?.0, Tok::Ident(_)) {
                    k += 1;
                }
                let named = k > at? && text.toks[k].0 == Tok::Colon;
                if let (true, Some((Tok::LParen, open, _))) = (named, before(1)) {
                    from = *open;
                }
            }
            Raw::Lam(..) => {
                let k = match before(1)?.0 {
                    Tok::LParen => 2,
                    _ => 1,
                };
                match before(k)? {
                    (Tok::Lambda, open, _) => from = *open,
                    _ => return None,
                }
            }
            Raw::PLam(..) => match before(1)? {
                (Tok::LAngle, open, _) => from = *open,
                _ => return None,
            },
            _ => {}
        }
        let (mut i, mut j) = (text.tok_from(from)?, text.tok_to(to)?);
        if i > j {
            return None;
        }
        // A part in parentheses gives its place without them, so a term that ends with such a part ends before the
        // parenthesis, and one that begins with such a part begins after it.
        let (mut open, mut unopened) = (0usize, 0usize);
        for (t, ..) in &text.toks[i..=j] {
            match (opens(t), closes(t), open) {
                (true, ..) => open += 1,
                (_, true, 0) => unopened += 1,
                (_, true, _) => open -= 1,
                _ => {}
            }
        }
        while open > 0 && text.toks.get(j + 1).is_some_and(|it| closes(&it.0)) {
            (j, open) = (j + 1, open - 1);
        }
        while unopened > 0 && i > 0 && opens(&text.toks[i - 1].0) {
            (i, unopened) = (i - 1, unopened - 1);
        }
        text.balanced(i, j)
            .then_some((text.toks[i].1, text.toks[j].2))
    }

    fn list(&mut self, open: Option<usize>, sep: Sep, levels: bool) {
        let Some(open) = open else { return };
        let Some(close) = self.text.closing(open) else {
            return;
        };
        if close > open + 1 {
            self.text.sites.push(Site::List {
                first: open + 1,
                last: close - 1,
                sep,
                levels,
            });
        }
    }

    /// The first `[` at or after the place `at`.
    fn bracket_after(&self, at: usize) -> Option<usize> {
        let k = self.text.toks.partition_point(|it| it.1 < at);
        (k..self.text.toks.len().min(k + 8)).find(|k| self.text.toks[*k].0 == Tok::LBrack)
    }

    fn pair(&mut self, a: u32, b: u32) {
        if a != NONE && b != NONE {
            self.text.sites.push(Site::Pair(a, b));
        }
    }

    /// Reads `r`, which stands where a `role` can. The result is its node, or `NONE` if it has none.
    fn walk(&mut self, r: &Raw, role: Class, parent: u32, depth: u32) -> u32 {
        if depth > 2000 {
            return NONE;
        }
        if let Raw::App(..) = r {
            return self.spine(r, parent, depth);
        }
        let (mut class, mut shape, mut binder) = (role, Shape::Other, NONE);
        match r {
            Raw::Var(name, mark, _) | Raw::Inst(name, mark, ..) => {
                (shape, binder) = (Shape::Var, self.lookup(name, *mark));
                if binder != NONE {
                    class = self.text.bindings[binder as usize].class;
                }
            }
            Raw::Elim(..) => shape = Shape::Elim,
            Raw::CofSym(..) => (class, shape) = (Class::Cof, Shape::Symbol),
            Raw::Type(..) => (class, shape) = (Class::Term, Shape::Universe),
            Raw::I0(_) | Raw::I1(_) => (class, shape) = (Class::Dim, Shape::Endpoint),
            Raw::CofEq(..) | Raw::CofAnd(..) | Raw::CofOr(..) | Raw::CofTop(_) | Raw::CofBot(_) => {
                class = Class::Cof
            }
            _ => {}
        }
        let place = self.place(r);
        if matches!(r, Raw::Pi(..) | Raw::Pis(..)) && place.is_some_and(|it| it.0 != r.span().start)
        {
            shape = Shape::Telescope;
        }
        let me = match place {
            Some((from, to)) => {
                self.text.nodes.push(Node {
                    from,
                    to,
                    class,
                    shape,
                    clause: self.block,
                    depth,
                    parent,
                    end: NONE,
                    scope: self.top,
                    bound: self.text.bindings.len() as u32,
                    binder,
                });
                self.text.nodes.len() as u32 - 1
            }
            None => NONE,
        };
        // (the rest of a `λ x y.` hangs below the whole)
        let (up, below) = match me {
            NONE => (parent, depth),
            _ => (me, depth + 1),
        };
        let top = self.top;
        let first_tok = place.and_then(|it| self.text.tok_from(it.0));
        match r {
            Raw::Var(..)
            | Raw::Type(..)
            | Raw::Hole(_)
            | Raw::Lit(..)
            | Raw::I(_)
            | Raw::I0(_)
            | Raw::I1(_)
            | Raw::CofTy(_)
            | Raw::CofTop(_)
            | Raw::CofBot(_)
            | Raw::CofSym(..)
            | Raw::Star(_) => {}
            Raw::Inst(..) => self.list(first_tok.map(|it| it + 1), Sep::Comma, true),
            Raw::Elim(_, levels, _) => {
                if !levels.is_empty() {
                    self.list(first_tok.map(|it| it + 2), Sep::Comma, true);
                }
            }
            Raw::Pi(x, a, b, _) => {
                self.binders_of_a_pi(first_tok);
                let a_node = self.walk(a, Class::Term, up, below);
                self.bind(x, Reader::class_of(a));
                let b_node = self.walk(b, Class::Term, up, below);
                if x == "_" {
                    self.pair(a_node, b_node);
                }
            }
            Raw::Pis(xs, a, b, _) => {
                self.binders_of_a_pi(first_tok);
                self.walk(a, Class::Term, up, below);
                for (x, _) in xs {
                    self.bind(x, Reader::class_of(a));
                }
                self.walk(b, Class::Term, up, below);
            }
            Raw::Lam(sort, x, body, _) => {
                if let Some(open) = first_tok {
                    self.text.sites.push(Site::Binders(open));
                }
                let class = match sort {
                    BinderSort::Term => Class::Term,
                    BinderSort::Interval => Class::Dim,
                    BinderSort::Cof => Class::Cof,
                };
                self.bind(x, class);
                self.walk(body, Class::Term, up, below);
            }
            Raw::App(..) => unreachable!("read above"),
            Raw::Let(x, a, t, u, _) => {
                self.walk(a, Class::Term, up, below);
                self.walk(t, Class::Term, up, below);
                self.bind(x, Class::Term);
                self.walk(u, Class::Term, up, below);
            }
            Raw::The(a, t, _) => {
                self.walk(a, Class::Term, up, below);
                self.walk(t, Class::Term, up, below);
            }
            Raw::RecTy(fields, _) => {
                self.list(first_tok, Sep::Semi, false);
                for (f, t) in fields {
                    self.walk(t, Class::Term, up, below);
                    self.bind(f, Class::Term);
                }
            }
            Raw::Sigma(fields, _) => {
                let last = place.and_then(|it| self.text.tok_to(it.1));
                if let (Some(first), Some(last)) = (first_tok, last) {
                    let (sep, levels) = (Sep::Times, false);
                    self.text.sites.push(Site::List {
                        first,
                        last,
                        sep,
                        levels,
                    });
                }
                for (f, t) in fields {
                    self.walk(t, Class::Term, up, below);
                    self.bind(f, Class::Term);
                }
            }
            Raw::Rec(fields, _) => {
                self.list(first_tok.map(|it| it + 1), Sep::Semi, false);
                for (_, t) in fields {
                    self.walk(t, Class::Term, up, below);
                }
            }
            Raw::Proj(t, _, levels, _) => {
                self.walk(t, role, up, below);
                // (the level arguments end the projection)
                let close = place.and_then(|it| self.text.tok_to(it.1));
                if let (false, Some(close)) = (levels.is_empty(), close) {
                    let open = (first_tok.unwrap_or(close)..close)
                        .rev()
                        .find(|k| self.text.toks[*k].0 == Tok::LBrace);
                    self.list(open, Sep::Comma, true);
                }
            }
            Raw::Paren(t, _) => {
                self.walk(t, role, up, below);
            }
            Raw::CofEq(a, b, _) => {
                let a = self.walk(a, Class::Dim, up, below);
                let b = self.walk(b, Class::Dim, up, below);
                self.pair(a, b);
            }
            Raw::CofAnd(a, b, _) | Raw::CofOr(a, b, _) => {
                let (from, to) = (a.span().end, b.span().start);
                let a = self.walk(a, Class::Cof, up, below);
                let b = self.walk(b, Class::Cof, up, below);
                self.pair(a, b);
                let k = self.text.toks.partition_point(|it| it.1 < from);
                let found = (k..self.text.toks.len())
                    .take_while(|k| self.text.toks[*k].1 < to)
                    .find(|k| matches!(self.text.toks[*k].0, Tok::And | Tok::Or));
                if let Some(at) = found {
                    self.text.sites.push(Site::Connective(at));
                }
            }
            Raw::PrfTy(phi, _) => {
                self.walk(phi, Class::Cof, up, below);
            }
            Raw::LamP(phi, body, _) => {
                self.walk(phi, Class::Cof, up, below);
                self.walk(body, Class::Term, up, below);
            }
            Raw::Ext(xs, a, faces, _) => {
                for x in xs {
                    self.bind(x, Class::Dim);
                }
                self.walk(a, Class::Term, up, below);
                self.list(self.bracket_after(a.span().end), Sep::Bar, false);
                for (phi, t) in faces {
                    self.walk(phi, Class::Cof, up, below);
                    self.walk(t, Class::Term, up, below);
                }
            }
            Raw::PathP(x, a, a0, a1, _) => {
                self.bind(x, Class::Dim);
                self.walk(a, Class::Term, up, below);
                self.top = top;
                let a0 = self.walk(a0, Class::Term, up, below);
                let a1 = self.walk(a1, Class::Term, up, below);
                self.pair(a0, a1);
            }
            Raw::PLam(x, body, _) => {
                if let Some(open) = first_tok {
                    self.text.sites.push(Site::Binders(open));
                }
                self.bind(x, Class::Dim);
                self.walk(body, Class::Term, up, below);
            }
            Raw::ExtApp(e, dims, _) => {
                self.walk(e, Class::Term, up, below);
                let dims = dims.iter().map(|it| self.walk(it, Class::Dim, up, below));
                let dims = Vec::from_iter(dims.filter(|it| *it != NONE));
                self.text.sites.push(Site::Parts(dims));
            }
            Raw::SubTy(a, phi, u, _) => {
                self.walk(a, Class::Term, up, below);
                self.walk(phi, Class::Cof, up, below);
                self.walk(u, Class::Term, up, below);
            }
            Raw::InS(t, _) | Raw::OutS(t, _) => {
                self.walk(t, Class::Term, up, below);
            }
            Raw::Sys(faces, _) => {
                self.list(first_tok, Sep::Bar, false);
                for (phi, t) in faces {
                    self.walk(phi, Class::Cof, up, below);
                    self.walk(t, Class::Term, up, below);
                }
            }
            Raw::Coe(r, s, x, a, t, _) | Raw::FCoe(r, s, x, a, t, _) => {
                let r = self.walk(r, Class::Dim, up, below);
                let s = self.walk(s, Class::Dim, up, below);
                self.pair(r, s);
                self.bind(x, Class::Dim);
                self.walk(a, Class::Term, up, below);
                self.top = top;
                self.walk(t, Class::Term, up, below);
            }
            Raw::TCoe(r, s, x, a, indices, t, _) => {
                let r = self.walk(r, Class::Dim, up, below);
                let s = self.walk(s, Class::Dim, up, below);
                self.pair(r, s);
                self.bind(x, Class::Dim);
                self.walk(a, Class::Term, up, below);
                self.top = top;
                for it in indices {
                    self.walk(it, Class::Term, up, below);
                }
                self.walk(t, Class::Term, up, below);
            }
            Raw::HCom(r, s, a, tubes, cap, _) | Raw::Cap(r, s, a, tubes, cap, _) => {
                let r = self.walk(r, Class::Dim, up, below);
                let s = self.walk(s, Class::Dim, up, below);
                self.pair(r, s);
                self.walk(a, Class::Term, up, below);
                self.list(self.bracket_after(a.span().end), Sep::Bar, false);
                for (phi, x, t) in tubes {
                    self.walk(phi, Class::Cof, up, below);
                    self.bind(x, Class::Dim);
                    self.walk(t, Class::Term, up, below);
                    self.top = top;
                }
                self.walk(cap, Class::Term, up, below);
            }
            Raw::V(r, a, b, e, _) => {
                self.walk(r, Class::Dim, up, below);
                let a = self.walk(a, Class::Term, up, below);
                let b = self.walk(b, Class::Term, up, below);
                self.pair(a, b);
                self.walk(e, Class::Term, up, below);
            }
            Raw::VIn(parts, _) | Raw::VProj(parts, _) => {
                let mut nodes = Vec::new();
                for (k, it) in parts.iter().enumerate() {
                    let role = match k {
                        0 => Class::Dim,
                        _ => Class::Term,
                    };
                    nodes.push(self.walk(it, role, up, below));
                }
                self.pair(nodes[1], nodes[2]);
                if nodes.len() == 6 {
                    self.pair(nodes[4], nodes[5]);
                }
            }
            Raw::Box(r, s, a, sides, cap, _) => {
                let r = self.walk(r, Class::Dim, up, below);
                let s = self.walk(s, Class::Dim, up, below);
                self.pair(r, s);
                self.walk(a, Class::Term, up, below);
                self.list(self.bracket_after(a.span().end), Sep::Bar, false);
                for (phi, x, b, u) in sides {
                    self.walk(phi, Class::Cof, up, below);
                    self.bind(x, Class::Dim);
                    self.walk(b, Class::Term, up, below);
                    self.top = top;
                    self.walk(u, Class::Term, up, below);
                }
                self.walk(cap, Class::Term, up, below);
            }
        }
        self.top = top;
        if me != NONE {
            self.text.nodes[me as usize].end = self.text.nodes.len() as u32;
        }
        me
    }

    /// The `(` of `(x y : A) → B`, which stands at the token `first` if the type names its argument.
    fn binders_of_a_pi(&mut self, first: Option<usize>) {
        if let Some(open) = first
            && self.text.toks[open].0 == Tok::LParen
            && matches!(self.text.toks.get(open + 1), Some((Tok::Ident(_), ..)))
        {
            self.text.sites.push(Site::Binders(open));
        }
    }

    /// An application `f x₁ … xₙ`: a node for each `f x₁ … xₖ`, the widest first, then the head and the arguments.
    fn spine(&mut self, r: &Raw, parent: u32, depth: u32) -> u32 {
        let (mut applied, mut head) = (Vec::new(), r);
        while let Raw::App(f, x, _) = head {
            applied.push((head, &**x));
            head = f;
        }
        let (mut up, mut below) = (parent, depth);
        let mut made = Vec::new();
        for (whole, _) in &applied {
            let Some((from, to)) = self.place(whole) else {
                made.push(NONE);
                continue;
            };
            self.text.nodes.push(Node {
                from,
                to,
                class: Class::Term,
                shape: Shape::Other,
                clause: self.block,
                depth: below,
                parent: up,
                end: NONE,
                scope: self.top,
                bound: self.text.bindings.len() as u32,
                binder: NONE,
            });
            (up, below) = (self.text.nodes.len() as u32 - 1, below + 1);
            made.push(up);
        }
        let mut parts = vec![self.walk(head, Class::Term, up, below)];
        for ((_, x), node) in applied.iter().zip(&made).rev() {
            // (an argument hangs below the application that it ends)
            let (up, below) = match *node {
                NONE => (up, below),
                node => (node, self.text.nodes[node as usize].depth + 1),
            };
            parts.push(self.walk(x, Class::Term, up, below));
            if *node != NONE {
                self.text.nodes[*node as usize].end = self.text.nodes.len() as u32;
            }
        }
        parts.retain(|it| *it != NONE);
        self.text.sites.push(Site::Parts(parts));
        made.first().copied().unwrap_or(NONE)
    }
}
