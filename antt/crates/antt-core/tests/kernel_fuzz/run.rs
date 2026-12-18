// SPDX-License-Identifier: Apache-2.0

//! A run: this process starts one worker process for each job, reads what each says, ends a worker that does not
//! answer in time, starts another in its place, and counts. A worker makes the mutants of its share and asks both
//! kernels about each: with `j` jobs, worker `w` makes the mutants whose numbers leave `w` when divided by `j`. So a
//! kernel that loops or brings its process down costs one mutant and is counted, and the run
//! goes on.
//!
//! A worker says one line for each thing that it does. `M n`: it makes mutant `n`. `J id` and `P id`: it asks the one
//! kernel and then the other. `R …`: what both said. `X n`: the mutator broke. `E`: its share is done. An `id` is a
//! mutant's number, or `b` and the number of a file of the corpus as it stands, which is asked about once so that the
//! run can tell how many mutants changed the answer.

use crate::corpus::Corpus;
use crate::mutate::{self, Mutant};
use crate::oracle::{self, Bounds, Class, Plant, Said, Verdict, Which};
use antt_terms::StackBudget;
use antt_text::hash::Sha256;
use std::collections::{BTreeMap, BTreeSet};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::mpsc::{RecvTimeoutError, channel};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

#[derive(Clone)]
pub struct Config {
    pub seed: u64,
    pub seconds: Option<u64>,
    pub mutants: Option<u64>,
    pub jobs: usize,
    pub out: PathBuf,
    pub corpus: Vec<PathBuf>,
    pub bounds: Bounds,
    /// the bytes of the stack of a thread that checks
    pub stack: usize,
    /// how long one kernel may take over one text
    pub timeout_ms: u64,
    pub plant: Option<Plant>,
    /// the file of the findings that are known
    pub known: Option<PathBuf>,
    /// how many findings are written out at most
    pub keep: usize,
    /// how many findings are made smaller at most, and for how long each
    pub minimize: usize,
    pub minimize_seconds: u64,
    /// the program `antt-core`, for a second opinion on a text
    pub antt_core: PathBuf,
}

impl Config {
    /// What a process that this one starts must be told, to check as this one does.
    pub fn shared(&self) -> Vec<String> {
        let mut all = vec![
            "--seed".to_string(),
            self.seed.to_string(),
            "--step-limit".into(),
            self.bounds.steps.to_string(),
            "--memory-limit".into(),
            self.bounds.bytes.to_string(),
            "--arena-nodes".into(),
            self.bounds.nodes.to_string(),
            "--stack-size".into(),
            self.stack.to_string(),
            "--timeout-ms".into(),
            self.timeout_ms.to_string(),
        ];
        if let Some(plant) = self.plant {
            all.extend(["--plant".to_string(), plant.name().to_string()]);
        }
        for root in &self.corpus {
            all.extend(["--corpus".to_string(), root.display().to_string()]);
        }
        all
    }

    pub fn timeout(&self) -> Duration {
        Duration::from_millis(self.timeout_ms)
    }
}

/// `f` on a thread whose stack has the bytes that the configuration names.
pub fn on_a_checking_thread<T: Send + 'static>(
    bytes: usize,
    f: impl FnOnce(StackBudget) -> T + Send + 'static,
) -> T {
    let thread = std::thread::Builder::new()
        .stack_size(bytes)
        .spawn(move || f(StackBudget::at_thread_entry(bytes)))
        .expect("a thread to check on");
    (thread.join()).unwrap_or_else(|panic| std::panic::resume_unwind(panic))
}

/// The text without the comments and the empty lines that begin it. A finding is known by the hash of this, so the
/// lines that this program writes above a finding do not change which text it is.
pub fn body(text: &str) -> &str {
    let mut rest = text;
    loop {
        let line = rest.split_inclusive('\n').next().unwrap_or("");
        if line.is_empty() || !(line.trim().is_empty() || line.starts_with("--")) {
            return rest;
        }
        rest = &rest[line.len()..];
    }
}

pub fn hash_of(text: &str) -> String {
    Sha256::digest(body(text).as_bytes()).to_hex()
}

