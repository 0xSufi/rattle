// SPDX-License-Identifier: Apache-2.0

//! An accepted axiom's statement must be written out in full, at the command line. A check accepts an axiom by its name, and what antt fills in can differ
//! from one run to another. So a project file that names an axiom whose statement leaves a part to antt (an implicit argument or an instance that is left
//! out, a tactic's call, an `unfold … in`) accepts nothing by it: exit status 1, a refusal that names the part and its place, and the same from an empty
//! cache, from a warm one, and where the name comes only with a second run. The twin that writes the part out is accepted. An axiom that is not named
//! is elaborated, noted and reported as it is where it is named. And no interface is written of a library that names such an axiom.

mod common;

use std::path::PathBuf;
use std::process::{Command, Output};

/// What the axioms are stated over.
const BASE: &str = "pub data ℕ : Type 0 where\n  zero : ℕ\n  suc : ℕ → ℕ\n\n\
    abbrev pub keep : {A : Type 0} → A → A\nkeep a = a\n\n\
    pub record Tagged (A : Type 0) : Type 0 where\n  pub tag : ℕ\n\n\
    abbrev pub tag_of : (A : Type 0) ⦃t : Tagged A⦄ → ℕ\ntag_of A ⦃t⦄ = t.tag\n\n\
    instance abbrev pub nat : Tagged ℕ\nnat = record { tag = zero }\n\n\
    infixl 6 ◌+◌\nabbrev pub ◌+◌ : ℕ → ℕ → ℕ\nzero + n = n\nsuc m + n = suc (m + n)\n\n\
    abbrev pub +-zero : (n : ℕ) → Path ℕ (n + zero) n\n+-zero zero = λ _. zero\n+-zero (suc n) = λ i. suc (+-zero n i)\n\n\
    abbrev pub hold : (n : ℕ) → Path ℕ (n + zero) n → ℕ\nhold n p = n\n\n\
    unfoldable pub Shut : Type 0\nShut = ℕ\n\n\
    abbrev pub Open : Type 0\nOpen = ℕ\n";

const USES: &str =
    "from top.Base use ℕ, zero, suc, keep, Tagged, tag_of, nat, ◌+◌, +-zero, hold, Shut, Open\n\n";

/// One axiom for each of the four constructs, each of which leaves a part of its statement to antt.
const FILLED: &str = "axiom pub implicit : Id ℕ (keep zero) zero\n\n\
    axiom pub looked_up : Id ℕ (tag_of ℕ) zero\n\n\
    axiom pub by_a_tactic : (k : ℕ) → Id ℕ (hold k (simp +-zero (λ _. k))) k\n\n\
    axiom pub unfolded : unfold Shut in Id Shut zero zero\n";

/// The same four, written out.
const WRITTEN: &str = "axiom pub implicit : Id ℕ (keep {A = ℕ} zero) zero\n\n\
    axiom pub looked_up : Id ℕ (tag_of ℕ ⦃t = nat⦄) zero\n\n\
    axiom pub by_a_tactic : (k : ℕ) → Id ℕ (hold k (+-zero k)) k\n\n\
    axiom pub unfolded : Id Open zero zero\n";

/// What rests on one of them.
const OVER: &str = "from top.Base use ℕ\nfrom top.Stated use by_a_tactic\n\npub over : (k : ℕ) → Type 0\nover k = Id ℕ k k\n\npub rests : Type 0\nrests = let it = by_a_tactic in ℕ\n";

const NAMES: [&str; 4] = ["implicit", "looked_up", "by_a_tactic", "unfolded"];

