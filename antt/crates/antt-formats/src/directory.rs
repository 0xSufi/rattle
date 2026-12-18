// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The directory of a checked file: where each item begins, and what it needs.

use crate::bytes::{Reader, put_str, put_uint};

const MAGIC: &[u8; 4] = b"ADR2";

/// What kind of kernel item an entry of a [`Directory`] is of.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    /// with its place among the module's definitions (`antt_elab::session::numbered`)
    Definition(u32),
    Data,
    Record,
}

/// One kernel item of a checked file's body.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Entry {
    /// the byte of the items' stretch at which it begins (`antt_text::binary::Opened`)
    pub begins: usize,
    /// the kernel's name for it; a data declaration's is its first sort's (`antt_elab::artifact::item_name`)
    pub name: String,
    pub kind: Kind,
    /// the items of this file that it needs, by their numbers in the body, rising
    pub here: Vec<u32>,
    /// the items of other modules that it needs, by their numbers in [`Directory::outside`], rising
    pub outside: Vec<u32>,
    /// of the definition that holds a sealed constant's body
    pub statement: Option<Statement>,
}

/// What a definition needs that enters by its type alone.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Statement {
    /// As [`Entry::here`] and [`Entry::outside`], without what only its body mentions, and with the axioms of `rests_on` that a module declares.
    pub here: Vec<u32>,
    pub outside: Vec<u32>,
    /// the axioms that it rests on, by the kernel's names, sorted
    pub rests_on: Vec<String>,
}

/// The directory of one checked file.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Directory {
    /// the body's items, in the body's order
    pub items: Vec<Entry>,
    /// the modules that own what stands in `outside`, sorted
    pub modules: Vec<String>,
    /// every item of another module that an item of this file needs: its module, by its number in `modules`, and its name
    /// ([`Entry::name`]); sorted
    pub outside: Vec<(u32, String)>,
}

impl Directory {
    pub fn encode(&self) -> Vec<u8> {
        let mut out = MAGIC.to_vec();
        put_uint(&mut out, self.modules.len() as u64);
        for module in &self.modules {
            put_str(&mut out, module);
        }
        put_uint(&mut out, self.outside.len() as u64);
        for (module, name) in &self.outside {
            put_uint(&mut out, u64::from(*module));
            put_str(&mut out, name);
        }
        put_uint(&mut out, self.items.len() as u64);
        for item in &self.items {
            put_uint(&mut out, item.begins as u64);
            put_str(&mut out, &item.name);
            // (0: a data declaration; 1: a record; from 2 on: a definition's place and 2)
            put_uint(
                &mut out,
                match item.kind {
                    Kind::Data => 0,
                    Kind::Record => 1,
                    Kind::Definition(place) => u64::from(place) + 2,
                },
            );
            put_uint(&mut out, u64::from(item.statement.is_some()));
            let alone = (item.statement.iter()).flat_map(|s| [&s.here, &s.outside]);
            for needs in [&item.here, &item.outside].into_iter().chain(alone) {
                put_uint(&mut out, needs.len() as u64);
                for need in needs {
                    put_uint(&mut out, u64::from(*need));
                }
            }
            if let Some(statement) = &item.statement {
                put_uint(&mut out, statement.rests_on.len() as u64);
                for axiom in &statement.rests_on {
                    put_str(&mut out, axiom);
                }
            }
        }
        out
    }

    /// Which of the file's items MAY REST on something that is marked: an item one of whose needs in another module `marked` says yes of (asked by that
    /// module's name and the item's), or one of whose needs in this file may rest so. By the items' numbers in the body.
    ///
    /// What an item needs holds all that it mentions, so an item that truly rests on a marked one is among these. Needs hold partners too, so the answer may hold more.
    pub fn may_rest(&self, marked: &dyn Fn(&str, &str) -> bool) -> Vec<bool> {
        let beyond: Vec<bool> = (self.outside.iter())
            .map(|(module, name)| marked(&self.modules[*module as usize], name))
            .collect();
        // (needs may run in a circle, so the marks are carried back along them, each item once)
        let mut needed_by: Vec<Vec<u32>> = vec![Vec::new(); self.items.len()];
        // (an item's number is counted in 32 bits, as the lists of needs keep it, and never cut to them)
        for (k, item) in (0u32..).zip(&self.items) {
            for &j in &item.here {
                needed_by[j as usize].push(k);
            }
        }
        let mut may = vec![false; self.items.len()];
        let mut todo: Vec<u32> = ((0u32..).zip(&self.items))
            .filter(|(_, item)| item.outside.iter().any(|&o| beyond[o as usize]))
            .map(|(k, _)| k)
            .collect();
        while let Some(k) = todo.pop() {
            if !std::mem::replace(&mut may[k as usize], true) {
                todo.extend(&needed_by[k as usize]);
            }
        }
        may
    }

