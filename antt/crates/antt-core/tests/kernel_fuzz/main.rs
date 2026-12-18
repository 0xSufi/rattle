// SPDX-License-Identifier: Apache-2.0

//! A differential fuzzer for the two kernels (docs/kernel-fuzz.md). It makes mutants of core texts and asks
//! `antt-judge` and `antt-proved` about each: the two must give the same yes or no. A text on which one says yes and
//! the other no is a finding, and so is a text on which a kernel breaks.
//!
//! With no argument, as `cargo test` runs it, it tests itself: a short run with a fixed seed must find nothing, and
//! runs against kernels with a fault planted in them must find the fault (`selftest.rs`).

mod corpus;
mod minimize;
mod mutate;
mod oracle;
mod rng;
mod run;
mod selftest;
mod syntax;

use corpus::Corpus;
use oracle::{Bounds, Class, Plant, Said, Which};
use run::{Config, Counts, Share};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Stdio};
use std::time::{Duration, Instant};

const USAGE: &str = "usage: antt_core_kernel_fuzz [--seconds N | --mutants N] [--jobs N] [--seed N] [--out FOLDER] \
    [--corpus FILE-OR-FOLDER]… [--step-limit N] [--memory-limit BYTES] [--arena-nodes N] [--stack-size BYTES] \
    [--timeout-ms N] [--known FILE] [--keep N] [--minimize N] [--minimize-seconds N] [--plant FAULT] \
    | --replay FILE | --minimize-file FILE | --mutant N | --check-one judge|proved FILE; \
    exit status 0: the kernels agreed on all, 1: a text on which they disagree or one of them breaks, 2: called wrongly";

enum Mode {
    Run,
    Worker(Share),
    Replay(PathBuf),
    CheckOne(Which, PathBuf),
    Minimize(PathBuf),
    Mutant(String),
}

/// The folder of this crate, where the tests are built.
const HERE: &str = env!("CARGO_MANIFEST_DIR");

pub fn defaults() -> Config {
    let antt = Path::new(HERE).join("../..");
    Config {
        seed: 1,
        seconds: None,
        mutants: None,
        jobs: std::thread::available_parallelism().map_or(4, |it| it.get().min(8)),
        out: Path::new(env!("CARGO_TARGET_TMPDIR")).join("kernel-fuzz"),
        corpus: vec![
            antt.join("fixtures/accept"),
            antt.join("fixtures/reject"),
            antt.join("kernels/judge/tests/rules.core.antt"),
            antt.join("bench"),
            antt.join("crates/antt-core/built-in/prim.core.antt"),
            antt.join("third_party/cubical/fixtures/accept"),
        ],
        bounds: Bounds {
            steps: 2_000_000,
            bytes: 256 << 20,
            nodes: 1 << 20,
        },
        stack: 256 << 20,
        timeout_ms: 5_000,
        plant: None,
        known: Some(Path::new(HERE).join("tests/kernel_fuzz/known-findings.txt")),
        keep: 200,
        minimize: 5,
        minimize_seconds: 120,
        antt_core: PathBuf::from(env!("CARGO_BIN_EXE_antt-core")),
    }
}

