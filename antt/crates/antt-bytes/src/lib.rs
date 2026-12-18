// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The bytes of terms, in a file and on the wire, and what goes with them: names, places, reads and sums. It links no kernel, no elaborator and
//! no outside crate but beneath SHA-256.

#![forbid(unsafe_code)]
// A count is never cut to fewer bits without a word here (docs/narrowing-casts.md): outside the tests a narrowing `as` does not compile.
#![cfg_attr(
    not(test),
    deny(
        clippy::cast_possible_truncation,
        clippy::cast_possible_wrap,
        clippy::cast_sign_loss
    )
)]

pub mod atoms;
pub mod bytes;
pub mod checksum;
pub mod hash;
pub mod items;
pub mod made;
pub mod reads;
pub mod span;
pub mod straight;
pub mod wire;

use antt_appendvec::sha_ni::compress as sha256_by_the_cpu;
