// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// A program that rustc rejects. The harness has to count it as a mistake of the generator's.
fn main() {
    let total: u32 = "four";
    println!("checksum {}", total);
}