fn asked(args: &[String]) -> Result<(Config, Mode), String> {
    let (mut config, mut mode) = (defaults(), Mode::Run);
    let mut share = Share {
        slot: 0,
        after: None,
        have: Vec::new(),
        until: None,
    };
    let (mut is_worker, mut corpus) = (false, Vec::new());
    let mut args = args.iter();
    while let Some(arg) = args.next() {
        let mut value = || args.next().ok_or(format!("{arg} needs a value"));
        fn number<T: std::str::FromStr>(text: &str) -> Result<T, String> {
            text.parse().map_err(|_| format!("`{text}` is no number"))
        }
        match &**arg {
            "--seed" => config.seed = number(value()?)?,
            "--seconds" => config.seconds = Some(number(value()?)?),
            "--mutants" => config.mutants = Some(number(value()?)?),
            "--jobs" => config.jobs = number::<usize>(value()?)?.max(1),
            "--out" => config.out = PathBuf::from(value()?),
            "--corpus" => corpus.push(PathBuf::from(value()?)),
            "--step-limit" => config.bounds.steps = number(value()?)?,
            "--memory-limit" => config.bounds.bytes = number(value()?)?,
            "--arena-nodes" => config.bounds.nodes = number(value()?)?,
            "--stack-size" => config.stack = number::<usize>(value()?)?.max(16 << 20),
            "--timeout-ms" => config.timeout_ms = number(value()?)?,
            "--known" => config.known = Some(PathBuf::from(value()?)),
            "--no-known" => config.known = None,
            "--keep" => config.keep = number(value()?)?,
            "--minimize" => config.minimize = number(value()?)?,
            "--minimize-seconds" => config.minimize_seconds = number(value()?)?,
            "--antt-core" => config.antt_core = PathBuf::from(value()?),
            "--plant" => {
                let name = value()?;
                let all = Plant::ALL.map(|it| it.0).join(", ");
                let plant =
                    Plant::named(name).ok_or(format!("no fault `{name}`; there are: {all}"))?;
                config.plant = Some(plant);
            }
            "--worker" => (is_worker, share.slot) = (true, number(value()?)?),
            "--after" => share.after = Some(number(value()?)?),
            "--until" => share.until = Some(number(value()?)?),
            "--have" => {
                let all = value()?.split(',').map(number);
                share.have = all.collect::<Result<_, _>>()?;
            }
            "--replay" => mode = Mode::Replay(PathBuf::from(value()?)),
            "--minimize-file" => mode = Mode::Minimize(PathBuf::from(value()?)),
            "--mutant" => mode = Mode::Mutant(value()?.clone()),
            "--check-one" => {
                let name = value()?;
                let which = Which::named(name).ok_or(format!("no kernel `{name}`"))?;
                mode = Mode::CheckOne(which, PathBuf::from(value()?));
            }
            _ => return Err(format!("unknown argument {arg}")),
        }
    }
    if !corpus.is_empty() {
        config.corpus = corpus;
    }
    if is_worker {
        mode = Mode::Worker(share);
    } else if config.seconds.is_none() && config.mutants.is_none() {
        config.seconds = Some(60);
    }
    Ok((config, mode))
}

fn main() -> ExitCode {
    let args = Vec::from_iter(std::env::args().skip(1));
    if args.is_empty() {
        return selftest::gate();
    }
    let (config, mode) = match asked(&args) {
        Ok(it) => it,
        Err(why) => {
            eprintln!("{why}\n{USAGE}");
            return ExitCode::from(2);
        }
    };
    let done = match mode {
        Mode::Run => fuzz(&config),
        Mode::Worker(share) => {
            oracle::keep_panics();
            let config = config.clone();
            run::on_a_checking_thread(config.stack, move |stack| {
                run::worker(&config, &share, stack).map(|()| 0)
            })
        }
        Mode::CheckOne(which, file) => {
            oracle::keep_panics();
            let bounds = (config.bounds, config.plant);
            run::on_a_checking_thread(config.stack, move |stack| {
                let text = std::fs::read_to_string(&file).map_err(|e| e.to_string())?;
                let verdict = oracle::check(which, &text, bounds.0, stack, bounds.1);
                println!("{}", verdict.written());
                Ok(0)
            })
        }
        Mode::Mutant(id) => {
            let config = config.clone();
            run::on_a_checking_thread(config.stack, move |stack| {
                let corpus = Corpus::load(&config.corpus, stack)?;
                if let Some(file) = id.strip_prefix('b') {
                    let file = (file.parse::<usize>().ok()).and_then(|it| corpus.files.get(it));
                    let file = file.ok_or(format!("the corpus has no file {id}"))?;
                    print!("-- corpus file {}, as it stands\n{}", file.shown, file.text);
                } else {
                    let n = id.parse().map_err(|_| format!("`{id}` is no number"))?;
                    let mutant = mutate::mutant(&corpus, config.seed, n);
                    let origin = run::origin(&config, &corpus, n, &mutant);
                    print!("{origin}\n{}", mutant.text);
                }
                Ok(0)
            })
        }
        Mode::Replay(file) => replay(&config, &file),
        Mode::Minimize(file) => minimized(&config, &file).map(|_| 0),
    };
    match done {
        Ok(status) => ExitCode::from(status),
        Err(why) => {
            eprintln!("kernel-fuzz: {why}");
            ExitCode::from(2)
        }
    }
}

fn percent(n: u64, of: u64) -> String {
    format!("{:.1}%", 100.0 * n as f64 / of.max(1) as f64)
}

fn listed(all: &std::collections::BTreeMap<String, u64>) -> String {
    let mut all = Vec::from_iter(all);
    all.sort_by_key(|it| std::cmp::Reverse(*it.1));
    let shown = Vec::from_iter(all.iter().take(14).map(|(name, n)| format!("{name} {n}")));
    match all.len() > 14 {
        true => format!("{}, and {} more kinds", shown.join(", "), all.len() - 14),
        false => shown.join(", "),
    }
}

