// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// A program that both compilers of the self-test accept, and that ends with the line every program ends with.
fn main() {
    let total: u32 = (1..=4).sum();
    println!("1 {}", total);
    println!("checksum {}", total.wrapping_mul(2654435761));
}
