// SPDX-License-Identifier: Apache-2.0

//! What this program does when it is run with no argument, as a test of the workspace: it tests itself both ways.
//! A short run with a fixed seed on the kernels as they are must find nothing. A run on a kernel with a planted fault
//! must find it, say so in its last line and end with status 1: a fuzzer that cannot see a wrong kernel proves nothing
//! by seeing none.

use crate::corpus::Corpus;
use crate::mutate;
use crate::oracle::{Class, Plant, Said, Verdict, classify};
use crate::run::{self, body, finished_within, hash_of, known_findings};
use crate::syntax::{Part, Text};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::time::Duration;

type Tested = Result<(), String>;

fn ensure(holds: bool, why: impl FnOnce() -> String) -> Tested {
    match holds {
        true => Ok(()),
        false => Err(why()),
    }
}

fn said(said: Said, item: Option<&str>, at: Option<usize>) -> Verdict {
    Verdict {
        said,
        item: item.map(String::from),
        at,
        frames: 3,
    }
}

/// Three blocks begin at 0, 10 and 20.
fn block(at: usize) -> Option<usize> {
    Some(at / 10)
}

fn classes(judge: &Verdict, proved: &Verdict, wanted: Class) -> Tested {
    classes_by(judge, proved, wanted, block)
}

fn classes_by(
    judge: &Verdict,
    proved: &Verdict,
    wanted: Class,
    block: fn(usize) -> Option<usize>,
) -> Tested {
    for (a, b) in [(judge, proved), (proved, judge)] {
        let got = classify(a, b, block);
        ensure(got == wanted, || {
            format!(
                "`{}` against `{}` is {got:?}, not {wanted:?}",
                a.shown(),
                b.shown()
            )
        })?;
    }
    Ok(())
}

fn no(kind: &str, item: &str, at: usize) -> Verdict {
    said(Said::No(kind.into()), Some(item), Some(at))
}

fn two_kernels_that_refuse_one_definition_agree_whatever_kind_and_place_each_names() -> Tested {
    let yes = said(Said::Yes, None, None);
    classes(&yes, &yes, Class::BothYes)?;
    classes(
        &no("TypeMismatch", "f", 10),
        &no("Internal", "f", 12),
        Class::BothNo,
    )?;
    // (a signature and its body are two blocks of one definition)
    classes(
        &no("TypeMismatch", "f", 10),
        &no("NotAType", "f", 20),
        Class::BothNo,
    )
}

fn a_yes_against_a_no_is_a_disagreement_and_so_is_a_no_at_an_item_that_the_other_kernel_passed()
-> Tested {
    let yes = said(Said::Yes, None, None);
    classes(&yes, &no("TypeMismatch", "f", 10), Class::Disagree)?;
    classes(
        &no("TypeMismatch", "f", 0),
        &no("TypeMismatch", "g", 20),
        Class::Disagree,
    )?;
    // (a kernel that met a limit at a later item had said yes to this one)
    let limit = said(Said::Limit("Steps".into()), Some("g"), Some(20));
    classes(&no("TypeMismatch", "f", 0), &limit, Class::Disagree)
}

fn a_limit_or_a_kernel_that_was_ended_is_no_answer_and_never_a_disagreement() -> Tested {
    let yes = said(Said::Yes, None, None);
    let limit = said(Said::Limit("Steps".into()), Some("f"), Some(10));
    classes(&limit, &yes, Class::NoAnswer)?;
    classes(&limit, &no("TypeMismatch", "f", 10), Class::NoAnswer)?;
    // (the other kernel may have refused the item at which this one met its limit, had it gone on)
    classes(&limit, &no("TypeMismatch", "g", 20), Class::NoAnswer)?;
    classes(&Verdict::timeout(), &yes, Class::NoAnswer)?;
    classes(
        &Verdict::timeout(),
        &no("TypeMismatch", "f", 10),
        Class::NoAnswer,
    )?;
    classes(&Verdict::unasked(), &Verdict::timeout(), Class::NoAnswer)?;
    // (a limit that came as a panic names no place)
    let nowhere = said(Said::Limit("Stack".into()), None, None);
    classes(&nowhere, &no("TypeMismatch", "f", 10), Class::NoAnswer)
}