/// The last line of a run.
pub fn last_line(counts: &Counts) -> String {
    format!(
        "FUZZ: {} mutants, {} both-yes, {} both-no, {} no-answer, {} wasted, {} disagree, {} crash, \
         {} known findings excluded",
        counts.mutants,
        counts.of(Class::BothYes),
        counts.of(Class::BothNo),
        counts.of(Class::NoAnswer),
        counts.of(Class::Wasted),
        counts.of(Class::Disagree),
        counts.of(Class::Crash),
        counts.known
    )
}

fn fuzz(config: &Config) -> Result<u8, String> {
    // (the corpus is read here to count it and to refuse a wrong path before any worker starts)
    let roots = config.corpus.clone();
    let files = run::on_a_checking_thread(64 << 20, move |stack| {
        Corpus::load(&roots, stack).map(|it| it.files.len())
    })?;
    let length = match (config.seconds, config.mutants) {
        (Some(seconds), None) => format!("{seconds} s"),
        (None, Some(mutants)) => format!("{mutants} mutants"),
        (Some(seconds), Some(mutants)) => format!("{mutants} mutants or {seconds} s"),
        (None, None) => String::new(),
    };
    println!(
        "kernel-fuzz: seed {}, {} jobs, {length}, {files} corpus files",
        config.seed, config.jobs
    );
    println!(
        "limits: {} steps, {} bytes, {} arena nodes, a stack of {} bytes, {} ms for each kernel on each text",
        config.bounds.steps,
        config.bounds.bytes,
        config.bounds.nodes,
        config.stack,
        config.timeout_ms
    );
    if let Some(plant) = config.plant {
        println!("a fault is planted: {}", plant.name());
    }
    let (counts, took) = run::run(config)?;
    report(config, &counts, took);
    let clean = counts.of(Class::Disagree) + counts.of(Class::Crash) == 0;
    Ok(u8::from(!clean))
}

