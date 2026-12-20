// SPDX-License-Identifier: Apache-2.0

//! The bound on what the process holds during a check, and what a check says of antt's kernels.
//!
//! Passing the bound ends the process, and the variables are the process's own. So each case runs in a child:
//! this program again, which `CHILD` tells what to check.

use std::process::Command;

use antt_facade::Files;
use antt_facade::Path;
use antt_facade::Project;

const CHILD: &str = "ANTT_FACADE_TEST_CHECKS";
const BOUND: &str = "RATTLE_PROCESS_MEMORY";
const SHOW: &str = "RATTLE_SHOW_KERNELS";

/// The body of the children. It checks a library of one file, whose definition is ill-typed if it is told
/// `wrong`, and prints the verdict. On its own it checks nothing.
#[test]
fn a_child_checks_as_it_is_told() {
    let Ok(what) = std::env::var(CHILD) else {
        return;
    };
    let body = if what == "wrong" { "T" } else { "t" };
    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("data T : Type 0 where\n  t : T\n\nx : T\nx = {body}\n"),
        1,
    );
    let mut library = Path::default();
    library.push("User");
    let mut project = Project::default();
    project.add_files(&library, files);

    let cache = format!("antt-facade-{}-memory", std::process::id());
    let cache = std::env::temp_dir().join(cache);
    let report = antt_facade::check(project, cache.to_str().unwrap(), 2);
    _ = std::fs::remove_dir_all(&cache);
    if report.is_accepted() {
        println!("verdict: accepted");
    } else {
        println!("verdict: refused: {}", report.error(0).message());
    }
}

/// Runs a child with these variables. It gives the exit status, and what the child wrote to its standard output
/// and to its standard error.
fn child(what: &str, variables: &[(&str, &str)]) -> (Option<i32>, String, String) {
    let mut command = Command::new(std::env::current_exe().unwrap());
    command.args(["--exact", "a_child_checks_as_it_is_told", "--nocapture"]);
    command.env(CHILD, what).env_remove(BOUND).env_remove(SHOW);
    command.envs(variables.iter().copied());
    let output = command.output().unwrap();
    let text = |bytes: &[u8]| String::from_utf8_lossy(bytes).into_owned();
    (
        output.status.code(),
        text(&output.stdout),
        text(&output.stderr),
    )
}

#[test]
fn a_check_under_its_bound_gives_its_verdict() {
    for bound in [None, Some("64GiB"), Some("65536MiB")] {
        let variables = Vec::from_iter(bound.map(|size| (BOUND, size)));
        let (status, printed, _) = child("right", &variables);
        assert_eq!(status, Some(0), "{bound:?}");
        assert!(
            printed.contains("verdict: accepted"),
            "{bound:?}: {printed}"
        );

        let (status, printed, errors) = child("wrong", &variables);
        assert_eq!(status, Some(0), "{bound:?}");
        assert!(
            printed.contains("verdict: refused: "),
            "{bound:?}: {printed}"
        );
        assert!(
            !printed.contains(BOUND) && !errors.contains("out of room"),
            "{bound:?}: {printed}{errors}"
        );
    }
}

/// A megabyte is less than the process holds before the check begins. So the watcher gives up at its first look.
#[test]
fn a_check_over_its_bound_ends_with_no_verdict() {
    for what in ["right", "wrong"] {
        let (status, printed, errors) = child(what, &[(BOUND, "1MiB")]);
        assert_eq!(status, Some(3), "{what}: {printed}{errors}");
        assert!(!printed.contains("verdict: "), "{what}: {printed}");
        assert!(
            errors.contains("error: out of room: ") && errors.contains("over its limit of 1 MiB"),
            "{what}: {errors}"
        );
        assert!(
            errors.contains(BOUND) && errors.contains("This is no verdict"),
            "{what}: {errors}"
        );
    }
}

/// Without this, a misspelled bound would bound nothing.
#[test]
fn a_bound_that_cannot_be_read_fails_the_check() {
    let unread = [
        "",
        "15",
        "15GB",
        "15gib",
        "0GiB",
        "+1GiB",
        "-1GiB",
        "1.5GiB",
        " 1GiB",
        "GiB",
        "99999999999999999GiB",
    ];
    for size in unread {
        let (status, printed, _) = child("right", &[(BOUND, size)]);
        assert_eq!(status, Some(0), "{size:?}");
        let expected = format!("verdict: refused: {BOUND} takes a size in MiB or GiB");
        assert!(printed.contains(&expected), "{size:?}: {printed}");
    }
}

/// A build that passes prints nothing. Asked, it says how far two kernels agreed, or that one alone checked.
#[test]
fn a_check_tells_of_the_kernels_only_when_it_is_asked() {
    let (status, printed, errors) = child("right", &[]);
    assert_eq!(status, Some(0));
    assert!(printed.contains("verdict: accepted"), "{printed}");
    assert!(!errors.contains("KERNELS"), "{errors}");

    let (status, printed, errors) = child("right", &[(SHOW, "1")]);
    assert_eq!(status, Some(0));
    assert!(printed.contains("verdict: accepted"), "{printed}");
    let told = |line: &str| {
        line.starts_with("KERNELS agree on ")
            || line == "KERNELS: this build of antt asks one kernel alone"
    };
    assert_eq!(
        errors.lines().filter(|line| told(line)).count(),
        1,
        "{errors}"
    );
}
