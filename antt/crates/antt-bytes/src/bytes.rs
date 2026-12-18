// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Numbers, texts and runs of bytes, as the sections of a checked file have them.

#[inline]
pub fn put_uint(out: &mut Vec<u8>, mut v: u64) {
    loop {
        let b = v.to_le_bytes()[0] & 0x7f;
        v >>= 7;
        if v == 0 {
            out.push(b);
            return;
        }
        out.push(b | 0x80);
    }
}

#[inline]
pub fn put_bytes(out: &mut Vec<u8>, b: &[u8]) {
    put_uint(out, b.len() as u64);
    out.extend_from_slice(b);
}

#[inline]
pub fn put_str(out: &mut Vec<u8>, s: &str) {
    put_bytes(out, s.as_bytes());
}

/// A number of a file as a place in a list, or as a count of what a list holds. Where the machine's words are shorter than 64 bits, one that does
/// not fit is past every list's end; it is never cut to its low bits, which would be another place.
#[inline]
pub fn place(n: u64) -> usize {
    usize::try_from(n).unwrap_or(usize::MAX)
}

/// A cursor over a binary body (the pack's; the artifact's reads blob borrows it).
pub struct Reader<'a> {
    pub bytes: &'a [u8],
    pub pos: usize,
}

impl<'a> Reader<'a> {
    #[inline]
    pub fn take(&mut self, n: usize) -> Result<&'a [u8], String> {
        if self.bytes.len() - self.pos < n {
            return Err(format!("cut short at byte {}", self.pos));
        }
        let s = &self.bytes[self.pos..self.pos + n];
        self.pos += n;
        Ok(s)
    }
    #[inline]
    pub fn uint(&mut self) -> Result<u64, String> {
        match self.bytes.get(self.pos) {
            Some(&b) if b < 0x80 => {
                self.pos += 1;
                Ok(u64::from(b))
            }
            _ => self.long_uint(),
        }
    }
    fn long_uint(&mut self) -> Result<u64, String> {
        let mut v: u64 = 0;
        let mut shift = 0;
        loop {
            let b = self.take(1)?[0];
            if shift >= 64 {
                return Err(format!("an integer too long at byte {}", self.pos));
            }
            v |= u64::from(b & 0x7f) << shift;
            if b & 0x80 == 0 {
                return Ok(v);
            }
            shift += 7;
        }
    }
    #[inline]
    pub fn hash(&mut self) -> Result<[u8; 32], String> {
        let mut h = [0u8; 32];
        h.copy_from_slice(self.take(32)?);
        Ok(h)
    }
    /// A number that is a count, a length or a place: the next number as the machine's word. An error where it does not fit one, so that it is
    /// never cut to what does.
    #[inline]
    pub fn size(&mut self) -> Result<usize, String> {
        let v = self.uint()?;
        usize::try_from(v).map_err(|_| format!("{v} before byte {} is no size here", self.pos))
    }
    #[inline]
    pub fn bytes(&mut self) -> Result<&'a [u8], String> {
        let n = self.size()?;
        self.take(n)
    }
    #[inline]
    pub fn str(&mut self) -> Result<&'a str, String> {
        let b = self.bytes()?;
        std::str::from_utf8(b)
            .map_err(|_| format!("a string that is not UTF-8 before byte {}", self.pos))
    }
}

/// Moves `list` to a block of its own size, for lists of which a check keeps very many. `shrink_to_fit` is not enough: mimalloc leaves a block
/// as it is unless it shrinks to less than half.
pub fn fit<T>(list: &mut Vec<T>) {
    if list.len() < list.capacity() {
        let mut fitted = Vec::with_capacity(list.len());
        fitted.append(list);
        *list = fitted;
    }
}

#[cfg(test)]
mod tests {
    use super::{Reader, place, put_uint};

    fn reader(numbers: &[u64], rest: &[u8]) -> Vec<u8> {
        let mut out = Vec::new();
        numbers.iter().for_each(|n| put_uint(&mut out, *n));
        out.extend_from_slice(rest);
        out
    }

    /// The low seven bits of each step are written, whatever stands above them, and read back to the number.
    #[test]
    fn a_number_is_written_seven_bits_to_a_byte_and_read_back_whole() {
        for n in [
            0,
            0x7f,
            0x80,
            0x1234_5678,
            u64::from(u32::MAX),
            u64::from(u32::MAX) + 1,
            (1 << 32) + 7,
            u64::MAX,
        ] {
            let bytes = reader(&[n], &[]);
            assert_eq!(
                bytes.len(),
                ((64 - n.leading_zeros()).max(1) as usize).div_ceil(7)
            );
            assert_eq!(
                Reader {
                    bytes: &bytes,
                    pos: 0
                }
                .uint(),
                Ok(n),
                "{n}"
            );
        }
        assert_eq!(reader(&[300], &[]), [0xac, 0x02]);
    }

    /// A length is the whole number that the file says: one within the text is taken, and one of 2³² + 3 is past the end of a text
    /// that has three more bytes, where its low 32 bits would be the three.
    #[test]
    fn a_length_within_the_text_is_taken_and_one_of_more_than_32_bits_is_never_cut_to_them() {
        let bytes = reader(&[3], b"abc");
        assert_eq!(
            Reader {
                bytes: &bytes,
                pos: 0
            }
            .bytes(),
            Ok(&b"abc"[..])
        );
        let bytes = reader(&[(1 << 32) + 3], b"abc");
        let mut r = Reader {
            bytes: &bytes,
            pos: 0,
        };
        assert!(r.bytes().is_err_and(|e| e.starts_with("cut short")));
        let mut r = Reader {
            bytes: &bytes,
            pos: 0,
        };
        assert_eq!(r.size(), Ok((1usize << 32) + 3));
    }

    /// A number as a place: itself where the machine's word holds it, and else past every list's end.
    #[test]
    fn a_place_is_the_number_or_past_every_end() {
        assert_eq!(place(0), 0);
        assert_eq!(place(u64::from(u32::MAX) + 1), u32::MAX as usize + 1);
        assert_eq!(place(u64::MAX), usize::MAX);
        let none: [u8; 4] = [0; 4];
        assert_eq!(none.get(place((1 << 32) + 1)), None);
    }
}