/// The number of the block of `text` that holds the place `at`.
pub fn block_at(text: &str) -> impl Fn(usize) -> Option<usize> {
    let starts = Vec::from_iter(antt_text::lexer::blocks(text).into_iter().map(|it| it.0));
    move |at| starts.partition_point(|it| *it <= at).checked_sub(1)
}

/// What both kernels say of `text`, on this thread, and what that comes to.
pub fn ask(config: &Config, text: &str, stack: StackBudget) -> (Verdict, Verdict, Class) {
    let judge = oracle::check(Which::Judge, text, config.bounds, stack, config.plant);
    let proved = oracle::check(Which::Proved, text, config.bounds, stack, config.plant);
    let class = oracle::classify(&judge, &proved, block_at(text));
    (judge, proved, class)
}

/// The first line of a mutant as it is printed: where it comes from.
pub fn origin(config: &Config, corpus: &Corpus, n: u64, mutant: &Mutant) -> String {
    format!(
        "-- seed {}, mutant {n}, from {}, mutations: {}",
        config.seed,
        corpus.files[mutant.file].shown,
        mutant.ops.join(", ")
    )
}

// ---- the worker

/// Which mutants of a run a worker makes, and what it need not do again.
pub struct Share {
    pub slot: usize,
    /// the mutants up to this one are done
    pub after: Option<u64>,
    /// the files of the corpus that were asked about as they stand
    pub have: Vec<usize>,
    /// when to end, in milliseconds since 1970
    pub until: Option<u128>,
}

fn now_ms() -> u128 {
    (SystemTime::now().duration_since(UNIX_EPOCH)).map_or(0, |it| it.as_millis())
}

fn fields(v: &Verdict) -> String {
    v.written()
        .strip_prefix("VERDICT\t")
        .expect("written so")
        .to_string()
}

pub fn worker(config: &Config, share: &Share, stack: StackBudget) -> Result<(), String> {
    let corpus = Corpus::load(&config.corpus, stack)?;
    let files = corpus.files.len();
    let mut have = vec![false; files];
    for k in &share.have {
        *have.get_mut(*k).ok_or("no such file")? = true;
    }
    let out = std::io::stdout();
    let say = |line: String| {
        let mut out = out.lock();
        // (the process that reads this has gone: there is no one to work for)
        if writeln!(out, "{line}").and_then(|()| out.flush()).is_err() {
            std::process::exit(0);
        }
    };
    let asked = |id: &str, file: usize, ops: &str, text: &str| {
        let began = Instant::now();
        say(format!("J\t{id}"));
        let judge = oracle::check(Which::Judge, text, config.bounds, stack, config.plant);
        say(format!("P\t{id}"));
        let proved = oracle::check(Which::Proved, text, config.bounds, stack, config.plant);
        let class = oracle::classify(&judge, &proved, block_at(text));
        let hash = match class.is_a_finding() {
            true => hash_of(text),
            false => String::new(),
        };
        say(format!(
            "R\t{id}\t{file}\t{}\t{ops}\t{}\t{}\t{}\t{hash}",
            class.name(),
            began.elapsed().as_micros(),
            fields(&judge),
            fields(&proved)
        ));
    };
    let first = share.after.map_or(0, |it| it + 1);
    for n in first.. {
        if config.mutants.is_some_and(|most| n >= most)
            || share.until.is_some_and(|until| now_ms() >= until)
        {
            break;
        }
        if n % config.jobs as u64 != share.slot as u64 {
            continue;
        }
        let file = mutate::file_of(&corpus, config.seed, n);
        if !have[file] {
            have[file] = true;
            asked(&format!("b{file}"), file, "none", &corpus.files[file].text);
        }
        say(format!("M\t{n}\t{file}"));
        let made = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            mutate::mutant(&corpus, config.seed, n)
        }));
        match made {
            Ok(mutant) => asked(&n.to_string(), file, &mutant.ops.join(","), &mutant.text),
            Err(_) => say(format!("X\t{n}\t{file}")),
        }
    }
    say("E".into());
    Ok(())
}

// ---- one text in a process of its own