fn a_text_that_the_front_end_refuses_is_wasted_and_a_kernel_that_breaks_is_a_crash() -> Tested {
    let front = said(Said::Front("Parse".into()), None, Some(10));
    classes(&front, &front, Class::Wasted)?;
    // (a text that begins with a word that begins no declaration: no block holds the place, and none need)
    classes_by(&front, &front, Class::Wasted, |_| None)?;
    let elsewhere = said(Said::Front("Parse".into()), None, None);
    classes_by(&front, &elsewhere, Class::Wasted, |_| None)?;
    let nothing = Verdict {
        frames: 0,
        ..said(Said::Yes, None, None)
    };
    classes(&nothing, &nothing, Class::Wasted)?;
    let crash = Verdict::crash("a panic".into());
    classes(&crash, &said(Said::Yes, None, None), Class::Crash)?;
    classes(&crash, &Verdict::timeout(), Class::Crash)?;
    // (the front end is the same for both: it cannot refuse an item in one session and pass it in the other)
    classes(&front, &said(Said::Yes, None, None), Class::Disagree)
}

fn a_verdict_is_read_back_as_it_was_written() -> Tested {
    let all = [
        said(Said::Yes, None, None),
        no("TypeMismatch", "a.b", 7),
        said(Said::Front("Parse".into()), None, Some(0)),
        said(Said::Limit("Steps".into()), Some("f"), None),
        Verdict::timeout(),
        Verdict::unasked(),
        Verdict::crash("it broke:\tso\nit said".into()),
    ];
    for it in all {
        let back = Verdict::read(&it.written());
        let same = back.as_ref().is_some_and(|back| {
            back.item == it.item
                && back.at == it.at
                && back.kind() == it.kind()
                && back.frames == it.frames
        });
        ensure(same, || format!("`{}` came back as {back:?}", it.written()))?;
    }
    Ok(())
}

fn a_finding_is_known_by_the_hash_of_its_declarations_alone() -> Tested {
    let text = "a : Type 1\na = Type 0\n";
    let headed = format!("-- kernel-fuzz: disagree\n-- judge:  yes\n\n{text}");
    ensure(body(&headed) == text, || {
        format!("the body is `{}`", body(&headed))
    })?;
    ensure(hash_of(&headed) == hash_of(text), || {
        "a comment above changed the hash".into()
    })?;
    let other = "a : Type 1\na = Type 1\n";
    ensure(hash_of(other) != hash_of(text), || {
        "two texts have one hash".into()
    })?;
    let folder = scratch("known");
    let file = folder.join("known.txt");
    let lines = format!("# what is known\n\n{}  a comment\n", hash_of(text));
    std::fs::write(&file, lines).map_err(|e| e.to_string())?;
    let known = known_findings(Some(&file))?;
    ensure(
        known.contains(&hash_of(&headed)) && known.len() == 1,
        || format!("read {known:?}"),
    )?;
    std::fs::write(&file, "disagree  a class is no hash\n").map_err(|e| e.to_string())?;
    ensure(known_findings(Some(&file)).is_err(), || {
        "a line with no hash was read".into()
    })
}

fn a_mutant_is_a_function_of_the_seed_and_its_number(corpus: &Corpus) -> Tested {
    let (mut differ, mut changed) = (0, 0);
    for n in 0..300 {
        let (a, b) = (mutate::mutant(corpus, 7, n), mutate::mutant(corpus, 7, n));
        ensure(a.text == b.text && a.ops == b.ops, || {
            format!("mutant {n} came out in two ways")
        })?;
        let file = mutate::file_of(corpus, 7, n);
        ensure(a.file == file, || {
            format!("mutant {n} is of file {}, not {file}", a.file)
        })?;
        differ += usize::from(mutate::mutant(corpus, 8, n).text != a.text);
        changed += usize::from(a.text != corpus.files[a.file].text);
    }
    ensure(differ > 290, || {
        format!("only {differ} of 300 mutants differ under another seed")
    })?;
    ensure(changed > 290, || {
        format!("only {changed} of 300 mutants differ from their files")
    })
}

fn every_mutation_is_made_and_most_mutants_are_still_core_text(corpus: &Corpus) -> Tested {
    let mut made = std::collections::BTreeMap::new();
    let (mut read, total) = (0, 1500);
    for n in 0..total {
        let mutant = mutate::mutant(corpus, 1, n);
        for name in &mutant.ops {
            *made.entry(*name).or_insert(0) += 1;
        }
        let text = Text::read(&mutant.text, corpus.stack());
        read += usize::from(text.blocks.iter().all(|it| it.part != Part::Unread));
    }
    for name in mutate::names() {
        ensure(made.contains_key(name), || {
            format!("no mutant of {total} was made by `{name}`")
        })?;
    }
    ensure(read * 10 >= total as usize * 8, || {
        format!("only {read} of {total} mutants parse")
    })
}

