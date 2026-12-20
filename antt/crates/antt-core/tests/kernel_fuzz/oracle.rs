// SPDX-License-Identifier: Apache-2.0

//! The oracle: one text, each kernel behind a fresh session under the same limits, and what the two answers say of
//! each other. The sessions are made as `antt-core` makes them for `--kernel new` and `--kernel proved`.
//!
//! The two are compared by yes and no alone. The proved kernel may name another kind for a refusal, and it meets
//! limits where the other answers (docs/kernel/proved.md), so a kind is never compared and a limit is no answer.
//! A session stops at the first item that is refused. So the two also disagree if they stop at different items and the
//! one that stopped first did so with a no: the other said yes to that item.

use crate::rng::fnv;
use antt_core::Far;
use antt_terms::store::{Limits, ResourceLimitExceeded};
use antt_terms::syntax::ArenaCapacity;
use antt_terms::trust::TrustedAdmission;
use antt_terms::{ErrorKind, Globals, StackBudget};
use antt_text::door::{Door, Kernel, client::Client};
use antt_text::{FrontErrorKind, Session};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::sync::atomic::{AtomicBool, AtomicU8, AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Which {
    Judge,
    Proved,
}

impl Which {
    pub const BOTH: [Which; 2] = [Which::Judge, Which::Proved];

    pub fn name(self) -> &'static str {
        match self {
            Which::Judge => "judge",
            Which::Proved => "proved",
        }
    }

    pub fn named(name: &str) -> Option<Which> {
        Which::BOTH.into_iter().find(|it| it.name() == name)
    }
}

/// A fault that is planted in one kernel, for the tests of this program. It goes by what a frame that asks for a
/// check holds: one such frame in `Plant::one_in` shows the fault.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Plant {
    /// The kernel says yes where it would say no, and then yes to all that the session asks.
    Accepts(Which),
    /// The kernel says no where it would say yes.
    Refuses(Which),
    /// The kernel panics.
    Panics(Which),
    /// The kernel ends its process.
    Dies(Which),
    /// The kernel does not come back.
    Hangs(Which),
}

impl Plant {
    pub const ALL: [(&'static str, Plant); 10] = [
        ("judge-accepts", Plant::Accepts(Which::Judge)),
        ("judge-refuses", Plant::Refuses(Which::Judge)),
        ("judge-panics", Plant::Panics(Which::Judge)),
        ("judge-dies", Plant::Dies(Which::Judge)),
        ("judge-hangs", Plant::Hangs(Which::Judge)),
        ("proved-accepts", Plant::Accepts(Which::Proved)),
        ("proved-refuses", Plant::Refuses(Which::Proved)),
        ("proved-panics", Plant::Panics(Which::Proved)),
        ("proved-dies", Plant::Dies(Which::Proved)),
        ("proved-hangs", Plant::Hangs(Which::Proved)),
    ];

    fn one_in(self) -> u64 {
        match self {
            Plant::Accepts(_) | Plant::Refuses(_) => 2,
            Plant::Panics(_) => 8,
            Plant::Dies(_) | Plant::Hangs(_) => 64,
        }
    }

    pub fn named(name: &str) -> Option<Plant> {
        Plant::ALL.iter().find(|it| it.0 == name).map(|it| it.1)
    }

    pub fn name(self) -> &'static str {
        Plant::ALL.iter().find(|it| it.1 == self).expect("listed").0
    }

    fn which(self) -> Which {
        match self {
            Plant::Accepts(it)
            | Plant::Refuses(it)
            | Plant::Panics(it)
            | Plant::Dies(it)
            | Plant::Hangs(it) => it,
        }
    }
}