fn this_program() -> PathBuf {
    std::env::current_exe().expect("the path of this program")
}

/// The output of `command` and how it ended. `None`: it had to be ended after `limit`.
pub fn finished_within(
    mut command: Command,
    limit: Duration,
) -> Option<(String, std::process::ExitStatus)> {
    command.stdin(Stdio::null()).stdout(Stdio::piped());
    let mut child = command.spawn().expect("starting a process");
    let mut pipe = child.stdout.take().expect("its output");
    let reader = std::thread::spawn(move || {
        let mut all = Vec::new();
        _ = std::io::Read::read_to_end(&mut pipe, &mut all);
        String::from_utf8_lossy(&all).into_owned()
    });
    let began = Instant::now();
    let status = loop {
        match child.try_wait().expect("waiting for a process") {
            Some(status) => break Some(status),
            None if began.elapsed() >= limit => {
                _ = child.kill();
                _ = child.wait();
                break None;
            }
            None => std::thread::sleep(Duration::from_millis(2)),
        }
    };
    let said = reader.join().unwrap_or_default();
    status.map(|status| (said, status))
}

/// What `which` says of the text in `file`, asked in a process of its own: so a kernel that brings its process down, or
/// that does not come back, is a verdict like any other.
pub fn isolated(config: &Config, which: Which, file: &Path) -> Verdict {
    let mut command = Command::new(this_program());
    command.args(["--check-one", which.name()]).arg(file);
    command.args(config.shared()).stderr(Stdio::null());
    // (a process takes a while to start, which is none of the kernel's time)
    let limit = config.timeout() + Duration::from_secs(5);
    match finished_within(command, limit) {
        None => Verdict::timeout(),
        Some((said, status)) => match said.lines().find_map(Verdict::read) {
            Some(verdict) => verdict,
            None => Verdict::crash(format!("its process ended with no answer ({status})")),
        },
    }
}

// ---- the counts

#[derive(Default, Clone)]
pub struct OfAMutation {
    pub made: u64,
    pub reached: u64,
    pub changed: u64,
}

pub struct Finding {
    pub class: Class,
    /// `mutant 12`, or the corpus file that needed no mutation
    pub what: String,
    pub judge: Verdict,
    pub proved: Verdict,
    pub hash: String,
    pub known: bool,
    pub file: Option<PathBuf>,
}

#[derive(Default)]
pub struct Counts {
    pub mutants: u64,
    pub classes: BTreeMap<Class, u64>,
    pub known: u64,
    /// a kernel that had to be ended, for each
    pub timeouts: [u64; 2],
    /// a limit that a kernel met, by its name
    pub limits: BTreeMap<String, u64>,
    /// refused by the front end after both kernels had said yes to the items before
    pub wasted_after_checks: u64,
    pub yes_to_no: u64,
    pub no_to_yes: u64,
    /// refused as the file was, but at another item or for another reason
    pub moved: u64,
    /// the mutants of a file that got an answer as it stood
    pub comparable: u64,
    pub kinds: [BTreeMap<String, u64>; 2],
    pub mutations: BTreeMap<String, OfAMutation>,
    pub micros: u64,
    pub findings: Vec<Finding>,
    /// what both kernels say of each file of the corpus as it stands
    pub as_they_stand: BTreeMap<usize, Class>,
    pub mutator_faults: u64,
    /// a worker ended while it asked a kernel, and the kernel did not end its process when it was asked again
    pub ends_not_seen_again: u64,
    /// a worker ended while it did nothing that this program can name
    pub worker_faults: u64,
    /// each text over which a kernel had to be ended, and which kernel: a mutant by its number, so that it can be
    /// made and asked about again, or a file of the corpus as it stands
    pub ended: Vec<String>,
}

impl Counts {
    pub fn of(&self, class: Class) -> u64 {
        self.classes.get(&class).copied().unwrap_or(0)
    }

