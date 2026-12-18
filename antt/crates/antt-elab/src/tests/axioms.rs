// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! `axiom f : T`: a name with a checked type and no body. It has a status and a verdict of its own, with no flag; to
//! its users it is an abstract definition that nobody can unfold; every run lists the axioms of the modules that it reports and those that
//! each rests on, also where it took the module from the cache and opened nothing; and a check accepts only those that are named.

use crate::artifact::Validity;
use crate::hash::Map;
use crate::session::{
    AcceptedAxioms, Below, Cache, CheckOptions, Checked, CheckedFile, DeclReport, LibraryChecked,
    MemoryModules, Status, Verdict, check_file_with, check_modules, check_with,
};

const NAT: &str = "pub data ℕ : Type 0 where\n  zero : ℕ\n  suc : ℕ → ℕ\n\n";

fn check_under(src: &str, allow_holes: bool) -> Checked {
    let src = format!("{NAT}{src}");
    let mut checked = antt_terms::with_large_stack(move |stack| {
        check_file_with(
            &src,
            CheckOptions {
                allow_holes,
                ..CheckOptions::on(stack)
            },
        )
    });
    // (as if each were accepted: which are is the matter of the last part of this file)
    checked.not_accepted.clear();
    checked
}

fn check(src: &str) -> Checked {
    check_under(src, false)
}

fn decl<'c>(c: &'c Checked, name: &str) -> &'c DeclReport {
    (c.decls.iter().find(|d| d.name == name)).unwrap_or_else(|| panic!("no declaration `{name}`"))
}

fn listed(c: &Checked) -> Vec<String> {
    c.axioms().iter().map(|a| a.whole_name()).collect()
}

/// What a refused text says: its first error, wherever it stands.
fn refusal(src: &str) -> String {
    let c = check(src);
    assert!(!c.verdict().builds(), "it is accepted: {src}");
    assert!(listed(&c).is_empty(), "a refused axiom is listed: {src}");
    (c.stopped.iter())
        .chain(c.decls.iter().flat_map(|d| &d.errors))
        .map(|e| e.words().into_owned())
        .next()
        .unwrap_or_else(|| panic!("no error: {src}"))
}

/// With no flag: the axiom has its own status and no goal, its users are admitted, the verdict is its own, and the run lists it. What
/// rests on it says so at every remove, through an abstract definition's body too; what rests on none says none.
#[test]
fn an_axiom_has_a_status_a_verdict_and_a_place_on_the_list() {
    let c = check(
        "axiom a : ℕ\n\nb : ℕ\nb = a\n\nc : ℕ\nc = suc b\n\nfree : ℕ\nfree = zero\n\naxiom later : Id ℕ c c\n",
    );
    let a = decl(&c, "a");
    assert_eq!((a.status, a.status.name()), (Status::Axiom, "axiom"));
    assert!(a.assumed && a.goals.is_empty() && a.errors.is_empty() && !a.stands_in_with_holes());
    assert!(a.depends_on_axioms.is_empty(), "it does not list itself");
    for (name, rests_on) in [("b", vec!["a"]), ("c", vec!["a"]), ("free", vec![])] {
        let d = decl(&c, name);
        assert_eq!(d.status, Status::Admitted, "{name}: {:?}", d.errors);
        assert_eq!(d.depends_on_axioms, rests_on, "{name}");
        assert!(d.depends_on_holes.is_empty(), "{name}");
    }
    // (an axiom's type may rest on another)
    assert_eq!(decl(&c, "later").depends_on_axioms, ["a"]);
    assert_eq!(c.verdict(), Verdict::AcceptedWithAxioms);
    assert_eq!(c.verdict().name(), "accepted:with-axioms");
    assert!(c.verdict().builds() && !c.accepted());
    assert_eq!(c.hole_counts(), Default::default());
    assert_eq!(listed(&c).len(), 2);
    assert!(
        listed(&c)[0].ends_with("a") && listed(&c)[1].ends_with("later"),
        "{:?}",
        listed(&c)
    );
    // the kernel's own list says the same
    let trust = crate::session::trust_but_for_idle_axioms(&c.globals);
    assert_eq!(trust.assumed.len(), 2);
    assert!(!crate::session::kernel::is_clean(&trust));
}

/// A hole beside an axiom is refused as ever, and outranks it. Under the flag the verdict is the holes', and the two lists stay apart.
#[test]
fn a_hole_in_the_same_run_is_still_a_hole() {
    let src = "axiom a : ℕ\n\nh : ℕ\nh = ?\n\nboth : Id ℕ a h → ℕ\nboth p = a\n";
    let c = check(src);
    assert_eq!(decl(&c, "h").status, Status::HasHoles);
    assert_eq!(decl(&c, "both").status, Status::Skipped);
    assert_eq!(c.verdict(), Verdict::RejectedUser);
    assert_eq!(
        listed(&c).len(),
        1,
        "the list is whole whatever the verdict"
    );
    let c = check_under(src, true);
    assert_eq!(c.verdict(), Verdict::AcceptedWithHoles);
    assert!(decl(&c, "h").stands_in_with_holes() && !decl(&c, "a").stands_in_with_holes());
    assert_eq!(decl(&c, "both").depends_on_axioms, ["a"]);
    assert_eq!(decl(&c, "both").depends_on_holes, ["h"]);
    assert_eq!(listed(&c).len(), 1);
}

/// `accepted()` is the bare verdict, on each of the three types that have it: true exactly where the verdict is [`Verdict::Accepted`]. So a module with an
/// axiom, and under the flag one with a hole, build and are not `accepted()`.
#[test]
fn accepted_is_the_bare_verdict() {
    // (each module, its text, how a file uses it, and the verdict: the module's own, that of a library that holds it, and that of the file)
    let cases = [
        (
            "Plain",
            "pub data Two : Type 0 where\n  ff : Two\n  tt : Two\n",
            "from Plain use Two, ff\n\nt : Two\nt = ff\n",
            Verdict::Accepted,
        ),
        (
            "Axiom",
            "from Plain use Two\n\naxiom pub a : Two\n",
            "from Plain use Two\nfrom Axiom use a\n\nt : Two\nt = a\n",
            Verdict::AcceptedWithAxioms,
        ),
        (
            "Holed",
            "from Plain use Two\n\npub h : Two\nh = ?\n",
            "from Plain use Two\nfrom Holed use h\n\nt : Two\nt = h\n",
            Verdict::AcceptedWithHoles,
        ),
        (
            "Refused",
            "from Plain use Two\n\npub w : Two\nw = Two\n",
            "from Plain use Two\nfrom Refused use w\n\nt : Two\nt = w\n",
            Verdict::RejectedUser,
        ),
        // (items at column 5, and then a line at column 3)
        (
            "Stopped",
            "pub data T : Type 0 where\n    x : T\n  y : T\n",
            "from Stopped use T\n\nt : Type 0\nt = T\n",
            Verdict::RejectedUser,
        ),
    ];
    let texts = cases.map(|(name, text, ..)| (name, text));
    let with_holes = |opts: CheckOptions| CheckOptions {
        allow_holes: true,
        ..opts
    };
    for (name, _, file, verdict) in cases {
        let library = run_over(&texts, &[name], with_holes);
        let m = library.module(name).expect("reported");
        assert_eq!(m.verdict(), verdict, "{name}");
        assert_eq!(m.stopped.is_some(), name == "Stopped", "{name}");
        assert_eq!(m.accepted(), verdict == Verdict::Accepted, "{name}");
        assert_eq!(
            Verdict::of_file(&[], None, &library.modules),
            verdict,
            "{name}"
        );
        assert!(library.unusable.is_empty(), "{name}");
        assert_eq!(library.accepted(), verdict == Verdict::Accepted, "{name}");
        let map = Map::from_iter(texts.map(|(n, s)| (n.to_string(), s.to_string())));
        let c = antt_terms::with_large_stack(move |stack| {
            let opts = CheckOptions {
                axioms: AcceptedAxioms::Only(vec!["Axiom.a".to_string()]),
                ..with_holes(CheckOptions::on(stack))
            };
            check_with(file, "File", &mut MemoryModules(map), opts)
        });
        assert_eq!(c.verdict(), verdict, "a file over {name}");
        assert_eq!(c.accepted(), verdict == Verdict::Accepted, "{name}");
    }
}

/// The type stands on its own: with a hole or an open blank in it the declaration is no axiom, with the flag or without.
#[test]
fn a_hole_or_a_blank_in_the_type_makes_no_axiom() {
    for allow_holes in [false, true] {
        let c = check_under("axiom h : Id ℕ ? zero\n\naxiom u : ℕ → _\n", allow_holes);
        assert_eq!(decl(&c, "h").status, Status::HasHoles);
        assert_eq!(decl(&c, "u").status, Status::Unsolved);
        assert!(!decl(&c, "h").assumed && !decl(&c, "u").assumed);
        assert!(
            listed(&c).is_empty()
                && crate::session::trust_but_for_idle_axioms(&c.globals)
                    .assumed
                    .is_empty()
        );
        assert!(!c.verdict().builds());
    }
    let c = check("axiom u : (A : Type 0) → Id _ zero zero\n");
    assert_eq!(
        decl(&c, "u").status,
        Status::Axiom,
        "a blank that is determined is no open blank"
    );
}