fn the_fixtures_are_read_as_the_parser_reads_them(corpus: &Corpus) -> Tested {
    let (mut blocks, mut unread, mut nodes) = (0, 0, 0);
    for k in 0..corpus.files.len() {
        if corpus.files[k].expects_yes != Some(true) {
            continue;
        }
        let text = corpus.read(k);
        blocks += text.blocks.len();
        unread += text
            .blocks
            .iter()
            .filter(|it| it.part == Part::Unread)
            .count();
        nodes += text.nodes.len();
        for n in 0..text.nodes.len() as u32 {
            let (from, to) = text.whole(n);
            let node = &text.nodes[n as usize];
            let fits = from <= node.from && node.to <= to && to <= text.src.len();
            let shown = &corpus.files[k].shown;
            ensure(fits, || format!("{shown}: node {n} is at {from}..{to}"))?;
            let parent = node.parent;
            let inside = parent == crate::syntax::NONE || {
                let it = &text.nodes[parent as usize];
                it.from <= node.from && node.to <= it.to && parent < n && n < it.end
            };
            ensure(inside, || {
                format!("{shown}: node {n} at {from}..{to} is not within its parent")
            })?;
        }
    }
    ensure(unread == 0, || {
        format!("{unread} of {blocks} blocks of accepted fixtures do not parse")
    })?;
    ensure(nodes > 10_000, || {
        format!("the accepted fixtures hold {nodes} terms")
    })
}

// ---- runs of this program

fn scratch(name: &str) -> PathBuf {
    let folder = Path::new(env!("CARGO_TARGET_TMPDIR"))
        .join("kernel-fuzz-gate")
        .join(name);
    _ = std::fs::remove_dir_all(&folder);
    std::fs::create_dir_all(&folder).expect("a folder for a test");
    folder
}

struct Ran {
    status: Option<i32>,
    said: String,
    out: PathBuf,
}

impl Ran {
    /// The number before `name` in the last line, or after `name=` in the line before it.
    fn count(&self, name: &str) -> Option<f64> {
        let mut lines = self.said.lines().rev();
        let (last, shares) = (lines.next()?, lines.next()?);
        if let Some(at) = last.find(&format!(" {name}")) {
            return last[..at].rsplit([' ', ':', ',']).next()?.parse().ok();
        }
        let key = format!("{name}=");
        let at = shares.find(&key)? + key.len();
        shares[at..].split_whitespace().next()?.parse().ok()
    }

    fn expect(&self, name: &str, holds: impl Fn(f64) -> bool) -> Tested {
        let got = self.count(name);
        ensure(got.is_some_and(holds), || {
            format!("`{name}` is {got:?} in:\n{}", self.tail())
        })
    }

    fn status(&self, wanted: i32) -> Tested {
        ensure(self.status == Some(wanted), || {
            format!(
                "exit status {:?}, not {wanted}:\n{}",
                self.status,
                self.tail()
            )
        })
    }

    fn tail(&self) -> String {
        let lines = Vec::from_iter(self.said.lines());
        lines[lines.len().saturating_sub(30)..].join("\n")
    }

    /// The findings that the run wrote out, but for those that were made smaller.
    fn findings(&self) -> Vec<PathBuf> {
        let Ok(all) = std::fs::read_dir(&self.out) else {
            return Vec::new();
        };
        let mut all = Vec::from_iter(all.filter_map(Result::ok).map(|it| it.path()));
        all.retain(|it| {
            let name = it.file_name().and_then(|it| it.to_str()).unwrap_or("");
            (name.starts_with("disagree-") || name.starts_with("crash-")) && !name.contains(".min.")
        });
        all.sort();
        all
    }
}

/// The corpus of these tests: the fixtures alone, which are short, so that the tests are.
fn fixtures() -> Vec<PathBuf> {
    let mut all = crate::defaults().corpus;
    all.truncate(2);
    all
}

