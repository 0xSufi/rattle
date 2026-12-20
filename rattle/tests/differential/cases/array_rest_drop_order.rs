// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// DIFFER. Known bug: "What is left of an array after a pattern is dropped from first to last".
// rustc drops what is left from last to first: it prints 12, 13, 11, and Rattle prints 12, 11, 13.
// From seed 1413. The other programs that differed among seeds 1 to 5000 have the same pattern.

struct Noisy(u32);

impl Drop for Noisy {
    fn drop(&mut self) {
        println!("drop {}", self.0);
    }
}

fn main() {
    {
        let whole = [Noisy(11), Noisy(12), Noisy(13)];
        let [_, _middle, _] = whole;
    }
    println!("checksum 0");
}