/// Nothing unfolds it: it is equal to itself, at equal arguments, and to nothing else.
#[test]
fn an_axiom_is_a_rigid_head() {
    let c = check(
        "axiom f : ℕ → ℕ\n\nsame : Id ℕ (f zero) (f zero)\nsame = refl\n\nother : Id ℕ (f zero) (f (suc zero))\nother = refl\n\nvalue : Id ℕ (f zero) zero\nvalue = refl\n",
    );
    assert_eq!(decl(&c, "same").status, Status::Admitted);
    assert_eq!(decl(&c, "other").status, Status::Rejected);
    assert_eq!(decl(&c, "value").status, Status::Rejected);
    // on a line its name is idle, and a note says so
    let c = check("axiom f : ℕ → ℕ\n\ng : ℕ\nunfolding f\ng = f zero\n");
    assert_eq!(decl(&c, "g").status, Status::Admitted);
    let notes: Vec<&str> = decl(&c, "g")
        .notes
        .iter()
        .map(|(_, n)| n.as_str())
        .collect();
    assert!(
        notes
            .iter()
            .any(|n| n.contains("`f` is an axiom, which has no body")),
        "{notes:?}"
    );
}

/// Schematic levels, used at two levels; and the parameters of a `mod _` block, which lead its type.
#[test]
fn levels_and_blocks_are_a_definitions() {
    let c = check(
        "axiom pick {ℓ} : (A : Type ℓ) → A → A\n\nlow : ℕ\nlow = pick ℕ zero\n\nhigh : Type 0\nhigh = pick (Type 0) ℕ\n\nmod _ (n : ℕ) where\n  axiom inside : Id ℕ n n\n\n  uses : Id ℕ n n\n  uses = inside\n\nout : Id ℕ zero zero\nout = inside zero\n",
    );
    for name in ["low", "high", "uses", "out"] {
        assert_eq!(
            decl(&c, name).status,
            Status::Admitted,
            "{name}: {:?}",
            decl(&c, name).errors
        );
    }
    assert_eq!(decl(&c, "inside").status, Status::Axiom);
    assert_eq!(decl(&c, "out").depends_on_axioms, ["inside"]);
    assert_eq!(listed(&c).len(), 2);
}

/// To its users an axiom is an abstract definition that nobody unfolds: put a definition in its place, and each of them fares as before.
#[test]
fn a_definition_in_its_place_changes_no_user() {
    let users = "\nuse₁ : ℕ\nuse₁ = f (f zero)\n\nsame : Id ℕ (f zero) (f zero)\nsame = refl\n\napart : Id ℕ (f zero) zero\napart = refl\n\nsolved : Id ℕ (f _) (f zero)\nsolved = refl\n\nunder : {n : ℕ} → Id ℕ (f n) (f n) → ℕ\nunder p = zero\n";
    let statuses = |c: &Checked| -> Vec<(String, Status)> {
        (c.decls.iter().filter(|d| d.name != "f"))
            .map(|d| (d.name.clone(), d.status))
            .collect()
    };
    let axiom = check(&format!("axiom f : ℕ → ℕ\n{users}"));
    let defined = check(&format!("f : ℕ → ℕ\nf n = zero\n{users}"));
    assert_eq!(statuses(&axiom), statuses(&defined));
    assert_eq!(decl(&axiom, "same").status, Status::Admitted, "PREMISE");
    assert_eq!(decl(&axiom, "apart").status, Status::Rejected, "PREMISE");
}

/// In the list of `rw` or `simp` the bare name of a function that is no equation means "open its calls". An axiom has no body to open them by, so
/// it fares as an abstract definition does where that does not unfold: a note tells of it, unless the search for a side condition has made use of it. Where nothing was rewritten, that is the refusal.
#[test]
fn in_a_list_an_axioms_calls_cannot_be_opened() {
    let said = |c: &Checked, name: &str| -> (Status, String) {
        let d = decl(c, name);
        let words = d.errors.first().map(|e| e.words().into_owned());
        let note = || d.notes.first().map(|(_, note)| note.clone());
        (d.status, words.or_else(note).unwrap_or_default())
    };
    let users = "by-rw : Path ℕ (f zero) zero\nby-rw = rw (e, f) (λ _. zero)\n\nby-simp : Path ℕ (f zero) zero\nby-simp = simp (e, f) (λ _. zero)\n\nidle : Path ℕ zero zero\nidle = simp (e, f) (λ _. zero)\n";
    let axiom = check(&format!(
        "axiom f : ℕ → ℕ\n\naxiom e : Path ℕ (f zero) zero\n\n{users}"
    ));
    let defined = check(&format!(
        "f : ℕ → ℕ\nf n = zero\n\ne : Path ℕ (f zero) zero\nunfolding f\ne = λ _. zero\n\n{users}"
    ));
    for (name, verdict) in [
        ("by-rw", Status::Admitted),
        ("by-simp", Status::Admitted),
        ("idle", Status::Rejected),
    ] {
        let (status, told) = said(&axiom, name);
        assert_eq!(status, verdict, "{name}");
        assert!(
            told.contains("`f` is an axiom, which has no body, so its calls cannot be opened"),
            "{name}: {told}"
        );
        let (status, told) = said(&defined, name);
        assert_eq!(status, verdict, "PREMISE: {name}");
        assert!(
            told.contains("`f` does not unfold here, so its calls cannot be opened"),
            "PREMISE: {name}: {told}"
        );
    }
    // An axiom that proves a side condition is of use: one that takes no argument, as a given, and a function, as a rule for the search.
    let c = check(
        "axiom f : ℕ → ℕ\n\naxiom Pos : ℕ → Type 0\n\naxiom pos : Pos zero\n\naxiom all-pos : (n : ℕ) → Pos n\n\naxiom cond : (n : ℕ) → Pos n → Path ℕ (f n) n\n\ngiven-rw : Path ℕ (f zero) zero\ngiven-rw = rw (cond, pos) (λ _. zero)\n\ngiven-simp : Path ℕ (f zero) zero\ngiven-simp = simp (cond, pos) (λ _. zero)\n\nrule-rw : Path ℕ (f zero) zero\nrule-rw = rw (cond, all-pos) (λ _. zero)\n\nrule-simp : Path ℕ (f zero) zero\nrule-simp = simp (cond, all-pos) (λ _. zero)\n",
    );
    for (name, proof) in [
        ("given-rw", "pos"),
        ("given-simp", "pos"),
        ("rule-rw", "all-pos"),
        ("rule-simp", "all-pos"),
    ] {
        let d = decl(&c, name);
        assert_eq!(d.status, Status::Admitted, "{name}: {:?}", d.errors);
        for axiom in ["cond", proof] {
            assert!(
                d.depends_on_axioms.iter().any(|a| a == axiom),
                "{name} rests on {:?}, not on {axiom}",
                d.depends_on_axioms
            );
        }
    }
}

/// What has no meaning beside "no body", and where an axiom would hide in another declaration's report.
#[test]
fn what_an_axiom_does_not_take() {
    for (src, said) in [
        (
            "axiom f : ℕ\nf = zero\n",
            "`f` is an axiom: it has a type and no clauses",
        ),
        (
            "abbrev axiom f : ℕ\n",
            "an axiom has no body, so `abbrev` has nothing to speak of",
        ),
        (
            "unfoldable axiom f : ℕ\n",
            "an axiom has no body, so `unfoldable` has nothing to speak of",
        ),
        ("pub axiom f : ℕ\n", "the marks are written in the order"),
        ("axiom axiom f : ℕ\n", "`axiom` is written once"),
        (
            "g : ℕ\ng = zero\n\naxiom f : ℕ\nunfolding g\n",
            "there is nothing for an `unfolding` line to unfold in",
        ),
        (
            "axiom data D : Type 0 where\n  d : D\n",
            "`axiom` stands in front of a signature",
        ),
        (
            "axiom mutual\n  f : ℕ\n  f = zero\n",
            "`axiom` stands in front of a signature",
        ),
        (
            "mutual\n  axiom f : ℕ\n\n  g : ℕ\n  g = zero\n",
            "is no member of a `mutual` block",
        ),
        (
            "g : ℕ\ng = h\n  where\n    axiom h : ℕ\n",
            "`axiom` cannot appear in a `where` block",
        ),
        (
            "axiom l : (i : 𝕀) → ℕ\n",
            "is a pretype, which is in no universe",
        ),
        ("axiom s : ℕ [ ]\n", "is a pretype, which is in no universe"),
        (
            "mod _ (i : 𝕀) where\n  axiom l : ℕ\n",
            "is a pretype, which is in no universe",
        ),
        ("axiom i : 𝕀\n", "a signature must be a type"),
        ("f : ℕ\n", "`f` is declared but not defined"),
    ] {
        let told = refusal(src);
        assert!(
            told.contains(said),
            "{src}\n  said: {told}\n  wanted: {said}"
        );
    }
    // (a path is a type)
    let c = check("axiom p : (i : 𝕀) → ℕ [ i = 0 ↦ zero | i = 1 ↦ zero ]\n");
    assert_eq!(
        decl(&c, "p").status,
        Status::Axiom,
        "{:?}",
        decl(&c, "p").errors
    );
}

/// Built again through the surface builder, group by group, with records and without, a text with axioms gets the reports that the text gets.
#[test]
fn the_builder_says_what_the_text_says() {
    let src = format!(
        "{NAT}axiom pub a : ℕ\n\nmod _ (n : ℕ) where\n  axiom c : Id ℕ n a\n\nuses : ℕ\nuses = suc a\n"
    );
    let stack = antt_terms::StackBudget::UNLIMITED;
    let path = std::path::Path::new("Main.antt");
    let (rebuilt, driven) = super::entry::replayed_through_the_builder(path, &src, stack, None);
    assert!(driven && rebuilt == 4, "{rebuilt} groups were built again");
}