    /// The directory that `bytes` hold. It is held to its own shape: every number that points into a list points at an entry of it.
    pub fn decode(bytes: &[u8]) -> Result<Directory, String> {
        let mut r = Reader { bytes, pos: 0 };
        if r.take(4)? != MAGIC {
            return Err("the directory does not begin with ADR2: the file is damaged".into());
        }
        // (a count is no more than the bytes that are left: nothing is reserved for a count that a damaged file states)
        fn count(r: &mut Reader<'_>) -> Result<usize, String> {
            let n = r.uint()?;
            match usize::try_from(n) {
                Ok(n) if n <= r.bytes.len() - r.pos => Ok(n),
                _ => Err("the directory counts more entries than it has bytes".into()),
            }
        }
        // (a number that 32 bits cannot say points at no entry, however long the list: it is never cut to them)
        fn below(r: &mut Reader<'_>, bound: usize) -> Result<u32, String> {
            let n = r.uint()?;
            match u32::try_from(n) {
                Ok(at) if (at as usize) < bound => Ok(at),
                _ => Err(format!("the directory points at entry {n} of {bound}")),
            }
        }
        let modules = (0..count(&mut r)?)
            .map(|_| r.str().map(str::to_string))
            .collect::<Result<Vec<_>, _>>()?;
        let outside = (0..count(&mut r)?)
            .map(|_| Ok((below(&mut r, modules.len())?, r.str()?.to_string())))
            .collect::<Result<Vec<_>, String>>()?;
        let n = count(&mut r)?;
        let mut items = Vec::with_capacity(n);
        for _ in 0..n {
            let begins = r.size()?;
            let name = r.str()?.to_string();
            let kind = match r.uint()? {
                0 => Kind::Data,
                1 => Kind::Record,
                place => Kind::Definition(
                    u32::try_from(place - 2).map_err(|_| "a place past the last id".to_string())?,
                ),
            };
            let stated = below(&mut r, 2)? == 1;
            let list = |r: &mut Reader<'_>, of: usize| {
                (0..count(r)?)
                    .map(|_| below(r, of))
                    .collect::<Result<Vec<_>, _>>()
            };
            let (here, needs) = (list(&mut r, n)?, list(&mut r, outside.len())?);
            let statement = match stated {
                false => None,
                true => Some(Statement {
                    here: list(&mut r, n)?,
                    outside: list(&mut r, outside.len())?,
                    rests_on: (0..count(&mut r)?)
                        .map(|_| r.str().map(str::to_string))
                        .collect::<Result<_, _>>()?,
                }),
            };
            items.push(Entry {
                begins,
                name,
                kind,
                here,
                outside: needs,
                statement,
            });
        }
        match r.pos == bytes.len() {
            true => Ok(Directory {
                items,
                modules,
                outside,
            }),
            false => {
                Err("the directory has bytes after its last entry: the file is damaged".into())
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn one() -> Directory {
        Directory {
            items: vec![Entry {
                begins: 0,
                name: "M.x".into(),
                kind: Kind::Definition(0),
                here: vec![0],
                outside: vec![0],
                statement: None,
            }],
            modules: vec!["N".into()],
            outside: vec![(0, "N.y".into())],
        }
    }

    /// `bytes`, with the number `to` written where the one byte at `at` was.
    fn with(bytes: &[u8], at: usize, to: u64) -> Vec<u8> {
        let mut out = bytes[..at].to_vec();
        put_uint(&mut out, to);
        out.extend(&bytes[at + 1..]);
        out
    }

    /// A number that points into a list is held to the list as the whole number. 2³², whose low 32 bits are 0, points at no entry of a
    /// list of one; it was read as the entry 0 before.
    #[test]
    fn a_directory_is_read_back_and_a_pointer_of_more_than_32_bits_is_refused_and_never_cut_to_them()
     {
        let bytes = one().encode();
        assert_eq!(Directory::decode(&bytes), Ok(one()));
        // (the bytes: ADR2, 1 module, "N"; 1 outside: the module 0, "N.y"; 1 item: begins 0, "M.x", kind 2, not stated, here [0], outside [0])
        let module_of_the_outside = 4 + 1 + 2 + 1;
        let (need_here, need_outside) = (bytes.len() - 3, bytes.len() - 1);
        assert_eq!(
            [
                bytes[module_of_the_outside],
                bytes[need_here],
                bytes[need_outside]
            ],
            [0, 0, 0]
        );
        for at in [module_of_the_outside, need_here, need_outside] {
            for to in [1 << 32, (1 << 32) + (1 << 40), u64::MAX] {
                let said = Directory::decode(&with(&bytes, at, to));
                assert_eq!(
                    said,
                    Err(format!("the directory points at entry {to} of 1")),
                    "{at}"
                );
            }
            assert_eq!(
                Directory::decode(&with(&bytes, at, 1)),
                Err("the directory points at entry 1 of 1".to_string())
            );
        }
    }

    /// A count is held to the bytes that are left, as the whole number.
    #[test]
    fn a_count_of_more_entries_than_bytes_is_refused_whatever_its_low_bits() {
        let bytes = one().encode();
        for to in [(1 << 32) + 1, u64::MAX] {
            assert_eq!(
                Directory::decode(&with(&bytes, 4, to)),
                Err("the directory counts more entries than it has bytes".to_string())
            );
        }
    }
}
