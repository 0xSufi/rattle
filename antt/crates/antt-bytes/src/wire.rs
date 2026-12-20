// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The interface of kernels, and the bytes that cross it (`docs/kernel/wire.md`).

pub trait Kernel: Send + Sync {
    fn connect(&self) -> Box<dyn Door>;
}

pub trait Door: Send {
    /// `false`: the bytes are no frame.
    fn exchange(&mut self, frame: &[u8], floor: usize, answer: &mut Vec<u8>) -> bool;
}

/// What a part is.
pub mod part {
    /// an item that the kernel has built in, by its name there
    pub const BUILT_IN: u8 = 0;
    /// plus the item's table
    pub const DEF: u8 = 1;
    /// a body for a definition that has none yet
    pub const GIVE: u8 = 4;
    pub const JUDGE: u8 = 5;
    pub const LITERALS: u8 = 6;
    pub const OPERATION: u8 = 7;
    pub const NO_BODY: u8 = 8;
    /// check a term against the type of a definition, and keep nothing
    pub const FITS: u8 = 9;
    /// added to `DEF` and `GIVE`
    pub const ON_TRUST: u8 = 16;
}

#[inline]
pub fn put(out: &mut Vec<u8>, n: impl Into<u128>) {
    let mut n = n.into();
    while n >= 0x80 {
        out.push(n.to_le_bytes()[0] | 0x80);
        n >>= 7;
    }
    out.push(n.to_le_bytes()[0]);
}

/// The bytes of a frame that are still to be read. `None`: they are not what was to come.
pub struct Bytes<'a>(pub &'a [u8]);

impl<'a> Bytes<'a> {
    #[inline]
    pub fn byte(&mut self) -> Option<u8> {
        let (first, rest) = self.0.split_first()?;
        self.0 = rest;
        Some(*first)
    }

    #[inline]
    pub fn small(&mut self) -> Option<u32> {
        match *self.0 {
            [b, ref rest @ ..] if b < 0x80 => {
                self.0 = rest;
                Some(b.into())
            }
            _ => self.number(),
        }
    }

    pub fn number<T: TryFrom<u128>>(&mut self) -> Option<T> {
        let mut n = 0u128;
        for shift in (0..128).step_by(7) {
            let b = self.byte()?;
            n |= u128::from(b & 0x7f).checked_shl(shift)?;
            if b < 0x80 {
                return T::try_from(n).ok();
            }
        }
        None
    }

    #[inline]
    pub fn bytes(&mut self) -> Option<&'a [u8]> {
        let len = self.number()?;
        let (these, rest) = self.0.split_at_checked(len)?;
        self.0 = rest;
        Some(these)
    }
}

/// Goes over so many nodes. `named` gets the items that they name, each by its table and number, and whether as a symbol; `bound` the distance to each part that stands under a binder or is a field's type, and `None` after each node.
pub fn skim(
    b: &mut Bytes<'_>,
    nodes: u32,
    mut named: impl FnMut((u8, u32), bool),
    mut bound: impl FnMut(Option<u32>),
) -> Option<()> {
    let skip = |b: &mut Bytes<'_>, n: u32| (0..n).try_for_each(|_| b.small().map(drop));
    let (mut names, mut levels) = (0, 0);
    let mut name = |b: &mut Bytes<'_>| {
        if b.small()? == names {
            names += 1;
            b.bytes()?;
        }
        Some(())
    };
    let mut level = |b: &mut Bytes<'_>| {
        if b.small()? == levels {
            levels += 1;
            b.number::<u64>()?;
            (0..2 * u64::from(b.small()?)).try_for_each(|_| b.number::<u64>().map(drop))?;
        }
        Some(())
    };
    for here in 0..nodes {
        let mut under = |b: &mut Bytes<'_>| {
            let back = b.small().filter(|back| (1..=here).contains(back))?;
            bound(Some(back));
            Some(())
        };
        match b.byte()? {
            7 | 3 | 20..=22 | 32 => skip(b, 2)?,
            0 | 25 | 36 | 37 => skip(b, 1)?,
            tag @ (1 | 11 | 13..=15) => {
                named((u8::from(tag > 1) + u8::from(tag == 15), b.small()?), false);
                skip(b, u32::from(matches!(tag, 11 | 13 | 14)))?;
                (0..b.small()?).try_for_each(|_| level(b))?;
            }
            12 => {
                named((1, b.small()?), false);
                let fields = (b.small()?, b.small()?).1;
                skip(b, fields)?;
            }
            49 => named((0, b.small()?), true),
            4 => level(b)?,
            8 => (0..b.small()?).try_for_each(|_| name(b).and(under(b)))?,
            9 => (0..b.small()?).try_for_each(|_| name(b).and(skip(b, 1)))?,
            10 => skip(b, 1).and(name(b))?,
            2 => name(b).and(skip(b, 2)).and(under(b))?,
            5 => name(b).and(skip(b, 1)).and(under(b))?,
            6 | 27..=29 | 31 | 33 => name(b).and(under(b))?,
            30 => skip(b, 1).and(under(b))?,
            48 => _ = (b.bytes()?, b.bytes()?),
            16..=19 | 23 | 24 | 26 => {}
            35 => skip(b, 3)?,
            39 | 40 | 43 => skip(b, 4)?,
            34 | 38 | 41 | 42 | 44..=47 | 50 => {
                let parts = b.small()?;
                skip(b, parts)?;
            }
            _ => return None,
        }
        bound(None);
    }
    Some(())
}

#[cfg(test)]
mod tests {
    use super::{Bytes, put};

    /// Each byte is the low seven bits of what is left, whatever stands above them; a reader that asks for fewer bits than the number has
    /// gets nothing, and never its low bits.
    #[test]
    fn a_number_is_written_seven_bits_to_a_byte_and_read_back_whole_or_not_at_all() {
        for n in [
            0u128,
            0x7f,
            0x80,
            u128::from(u32::MAX),
            u128::from(u32::MAX) + 2,
            u128::from(u64::MAX),
            u128::from(u64::MAX) + 2,
            u128::MAX,
        ] {
            let mut out = Vec::new();
            put(&mut out, n);
            assert_eq!(Bytes(&out).number::<u128>(), Some(n));
            assert_eq!(Bytes(&out).number::<u64>(), u64::try_from(n).ok(), "{n}");
            assert_eq!(Bytes(&out).number::<u32>(), u32::try_from(n).ok(), "{n}");
        }
        let mut out = Vec::new();
        put(&mut out, 300u32);
        assert_eq!(out, [0xac, 0x02]);
    }
}
