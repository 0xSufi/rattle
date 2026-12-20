// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

fn average(readings: &[u32]) -> u32 {
    let mut total = 0;
    for reading in readings {
        total += reading;
    }
    total / readings.len() as u32
}

fn main() {
    let readings = [18, 21, 24];
    println!("The average of {} readings is {}", readings.len(), average(&readings));
}
