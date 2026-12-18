// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What a task counts, and its limits.

mod limits;
pub use limits::*;
pub(crate) mod table;

/// A length of a list, or a place in one, as the `u32` that a term, a table or a file keeps. One that 32 bits cannot say ends the work with
/// [`Resource::Ids`], as a list does that has no next id (`table::next_id`); it is never cut to its low bits, which are another entry's
/// number, so that one thing would be taken for another. For a count that the elaborator, a reader or a writer narrows outside the term
/// arena, which has its own refusal. The cost is one comparison. (It is not `next_id`: a count is no id of the list that is counted, and
/// may be all that 32 bits say.)
#[inline]
pub fn count32(len: usize) -> u32 {
    u32::try_from(len).unwrap_or_else(|_| table::out_of_ids(u32::MAX))
}

/// The meters of a task. Past a limit they unwind with [`ResourceLimitExceeded`].
pub trait Tables<'v> {
    /// Against the floor of the thread's stack.
    fn probe_stack(&self);
    fn step(&mut self) {
        self.step_by(1);
    }
    fn step_by(&mut self, n: u64);
    fn steps(&self) -> u64;
    /// From now on the task is refused past `to` steps, or past its limit, if that is less.
    fn set_step_ceiling(&mut self, to: u64);
    /// Bytes that the caller holds on the task's behalf. They are never given back.
    fn holds_outside(&mut self, bytes: u64);
}
