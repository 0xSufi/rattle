// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The files in which builds of antt meet: checked files, parts, and what a module shows to its importers. It holds layouts, their readers and
//! their writers, over `antt-bytes`, and links no kernel and no elaborator.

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

pub mod archive;
pub mod directory;
pub mod envelope;
pub mod head;
pub mod parts;
pub mod rows;

use antt_bytes::{atoms, bytes, checksum, hash, made, reads, span};