fn this(args: &[&str]) -> Command {
    let mut command = Command::new(std::env::current_exe().expect("this program"));
    // (a debug build on a busy machine: a kernel gets a long time before it is ended)
    command.args(["--seed", "1", "--timeout-ms", "30000", "--no-known"]);
    for folder in fixtures() {
        command.arg("--corpus").arg(folder);
    }
    command.args(args);
    command.stderr(std::process::Stdio::null());
    command
}

fn ran(name: &str, args: &[&str]) -> Result<Ran, String> {
    let out = scratch(name);
    let mut command = this(args);
    command.arg("--out").arg(&out);
    let (said, status) = finished_within(command, Duration::from_secs(1500))
        .ok_or("the run did not end in 1500 s")?;
    let status = status.code();
    Ok(Ran { status, said, out })
}

fn a_short_run_with_a_fixed_seed_finds_nothing_on_the_kernels_as_they_are() -> Tested {
    let run = ran("clean", &["--mutants", "2500", "--minimize", "0"])?;
    run.status(0)?;
    run.expect("mutants", |n| n == 2500.0)?;
    run.expect("disagree", |n| n == 0.0)?;
    run.expect("crash", |n| n == 0.0)?;
    run.expect("known findings excluded", |n| n == 0.0)?;
    // (a run that reaches no kernel, or that never changes an answer, finds nothing because it asks nothing)
    run.expect("reached", |share| share >= 0.33)?;
    run.expect("changed", |share| share >= 0.05)?;
    run.expect("program-faults", |n| n == 0.0)?;
    ensure(run.findings().is_empty(), || {
        "a clean run wrote a finding".into()
    })
}

/// A kernel that gives a wrong yes or a wrong no is found; the finding gives the same again when it is replayed
/// against the faulty kernel and nothing against the kernels as they are; and its mutant is made again by its number.
fn a_kernel_with_a_planted_wrong_answer_is_reported_and_the_run_ends_with_status_1(
    plant: &str,
) -> Tested {
    let run = ran(
        plant,
        &[
            "--mutants",
            "300",
            "--plant",
            plant,
            "--keep",
            "40",
            "--minimize",
            "1",
        ],
    )?;
    run.status(1)?;
    run.expect("disagree", |n| n >= 1.0)?;
    // (a file of the corpus that is a finding as it stands is counted with the mutants)
    run.expect("mutants", |n| n >= 300.0)?;
    let made_smaller = std::fs::read_dir(&run.out).map_err(|e| e.to_string())?;
    let made_smaller = made_smaller
        .filter_map(Result::ok)
        .map(|it| it.path().display().to_string());
    ensure(
        made_smaller
            .filter(|it| it.ends_with(".min.core.antt"))
            .count()
            == 1,
        || "the run made no finding smaller".into(),
    )?;
    let findings = run.findings();
    let name_of = |it: &PathBuf| {
        it.file_name()
            .and_then(|it| it.to_str())
            .unwrap_or("")
            .to_string()
    };
    let first = findings.iter().find(|it| name_of(it).contains("-mutant"));
    let first = first.ok_or("no mutant was written as a finding")?;
    let text = std::fs::read_to_string(first).map_err(|e| e.to_string())?;
    let (shown, name) = (first.display().to_string(), name_of(first));
    // the same mutant by its number
    let number = name
        .split("mutant")
        .nth(1)
        .and_then(|it| it.strip_suffix(".core.antt"));
    let number = number.ok_or(format!("{name} names no mutant"))?;
    let (again, _) = finished_within(this(&["--mutant", number]), Duration::from_secs(300))
        .ok_or("the mutant was not made again in 300 s")?;
    ensure(
        body(&again) == body(&text) && !body(&text).is_empty(),
        || format!("mutant {number} is not the text of {shown}"),
    )?;
    // replayed with the fault and without it
    let mut with = this(&["--plant", plant, "--replay", &shown]);
    with.args(["--antt-core", "none"]);
    let (said, status) =
        finished_within(with, Duration::from_secs(300)).ok_or("the replay did not end in 300 s")?;
    ensure(
        status.code() == Some(1) && said.contains("class: DISAGREE"),
        || format!("the replay against the faulty kernel said:\n{said}"),
    )?;
    let (said, status) = finished_within(this(&["--replay", &shown]), Duration::from_secs(300))
        .ok_or("the replay did not end in 300 s")?;
    // (the kernels as they are agree on it, or the front end refuses it: the fault alone made it a finding)
    let agree = ["both-yes", "both-no", "wasted"].iter();
    let agree = agree.filter(|it| said.contains(&format!("class: {it}")));
    let agree = agree.count() == 1;
    ensure(status.code() == Some(0) && agree, || {
        format!("the replay against the kernels as they are said:\n{said}")
    })?;
    // (the two programs are asked too, and each answers)
    for kernel in ["new", "proved"] {
        let line = format!("antt-core --kernel {kernel}: exit status ");
        ensure(said.contains(&line), || {
            format!("no answer of `antt-core --kernel {kernel}` in:\n{said}")
        })?;
    }
    // made smaller, and still a finding
    let smaller = this(&[
        "--plant",
        plant,
        "--minimize-seconds",
        "60",
        "--minimize-file",
        &shown,
    ]);
    let (said, status) = finished_within(smaller, Duration::from_secs(300))
        .ok_or("the text was not made smaller in 300 s")?;
    ensure(status.code() == Some(0), || {
        format!("the minimizer said:\n{said}")
    })?;
    let smaller = first.with_file_name(name.replace(".core.antt", ".min.core.antt"));
    let small =
        std::fs::read_to_string(&smaller).map_err(|e| format!("{}: {e}", smaller.display()))?;
    ensure(body(&small).len() <= body(&text).len(), || {
        "the smaller text is longer".into()
    })?;
    let with = this(&[
        "--plant",
        plant,
        "--antt-core",
        "none",
        "--replay",
        &smaller.display().to_string(),
    ]);
    let (said, status) =
        finished_within(with, Duration::from_secs(300)).ok_or("the replay did not end in 300 s")?;
    ensure(
        status.code() == Some(1) && said.contains("class: DISAGREE"),
        || format!("the smaller text against the faulty kernel said:\n{said}"),
    )
}