/// For each of [`FILLED`], in the order of the refusals: its name, the word for its part in a report, how the refusal names the part, where it stands in the
/// module, and how to write it out.
const PARTS: [(&str, &str, &str, &str, &str); 4] = [
    (
        "by_a_tactic",
        "tactic-call",
        "the term of a tactic's call",
        "line 7, column 49",
        "write the term in place of the call",
    ),
    (
        "implicit",
        "implicit-argument",
        "an implicit argument that is left out",
        "line 3, column 28",
        "give the argument by its name, `f {x = e}`",
    ),
    (
        "looked_up",
        "instance",
        "an instance argument that is left out and looked up",
        "line 5, column 29",
        "name the instance, `f ⦃x = e⦄`",
    ),
    (
        "unfolded",
        "unfold-in",
        "the constant of an `unfold … in`",
        "line 9, column 22",
        "state it with no `unfold … in`, over definitions that are marked `abbrev`",
    ),
];

struct Work(PathBuf);

impl Work {
    /// A folder of this test's own, with nothing in it.
    fn empty(tag: &str) -> Work {
        let dir = option_env!("CARGO_TARGET_TMPDIR")
            .map_or_else(std::env::temp_dir, PathBuf::from)
            .join(format!(
                "antt-cli-axiom-written-out-{tag}-{}",
                std::process::id()
            ));
        let _ = std::fs::remove_dir_all(&dir);
        Work(dir)
    }

    /// A project whose module `top.Stated` states the four axioms: with a part left to antt, or written out.
    fn new(tag: &str, stated: &str) -> Work {
        let work = Work::empty(tag);
        work.write(&[
            (
                "src/Lib.antt",
                "pub mod Base\npub mod Stated\npub mod Over\n",
            ),
            ("src/Base.antt", BASE),
            ("src/Stated.antt", &format!("{USES}{stated}")),
            ("src/Over.antt", OVER),
        ]);
        work.accept(&NAMES);
        work
    }

    fn write(&self, texts: &[(&str, &str)]) {
        for (path, text) in texts {
            let path = self.0.join("project").join(path);
            std::fs::create_dir_all(path.parent().expect("it is in a folder")).expect("a folder");
            std::fs::write(path, text).expect("a file");
        }
    }