    fn add(&mut self, other: Counts) {
        fn sum<K: Ord>(into: &mut BTreeMap<K, u64>, from: BTreeMap<K, u64>) {
            for (k, n) in from {
                *into.entry(k).or_default() += n;
            }
        }
        self.mutants += other.mutants;
        sum(&mut self.classes, other.classes);
        self.known += other.known;
        self.timeouts[0] += other.timeouts[0];
        self.timeouts[1] += other.timeouts[1];
        sum(&mut self.limits, other.limits);
        self.wasted_after_checks += other.wasted_after_checks;
        self.yes_to_no += other.yes_to_no;
        self.no_to_yes += other.no_to_yes;
        self.moved += other.moved;
        self.comparable += other.comparable;
        let [judge, proved] = other.kinds;
        sum(&mut self.kinds[0], judge);
        sum(&mut self.kinds[1], proved);
        for (name, it) in other.mutations {
            let mine = self.mutations.entry(name).or_default();
            mine.made += it.made;
            mine.reached += it.reached;
            mine.changed += it.changed;
        }
        self.micros += other.micros;
        self.findings.extend(other.findings);
        self.as_they_stand.extend(other.as_they_stand);
        self.mutator_faults += other.mutator_faults;
        self.ends_not_seen_again += other.ends_not_seen_again;
        self.worker_faults += other.worker_faults;
        self.ended.extend(other.ended);
    }
}

/// What both kernels said of a file of the corpus as it stands.
#[derive(Clone)]
struct Stood {
    class: Class,
    kind: String,
    item: Option<String>,
}

/// What all jobs of a run share.
struct Shared<'a> {
    config: &'a Config,
    known: BTreeSet<String>,
    until: Option<u128>,
    /// for the lines that tell how far the run is
    mutants: AtomicU64,
    findings: AtomicU64,
    written: AtomicU64,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Doing {
    Making,
    Asking(Which),
}

/// One job: its worker processes, one after another, and what they found.
struct Job<'a> {
    shared: &'a Shared<'a>,
    slot: usize,
    counts: Counts,
    stood: BTreeMap<usize, Stood>,
    after: Option<u64>,
}

struct Answer<'a> {
    id: &'a str,
    file: usize,
    class: Class,
    mutations: String,
    micros: u64,
    judge: Verdict,
    proved: Verdict,
    hash: String,
}

