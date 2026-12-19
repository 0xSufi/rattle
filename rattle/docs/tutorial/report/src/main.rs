// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

use readings::{count_above, one_per_ten};

fn main() {
    let readings = vec![12, 17, 25, 31, 38];
    println!("{} of {} readings are above 20", count_above(&readings, 20), readings.len());
    match one_per_ten(readings) {
        Some(kept) => println!("One per ten: {kept:?}"),
        None => println!("The readings are out of order"),
    }
}