/// The limits of each task, and the nodes of a session's arena.
#[derive(Clone, Copy, Debug)]
pub struct Bounds {
    pub steps: u64,
    pub bytes: u64,
    pub nodes: usize,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub enum Said {
    Yes,
    /// The kernel refused an item: the kind, as the session names it.
    No(String),
    /// The text was refused with no kernel's no: by the reader, the scope checker or the session's own tables,
    /// which the two sessions share. The kind.
    Front(String),
    /// A limit was met, so there is no answer: which one.
    Limit(String),
    /// The check was ended from outside: no answer either.
    Timeout,
    /// The kernel was not asked, or its answer went with its process: the other kernel had to be ended.
    Unasked,
    /// The kernel, or the session before it, broke: a panic that is no limit, or the end of the process.
    Crash(String),
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Verdict {
    pub said: Said,
    /// the item at which the session stopped
    pub item: Option<String>,
    /// where in the text it stopped
    pub at: Option<usize>,
    /// how many frames asked the kernel for a check
    pub frames: u64,
}

impl Verdict {
    fn of(said: Said) -> Verdict {
        Verdict {
            said,
            item: None,
            at: None,
            frames: 0,
        }
    }

    pub fn crash(why: String) -> Verdict {
        Verdict::of(Said::Crash(why))
    }

    pub fn timeout() -> Verdict {
        Verdict::of(Said::Timeout)
    }

    pub fn unasked() -> Verdict {
        Verdict::of(Said::Unasked)
    }

    pub fn is_yes(&self) -> bool {
        self.said == Said::Yes
    }

    /// One word for what was said, and the kind where there is one.
    pub fn kind(&self) -> String {
        match &self.said {
            Said::Yes => "yes".into(),
            Said::No(kind) => kind.clone(),
            Said::Front(kind) => format!("front:{kind}"),
            Said::Limit(which) => format!("limit:{which}"),
            Said::Timeout => "timeout".into(),
            Said::Unasked => "unasked".into(),
            Said::Crash(_) => "crash".into(),
        }
    }

    /// For a log: on one line, with no tab.
    pub fn shown(&self) -> String {
        let item = (self.item.as_deref()).map_or(String::new(), |it| format!(" at `{it}`"));
        let said = match &self.said {
            Said::Yes => "yes".to_string(),
            Said::No(kind) => format!("no {kind}{item}"),
            Said::Front(kind) => format!("refused by the front end {kind}{item}"),
            Said::Limit(which) => format!("limit {which}{item}"),
            Said::Timeout => "timeout".to_string(),
            Said::Unasked => "not asked".to_string(),
            Said::Crash(why) => format!("crash: {why}"),
        };
        said.replace(['\t', '\n', '\r'], " ")
    }

    /// For another process of this program: one line.
    pub fn written(&self) -> String {
        let clean = |it: &str| it.replace(['\t', '\n', '\r'], " ");
        let (tag, detail) = match &self.said {
            Said::Yes => ("yes", ""),
            Said::No(it) => ("no", &**it),
            Said::Front(it) => ("front", &**it),
            Said::Limit(it) => ("limit", &**it),
            Said::Timeout => ("timeout", ""),
            Said::Unasked => ("unasked", ""),
            Said::Crash(it) => ("crash", &**it),
        };
        format!(
            "VERDICT\t{tag}\t{}\t{}\t{}\t{}",
            clean(detail),
            self.item.as_deref().map_or(String::new(), clean),
            self.at.map_or(String::new(), |it| it.to_string()),
            self.frames
        )
    }

    pub fn read(line: &str) -> Option<Verdict> {
        let mut fields = line.strip_prefix("VERDICT\t")?.split('\t');
        let (tag, detail) = (fields.next()?, fields.next()?.to_string());
        let said = match tag {
            "yes" => Said::Yes,
            "no" => Said::No(detail),
            "front" => Said::Front(detail),
            "limit" => Said::Limit(detail),
            "timeout" => Said::Timeout,
            "unasked" => Said::Unasked,
            "crash" => Said::Crash(detail),
            _ => return None,
        };
        let item = Some(fields.next()?.to_string()).filter(|it| !it.is_empty());
        let at = fields.next()?.parse().ok();
        let frames = fields.next()?.parse().ok()?;
        Some(Verdict {
            said,
            item,
            at,
            frames,
        })
    }
}

/// What a kernel was asked through its doors in one session.
#[derive(Default)]
struct Tally {
    /// the frames that asked for a check
    frames: AtomicU64,
    /// the first byte of the answer to the last of them: 0 yes, 1 the two sides differ, 2 no, 3 a limit
    last: AtomicU8,
    /// a planted fault has made the kernel say yes to all
    gone: AtomicBool,
}

struct Watched<K> {
    inner: K,
    tally: Arc<Tally>,
    plant: Option<Plant>,
}

struct WatchedDoor {
    inner: Box<dyn Door>,
    tally: Arc<Tally>,
    plant: Option<Plant>,
}

impl<K: Kernel> Kernel for Watched<K> {
    fn connect(&self) -> Box<dyn Door> {
        Box::new(WatchedDoor {
            inner: self.inner.connect(),
            tally: self.tally.clone(),
            plant: self.plant,
        })
    }
}

/// A yes that names no read (docs/kernel/wire.md).
const YES: [u8; 5] = [0, 0, 7, 0, 0];
/// A no of the kind `TypeMismatch`.
const NO: [u8; 18] = *b"\x02\x0cTypeMismatch\x00\x07\x00\x00";
/// The two limits of a frame that is not checked: each the largest number.
const NO_LIMITS: [u8; 20] = [
    255, 255, 255, 255, 255, 255, 255, 255, 255, 1, 255, 255, 255, 255, 255, 255, 255, 255, 255, 1,
];

impl Door for WatchedDoor {
    fn exchange(&mut self, frame: &[u8], floor: usize, answer: &mut Vec<u8>) -> bool {
        if self.tally.gone.load(Relaxed) {
            answer.extend(YES);
            return true;
        }
        let from = answer.len();
        let whole = self.inner.exchange(frame, floor, answer);
        if !whole || frame.starts_with(&NO_LIMITS) || answer.len() <= from {
            return whole;
        }
        let hit = self
            .plant
            .is_some_and(|it| fnv(frame).is_multiple_of(it.one_in()));
        match (self.plant, answer[from]) {
            (Some(Plant::Accepts(_)), 2) if hit => {
                answer.truncate(from);
                answer.extend(YES);
                self.tally.gone.store(true, Relaxed);
            }
            (Some(Plant::Refuses(_)), 0) if hit => {
                answer.truncate(from);
                answer.extend(NO);
            }
            (Some(Plant::Panics(_)), _) if hit => panic!("a planted fault: the kernel panics"),
            (Some(Plant::Dies(_)), _) if hit => std::process::exit(70),
            (Some(Plant::Hangs(_)), _) if hit => loop {
                std::thread::sleep(std::time::Duration::from_secs(1));
            },
            _ => {}
        }
        self.tally.frames.fetch_add(1, Relaxed);
        self.tally.last.store(answer[from], Relaxed);
        whole
    }
}

/// What the last panic of this process said, and where.
static PANICKED: Mutex<Option<String>> = Mutex::new(None);

/// From here on a panic prints nothing: a limit is no fault, and the words of any other are kept for the verdict.
pub fn keep_panics() {
    std::panic::set_hook(Box::new(|panic| {
        if !panic.payload().is::<ResourceLimitExceeded>() {
            let said = panic.to_string().replace(['\t', '\n', '\r'], " ");
            *PANICKED.lock().unwrap_or_else(|it| it.into_inner()) = Some(said);
        }
    }));
}

/// What `which` says of `text`, in a fresh session on this thread, whose budget is `stack`.
pub fn check(
    which: Which,
    text: &str,
    bounds: Bounds,
    stack: StackBudget,
    plant: Option<Plant>,
) -> Verdict {
    let tally = Arc::new(Tally::default());
    let limits = (Limits::on(stack).with_max_steps(bounds.steps))
        .with_max_bytes(bounds.bytes)
        .with_arena(ArenaCapacity::with_nodes(bounds.nodes));
    let plant = plant.filter(|it| it.which() == which);
    let load = || {
        let g = Globals::try_with_limits(limits).map_err(|e| e.to_string())?;
        let tally = tally.clone();
        let client = match which {
            Which::Judge => {
                let inner = Far(antt_judge::Kernel::open());
                let kernel: Box<dyn Kernel> = Box::new(Watched {
                    inner,
                    tally,
                    plant,
                });
                Client::of(kernel)
            }
            // (its proof leaves out what comes on trust, so it gets each body to check)
            Which::Proved => {
                let inner = Far(antt_proved::Kernel::open());
                let kernel: Box<dyn Kernel> = Box::new(Watched {
                    inner,
                    tally,
                    plant,
                });
                Client::of(kernel).whole()
            }
        };
        let g = g.before(TrustedAdmission::granted_by_the_user(), client);
        Ok::<_, String>(Session::with_globals(g).load(text))
    };
    let ended = catch_unwind(AssertUnwindSafe(load));
    let frames = tally.frames.load(Relaxed);
    let refused = match ended {
        Err(panic) => {
            let said = match panic.downcast_ref::<ResourceLimitExceeded>() {
                Some(limit) => Said::Limit(format!("{:?}", limit.resource)),
                None => {
                    let kept = PANICKED.lock().unwrap_or_else(|it| it.into_inner()).take();
                    let words = (panic.downcast_ref::<String>().cloned())
                        .or(panic.downcast_ref::<&str>().map(|it| it.to_string()));
                    Said::Crash(kept.or(words).unwrap_or_else(|| "a panic".into()))
                }
            };
            return Verdict {
                frames,
                ..Verdict::of(said)
            };
        }
        Ok(Err(no_room)) => return Verdict::of(Said::Limit(format!("no session: {no_room}"))),
        Ok(Ok(Ok(_))) => {
            return Verdict {
                frames,
                ..Verdict::of(Said::Yes)
            };
        }
        Ok(Ok(Err(refused))) => refused,
    };
    let at_a_limit = refused.limit.is_some()
        || matches!(
            refused.kind,
            FrontErrorKind::ResourceLimit | FrontErrorKind::Kernel(ErrorKind::ResourceLimit)
        );
    let said = match refused.kind {
        _ if at_a_limit => Said::Limit(match refused.limit {
            Some(which) => format!("{which:?}"),
            None => "unnamed".into(),
        }),
        // (the session's own tables refuse in the kernel's kinds too: a name that is taken, a signature of no shape)
        FrontErrorKind::Kernel(kind) if matches!(tally.last.load(Relaxed), 1 | 2) && frames > 0 => {
            Said::No(format!("{kind:?}"))
        }
        kind => Said::Front(kind.name()),
    };
    Verdict {
        said,
        item: refused.definition,
        at: refused.span.map(|it| it.0),
        frames,
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, PartialOrd, Ord)]
pub enum Class {
    BothYes,
    BothNo,
    /// a limit or a timeout in either
    NoAnswer,
    /// the front end refused the text, or the text holds nothing to check
    Wasted,
    Disagree,
    Crash,
}

impl Class {
    pub const ALL: [Class; 6] = [
        Class::BothYes,
        Class::BothNo,
        Class::NoAnswer,
        Class::Wasted,
        Class::Disagree,
        Class::Crash,
    ];

    pub fn name(self) -> &'static str {
        match self {
            Class::BothYes => "both-yes",
            Class::BothNo => "both-no",
            Class::NoAnswer => "no-answer",
            Class::Wasted => "wasted",
            Class::Disagree => "disagree",
            Class::Crash => "crash",
        }
    }

    pub fn named(name: &str) -> Option<Class> {
        Class::ALL.into_iter().find(|it| it.name() == name)
    }

    pub fn is_a_finding(self) -> bool {
        matches!(self, Class::Disagree | Class::Crash)
    }
}

/// What the two verdicts say of each other. `block_at` gives the number of the block that holds a place in the text.
///
/// The two sessions go through the same text in the same order, and each stops at the first item that it refuses. So
/// where both stop at one definition, the two agree or not by what they say there, whatever kind or place within it
/// each names. Where they stop at different items, the one that stopped first decides: a no there is a no to an item
/// that the other kernel said yes to.
pub fn classify(
    judge: &Verdict,
    proved: &Verdict,
    block_at: impl Fn(usize) -> Option<usize>,
) -> Class {
    use Said::{Crash, Front, Limit, No, Timeout, Unasked, Yes};
    let both = [judge, proved];
    if both.iter().any(|it| matches!(it.said, Crash(_))) {
        return Class::Crash;
    }
    match (&judge.said, &proved.said) {
        // (a text with no item that a kernel is asked about)
        (Yes, Yes) if judge.frames + proved.frames == 0 => return Class::Wasted,
        (Yes, Yes) => return Class::BothYes,
        _ => {}
    }
    let no_answer = |it: &&Verdict| matches!(it.said, Limit(_) | Timeout | Unasked);
    let either_has_none = both.iter().any(no_answer);
    // where each stopped: a yes went past every item
    let place = |it: &Verdict| match it.said {
        Yes => Some(usize::MAX),
        _ => it.at.and_then(&block_at),
    };
    let (a, b) = (place(judge), place(proved));
    let neither_is_yes = !judge.is_yes() && !proved.is_yes();
    let at_one_definition = neither_is_yes && judge.item.is_some() && judge.item == proved.item;
    // (a text that begins with no declaration is refused at a place that no block holds)
    let at_one_place = neither_is_yes && judge.at.is_some() && judge.at == proved.at;
    if at_one_definition || at_one_place || (a.is_some() && a == b) {
        return match (&judge.said, &proved.said) {
            _ if either_has_none => Class::NoAnswer,
            (No(_), No(_)) => Class::BothNo,
            (Front(_), Front(_)) => Class::Wasted,
            // one kernel was asked about this item and said no, and the other was not asked: the two sessions read
            // the same text, so that should not be
            _ => Class::Disagree,
        };
    }
    let first = match (a, b) {
        (Some(a), Some(b)) if a < b => judge,
        (Some(_), Some(_)) => proved,
        // a stop with no place: a limit that came as a panic, a kernel that had to be ended
        _ if either_has_none => return Class::NoAnswer,
        _ => match (&judge.said, &proved.said) {
            (No(_), No(_)) => return Class::BothNo,
            (Front(_), Front(_)) => return Class::Wasted,
            _ => return Class::Disagree,
        },
    };
    match first.said {
        // the other went on past this item, so it said yes to it
        No(_) => Class::Disagree,
        _ if either_has_none => Class::NoAnswer,
        // the front end refused an item in one session and not in the other: that should not be either
        _ => Class::Disagree,
    }
}