impl Job<'_> {
    fn start(&self) -> Child {
        let config = self.shared.config;
        let mut command = Command::new(this_program());
        command.args(["--worker", &self.slot.to_string()]);
        command.args(["--jobs", &config.jobs.to_string()]);
        if let Some(most) = config.mutants {
            command.args(["--mutants", &most.to_string()]);
        }
        if let Some(after) = self.after {
            command.args(["--after", &after.to_string()]);
        }
        if let Some(until) = self.shared.until {
            command.args(["--until", &until.to_string()]);
        }
        if !self.stood.is_empty() {
            let have = Vec::from_iter(self.stood.keys().map(|it| it.to_string()));
            command.args(["--have", &have.join(",")]);
        }
        command.args(config.shared());
        command.stdin(Stdio::null()).stdout(Stdio::piped());
        command.spawn().expect("starting a worker")
    }

    /// The text of what `id` names, with its first line that tells where it comes from. It is made in a process of
    /// its own: the corpus is read there.
    fn text_of(&self, id: &str) -> Option<String> {
        let mut command = Command::new(this_program());
        command
            .args(["--mutant", id])
            .args(self.shared.config.shared());
        command.stderr(Stdio::null());
        let (said, status) = finished_within(command, Duration::from_secs(120))?;
        status.success().then_some(said)
    }

    fn record(&mut self, it: Answer<'_>) {
        let (shared, counts) = (self.shared, &mut self.counts);
        let as_it_stands = it.id.starts_with('b');
        if as_it_stands {
            counts.as_they_stand.insert(it.file, it.class);
            let (class, kind) = (it.class, it.judge.kind());
            let item = it.judge.item.clone();
            self.stood.insert(it.file, Stood { class, kind, item });
            // (each job asks about a file as it stands, and one of them reports a finding there)
            if !it.class.is_a_finding() || it.file % shared.config.jobs != self.slot {
                return;
            }
        } else {
            self.after = it.id.parse().ok().max(self.after);
        }
        // (a file of the corpus on which the kernels differ as it stands is counted with the mutants: it is a finding)
        counts.mutants += 1;
        shared.mutants.fetch_add(1, Relaxed);
        counts.micros += it.micros;
        let reached = !matches!(it.class, Class::Wasted);
        for (k, said) in [&it.judge, &it.proved].into_iter().enumerate() {
            *counts.kinds[k].entry(said.kind()).or_default() += 1;
            match &said.said {
                Said::Limit(which) => {
                    let name = format!("{} {which}", Which::BOTH[k].name());
                    *counts.limits.entry(name).or_default() += 1;
                }
                Said::Timeout => counts.timeouts[k] += 1,
                _ => {}
            }
        }
        if it.class == Class::Wasted && it.judge.frames + it.proved.frames > 0 {
            counts.wasted_after_checks += 1;
        }
        let mut changed = false;
        if let (false, Some(stood)) = (as_it_stands, self.stood.get(&it.file)) {
            let answered = |class| matches!(class, Class::BothYes | Class::BothNo);
            if answered(stood.class) {
                counts.comparable += 1;
            }
            match (stood.class, it.class) {
                (Class::BothYes, Class::BothNo) => counts.yes_to_no += 1,
                (Class::BothNo, Class::BothYes) => counts.no_to_yes += 1,
                (Class::BothNo, Class::BothNo)
                    if stood.kind != it.judge.kind() || stood.item != it.judge.item =>
                {
                    counts.moved += 1
                }
                _ => {}
            }
            changed = answered(stood.class) && answered(it.class) && stood.class != it.class;
        }
        for name in it.mutations.split(',').filter(|it| !it.is_empty()) {
            let of = counts.mutations.entry(name.to_string()).or_default();
            of.made += 1;
            of.reached += u64::from(reached);
            of.changed += u64::from(changed);
        }
        if !it.class.is_a_finding() {
            *counts.classes.entry(it.class).or_default() += 1;
            return;
        }
        let known = shared.known.contains(&it.hash);
        match known {
            true => counts.known += 1,
            false => *counts.classes.entry(it.class).or_default() += 1,
        }
        let what = match as_it_stands {
            true => format!("corpus file {}", it.file),
            false => format!("mutant {}", it.id),
        };
        let mut file = None;
        if !known {
            shared.findings.fetch_add(1, Relaxed);
            if shared.written.fetch_add(1, Relaxed) < shared.config.keep as u64
                && let Some(text) = self.text_of(it.id)
            {
                let name = match as_it_stands {
                    true => format!(
                        "{}-seed{}-file{}",
                        it.class.name(),
                        shared.config.seed,
                        it.file
                    ),
                    false => format!(
                        "{}-seed{}-mutant{}",
                        it.class.name(),
                        shared.config.seed,
                        it.id
                    ),
                };
                let path = shared.config.out.join(format!("{name}.core.antt"));
                let text = format!(
                    "-- kernel-fuzz: {}\n-- judge:  {}\n-- proved: {}\n{text}",
                    it.class.name(),
                    it.judge.shown(),
                    it.proved.shown()
                );
                if std::fs::write(&path, text).is_ok() {
                    file = Some(path);
                }
            }
        }
        self.counts.findings.push(Finding {
            class: it.class,
            what,
            judge: it.judge,
            proved: it.proved,
            hash: it.hash,
            known,
            file,
        });
    }

    /// A line `R` of a worker.
    fn read(&mut self, line: &str) -> Option<()> {
        let all = Vec::from_iter(line.split('\t'));
        let [_, id, file, class, mutations, micros, rest @ ..] = &all[..] else {
            return None;
        };
        let [j @ .., hash] = rest else { return None };
        let (j, p) = j.split_at_checked(5)?;
        let verdict = |it: &[&str]| Verdict::read(&format!("VERDICT\t{}", it.join("\t")));
        self.record(Answer {
            id,
            file: file.parse().ok()?,
            class: Class::named(class)?,
            mutations: mutations.to_string(),
            micros: micros.parse().ok()?,
            judge: verdict(j)?,
            proved: verdict(p)?,
            hash: hash.to_string(),
        });
        Some(())
    }

    /// The worker was ended, or ended, while it asked `which` about `id`.
    fn lost(&mut self, id: &str, file: usize, which: Which, timed_out: bool) {
        let config = self.shared.config;
        let mut answer = Answer {
            id,
            file,
            class: Class::NoAnswer,
            mutations: String::new(),
            micros: config.timeout_ms * 1000,
            judge: Verdict::unasked(),
            proved: Verdict::unasked(),
            hash: String::new(),
        };
        if timed_out {
            let what = match id.strip_prefix('b') {
                Some(file) => format!("corpus file {file} as it stands"),
                None => format!("mutant {id}"),
            };
            (self.counts.ended).push(format!("{what} ({})", which.name()));
            // (what the other kernel says is not known: it was not asked yet, or its answer went with the worker)
            match which {
                Which::Judge => answer.judge = Verdict::timeout(),
                Which::Proved => answer.proved = Verdict::timeout(),
            }
            return self.record(answer);
        }
        // each kernel is asked again, in a process of its own
        let path = (config.out).join(format!("asked-again-{}.core.antt", self.slot));
        match self.text_of(id) {
            Some(text) if std::fs::write(&path, &text).is_ok() => {
                answer.judge = isolated(config, Which::Judge, &path);
                answer.proved = isolated(config, Which::Proved, &path);
                _ = std::fs::remove_file(&path);
                let both = [&answer.judge, &answer.proved];
                if !both.iter().any(|it| matches!(it.said, Said::Crash(_))) {
                    self.counts.ends_not_seen_again += 1;
                }
                answer.class = oracle::classify(&answer.judge, &answer.proved, block_at(&text));
                let first = text.lines().next().unwrap_or("");
                let named = first.split_once("mutations: ").map_or("", |it| it.1);
                answer.mutations = named.replace(", ", ",");
                answer.hash = hash_of(&text);
            }
            _ => self.counts.worker_faults += 1,
        }
        self.record(answer)
    }

    fn run(&mut self) -> Result<(), String> {
        let config = self.shared.config;
        let past = |ms: u128| {
            self.shared
                .until
                .is_some_and(|until| now_ms() >= until + ms)
        };
        loop {
            let mut child = self.start();
            let pipe = child.stdout.take().expect("its output");
            let (send, lines) = channel();
            let reader = std::thread::spawn(move || {
                for line in BufReader::new(pipe).lines() {
                    let Ok(line) = line else { break };
                    if send.send(line).is_err() {
                        break;
                    }
                }
            });
            // what the worker does now, and the file of the corpus that it is about
            let mut doing: Option<(String, Doing)> = None;
            let (mut file, mut began) = (0, Instant::now());
            let (mut done, mut timed_out) = (false, false);
            // a line that is none of a worker's
            let mut wrong = None;
            loop {
                let limit = match doing {
                    Some((_, Doing::Asking(_))) => config.timeout(),
                    // (reading the corpus, or a mutation of a large text)
                    _ => Duration::from_secs(120),
                };
                match lines.recv_timeout(limit.saturating_sub(began.elapsed())) {
                    Ok(line) => {
                        began = Instant::now();
                        let mut parts = line.splitn(3, '\t');
                        let (tag, id) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""));
                        let asking = |which| Some((id.to_string(), Doing::Asking(which)));
                        match tag {
                            "M" => {
                                doing = Some((id.to_string(), Doing::Making));
                                file = parts.next().and_then(|it| it.parse().ok()).unwrap_or(0);
                            }
                            "J" => {
                                doing = asking(Which::Judge);
                                if let Some(it) = id.strip_prefix('b') {
                                    file = it.parse().unwrap_or(0);
                                }
                            }
                            "P" => doing = asking(Which::Proved),
                            "R" => {
                                doing = None;
                                if self.read(&line).is_none() {
                                    wrong = Some(line);
                                    break;
                                }
                            }
                            "X" => {
                                doing = None;
                                self.broken_mutator(id);
                            }
                            "E" => {
                                done = true;
                                break;
                            }
                            _ => {
                                wrong = Some(line);
                                break;
                            }
                        }
                    }
                    Err(RecvTimeoutError::Timeout) => {
                        timed_out = true;
                        break;
                    }
                    Err(RecvTimeoutError::Disconnected) => break,
                }
            }
            _ = child.kill();
            let status = child.wait();
            drop(lines);
            _ = reader.join();
            if let Some(line) = wrong {
                return Err(format!("a worker said: {line}"));
            }
            if done {
                return Ok(());
            }
            match doing {
                Some((id, Doing::Asking(which))) => self.lost(&id, file, which, timed_out),
                Some((id, Doing::Making)) => self.broken_mutator(&id),
                None => {
                    self.counts.worker_faults += 1;
                    if self.counts.worker_faults > 20 {
                        return Err(format!("a worker keeps ending: {status:?}"));
                    }
                }
            }
            if past(0) {
                return Ok(());
            }
        }
    }

    /// The mutator broke, or did not come back, over mutant `id`: a fault of this program, and a mutant that reached
    /// no kernel.
    fn broken_mutator(&mut self, id: &str) {
        self.after = id.parse().ok().max(self.after);
        self.counts.mutator_faults += 1;
        self.counts.mutants += 1;
        self.shared.mutants.fetch_add(1, Relaxed);
        *self.counts.classes.entry(Class::Wasted).or_default() += 1;
        eprintln!("kernel-fuzz: the mutator broke at mutant {id}");
    }
}

