// SPDX-License-Identifier: Apache-2.0

//! `check_modules_for_a_host` and `agreement`: a host's check prints nothing of the second kernel, and the host has the words. They are there only in a build that asks
//! two kernels (`tools/cfg/recheck.toml`), so each test holds in both builds. To read what a check prints, a test runs this program again as a child.

use antt_elab::session::{
    CheckOptions, MemoryModules, Status, agreement, check_modules, check_modules_for_a_host,
};

/// Set for a child: `host` or `antt`, for the check that it is to make.
const CHILD: &str = "ANTT_TEST_CHECKS_AS";

/// Checks one small module as a host does, or as `antt check` does. `wrong`: its definition is ill-typed.
/// Whether all was admitted, and what [`agreement`] says.
fn check(as_a_host: bool, wrong: bool) -> (bool, Option<String>) {
    antt_terms::with_large_stack(move |stack| {
        let body = if wrong { "T" } else { "t" };
        let text = format!("data T : Type 0 where\n  t : T\n\nx : T\nx = {body}\n");
        let mut modules = MemoryModules([("l.M".to_string(), text)].into_iter().collect());
        let (roots, opts) = (["l.M".to_string()], CheckOptions::on(stack));
        let all = match as_a_host {
            true => check_modules_for_a_host(&roots, &mut modules, opts),
            false => check_modules(&roots, &mut modules, opts),
        };
        let all = all.expect("opens");
        let m = all.module("l.M").expect("its report");
        let admitted = m.decls.iter().all(|d| d.status == Status::Admitted);
        (admitted, agreement(&all.globals))
    })
}

/// How many checks the words say the kernels agreed on.
fn count(words: &str) -> u64 {
    let rest = words.strip_prefix("KERNELS agree on ").expect("a count");
    let digits = rest.split(' ').next().expect("a number");
    digits.parse().expect("a number")
}

#[test]
fn the_words_are_there_only_where_a_second_kernel_was_asked() {
    for as_a_host in [true, false] {
        let (right, wrong) = (check(as_a_host, false), check(as_a_host, true));
        assert!(right.0 && !wrong.0, "{right:?} {wrong:?}");
        match cfg!(antt_recheck) {
            // (the second kernel is not asked about what the first refused)
            true => {
                let [right, wrong] = [right.1, wrong.1].map(|it| count(&it.expect("two kernels")));
                assert!(wrong > 0 && wrong < right, "{wrong} {right}");
            }
            false => assert_eq!((right.1, wrong.1), (None, None)),
        }
    }
}

/// The body of the children that the next test starts. On its own it checks nothing.
#[test]
fn a_child_checks_as_it_is_told() {
    if let Ok(how) = std::env::var(CHILD) {
        assert!(check(how == "host", false).0);
    }
}

#[test]
fn a_hosts_check_prints_nothing_of_the_kernels() {
    let said = |how: &str| {
        let child = std::process::Command::new(std::env::current_exe().expect("this program"))
            .args(["--exact", "a_child_checks_as_it_is_told", "--nocapture"])
            .env(CHILD, how)
            .output()
            .expect("it runs");
        assert!(child.status.success(), "{how}: {child:?}");
        String::from_utf8_lossy(&child.stderr).into_owned()
    };
    assert!(!said("host").contains("KERNELS"), "{}", said("host"));
    let by_antt = said("antt");
    assert_eq!(
        by_antt.contains("KERNELS agree on "),
        cfg!(antt_recheck),
        "{by_antt}"
    );
}
