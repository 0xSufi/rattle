// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

// A program that doesn't end. The harness has to stop it and count a timeout.
fn main() {
    let mut turns = 0u64;
    loop {
        turns = turns.wrapping_add(1);
        if turns == u64::MAX {
            println!("checksum {}", turns);
        }
        std::thread::sleep(std::time::Duration::from_millis(50));
    }
}