/// The word is reserved, and is escaped as any reserved word is.
#[test]
fn the_word_is_reserved() {
    // (where a finished text uses the word as a name, each place is told how to write it)
    for src in [
        "axiom : ℕ\naxiom = zero\n",
        "data D : Type 0 where\n  axiom : D\n",
        "record R : Type 0 where\n  axiom : ℕ\n",
        "f : ℕ → ℕ\nf axiom = zero\n",
        "g : ℕ\ng = axiom\n",
        "g : ℕ\ng = suc axiom\n",
        "h : (axiom : ℕ) → ℕ\nh x = x\n",
        "l : ℕ\nl = let axiom = zero in zero\n",
    ] {
        let told = refusal(src);
        assert!(
            told.contains("reserved word") && told.contains("`«axiom»`"),
            "{src}\n  {told}"
        );
    }
    // escaped, it is the name that it was
    let c = check(
        "«axiom» : ℕ\n«axiom» = zero\n\ndata D : Type 0 where\n  d : D\n\nrecord R : Type 0 where\n  «axiom» : D\n\nk : ℕ → ℕ\nk «axiom» = «axiom»\n\nu : ℕ\nu = «axiom»\n",
    );
    assert_eq!(c.verdict(), Verdict::Accepted, "{:?}", c.stopped);
    assert!(c.globals.lookup(&c.kernel_name("axiom")).is_some());
}

/// A run ends by holding its rows to the kernel: an entry with no body of which no row tells is a panic, in every build.
#[test]
fn a_row_that_does_not_tell_is_a_panic() {
    let mut c = check("axiom a : ℕ\n");
    let rows = |c: &Checked| vec![(c.kernel_name(""), c.decls.clone())];
    let held = |rows: &[(String, Vec<DeclReport>)], c: &Checked| {
        let rows = rows.iter().map(|(p, d)| (p.clone(), d.as_slice()));
        crate::session::hold_the_rows_to_the_kernel(&c.globals, 0, rows);
    };
    held(&rows(&c), &c);
    c.decls.iter_mut().for_each(|d| d.assumed = false);
    let said = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| held(&rows(&c), &c)));
    let said = *said
        .expect_err("it panics")
        .downcast::<String>()
        .expect("words");
    assert!(
        said.contains("with no body, and no report of this run says"),
        "{said}"
    );
}

// ------------------------------------------------------------------------------------------------ the cache

const LOW: &str = "pub data Two : Type 0 where\n  ff : Two\n  tt : Two\n\naxiom pub a : Two\n\npub proved : Two\nproved = tt\n\nmod _ (t : Two) where\n  axiom pub within : Id Two t t\n";
const MID: &str = "from Low use Two, a\n\npub b : Two\nb = a\n";
const BY_A_PATH: &str = "pub c : Low.Two\nc = Low.a\n";
const TOP: &str = "from Mid use b\nfrom Low use Two\n\npub d : Two\nd = b\n";
const ALL: [&str; 4] = ["Low", "Mid", "ByAPath", "Top"];

pub(super) struct Room(pub(super) std::path::PathBuf);

