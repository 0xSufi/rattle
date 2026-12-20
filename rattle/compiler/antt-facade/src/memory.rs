// SPDX-License-Identifier: Apache-2.0

//! One bound on what the process holds while antt checks, as `antt` and `antt-core` have by `--process-memory`.
//!
//! antt's own limits count what a task counts for itself. This one goes by what the system says the whole process
//! holds, and a watcher ends the process once that is more. So a check that would pass the bound gives no verdict:
//! nothing is accepted, and nothing is refused.

use std::io::Write;

/// Names the most memory that the process may hold during a check, as antt writes a size: `15GiB`, `900MiB`.
pub(crate) const VARIABLE: &str = "RATTLE_PROCESS_MEMORY";

/// antt's exit status for "could not tell". The compiler's own are 0 and 1, so no caller takes it for a refusal.
pub(crate) const COULD_NOT_TELL: u8 = 3;

/// The bound in bytes: what [`VARIABLE`] says, or else nine tenths of the machine's memory, or of the container's.
/// There is none where the system doesn't say how much memory it has. A value that can't be read fails, since a
/// bound that was asked for mustn't be dropped silently.
pub(crate) fn most() -> Result<u64, String> {
    let Some(given) = std::env::var_os(VARIABLE) else {
        return Ok(antt_meter::default_limit().unwrap_or(u64::MAX));
    };
    let size = given.to_str().and_then(size);
    size.ok_or_else(|| {
        format!("{VARIABLE} takes a size in MiB or GiB, such as 15GiB, not {given:?}")
    })
}

fn size(text: &str) -> Option<u64> {
    let of = |unit, bits: u32| {
        // `parse` would take a sign.
        let digits = text
            .strip_suffix(unit)
            .filter(|it| it.bytes().all(|byte| byte.is_ascii_digit()))?;
        digits
            .parse::<u64>()
            .ok()
            .filter(|count| *count > 0)?
            .checked_mul(1 << bits)
    };
    of("MiB", 20).or_else(|| of("GiB", 30))
}

/// What the watcher does once the process holds more than `most` bytes. The check's thread is in the middle of
/// its work, so nothing of it is read or freed.
pub(crate) fn give_up(most: u64) -> impl FnOnce(u64) {
    move |held| {
        let line = format!(
            "error: out of room: this process holds {} MiB of memory, over its limit of {} MiB ({VARIABLE}=SIZE; by \
             default nine tenths of the machine's memory, or of the container's). The check stops here, with exit \
             status {COULD_NOT_TELL}. This is no verdict: nothing was accepted and nothing was refused. A run with more \
             room, or with fewer threads, may go through\n",
            held >> 20,
            most >> 20
        );
        _ = std::io::stderr().lock().write_all(line.as_bytes());
        antt_process_sys::exit_now(COULD_NOT_TELL)
    }
}
