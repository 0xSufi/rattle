// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// A program that panics under rustc before its end. A generated program never should, so the harness has to
// count this one with those that rustc rejects.
fn main() {
    let values = vec![1u8, 2, 3];
    let at = values.len() + 4;
    println!("1 {}", values[at]);
    println!("checksum 1");
}