fn report(config: &Config, counts: &Counts, took: Duration) {
    let n = counts.mutants;
    let stand = Class::ALL.iter();
    let stand = Vec::from_iter(stand.map(|it| {
        (
            it,
            counts.as_they_stand.values().filter(|c| *c == it).count(),
        )
    }));
    let stand = stand
        .iter()
        .filter(|it| it.1 > 0)
        .map(|it| format!("{} {}", it.1, it.0.name()));
    println!(
        "the corpus files as they stand: {}",
        Vec::from_iter(stand).join(", ")
    );
    let per_second = n as f64 / took.as_secs_f64().max(0.001);
    println!(
        "mutants: {n} in {:.1} s, {per_second:.1} a second",
        took.as_secs_f64()
    );
    for class in Class::ALL {
        println!(
            "  {:<10} {:>10}  {:>6}",
            class.name(),
            counts.of(class),
            percent(counts.of(class), n)
        );
    }
    println!(
        "  {:<10} {:>10}  (findings that the file of known findings names)",
        "known", counts.known
    );
    let wasted = counts.of(Class::Wasted);
    println!(
        "reached a kernel: {} of all (the front end refused the rest; {} of those after both kernels had said yes \
         to the items before)",
        percent(n - wasted, n),
        counts.wasted_after_checks
    );
    let flips = counts.yes_to_no + counts.no_to_yes;
    println!(
        "changed the answer of their file: {} of the {} mutants of files that both kernels answer as they stand \
         (yes to no {}, no to yes {}); refused like their file but at another item or for another reason: {}",
        percent(flips, counts.comparable),
        counts.comparable,
        counts.yes_to_no,
        counts.no_to_yes,
        counts.moved
    );
    println!(
        "no answer: {} of all; kernels that had to be ended after {} ms: judge {}, proved {}; limits met: {}",
        percent(counts.of(Class::NoAnswer), n),
        config.timeout_ms,
        counts.timeouts[0],
        counts.timeouts[1],
        match counts.limits.is_empty() {
            true => "none".to_string(),
            false => listed(&counts.limits),
        }
    );
    if !counts.ended.is_empty() {
        let mut ended = counts.ended.clone();
        ended.sort();
        let more = match ended.len() > 30 {
            true => format!(", and {} more", ended.len() - 30),
            false => String::new(),
        };
        ended.truncate(30);
        println!("a kernel had to be ended over: {}{more}", ended.join(", "));
    }
    println!("what judge said: {}", listed(&counts.kinds[0]));
    println!("what proved said: {}", listed(&counts.kinds[1]));
    println!("mutations (made, reached a kernel, changed the answer of the file):");
    for (name, it) in &counts.mutations {
        println!(
            "  {name:<12} {:>9}  {:>6}  {:>6}",
            it.made,
            percent(it.reached, it.made),
            percent(it.changed, it.made)
        );
    }
    if counts.mutator_faults + counts.worker_faults + counts.ends_not_seen_again > 0 {
        println!(
            "faults of this program: the mutator broke {} times, a worker ended for no reason that is known {} times, \
             a worker ended over a text that ended no process when asked again {} times",
            counts.mutator_faults, counts.worker_faults, counts.ends_not_seen_again
        );
    }
    let mut findings = Vec::from_iter(&counts.findings);
    findings.sort_by(|a, b| (a.known, &a.what).cmp(&(b.known, &b.what)));
    for it in findings.iter().take(40) {
        println!(
            "{}{}: {}\n  judge:  {}\n  proved: {}\n  hash: {}{}",
            if it.known { "known finding, " } else { "" },
            it.class.name().to_uppercase(),
            it.what,
            it.judge.shown(),
            it.proved.shown(),
            it.hash,
            it.file.as_ref().map_or(String::new(), |it| format!(
                "\n  written to {}",
                it.display()
            ))
        );
    }
    if findings.len() > 40 {
        println!("… and {} more findings", findings.len() - 40);
    }
    // the first findings are made smaller, each in a process of its own that can be ended
    let written = findings
        .iter()
        .filter(|it| !it.known)
        .filter_map(|it| it.file.as_ref());
    for file in written.take(config.minimize) {
        let mut command = Command::new(std::env::current_exe().expect("this program"));
        command
            .arg("--minimize-file")
            .arg(file)
            .args(config.shared());
        command.args(["--minimize-seconds", &config.minimize_seconds.to_string()]);
        command.stderr(Stdio::null());
        let limit = Duration::from_secs(config.minimize_seconds + 30);
        match run::finished_within(command, limit) {
            Some((said, _)) => print!("{said}"),
            None => println!(
                "{}: not made smaller in {} s",
                file.display(),
                limit.as_secs()
            ),
        }
    }
    let flips = counts.yes_to_no + counts.no_to_yes;
    println!(
        "FUZZ-SHARES: reached={:.3} changed={:.3} no-answer={:.3} per-second={per_second:.1} timeouts={} \
         program-faults={}",
        (n - wasted) as f64 / n.max(1) as f64,
        flips as f64 / counts.comparable.max(1) as f64,
        counts.of(Class::NoAnswer) as f64 / n.max(1) as f64,
        counts.timeouts[0] + counts.timeouts[1],
        counts.mutator_faults + counts.worker_faults
    );
    println!("{}", last_line(counts));
}

/// One word for what a kernel said, without the kind: what a smaller text must still give.
fn word(said: &Said) -> &'static str {
    match said {
        Said::Yes => "yes",
        Said::No(_) => "no",
        Said::Front(_) => "front",
        Said::Limit(_) => "limit",
        Said::Timeout => "timeout",
        Said::Unasked => "unasked",
        Said::Crash(_) => "crash",
    }
}

