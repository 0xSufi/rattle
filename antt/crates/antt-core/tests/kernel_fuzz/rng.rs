// SPDX-License-Identifier: Apache-2.0

//! The numbers that choose a mutant. A mutant is a function of the seed and its own number alone, so that a run can be
//! cut into shares and any one mutant made again.

/// SplitMix64.
pub struct Rng(u64);

fn mixed(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

impl Rng {
    /// The stream of mutant `n` under `seed`.
    pub fn of(seed: u64, n: u64) -> Rng {
        Rng(mixed(seed ^ 0x6A09_E667_F3BC_C908).wrapping_add(mixed(n.wrapping_add(1))))
    }

    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        mixed(self.0)
    }

    /// A number below `n`, which is not 0.
    pub fn below(&mut self, n: usize) -> usize {
        (self.next() % (n as u64)) as usize
    }

    /// True `k` times in `of`.
    pub fn chance(&mut self, k: usize, of: usize) -> bool {
        self.below(of) < k
    }

    pub fn pick<'a, T>(&mut self, all: &'a [T]) -> Option<&'a T> {
        match all.len() {
            0 => None,
            n => Some(&all[self.below(n)]),
        }
    }
}

/// FNV-1a, for the planted faults: they go by what a frame holds.
pub fn fnv(bytes: &[u8]) -> u64 {
    let mut h = 0xCBF2_9CE4_8422_2325u64;
    for b in bytes {
        h = (h ^ u64::from(*b)).wrapping_mul(0x0000_0100_0000_01B3);
    }
    h
}
