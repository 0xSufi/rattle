// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// RATTLE-REJECTS. Not a miscompilation: the library lacks `wrapping_div_euclid` and `wrapping_rem_euclid` on every
// integer type. docs/REFERENCE.md says that the library lacks the rarer methods of its types, without naming these.
// From seed 58. With `--features=-wrapping_euclid` the generator writes the plain wrapping division in their place.

fn main() {
    let least = i64::MIN;
    println!("{} {}", least.wrapping_div_euclid(-1), least.wrapping_rem_euclid(-1));
    println!("{} {}", (-7i64).wrapping_div_euclid(3), (-7i64).wrapping_rem_euclid(3));
    println!("{} {}", 7u8.wrapping_div_euclid(3), 7u8.wrapping_rem_euclid(3));
    println!("checksum 0");
}