impl Room {
    pub(super) fn new(tag: &str) -> Room {
        let root = std::env::temp_dir().join(format!("antt-axioms-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        Room(root)
    }
}

impl Drop for Room {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

pub(super) fn run_over(
    texts: &[(&str, &str)],
    roots: &[&str],
    under: impl FnOnce(CheckOptions) -> CheckOptions + Send + 'static,
) -> LibraryChecked {
    let map: Map<String, String> = (texts.iter())
        .map(|(n, s)| (n.to_string(), s.to_string()))
        .collect();
    let roots: Vec<String> = roots.iter().map(|r| r.to_string()).collect();
    // (every axiom of the texts is accepted, unless `under` says otherwise)
    let axioms = (texts.iter()).flat_map(|(module, text)| {
        let declared = text.lines().filter_map(|line| {
            let rest = line.trim_start().strip_prefix("axiom ")?;
            rest.split(' ').find(|word| *word != "pub")
        });
        declared.map(move |name| format!("{module}.{name}"))
    });
    let axioms = AcceptedAxioms::Only(axioms.collect());
    antt_terms::with_large_stack(move |stack| {
        let opts = CheckOptions {
            axioms,
            ..CheckOptions::on(stack)
        };
        check_modules(&roots, &mut MemoryModules(map), under(opts)).expect("the session opens")
    })
}

fn texts() -> [(&'static str, &'static str); 4] {
    [
        ("Low", LOW),
        ("Mid", MID),
        ("ByAPath", BY_A_PATH),
        ("Top", TOP),
    ]
}

pub(super) fn over(
    dir: std::path::PathBuf,
    session_wanted: bool,
) -> impl FnOnce(CheckOptions) -> CheckOptions + Send {
    move |opts| CheckOptions {
        cache: Some(Cache { dir, threads: 0 }),
        session_wanted,
        ..opts
    }
}

/// What a caller goes by: the run's verdict, each module's, and the list.
fn said(c: &LibraryChecked) -> (Verdict, Vec<(String, Verdict)>, Vec<String>) {
    (
        Verdict::of_file(&[], None, &c.modules),
        (c.modules.iter().map(|m| (m.name.clone(), m.verdict()))).collect(),
        c.axioms().iter().map(|a| a.whole_name()).collect(),
    )
}

/// How many modules the run took from the cache and did not open: it left their files unopened, or did not visit them at all, because they stand as judged (`crate::judged`).
fn unopened(c: &LibraryChecked) -> usize {
    (c.modules.iter())
        .filter(|m| matches!(m.checked_file, CheckedFile::Held(how) if how.unopened()))
        .count()
}

/// THE test of the list. A second run elaborates nothing and opens nothing, and its verdict and its list are the first run's; so are those of a run
/// that loads everything, of a run with no cache, and of a run that finds the files in a directory below. A module that reaches the axiom by
/// a path alone is among them.
#[test]
fn a_warm_run_that_opens_nothing_has_the_cold_runs_verdict_and_list() {
    let room = Room::new("warm");
    let cold = run_over(&texts(), &ALL, over(room.0.join("c"), false));
    let first = said(&cold);
    assert_eq!(first.0, Verdict::AcceptedWithAxioms);
    assert_eq!(first.2, ["Low.a", "Low.within"]);
    let of = |m: &str| first.1.iter().find(|(n, _)| n == m).expect("reported").1;
    assert_eq!(of("Low"), Verdict::AcceptedWithAxioms);
    // (each rests on `Low.a`)
    assert_eq!(
        [of("Mid"), of("ByAPath"), of("Top")],
        [Verdict::AcceptedWithAxioms; 3]
    );
    let rests = |c: &LibraryChecked, m: &str, d: &str| {
        let m = c.module(m).expect("reported");
        (m.decls.iter().find(|r| r.name == d)).map(|r| r.depends_on_axioms.clone())
    };
    for (m, d) in [("Mid", "b"), ("ByAPath", "c"), ("Top", "d")] {
        assert_eq!(rests(&cold, m, d), Some(vec!["Low.a".to_string()]), "{m}");
    }
    // (with the record of what was judged, by which all stand, `Low` with its axioms too; and without it, where each file is judged and left unopened)
    for with_the_record in [true, false] {
        if !with_the_record {
            super::without_the_record(&room.0.join("c"));
        }
        let warm = run_over(&texts(), &ALL, over(room.0.join("c"), false));
        assert_eq!(unopened(&warm), 4, "PREMISE: nothing is opened");
        let stand = |m: &&crate::session::ModuleReport| {
            m.checked_file == CheckedFile::Held(Validity::StandsAsJudged)
        };
        let standing = warm.modules.iter().filter(stand).count();
        assert_eq!(standing, if with_the_record { 4 } else { 0 }, "PREMISE");
        assert!(
            warm.globals.lookup("Low.a").is_none()
                && crate::session::trust_but_for_idle_axioms(&warm.globals)
                    .assumed
                    .is_empty()
        );
        assert_eq!(said(&warm), first);
    }
    let loaded = run_over(&texts(), &ALL, over(room.0.join("c"), true));
    assert!(
        unopened(&loaded) == 0 && loaded.globals.lookup("Low.a").is_some(),
        "PREMISE"
    );
    assert_eq!(said(&loaded), first);
    assert_eq!(
        crate::session::trust_but_for_idle_axioms(&loaded.globals)
            .assumed
            .len(),
        2
    );
    assert_eq!(said(&run_over(&texts(), &ALL, |o| o)), first);
    // from below, as a host's copied files are
    let below = Below {
        dir: room.0.join("c"),
        modules: Default::default(),
        under: vec![String::new()],
        archive: None,
    };
    let own = room.0.join("own");
    let lower = run_over(&texts(), &ALL, move |opts| CheckOptions {
        cache_below: vec![below],
        ..over(own, false)(opts)
    });
    assert_eq!(unopened(&lower), 4, "PREMISE: nothing is opened");
    assert_eq!(said(&lower), first);
    // a run that is asked for the top alone reports what it reaches, and lists the same
    let top = run_over(&texts(), &["Top"], over(room.0.join("c"), false));
    assert_eq!((said(&top).0, said(&top).2), (first.0, first.2.clone()));
    assert_eq!(rested_on(&top), ["Low.a"]);
}

fn rested_on(c: &LibraryChecked) -> Vec<String> {
    (c.axioms_rested_on().iter().map(|a| a.whole_name())).collect()
}

/// What each module rests on, and what each of its axioms rests on, is the same on every road: made from source, left unopened, standing as judged, opened
/// late, loaded, with `--allow-holes` and without. A check counts what the modules that it was asked for rest on: `Free` imports `Mid` and rests on nothing.
#[test]
fn what_a_module_rests_on_is_the_same_on_every_road() {
    let texts = |top| {
        [
            ("Low", "axiom pub T : Type 0\n\naxiom pub idle : Type 0\n"),
            (
                "Mid",
                "axiom pub t : Low.T\n\npub data One : Type 0 where\n  it : One\n\npub n : One\nn = it\n\npub data D : Type 0 where\n  d : Low.T → D\n",
            ),
            ("Free", "pub m : Mid.One\nm = Mid.n\n"),
            ("Top", top),
        ]
    };
    let top = "pub u : Low.T\nu = Mid.t\n";
    let edited = "pub u : Low.T\nu = Mid.t\n\npub v : Low.T\nv = u\n";
    let told = |c: &LibraryChecked| -> Vec<String> {
        let of = |m: &crate::session::ModuleReport| {
            let rows = m.decls.iter().filter(|d| d.status == Status::Axiom);
            let rows: Vec<_> = rows.map(|d| (&d.name, &d.depends_on_axioms)).collect();
            let rests_on: Vec<_> = m.rests_on.iter().map(|a| a.whole_name()).collect();
            format!("{} {rests_on:?} {rows:?}", m.name)
        };
        c.modules.iter().map(of).collect()
    };
    let wanted = [
        r#"Low [] [("T", []), ("idle", [])]"#,
        r#"Mid ["Low.T"] [("t", ["Low.T"])]"#,
        r#"Free [] []"#,
        r#"Top ["Low.T", "Mid.t"] []"#,
    ];
    for allow_holes in [false, true] {
        let room = Room::new(&format!("roads-{allow_holes}"));
        let run = |top, roots: &[&str], session_wanted| {
            let over = over(room.0.join("c"), session_wanted);
            run_over(&texts(top), roots, move |opts| CheckOptions {
                allow_holes,
                ..over(opts)
            })
        };
        let all = ["Low", "Mid", "Free", "Top"];
        assert_eq!(told(&run(top, &all, false)), wanted, "from source");
        let again = run(top, &all, false);
        let how: Vec<_> = (again.modules.iter())
            .map(|m| (&m.origin, &m.checked_file))
            .collect();
        assert_eq!(unopened(&again), 4, "PREMISE: nothing is opened: {how:?}");
        let stands = CheckedFile::Held(Validity::StandsAsJudged);
        assert!(
            allow_holes || again.modules.iter().all(|m| m.checked_file == stands),
            "PREMISE: without the flag all stand"
        );
        assert_eq!(told(&again), wanted, "standing, or left unopened");
        super::without_the_record(&room.0.join("c"));
        assert_eq!(told(&run(top, &all, false)), wanted, "left unopened");
        let late = run(edited, &all, false);
        assert!(late.globals.lookup("Mid.t").is_some(), "PREMISE");
        assert_eq!(told(&late), wanted, "opened late");
        assert_eq!(told(&run(edited, &all, true)), wanted, "loaded");
        assert_eq!(rested_on(&late), ["Low.T", "Low.idle", "Mid.t"]);
        for session_wanted in [false, true] {
            let free = run(edited, &["Free"], session_wanted);
            assert!(free.accepted() && rested_on(&free).is_empty());
            assert_eq!(free.axioms().len(), 3);
            let top = run(edited, &["Top"], session_wanted);
            assert!(!top.accepted());
            assert_eq!(rested_on(&top), ["Low.T", "Mid.t"]);
        }
    }
}

/// A body two modules down takes up an axiom and drops it again. The files above follow, where they are judged apart from the session and where they are
/// judged in it (for a caller that wants the session).
#[test]
fn a_file_follows_a_body_below_it_however_it_is_judged() {
    for session_wanted in [false, true] {
        let room = Room::new(&format!("follows-{session_wanted}"));
        for (body, rests_on) in [("proved", &[][..]), ("a", &["Low.a"]), ("proved", &[])] {
            let mid = format!("from Low use Two\n\npub b : Two\nb = Low.{body}\n");
            let above = "pub e : Low.Two\ne = Top.d\n";
            let texts = [("Low", LOW), ("Mid", &mid), ("Top", TOP), ("Above", above)];
            let c = run_over(&texts, &["Above"], over(room.0.join("c"), session_wanted));
            assert_eq!(rested_on(&c), rests_on, "{body}, {session_wanted}");
        }
    }
}

/// An edit above the axiom's module: its file, left unopened at its turn, is opened when the edited module needs it, the check does not start
/// over, and what is elaborated names the axiom that it rests on.
#[test]
fn a_file_that_is_opened_late_brings_its_axioms() {
    let room = Room::new("late");
    let first = said(&run_over(&texts(), &ALL, over(room.0.join("c"), false)));
    let mut edited = texts();
    edited[3].1 = "from Mid use b\nfrom Low use Two\n\npub d : Two\nd = b\n\npub e : Two\ne = d\n";
    let c = run_over(&edited, &ALL, over(room.0.join("c"), false));
    assert!(c.first_attempt.is_none(), "it started over");
    assert!(
        c.globals.lookup("Low.a").is_some(),
        "PREMISE: Low is opened"
    );
    assert_eq!((said(&c).0, said(&c).2), (first.0, first.2));
    let top = c.module("Top").expect("reported");
    let e = top
        .decls
        .iter()
        .find(|d| d.name == "e")
        .expect("elaborated");
    assert_eq!(
        (e.status, &e.depends_on_axioms[..]),
        (Status::Admitted, &["Low.a".to_string()][..])
    );
}

/// An edit beside the axiom, in its own module: the axiom comes from its record, as an axiom.
#[test]
fn an_axioms_record_brings_an_axiom() {
    let room = Room::new("record");
    run_over(&texts(), &ALL, over(room.0.join("c"), false));
    let low = LOW.replace("proved = tt", "proved = ff");
    let mut edited = texts();
    edited[0].1 = &low;
    let c = run_over(&edited, &ALL, over(room.0.join("c"), false));
    let a = c.module("Low").expect("reported");
    let a = a.decls.iter().find(|d| d.name == "a").expect("a row");
    assert!(a.reused, "PREMISE: installed from its record");
    assert!(a.status == Status::Axiom && a.assumed);
    assert_eq!(said(&c).2, ["Low.a", "Low.within"]);
}

/// A definition turns into an axiom at the same type, and back. The axiom's own module is elaborated anew, so the list follows, whatever of
/// the files above is kept.
#[test]
fn a_definition_that_turns_into_an_axiom_is_listed() {
    let room = Room::new("turns");
    let proved = LOW.replace("axiom pub a : Two\n", "pub a : Two\na = ff\n");
    let mut before = texts();
    before[0].1 = &proved;
    let c = run_over(&before, &ALL, over(room.0.join("c"), false));
    assert_eq!(said(&c).2, ["Low.within"]);
    let c = run_over(&texts(), &ALL, over(room.0.join("c"), false));
    assert_eq!(said(&c).2, ["Low.a", "Low.within"]);
    assert_eq!(said(&c), said(&run_over(&texts(), &ALL, |o| o)));
    let c = run_over(&before, &ALL, over(room.0.join("c"), false));
    assert_eq!(said(&c).2, ["Low.within"]);
}

/// A file whose line tells of fewer axioms than its body holds. Whoever opens it refuses the whole body, elaborates the module, and lists all.
#[test]
fn a_line_that_tells_too_little_is_refused_by_whoever_opens_the_file() {
    let room = Room::new("line");
    let dir = room.0.join("c");
    let first = said(&run_over(&texts(), &ALL, over(dir.clone(), true)));
    let path = (Cache {
        dir: dir.clone(),
        threads: 0,
    })
    .path_of("Low");
    let bytes = std::fs::read(&path).expect("Low's file");
    let at = (bytes.windows(11).position(|w| w == b"--@ axioms ")).expect("the line");
    let end = at
        + bytes[at..]
            .iter()
            .position(|&b| b == b'\n')
            .expect("its end");
    let spoiled = [&bytes[..at], &b"--@ axioms []"[..], &bytes[end..]].concat();
    let spoiled = crate::artifact::resealed(&spoiled).expect("sealed again");
    std::fs::write(&path, spoiled).expect("written");
    let c = run_over(&texts(), &ALL, over(dir, true));
    let low = c.module("Low").expect("reported");
    assert!(
        low.origin.kernel_checked(),
        "it was taken: {:?}",
        low.checked_file
    );
    assert_eq!(said(&c), first);
}

/// A file in which a row of something else than a definition with no body says that it is an axiom. The load is refused part-way, as for any
/// other fault in a row: that run accepts nothing of the module and calls it a bug in antt, a marker takes the file's place, and the next run
/// elaborates the module and says what the first said.
#[test]
fn a_row_that_wrongly_says_that_it_is_an_axiom_is_refused() {
    let room = Room::new("row");
    let dir = room.0.join("c");
    let first = said(&run_over(&texts(), &ALL, over(dir.clone(), true)));
    let path = (Cache {
        dir: dir.clone(),
        threads: 0,
    })
    .path_of("Low");
    let bytes = std::fs::read(&path).expect("Low's file");
    let (was, now) = (&b"\"axiom\":false"[..], &b"\"axiom\":true "[..]);
    let at = (bytes.windows(was.len()).position(|w| w == was)).expect("a row that is no axiom");
    let spoiled = [&bytes[..at], now, &bytes[at + was.len()..]].concat();
    let spoiled = crate::artifact::resealed(&spoiled).expect("sealed again");
    std::fs::write(&path, spoiled).expect("written");
    let c = run_over(&texts(), &ALL, over(dir.clone(), true));
    let low = c.module("Low").expect("reported");
    assert_eq!(low.verdict(), Verdict::RejectedElaboratorBug);
    assert!(
        format!("{:?}", low.checked_file).contains("says that it is an axiom"),
        "{:?}",
        low.checked_file
    );
    assert_eq!(said(&run_over(&texts(), &ALL, over(dir, true))), first);
}

/// A planted fault: the writer is handed an empty axioms line. It reads its bytes back, finds an entry with no body that no line states, and
/// returns nothing: no such file is ever written, so no later run can leave it unopened and list too little.
#[test]
fn a_writer_that_drops_the_line_writes_no_file() {
    let room = Room::new("writer");
    let dir = room.0.join("c");
    let first = said(&run_over(&texts(), &ALL, |o| o));
    let planted = over(dir.clone(), false);
    let c = run_over(&texts(), &ALL, move |opts| {
        crate::session::THE_AXIOMS_LINE_IS_DROPPED.set(true);
        planted(opts)
    });
    assert_eq!(said(&c), first);
    let told: Vec<String> = (c.all_caught().iter())
        .map(|(m, caught)| format!("{m}: {}", caught.what))
        .collect();
    assert!(
        told.iter()
            .any(|t| t.starts_with("Low: ") && t.contains("definition(s) with no body")),
        "{told:?}"
    );
    let warm = run_over(&texts(), &ALL, over(dir, false));
    let low = warm.module("Low").expect("reported");
    assert!(
        low.origin.kernel_checked(),
        "a file of Low was taken: {:?}",
        low.checked_file
    );
    assert_eq!(said(&warm), first);
}

/// An axiom with a note has one row from the cache, as it has from its text: its notes stand on the axioms line, and not on the notes line too.
#[test]
fn an_axiom_with_a_note_comes_back_once() {
    let room = Room::new("note");
    let low = "pub data Two : Type 0 where\n  ff : Two\n\nabbrev s : Type 0\ns = Two\n\naxiom pub t : unfold s in Two\n";
    let rows = |c: &LibraryChecked| {
        let m = c.module("Low").expect("reported");
        let noted: Vec<String> = match &m.origin {
            crate::session::ModuleOrigin::Artifact { notes, .. } => {
                notes.iter().map(|n| n.name.clone()).collect()
            }
            _ => Vec::new(),
        };
        let t = m.decls.iter().filter(|d| d.name == "t");
        (
            t.map(|d| (d.status, d.notes.clone())).collect::<Vec<_>>(),
            noted,
        )
    };
    let cold = rows(&run_over(
        &[("Low", low)],
        &["Low"],
        over(room.0.join("c"), true),
    ));
    assert!(
        cold.0.len() == 1 && !cold.0[0].1.is_empty(),
        "PREMISE: it has a note: {cold:?}"
    );
    let warm = rows(&run_over(
        &[("Low", low)],
        &["Low"],
        over(room.0.join("c"), true),
    ));
    assert_eq!(warm.0, cold.0);
    assert!(!warm.1.contains(&"t".to_string()), "{warm:?}");
}

// ------------------------------------------------------------------------------------------------ a plug-in's module

/// A plug-in whose module `G.Given` is filled with one axiom, `given : Type 1`, by [`crate::build::Group::axiom`].
struct Assumes;

impl crate::plugin::Plugin for Assumes {
    fn root(&self) -> &str {
        "G"
    }
    fn describe(&self) -> String {
        "a plug-in that fills a module with an axiom".into()
    }
    fn children(&self, name: &str) -> Option<Vec<crate::session::Child>> {
        let given = crate::session::Child {
            name: "Given".into(),
            public: true,
        };
        Some(if name == "G" { vec![given] } else { Vec::new() })
    }
    fn module(&self, name: &str) -> Result<crate::plugin::PluginModule, String> {
        if name != "G.Given" {
            return Err(format!("no module `{name}`"));
        }
        let text = crate::plugin::Stretch::at_the_margin("given", crate::span::Handle(0));
        Ok(crate::plugin::PluginModule {
            built: Some(crate::plugin::BuiltModule {
                stretches: vec![text],
                uses: Vec::new(),
                imports: Vec::new(),
                ..crate::plugin::BuiltModule::default()
            }),
            syntax: Vec::new(),
            identity: String::new(),
            keeps_its_imports: false,
        })
    }
    fn build(
        &self,
        _: &crate::plugin::Bracket<'_>,
        _: &mut crate::plugin::Scope<'_, '_, '_>,
    ) -> Result<crate::build::Node, crate::plugin::Refusal> {
        unreachable!("no module has syntax")
    }
    fn format(
        &self,
        _: &crate::plugin::Bracket<'_>,
        _: &mut crate::fmt::FmtScope<'_>,
    ) -> Result<String, crate::plugin::Refusal> {
        unreachable!("no module has syntax")
    }
    fn fill<'t>(
        &self,
        _: &str,
        mut m: crate::plugin::Filling<'_, 't>,
        mut names: crate::names::NameTable<'_, 't>,
    ) -> Result<(), crate::plugin::Refusal> {
        let at = crate::span::Span::new(0, 5);
        let mut g = m.builder().group(&[], &[]);
        let ty = g.universe(crate::build::Level::num(1), at);
        let given = names.name(&super::nm(m.written(0)), at)?;
        m.submit(&names, &g.axiom(given, ty).expect("closes"));
        Ok(())
    }
}

/// The road that a host takes: a plug-in fills a module with an axiom, and a text reaches it by a path alone. The axiom is listed by its whole name, cold,
/// and warm where nothing is opened.
#[test]
fn an_axiom_that_a_plug_in_submits_is_listed_cold_and_warm() {
    let room = Room::new("fill");
    let run = |dir: std::path::PathBuf| {
        antt_terms::with_large_stack(move |stack| {
            let texts = [("User", "pub u : Type 1\nu = G.Given.given\n")];
            let texts = texts.map(|(n, s)| (n.to_string(), s.to_string()));
            let plugins =
                crate::plugin::Plugins::new(vec![std::sync::Arc::new(Assumes)]).expect("one");
            let inner = Box::new(MemoryModules(Map::from_iter(texts)));
            let mut resolve =
                crate::plugin::WithPlugins::new(inner, plugins).expect("each root is a library");
            let opts = CheckOptions {
                axioms: AcceptedAxioms::Only(vec!["G.Given.given".to_string()]),
                ..over(dir, false)(CheckOptions::on(stack))
            };
            check_modules(&["User".to_string()], &mut resolve, opts).expect("the session opens")
        })
    };
    let cold = run(room.0.join("c"));
    assert_eq!(
        said(&cold).0,
        Verdict::AcceptedWithAxioms,
        "{:?}",
        said(&cold)
    );
    assert_eq!(said(&cold).2, ["G.Given.given"]);
    let user = cold.module("User").expect("reported");
    assert_eq!(user.decls[0].depends_on_axioms, ["G.Given.given"]);
    // (with the record of what was judged, and without it)
    for with_the_record in [true, false] {
        if !with_the_record {
            super::without_the_record(&room.0.join("c"));
        }
        let warm = run(room.0.join("c"));
        assert_eq!(
            unopened(&warm),
            warm.modules.len(),
            "PREMISE: nothing is opened"
        );
        assert!(
            crate::session::trust_but_for_idle_axioms(&warm.globals)
                .assumed
                .is_empty(),
            "PREMISE"
        );
        assert_eq!(said(&warm), said(&cold));
    }
}

/// A plug-in whose module `G.Given` is filled with an axiom, then `n` definitions `dK : Type 1 = Type 0`, then `user : Type 1 = given`, each a group of its
/// own, all at one place: as a host fills a generated module.
struct Many {
    n: usize,
}

impl crate::plugin::Plugin for Many {
    fn root(&self) -> &str {
        "G"
    }
    fn describe(&self) -> String {
        "a plug-in that fills a module with many definitions at one place".into()
    }
    fn children(&self, name: &str) -> Option<Vec<crate::session::Child>> {
        let given = crate::session::Child {
            name: "Given".into(),
            public: true,
        };
        Some(if name == "G" { vec![given] } else { Vec::new() })
    }
    fn module(&self, name: &str) -> Result<crate::plugin::PluginModule, String> {
        if name != "G.Given" {
            return Err(format!("no module `{name}`"));
        }
        let text = crate::plugin::Stretch::at_the_margin("given", crate::span::Handle(0));
        Ok(crate::plugin::PluginModule {
            built: Some(crate::plugin::BuiltModule {
                stretches: vec![text],
                uses: Vec::new(),
                imports: Vec::new(),
                ..crate::plugin::BuiltModule::default()
            }),
            syntax: Vec::new(),
            identity: String::new(),
            keeps_its_imports: false,
        })
    }
    fn build(
        &self,
        _: &crate::plugin::Bracket<'_>,
        _: &mut crate::plugin::Scope<'_, '_, '_>,
    ) -> Result<crate::build::Node, crate::plugin::Refusal> {
        unreachable!("no module has syntax")
    }
    fn format(
        &self,
        _: &crate::plugin::Bracket<'_>,
        _: &mut crate::fmt::FmtScope<'_>,
    ) -> Result<String, crate::plugin::Refusal> {
        unreachable!("no module has syntax")
    }
    fn fill<'t>(
        &self,
        _: &str,
        mut m: crate::plugin::Filling<'_, 't>,
        mut names: crate::names::NameTable<'_, 't>,
    ) -> Result<(), crate::plugin::Refusal> {
        let at = crate::span::Span::new(0, 5);
        let mut g = m.builder().group(&[], &[]);
        let ty = g.universe(crate::build::Level::num(1), at);
        let given = names.name(&super::nm(m.written(0)), at)?;
        let given = m
            .submit(&names, &g.axiom(given, ty).expect("closes"))
            .minted[0]
            .1;
        for k in 0..self.n {
            let mut g = m.builder().group(&[], &[]);
            let ty = g.universe(crate::build::Level::num(1), at);
            let body = g.universe(crate::build::Level::num(0), at);
            g.clause(crate::build::Lhs::Alias, body, Vec::new(), at);
            let name = names.given(&super::nm(&format!("d{k}")), "a test's plug-in", at)?;
            m.submit(&names, &g.function(name, ty).expect("closes"));
        }
        let mut g = m.builder().group(&[], &[]);
        let ty = g.universe(crate::build::Level::num(1), at);
        let body = g.global(given, at);
        g.clause(crate::build::Lhs::Alias, body, Vec::new(), at);
        let name = names.given(&super::nm("user"), "a test's plug-in", at)?;
        m.submit(&names, &g.function(name, ty).expect("closes"));
        Ok(())
    }
}

/// A host's session settles after every group what the group's declarations rest on, once it holds a definition with no body. That costs what the group
/// entered, and no walk over the session's rows: else a module of n groups costs n times the table.
#[test]
fn what_a_filled_module_rests_on_is_settled_from_each_groups_own_rows() {
    const N: usize = 300;
    let c = antt_terms::with_large_stack(move |stack| {
        let plugins =
            crate::plugin::Plugins::new(vec![std::sync::Arc::new(Many { n: N })]).expect("one");
        let inner = Box::new(MemoryModules(Map::default()));
        let mut resolve =
            crate::plugin::WithPlugins::new(inner, plugins).expect("each root is a library");
        check_modules(
            &["G.Given".to_string()],
            &mut resolve,
            CheckOptions::on(stack),
        )
        .expect("the session opens")
    });
    let m = c.module("G.Given").expect("reported");
    assert!(m.stopped.is_none());
    let admitted = |d: &&DeclReport| d.status == Status::Admitted && d.depends_on_axioms.is_empty();
    assert_eq!(
        (m.decls.len(), m.decls.iter().filter(admitted).count()),
        (N + 2, N)
    );
    let user = m.decls.last().expect("the last group's");
    assert_eq!(
        (&*user.name, user.status, &user.depends_on_axioms[..]),
        ("user", Status::Admitted, &["given".to_string()][..])
    );
    // (room for a few walks over the whole table)
    let (walked, rows) = (c.table.rows_walked_by_place.get(), c.table.len() as u64);
    assert!(
        rows > N as u64 && walked < 10 * rows,
        "{walked} rows walked, of {rows}"
    );
}

/// Every session holds the built-in axioms, so every module's report is asked what it rests on. That costs the module's own rows, and not the table's.
#[test]
fn a_modules_report_is_settled_by_its_own_rows() {
    const N: usize = 60;
    let names: Vec<String> = (0..N).map(|k| format!("M{k}")).collect();
    let texts = (names.iter()).map(|m| (m.clone(), "pub t : Type 1\nt = Type 0\n".to_string()));
    let mut resolve = MemoryModules(texts.collect());
    let c = antt_terms::with_large_stack(move |stack| {
        check_modules(&names, &mut resolve, CheckOptions::on(stack)).expect("the session opens")
    });
    assert!(c.accepted());
    let (walked, rows) = (c.table.rows_walked_by_place.get(), c.table.len() as u64);
    assert!(walked < 10 * rows, "{walked} rows walked, of {rows}");
}

// ------------------------------------------------------------------------------------------------ which axioms a check accepts

/// Every way of checking over a project accepts what its file names and what the host names; a host that says "only these" takes nothing from the file. A
/// module that is refused so keeps its rows, does not count as waiting on another, and outranks a limit that another module met.
#[test]
fn a_host_accepts_with_the_project_file_or_without_it() {
    let room = Room::new("accepts");
    let project = r#"{"name":"l","axioms":["l.Low.a"]}"#;
    for (file, text) in [
        ("antt-project.json", project),
        ("src/Lib.antt", "pub mod Low\npub mod Top\n"),
        (
            "src/Low.antt",
            "axiom pub a : Type 1\n\naxiom pub b : Type 1\n",
        ),
        ("src/Top.antt", "pub t : Type 1\nt = l.Low.a\n"),
    ] {
        let path = room.0.join(file);
        std::fs::create_dir_all(path.parent().expect("a folder")).expect("folders");
        std::fs::write(path, text).expect("written");
    }
    let dir = room.0.clone();
    antt_terms::with_large_stack(move |stack| {
        let project = crate::project::Project::read(&dir.join("antt-project.json")).expect("read");
        let names = |names: &[&str]| names.iter().map(|n| n.to_string()).collect();
        let lacking = |list: &[crate::session::RestedOn]| -> Vec<String> {
            list.iter().map(|a| a.name.clone()).collect()
        };
        for (axioms, low, top) in [
            (AcceptedAxioms::default(), &["b"][..], &[][..]),
            (
                AcceptedAxioms::TheProjectsAnd(names(&["l.Low.b"])),
                &[],
                &[],
            ),
            (AcceptedAxioms::Only(names(&["l.Low.b"])), &["a"], &["a"]),
            (AcceptedAxioms::Only(Vec::new()), &["a", "b"], &["a"]),
        ] {
            let opts = CheckOptions {
                axioms,
                ..CheckOptions::on(stack)
            };
            let verdict = |lacks: &[&str]| match lacks {
                [] => Verdict::AcceptedWithAxioms,
                _ => Verdict::RejectedUser,
            };
            let c = crate::session::check_library(&project, 0, opts.clone()).expect("opens");
            for (name, lacks) in [("l.Low", low), ("l.Top", top)] {
                let m = c.module(name).expect("reported");
                assert_eq!(lacking(&m.not_accepted), lacks, "{name}");
                assert_eq!(m.verdict(), verdict(lacks), "{name}");
                assert!(!m.only_waiting(), "{name}");
            }
            assert!(c.module("l.Top").expect("reported").all_admitted());
            assert_eq!(Verdict::of_file(&[], None, &c.modules), verdict(low));
            let path = dir.join("src/Top.antt");
            let src = std::fs::read_to_string(&path).expect("read");
            let file = crate::session::check_path(&path, &src, opts);
            assert_eq!(lacking(&file.not_accepted), top);
            assert_eq!(file.verdict(), verdict(top));
        }
    });
    let texts = [
        ("Given", "axiom pub a : Type 1\n"),
        ("Long", "pub f : Type 1 → Type 1\nf x = x\n"),
    ];
    let starved = |accepted: &[&str]| {
        let axioms = AcceptedAxioms::Only(accepted.iter().map(|a| a.to_string()).collect());
        let mut c = run_over(&texts, &["Given", "Long"], |opts| CheckOptions {
            axioms,
            ..opts
        });
        let long = (c.modules.iter_mut().find(|m| m.name == "Long")).expect("reported");
        let at_a_limit = crate::elab::error::ElabError::new(
            crate::elab::error::ElabErrorKind::ResourceLimit,
            Default::default(),
            "a limit",
        );
        long.stopped = Some(at_a_limit.limited_by(Some(crate::elab::error::Limit::Steps)));
        Verdict::of_file(&[], None, &c.modules)
    };
    assert_eq!(starved(&["Given.a"]), Verdict::StepLimit);
    assert_eq!(starved(&[]), Verdict::RejectedUser);
}

/// An editor shows an error at the first declaration that rests on an axiom which is not accepted, and none once its host accepts the axiom.
#[test]
fn an_editor_shows_an_axiom_that_is_not_accepted() {
    use antt_ide::FrontEnd as _;
    let text = "u : Type 1\nu = Low.a\n";
    for (accepted, shown) in [(&[][..], &["u"][..]), (&["Low.a".to_string()], &[])] {
        let surface = crate::ide::Surface::on_stack(antt_terms::StackBudget::UNLIMITED)
            .with_resolver(Box::new(|_, _| {
                let low = ("Low".to_string(), "axiom pub a : Type 1\n".to_string());
                let texts = MemoryModules(Map::from_iter([low]));
                Ok(("File".to_string(), Box::new(texts)))
            }))
            .with_axioms(AcceptedAxioms::Only(accepted.to_vec()));
        let analysis = surface.analyze("File.antt", text);
        let refused: Vec<&str> = (analysis.diagnostics().into_iter())
            .filter(|d| d.kind == crate::report::AXIOM_NOT_ACCEPTED)
            .map(|d| &text[d.span.start as usize..d.span.end as usize])
            .collect();
        assert_eq!(refused, shown);
    }
}

/// One list of axioms has other names in the module that declares them, and a list with a hole in it is told each time.
#[test]
fn a_list_is_named_for_each_module() {
    let low = "pub data Two : Type 0 where\n  tt : Two\n\naxiom pub a : Two\n\npub p : Two\np = a\n\npub hole : Two\nhole = ?\n\npub q : Two\nq = hole\n\npub r : Two\nr = hole\n";
    let top = "from Low use Two, a, p\n\npub b : Two\nb = a\n\npub c : Two\nc = p\n";
    let opts = |opts| CheckOptions {
        allow_holes: true,
        ..opts
    };
    let c = run_over(&[("Low", low), ("Top", top)], &["Low", "Top"], opts);
    let on = |m: &str, d: &str| {
        let all = &c.module(m).expect("reported").decls;
        let d = all.iter().find(|it| it.name == d).expect("declared");
        [&d.depends_on_axioms, &d.depends_on_holes].map(|it| it.join(" "))
    };
    assert_eq!([on("Low", "p"), on("Top", "b")], [["a", ""], ["Low.a", ""]]);
    assert_eq!([on("Low", "q"), on("Low", "r")], [["", "hole"]; 2]);
}

// ------------------------------------------------------------------------------------------------ an accepted axiom is written out

/// Axioms whose statements leave a part to antt, one for each kind of part that a text is known to draw, and beside each a twin that writes the part out. `leveled`
/// leaves out a level argument alone, which is no such part.
const PARTS: &str = "abbrev keep : {A : Type 0} → A → A\nkeep a = a\n\n\
    axiom same : Id ℕ (keep zero) zero\n\n\
    axiom same' : Id ℕ (keep {A = ℕ} zero) zero\n\n\
    record Tagged (A : Type 0) : Type 0 where\n  tag : ℕ\n\n\
    abbrev tag_of : (A : Type 0) ⦃t : Tagged A⦄ → ℕ\ntag_of A ⦃t⦄ = t.tag\n\n\
    instance abbrev nat : Tagged ℕ\nnat = record { tag = zero }\n\n\
    axiom tagged : Id ℕ (tag_of ℕ) zero\n\n\
    axiom tagged' : Id ℕ (tag_of ℕ ⦃t = nat⦄) zero\n\n\
    infixl 6 ◌+◌\nabbrev ◌+◌ : ℕ → ℕ → ℕ\nzero + n = n\nsuc m + n = suc (m + n)\n\n\
    abbrev +-zero : (n : ℕ) → Path ℕ (n + zero) n\n+-zero zero = λ _. zero\n+-zero (suc n) = λ i. suc (+-zero n i)\n\n\
    abbrev hold : (n : ℕ) → Path ℕ (n + zero) n → ℕ\nhold n p = n\n\n\
    axiom by-simp : (k : ℕ) → Id ℕ (hold k (simp +-zero (λ _. k))) k\n\n\
    axiom by-simp' : (k : ℕ) → Id ℕ (hold k (+-zero k)) k\n\n\
    Shut : Type 0\nShut = ℕ\n\n\
    axiom opened : unfold Shut in Id Shut zero zero\n\n\
    abbrev Open : Type 0\nOpen = ℕ\n\n\
    axiom opened' : Id Open zero zero\n\n\
    axiom blank : Id _ zero zero\n\n\
    axiom blank' : Id ℕ zero zero\n\n\
    abbrev pick {ℓ} : (A : Type ℓ) → A → A\npick A a = a\n\n\
    axiom leveled : Id ℕ (pick ℕ zero) zero\n\n\
    mod _ {B : Type 0} (c : B) (b : Id B (keep c) c) where\n  axiom in-block : B\n";

/// Each of [`PARTS`] that leaves a part to antt: its name, the kind of the part, and the text with which the part begins.
fn left_out() -> [(&'static str, crate::report::FilledIn, &'static str); 6] {
    use crate::report::FilledIn;
    [
        ("same", FilledIn::ImplicitArgument, "keep zero"),
        ("tagged", FilledIn::Instance, "tag_of ℕ"),
        ("by-simp", FilledIn::TacticCall, "simp +-zero"),
        ("opened", FilledIn::UnfoldIn, "unfold Shut in"),
        ("blank", FilledIn::Blank, "_ zero"),
        // (in a parameter of the block, which stands outside the axiom's own text: told at the axiom's name)
        ("in-block", FilledIn::ImplicitArgument, "in-block : B"),
    ]
}

const WRITTEN_OUT: [&str; 6] = [
    "same'", "tagged'", "by-simp'", "opened'", "blank'", "leveled",
];

fn check_accepting(src: &str, accepted: &[&str]) -> Checked {
    let src = format!("{NAT}{src}");
    // (a text that is checked alone is the module `scratch.T`)
    let axioms = AcceptedAxioms::Only(accepted.iter().map(|a| format!("scratch.T.{a}")).collect());
    antt_terms::with_large_stack(move |stack| {
        check_file_with(
            &src,
            CheckOptions {
                axioms,
                ..CheckOptions::on(stack)
            },
        )
    })
}

/// In every run, whatever it accepts: an axiom whose statement leaves a part to antt has a note of the kind at the first such part, by which its row says which
/// kind of part it is; and an axiom that is written out has none. Each is an axiom all the same. A level argument that is left out draws no note.
#[test]
fn a_part_of_an_axioms_statement_that_antt_fills_in_is_noted_on_its_row() {
    use crate::report::NoteKind;
    let c = check(PARTS);
    let src = format!("{NAT}{PARTS}");
    for (name, what, begins) in left_out() {
        let d = decl(&c, name);
        assert_eq!(d.status, Status::Axiom, "{name}: {:?}", d.errors);
        let parts = d.filled_in();
        assert_eq!(parts.len(), 1, "{name}: {parts:?}");
        assert_eq!(parts[0].what, what, "{name}");
        let at = &src[parts[0].at.start as usize..];
        assert!(at.starts_with(begins), "{name}: it stands at `{at:.20}`");
        let noted: Vec<_> = (d.noted.iter())
            .filter(|note| note.kind == NoteKind::AxiomStatementFilledIn)
            .collect();
        assert_eq!(noted.len(), 1, "{name}");
        assert_eq!(
            crate::report::note_kind(&noted[0].words()),
            Some("axiom-statement-is-filled-in")
        );
        assert_eq!(noted[0].words(), crate::report::axiom_filled_in_note(what));
    }
    for name in WRITTEN_OUT {
        let d = decl(&c, name);
        assert_eq!(d.status, Status::Axiom, "{name}: {:?}", d.errors);
        assert!(d.filled_in().is_empty(), "{name}: {:?}", d.notes);
        assert!(d.notes.is_empty(), "{name}: {:?}", d.notes);
    }
    assert_eq!(c.verdict(), Verdict::AcceptedWithAxioms);
    // what is no axiom has no such note, however much antt fills in
    let c = check(
        "abbrev keep : {A : Type 0} → A → A\nkeep a = a\n\nplain : Id _ (keep zero) zero\nplain = refl\n",
    );
    let plain = decl(&c, "plain");
    assert_eq!(plain.status, Status::Admitted, "{:?}", plain.errors);
    assert!(plain.filled_in().is_empty() && plain.notes.is_empty());
}

/// THE RULE. A check that names an axiom does not accept it while antt fills in a part of its statement: the verdict is the one of an axiom that is not
/// named, and the refusal says which part, where, and how to write it out. The twin that is written out is accepted by its name. And what a run accepts
/// moves nothing else: every declaration has the same status and the same notes whether the axioms are named or not.
#[test]
fn a_named_axiom_is_accepted_only_if_its_statement_is_written_out() {
    let src = format!("{NAT}{PARTS}");
    let rows = |c: &Checked| -> Vec<(String, Status, Vec<String>)> {
        (c.decls.iter())
            .map(|d| {
                let notes = d.notes.iter().map(|note| note.1.clone()).collect();
                (d.name.clone(), d.status, notes)
            })
            .collect()
    };
    let names = |list: &[crate::session::RestedOn]| -> Vec<String> {
        list.iter().map(|a| a.name.clone()).collect()
    };
    let all: Vec<&str> = (left_out().iter().map(|it| it.0))
        .chain(WRITTEN_OUT)
        .collect();
    let named = check_accepting(PARTS, &all);
    let mut refused: Vec<&str> = left_out().iter().map(|it| it.0).collect();
    refused.sort_unstable();
    assert_eq!(names(&named.not_accepted), refused);
    assert_eq!(named.verdict(), Verdict::RejectedUser);
    let filled: Vec<_> = (named.filled_in.iter())
        .map(|it| (it.axiom.name.clone(), it.parts[0].what))
        .collect();
    let mut wanted: Vec<_> = (left_out().iter())
        .map(|it| (it.0.to_string(), it.1))
        .collect();
    wanted.sort();
    assert_eq!(filled, wanted);
    // the refusal of each: at the axiom, with the kind of the part, its line and column, and how to write it out
    let refusals = crate::report::axioms_not_accepted_in(&named, &src);
    assert_eq!(refusals.len(), refused.len());
    let lines = crate::span::LineMap::new(&src);
    for ((at, said), axiom) in refusals.iter().zip(&named.filled_in) {
        let d = decl(&named, &axiom.axiom.name);
        assert_eq!(*at, d.span);
        let part = &axiom.parts[0];
        let (line, column) = lines.line_col(&src, part.at.start);
        let begins = format!(
            "this check does not accept the axiom `{}`{}{} at line {line}, column {column}. An axiom is accepted by its name",
            axiom.axiom.whole_name(),
            crate::report::AXIOM_NOT_WRITTEN_OUT,
            part.what.words(),
        );
        assert!(said.starts_with(&begins), "{said}");
        assert!(said.ends_with(part.what.to_write()), "{said}");
    }
    // the twins alone: accepted, by their names
    let only: String = (PARTS.split("\n\n"))
        .filter(|group| {
            !left_out()
                .iter()
                .any(|it| group.contains(&format!("axiom {} :", it.0)))
        })
        .collect::<Vec<_>>()
        .join("\n\n");
    let written = check_accepting(&only, &WRITTEN_OUT);
    assert!(written.not_accepted.is_empty() && written.filled_in.is_empty());
    assert_eq!(written.verdict(), Verdict::AcceptedWithAxioms);
    // not named: refused as an axiom that is not named, in the words of that refusal; and every row is as it is where all are named
    let unnamed = check_accepting(PARTS, &[]);
    assert_eq!(names(&unnamed.not_accepted).len(), all.len());
    assert!(unnamed.filled_in.is_empty());
    for (_, said) in crate::report::axioms_not_accepted_in(&unnamed, &src) {
        assert!(
            said.contains(". To accept it, add ")
                && !said.contains(crate::report::AXIOM_NOT_WRITTEN_OUT),
            "{said}"
        );
    }
    assert_eq!(rows(&unnamed), rows(&named));
    assert_eq!(rows(&check(PARTS)), rows(&named));
}

/// Under `--allow-holes` a definition with a hole stands in by its signature, which the core reads as it reads an axiom's statement. It is no axiom, nobody
/// accepts it by its name, and its row has no note of the kind.
#[test]
fn a_signature_that_stands_in_for_a_hole_is_not_marked_as_an_axioms_statement_is() {
    let src = "abbrev keep : {A : Type 0} → A → A\nkeep a = a\n\nh : Id ℕ (keep zero) zero\nh = ?\n\naxiom a : Id ℕ (keep zero) zero\n";
    let c = check_under(src, true);
    let h = decl(&c, "h");
    assert!(h.stands_in_with_holes(), "PREMISE: {:?}", h.status);
    let marked = |d: &DeclReport| {
        (d.noted.iter()).any(|note| note.kind == crate::report::NoteKind::AxiomStatementFilledIn)
    };
    assert!(!marked(h) && h.filled_in().is_empty(), "{:?}", h.notes);
    assert!(marked(decl(&c, "a")), "PREMISE: the axiom beside it is");
}

const LOW_PARTS: &str = "pub data ℕ : Type 0 where\n  zero : ℕ\n  suc : ℕ → ℕ\n\nabbrev pub keep : {A : Type 0} → A → A\nkeep a = a\n\n\
    axiom pub a : Id ℕ (keep zero) zero\n\naxiom pub w : Id ℕ (keep {A = ℕ} zero) zero\n";
const TOP_PARTS: &str = "from Low use ℕ, zero, keep, a, w\n\npub t : Id ℕ (keep zero) zero\nt = a\n\npub u : Id ℕ (keep {A = ℕ} zero) zero\nu = w\n";

/// Of each module that the run reports, by name: the axioms that the check does not accept; and those of them that it names, each with the kinds of its
/// parts and the text at which its first part stands.
type Refused = Vec<(
    String,
    Vec<String>,
    Vec<(String, Vec<crate::report::FilledIn>, String)>,
)>;

fn refused_in(c: &LibraryChecked) -> Refused {
    let mut all: Refused = (c.modules.iter())
        .map(|m| {
            let lacks = m.not_accepted.iter().map(|a| a.whole_name()).collect();
            let filled = (m.filled_in.iter())
                .map(|it| {
                    let kinds = it.parts.iter().map(|part| part.what).collect();
                    let at = &LOW_PARTS[it.parts[0].at.start as usize..];
                    let at = at.chars().take(9).collect();
                    (it.axiom.whole_name(), kinds, at)
                })
                .collect();
            (m.name.clone(), lacks, filled)
        })
        .collect();
    all.sort();
    all
}

/// The mark is the row's, so it comes wherever the row comes: a module that declares a named axiom with a part left to antt, and a module that rests on it,
/// are refused alike when they are made from source, when their files are left unopened, when they stand as judged, when their files are loaded, when
/// the files lie in a directory below, when the check is asked for the upper module alone, and when the name is given only to a second run over a
/// warm cache. The axiom beside it that is written out is accepted on every road.
#[test]
fn a_named_axiom_with_a_part_left_out_is_refused_on_every_road_by_which_its_row_comes() {
    let room = Room::new("written-out");
    let texts = [("Low", LOW_PARTS), ("Top", TOP_PARTS)];
    let both = ["Low", "Top"];
    let part = |module: &str| {
        let filled = vec![(
            "Low.a".to_string(),
            vec![crate::report::FilledIn::ImplicitArgument],
            "keep zero".to_string(),
        )];
        (module.to_string(), vec!["Low.a".to_string()], filled)
    };
    let wanted: Refused = vec![part("Low"), part("Top")];
    let stand = |c: &LibraryChecked| {
        let stands = |m: &&crate::session::ModuleReport| {
            m.checked_file == CheckedFile::Held(Validity::StandsAsJudged)
        };
        c.modules.iter().filter(stands).count()
    };
    let verdict = |c: &LibraryChecked| Verdict::of_file(&[], None, &c.modules);
    // with no cache, and cold
    let plain = run_over(&texts, &both, |o| o);
    assert_eq!(refused_in(&plain), wanted);
    assert_eq!(verdict(&plain), Verdict::RejectedUser);
    let cold = run_over(&texts, &both, over(room.0.join("c"), false));
    assert_eq!(refused_in(&cold), wanted);
    // warm: both stand as judged; then with no record, where each file is judged and left unopened
    let warm = run_over(&texts, &both, over(room.0.join("c"), false));
    assert_eq!((stand(&warm), unopened(&warm)), (2, 2), "PREMISE");
    assert_eq!(refused_in(&warm), wanted);
    assert_eq!(verdict(&warm), Verdict::RejectedUser);
    // asked for the upper module alone, which stands: the row of the axiom is the lower module's
    let top = run_over(&texts, &["Top"], over(room.0.join("c"), false));
    assert_eq!(
        refused_in(&top),
        vec![("Low".to_string(), Vec::new(), Vec::new()), part("Top")]
    );
    super::without_the_record(&room.0.join("c"));
    let unread = run_over(&texts, &both, over(room.0.join("c"), false));
    assert_eq!((stand(&unread), unopened(&unread)), (0, 2), "PREMISE");
    assert_eq!(refused_in(&unread), wanted);
    // loaded whole
    let loaded = run_over(&texts, &both, over(room.0.join("c"), true));
    assert!(
        unopened(&loaded) == 0 && loaded.globals.lookup("Low.a").is_some(),
        "PREMISE"
    );
    assert_eq!(refused_in(&loaded), wanted);
    // from a directory below, as a host's copied files are
    let below = Below {
        dir: room.0.join("c"),
        modules: Default::default(),
        under: vec![String::new()],
        archive: None,
    };
    let own = room.0.join("own");
    let lower = run_over(&texts, &both, move |opts| CheckOptions {
        cache_below: vec![below],
        ..over(own, false)(opts)
    });
    assert_eq!(unopened(&lower), 2, "PREMISE: nothing is opened");
    assert_eq!(refused_in(&lower), wanted);
    // the name comes only with the second run: the first, which names nothing, fills the cache, and refuses both axioms as not named
    let late = room.0.join("late");
    let unnamed = run_over(&texts, &both, {
        let late = late.clone();
        move |opts| CheckOptions {
            axioms: AcceptedAxioms::Only(Vec::new()),
            ..over(late, false)(opts)
        }
    });
    let lacks = |c: &LibraryChecked, m: &str| -> (Vec<String>, usize) {
        let m = c.module(m).expect("reported");
        (
            m.not_accepted.iter().map(|a| a.whole_name()).collect(),
            m.filled_in.len(),
        )
    };
    let neither = (vec!["Low.a".to_string(), "Low.w".to_string()], 0);
    assert_eq!(
        [lacks(&unnamed, "Low"), lacks(&unnamed, "Top")],
        [neither.clone(), neither]
    );
    let named = run_over(&texts, &both, over(late, false));
    assert_eq!(
        (stand(&named), unopened(&named)),
        (2, 2),
        "PREMISE: the second run opens nothing"
    );
    assert_eq!(refused_in(&named), wanted);
    assert_eq!(verdict(&named), Verdict::RejectedUser);
    // and the refusal's words, which name the part's place in the module that declares the axiom
    let said = crate::report::axioms_not_accepted_among(&named.modules);
    assert_eq!(said.len(), 1);
    assert!(
        said[0].starts_with(
            "this check does not accept the axiom `Low.a`, which the modules `Low` and `Top` declare or rest on. The check names it as accepted, but its \
             statement is not written out in full: antt fills in an implicit argument that is left out at line 8, column 21 of the module `Low`. "
        ),
        "{}",
        said[0]
    );
}

/// The axiom that is written out, alone: named, it is accepted on the same roads.
#[test]
fn a_named_axiom_that_is_written_out_is_accepted_cold_and_warm() {
    let room = Room::new("written-out-twin");
    let low = LOW_PARTS.replace("axiom pub a : Id ℕ (keep zero) zero\n\n", "");
    let top = "from Low use ℕ, zero, keep, w\n\npub u : Id ℕ (keep {A = ℕ} zero) zero\nu = w\n";
    let texts = [("Low", low.as_str()), ("Top", top)];
    for run in ["cold", "warm"] {
        let c = run_over(&texts, &["Low", "Top"], over(room.0.join("c"), false));
        assert_eq!(
            Verdict::of_file(&[], None, &c.modules),
            Verdict::AcceptedWithAxioms,
            "{run}"
        );
        assert!(
            c.modules
                .iter()
                .all(|m| m.not_accepted.is_empty() && m.filled_in.is_empty()),
            "{run}"
        );
    }
}

/// The rule goes by the row of the axiom's declaration. Where a run has none of a named axiom, in a report or in a cached file, it cannot tell that the
/// statement is written out, and does not accept the axiom: it says so, and lists the axiom with no parts. A built-in axiom has no row and no text, and is
/// accepted by its name. And with a row that shows no part, the same axiom is accepted.
#[test]
fn a_named_axiom_of_whose_declaration_the_run_has_no_row_is_not_accepted() {
    use crate::session::{ModuleReport, RestedOn};
    let axiom = |module: &str, name: &str| RestedOn {
        module: module.to_string(),
        name: name.to_string(),
    };
    let mut m = ModuleReport::new("M".to_string());
    m.rests_on = vec![axiom("Gone", "ax"), axiom("Prim.Axiom", "lem")];
    let names = ["Gone.ax", "Prim.Axiom.lem"].map(str::to_string).to_vec();
    let accepted = AcceptedAxioms::Only(names);
    m.hold_to(&accepted, &mut |_| None);
    assert_eq!(m.not_accepted, [axiom("Gone", "ax")]);
    assert!(
        matches!(&m.filled_in[..], [it] if it.axiom == axiom("Gone", "ax") && it.parts.is_empty()),
        "{:?}",
        m.filled_in
    );
    assert_eq!(m.verdict(), Verdict::RejectedUser);
    let said = crate::report::axioms_not_accepted_among(std::slice::from_ref(&m));
    assert!(
        matches!(&said[..], [one] if one.starts_with("this check does not accept the axiom `Gone.ax`, which the module `M` declares or rests on. ")
            && one.ends_with(crate::report::AXIOM_ROW_NOT_AT_HAND)),
        "{said:?}"
    );
    // a row that shows no part
    m.hold_to(&accepted, &mut |_| Some(Vec::new()));
    assert!(m.not_accepted.is_empty() && m.filled_in.is_empty());
    assert_eq!(m.verdict(), Verdict::AcceptedWithAxioms);
}