    /// The project file names these of the four axioms.
    fn accept(&self, names: &[&str]) {
        let names: Vec<String> = (names.iter())
            .map(|name| format!("\"top.Stated.{name}\""))
            .collect();
        let project = format!(r#"{{"name":"top","axioms":[{}]}}"#, names.join(","));
        self.write(&[("antt-project.json", &project)]);
    }

    fn antt(&self, args: &[&str]) -> Output {
        Command::new(common::antt_program())
            .current_dir(self.0.join("project"))
            .env("ANTT_CACHE_DIR", self.0.join("cache"))
            .env_remove("ANTT_CACHE_DEBUG")
            .args(args)
            .output()
            .expect("antt runs")
    }

    fn report(&self, args: &[&str]) -> serde_json::Value {
        let doc = self.antt(&[&["report"], args].concat()).stdout;
        serde_json::from_slice(&doc).expect("JSON")
    }
}

impl Drop for Work {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// The lines of `out` that refuse an axiom.
fn refusals(out: &Output) -> Vec<String> {
    (String::from_utf8_lossy(&out.stderr).lines())
        .filter(|l| l.contains(": AxiomNotAccepted: "))
        .map(str::to_string)
        .collect()
}

/// The refusal of the axiom of [`PARTS`] at `nth`, as a check of the project says it; `by`: what declares it or rests on it.
fn refusal(nth: usize, by: &str) -> String {
    let (name, _, part, at, to_write) = PARTS[nth];
    format!(
        "./antt-project.json: AxiomNotAccepted: this check does not accept the axiom `top.Stated.{name}`, which {by} on. The check names it as accepted, but its \
         statement is not written out in full: antt fills in {part} at {at} of the module `top.Stated`. An axiom is accepted by its name, and what antt fills in \
         can differ from one run to another, so the name of such an axiom does not say what is assumed. To have it accepted, write its statement out: {to_write}"
    )
}

/// The refusals of a check that names all four.
fn all_four() -> Vec<String> {
    (0..PARTS.len())
        .map(|nth| match PARTS[nth].0 {
            "by_a_tactic" => refusal(
                nth,
                "the modules `top.Over` and `top.Stated` declare or rest",
            ),
            _ => refusal(nth, "the module `top.Stated` declares or rests"),
        })
        .collect()
}

/// A declaration's name, its status, and the kinds and words of its notes.
type Row = (String, String, Vec<(String, String)>);

/// The row of each declaration of the module `top.Stated` in a report of the project.
fn rows(doc: &serde_json::Value) -> Vec<Row> {
    let modules = doc["modules"].as_array().expect("modules");
    let stated = (modules.iter().find(|m| m["name"] == "top.Stated")).expect("reported");
    (stated["declaration_reports"]
        .as_array()
        .expect("rows")
        .iter())
    .map(|d| {
        let notes = (d["notes"].as_array().into_iter().flatten())
            .map(|note| {
                let text = |key: &str| note[key].as_str().unwrap_or_default().to_string();
                (text("kind"), text("message"))
            })
            .collect();
        let text = |key: &str| d[key].as_str().unwrap_or_default().to_string();
        (text("name"), text("status"), notes)
    })
    .collect()
}

/// THE RULE, for each of the four constructs alone: the project file names the one axiom of the module that leaves that part to antt, and the check is refused
/// for it, with exit status 1, in words that name the part, its line and column, and how to write it out. The report has it as data.
#[test]
fn a_named_axiom_is_refused_for_each_kind_of_part_that_antt_fills_in() {
    for (nth, (name, key, ..)) in PARTS.into_iter().enumerate() {
        let stated = (FILLED.split("\n\n"))
            .find(|group| group.contains(&format!("axiom pub {name} :")))
            .expect("stated");
        let work = Work::new(&format!("one-{name}"), stated);
        // (nothing rests on the others)
        work.write(&[("src/Over.antt", "")]);
        work.accept(&[name]);
        let out = work.antt(&["check", "--no-cache", "-j", "1", "."]);
        assert_eq!(out.status.code(), Some(1), "{name}");
        // (alone in the module, it stands on the third line)
        let wanted = refusal(nth, "the module `top.Stated` declares or rests");
        let line = PARTS[nth].3.split(',').next().expect("a line");
        let wanted = wanted.replace(&format!(" at {line},"), " at line 3,");
        assert_eq!(refusals(&out), [wanted], "{name}");
        let doc = work.report(&["--no-cache", "."]);
        assert_eq!(doc["verdict"], "rejected:user", "{name}");
        let whole = format!("top.Stated.{name}");
        assert_eq!(doc["axioms_not_accepted"], serde_json::json!([whole]));
        let filled = &doc["axioms_not_written_out"];
        assert_eq!(filled[0]["axiom"], whole.as_str(), "{filled}");
        assert_eq!(filled[0]["parts"][0]["part"], key, "{filled}");
        assert_eq!(filled.as_array().map(Vec::len), Some(1), "{filled}");
        // the flag names it too, and accepts as little
        work.accept(&[]);
        let flagged = work.antt(&["check", "--no-cache", "--allow-axioms", &whole, "."]);
        assert_eq!(
            (flagged.status.code(), refusals(&flagged)),
            (Some(1), refusals(&out)),
            "{name}"
        );
    }
}

/// The twins that are written out, all four named: `accepted:with-axioms`, exit status 0, cold, warm and with no cache; and no note on any of them.
#[test]
fn the_written_out_twin_of_each_is_accepted_by_its_name() {
    let work = Work::new("twins", WRITTEN);
    for more in [&[][..], &[], &["--no-cache"]] {
        let out = work.antt(&[&["check", "-j", "1"], more, &["."]].concat());
        assert_eq!(
            (out.status.code(), refusals(&out)),
            (Some(0), Vec::new()),
            "{more:?}: {}",
            String::from_utf8_lossy(&out.stderr)
        );
        let doc = work.report(&[more, &["."]].concat());
        assert_eq!(doc["verdict"], "accepted:with-axioms", "{more:?}");
        assert!(doc.get("axioms_not_written_out").is_none(), "{more:?}");
        for (name, status, notes) in rows(&doc) {
            assert_eq!((status.as_str(), notes.len()), ("axiom", 0), "{name}");
        }
    }
}

/// All four named, and a module that rests on one of them. The refusals are the same from an empty cache, from a cache that the run fills, from a warm one in
/// which nothing is opened, and under threads; a file that rests on such an axiom is refused at the declaration that does.
#[test]
fn the_refusal_is_the_same_cold_warm_and_with_no_cache() {
    let work = Work::new("roads", FILLED);
    let wanted = all_four();
    for (run, more) in [
        ("no cache", &["--no-cache"][..]),
        ("cold", &[]),
        ("warm", &[]),
        ("warm again", &[]),
        ("warm, on threads", &["-j", "4"]),
    ] {
        let out = work.antt(&[&["check"], more, &["."]].concat());
        assert_eq!(out.status.code(), Some(1), "{run}");
        assert_eq!(refusals(&out), wanted, "{run}");
        let doc = work.report(&[more, &["."]].concat());
        assert_eq!(doc["verdict"], "rejected:user", "{run}");
        let filled: Vec<(String, String)> = (doc["axioms_not_written_out"].as_array())
            .expect("the report has them")
            .iter()
            .map(|it| {
                let text = |v: &serde_json::Value| v.as_str().unwrap_or_default().to_string();
                (text(&it["axiom"]), text(&it["parts"][0]["part"]))
            })
            .collect();
        let parts: Vec<(String, String)> = (PARTS.iter())
            .map(|it| (format!("top.Stated.{}", it.0), it.1.to_string()))
            .collect();
        assert_eq!(filled, parts, "{run}");
    }
    let said = String::from_utf8_lossy(&work.antt(&["check", "."]).stderr).into_owned();
    assert!(
        said.contains("not opened") && said.contains("2 over an axiom that is not accepted,"),
        "PREMISE: the warm run opens nothing: {said}"
    );
    // a file that rests on one: refused at the declaration that does, with the place in the module that declares the axiom
    let out = work.antt(&["check", "src/Over.antt"]);
    assert_eq!(out.status.code(), Some(1));
    let lines = refusals(&out);
    assert!(
        matches!(&lines[..], [one] if one.starts_with(
            "src/Over.antt:7:5: AxiomNotAccepted: this check does not accept the axiom `top.Stated.by_a_tactic`, on which `rests` rests. The check names it as \
             accepted, but its statement is not written out in full: antt fills in the term of a tactic's call at line 7, column 49 of the module `top.Stated`. "
        )),
        "{lines:?}"
    );
}

/// The same axioms where the project file names none: the check is refused for each as for any axiom that is not named, in those words. Every declaration
/// has the status and the notes that it has where all are named, so what a run accepts does not move what it elaborates. Then the names are added, and
/// nothing else is edited: the second run, over the warm cache, refuses in the words of a run from an empty cache.
#[test]
fn the_name_added_to_a_warm_cache_accepts_nothing_and_an_unnamed_axiom_is_elaborated_alike() {
    let work = Work::new("late", FILLED);
    work.accept(&[]);
    let mut unnamed = Vec::new();
    for run in ["cold", "warm"] {
        let out = work.antt(&["check", "-j", "1", "."]);
        assert_eq!(out.status.code(), Some(1), "{run}");
        let lines = refusals(&out);
        assert_eq!(lines.len(), 4, "{run}: {lines:?}");
        for line in &lines {
            assert!(
                line.contains(". To accept it, add \"top.Stated.")
                    && !line.contains("is not written out in full"),
                "{run}: {line}"
            );
        }
        let doc = work.report(&["."]);
        assert!(doc.get("axioms_not_written_out").is_none(), "{run}");
        unnamed.push(rows(&doc));
    }
    // (each has its note, of the kind, whether or not anything names it)
    assert_eq!(unnamed[0], unnamed[1]);
    for (name, status, notes) in &unnamed[0] {
        assert_eq!(status, "axiom", "{name}");
        assert!(
            matches!(&notes[..], [(kind, words)] if kind == "axiom-statement-is-filled-in"
                && words.starts_with("antt fills in a part of this axiom's statement here: ")),
            "{name}: {notes:?}"
        );
    }
    work.accept(&NAMES);
    let warm = work.antt(&["check", "-j", "1", "."]);
    let said = String::from_utf8_lossy(&warm.stderr).into_owned();
    assert!(
        said.contains("not opened"),
        "PREMISE: the run is warm: {said}"
    );
    assert_eq!(warm.status.code(), Some(1));
    assert_eq!(refusals(&warm), all_four());
    assert_eq!(rows(&work.report(&["."])), unnamed[0]);
    let cold = work.antt(&["check", "--no-cache", "-j", "1", "."]);
    assert_eq!(
        (cold.status.code(), refusals(&cold)),
        (Some(1), refusals(&warm))
    );
    assert_eq!(rows(&work.report(&["--no-cache", "."])), unnamed[0]);
}

/// A LOWER STEP. `antt interface` writes the interface of a library only if all of it is accepted, so it writes none of a library that names an axiom
/// whose statement leaves a part to antt; and it writes one of the twin that is written out, over which a check that names the axiom is accepted.
#[test]
fn no_interface_is_written_of_a_library_that_names_an_axiom_with_a_part_left_out() {
    let work = Work::empty("interface");
    let lib = |ax: &str| {
        format!(
            "pub T : Type 0\nT = Unit {{0}}\n\npub mk : T\nunfolding T\nmk = tt\n\naxiom pub ax : {ax}\n"
        )
    };
    work.write(&[
        ("m/antt-project.json", r#"{"name": "m"}"#),
        ("m/src/Lib.antt", &lib("Id _ mk mk")),
        (
            "top/antt-project.json",
            r#"{"name": "top", "mounts": {"m": "../m.iantt"}}"#,
        ),
        (
            "top/src/Lib.antt",
            "pub got : Id m.T m.mk m.mk\ngot = m.ax\n",
        ),
    ]);
    let interface = ["interface", "--allow-axioms", "m.ax", "m", "m.iantt"];
    let out = work.antt(&interface);
    let said = String::from_utf8_lossy(&out.stderr).into_owned();
    assert_eq!(out.status.code(), Some(1), "{said}");
    assert!(said.contains("no interface was written"), "{said}");
    assert!(!work.0.join("project/m.iantt").exists());
    // (the check that it points to says why)
    let out = work.antt(&["check", "--allow-axioms", "m.ax", "m"]);
    let lines = refusals(&out);
    assert!(
        matches!(&lines[..], [one] if one.contains(
            "The check names it as accepted, but its statement is not written out in full: antt fills in a blank `_` at line 8, column 19 of the module `m`."
        )),
        "{lines:?}"
    );
    // the twin
    work.write(&[("m/src/Lib.antt", &lib("Id T mk mk"))]);
    let out = work.antt(&interface);
    assert_eq!(
        out.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(work.0.join("project/m.iantt").exists());
    let over = work.antt(&["check", "--interfaces", "--allow-axioms", "m.ax", "top"]);
    let said = String::from_utf8_lossy(&over.stderr).into_owned();
    assert_eq!(
        (over.status.code(), refusals(&over)),
        (Some(0), Vec::new()),
        "{said}"
    );
    assert!(said.contains("axiom: m.ax"), "{said}");
    // and where the check over the interface does not name the axiom, it is refused as any that is not named
    let unnamed = work.antt(&["check", "--interfaces", "top"]);
    let lines = refusals(&unnamed);
    assert_eq!(unnamed.status.code(), Some(1));
    assert!(
        matches!(&lines[..], [one] if one.contains(". To accept it, add \"m.ax\"")),
        "{lines:?}"
    );
}
