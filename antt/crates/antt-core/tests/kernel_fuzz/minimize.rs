// SPDX-License-Identifier: Apache-2.0

//! A smaller text that still shows what a finding shows. First declarations are dropped, many at a time and then
//! one by one; then a term gives way to one of its own parts or to a constant; and so on until neither helps.
//! Each step is kept only if the text gets shorter and the two kernels still answer as they did.

use crate::run::body;
use crate::syntax::{Class, Text};
use antt_terms::StackBudget;
use std::time::Instant;

pub struct Minimizer<'a> {
    pub stack: StackBudget,
    /// whether a text still shows the finding
    pub keeps: &'a mut dyn FnMut(&str) -> bool,
    /// how many texts may be asked about, and until when
    pub budget: usize,
    pub until: Instant,
    pub asked: usize,
}

impl Minimizer<'_> {
    fn spent(&self) -> bool {
        self.asked >= self.budget || Instant::now() >= self.until
    }

    fn shows(&mut self, text: &str) -> bool {
        self.asked += 1;
        (self.keeps)(text)
    }

    /// Declarations go: `chunk` at a time, from each place.
    fn fewer_items(&mut self, best: &mut String) -> bool {
        let mut any = false;
        let mut chunk = Text::read(best, self.stack).items.len().div_ceil(2).max(1);
        loop {
            let mut k = 0;
            loop {
                let read = Text::read(best, self.stack);
                if k >= read.items.len() || self.spent() {
                    break;
                }
                let begins = |k: usize| match read.items.get(k) {
                    Some(it) => read.blocks[it.first].from,
                    None => best.len(),
                };
                let (from, to) = (begins(k), begins(k + chunk));
                let shorter = format!("{}{}", &best[..from], &best[to..]);
                match self.shows(&shorter) {
                    true => (*best, any) = (shorter, true),
                    false => k += chunk,
                }
            }
            if chunk == 1 || self.spent() {
                return any;
            }
            chunk = chunk.div_ceil(2);
        }
    }

    /// A term gives way to one of its parts, or to a constant.
    fn smaller_terms(&mut self, best: &mut String) -> bool {
        let (mut any, mut n) = (false, 0);
        let mut read = Text::read(best, self.stack);
        while (n as usize) < read.nodes.len() && !self.spent() {
            let (from, to) = read.whole(n);
            let mut with = Vec::from_iter(
                (read.children(n).into_iter())
                    .filter(|it| read.nodes[*it as usize].class == read.nodes[n as usize].class)
                    .map(|it| {
                        let (from, to) = read.whole(it);
                        best[from..to].to_string()
                    }),
            );
            with.extend(match read.nodes[n as usize].class {
                Class::Term => ["*", "?", "(Type 0)"].map(String::from).to_vec(),
                Class::Dim => ["0", "1"].map(String::from).to_vec(),
                Class::Cof => ["⊤", "⊥"].map(String::from).to_vec(),
            });
            let mut kept = false;
            for with in with {
                if with.len() >= to - from || self.spent() {
                    continue;
                }
                let shorter = format!("{}{with}{}", &best[..from], &best[to..]);
                if self.shows(&shorter) {
                    (*best, kept, any) = (shorter, true, true);
                    break;
                }
            }
            match kept {
                // (the nodes before this one stand as they stood)
                true => read = Text::read(best, self.stack),
                false => n += 1,
            }
        }
        any
    }

    /// `text`, or a shorter text that shows the same.
    pub fn smallest(&mut self, text: &str) -> String {
        let mut best = text.to_string();
        let bare = body(text);
        if bare.len() < text.len() && self.shows(bare) {
            best = bare.to_string();
        }
        while !self.spent() {
            let fewer = self.fewer_items(&mut best);
            let smaller = self.smaller_terms(&mut best);
            if !fewer && !smaller {
                break;
            }
        }
        best
    }
}