fn a_kernel_that_panics_or_ends_its_process_is_reported_as_a_crash() -> Tested {
    for plant in ["judge-panics", "proved-panics", "judge-dies", "proved-dies"] {
        let run = ran(
            plant,
            &[
                "--mutants",
                "80",
                "--plant",
                plant,
                "--keep",
                "1",
                "--minimize",
                "0",
            ],
        )?;
        run.status(1).map_err(|why| format!("{plant}: {why}"))?;
        run.expect("crash", |n| n >= 1.0)?;
        run.expect("disagree", |n| n == 0.0)?;
        run.expect("mutants", |n| n >= 80.0)?;
        ensure(run.findings().len() == 1, || {
            format!("{plant}: {} findings written", run.findings().len())
        })?;
    }
    Ok(())
}

fn a_kernel_that_does_not_come_back_is_ended_and_counted_as_no_answer() -> Tested {
    for plant in ["judge-hangs", "proved-hangs"] {
        let run = ran(
            plant,
            &[
                "--mutants",
                "60",
                "--plant",
                plant,
                "--timeout-ms",
                "400",
                "--minimize",
                "0",
            ],
        )?;
        run.status(0).map_err(|why| format!("{plant}: {why}"))?;
        run.expect("timeouts", |n| n >= 1.0)?;
        run.expect("no-answer", |n| n >= 1.0)?;
        run.expect("mutants", |n| n == 60.0)?;
        run.expect("disagree", |n| n == 0.0)?;
        run.expect("crash", |n| n == 0.0)?;
    }
    Ok(())
}

fn a_known_finding_is_left_out_by_its_hash_and_counted_and_any_other_still_fails_the_run() -> Tested
{
    let args = [
        "--mutants",
        "120",
        "--plant",
        "judge-refuses",
        "--keep",
        "100000",
        "--minimize",
        "0",
    ];
    let first = ran("known-first", &args)?;
    first.status(1)?;
    let found = first.count("disagree").ok_or("no count")?;
    let files = first.findings();
    ensure(files.len() as f64 == found && found >= 2.0, || {
        format!("{found} findings, {} written", files.len())
    })?;
    let hashes = files
        .iter()
        .map(|it| std::fs::read_to_string(it).map(|it| hash_of(&it)));
    let hashes = hashes
        .collect::<Result<Vec<_>, _>>()
        .map_err(|e| e.to_string())?;
    let all = first.out.join("all.txt");
    std::fs::write(&all, hashes.join("\n")).map_err(|e| e.to_string())?;
    let all = all.display().to_string();
    let all_known = [&args[..], &["--known", &all]].concat();
    let second = ran("known-all", &all_known)?;
    second.status(0)?;
    second.expect("disagree", |n| n == 0.0)?;
    second.expect("known findings excluded", |n| n == found)?;
    // all but one: the run fails for the one
    let alone = hashes
        .iter()
        .find(|it| hashes.iter().filter(|other| other == it).count() == 1);
    let alone = alone.ok_or("no finding has a text of its own")?;
    let others = Vec::from_iter(hashes.iter().filter(|it| *it != alone).cloned());
    let most = first.out.join("most.txt");
    std::fs::write(&most, others.join("\n")).map_err(|e| e.to_string())?;
    let most = most.display().to_string();
    let most_known = [&args[..], &["--known", &most]].concat();
    let third = ran("known-most", &most_known)?;
    third.status(1)?;
    third.expect("disagree", |n| n == 1.0)?;
    third.expect("known findings excluded", |n| n == found - 1.0)
}