/// Both kernels on the text in `file`, each in a process of its own, and then the two programs `antt-core --kernel new`
/// and `antt-core --kernel proved` on it, which are built of the same kernels by other code.
fn replay(config: &Config, file: &Path) -> Result<u8, String> {
    let text = std::fs::read_to_string(file).map_err(|e| format!("{}: {e}", file.display()))?;
    let judge = run::isolated(config, Which::Judge, file);
    let proved = run::isolated(config, Which::Proved, file);
    let class = oracle::classify(&judge, &proved, run::block_at(&text));
    let hash = run::hash_of(&text);
    let known = run::known_findings(config.known.as_deref())?.contains(&hash);
    println!("judge:  {}", judge.shown());
    println!("proved: {}", proved.shown());
    println!(
        "hash: {hash}{}",
        if known { " (a known finding)" } else { "" }
    );
    let shown = match class.is_a_finding() {
        true => class.name().to_uppercase(),
        false => class.name().to_string(),
    };
    println!("class: {shown}");
    if !config.antt_core.is_file() {
        println!("no program at {}: not asked", config.antt_core.display());
        return Ok(u8::from(class.is_a_finding()));
    }
    // (an axiom must be allowed by name there, or the answer is no for that reason alone)
    let axioms = text.lines().filter_map(|it| it.strip_prefix("axiom "));
    let axioms = axioms.filter_map(|it| it.split_whitespace().next());
    let axioms = Vec::from_iter(axioms).join(",");
    for kernel in ["new", "proved"] {
        // (through a shell, for both of its outputs in one)
        let mut command = Command::new("sh");
        command
            .args(["-c", "exec \"$0\" \"$@\" 2>&1"])
            .arg(&config.antt_core);
        command.args(["--kernel", kernel]);
        command.args(["--step-limit", &config.bounds.steps.to_string()]);
        if !axioms.is_empty() {
            command.args(["--allow-axioms", &axioms]);
        }
        command.arg(file);
        let limit = config.timeout() + Duration::from_secs(60);
        let Some((said, status)) = run::finished_within(command, limit) else {
            println!(
                "antt-core --kernel {kernel}: ended after {} s",
                limit.as_secs()
            );
            continue;
        };
        let status = match status.code() {
            Some(0) => "exit status 0 (checked)".to_string(),
            Some(1) => "exit status 1 (refused)".to_string(),
            Some(3) => "exit status 3 (a limit was met)".to_string(),
            _ => format!("{status}"),
        };
        println!("antt-core --kernel {kernel}: {status}");
        for line in said.lines().take(12) {
            println!("  | {line}");
        }
    }
    Ok(u8::from(class.is_a_finding()))
}

/// A smaller text that both kernels answer as they answer the text in `file`. It is written beside `file`. The result
/// is where.
fn minimized(config: &Config, file: &Path) -> Result<PathBuf, String> {
    let text = std::fs::read_to_string(file).map_err(|e| format!("{}: {e}", file.display()))?;
    // (a text over which a process ends is asked about in processes of their own, and so is every text after it)
    let judge = run::isolated(config, Which::Judge, file);
    let proved = run::isolated(config, Which::Proved, file);
    let class = oracle::classify(&judge, &proved, run::block_at(&text));
    let apart = [&judge, &proved].iter().any(|it| {
        matches!(&it.said, Said::Crash(why) if why.starts_with("its process ended"))
            || it.said == Said::Timeout
    });
    let wanted = (class, word(&judge.said), word(&proved.said));
    let name = file
        .file_name()
        .and_then(|it| it.to_str())
        .unwrap_or("finding.core.antt");
    let stem = name.strip_suffix(".core.antt").unwrap_or(name);
    let to = file.with_file_name(format!("{stem}.min.core.antt"));
    let scratch = file.with_file_name(format!("{stem}.asked.core.antt"));
    let config = config.clone();
    let (from, shown) = (text.len(), file.display().to_string());
    let (smallest, asked, judge, proved) = run::on_a_checking_thread(config.stack, move |stack| {
        oracle::keep_panics();
        let ask = |text: &str| match apart {
            false => run::ask(&config, text, stack),
            true => {
                _ = std::fs::write(&scratch, text);
                let judge = run::isolated(&config, Which::Judge, &scratch);
                let proved = run::isolated(&config, Which::Proved, &scratch);
                let class = oracle::classify(&judge, &proved, run::block_at(text));
                (judge, proved, class)
            }
        };
        let mut keeps = |text: &str| {
            let (judge, proved, class) = ask(text);
            (class, word(&judge.said), word(&proved.said)) == wanted
        };
        let mut minimizer = minimize::Minimizer {
            stack,
            keeps: &mut keeps,
            budget: 20_000,
            until: Instant::now() + Duration::from_secs(config.minimize_seconds),
            asked: 0,
        };
        let smallest = minimizer.smallest(&text);
        let asked = minimizer.asked;
        let (judge, proved, _) = ask(&smallest);
        _ = std::fs::remove_file(&scratch);
        (smallest, asked, judge, proved)
    });
    let written = format!(
        "-- kernel-fuzz: {}, made smaller from {name}\n-- judge:  {}\n-- proved: {}\n{smallest}",
        class.name(),
        judge.shown(),
        proved.shown()
    );
    std::fs::write(&to, written).map_err(|e| format!("{}: {e}", to.display()))?;
    println!(
        "{shown}: made smaller, from {from} to {} bytes with {asked} texts asked about: {}",
        smallest.len(),
        to.display()
    );
    Ok(to)
}