/// The lines of the file of known findings: a hash, then what it is.
pub fn known_findings(path: Option<&Path>) -> Result<BTreeSet<String>, String> {
    let Some(path) = path else {
        return Ok(BTreeSet::new());
    };
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut all = BTreeSet::new();
    for line in text
        .lines()
        .filter(|it| !it.trim().is_empty() && !it.starts_with('#'))
    {
        let hash = line.split_whitespace().next().unwrap_or("");
        if hash.len() != 64 || !hash.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(format!("{}: `{line}` begins with no hash", path.display()));
        }
        all.insert(hash.to_ascii_lowercase());
    }
    Ok(all)
}

/// The whole run. The result is what it counted and how long it took.
pub fn run(config: &Config) -> Result<(Counts, Duration), String> {
    std::fs::create_dir_all(&config.out).map_err(|e| format!("{}: {e}", config.out.display()))?;
    let began = Instant::now();
    let shared = Shared {
        config,
        known: known_findings(config.known.as_deref())?,
        until: config.seconds.map(|it| now_ms() + u128::from(it) * 1000),
        mutants: AtomicU64::new(0),
        findings: AtomicU64::new(0),
        written: AtomicU64::new(0),
    };
    let ended = std::sync::atomic::AtomicBool::new(false);
    let mut all = Counts::default();
    let mut failed = None;
    std::thread::scope(|scope| {
        let jobs = Vec::from_iter((0..config.jobs).map(|slot| {
            let shared = &shared;
            scope.spawn(move || {
                let mut job = Job {
                    shared,
                    slot,
                    counts: Counts::default(),
                    stood: BTreeMap::new(),
                    after: None,
                };
                let ended = job.run();
                (job.counts, ended)
            })
        }));
        // a line each minute, for whoever reads the log of a long run
        scope.spawn(|| {
            let mut next = Duration::from_secs(60);
            while !ended.load(Relaxed) {
                std::thread::sleep(Duration::from_millis(50));
                if began.elapsed() >= next {
                    next += Duration::from_secs(60);
                    println!(
                        "kernel-fuzz: {} s, {} mutants, {} findings",
                        began.elapsed().as_secs(),
                        shared.mutants.load(Relaxed),
                        shared.findings.load(Relaxed)
                    );
                }
            }
        });
        for job in jobs {
            let (counts, ended) = job.join().expect("a job");
            all.add(counts);
            if let Err(why) = ended {
                failed = Some(why);
            }
        }
        ended.store(true, Relaxed);
    });
    match failed {
        Some(why) => Err(why),
        None => Ok((all, began.elapsed())),
    }
}