fn the_checked_in_file_of_known_findings_is_read() -> Tested {
    let config = crate::defaults();
    known_findings(config.known.as_deref()).map(|_| ())
}

pub fn gate() -> ExitCode {
    let (mut failed, mut tests) = (0, 0);
    let mut began = std::time::Instant::now();
    let mut test = |name: &str, tested: Tested| {
        tests += 1;
        let took = began.elapsed().as_secs_f64();
        began = std::time::Instant::now();
        match tested {
            Ok(()) => println!("test {name} ... ok ({took:.1} s)"),
            Err(why) => {
                failed += 1;
                println!("test {name} ... FAILED\n{why}");
            }
        }
    };
    macro_rules! test {
        ($name:ident) => {
            test(stringify!($name), $name())
        };
    }
    test!(two_kernels_that_refuse_one_definition_agree_whatever_kind_and_place_each_names);
    test!(
        a_yes_against_a_no_is_a_disagreement_and_so_is_a_no_at_an_item_that_the_other_kernel_passed
    );
    test!(a_limit_or_a_kernel_that_was_ended_is_no_answer_and_never_a_disagreement);
    test!(a_text_that_the_front_end_refuses_is_wasted_and_a_kernel_that_breaks_is_a_crash);
    test!(a_verdict_is_read_back_as_it_was_written);
    test!(a_finding_is_known_by_the_hash_of_its_declarations_alone);
    test!(the_checked_in_file_of_known_findings_is_read);
    let config = crate::defaults();
    let in_process = run::on_a_checking_thread(config.stack, move |stack| {
        let corpus = Corpus::load(&fixtures(), stack)?;
        Ok::<_, String>([
            (
                "a_mutant_is_a_function_of_the_seed_and_its_number",
                a_mutant_is_a_function_of_the_seed_and_its_number(&corpus),
            ),
            (
                "every_mutation_is_made_and_most_mutants_are_still_core_text",
                every_mutation_is_made_and_most_mutants_are_still_core_text(&corpus),
            ),
            (
                "the_fixtures_are_read_as_the_parser_reads_them",
                the_fixtures_are_read_as_the_parser_reads_them(&corpus),
            ),
        ])
    });
    match in_process {
        Ok(all) => all
            .into_iter()
            .for_each(|(name, tested)| test(name, tested)),
        Err(why) => test("the_corpus_is_read", Err(why)),
    }
    test!(a_short_run_with_a_fixed_seed_finds_nothing_on_the_kernels_as_they_are);
    for (plant, _) in Plant::ALL
        .iter()
        .filter(|it| matches!(it.1, Plant::Accepts(_) | Plant::Refuses(_)))
    {
        test(
            &format!(
                "a_kernel_with_a_planted_wrong_answer_is_reported_and_the_run_ends_with_status_1 ({plant})"
            ),
            a_kernel_with_a_planted_wrong_answer_is_reported_and_the_run_ends_with_status_1(plant),
        );
    }
    test!(a_kernel_that_panics_or_ends_its_process_is_reported_as_a_crash);
    test!(a_kernel_that_does_not_come_back_is_ended_and_counted_as_no_answer);
    test!(a_known_finding_is_left_out_by_its_hash_and_counted_and_any_other_still_fails_the_run);
    println!(
        "test result: {}. {} passed; {failed} failed",
        if failed == 0 { "ok" } else { "FAILED" },
        tests - failed
    );
    ExitCode::from(u8::from(failed > 0))
}
